#!/usr/bin/env python3
"""Root-only generic isolated container netns admin; fixed command policy."""
import importlib.util,pathlib,subprocess,re,sys,os,json
spec=importlib.util.spec_from_file_location('native_guard',pathlib.Path(__file__).with_name('native_guard.py'))
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
def classify(rc,stderr):
    if rc==0:return 'OK'
    if rc==124:return 'TIMEOUT'
    if rc==127:return 'COMMAND_MISSING'
    s=stderr.casefold()
    if any(x in s for x in ('permission denied','operation not permitted','you must be root')):return 'PERMISSION_DENIED'
    if any(x in s for x in ('no such file or directory','command not found','failed to execute')):return 'COMMAND_OR_PATH_UNAVAILABLE'
    if any(x in s for x in ('chain already exists','file exists')):return 'CHAIN_OR_OBJECT_EXISTS'
    if any(x in s for x in ('table does not exist','can\'t initialize iptables table','cannot initialize iptables table','protocol not supported')):return 'TABLE_OR_PROTOCOL_UNAVAILABLE'
    return 'NONZERO_OTHER'
def metadata(j,cid,name,owner):
    g.require(isinstance(j,list) and len(j)==1,'ADMIN_CONTAINER_COUNT')
    c=j[0]
    g.require(c.get('Id')==cid and c.get('Name')=='/'+name and c.get('Config',{}).get('Labels',{}).get('org.synthetic.owner')==owner,'ADMIN_CONTAINER_IDENTITY')
    st=c.get('State',{});p=st.get('Pid')
    g.require(st.get('Running') is True and type(p) is int and p>1,'ADMIN_CONTAINER_RUNNING_PID')
    g.require(c.get('HostConfig',{}).get('NetworkMode') in ('default','bridge'),'ADMIN_CONTAINER_BRIDGE')
    return p
def starttime(stat):
    tail=stat[stat.rfind(')')+2:].split()
    if stat.rfind(')')<1 or len(tail)<20 or not tail[19].isdigit():raise g.Hold('ADMIN_STARTTIME','MALFORMED')
    return int(tail[19])
def net_inode(raw):
    m=re.fullmatch(r'net:\[([1-9][0-9]*)\]',raw.strip())
    if not m:raise g.Hold('NETNS_READLINK','MALFORMED')
    return int(m[1])
def namespace_identity(fs,hs,adb_inode):
    g.require((fs.st_dev,fs.st_ino)!=(hs.st_dev,hs.st_ino),'NETNS_NOT_HOST','SAME_AS_HOST')
    g.require(fs.st_ino==adb_inode,'NETNS_ADB_MATCH')
def allowed(args):
    for tool in ('iptables','ip6tables'):
        if args in ([tool,'-N',g.CHAIN],[tool,'-I','OUTPUT','1','-j',g.CHAIN],[tool,'-S','OUTPUT'],[tool,'-S',g.CHAIN]):return True
        if any(args in ([tool,'-A',g.CHAIN,*r],[tool,'-C',g.CHAIN,*r]) for r in g.RULES):return True
    return False
def fixed_exec(args,fd,env):
    if not allowed(args):raise g.Hold('NETNS_COMMAND_POLICY','DENIED')
    p=subprocess.run(['/usr/bin/nsenter','--net=/proc/self/fd/'+str(fd),'--','/usr/sbin/'+args[0],*args[1:]],pass_fds=(fd,),stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8',errors='replace',timeout=8,env=env)
    actual=classify(p.returncode,p.stderr)
    g.emit('NETNS_'+args[0]+'_'+{'-N':'NEW_CHAIN','-A':'ADD','-I':'INSERT','-S':'LIST','-C':'CHECK'}[args[1]],'OK',actual)
    return p.returncode,p.stdout
def acquire(cid,name,owner,adb_inode,env):
    def inspect():
        p=subprocess.run(['/usr/bin/docker','inspect',cid],stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8',errors='strict',timeout=8,env=env)
        if p.returncode:raise g.Hold('ADMIN_INSPECT',classify(p.returncode,p.stderr))
        return metadata(json.loads(p.stdout),cid,name,owner)
    p=inspect();proc=os.open('/proc/'+str(p),os.O_RDONLY|os.O_DIRECTORY|os.O_CLOEXEC)
    fd=None
    try:
        def identity():
            with os.fdopen(os.open('stat',os.O_RDONLY|os.O_CLOEXEC,dir_fd=proc),'r') as f:st=starttime(f.read())
            return st
        start=identity()
        fd=os.open('ns/net',os.O_RDONLY|os.O_CLOEXEC,dir_fd=proc)
        fs=os.fstat(fd);hs=os.stat('/proc/self/ns/net')
        namespace_identity(fs,hs,adb_inode)
        def verify():
            g.require(inspect()==p and identity()==start,'ADMIN_SAME_PID_START')
            current=os.stat('ns/net',dir_fd=proc)
            g.require((current.st_dev,current.st_ino)==(fs.st_dev,fs.st_ino),'ADMIN_SAME_NETNS')
        verify()
        # Verify the actual nsenter target by direct readlink inside ONLY netns.
        rr=subprocess.run(['/usr/bin/nsenter','--net=/proc/self/fd/'+str(fd),'--','/usr/bin/readlink','/proc/self/ns/net'],pass_fds=(fd,),stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8',errors='replace',timeout=8,env=env)
        g.require(rr.returncode==0,'NETNS_ENTER_READLINK',classify(rr.returncode,rr.stderr))
        g.require(net_inode(rr.stdout)==fs.st_ino,'NETNS_ENTER_IDENTITY')
        return fd,proc,verify
    except BaseException:
        if fd is not None:os.close(fd)
        os.close(proc);raise
def administer(run,verify):
    verify()
    for tool in ('iptables','ip6tables'):g.install(run,tool)
    verify()
    for tool in ('iptables','ip6tables'):g.readback(run,tool,'LIVE_NETNS')
    verify()
def main():
    cid,name,owner,raw_inode,home=sys.argv[1:]
    if os.geteuid()!=0 or not re.fullmatch(r'[0-9a-f]{64}',cid) or not re.fullmatch(r'synthetic-api34-[0-9]{1,14}',name) or owner!=name or not re.fullmatch(r'[1-9][0-9]*',raw_inode):
        g.emit('NETNS_ARGUMENT_POLICY','MATCH','DENIED');return 2
    env={'HOME':home,'PATH':'/usr/bin:/bin','DOCKER_CONFIG':str(pathlib.Path(home).parent/'docker'),'LC_ALL':'C'}
    fd=proc=None
    try:
        fd,proc,verify=acquire(cid,name,owner,int(raw_inode),env)
        administer(lambda args:fixed_exec(args,fd,env),verify)
        g.emit('NETNS_ADMIN_DIAGNOSTIC','PASS','PASS_NO_APP_NO_PNG')
    except g.Hold as e:g.emit(e.stage,'MATCH',e.actual);return 2
    except subprocess.TimeoutExpired:g.emit('NETNS_ADMIN_DIAGNOSTIC','PASS','TIMEOUT');return 2
    except OSError as e:g.emit('NETNS_ADMIN_DIAGNOSTIC','PASS','OS_PERMISSION' if e.errno in (1,13) else 'OS_MISSING' if e.errno==2 else 'OS_ERROR_OTHER');return 2
    except Exception:g.emit('NETNS_ADMIN_DIAGNOSTIC','PASS','INTERNAL_ERROR');return 2
    finally:
        if fd is not None:os.close(fd)
        if proc is not None:os.close(proc)
    return 0
if __name__=='__main__':sys.exit(main())
