#!/usr/bin/env python3
"""Offline synthetic verifier tests. Never boot, install, transfer or qualify Android."""
import importlib.util,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageDraw
spec=importlib.util.spec_from_file_location('verifier',Path(__file__).with_name('verify-synthetic.py'))
verify=importlib.util.module_from_spec(spec);spec.loader.exec_module(verify)
class VerifyTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  (self.root/'probe.xml').write_text('<hierarchy><node package="org.synthetic.arm64probe" text="SYNTHETIC ARM64 JNI OK" /></hierarchy>')
  im=Image.new('RGB',(720,1280),'white');ImageDraw.Draw(im).rectangle((310,590,400,630),fill='black')
  im.save(self.root/'A.png');im.save(self.root/'B.png')
 def tearDown(self): self.tmp.cleanup()
 def test_valid_synthetic(self): self.assertEqual(verify.verify(self.root)['application_credit'],0)
 def test_wrong_text(self):
  (self.root/'probe.xml').write_text('<hierarchy><node package="org.synthetic.arm64probe" text="SYNTHETIC ARM64 JNI FAIL" /></hierarchy>')
  with self.assertRaises(ValueError): verify.verify(self.root)
 def test_blank(self):
  Image.new('RGB',(720,1280),'white').save(self.root/'A.png')
  with self.assertRaises(ValueError): verify.verify(self.root)
 def test_unstable(self):
  im=Image.open(self.root/'B.png');ImageDraw.Draw(im).point((401,631),fill='black');im.save(self.root/'B.png')
  with self.assertRaises(ValueError): verify.verify(self.root)
 def test_corrupt_png(self):
  p=self.root/'A.png';b=bytearray(p.read_bytes());b[32]^=1;p.write_bytes(b)
  with self.assertRaises(ValueError): verify.verify(self.root)
 def test_viewport(self):
  Image.new('RGB',(360,640),'white').save(self.root/'A.png')
  with self.assertRaises(ValueError): verify.verify(self.root)
if __name__=='__main__': unittest.main()
