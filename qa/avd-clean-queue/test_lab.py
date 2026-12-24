import dataclasses,hashlib,itertools,pathlib,tempfile,unittest,uuid,re,json,os
from state_machine import Bench,Fixture,Guest,Host,CaseResult,Stop,PACKAGES,ACTIVITY,sha_file
from runner import parse_observation,console_ok,snapshot_name_count
class Clock:
 def __init__(self):self.t=0.0
 def __call__(self):return self.t
 def add(self,n):self.t+=n
class Fake:
 """Explicit fake VM. Wall times are simulated; never report them as runtime results."""
 def __init__(self,clock,mode='ok'):
  self.c=clock;self.mode=mode;self.h=None;self.g=None;self.snap=None;self.snap_name=None;self.boots=0;self.loads=0;self.saves=0;self.runs=0;self.closes=0;self.events=[];self.last_nonce=None
 def boot(self,tag):
  assert self.h is None;self.boots+=1;self.events.append(('boot',tag));self.c.add(40);self.h=Host(100+self.boots,1000+self.boots,f'lab_{tag}_{self.boots:012x}');boot=str(uuid.UUID(int=1 if self.mode=='stale_cold_boot' else self.boots));pk=('android','com.android.settings');self.g=Guest(self.h.avd,self.h.serial,boot,f'{self.boots:016x}','generic/sdk_x86_64/test:11/ABC/1:userdebug/test-keys','x86_64',30,True,pk,pk,(),())
  if self.mode=='dirty_boot':self.g=dataclasses.replace(self.g,all_packages=tuple(sorted((*pk,PACKAGES[0]))))
  if self.mode=='dup_boot_pkgs':self.g=dataclasses.replace(self.g,packages=('android','android'))
  return self.h
 def host(self):return self.h
 def observe(self,h):self.c.add(.01);return self.g
 def snapshot_save(self,h,name):
  self.saves+=1;self.c.add(3);assert self.g.dirty_markers==();self.snap=self.g;self.snap_name=name
  if self.mode=='dirty_after_save':self.g=dataclasses.replace(self.g,dirty_markers=('avd-lab-'+'a'*32,))
 def snapshot_load(self,h,name):
  self.loads+=1;self.c.add(6);assert name==self.snap_name
  if self.mode=='load_fail':raise Stop('failed real reset simulation')
  if self.mode=='final_load_fail' and self.loads==3:raise Stop('final clean reset failed')
  if self.mode=='stale_second_load' and self.loads==2:return
  self.g=self.snap
  if self.mode=='changed_pid':self.h=dataclasses.replace(self.h,pid=self.h.pid+900)
  if self.mode=='changed_ticks':self.h=dataclasses.replace(self.h,start_ticks=self.h.start_ticks+1)
  if self.mode=='stale_boot':self.g=dataclasses.replace(self.g,boot_id=str(uuid.UUID(int=999)))
  if self.mode=='stale_android':self.g=dataclasses.replace(self.g,android_id='1'*16)
  if self.mode=='stale_transport':self.g=dataclasses.replace(self.g,serial='emulator-5556')
  if self.mode=='dirty_restore':self.g=dataclasses.replace(self.g,dirty_markers=('avd-lab-'+'a'*32,))
  if self.mode=='package_restore':self.g=dataclasses.replace(self.g,all_packages=tuple(sorted((*self.g.all_packages,PACKAGES[0]))))
 def run_case(self,h,fixture,nonce):
  self.runs+=1;self.c.add(5);self.last_nonce=nonce;pkg=fixture.package;p=tuple(sorted((*self.g.packages,pkg)));ap=tuple(sorted((*self.g.all_packages,pkg)));third=tuple(sorted((*self.g.third_party,pkg)));self.g=dataclasses.replace(self.g,packages=p,all_packages=ap,third_party=third,dirty_markers=('avd-lab-'+nonce,))
  r=CaseResult(pkg,nonce,fixture.sha256,True,True,1,nonce,True,True,True,0,'ANGLE SwiftShader','Google','OpenGL ES 2.0')
  if self.mode=='wrong_nonce':r=dataclasses.replace(r,nonce='0'*32)
  if self.mode=='wrong_apk':r=dataclasses.replace(r,device_apk_sha256='0'*64)
  if self.mode=='dirty_private':r=dataclasses.replace(r,clean_private_data=False)
  if self.mode=='not_swangle':r=dataclasses.replace(r,renderer='Host GPU')
  if self.mode=='bad_pixel':r=dataclasses.replace(r,center_red=False)
  if self.mode=='extra_package':self.g=dataclasses.replace(self.g,all_packages=tuple(sorted((*self.g.all_packages,'other.package'))))
  if self.mode=='missing_dirty_marker':self.g=dataclasses.replace(self.g,dirty_markers=())
  if self.mode=='mutate_fixture':fixture.apk.write_bytes(b'changed after first case')
  return r
 def close(self,h):
  self.closes+=1;self.c.add(1);self.events.append(('close',h.avd));self.h=None;self.g=None
  if self.mode=='close_fail':raise Stop('cleanup unconfirmed')
class Tests(unittest.TestCase):
 def fixtures(self):
  d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);root=pathlib.Path(d.name);rows=[]
  for i,pkg in enumerate(PACKAGES,1):
   p=root/f'case{i}.apk';p.write_bytes(f'fake fixture {i}'.encode());rows.append(Fixture(i,pkg,ACTIVITY,p,sha_file(p),p.stat().st_size,'1'*64,'2'*64))
  return rows
 def go(self,mode='ok',n=2,order='cold-first'):
  c=Clock();f=Fake(c,mode);counter=itertools.count(100);b=Bench(f,self.fixtures(),n,c,lambda:f'{next(counter):032x}');return b.run(order),f,b
 def assert_failed(self,r):self.assertFalse(r['passed']);self.assertIsNone(r['measured_speedup']);self.assertIsNone(r['measured_savings_fraction'])
 def test_two_case_full(self):
  r,f,b=self.go();self.assertTrue(r['passed'],r['error']);self.assertEqual(r['accepted_cases'],{'cold':2,'warm':2});self.assertEqual((f.boots,f.saves,f.loads,f.runs),(3,1,3,4));self.assertEqual(r['measured_speedup'],r['cold_wall_seconds']/r['warm_wall_seconds']);self.assertEqual(r['measured_seconds_saved'],r['cold_wall_seconds']-r['warm_wall_seconds'])
 def test_five_case_full(self):
  r,f,b=self.go(n=5);self.assertTrue(r['passed'],r['error']);self.assertEqual((f.boots,f.saves,f.loads,f.runs),(6,1,6,10));self.assertEqual(r['accepted_cases'],{'cold':5,'warm':5})
 def test_warm_first_equal_corpus(self):
  r,f,b=self.go(order='warm-first');self.assertTrue(r['passed'],r['error']);self.assertEqual([x['apk_sha256'] for x in r['results']['cold']],[x['apk_sha256'] for x in r['results']['warm']])
 def test_bad_clean_boot(self):
  for mode in ('dirty_boot','dup_boot_pkgs'):
   with self.subTest(mode=mode):r,f,b=self.go(mode);self.assert_failed(r);self.assertEqual(f.runs,0)
 def test_dirty_after_save(self):r,f,b=self.go('dirty_after_save');self.assert_failed(r);self.assertEqual((f.saves,f.loads,f.runs),(1,0,2))
 def test_stale_restore_contamination(self):
  for mode in ('stale_second_load','dirty_restore','package_restore','stale_boot','stale_android','stale_transport'):
   with self.subTest(mode=mode):r,f,b=self.go(mode);self.assert_failed(r);self.assertLessEqual(f.runs,3);self.assertLessEqual(f.loads,2)
 def test_process_identity(self):
  for mode in ('changed_pid','changed_ticks'):
   with self.subTest(mode=mode):r,f,b=self.go(mode);self.assert_failed(r);self.assertEqual(f.runs,2);self.assertEqual(f.loads,1)
 def test_failed_reset_no_retry(self):r,f,b=self.go('load_fail');self.assert_failed(r);self.assertEqual((f.loads,f.runs,f.boots),(1,2,3))
 def test_final_reset_mandatory(self):r,f,b=self.go('final_load_fail');self.assert_failed(r);self.assertEqual(r['accepted_cases'],{'cold':2,'warm':2});self.assertEqual(f.loads,3)
 def test_cold_boot_identity_distinct(self):r,f,b=self.go('stale_cold_boot');self.assert_failed(r);self.assertEqual(f.runs,1)
 def test_fixture_mutation_no_credit(self):r,f,b=self.go('mutate_fixture');self.assert_failed(r);self.assertLessEqual(f.runs,2)
 def test_bad_result(self):
  for mode in ('wrong_nonce','wrong_apk','dirty_private','not_swangle','bad_pixel','extra_package','missing_dirty_marker'):
   with self.subTest(mode=mode):r,f,b=self.go(mode);self.assert_failed(r);self.assertEqual(r['accepted_cases']['cold'],0);self.assertEqual(f.runs,1)
 def test_failed_cleanup_stops(self):r,f,b=self.go('close_fail');self.assert_failed(r);self.assertEqual(f.boots,1)
 def test_invalid_case_count(self):
  c=Clock();self.assertRaises(Stop,Bench,Fake(c),self.fixtures(),3,c)
 def test_wrong_fixture_sha_precheck(self):
  f=self.fixtures();f[0]=dataclasses.replace(f[0],sha256='0'*64);c=Clock();self.assertRaises(Stop,Bench,Fake(c),f,2,c)
 def test_console_confirmation_exact(self):
  self.assertEqual(console_ok('clean_x\nOK\n'),['clean_x'])
  for s in ('clean_x','KO: bad\nOK','OK\ntrailer',''):
   with self.subTest(s=s):self.assertRaises(Stop,console_ok,s)
  self.assertEqual(snapshot_name_count(['1 clean_abc','differentclean_abcx'],'clean_abc'),1)
 def observation(self):return '\n'.join(['@@BOOT','00000000-0000-0000-0000-000000000001','@@ANDROID','0123456789abcdef','@@FINGERPRINT','generic/android/test:11/A/1:userdebug/test-keys','@@ABI','x86_64','@@SDK','30','@@READY','1','@@PACKAGES','package:android','package:com.android.settings','@@ALLPACKAGES','package:android','package:com.android.settings','@@THIRD','@@MARKERS','@@END'])
 def test_observation_strict(self):
  g=parse_observation(self.observation(),'lab_cold1_000000000001');self.assertEqual(g.packages,('android','com.android.settings'));self.assertFalse(g.dirty_markers)
  for s in (self.observation().replace('@@SDK','@@ABI'),self.observation().replace('package:android','junk'),self.observation().replace('@@END',''),self.observation().replace('x86_64','arm64-v8a')):
   with self.subTest(s=s):self.assertRaises(Stop,parse_observation,s,'lab_cold1_000000000001')
 def test_observation_dirty_marker_rejected(self):
  s=self.observation().replace('@@END','/data/local/tmp/avd-lab-'+'b'*32+'\n@@END');g=parse_observation(s,'lab_cold1_000000000001');self.assertRaises(Stop,g.clean)
if __name__=='__main__':unittest.main(verbosity=2)
