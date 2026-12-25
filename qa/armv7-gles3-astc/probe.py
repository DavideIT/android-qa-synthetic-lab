#!/usr/bin/env python3
"""Actual generic API30 KVM ARMv7 GLES3 ASTC proof, precise forced install/cleanup diagnostics."""
import argparse,dataclasses,hashlib,json,pathlib,re,socket,struct,subprocess,time,zipfile,sys
import verify32,verify_gpu
SERIAL='emulator-5556';MODE='swiftshader'
@dataclasses.dataclass(frozen=True)
class Case:
 name:str;abi:str;abi_prop:str;pkg:str;tag:str;ok:str;bad:str;lib:str;elf_class:int;machine:int
ARM32=Case('arm32','armeabi-v7a','ro.product.cpu.abilist32','org.synthetic.arm32probe','SyntheticArm32Probe','ARM32_JNI_OK token=47513731','ARM32_JNI_FAIL','lib/armeabi-v7a/libsyntheticarmprobe.so',1,40)
CASES=(ARM32,)
def need(x,msg):
 if not x:raise RuntimeError(msg)
def pin(f):
 with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
def local_apk(f,c):
 need(f.is_file() and not f.is_symlink(),'exact fixture required')
 with zipfile.ZipFile(f) as z:
  need(z.testzip() is None,'fixture CRC');libs=[n for n in z.namelist() if n.startswith('lib/') and n.endswith('.so')]
  need(libs==[c.lib],'fixture must contain only requested ABI')
  b=z.read(c.lib);need(b[:6]==b'\x7fELF'+bytes((c.elf_class,1)) and struct.unpack_from('<HH',b,16)==(3,c.machine),'native ELF ABI mismatch')
 return {'apk_sha256':pin(f),'apk_bytes':f.stat().st_size,'lib_sha256':hashlib.sha256(b).hexdigest(),'abi_only':c.abi,'elf_class':c.elf_class,'elf_machine':c.machine}
BASE_KEYS=('boot_id','android_id','user','packages','all_packages','size','density','config','rotation','auto_rotation','font_scale')
def same_clean(a,b):
 return not a['packages'] and not a['all_packages'] and not b['packages'] and not b['all_packages'] and all(a[k]==b[k] for k in BASE_KEYS)
def baseline_diff(a,b):
 # Public synthetic telemetry permits field names only, never raw IDs, hashes, byte lengths or settings.
 return sorted(k for k in BASE_KEYS if a[k]!=b[k])
IDENTITY_KEYS=('boot_id','android_id','user')
IMMUTABLE_KEYS=IDENTITY_KEYS+('packages','all_packages','size','density')
def identity_status(r):
 pending=[];invalid=[]
 for k,pattern in (('boot_id',r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}'),('android_id',r'[a-f0-9]{16}'),('user',r'0')):
  v=r[k]
  if type(v) is str and re.fullmatch(pattern,v):continue
  if type(v) is str and v in ('','null'):pending.append(k)
  else:invalid.append(k)
 return pending,invalid
def startup_diagnostic(status,phase,attempt,pending=(),invalid=(),changed=()):
 # Only predeclared field names and bounded status. No IDs, hashes or values.
 need(status in ('waiting_identity','hard_rejected','observing','admitted','expired') and phase in ('preprofile','postprofile','postbaseline') and 1<=attempt<=12,'invalid diagnostic status')
 for seq in (pending,invalid,changed):need(set(seq)<=set(BASE_KEYS),'invalid diagnostic field')
 print('SYNTHETIC_API30_IDENTITY_STATUS '+json.dumps({'status':status,'phase':phase,'attempt':attempt,'pending_fields':list(pending),'invalid_fields':list(invalid),'changed_fields':list(changed)},sort_keys=True),flush=True)
def stream_evidence(data,allow):
 text=data.decode('utf-8','replace')
 lines=[x.strip() for x in text.splitlines() if x.strip()]
 known=[x for x in lines if x in allow]
 unsafe=[x for x in lines if x not in allow]
 return {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'recognized_lines':known[:20],'recognized_line_count':len(known),'success_line_count':known.count('Success'),'other_line_count':len(unsafe),'other_line_sha256':[hashlib.sha256(x.encode()).hexdigest() for x in unsafe[:12]],'failure_codes':sorted(set(re.findall(r'\b(?:INSTALL_FAILED|INSTALL_PARSE_FAILED|DELETE_FAILED)_[A-Z0-9_]+\b',text)))[:20]}
def command_receipt(proc,allow):
 a=stream_evidence(proc.stdout,allow);b=stream_evidence(proc.stderr,allow)
 ok=(proc.returncode==0 and a['success_line_count']+b['success_line_count']==1 and a['other_line_count']==0 and b['other_line_count']==0 and not a['failure_codes'] and not b['failure_codes'])
 return {'exit_status':proc.returncode,'stdout':a,'stderr':b,'exact_success_response':ok}
def package_lines(response):
 lines=[x.strip() for x in response.splitlines() if x.strip()]
 need(len(lines)==len(set(lines)) and all(re.fullmatch(r'package:[A-Za-z0-9_.]+',x) for x in lines),'package inventory malformed')
 return set(lines)
def path_status(proc):
 out=proc.stdout.decode('utf-8','replace').strip();err=proc.stderr.decode('utf-8','replace').strip()
 if proc.returncode==1 and not out and not err:return 'absent'
 if proc.returncode==0 and not err and re.fullmatch(r'package:/data/app/[A-Za-z0-9_+=./~-]+/base\.apk',out):return 'present'
 return 'unknown'
def feature_inventory(text):
 features=text.splitlines()
 need(features and len(set(features))==len(features) and all(re.fullmatch(r'feature:[A-Za-z0-9._:=+-]+',x) for x in features),'malformed feature inventory')
 vulkan=[x for x in features if 'vulkan' in x.lower()]
 versions=[x for x in features if x.startswith('feature:reqGlEsVersion=')]
 need(len(versions)==1 and re.fullmatch(r'feature:reqGlEsVersion=0x[0-9a-fA-F]+',versions[0]) and int(versions[0].split('=')[1],16)>=0x30000,'GLES3 not advertised')
 return {'vulkan_features_absent':not vulkan,'vulkan_feature_count':len(vulkan),'gles3_advertised':True}
def feature_guard(text):
 r=feature_inventory(text);need(r['vulkan_features_absent'],'Vulkan still advertised');return True
def summary(row,clean,host):
 capability=bool(row.get('capability_checks_passed') is True and row.get('native_jni') is True and row.get('synthetic_ui') is True and row.get('synthetic_gpu') is True and clean)
 fallback=bool(capability and host.get('vulkan_features_absent') is True and row.get('native_vulkan_absence_code') in (1,2,3))
 return {'schema':'synthetic-api30-armv7-gles3-astc-v2','sdk_api':30,'gpu_mode':MODE,'vulkan_profile_disabled':fallback,'arm32':row,'passed':fallback,'gles3_astc_capability_pass':capability,'fallback_admission_pass':fallback,'strict_clean_after':clean,'one_boot':True,'application_credit':0,'raw_game_assets':False}
class Real:
 def __init__(self,tmp,adb):
  self.tmp=tmp;self.adb=adb;self.deadline=time.monotonic()+540;self.namespace_verified=False;self.profile_written=False;self.feature_status=None
 def proc(self,*a,timeout=12):
  remain=self.deadline-time.monotonic();need(remain>1,'proof time exhausted')
  p=subprocess.run([str(self.adb),'-s',SERIAL,*map(str,a)],capture_output=True,timeout=min(timeout,remain))
  need(len(p.stdout)+len(p.stderr)<=10_000_000,'ADB output too large');return p
 def run(self,*a,timeout=12,check=True,raw=False):
  try:p=self.proc(*a,timeout=timeout)
  except subprocess.TimeoutExpired:
   if not check:return -1,b'' if raw else ''
   raise RuntimeError('bounded adb timeout: '+str(a[0]))
  if check:need(p.returncode==0,'ADB failed: '+str(a[0])+':'+str(a[1] if len(a)>1 else '')+' rc='+str(p.returncode))
  return p.returncode,p.stdout if raw else (p.stdout+p.stderr).decode('utf-8','replace').strip()
 def text(self,*a,**kw):return self.run(*a,**kw)[1]
 def gate(self):
  need({x for _,x in socket.if_nameindex()}=={'lo'},'loopback only');self.namespace_verified=True
  for family in ('-4','-6'):
   routes=json.loads(subprocess.check_output(['ip','-j',family,'route','show','table','all'],timeout=3));need(all(r.get('dev')=='lo' for r in routes),'non-loopback route')
  devices=self.text('devices').splitlines();need(devices and devices[0]=='List of devices attached' and [tuple(l.split())for l in devices[1:]if l.strip()]==[(SERIAL,'device')] and self.text('get-serialno')==SERIAL and self.text('get-state')=='device','sole exact synthetic guest serial')
  need(self.text('shell','getprop','ro.build.version.sdk')=='30' and self.text('shell','getprop','ro.product.cpu.abi')=='x86_64' and self.text('shell','getprop','sys.boot_completed')=='1','API30/x64 boot gate')
  need(self.text('shell','getprop','ro.dalvik.vm.native.bridge') not in ('','0'),'native bridge absent')
  features=feature_inventory(self.text('shell','pm','list','features'))
  if self.feature_status is None:
   self.feature_status=features;print('SYNTHETIC_API30_PM_FEATURES '+json.dumps(features,sort_keys=True),flush=True)
  need(self.feature_status==features,'synthetic PM feature summary drift')
  return {**features,'namespace_loopback':True,'api':30,'primary_abi':'x86_64','bridge':True,'abilist64':self.text('shell','getprop','ro.product.cpu.abilist64').split(','),'abilist32':[x for x in self.text('shell','getprop','ro.product.cpu.abilist32').split(',') if x]}
 def sample_baseline(self,phase="preprofile"):
  self.gate()
  q={'boot_id':('cat','/proc/sys/kernel/random/boot_id'),'android_id':('settings','--user','0','get','secure','android_id'),'user':('am','get-current-user'),'packages':('pm','list','packages','-3','--user','0'),'all_packages':('pm','list','packages','-3','-u','--user','0'),'size':('wm','size'),'density':('wm','density'),'config':('am','get-config'),'rotation':('settings','--user','0','get','system','user_rotation'),'auto_rotation':('settings','--user','0','get','system','accelerometer_rotation'),'font_scale':('settings','--user','0','get','system','font_scale')}
  r={k:self.text('shell',*v) for k,v in q.items()}
  need(r['size'].splitlines() and r['density'].splitlines() and r['size'].splitlines()[-1].split(':')[-1].strip()=='720x1280' and r['density'].splitlines()[-1].split(':')[-1].strip()=='300','exact view')
  need(not package_lines(r['packages']) and not package_lines(r['all_packages']),'initial or postcase synthetic guest package residue')
  self.gate() # Closing namespace and exact boot/serial authority.
  end={k:self.text('shell',*q[k]) for k in IDENTITY_KEYS};pending,invalid=identity_status(r);close_pending,close_invalid=identity_status(end)
  drift=[k for k in IDENTITY_KEYS if k not in pending and k not in invalid and end[k]!=r[k]]
  if invalid or close_invalid or drift:
   startup_diagnostic('hard_rejected',phase,1,pending=sorted(set(pending+close_pending)),invalid=sorted(set(invalid+close_invalid)),changed=drift);raise RuntimeError('synthetic identity changed within sample')
  need(not self.text('shell',*q['packages']) and not self.text('shell',*q['all_packages']),'synthetic guest package residue after sample')
  return r
 def baseline(self,phase='postbaseline'):
  r=self.sample_baseline(phase);pending,invalid=identity_status(r)
  if pending or invalid:startup_diagnostic('hard_rejected',phase,1,pending,invalid);raise RuntimeError('guest identity invalid after baseline')
  return r
 def establish_profile(self,settled):
  need(self.namespace_verified and not self.profile_written,'synthetic profile write scope/one-shot')
  base=self.baseline();need(same_clean(settled,base),'synthetic guest changed after initial configuration settled')
  # One supported Android system-settings profile initialization in empty
  # synthetic guest only, before any APK installation. Never rewrite after freeze.
  self.profile_written=True
  self.text('shell','settings','--user','0','put','system','accelerometer_rotation','0')
  self.text('shell','settings','--user','0','put','system','user_rotation','0')
  self.text('shell','settings','--user','0','put','system','font_scale','1.0')
  rot=self.text('shell','settings','--user','0','get','system','user_rotation')
  auto=self.text('shell','settings','--user','0','get','system','accelerometer_rotation')
  font=self.text('shell','settings','--user','0','get','system','font_scale');need(rot=='0' and auto=='0' and font=='1.0','synthetic rotation/font profile readback differs')
  return {'synthetic_empty_guest_profile_only':True,'one_shot_profile_initialization':True,'writes':3,'user':0,'user_rotation':rot,'accelerometer_rotation':auto,'font_scale':font,'no_game_installed':True}
 def pid(self,c):return self.text('shell','pidof',c.pkg,check=False)
 def focus(self,c,activity):
  txt=self.text('shell','dumpsys','activity','activities');return any(c.pkg+'/' in x and activity in x for x in txt.splitlines() if 'mResumedActivity' in x or 'topResumedActivity' in x)
 def inspect_package(self,c):
  p='package:'+c.pkg
  installed=package_lines(self.text('shell','pm','list','packages','-3','--user','0'))
  known=package_lines(self.text('shell','pm','list','packages','-3','-u','--user','0'))
  need(installed<=known,'installed inventory not subset of all-known packages')
  q=self.proc('shell','pm','path','--user','0',c.pkg)
  path=path_status(q)
  return {'installed':p in installed,'known':p in known,'path':path,'path_evidence':{'exit_status':q.returncode,'stdout':stream_evidence(q.stdout,set()),'stderr':stream_evidence(q.stderr,set())},'unrelated_installed_count':len(installed-{p}),'unrelated_known_count':len(known-{p})}
 def install(self,c,f,expected,result):
  prior=self.inspect_package(c);result['package_before_install']=prior
  need(not prior['installed'] and not prior['known'] and prior['path']=='absent' and prior['unrelated_installed_count']==prior['unrelated_known_count']==0,'fixture not independently absent before install')
  # Explicit full streamed APK install (official ADB option), no default incremental
  # path, retry, downgrade, patch or ABI fallback.
  p=self.proc('install','--streaming','--abi',c.abi,'--user','0',f,timeout=60)
  rec=command_receipt(p,{'Performing Streamed Install','Success'});result['install_command_receipt']=rec
  need(rec['exact_success_response'],'forced ABI streamed install response rejected')
  post=self.inspect_package(c);result['package_after_install']=post
  need(post['installed'] and post['known'] and post['path']=='present' and post['unrelated_installed_count']==post['unrelated_known_count']==0,'installed package presence mismatch')
  dp=self.text('shell','dumpsys','package',c.pkg);need(re.search(r'\bprimaryCpuAbi='+re.escape(c.abi)+r'(?:\s|$)',dp),'installed primary ABI mismatch')
  paths=self.text('shell','pm','path','--user','0',c.pkg).splitlines();need(len(paths)==1 and re.fullmatch(r'package:/data/app/[A-Za-z0-9_+=./~-]+/base\.apk',paths[0]),'exact installed base path')
  got=self.text('shell','sha256sum',paths[0].removeprefix('package:')).split()[0];need(got==expected,'installed fixture byte SHA mismatch')
  return got
 def launch(self,c,activity):
  out=self.text('shell','am','start','-W','-n',c.pkg+'/'+activity,timeout=35);need(re.search(r'(?m)^Status: ok$',out),'synthetic app launch not confirmed')
 def wait_marker(self,c,tag,good,bad,expected_pid=None):
  end=min(self.deadline,time.monotonic()+22);pid=expected_pid;attempts=0
  while time.monotonic()<end:
   attempts+=1;v=self.pid(c)
   if re.fullmatch('[0-9]+',v):
    if pid is not None:need(v==pid,'fixture process identity changed')
    pid=v;log=self.text('logcat','-d','--pid='+pid,'-s',tag+':I','*:S',check=False,timeout=5)
    need(bad not in log,'synthetic native or GLES failure marker')
    if good in log:return pid,attempts
   time.sleep(1)
  raise RuntimeError('synthetic marker absent')
 def capture(self,c,path,pid,activity):
  need(self.pid(c)==pid and self.focus(c,activity),'fixture focus/PID before capture')
  raw=self.run('exec-out','screencap','-p',raw=True,timeout=10)[1]
  need(self.pid(c)==pid and self.focus(c,activity),'fixture focus/PID after capture')
  path.write_bytes(raw)
 def cleanup(self,c,result):
  pre=self.inspect_package(c);result['package_before_cleanup']=pre
  need(pre['unrelated_installed_count']==pre['unrelated_known_count']==0,'unrelated app in cleanup inventory')
  if not pre['installed'] and not pre['known'] and pre['path']=='absent':
   result['uninstall_skipped']='independently_proven_package_absent'
  else:
   need(pre['known'] or pre['installed'] or pre['path']=='present','unknown package state; refuse uninstall')
   p=self.proc('uninstall',c.pkg,timeout=35);rec=command_receipt(p,{'Success'});result['uninstall_command_receipt']=rec
   # Uninstall response alone cannot certify cleanup; prove package vanished.
   need(rec['exact_success_response'],'synthetic uninstall response rejected')
  post=self.inspect_package(c);result['package_after_cleanup']=post
  need(not post['installed'] and not post['known'] and post['path']=='absent' and post['unrelated_installed_count']==post['unrelated_known_count']==0,'fixture residue or contradictory package absence')
  return True
 def one(self,c,base,host):
  root=self.tmp/'evidence'/c.name;root.mkdir(mode=0o700)
  f=self.tmp/'probe'/'arm32-probe.apk'
  result={'case':c.name,'abi':c.abi,'passed':False,'capability_checks_passed':False,'native_jni':False,'synthetic_ui':False,'synthetic_gpu':False,'cleanup':False,'application_credit':0}
  start=time.monotonic()
  try:
   before=self.baseline();result['pre_case_changed_fields']=baseline_diff(base,before);need(same_clean(base,before),'pre-case cleanliness identity mismatch')
   result['local_fixture']=local_apk(f,c)
   if c.abi not in host['abilist32']:
    result['reason']='ABI_NOT_ADVERTISED_BY_API30';return result
   result['installed_sha256']=self.install(c,f,result['local_fixture']['apk_sha256'],result);result['forced_primary_abi']=c.abi
   self.text('logcat','-c');self.launch(c,'.MainActivity');pid,attempts=self.wait_marker(c,c.tag,c.ok,c.bad);need(self.focus(c,'MainActivity'),'JNI UI focus')
   native_log=self.text('logcat','-d','--pid='+pid,'-s',c.tag+':I','*:S');codes=re.findall(r'ARM32_VULKAN_PROBE code=(-[1-5]|[123])(?:\s|$)',native_log);need(len(codes)==1,'native Vulkan diagnostic missing or contradictory');result['native_vulkan_probe_code']=int(codes[0]);result['native_vulkan_absence_code']=int(codes[0]) if int(codes[0]) in (1,2,3) else None
   result['native_jni']=True;result['jni_token']=c.ok.split('=')[-1];result['jni_read_polls']=attempts
   self.text('shell','uiautomator','dump','/data/local/tmp/synthetic_probe.xml',timeout=15);xml=self.run('exec-out','cat','/data/local/tmp/synthetic_probe.xml',raw=True)[1];(root/'probe.xml').write_bytes(xml);self.text('shell','rm','/data/local/tmp/synthetic_probe.xml')
   self.capture(c,root/'A.png',pid,'MainActivity');time.sleep(.3);self.capture(c,root/'B.png',pid,'MainActivity')
   result['ui_evidence']=verify32.verify(root);result['synthetic_ui']=True
   self.text('logcat','-c');self.launch(c,'.GpuHealthActivity');pid,attempts=self.wait_marker(c,'SyntheticGpuHealth','GPU_HEALTH_OK gles3=true geometry=4 depth=true astc6x6=4','GPU_HEALTH_FAIL',pid);need(self.focus(c,'GpuHealthActivity'),'GLES focus')
   time.sleep(1);self.capture(c,root/'gpu-A.png',pid,'GpuHealthActivity');time.sleep(.3);self.capture(c,root/'gpu-B.png',pid,'GpuHealthActivity')
   result['gpu_evidence']=verify_gpu.verify(root,MODE);result['gpu_read_polls']=attempts;result['synthetic_gpu']=True
   need(c.pkg not in self.text('logcat','-d','-b','crash'),'fixture crash observed')
   result['capability_checks_passed']=True
   result['passed']=host.get('vulkan_features_absent') is True and result['native_vulkan_absence_code'] in (1,2,3)
  except Exception as e:result['reason']=str(e)[:200] if isinstance(e,RuntimeError) else type(e).__name__
  finally:
   try:
    # Only generic QA temp XML; never touch an unrelated package.
    self.text('shell','rm','-f','/data/local/tmp/synthetic_probe.xml',check=False)
    package_clean=self.cleanup(c,result);after=self.baseline();result['baseline_changed_fields']=baseline_diff(base,after);result['cleanup']=package_clean and same_clean(base,after)
   except Exception as e:result['cleanup']=False;result['cleanup_reason']=str(e)[:200] if isinstance(e,RuntimeError) else type(e).__name__
   if not result['cleanup']:result['passed']=False;result['capability_checks_passed']=False
   result['seconds']=round(time.monotonic()-start,3)
  return result
def validate_locked_clean(b):
 need(same_clean(b,b),'initial guest became dirty')
 need(b['rotation']=='0' and b['auto_rotation']=='0' and b['font_scale']=='1.0','synthetic rotation/font lock changed after one-shot initialization')
def freeze_baseline(backend,clock=None,sleep=None,locked=True,expected_identity=None):
 clock=clock or time.monotonic;sleep=sleep or time.sleep
 phase='postprofile' if locked else 'preprofile';base=None;streak=0;first=clock();deadline=first+35;identity0=dict(expected_identity or {})
 for attempt in range(1,13):
  need(clock()<deadline,'synthetic identity stabilization time exceeded')
  # Only the preprofile warmup can see exact missing sentinels. Postprofile calls are strict.
  r=backend.sample_baseline() if not locked else backend.baseline('postprofile');now=clock();need(now<=deadline,'synthetic identity stabilization time exceeded')
  pending,invalid=identity_status(r)
  hard_drift=[k for k,v in identity0.items() if r[k]!=v]
  # Pin each first valid identity independently, even while another field is pending.
  if invalid or hard_drift or (locked and pending):
   startup_diagnostic('hard_rejected',phase,attempt,pending,invalid,hard_drift);raise RuntimeError('immutable synthetic identity rejected')
  for k in IMMUTABLE_KEYS:
   if k not in pending:identity0.setdefault(k,r[k])
  need(same_clean(r,r),'initial guest became dirty')
  if pending:
   startup_diagnostic('waiting_identity',phase,attempt,pending);streak=0;base=None
  else:
   if locked:validate_locked_clean(r)
   changed=[] if base is None else baseline_diff(base,r)
   if base is None or changed:base=r;first=now;streak=1
   else:streak+=1
   status='admitted' if streak>=3 and now-first>=5 else 'observing';startup_diagnostic(status,phase,attempt,changed=changed)
   if status=='admitted':
    return r,{'full_reads':attempt,'consecutive_equal_reads':streak,'stable_span_seconds':round(now-first,3),'interval_seconds':2.5,'exact_full_baseline_frozen':locked,'initial_configuration_settled':not locked}
  if attempt<12:sleep(2.5)
 startup_diagnostic('expired',phase,12)
 raise RuntimeError('initial full guest baseline never stabilized across three reads/5 seconds')
def execute(backend):
 host=backend.gate();settled,initial=freeze_baseline(backend,locked=False);profile=backend.establish_profile(settled);base,stability=freeze_baseline(backend,expected_identity={k:settled[k] for k in IMMUTABLE_KEYS})
 print('SYNTHETIC_API30_PROFILE_FROZEN '+json.dumps({'initial_configuration':initial,'profile':profile,'stability':stability},sort_keys=True),flush=True)
 result=backend.one(ARM32,base,host)
 try:
  after=backend.baseline();clean=result['cleanup'] and same_clean(base,after);result['post_case_baseline_changed_fields']=baseline_diff(base,after)
 except Exception:clean=False
 result['post_case_clean_recheck']=clean
 if not clean:result['passed']=False;result['capability_checks_passed']=False
 print('SYNTHETIC_API30_ARMV7_GLES3_ASTC_RESULT '+json.dumps(result,sort_keys=True),flush=True)
 receipt=summary(result,clean,host);receipt['host']=host;receipt['initial_configuration']=initial;receipt['profile']=profile;receipt['baseline_stability']=stability;return receipt
def main():
 a=argparse.ArgumentParser();a.add_argument('tmp',type=pathlib.Path);a.add_argument('adb',type=pathlib.Path);x=a.parse_args();r=execute(Real(x.tmp,x.adb));print('SYNTHETIC_API30_ARMV7_GLES3_ASTC_ONLY_RESULT '+json.dumps(r,sort_keys=True),flush=True)
 raise SystemExit(0 if r['passed'] else 2)
if __name__=='__main__':main()
