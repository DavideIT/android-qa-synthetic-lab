import unittest,io,contextlib,importlib.util,pathlib
spec=importlib.util.spec_from_file_location('admin_guard',pathlib.Path(__file__).with_name('admin_guard.py'))
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
g=a.g
P={'BOOT':'1','PACKAGE':'package:/system/framework/framework-res.apk','SDK':'34','ABI':'arm64-v8a','ABI64':'arm64-v8a','MACHINE':'aarch64','BRIDGE':'0','SIZE':'Physical size: 720x1280','DENSITY':'Physical density: 320','GLES_PROP':'196610','SURFACE':g.GLES}
class Fake:
    def __init__(self):self.adb_calls=[];self.admin_calls=[];self.gates=[];self.adb_over={};self.admin_over={}
    def adb(self,args):
        self.adb_calls.append(args)
        if tuple(args) in self.adb_over:return self.adb_over[tuple(args)]
        if args[:3]==['-T','sh','-s']:return 0,'\n'.join('__'+k+'__\n'+P[k] for k,_ in g.PROBES)
        for k,r in g.PROBES:
            if args==r:return 0,P[k]
        if args==['id','-u']:return 0,'2000'
        if args==['cat','/proc/sys/kernel/random/boot_id']:return 0,'12345678-1234-1234-1234-123456789abc'
        raise AssertionError('unexpected adb command')
    def admin(self,args):
        self.admin_calls.append(args)
        assert a.permitted_admin(args)
        if tuple(args) in self.admin_over:return self.admin_over[tuple(args)]
        if args==['id','-u']:return 0,'0'
        if args==['cat','/proc/sys/kernel/random/boot_id']:return 0,'12345678-1234-1234-1234-123456789abc'
        if args[1:]==['-S','OUTPUT']:return 0,'-P OUTPUT ACCEPT\n-A OUTPUT -j '+g.CHAIN
        if args[1:]==['-S',g.CHAIN]:return 0,'\n'.join('-A '+g.CHAIN+' '+' '.join(r) for r in g.RULES)
        return 0,''
    def host(self,step):self.gates.append(step)
class Test(unittest.TestCase):
    def go(self,f):
        with contextlib.redirect_stdout(io.StringIO()) as s:a.qualify(f.adb,f.admin,f.host,lambda:None)
        self.assertNotIn('SENSITIVE',s.getvalue());return s.getvalue()
    def hold(self,f,stage,actual):
        with contextlib.redirect_stdout(io.StringIO()) as s:
            with self.assertRaises(g.Hold) as e:a.qualify(f.adb,f.admin,f.host,lambda:None)
        self.assertEqual((e.exception.stage,e.exception.actual),(stage,actual));self.assertNotIn('SENSITIVE',s.getvalue())
    def test_pass(self):
        f=Fake();self.assertIn('PASS_NO_APP_NO_PNG',self.go(f))
        self.assertEqual(f.gates,['PRE_PROFILE','PRE_ADMIN','POST_INSTALL','FINAL'])
        self.assertFalse(any(c[0] in ('iptables','ip6tables') for c in f.adb_calls))
        self.assertEqual(len([c for c in f.admin_calls if c[1:2]==['-N']]),2)
    def test_no_adb_root(self):
        f=Fake();f.adb_over[('id','-u')]=(0,'0');self.hold(f,'PRE_ADB_UID','ROOT');self.assertEqual(f.admin_calls,[])
    def test_bad_adb_uid(self):
        f=Fake();f.adb_over[('id','-u')]=(0,'SENSITIVE');self.hold(f,'PRE_ADB_UID','MALFORMED')
    def test_admin_uid(self):
        f=Fake();f.admin_over[('id','-u')]=(0,'2000');self.hold(f,'PRE_ADMIN_UID','UNPRIVILEGED')
        self.assertFalse(any(c[0] in ('iptables','ip6tables') for c in f.admin_calls))
    def test_admin_boot_drift(self):
        f=Fake();f.admin_over[('cat','/proc/sys/kernel/random/boot_id')]=(0,'aaaaaaaa-1234-1234-1234-123456789abc');self.hold(f,'ADMIN_ADB_SAME_BOOT','MISMATCH')
    def test_v4_chain_failure(self):
        f=Fake();f.admin_over[('iptables','-N',g.CHAIN)]=(1,'SENSITIVE');self.hold(f,'iptables_NEW_CHAIN','NONZERO')
        self.assertFalse(any(c[0]=='ip6tables' for c in f.admin_calls))
    def test_v6_chain_failure(self):
        f=Fake();f.admin_over[('ip6tables','-N',g.CHAIN)]=(1,'SENSITIVE');self.hold(f,'ip6tables_NEW_CHAIN','NONZERO')
    def test_v6_first_rule(self):
        f=Fake();f.admin_over[('ip6tables','-S','OUTPUT')]=(0,'-A OUTPUT -j OTHER\n-A OUTPUT -j '+g.CHAIN);self.hold(f,'LIVE_ADMIN_ip6tables_OUTPUT_FIRST','OTHER_RULE_FIRST')
    def test_v4_rule_order(self):
        f=Fake();f.admin_over[('iptables','-S',g.CHAIN)]=(0,'\n'.join('-A '+g.CHAIN+' '+' '.join(r) for r in reversed(g.RULES)));self.hold(f,'LIVE_ADMIN_iptables_CHAIN_ORDER','WRONG_ORDER_OR_RENDERING')
    def test_admin_allowlist(self):
        for cmd in (['sh','-c','id'],['iptables','-F'],['iptables','-I','OUTPUT','1','-j','ACCEPT'],['cat','/data/local/tmp/x'],['id','-u','extra'],['iptables','-S','INPUT']):
            self.assertFalse(a.permitted_admin(cmd))
        self.assertTrue(a.permitted_admin(['id','-u']))
        self.assertTrue(a.permitted_admin(['ip6tables','-C',g.CHAIN,*g.RULES[1]]))
if __name__=='__main__':unittest.main()
