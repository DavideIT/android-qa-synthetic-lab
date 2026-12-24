import pathlib,sys,unittest,io,contextlib,json
from unittest.mock import Mock,patch
sys.path.insert(0,str(pathlib.Path(__file__).parent))
import arm64_probe as p
BASE={'boot_id':'12345678-1234-1234-1234-123456789abc','android_id':'1234567890abcdef','user':'0','packages':'','all_packages':'','size':'Physical size: 720x1280','density':'Physical density: 320','config':'config: synthetic fixture','rotation':'0','auto_rotation':'0','font_scale':'1.0'}
class Clock:
 def __init__(self):self.now=0
 def time(self):return self.now
 def sleep(self,s):self.now+=s
class Tests(unittest.TestCase):
 def setUp(self):self.clock=Clock();self.backend=Mock();self.buf=io.StringIO()
 def freeze(self,seq,locked=False,expected=None):
  self.backend.sample_baseline.side_effect=seq;self.backend.baseline.side_effect=seq
  with contextlib.redirect_stdout(self.buf):return p.freeze_baseline(self.backend,self.clock.time,self.clock.sleep,locked,expected)
 def rows(self):return [json.loads(l.split(' ',1)[1]) for l in self.buf.getvalue().splitlines()]
 def test_cold_android_id_null_then_valid(self):
  r,s=self.freeze([{**BASE,'android_id':'null'},BASE,BASE,BASE]);self.assertEqual(r,BASE);self.assertEqual(s['full_reads'],4);self.assertEqual(s['stable_span_seconds'],5);self.assertEqual(self.rows()[0]['pending_fields'],['android_id'])
 def test_cold_multiple_pending_then_valid(self):
  r,s=self.freeze([{**BASE,'boot_id':'','android_id':'null','user':''},{**BASE,'android_id':'null'},BASE,BASE,BASE]);self.assertEqual(s['full_reads'],5)
 def test_boot_id_format_rejected(self):
  with self.assertRaises(RuntimeError):self.freeze([{**BASE,'boot_id':'-'*36}])
  self.assertEqual(self.rows()[-1]['invalid_fields'],['boot_id'])
 def test_user_nonzero_never_waited(self):
  with self.assertRaises(RuntimeError):self.freeze([{**BASE,'user':'10'}])
  self.assertEqual(self.rows()[-1]['invalid_fields'],['user'])
 def test_invalid_nonempty_android_id_never_waited(self):
  with self.assertRaises(RuntimeError):self.freeze([{**BASE,'android_id':'not an id'}])
  self.assertEqual(self.rows()[-1]['invalid_fields'],['android_id'])
 def test_partially_pinned_id_drift(self):
  with self.assertRaises(RuntimeError):self.freeze([{**BASE,'android_id':'null'},{**BASE,'boot_id':'abcdef12-3456-789a-bcde-123456789abc','android_id':'null'}])
  self.assertEqual(self.rows()[-1]['changed_fields'],['boot_id'])
 def test_partial_identity_loss_not_waited(self):
  with self.assertRaises(RuntimeError):self.freeze([{**BASE,'user':'null'},{**BASE,'android_id':'null'}])
  self.assertEqual(self.rows()[-1]['changed_fields'],['android_id'])
 def test_permanent_null_bounded(self):
  with self.assertRaises(RuntimeError):self.freeze([{**BASE,'android_id':'null'}]*12)
  self.assertEqual(self.backend.sample_baseline.call_count,12);self.assertEqual(self.rows()[-1]['status'],'expired');self.assertEqual(self.clock.now,27.5)
 def test_config_streak_reset(self):
  a={**BASE,'config':'config: changed'};r,s=self.freeze([BASE,BASE,a,a,a]);self.assertEqual(s['full_reads'],5);self.assertEqual(self.rows()[2]['changed_fields'],['config'])
 def test_postprofile_immutable_pin(self):
  e={k:BASE[k] for k in p.IMMUTABLE_KEYS}
  with self.assertRaises(RuntimeError):self.freeze([{**BASE,'android_id':'abcdef0123456789'}],True,e)
  self.assertEqual(self.rows()[-1]['changed_fields'],['android_id'])
 def test_postprofile_rotation_lock(self):
  with self.assertRaises(RuntimeError):self.freeze([{**BASE,'rotation':'1'}],True,{k:BASE[k] for k in p.IMMUTABLE_KEYS})
 def test_no_package_residue(self):
  with self.assertRaises(RuntimeError):self.freeze([{**BASE,'all_packages':'package:org.synthetic.extra'}])
 def test_names_only(self):
  altered={**BASE,'android_id':'abcdef0123456789'}
  self.assertEqual(p.baseline_diff(BASE,altered),['android_id']);self.assertNotIn(BASE['android_id'],json.dumps(p.baseline_diff(BASE,altered)))
 def test_explicit_user_and_closing_guards(self):
  r=p.Real(pathlib.Path('.'),'adb');r.gate=Mock()
  mapping={('cat','/proc/sys/kernel/random/boot_id'):BASE['boot_id'],('settings','--user','0','get','secure','android_id'):BASE['android_id'],('am','get-current-user'):'0',('pm','list','packages','-3','--user','0'):'',('pm','list','packages','-3','-u','--user','0'):'',('wm','size'):BASE['size'],('wm','density'):BASE['density'],('am','get-config'):BASE['config'],('settings','--user','0','get','system','user_rotation'):'0',('settings','--user','0','get','system','accelerometer_rotation'):'0',('settings','--user','0','get','system','font_scale'):'1.0'}
  r.text=Mock(side_effect=lambda _,*q:mapping[q]);self.assertEqual(r.sample_baseline(),BASE);self.assertEqual(r.gate.call_count,2);self.assertEqual(r.text.call_args_list.count(unittest.mock.call('shell','settings','--user','0','get','secure','android_id')),2)
 def test_public_diagnostic_no_raw_values(self):
  with self.assertRaises(RuntimeError):self.freeze([BASE,{**BASE,'android_id':'abcdef0123456789'}])
  self.assertNotIn(BASE['android_id'],self.buf.getvalue());self.assertNotIn('abcdef0123456789',self.buf.getvalue());self.assertNotIn(BASE['boot_id'],self.buf.getvalue())
if __name__=='__main__':unittest.main()
