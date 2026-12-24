import importlib.util,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageDraw
spec=importlib.util.spec_from_file_location('verifier',Path(__file__).with_name('verify_gpu.py'))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
  self.im=Image.new('RGB',(720,1280),(16,32,64));d=ImageDraw.Draw(self.im)
  for u,y,col in ((.30,.55,(255,0,0)),(.70,.55,(0,255,0)),(.50,.35,(0,0,255))):
   a,b=int(u*720),int(y*1280);d.rectangle((a-5,b-5,a+5,b+5),fill=col)
  self.im.save(self.root/'gpu-A.png');self.im.save(self.root/'gpu-B.png')
 def test_valid(self):self.assertTrue(v.verify(self.root,'swiftshader')['synthetic_gpu_source_geometry'])
 def test_wrong_color(self):
  ImageDraw.Draw(self.im).rectangle((210,698,222,710),fill='blue');self.im.save(self.root/'gpu-B.png');self.assertRaisesRegex(ValueError,'red',v.verify,self.root,'swangle')
 def test_wrong_mode(self):self.assertRaisesRegex(ValueError,'unapproved',v.verify,self.root,'auto')
 def test_unstable(self):
  self.im.putpixel((300,500),(1,1,1));self.im.save(self.root/'gpu-B.png');self.assertRaisesRegex(ValueError,'unstable',v.verify,self.root,'angle')

if __name__=="__main__":unittest.main()
