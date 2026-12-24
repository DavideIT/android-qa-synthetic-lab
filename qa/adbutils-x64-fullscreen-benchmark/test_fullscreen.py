import io,sys,pathlib,unittest
from unittest.mock import patch
from benchmark_fullscreen import static_preflight,fullscreen_stock_batch,compare,Rejected
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'adbutils-x64-benchmark'))
from test_benchmark import Fake,batch,png
class Verify(unittest.TestCase):
 def test_white_perimeter(self):
  t=Fake();t.image=png(value=255);self.assertEqual(fullscreen_stock_batch(t),batch(t))
 def test_no_system_bar_weakening(self):
  from PIL import Image
  im=Image.new("RGB",(720,1280),"white");im.putpixel((8,5),(0,0,0));buf=io.BytesIO();im.save(buf,format="PNG");t=Fake();t.image=buf.getvalue()
  with self.assertRaisesRegex(Rejected,"nonwhite perimeter"):fullscreen_stock_batch(t)
 def test_four_stable(self):
  t=Fake();n=[]
  def read(v):n.append(v);return batch(v)
  r=static_preflight(t,delay=lambda _:None,read=read);self.assertEqual(len(n),4);self.assertEqual(r,batch(t))
 def test_full_png_drift_stops_preflight(self):
  t=Fake();n=0
  def read(v):
   nonlocal n
   n+=1;return ('identity','digest1'if n<3 else'digest2')
  with self.assertRaisesRegex(Rejected,'stock-only full PNG'):static_preflight(t,delay=lambda _:None,read=read)
 def test_identity_drift_stops_preflight(self):
  t=Fake();n=0
  def read(v):
   nonlocal n
   n+=1;return ('identity1'if n<3 else'identity2','digest')
  with self.assertRaises(Rejected):static_preflight(t,delay=lambda _:None,read=read)
 def test_pair_rejects_mismatch_to_preflight(self):
  s=Fake();t=Fake();ini=batch(s);so={'stock':{'wall_s':.01,'cpu_s':.01},'socket':{'wall_s':.01,'cpu_s':.01}};dep={'wall_s':1.,'cpu_s':1.}
  with patch('benchmark_fullscreen.batch',return_value=(ini[0],'different')):
   with self.assertRaisesRegex(Rejected,'drift against stock-only preflight'):compare(s,t,ini,so,dep,1.)
 def test_pair_equal_unchanged_gate(self):
  s=Fake();t=Fake();ini=batch(s);so={'stock':{'wall_s':.01,'cpu_s':.01},'socket':{'wall_s':.01,'cpu_s':.01}};dep={'wall_s':1.,'cpu_s':1.};n=[]
  def clock(fn):
   n.append(1);return fn(),{'wall_s':2.,'cpu_s':1.}
  with patch('benchmark_fullscreen.local_namespace'),patch('benchmark_fullscreen.timed',side_effect=clock):
   r=compare(s,t,ini,so,dep,1.);self.assertEqual(len(n),10);self.assertEqual(r['pairs'],5);self.assertEqual(r['full_png_sha256'],ini[1]);self.assertFalse(r['adopt'])
if __name__=='__main__':unittest.main()
