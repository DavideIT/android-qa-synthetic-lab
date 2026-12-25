import contextlib,io,unittest
import importlib.util,pathlib,sys
_spec=importlib.util.spec_from_file_location('native_guard',pathlib.Path(__file__).with_name('native_guard.py'))
d=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(d)
P={'BOOT':'1','PACKAGE':'package:/system/framework/framework-res.apk','SDK':'34','ABI':'arm64-v8a','ABI64':'arm64-v8a','MACHINE':'aarch64','BRIDGE':'0','SIZE':'Physical size: 720x1280','DENSITY':'Physical density: 320','GLES_PROP':'196610','SURFACE':d.GLES}
class Fake:
    def __init__(self):self.calls=[];self.fail=None;self.override={};self.gates=[]
    def __call__(self,args):
        self.calls.append(args)
        t=tuple(args)
        if t==self.fail:return 1,'SENSITIVE_INVALID_TEXT'
        if t in self.override:return 0,self.override[t]
        if args[:3]==['-T','sh','-s']:return 0,'\n'.join('__'+k+'__\n'+P[k] for k,_ in d.PROBES)
        for k,a in d.PROBES:
            if args==a:return 0,P[k]
        if args==['id','-u']:return 0,'0'
        if args==['cat','/proc/sys/kernel/random/boot_id']:return 0,'12345678-1234-1234-1234-123456789abc'
        if args[1:]==['-S','OUTPUT']:return 0,'-P OUTPUT ACCEPT\n-A OUTPUT -j '+d.CHAIN
        if args[1:]==['-S',d.CHAIN]:return 0,'\n'.join('-A '+d.CHAIN+' '+' '.join(r) for r in d.RULES)
        return 0,''
    def guard(self,stage):self.gates.append(stage)
class Test(unittest.TestCase):
    def go(self,f):
        with contextlib.redirect_stdout(io.StringIO()) as s:
            d.diagnose(f,f.guard,lambda:None)
        self.assertNotIn('SENSITIVE',s.getvalue())
        return s.getvalue()
    def hold(self,f,stage,actual):
        with contextlib.redirect_stdout(io.StringIO()) as s:
            with self.assertRaises(d.Hold) as e:d.diagnose(f,f.guard,lambda:None)
        self.assertEqual((e.exception.stage,e.exception.actual),(stage,actual))
        self.assertNotIn('SENSITIVE',s.getvalue())
    def test_pass(self):
        f=Fake();self.assertIn('PASS_NO_APP_NO_PNG',self.go(f));self.assertEqual(f.gates,['PRE_PROFILE','POST_INSTALL','FINAL'])
        self.assertEqual(len([c for c in f.calls if c[1:2]==['-N']]),2)
    def test_uid(self):
        f=Fake();f.override[('id','-u')]='2000';self.hold(f,'PRE_INSTALL_UID','UNPRIVILEGED')
        self.assertFalse(any(c[0] in ('iptables','ip6tables') for c in f.calls))
    def test_uid_unknown(self):
        f=Fake();f.override[('id','-u')]='SENSITIVE_INVALID_TEXT';self.hold(f,'PRE_INSTALL_UID','MALFORMED')
    def test_bridge(self):
        f=Fake();f.override[('getprop','ro.dalvik.vm.native.bridge')]='';self.hold(f,'PROFILE1_BRIDGE','MISMATCH')
    def test_v4_chain(self):
        f=Fake();f.fail=('iptables','-N',d.CHAIN);self.hold(f,'iptables_NEW_CHAIN','NONZERO')
        self.assertFalse(any(c[0]=='ip6tables' for c in f.calls))
    def test_v6_chain(self):
        f=Fake();f.fail=('ip6tables','-N',d.CHAIN);self.hold(f,'ip6tables_NEW_CHAIN','NONZERO')
    def test_v6_insert(self):
        f=Fake();f.fail=('ip6tables','-I','OUTPUT','1','-j',d.CHAIN);self.hold(f,'ip6tables_INSERT_OUTPUT','NONZERO')
    def test_first_rule(self):
        f=Fake();f.override[('iptables','-S','OUTPUT')]='-P OUTPUT ACCEPT\n-A OUTPUT -j OTHER\n-A OUTPUT -j '+d.CHAIN;self.hold(f,'LIVE_iptables_OUTPUT_FIRST','OTHER_RULE_FIRST')
    def test_rule_order(self):
        f=Fake();f.override[('ip6tables','-S',d.CHAIN)]='\n'.join('-A '+d.CHAIN+' '+' '.join(r) for r in reversed(d.RULES));self.hold(f,'LIVE_ip6tables_CHAIN_ORDER','WRONG_ORDER_OR_RENDERING')
    def test_rule_presence(self):
        f=Fake();f.fail=('iptables','-C',d.CHAIN,*d.RULES[1]);self.hold(f,'LIVE_iptables_CHECK_2','NONZERO')
    def test_batch_bad(self):
        with self.assertRaises(d.Hold) as e:d.batch_parse('SENSITIVE')
        self.assertEqual(e.exception.actual,'FIRST_MARKER')
    def test_batch_count(self):
        with self.assertRaises(d.Hold) as e:d.batch_parse('__BOOT__\n1')
        self.assertEqual(e.exception.actual,'WRONG_FIELD_COUNT')
    def test_batch_order(self):
        s='\n'.join('__'+k+'__\n'+P[k] for k,_ in d.PROBES)
        with self.assertRaises(d.Hold) as e:d.batch_parse(s.replace('__SDK__','__BAD__'))
        self.assertEqual(e.exception.actual,'MARKER_ORDER')
    def test_timeout(self):
        with contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(d.Hold) as e:d.checked(lambda a:(124,'SENSITIVE'),'TIMEOUT_TEST',[])
        self.assertEqual(e.exception.actual,'TIMEOUT')
if __name__=='__main__':unittest.main()
