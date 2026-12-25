#!/usr/bin/env python3
"""Offline admission tests. Never call Docker, ADB, GitHub or network."""
import copy,importlib.util,pathlib,struct,unittest,zlib
spec=importlib.util.spec_from_file_location('validate',pathlib.Path(__file__).with_name('validate.py'))
v=importlib.util.module_from_spec(spec);spec.loader.exec_module(v)
def chunk(tag,data):
 return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
def png(w=720,h=1280,filter_byte=0,broken=False):
 raw=(bytes([filter_byte])+b'\x11'*(w*3))*h
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',b'broken' if broken else zlib.compress(raw))+chunk(b'IEND',b'')
class GuardTest(unittest.TestCase):
 def setUp(self):
  self.env={'GITHUB_ACTIONS':'true','GITHUB_EVENT_NAME':'push','GITHUB_REPOSITORY':v.REPO,'GITHUB_REPOSITORY_ID':'1509988974','GITHUB_ACTOR':'DavideIT','GITHUB_ACTOR_ID':'19571992','GITHUB_TRIGGERING_ACTOR':'DavideIT','GITHUB_REF':v.REF,'GITHUB_RUN_ATTEMPT':'1','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_ARCH':'ARM64','RUNNER_OS':'Linux','GITHUB_SHA':'1'*40}
  self.event={'repository':{'id':1509988974,'full_name':v.REPO,'private':False},'sender':{'id':19571992,'login':'DavideIT'},'before':v.BASE,'after':self.env['GITHUB_SHA'],'ref':v.REF,'created':False,'deleted':False,'forced':False}
 def test_happy(self):v.event_guard(self.event,self.env)
 def test_every_env_malformed(self):
  for key in self.env:
   with self.subTest(key=key):
    bad=self.env.copy();bad[key]='other'
    with self.assertRaises((ValueError,KeyError)):v.event_guard(self.event,bad)
 def test_every_event_flag(self):
  for key in ('created','deleted','forced'):
   for val in (0,True,None):
    with self.subTest(key=key,val=val):
     bad=copy.deepcopy(self.event);bad[key]=val
     with self.assertRaises(ValueError):v.event_guard(bad,self.env)
 def test_event_ref_hash(self):
  for key in ('ref','before','after'):
   bad=self.event.copy();bad[key]='2'*40
   with self.assertRaises(ValueError):v.event_guard(bad,self.env)
 def test_public_repo_exact(self):
  for key,val in (('id','1509988974'),('private',0),('private',True),('full_name','other/repo')):
   bad=copy.deepcopy(self.event);bad['repository'][key]=val
   with self.assertRaises(ValueError):v.event_guard(bad,self.env)
 def test_exact_sender(self):
  for key,val in (('id','19571992'),('id',1234),('login','other')):
   bad=copy.deepcopy(self.event);bad['sender'][key]=val
   with self.assertRaises(ValueError):v.event_guard(bad,self.env)
class ReadbackTest(unittest.TestCase):
 def setUp(self):
  self.p={'boot':'1','package':'package:/system/framework/framework-res.apk','sdk':'34','abi':'arm64-v8a','abi64':'arm64-v8a','machine':'aarch64','bridge':'0','size':'Physical size: 720x1280','density':'Physical density: 320','gles_prop':'196610','surface':'GLES: generic vendor, generic renderer, OpenGL ES 3.2'}
 def test_native(self):self.assertTrue(v.profile(self.p,png())['png']['scanlines_verified'])
 def test_exact_native_and_profile(self):
  for k,val in [('boot','0'),('package','garbage'),('sdk','35'),('abi','x86_64'),('abi64','x86_64'),('machine','x86_64'),('bridge','libndk_translation.so'),('size','Physical size: 720x1280\nOverride size: 600x800'),('density','Physical density: 320\nOverride density: 300'),('gles_prop','0'),('surface','No renderer'),('surface','GLES: only vendor')]:
   with self.subTest(k=k):
    bad=self.p.copy();bad[k]=val
    with self.assertRaises(ValueError):v.profile(bad,png())
 def test_bad_png(self):
  img=png()
  for bad in (b'junk',img[:-1],img+b'x',png(w=719),png(filter_byte=9),png(broken=True),img[:40]+bytes([img[40]^1])+img[41:]):
   with self.assertRaises((ValueError,zlib.error)):v.png_profile(bad)
class DockerMetaTest(unittest.TestCase):
 def setUp(self):
  self.c={'Id':'cid','Image':'img','Config':{'Labels':{'org.synthetic.owner':'owner'},'Env':['PATH=/bin']},'Mounts':[{'Type':'volume'}],'HostConfig':{'NetworkMode':'default','Privileged':True,'Binds':None,'RestartPolicy':{'Name':'no','MaximumRetryCount':0},'Dns':['192.0.2.1'],'PortBindings':{'5555/tcp':[{'HostIp':'127.0.0.1','HostPort':'16555'}]}},'NetworkSettings':{'Ports':{'5555/tcp':[{'HostIp':'127.0.0.1','HostPort':'16555'}]},'Networks':{'bridge':{'NetworkID':'net','GlobalIPv6Address':'','GlobalIPv6PrefixLen':0}}}}
 def test_clean(self):self.assertTrue(v.docker_meta(self.c,['PATH=/bin'],'net','owner','cid','img')['container_env_equals_public_image'])
 def test_ownership_bad(self):
  for key in ('Id','Image'):
   bad=copy.deepcopy(self.c);bad[key]='other'
   with self.assertRaises(ValueError):v.docker_meta(bad,['PATH=/bin'],'net','owner','cid','img')
 def test_host_bind_or_network_bad(self):
  for key,value in [('Binds',['/host:/guest']),('NetworkMode','host'),('Dns',['1.1.1.1']),('PortBindings',{'5555/tcp':[{'HostIp':'0.0.0.0','HostPort':'16555'}]})]:
   bad=copy.deepcopy(self.c);bad['HostConfig'][key]=value
   with self.assertRaises(ValueError):v.docker_meta(bad,['PATH=/bin'],'net','owner','cid','img')
 def test_env_bad(self):
  for key in ('TOKEN','SECRET','CREDENTIAL','PASSWORD'):
   bad=copy.deepcopy(self.c);bad['Config']['Env']=[key+'=example']
   with self.assertRaises(ValueError):v.docker_meta(bad,bad['Config']['Env'],'net','owner','cid','img')
  bad=copy.deepcopy(self.c);bad['Config']['Env']=['OTHER=/bin']
  with self.assertRaises(ValueError):v.docker_meta(bad,['PATH=/bin'],'net','owner','cid','img')
 def test_other_network_or_ipv6_bad(self):
  bad=copy.deepcopy(self.c);bad['NetworkSettings']['Networks']['other']={}
  with self.assertRaises(ValueError):v.docker_meta(bad,['PATH=/bin'],'net','owner','cid','img')
  bad=copy.deepcopy(self.c);bad['NetworkSettings']['Networks']['bridge']['GlobalIPv6Address']='::1'
  with self.assertRaises(ValueError):v.docker_meta(bad,['PATH=/bin'],'net','owner','cid','img')
if __name__=='__main__':unittest.main(verbosity=2)
