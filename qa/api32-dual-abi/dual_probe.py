#!/usr/bin/env python3
"""Actual generic API32 KVM dual ABI proof; independent per ABI, no game."""
import argparse,dataclasses,hashlib,json,pathlib,re,socket,struct,subprocess,time,zipfile
import verify32,verify64,verify_gpu
SERIAL='emulator-5556';MODE='swiftshader'
@dataclasses.dataclass(frozen=True)
class Case:
 name:str;abi:str;abi_prop:str;pkg:str;tag:str;ok:str;bad:str;lib:str;elf_class:int;machine:int
ARM64=Case('arm64','arm64-v8a','ro.product.cpu.abilist64','org.synthetic.arm64probe','SyntheticArm64Probe','ARM64_JNI_OK token=47513634','ARM64_JNI_FAIL','lib/arm64-v8a/libsyntheticarm64probe.so',2,183)
ARM32=Case('arm32','armeabi-v7a','ro.product.cpu.abilist32','org.synthetic.arm32probe','SyntheticArm32Probe','ARM32_JNI_OK token=47513731','ARM32_JNI_FAIL','lib/armeabi-v7a/libsyntheticarmprobe.so',1,40)
CASES=(ARM64,ARM32) # ARM64 independent evidence is emitted before any ARMv7 attempt.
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
def same_clean(a,b):
 keys=('boot_id','android_id','user','packages','all_packages','size','density','config','rotation','auto_rotation','font_scale')
 return not a['packages'] and not a['all_packages'] and not b['packages'] and not b['all_packages'] and all(a[k]==b[k] for k in keys)
def summary(rows,clean):
 return {'schema':'synthetic-api32-dual-abi-v1','sdk_api':32,'gpu_mode':MODE,'arm64':next((r for r in rows if r['case']=='arm64'),{'passed':False,'reason':'not_attempted'}),'arm32':next((r for r in rows if r['case']=='arm32'),{'passed':False,'reason':'not_attempted'}),'both_passed':len(rows)==2 and all(r['passed'] for r in rows) and clean,'clean_between_cases':clean,'one_boot':True,'application_credit':0,'raw_game_assets':False}
class Real:
 def __init__(self,tmp,adb):
  self.tmp=tmp;self.adb=adb;self.deadline=time.monotonic()+540;self.namespace_verified=False
 def run(self,*a,timeout=12,check=True,raw=False):
  remain=self.deadline-time.monotonic();need(remain>1,'dual proof time exhausted')
  try:p=subprocess.run([str(self.adb),'-s',SERIAL,*map(str,a)],capture_output=True,timeout=min(timeout,remain))
  except subprocess.TimeoutExpired:
   if not check:return -1,b'' if raw else ''
   raise RuntimeError('bounded adb timeout: '+str(a[0]))
  need(len(p.stdout)+len(p.stderr)<=10_000_000,'ADB output too large')
  if check:need(p.returncode==0,'ADB failed: '+str(a[0])+':'+str(a[1] if len(a)>1 else '')+' rc='+str(p.returncode))
  return p.returncode,p.stdout if raw else (p.stdout+p.stderr).decode('utf-8','replace').strip()
 def text(self,*a,**kw):return self.run(*a,**kw)[1]
 def gate(self):
  need({x for _,x in socket.if_nameindex()}=={'lo'},'loopback only');self.namespace_verified=True
  need(self.text('shell','getprop','ro.build.version.sdk')=='32' and self.text('shell','getprop','ro.product.cpu.abi')=='x86_64' and self.text('shell','getprop','sys.boot_completed')=='1','API32/x64 boot gate')
  need(self.text('shell','getprop','ro.dalvik.vm.native.bridge') not in ('','0'),'native bridge absent')
  return {'namespace_loopback':True,'api':32,'primary_abi':'x86_64','bridge':True,'abilist64':self.text('shell','getprop','ro.product.cpu.abilist64').split(','),'abilist32':self.text('shell','getprop','ro.product.cpu.abilist32').split(',')}
 def baseline(self):
  q={'boot_id':('cat','/proc/sys/kernel/random/boot_id'),'android_id':('settings','--user','0','get','secure','android_id'),'user':('am','get-current-user'),'packages':('pm','list','packages','-3'),'all_packages':('pm','list','packages','-3','-u'),'size':('wm','size'),'density':('wm','density'),'config':('am','get-config'),'rotation':('settings','get','system','user_rotation'),'auto_rotation':('settings','get','system','accelerometer_rotation'),'font_scale':('settings','get','system','font_scale')}
  r={k:self.text('shell',*v) for k,v in q.items()};need(re.fullmatch('[a-f0-9-]{36}',r['boot_id']) and re.fullmatch('[a-f0-9]{16}',r['android_id']) and r['user']=='0','guest identity')
  need(r['size'].splitlines()[-1].split(':')[-1].strip()=='720x1280' and r['density'].splitlines()[-1].split(':')[-1].strip()=='320','exact view')
  return r
 def pid(self,c):return self.text('shell','pidof',c.pkg,check=False)
 def focus(self,c,activity):
  txt=self.text('shell','dumpsys','activity','activities');return any(c.pkg+'/' in x and activity in x for x in txt.splitlines() if 'mResumedActivity' in x or 'topResumedActivity' in x)
 def install(self,c,f,expected):
  r=self.text('install','--abi',c.abi,'--user','0',f,timeout=60);need(r.splitlines()[-1]=='Success','forced ABI install failed')
  dp=self.text('shell','dumpsys','package',c.pkg);need(re.search(r'\bprimaryCpuAbi='+re.escape(c.abi)+r'(?:\s|$)',dp),'installed primary ABI mismatch')
  paths=self.text('shell','pm','path',c.pkg).splitlines();need(len(paths)==1 and re.fullmatch(r'package:/data/app/[A-Za-z0-9_+=./~-]+/base\.apk',paths[0]),'exact installed base path')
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
 def cleanup(self,c):
  p=self.text('shell','pm','list','packages','-3','-u')
  if 'package:'+c.pkg in p.splitlines():
   r=self.text('uninstall',c.pkg,timeout=35);need(r.splitlines()[-1]=='Success','fixture uninstall failed')
  need('package:'+c.pkg not in self.text('shell','pm','list','packages','-3','-u').splitlines(),'fixture residue')
  return True
 def one(self,c,base,host):
  root=self.tmp/'evidence'/c.name;root.mkdir(mode=0o700)
  f=self.tmp/('probe64' if c==ARM64 else 'probe32')/(c.name+'-probe.apk')
  result={'case':c.name,'abi':c.abi,'passed':False,'native_jni':False,'synthetic_ui':False,'synthetic_gpu':False,'cleanup':False,'application_credit':0}
  start=time.monotonic()
  try:
   need(same_clean(base,self.baseline()),'pre-case cleanliness identity mismatch')
   result['local_fixture']=local_apk(f,c)
   if c.abi not in host['abilist64' if c==ARM64 else 'abilist32']:
    result['reason']='ABI_NOT_ADVERTISED_BY_API32';return result
   result['installed_sha256']=self.install(c,f,result['local_fixture']['apk_sha256']);result['forced_primary_abi']=c.abi
   self.text('logcat','-c');self.launch(c,'.MainActivity');pid,attempts=self.wait_marker(c,c.tag,c.ok,c.bad);need(self.focus(c,'MainActivity'),'JNI UI focus')
   result['native_jni']=True;result['jni_token']=c.ok.split('=')[-1];result['jni_read_polls']=attempts
   self.text('shell','uiautomator','dump','/data/local/tmp/synthetic_probe.xml',timeout=15);xml=self.run('exec-out','cat','/data/local/tmp/synthetic_probe.xml',raw=True)[1];(root/'probe.xml').write_bytes(xml);self.text('shell','rm','/data/local/tmp/synthetic_probe.xml')
   self.capture(c,root/'A.png',pid,'MainActivity');time.sleep(.3);self.capture(c,root/'B.png',pid,'MainActivity')
   result['ui_evidence']=(verify64 if c==ARM64 else verify32).verify(root);result['synthetic_ui']=True
   self.text('logcat','-c');self.launch(c,'.GpuHealthActivity');pid,attempts=self.wait_marker(c,'SyntheticGpuHealth','GPU_HEALTH_OK samples=4 depth=true','GPU_HEALTH_FAIL',pid);need(self.focus(c,'GpuHealthActivity'),'GLES focus')
   time.sleep(1);self.capture(c,root/'gpu-A.png',pid,'GpuHealthActivity');time.sleep(.3);self.capture(c,root/'gpu-B.png',pid,'GpuHealthActivity')
   result['gpu_evidence']=verify_gpu.verify(root,MODE);result['gpu_read_polls']=attempts;result['synthetic_gpu']=True
   need(c.pkg not in self.text('logcat','-d','-b','crash'),'fixture crash observed')
   result['passed']=True
  except Exception as e:result['reason']=str(e)[:200]
  finally:
   try:
    # Only generic QA temp XML; never touch an unrelated package.
    self.text('shell','rm','-f','/data/local/tmp/synthetic_probe.xml',check=False)
    result['cleanup']=self.cleanup(c) and same_clean(base,self.baseline())
   except Exception as e:result['cleanup']=False;result['cleanup_reason']=str(e)[:200]
   if not result['cleanup']:result['passed']=False
   result['seconds']=round(time.monotonic()-start,3)
  return result
def execute(backend):
 host=backend.gate();base=backend.baseline();need(same_clean(base,base),'initial guest not clean')
 rows=[];clean=True
 for c in CASES:
  r=backend.one(c,base,host)
  try:clean=r['cleanup'] and same_clean(base,backend.baseline())
  except Exception:clean=False
  r['post_case_clean_recheck']=clean
  if not clean:r['passed']=False
  rows.append(r);print('SYNTHETIC_API32_ABI_RESULT '+json.dumps(r,sort_keys=True),flush=True)
  if not clean:break
 receipt=summary(rows,clean);receipt['host']=host
 return receipt
def main():
 a=argparse.ArgumentParser();a.add_argument('tmp',type=pathlib.Path);a.add_argument('adb',type=pathlib.Path);x=a.parse_args();r=execute(Real(x.tmp,x.adb));print('SYNTHETIC_API32_DUAL_RESULT '+json.dumps(r,sort_keys=True),flush=True)
 # An independent arm64 pass remains valid evidence if ARMv7 fails; overall job fails closed.
 raise SystemExit(0 if r['both_passed'] else 2)
if __name__=='__main__':main()
