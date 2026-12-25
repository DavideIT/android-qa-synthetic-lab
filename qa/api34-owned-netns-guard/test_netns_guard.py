import unittest,contextlib,io,pathlib,importlib.util,types,subprocess
from unittest.mock import patch
def load(name):
    sp=importlib.util.spec_from_file_location(name,pathlib.Path(__file__).with_name(name+'.py'))
    m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return m
h=load('netns_admin');n=load('netns_guard');g=h.g
class Test(unittest.TestCase):
    def safe(self,fn):
        with contextlib.redirect_stdout(io.StringIO()) as s:v=fn()
        self.assertNotIn('SENSITIVE',s.getvalue());return v
    def hold(self,fn,stage,actual):
        with contextlib.redirect_stdout(io.StringIO()) as s:
            with self.assertRaises((h.g.Hold,n.g.Hold)) as e:fn()
        self.assertEqual((e.exception.stage,e.exception.actual),(stage,actual))
        self.assertNotIn('SENSITIVE',s.getvalue())
    def test_errno(self):
        for rc,raw,w in [(0,'','OK'),(1,'Operation not permitted','PERMISSION_DENIED'),(127,'','COMMAND_MISSING'),(1,'No such file or directory','COMMAND_OR_PATH_UNAVAILABLE'),(1,'chain already exists','CHAIN_OR_OBJECT_EXISTS'),(1,"can't initialize iptables table",'TABLE_OR_PROTOCOL_UNAVAILABLE'),(124,'','TIMEOUT'),(1,'SENSITIVE','NONZERO_OTHER')]:self.assertEqual(h.classify(rc,raw),w)
    def test_stat(self):
        self.assertEqual(h.starttime('123 (process ) name) '+' '.join(['S']+['0']*18+['999']+['0']*5)),999)
        self.hold(lambda:h.starttime('bad'),'ADMIN_STARTTIME','MALFORMED')
    def test_inode(self):
        self.assertEqual(h.net_inode('net:[4026532345]\n'),4026532345)
        self.hold(lambda:h.net_inode('SENSITIVE'),'NETNS_READLINK','MALFORMED')
    def test_namespace(self):
        f=types.SimpleNamespace(st_dev=4,st_ino=20);host=types.SimpleNamespace(st_dev=4,st_ino=10)
        self.safe(lambda:h.namespace_identity(f,host,20))
        self.hold(lambda:h.namespace_identity(f,f,20),'NETNS_NOT_HOST','SAME_AS_HOST')
        self.hold(lambda:h.namespace_identity(f,host,30),'NETNS_ADB_MATCH','MISMATCH')
    def test_metadata(self):
        c={'Id':'a'*64,'Name':'/synthetic-api34-1','Config':{'Labels':{'org.synthetic.owner':'synthetic-api34-1'}},'State':{'Running':True,'Pid':123},'HostConfig':{'NetworkMode':'bridge'}}
        self.assertEqual(self.safe(lambda:h.metadata([c],'a'*64,'synthetic-api34-1','synthetic-api34-1')),123)
        self.hold(lambda:h.metadata([c],'b'*64,'synthetic-api34-1','synthetic-api34-1'),'ADMIN_CONTAINER_IDENTITY','MISMATCH')
        c['State']['Pid']=1;self.hold(lambda:h.metadata([c],'a'*64,'synthetic-api34-1','synthetic-api34-1'),'ADMIN_CONTAINER_RUNNING_PID','MISMATCH')
    def test_policy(self):
        for x in (['sh','-c','id'],['iptables','-F'],['iptables','-I','OUTPUT','1','-j','ACCEPT'],['iptables','-S','INPUT'],['iptables','-D','OUTPUT','1'],['cat','/proc/self/ns/net']):self.assertFalse(h.allowed(x))
        self.assertTrue(h.allowed(['iptables','-N',g.CHAIN]));self.assertTrue(h.allowed(['ip6tables','-C',g.CHAIN,*g.RULES[1]]))
    def test_exec_pinned_fd(self):
        with patch.object(h.subprocess,'run',return_value=subprocess.CompletedProcess([],1,'SENSITIVE','Operation not permitted')) as p:
            with contextlib.redirect_stdout(io.StringIO()) as s:r=h.fixed_exec(['iptables','-N',g.CHAIN],17,{})
            self.assertIn('PERMISSION_DENIED',s.getvalue());self.assertNotIn('SENSITIVE',s.getvalue())
            self.assertEqual(p.call_args.args[0],['/usr/bin/nsenter','--net=/proc/self/fd/17','--','/usr/sbin/iptables','-N',g.CHAIN])
            self.assertEqual(p.call_args.kwargs['pass_fds'],(17,))
        self.hold(lambda:h.fixed_exec(['iptables','-F'],17,{}),'NETNS_COMMAND_POLICY','DENIED')
    def test_admin_sequence(self):
        calls=[];checks=[]
        def run(x):
            calls.append(x)
            if x[1:]==['-S','OUTPUT']:return 0,'-A OUTPUT -j '+g.CHAIN
            if x[1:]==['-S',g.CHAIN]:return 0,'\n'.join('-A '+g.CHAIN+' '+' '.join(r) for r in g.RULES)
            return 0,''
        self.safe(lambda:h.administer(run,lambda:checks.append(1)))
        self.assertEqual(checks,[1,1,1]);self.assertEqual([x for x in calls if x[1]=='-N'],[['iptables','-N',g.CHAIN],['ip6tables','-N',g.CHAIN]])
    def test_admin_stops_first_failure(self):
        calls=[]
        def run(x):calls.append(x);return 1,'SENSITIVE'
        self.hold(lambda:h.administer(run,lambda:None),'iptables_NEW_CHAIN','NONZERO')
        self.assertEqual(calls,[['iptables','-N',g.CHAIN]])
    def test_outer_inode(self):
        self.assertEqual(self.safe(lambda:n.inode(lambda x:(0,'net:[55]'),'ADB')),'55')
        self.hold(lambda:n.inode(lambda x:(0,'SENSITIVE'),'ADB'),'ADB_NETNS_FORMAT','MALFORMED')
    def test_outer_adb_state(self):
        P={'BOOT':'1','PACKAGE':'package:/system/a','SDK':'34','ABI':'arm64-v8a','ABI64':'arm64-v8a','MACHINE':'aarch64','BRIDGE':'0','SIZE':'Physical size: 720x1280','DENSITY':'Physical density: 320','GLES_PROP':'196610','SURFACE':n.g.GLES}
        calls=[];hosts=[];admins=[]
        def adb(x):
            calls.append(x)
            for k,args in n.g.PROBES:
                if x==args:return 0,P[k]
            if x==['id','-u']:return 0,'2000'
            if x==['cat','/proc/sys/kernel/random/boot_id']:return 0,'12345678-1234-1234-1234-123456789abc'
            if x==['readlink','/proc/self/ns/net']:return 0,'net:[55]'
            if x[:3]==['-T','sh','-s']:return 0,'\n'.join('__'+k+'__\n'+P[k] for k,_ in n.g.PROBES)
            raise AssertionError('unexpected command')
        self.safe(lambda:n.qualify(adb,lambda ni:admins.append(ni),lambda x:hosts.append(x),lambda:None))
        self.assertEqual(admins,['55']);self.assertEqual(hosts,['PRE_PROFILE','PRE_NETNS_ADMIN','POST_NETNS_ADMIN','FINAL'])
        self.assertFalse(any(c[0] in ('iptables','ip6tables') for c in calls))
if __name__=='__main__':unittest.main()
