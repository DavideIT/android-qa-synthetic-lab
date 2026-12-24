import copy,io,pathlib,struct,tempfile,unittest,zipfile,contextlib
import dual_probe as d
def clean():return dict(boot_id='x',android_id='y',user='0',packages='',all_packages='',size='720x1280',density='320',config='en',rotation='0',auto_rotation='0',font_scale='1.0')
class Fake:
 def __init__(self,fail=None,dirty=None):self.f=fail;self.d=dirty;self.calls=[];self.last=None
 def gate(self):return {'api':32,'abilist64':['arm64-v8a'],'abilist32':['armeabi-v7a']}
 def baseline(self):return dict(clean(),packages='package:x') if self.last==self.d and self.d else clean()
 def one(self,c,base,host):
  self.calls.append(c.name);self.last=c.name
  return {'case':c.name,'passed':c.name!=self.f,'cleanup':c.name!=self.d,'abi':c.abi}
def run(f):
 with contextlib.redirect_stdout(io.StringIO()):return d.execute(f)
class Test(unittest.TestCase):
 def test_both_one_boot_arm64_first(self):
  f=Fake();r=run(f);self.assertEqual(f.calls,['arm64','arm32']);self.assertTrue(r['both_passed']);self.assertTrue(r['one_boot'])
 def test_arm32_failure_arm64_independent(self):
  r=run(Fake(fail='arm32'));self.assertTrue(r['arm64']['passed']);self.assertFalse(r['arm32']['passed']);self.assertFalse(r['both_passed'])
 def test_arm64_failure_clean_arm32_still_runs(self):
  r=run(Fake(fail='arm64'));self.assertFalse(r['arm64']['passed']);self.assertTrue(r['arm32']['passed'])
 def test_dirty_first_never_runs_second(self):
  f=Fake(dirty='arm64');r=run(f);self.assertEqual(f.calls,['arm64']);self.assertEqual(r['arm32']['reason'],'not_attempted');self.assertFalse(r['clean_between_cases'])
 def test_changed_identity_rejected(self):
  for key,val in [('boot_id','z'),('android_id','z'),('packages','package:x'),('all_packages','package:x'),('user','1'),('font_scale','2')]:self.assertFalse(d.same_clean(clean(),dict(clean(),**{key:val})),key)
 def test_abi_only_exact_elf(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t)/'fixture.apk'
   for c in d.CASES:
    b=bytearray(64);b[:6]=b'\x7fELF'+bytes((c.elf_class,1));struct.pack_into('<HH',b,16,3,c.machine)
    with zipfile.ZipFile(p,'w') as z:z.writestr(c.lib,b)
    self.assertEqual(d.local_apk(p,c)['abi_only'],c.abi)
    self.assertRaises(RuntimeError,d.local_apk,p,d.ARM32 if c==d.ARM64 else d.ARM64)
    with zipfile.ZipFile(p,'w') as z:z.writestr(c.lib,b);z.writestr('lib/x86/libbad.so',b)
    self.assertRaises(RuntimeError,d.local_apk,p,c)
if __name__=='__main__':unittest.main()
