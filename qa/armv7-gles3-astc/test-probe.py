import unittest,tempfile, pathlib
from PIL import Image,ImageDraw
import probe,verify_gpu
class Tests(unittest.TestCase):
 def test_feature_required(self):
  self.assertTrue(probe.feature_guard('feature:reqGlEsVersion=0x30000\nfeature:android.hardware.camera'))
  for x in ('','feature:reqGlEsVersion=0x20000','feature:reqGlEsVersion=0x30000\nfeature:android.hardware.vulkan.level=0','feature:reqGlEsVersion=no','garbage\nfeature:reqGlEsVersion=0x30000','feature:reqGlEsVersion=0x30000\nfeature:reqGlEsVersion=0x30001'):
   with self.assertRaises(RuntimeError):probe.feature_guard(x)
 def test_strict_final_credit(self):
  r=dict(passed=True,native_jni=True,native_vulkan_absence_code=3,synthetic_ui=True,synthetic_gpu=True)
  self.assertTrue(probe.summary(r,True)['passed'])
  for k in r:
   self.assertFalse(probe.summary({**r,k:None},True)['passed'])
  self.assertFalse(probe.summary(r,False)['passed'])
 def test_astc_host(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d);a=Image.new('RGB',(720,1280),(16,32,64));draw=ImageDraw.Draw(a)
   for u,v,c in [(.30,.55,(255,0,0)),(.70,.55,(0,255,0)),(.50,.35,(0,0,255)),(.25,.025,(32,144,224)),(.75,.025,(224,112,32)),(.25,.075,(32,144,224)),(.75,.075,(224,112,32))]:
    x,y=int(720*u),int(1280*v);draw.rectangle((x-2,y-2,x+2,y+2),fill=c)
   a.save(root/'gpu-A.png');a.save(root/'gpu-B.png')
   self.assertTrue(verify_gpu.verify(root,'swiftshader')['synthetic_gpu_source_geometry_and_astc6x6'])
   draw.rectangle((178,30,182,34),fill=(255,0,255));a.save(root/'gpu-B.png')
   with self.assertRaises(ValueError):verify_gpu.verify(root,'swiftshader')
 def test_void_block(self):
  import struct
  b=struct.pack('<HHI4H',0xfdfc,0xffff,0xffffffff,32*257,144*257,224*257,65535)
  self.assertEqual(len(b),16);u=int.from_bytes(b,'little');self.assertEqual(u&0x1ff,0x1fc);self.assertEqual((u>>9)&1,0);self.assertEqual((u>>10)&3,3)
  self.assertEqual([(u>>(12+13*i))&8191 for i in range(4)],[8191]*4)
 def test_path(self):
  import subprocess
  self.assertEqual(probe.path_status(subprocess.CompletedProcess([],1,b'',b'')),'absent')
  self.assertEqual(probe.path_status(subprocess.CompletedProcess([],0,b'package:/data/app/a/base.apk\n',b'')),'present')
  self.assertEqual(probe.path_status(subprocess.CompletedProcess([],1,b'',b'error')),'unknown')
if __name__=='__main__':unittest.main()
