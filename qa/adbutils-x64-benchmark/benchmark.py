#!/usr/bin/env python3
"""Same read-only ADB service commands, exact PNG and guest checks. No inputs or remote port."""
from __future__ import annotations
import hashlib,importlib.metadata,json,os,pathlib,platform,re,resource,stat,statistics,struct,subprocess,sys,time,zlib
SERIAL='emulator-5556';PKG='org.synthetic.arm32probe';HOST='127.0.0.1';PORT=5037;VERSION='2.12.0'
RO_COMMANDS={"getprop sys.boot_completed","getprop ro.build.version.sdk","getprop ro.product.cpu.abi","cat /proc/sys/kernel/random/boot_id",f"pidof {PKG}","dumpsys activity activities","screencap -p"}
class Rejected(Exception):pass
def must(cond,msg):
 if not cond:raise Rejected(msg)
def cpu():return sum(getattr(resource.getrusage(w),k) for w in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN)for k in ('ru_utime','ru_stime'))
def text(b):return b.decode('utf-8',errors='strict').strip()
def sha(b):return hashlib.sha256(b).hexdigest()
def png_sha(b):
 must(b[:8]==b'\x89PNG\r\n\x1a\n' and 40<len(b)<=8*1024*1024,'PNG signature or length');i=8;ihdr=0;idat=0
 while i+12<=len(b):
  n=struct.unpack_from('>I',b,i)[0];must(n<=len(b)-i-12,'PNG chunk length');t=b[i+4:i+8];d=b[i+8:i+8+n];must(zlib.crc32(t+d)&0xffffffff==struct.unpack_from('>I',b,i+8+n)[0],'PNG CRC');i+=n+12
  if t==b'IHDR':
   ihdr+=1;must(ihdr==1 and n==13 and struct.unpack('>IIBBBBB',d)[:2]==(720,1280),'PNG viewport')
  if t==b'IDAT':idat+=1
  if t==b'IEND':must(n==0 and i==len(b) and ihdr==1 and idat>0,'PNG improper end');return sha(b)
 raise Rejected('incomplete PNG')
def local_namespace():
 must(os.getuid()!=0,'nonroot guest');must({line.split(':',1)[0].strip() for line in pathlib.Path('/proc/net/dev').read_text().splitlines()[2:]}=={'lo'},'loopback-only guest');must(len(pathlib.Path('/proc/net/route').read_text().splitlines())==1,'no external route');must(platform.machine()=='x86_64','x64 only')
class Stock:
 def __init__(self,adb):self.adb=str(adb)
 def command(self,*args):
  return subprocess.check_output([self.adb,'-H',HOST,'-P',str(PORT),*args],stdin=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=8)
 def list(self):
  a=text(self.command('devices')).splitlines();must(a and a[0]=='List of devices attached','unexpected device list');return [tuple(x.split())for x in a[1:]if x.strip()]
 def state(self):return text(self.command('-s',SERIAL,'get-state'))
 def serial(self):return text(self.command('-s',SERIAL,'get-serialno'))
 def exec(self,cmd):
  must(cmd in RO_COMMANDS,'disallowed command');return self.command('-s',SERIAL,'exec-out',*cmd.split())
class SocketClient:
 def __init__(self,adb):
  import adbutils
  import adbutils._adb as implementation
  must(importlib.metadata.version('adbutils')==VERSION,'ADBUTILS_VERSION')
  # The upstream library may auto-start a bundled adb after a connect error.
  # Reject that fallback; the only allowed server is the already-running stock adb.
  def refuse_fallback():raise Rejected('unexpected adbutils auto-start fallback')
  implementation.adb_path=refuse_fallback
  self.client=adbutils.AdbClient(host=HOST,port=PORT,socket_timeout=8)
  self.device=self.client.device(serial=SERIAL)
 def list(self):return [(x.serial,x.state)for x in self.client.list()]
 def state(self):return self.device.get_state()
 def serial(self):return self.device.get_serialno()
 def exec(self,cmd):
  must(cmd in RO_COMMANDS,'disallowed command');
  # Same ADB exec service as stock exec-out; exact binary bytes, never screenshot()'s fallback image.
  # Upstream AdbClient/device remain in one Python process but service sockets open per command.
  with self.device.open_transport(timeout=8) as c:
   c.send_command('exec:'+cmd);c.check_okay();return c.read_until_close(encoding=None)
def identify(t):
 must(t.list()==[(SERIAL,'device')] and t.state()=='device' and t.serial()==SERIAL,'ADB device identity drift');boot=text(t.exec('getprop sys.boot_completed'));sdk=text(t.exec('getprop ro.build.version.sdk'));abi=text(t.exec('getprop ro.product.cpu.abi'));bid=text(t.exec('cat /proc/sys/kernel/random/boot_id'));pid=text(t.exec(f'pidof {PKG}'));act=text(t.exec('dumpsys activity activities'));must((boot,sdk,abi)==('1','30','x86_64'),'guest boot/API/ABI drift');must(re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',bid) and re.fullmatch(r'[1-9][0-9]*',pid),'invalid boot/pid');
 resumed=[line for line in act.splitlines()if re.search(r'(?:mResumedActivity|topResumedActivity)',line) and not re.search(r'(?:mResumedActivity|topResumedActivity)\s*[:=]\s*null\s*$',line)];must(resumed and all(re.search(r'org\.synthetic\.arm32probe/\.MainActivity(?:\s|\}|$)',line)for line in resumed),'fixture focus lost or ambiguous');return (SERIAL,boot,sdk,abi,bid,pid,PKG+'/.MainActivity')
def batch(t):
 a=identify(t);digest=png_sha(t.exec('screencap -p'));b=identify(t);must(a==b,'identity changed during capture');return a,digest
def timed(fn):
 t=time.perf_counter();c=cpu();value=fn();return value,{'wall_s':time.perf_counter()-t,'cpu_s':cpu()-c}
def assess(rows,setup,dep,common_wall_s=0.0):
 must(len(rows)==10 and [r['method']for r in rows]==['stock','socket','socket','stock','stock','socket','socket','stock','stock','socket'],'exact five alternating AB/BA pairs');must(len({r['identity']for r in rows})==1,'guest identity differs across batches');must(len({r['png_sha256']for r in rows})==1,'full PNG differs; no substitution')
 a=[r for r in rows if r['method']=='stock'];b=[r for r in rows if r['method']=='socket'];
 def stats(xs):
  s=[r['wall_s']for r in xs];c=[r['cpu_s']for r in xs];must(min(s)>0 and min(c)>=0,'invalid timing');return {'wall_sum_s':sum(s),'cpu_sum_s':sum(c),'median_s':statistics.median(s),'p95_conservative_max_s':max(s)}
 sa,sb=stats(a),stats(b);stock_cold=sa['wall_sum_s']+setup['stock']['wall_s'];sock_cold=sb['wall_sum_s']+setup['socket']['wall_s']+dep['wall_s'];stock_cpu=sa['cpu_sum_s']+setup['stock']['cpu_s'];sock_cpu=sb['cpu_sum_s']+setup['socket']['cpu_s']+dep['cpu_s'];gain=(sa['wall_sum_s']-sb['wall_sum_s'])/5;extra=setup['socket']['wall_s']+dep['wall_s']-setup['stock']['wall_s'];break_even=max(1,int(extra/gain)+1)if gain>0 else None
 warm_speedup=sa['wall_sum_s']/sb['wall_sum_s'];cold_speedup=stock_cold/sock_cold;adopt=warm_speedup>1 and cold_speedup>1 and sb['p95_conservative_max_s']<=sa['p95_conservative_max_s'] and sock_cpu<=stock_cpu
 return {'scope':'synthetic read-only client optimization; per-service sockets, no multiplexed persistent connection','pairs':5,'full_png_sha256':rows[0]['png_sha256'],'identity_equal':True,'identity_sha256':rows[0]['identity'],'per_batch':rows,'stock':sa,'socket':sb,'client_setup':setup,'dependency_setup':dep,'client_warm_speedup_x':warm_speedup,'client_cold_5batch_end_to_end_speedup_x':cold_speedup,'shared_fixture_setup_wall_s':common_wall_s,'whole_fixture_cold_speedup_x':(common_wall_s+stock_cold)/(common_wall_s+sock_cold),'cpu_scope':'Python client and its child subprocess CPU; excludes shared emulator and server process CPU','client_cold_stock_wall_s':stock_cold,'client_cold_socket_wall_s':sock_cold,'client_cold_stock_cpu_s':stock_cpu,'client_cold_socket_cpu_s':sock_cpu,'estimated_break_even_batches_from_this_pilot':break_even,'adopt':adopt,'application_credit':0,'raw_game_payload':False}
def main():
 local_namespace();adb=pathlib.Path(sys.argv[1]);deps=pathlib.Path(sys.argv[2]);must(adb.is_file()and adb.is_absolute(),'explicit stock adb path');must(deps.is_dir(),'pinned dependency directory');dep=json.loads((deps.parent/'adbutils-deps-timing.json').read_text());common_wall=time.perf_counter()-float((deps.parent/'common-start.txt').read_text())-dep['wall_s'];must(common_wall>=0,'common fixture timing');must(all(isinstance(dep[k],(int,float)) and dep[k]>0 for k in ('wall_s','cpu_s')),'dependency setup receipt');sys.path.insert(0,str(deps));stock,st=timed(lambda:Stock(adb));socket_client,so=timed(lambda:SocketClient(adb));method={'stock':stock,'socket':socket_client};rows=[]
 for pair in range(5):
  for label in (('stock','socket')if pair%2==0 else('socket','stock')):
   (identity,digest),timing=timed(lambda:batch(method[label]));rows.append({'pair':pair+1,'method':label,'identity':sha(json.dumps(identity,separators=(',',':')).encode()),'png_sha256':digest,**timing})
 local_namespace();result=assess(rows,{'stock':st,'socket':so},dep,common_wall);print('ADBUTILS_BENCHMARK_RESULT '+json.dumps(result,sort_keys=True));return result
if __name__=='__main__':
 try: main()
 except Exception as exc:
  print('ADBUTILS_BENCHMARK_REJECTED '+json.dumps({'reason_type':type(exc).__name__,'reason':str(exc)[:180] if isinstance(exc,Rejected) else 'transport/setup check failed','adopt':False,'application_credit':0}));raise SystemExit(2)
