import json,struct,unittest,zlib
from benchmark import Rejected, assess,batch,png_sha,identify,Stock,SocketClient,PKG,SERIAL

def chunk(t,b):return struct.pack('>I',len(b))+t+b+struct.pack('>I',zlib.crc32(t+b)&0xffffffff)
def png(w=720,h=1280,value=0):
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\x00'+bytes([value])*(w*3))*h))+chunk(b'IEND',b'')
class Fake:
 def __init__(self):self.id='42';self.did=SERIAL;self.boot='1';self.image=png();self.focus=PKG+'/.MainActivity';self.count=0;self.extra=False
 def list(self):return [(self.did,'device')]+([('other','device')]if self.extra else[])
 def state(self):return 'device'
 def serial(self):return self.did
 def exec(self,cmd):
  if cmd=='screencap -p':return self.image
  return {'getprop sys.boot_completed':self.boot,'getprop ro.build.version.sdk':'30','getprop ro.product.cpu.abi':'x86_64','cat /proc/sys/kernel/random/boot_id':'aabbccdd-1111-2222-3333-aabbccddeeff',f'pidof {PKG}':self.id,'dumpsys activity activities':f'mResumedActivity: ActivityRecord{{aaa u0 {self.focus} t2}}\nmResumedActivity: null'}[cmd].encode()
class Verify(unittest.TestCase):
 def test_valid(self):
  t=Fake();i,h=batch(t);self.assertEqual(h,png_sha(t.image));self.assertEqual(i[0],SERIAL)
 def test_bad_png_crc(self):
  b=bytearray(png());b[-1]^=1
  with self.assertRaises(Rejected):png_sha(bytes(b))
 def test_wrong_png_dimensions(self):
  with self.assertRaises(Rejected):png_sha(png(10,10))
 def test_trailing_png(self):
  with self.assertRaises(Rejected):png_sha(png()+b'x')
 def test_focus(self):
  t=Fake();t.focus='other/.Activity'
  with self.assertRaises(Rejected):identify(t)
 def test_multi_device(self):
  t=Fake();t.extra=True
  with self.assertRaises(Rejected):identify(t)
 def test_reboot(self):
  t=Fake();t.boot='0'
  with self.assertRaises(Rejected):identify(t)
 def test_pid_drift_within_capture(self):
  class F(Fake):
   def exec(s,cmd):
    if cmd=='screencap -p':s.id='43'
    return super().exec(cmd)
  with self.assertRaises(Rejected):batch(F())
 def test_unapproved_command_stock(self):
  with self.assertRaises(Rejected):Stock('/not/run').exec('input tap 1 1')
 def test_unapproved_command_socket(self):
  with self.assertRaises(Rejected):SocketClient.__new__(SocketClient).exec('input tap 1 1')
 def rows(self,a=5.,b=1.):return [{'method':m,'identity':'i','png_sha256':'p','wall_s':a if m=='stock'else b,'cpu_s':a if m=='stock'else b}for i in range(5)for m in (('stock','socket')if i%2==0 else('socket','stock'))]
 def setup(self):return {'stock':{'wall_s':0.01,'cpu_s':0.01},'socket':{'wall_s':0.1,'cpu_s':0.1}}
 def test_adopt_if_net_gain(self):
  r=assess(self.rows(),self.setup(),{'wall_s':1.,'cpu_s':1.},100.);self.assertTrue(r['adopt']);self.assertGreater(r['client_warm_speedup_x'],r['whole_fixture_cold_speedup_x'])
 def test_no_adopt_setup_overhead(self):
  r=assess(self.rows(),self.setup(),{'wall_s':30.,'cpu_s':30.});self.assertFalse(r['adopt']);self.assertGreater(r['client_warm_speedup_x'],1);self.assertLess(r['client_cold_5batch_end_to_end_speedup_x'],1)
 def test_no_adopt_slower(self):self.assertFalse(assess(self.rows(1,2),self.setup(),{'wall_s':1.,'cpu_s':1.})['adopt'])
 def test_reject_changed_png(self):
  r=self.rows();r[3]['png_sha256']='different'
  with self.assertRaises(Rejected):assess(r,self.setup(),{'wall_s':1.,'cpu_s':1.})
 def test_reject_changed_identity(self):
  r=self.rows();r[3]['identity']='different'
  with self.assertRaises(Rejected):assess(r,self.setup(),{'wall_s':1.,'cpu_s':1.})
 def test_reject_bad_count(self):
  with self.assertRaises(Rejected):assess(self.rows()[:-1],self.setup(),{'wall_s':1.,'cpu_s':1.})
if __name__=='__main__':unittest.main()
