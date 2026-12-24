#!/usr/bin/env python3
"""Real synthetic-only AVD backend. Intended for reviewed public CI after SDK capability.
No external network in guest namespace; no game files, credentials, cache or artifacts.
"""
from __future__ import annotations
import argparse,fcntl,hashlib,json,math,os,pathlib,re,secrets,shutil,signal,socket,subprocess,sys,time,xml.etree.ElementTree as ET
from state_machine import Bench,Fixture,Guest,Host,CaseResult,PACKAGES,need,Stop,sha_file
SERIAL='emulator-5554';IMAGE='system-images;android-30;google_apis;x86_64';EMULATOR_REV='37.3.10';EMULATOR_BUILD='16970787';IMAGE_REV='16'
OBSERVE="""set -e
printf '%s\\n' @@BOOT
cat /proc/sys/kernel/random/boot_id
printf '%s\\n' @@ANDROID
settings --user 0 get secure android_id
printf '%s\\n' @@FINGERPRINT
getprop ro.build.fingerprint
printf '%s\\n' @@ABI
getprop ro.product.cpu.abi
printf '%s\\n' @@SDK
getprop ro.build.version.sdk
printf '%s\\n' @@READY
getprop sys.boot_completed
printf '%s\\n' @@PACKAGES
pm list packages --user 0
printf '%s\\n' @@ALLPACKAGES
pm list packages --user 0 -u
printf '%s\\n' @@THIRD
pm list packages --user 0 -3
printf '%s\\n' @@MARKERS
find /data/local/tmp -maxdepth 1 -name 'avd-lab-*' -print
printf '%s\\n' @@END
"""
def props(path):
 need(path.is_file(),'exact SDK source.properties absent');r={}
 for x in path.read_text().splitlines():
  if not x.strip() or x.startswith('#') or '=' not in x:continue
  k,v=x.split('=',1);need(k.strip() not in r,'duplicate SDK property');r[k.strip()]=v.strip()
 return r
def process_ticks(pid):
 p=pathlib.Path(f'/proc/{pid}/stat');s=p.read_text();q=s.rsplit(')',1)[1].split();need(len(q)>19 and q[0]!='Z','host process zombie or invalid');return int(q[19])
def console_ok(s):
 lines=[x.strip() for x in s.replace('\r','').splitlines() if x.strip()];need(lines and lines[-1]=='OK' and not any(x.startswith('KO') or x.startswith('ERROR') for x in lines),'emulator console command not confirmed');return lines[:-1]
def snapshot_name_count(lines,name):return sum(len(re.findall(r'(?<![A-Za-z0-9_])'+re.escape(name)+r'(?![A-Za-z0-9_])',x)) for x in lines)
def parse_observation(s,avd):
 expected=['@@BOOT','@@ANDROID','@@FINGERPRINT','@@ABI','@@SDK','@@READY','@@PACKAGES','@@ALLPACKAGES','@@THIRD','@@MARKERS','@@END'];out={};current=None
 for line in s.replace('\r','').splitlines():
  if line.startswith('@@'):need(line in expected and line not in out,'guest observation delimiter unexpected');out[line]=[];current=line
  elif line.strip():need(current is not None,'guest observation unexpected preamble');out[current].append(line.strip())
 need(list(out)==expected and not out['@@END'],'guest observation missing section');one=lambda k:out[k][0] if len(out[k])==1 else ''
 def pk(k):
  raw=out[k];need(all(re.fullmatch(r'package:[A-Za-z0-9_.]+',x) for x in raw),'package parser mismatch');v=[x.removeprefix('package:') for x in raw];need(len(v)==len(set(v)),'duplicate package');return tuple(sorted(v))
 markers=[]
 for x in out['@@MARKERS']:need(re.fullmatch('/data/local/tmp/avd-lab-[a-f0-9]{32}',x),'unexpected marker entry');markers.append(x.rsplit('/',1)[1])
 return Guest(avd,SERIAL,one('@@BOOT'),one('@@ANDROID'),one('@@FINGERPRINT'),one('@@ABI'),int(one('@@SDK')) if one('@@SDK').isdigit() else -1,one('@@READY')=='1',pk('@@PACKAGES'),pk('@@ALLPACKAGES'),pk('@@THIRD'),tuple(sorted(markers))).validate()
def command_phase(argv):
 tool=pathlib.Path(argv[0]).name
 if tool=='emulator' and len(argv)>1 and argv[1] in ('-accel-check','-help-gpu'):return tool+':'+argv[1]
 if tool=='avdmanager' and len(argv)>2 and tuple(argv[1:3])==('create','avd'):return tool+':create-avd'
 if tool=='adb':
  action=argv[3] if len(argv)>3 and argv[1]=='-s' else argv[1] if len(argv)>1 else ''
  if action in ('start-server','devices','shell','emu','install'):return 'adb:'+action
 return tool+':other'
def diagnostics(data):
 # Do not expose paths, environment or arbitrary raw subprocess output; report
 # bounded digest/length, and only static recognized failure classes.
 sample=data[:131072].decode('utf-8','replace')
 markers={'qt_platform':r'(?i)qt.qpa|platform plugin|xcb.*(failed|could not)','missing_avd':r'(?i)no avd specified|unknown avd','missing_executable':r"(?i)can.t find.*executable|no such file or directory",'missing_library':r'(?i)error while loading shared libraries','permission':r'(?i)permission denied|operation not permitted','invalid_option':r'(?i)unknown option|unrecognized option|invalid.*parameter','kvm':r'(?i)kvm.*(not usable|not installed|failed|denied)','graphics':r'(?i)(gpu|vulkan|egl|opengl).*(failed|error|unsupported)','adb_transport':r'(?i)device (offline|unauthorized|not found)|no devices/emulators found'}
 return {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'recognized_classes':sorted(k for k,v in markers.items() if re.search(v,sample))}
def parse_runtime_identity(data):
 # Startup INFO is emitted by the actual launched emulator process. Version
 # and build ID must both match the official archived package, with no ambiguity.
 text=data.decode('utf-8','replace')
 lines=[x for x in text.splitlines() if 'Android emulator version' in x];entries=[re.search(r'Android emulator version ([0-9.]+) \(build_id ([0-9]+)\)(?:[ \t]|$)',x) for x in lines]
 need(entries and all(entries),'actual boot emulator identity line malformed or absent');entries=[x.groups() for x in entries]
 need(set(entries)<= {(EMULATOR_REV,EMULATOR_BUILD),(EMULATOR_REV+'.0',EMULATOR_BUILD)},'actual boot emulator version/build absent or mismatched')
 return {'revision':EMULATOR_REV,'build_id':EMULATOR_BUILD,'reported_versions':sorted({x[0] for x in entries})}
class Real:
 def __init__(self,sdk,manager,root,budget):
  self.sdk=sdk;self.em=sdk/'emulator/emulator';self.adb=sdk/'platform-tools/adb';self.manager=manager;self.root=root;self.deadline=time.monotonic()+budget;self.proc=None;self.identity=None;self.avd_dir=None;self.ini=None;self.log=None;self.events=[];self.adb_server=False
  self.avd_home=root/'avd';self.home=root/'home';self.avd_home.mkdir(mode=0o700);self.home.mkdir(mode=0o700);self.env=dict(os.environ);self.env.update(HOME=str(self.home),ANDROID_USER_HOME=str(self.home/'.android'),ANDROID_EMULATOR_HOME=str(self.home/'.android'),ANDROID_AVD_HOME=str(self.avd_home),ANDROID_HOME=str(sdk),ANDROID_SDK_ROOT=str(sdk),ADB_SERVER_PORT='5037',ANDROID_ADB_SERVER_PORT='5037');self.env.pop('ADB_SERVER_SOCKET',None);self.env.pop('ADB_VENDOR_KEYS',None)
 def remain(self,upper=30):
  q=self.deadline-time.monotonic();need(q>=1,'benchmark wall budget exhausted');return min(upper,q)
 def run(self,argv,timeout=15,check=True,input_bytes=None,merge=False):
  # Commands output only synthetic identities; never echo arguments or process environment.
  phase=command_phase(argv)
  try:p=subprocess.run([str(x) for x in argv],input=input_bytes,capture_output=True,timeout=self.remain(timeout),env=self.env)
  except subprocess.TimeoutExpired as e:
   if check:
    self.events.append({'phase':'command_failure','command':phase,'timeout':True,'diagnostics':diagnostics((e.stdout or b'')+(e.stderr or b''))})
    raise Stop('bounded local command timed out: '+phase) from e
   return -1,''
  need(len(p.stdout)+len(p.stderr)<=2*1024*1024,'local command output oversized: '+phase)
  if check and p.returncode!=0:
   self.events.append({'phase':'command_failure','command':phase,'exit_status':p.returncode,'diagnostics':diagnostics(p.stdout+p.stderr)})
   raise Stop('local command failed: '+phase+' exit='+str(p.returncode))
  return p.returncode,(p.stdout+(p.stderr if merge else b'')).decode('utf-8','strict').replace('\r','')
 def preflight(self):
  start=time.monotonic()
  need(os.uname().machine=='x86_64' and {n for _,n in socket.if_nameindex()}=={'lo'},'loopback-only x86_64 namespace required')
  need(self.em.is_file() and self.adb.is_file() and self.manager.is_file(),'SDK prerequisite absent')
  ep=props(self.sdk/'emulator/source.properties');im=props(self.sdk/'system-images/android-30/google_apis/x86_64/source.properties');need(ep.get('Pkg.Revision')==EMULATOR_REV and im.get('Pkg.Revision')==IMAGE_REV and im.get('AndroidVersion.ApiLevel')=='30' and im.get('SystemImage.Abi')=='x86_64' and im.get('SystemImage.TagId')=='google_apis','SDK package revision/image identity mismatch')
  with open('/dev/kvm','rb+',buffering=0) as k:need(fcntl.ioctl(k,0xae00,0)==12,'KVM ioctl version failed')
  self.events.append({'phase':'preflight_sdk_namespace_kvm','emulator_revision_metadata':EMULATOR_REV,'image_revision':IMAGE_REV,'kvm_ioctl_12':True,'network_interfaces':['lo']})
  # The separately qualified -accel-check/-help-gpu launch path is retained.
  # The actual version/build gate belongs to every production boot, not a
  # separate QEMU version command that can take a different launcher path.
  _,v=self.run([self.em,'-accel-check'],timeout=15,merge=True);ok=re.search(r'(?m)^KVM \(version 12\) is installed and usable\.$',v) is not None;self.events.append({'phase':'preflight_accel_check','exit_status':0,'kvm_usable':ok,'diagnostics':diagnostics(v.encode())});need(ok,'actual KVM acceleration unsupported')
  _,v=self.run([self.em,'-help-gpu'],timeout=15,merge=True);ok=re.search(r'(?m)^\s*swangle\s+->',v) is not None;self.events.append({'phase':'preflight_help_gpu','exit_status':0,'swangle_help':ok,'diagnostics':diagnostics(v.encode())});need(ok,'actual swangle unsupported')
  self.run([self.adb,'start-server'],timeout=20);self.adb_server=True;need(not self.devices(),'preexisting ADB device')
  self.events.append({'phase':'preflight','emulator_revision_metadata':EMULATOR_REV,'image_revision':IMAGE_REV,'actual_boot_version_required':True,'kvm_ioctl_12':True,'swangle_help':True,'network_interfaces':['lo'],'seconds':time.monotonic()-start})
 def devices(self):
  _,s=self.run([self.adb,'devices'],timeout=7);ls=[x.strip() for x in s.splitlines() if x.strip()];need(ls and ls[0]=='List of devices attached','ADB list invalid');rows=[]
  for x in ls[1:]:
   a=x.split();need(len(a)==2,'ADB device row invalid');rows.append(tuple(a))
  need(len({x[0] for x in rows})==len(rows),'duplicate ADB serial');return rows
 def host(self):
  need(self.proc is not None and self.proc.poll() is None and self.identity is not None,'emulator process exited');need(self.proc.pid==self.identity.pid and process_ticks(self.proc.pid)==self.identity.start_ticks,'host PID was reused');return self.identity
 def cmd(self,h,*args,timeout=15,check=True):need(self.host()==h,'wrong live host');return self.run([self.adb,'-s',SERIAL,*args],timeout=timeout,check=check)
 def boot(self,tag):
  need(self.proc is None and not self.devices() and re.fullmatch('cold[1-5]|warm',tag),'prior emulator or invalid boot tag');start=time.monotonic();name='lab_'+tag+'_'+secrets.token_hex(6);self.avd_dir=self.avd_home/(name+'.avd');self.ini=self.avd_home/(name+'.ini');need(not self.avd_dir.exists() and not self.ini.exists(),'stale AVD directory')
  self.run([self.manager,'create','avd','--name',name,'--package',IMAGE,'--path',self.avd_dir],timeout=40,input_bytes=b'no\n');need(self.avd_dir.is_dir() and self.ini.is_file(),'fresh AVD create failed')
  cfg=self.avd_dir/'config.ini';q=props(cfg);q.update({'hw.gpu.enabled':'yes','hw.gpu.mode':'swangle','hw.ramSize':'3072','hw.cpu.ncore':'2','hw.lcd.width':'720','hw.lcd.height':'1280','hw.lcd.density':'320','hw.sdCard':'no','hw.camera.front':'none','hw.camera.back':'none','hw.keyboard':'no','showDeviceFrame':'no','disk.dataPartition.size':'3G'});cfg.write_text(''.join(f'{k}={v}\n' for k,v in sorted(q.items())))
  need(not (self.avd_dir/'snapshots').exists() and not (self.avd_dir/'sdcard.img').exists(),'fresh AVD includes saved snapshot/SD data');self.events.append({'phase':'create_avd','tag':tag,'seconds':time.monotonic()-start,'config_sha256':sha_file(cfg)})
  args=[self.em,'-avd',name,'-port','5554','-no-window','-no-audio','-no-boot-anim','-no-metrics','-no-snapshot-load','-no-snapshot-save','-wipe-data','-gpu','swangle','-feature','-Vulkan','-accel','on','-cores','2','-memory','3072','-camera-front','none','-camera-back','none']
  log_path=self.root/(name+'.log');self.log=log_path.open('wb');self.proc=subprocess.Popen([str(x) for x in args],stdout=self.log,stderr=subprocess.STDOUT,env=self.env,start_new_session=True);self.identity=Host(self.proc.pid,process_ticks(self.proc.pid),name).validate()
  try:
   self.ready(self.identity,'cold_boot',120)
   # Startup identity is checked before observing or installing any fixture.
   with log_path.open('rb') as f:data=f.read(2*1024*1024+1)
   need(len(data)<=2*1024*1024,'actual boot diagnostic output oversized')
   ident=parse_runtime_identity(data)
   self.events.append({'phase':'actual_boot_identity','tag':tag,**ident,'diagnostics':diagnostics(data)})
  except Exception:
   with log_path.open('rb') as f:data=f.read(2*1024*1024)
   self.events.append({'phase':'cold_boot_failure','tag':tag,'exit_status':self.proc.poll(),'diagnostics':diagnostics(data)})
   raise
  self.events.append({'phase':'cold_boot_total','tag':tag,'seconds':time.monotonic()-start});return self.identity
 def ready(self,h,phase,limit):
  t=time.monotonic();stop=min(self.deadline,t+limit);attempts=0
  while time.monotonic()<stop:
   self.host();attempts+=1;rows=self.devices();need(all(x[0]==SERIAL for x in rows) and len(rows)<=1,'unexpected ADB device during bootstrap')
   if rows==[(SERIAL,'device')]:
    rc,x=self.cmd(h,'shell','getprop','sys.boot_completed',timeout=5,check=False)
    if rc==0 and x.strip()=='1':
     rc,x=self.cmd(h,'shell','pm list packages --user 0',timeout=8,check=False)
     if rc==0 and 'package:android' in x.splitlines():self.events.append({'phase':phase,'readiness_seconds':time.monotonic()-t,'readiness_attempts':attempts,'read_only_retries':attempts-1});return
   time.sleep(min(2,max(0,stop-time.monotonic())))
  raise Stop('bounded ADB/bootstrap readiness failed')
 def observe(self,h):
  need(self.devices()==[(SERIAL,'device')],'not exact ready ADB device');_,n=self.cmd(h,'emu','avd','name');need(console_ok(n)==[h.avd],'AVD console identity mismatch');_,s=self.cmd(h,'shell',OBSERVE,timeout=25);return parse_observation(s,h.avd)
 def snapshot_save(self,h,name):
  need(re.fullmatch('clean_[a-f0-9]{32}',name),'snapshot tag invalid');_,s=self.cmd(h,'emu','avd','snapshot','list');need(snapshot_name_count(console_ok(s),name)==0,'stale named snapshot');t=time.monotonic();_,s=self.cmd(h,'emu','avd','snapshot','save',name,timeout=65);console_ok(s);_,s=self.cmd(h,'emu','avd','snapshot','list');need(snapshot_name_count(console_ok(s),name)==1,'saved snapshot not uniquely listed');self.events.append({'phase':'snapshot_save','seconds':time.monotonic()-t,'attempts':1})
 def snapshot_load(self,h,name):
  t=time.monotonic();_,s=self.cmd(h,'emu','avd','snapshot','list');need(snapshot_name_count(console_ok(s),name)==1,'snapshot missing or ambiguous');_,s=self.cmd(h,'emu','avd','snapshot','load',name,timeout=65);console_ok(s);self.ready(h,'snapshot_restore_ready',65);self.events.append({'phase':'snapshot_load','seconds':time.monotonic()-t,'attempts':1})
 def run_case(self,h,fixture,nonce):
  fixture.validate();pkg=fixture.package;need(pkg in PACKAGES and re.fullmatch('[a-f0-9]{32}',nonce),'fixture operation scope invalid');t=time.monotonic();_,s=self.cmd(h,'install',str(fixture.apk),timeout=45);need(s.strip().splitlines()[-1]=='Success','fixture install failed');_,s=self.cmd(h,'shell','pm path '+pkg,timeout=10);ls=s.strip().splitlines();need(len(ls)==1 and re.fullmatch(r'package:/data/app/[A-Za-z0-9._~+/@=-]+/base\.apk',ls[0]),'exact installed base APK path unavailable');path=ls[0].removeprefix('package:');_,s=self.cmd(h,'shell','sha256sum '+path);need(s.strip().split()[0]==fixture.sha256,'installed APK differs from exact signed fixture');self.events.append({'phase':'install_and_hash','case':fixture.case,'seconds':time.monotonic()-t,'attempts':1})
  _,s=self.cmd(h,'shell',"run-as "+pkg+" sh -c 'test ! -e files/marker.txt && test ! -e files/result.json && test ! -e shared_prefs/probe.xml && echo CLEAN'");need(s.strip()=='CLEAN','fixture sandbox data dirty before launch')
  t=time.monotonic();_,s=self.cmd(h,'shell',f'am start -W -n {pkg}/{fixture.activity} --es nonce {nonce}',timeout=30);need(re.search(r'(?m)^Status: ok$',s) is not None,'fixture launch not confirmed');stop=min(self.deadline,t+45);attempts=0;r=None
  while time.monotonic()<stop:
   attempts+=1;rc,s=self.cmd(h,'shell','run-as '+pkg+' cat files/result.json',timeout=5,check=False)
   if rc==0:
    try:r=json.loads(s)
    except json.JSONDecodeError:r=None
    if r is not None:break
   time.sleep(min(1,max(0,stop-time.monotonic())))
  need(isinstance(r,dict) and r.get('ok') is True,'fixture no accepted fresh GLES result');need(set(r)=={'ok','nonce','package','first_run_clean','counter','center_red','corner_blue','gl_error','renderer','vendor','version'},'fixture result schema differs');_,marker=self.cmd(h,'shell','run-as '+pkg+' cat files/marker.txt');need(marker.strip()==nonce,'synthetic private marker mismatch');_,pr=self.cmd(h,'shell','run-as '+pkg+' cat shared_prefs/probe.xml');root=ET.fromstring(pr);need(root.tag=='map' and len(root)==1 and root[0].tag=='int' and root[0].attrib=={'name':'counter','value':'1'},'synthetic private preference mismatch')
  _,s=self.cmd(h,'shell',f"printf '%s' {nonce} > /data/local/tmp/avd-lab-{nonce} && cat /data/local/tmp/avd-lab-{nonce}");need(s.strip()==nonce,'synthetic dirty marker not verified');self.events.append({'phase':'fixture_probe','case':fixture.case,'seconds':time.monotonic()-t,'result_read_attempts':attempts,'read_only_retries':attempts-1,'launch_attempts':1})
  return CaseResult(r['package'],r['nonce'],fixture.sha256,True,r['first_run_clean'],r['counter'],marker.strip(),True,r['center_red'],r['corner_blue'],r['gl_error'],r['renderer'],r['vendor'],r['version'])
 def close(self,h):
  need(self.host()==h,'cleanup identity mismatch');t=time.monotonic();self.cmd(h,'emu','kill',timeout=10,check=False)
  try:self.proc.wait(timeout=min(15,self.remain(15)))
  except subprocess.TimeoutExpired:self.stop_exact_process(h)
  need(self.proc.poll() is not None,'emulator process not stopped');self.log.close();self.proc=None;self.identity=None;self.log=None;stop=min(self.deadline,time.monotonic()+15)
  while time.monotonic()<stop:
   if not self.devices():break
   time.sleep(1)
  else:raise Stop('ADB transport remained after close; no next boot')
  need(self.avd_dir is not None and self.avd_dir.parent==self.avd_home and self.ini.parent==self.avd_home,'AVD cleanup scope');shutil.rmtree(self.avd_dir);self.ini.unlink();self.avd_dir=None;self.ini=None;self.events.append({'phase':'close_and_discard','seconds':time.monotonic()-t})
 def stop_exact_process(self,h):
  if self.proc is None or self.proc.poll() is not None:return
  need(self.proc.pid==h.pid and process_ticks(h.pid)==h.start_ticks,'cleanup process reused; refuse arbitrary kill');os.killpg(h.pid,signal.SIGTERM)
  try:self.proc.wait(timeout=10)
  except subprocess.TimeoutExpired:
   need(process_ticks(h.pid)==h.start_ticks,'cleanup PID changed');os.killpg(h.pid,signal.SIGKILL);self.proc.wait(timeout=10)
 def cleanup(self):
  if self.proc is not None:
   if self.proc.poll() is None:
    need(self.identity is not None,'cleanup identity missing');self.stop_exact_process(self.identity)
   if self.log:self.log.close()
  if self.adb_server:subprocess.run([str(self.adb),'kill-server'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10,env=self.env)
  # Loopback namespace contains only this lab. A live console/ADB server after cleanup is a blocker.
  for port in (5037,5554,5555):
   with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as conn:
    conn.settimeout(1);need(conn.connect_ex(('127.0.0.1',port))!=0,'local transport remained after cleanup')

def load_fixtures(d):
 r=json.loads((d/'fixtures.json').read_text());need(r['schema']=='synthetic-avd-fixtures-v1' and r['keys_retained'] is False and r['runtime_tested'] is False and len(r['fixtures'])==5,'fixture receipt invalid');out=[]
 for x in r['fixtures']:
  need(x['signature_v2_v3_verified'] is True and x['no_permissions'] is True and x['no_native_libraries'] is True,'fixture proof invalid');out.append(Fixture(x['case'],x['package'],x['activity'],d/x['apk'],x['sha256'],x['bytes'],x['dex_sha256'],x['cert_sha256']).validate())
 return out

def main():
 p=argparse.ArgumentParser();p.add_argument('--sdk-root',type=pathlib.Path,required=True);p.add_argument('--avdmanager',type=pathlib.Path,required=True);p.add_argument('--fixtures',type=pathlib.Path,required=True);p.add_argument('--work',type=pathlib.Path,required=True);p.add_argument('--cases',type=int,choices=(2,5),default=2);p.add_argument('--order',choices=('cold-first','warm-first'),default='cold-first');p.add_argument('--budget-seconds',type=int,default=720);p.add_argument('--reviewed-qualified-synthetic-lab',action='store_true');a=p.parse_args();need(a.reviewed_qualified_synthetic_lab and os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('RUNNER_ARCH')=='X64','reviewed standard hosted synthetic scope required');event=json.loads(pathlib.Path(os.environ['GITHUB_EVENT_PATH']).read_text());need(event['repository']['private'] is False,'public standard runner only');need(120<=a.budget_seconds<=780 and not a.work.exists(),'bounded fresh work directory');a.work.mkdir(mode=0o700);process_start=time.monotonic();b=Real(a.sdk_root.resolve(),a.avdmanager.resolve(),a.work.resolve(),a.budget_seconds);report=None;clean=False
 try:
  b.preflight();bench=Bench(b,load_fixtures(a.fixtures.resolve()),a.cases);report=bench.run(a.order)
 except Exception as e:report={'schema':'synthetic-avd-clean-queue-v1','passed':False,'error':type(e).__name__+': '+str(e)[:250],'measured_speedup':None,'measured_savings_fraction':None,'raw_game_assets':0,'gold_credit':0}
 finally:
  try:b.cleanup();clean=True
  except Exception:clean=False
 report['host_cleanup_verified']=clean;report['backend_events']=b.events;report['benchmark_process_seconds']=time.monotonic()-process_start;report['fixture_manifest_sha256']=sha_file(a.fixtures.resolve()/'fixtures.json');report['common_sdk_setup_included_in_arm_ratio']=False
 if not clean:report.update(passed=False,measured_speedup=None,measured_savings_fraction=None,measured_seconds_saved=None,error='cleanup unconfirmed')
 print('SYNTHETIC_LAB_RESULT '+json.dumps(report,sort_keys=True));sys.exit(0 if report['passed'] and clean else 2)
if __name__=='__main__':main()
