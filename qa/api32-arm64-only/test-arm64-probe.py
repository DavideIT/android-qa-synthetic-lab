import contextlib,io,pathlib,subprocess,tempfile,unittest,struct,zipfile
from unittest.mock import patch
import arm64_probe as p
def result(rc=0,out=b'',err=b''):return subprocess.CompletedProcess([],rc,out,err)
def baseline():return dict(boot_id='x',android_id='y',user='0',packages='',all_packages='',size='720x1280',density='320',config='en',rotation='0',auto_rotation='0',font_scale='1.0')
def state(inst=False,known=False,path='absent'):return {'installed':inst,'known':known,'path':path,'unrelated_installed_count':0,'unrelated_known_count':0}
class Test(unittest.TestCase):
 def test_streamed_success_independent_stream_order(self):
  for v in (result(out=b'Performing Streamed Install\nSuccess\n'),result(out=b'Success\n',err=b'Performing Streamed Install\n'),result(out=b'Performing Streamed Install\n',err=b'Success\n')):
   self.assertTrue(p.command_receipt(v,{'Success','Performing Streamed Install'})['exact_success_response'])
 def test_zero_rc_failure_unknown_or_multiple_success_rejected(self):
  for v in (result(1,b'Success\n'),result(0,b'Success\nFailure [INSTALL_FAILED_NO_MATCHING_ABIS]'),result(0,b'Success\nunknown'),result(0,b'Success\nSuccess\n'),result(0,b'Performing Streamed Install\n'),result(0,b'Performing Incremental Install\nSuccess\n')):
   self.assertFalse(p.command_receipt(v,{'Success','Performing Streamed Install'})['exact_success_response'])
 def test_failure_code_exact_safe_and_raw_path_not_exposed(self):
  r=p.command_receipt(result(1,b'',b'adb: failed to install /private/location: Failure [INSTALL_FAILED_NO_MATCHING_ABIS]'),{'Success'})
  self.assertEqual(r['stderr']['failure_codes'],['INSTALL_FAILED_NO_MATCHING_ABIS']);self.assertNotIn('/private/location',str(r))
 def test_precise_pm_path_absence(self):
  self.assertEqual(p.path_status(result(1)), 'absent')
  self.assertEqual(p.path_status(result(0,b'package:/data/app/~~abc/pkg-a/base.apk\n')),'present')
  for v in (result(0),result(1,b'err'),result(1,b'',b'device offline'),result(0,b'package:/data/app/whatever/base.apk\npackage:/data/app/whatever/split.apk')):
   self.assertEqual(p.path_status(v),'unknown')
 def test_exact_package_lists(self):
  self.assertEqual(p.package_lines('package:org.synthetic.arm64probe\n'),{'package:org.synthetic.arm64probe'})
  for x in ('Error','package:a\npackage:a','package:a path'):
   self.assertRaises(RuntimeError,p.package_lines,x)
 def test_absent_cleanup_no_uninstall(self):
  s=p.Real(None,None);r={}
  with patch.object(s,'inspect_package',side_effect=[state(),state()]),patch.object(s,'proc') as proc:
   self.assertTrue(s.cleanup(p.ARM64,r));self.assertEqual(r['uninstall_skipped'],'independently_proven_package_absent');proc.assert_not_called()
 def test_present_cleanup_exact_uninstall_once(self):
  s=p.Real(None,None);r={}
  with patch.object(s,'inspect_package',side_effect=[state(True,True,'present'),state()]),patch.object(s,'proc',return_value=result(out=b'Success\n')) as proc:
   self.assertTrue(s.cleanup(p.ARM64,r));proc.assert_called_once_with('uninstall',p.ARM64.pkg,timeout=35)
 def test_retained_or_unknown_cleanup_fails(self):
  s=p.Real(None,None)
  with patch.object(s,'inspect_package',side_effect=[state(False,True,'absent'),state(False,True,'absent')]),patch.object(s,'proc',return_value=result(out=b'Success')):
   self.assertRaises(RuntimeError,s.cleanup,p.ARM64,{})
  with patch.object(s,'inspect_package',return_value=state(False,False,'unknown')),patch.object(s,'proc') as proc:
   self.assertRaises(RuntimeError,s.cleanup,p.ARM64,{});proc.assert_not_called()
 def test_forced_install_response_fail_no_launch(self):
  s=p.Real(None,None);r={}
  with patch.object(s,'inspect_package',return_value=state()),patch.object(s,'proc',return_value=result(1,err=b'Failure [INSTALL_FAILED_NO_MATCHING_ABIS]')) as proc:
   self.assertRaises(RuntimeError,s.install,p.ARM64,'fixture.apk','a'*64,r);proc.assert_called_once_with('install','--streaming','--abi','arm64-v8a','--user','0','fixture.apk',timeout=60);self.assertEqual(r['install_command_receipt']['stderr']['failure_codes'],['INSTALL_FAILED_NO_MATCHING_ABIS'])
 def test_baseline_exact_diff_no_relax(self):
  a=baseline()
  for k in p.BASE_KEYS:
   b=dict(a,**{k:'changed'});self.assertFalse(p.same_clean(a,b));self.assertEqual(set(p.baseline_diff(a,b)),{k})
 def test_arm64_only_no_arm32_retry(self):
  class Fake:
   def __init__(self):self.calls=[]
   def gate(self):return {'api':32,'abilist64':['arm64-v8a'],'abilist32':[]}
   def baseline(self):return baseline()
   def one(self,c,base,host):self.calls.append(c.name);return {'case':c.name,'passed':True,'cleanup':True}
  f=Fake()
  with patch('arm64_probe.time.sleep'),contextlib.redirect_stdout(io.StringIO()):r=p.execute(f)
  self.assertEqual(f.calls,['arm64']);self.assertTrue(r['passed']);self.assertIn('NOT_ATTEMPTED',r['arm32']['reason'])
 def test_exact_arm64_elf_only(self):
  with tempfile.TemporaryDirectory() as t:
   f=pathlib.Path(t)/'fixture.apk';c=p.ARM64;b=bytearray(64);b[:6]=b'\x7fELF\x02\x01';struct.pack_into('<HH',b,16,3,183)
   with zipfile.ZipFile(f,'w') as z:z.writestr(c.lib,b)
   self.assertEqual(p.local_apk(f,c)['abi_only'],'arm64-v8a')
   with zipfile.ZipFile(f,'w') as z:z.writestr(c.lib,b);z.writestr('lib/armeabi-v7a/a.so',b)
   self.assertRaises(RuntimeError,p.local_apk,f,c)
if __name__=='__main__':unittest.main()
