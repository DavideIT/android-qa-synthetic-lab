import unittest,json
from boot_diag import classify,scrub,props,logs,state,watch
class Probe(unittest.TestCase):
 def test_states(self):
    self.assertEqual(classify(None,{'rc':1,'values':{}}),'inspect_error')
    self.assertEqual(classify({'Running':False,'OOMKilled':True},{'rc':1,'values':{}}),'oom_killed')
    self.assertEqual(classify({'Running':False},{'rc':1,'values':{}}),'container_exited')
    self.assertEqual(classify({'Running':True},{'rc':124,'values':{}}),'property_command_error')
    self.assertEqual(classify({'Running':True},{'rc':0,'values':{'sys.boot_completed':'1'}}),'boot_completed')
 def test_filter_props(self):
    self.assertEqual(props('x',lambda a,t:(0,'sys.boot_completed=1\nunknown=private\nro.product.cpu.abi=arm64-v8a',''))['values'],{'sys.boot_completed':'1','ro.product.cpu.abi':'arm64-v8a'})
 def test_filter_state(self):
    s=state('x',lambda a,t:(0,json.dumps({'Running':True,'Secret':'PRIVATE'}),''))
    self.assertNotIn('Secret',s)
 def test_scrub(self):
    s=scrub('binder token=abc https://fake.com?a=secret 10.1.2.3')
    self.assertNotIn('abc',s);self.assertNotIn('fake.com',s);self.assertNotIn('10.1.2.3',s)
 def test_logs_bound(self):
    d=logs('x',lambda a,t:(0,'\n'.join(['not relevant']*20+['binder fault']*30),''))
    self.assertEqual(len(d['container']['matched_tail']),18)
 def test_timeout_cap(self):
    with self.assertRaises(ValueError):watch('x',cap=121)
 def test_success_watch(self):
    o=[]
    def f(a,t):
        if a[1]=='inspect':return 0,'{"Running":true}',''
        return 0,'sys.boot_completed=1',''
    self.assertTrue(watch('x',invoke=f,emit=lambda s,**kw:o.append(json.loads(s))))
    self.assertEqual(len(o),1)
 def test_exit_watch(self):
    o=[]
    def f(a,t):
        if a[1]=='inspect':return 0,'{"Running":false,"OOMKilled":true}',''
        return 0,'binder fault',''
    self.assertFalse(watch('x',invoke=f,emit=lambda s,**kw:o.append(json.loads(s))))
    self.assertEqual(o[-1]['boot_failure']['category'],'oom_killed')
 def test_timeout_watch(self):
    now=[0.0];o=[]
    def f(a,t):
        if a[1]=='inspect':return 0,'{"Running":true}',''
        return 0,'sys.boot_completed=0',''
    self.assertFalse(watch('x',invoke=f,clock=lambda:now[0],sleep=lambda x:now.__setitem__(0,now[0]+x),emit=lambda s,**kw:o.append(json.loads(s))))
    self.assertEqual(now[0],120);self.assertEqual(o[-1]['boot_failure']['category'],'boot_pending')
if __name__=='__main__':unittest.main()
