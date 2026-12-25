#!/usr/bin/env python3
"""Unprivileged ADB qualification around fixed owned netns administrator."""
import importlib.util,pathlib,subprocess,re,sys,time
spec=importlib.util.spec_from_file_location('admin_guard',pathlib.Path(__file__).with_name('admin_guard.py'))
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
g=a.g
def inode(run,stage):
    x=g.checked(run,stage+'_NETNS_COMMAND',['readlink','/proc/self/ns/net'])
    m=re.fullmatch(r'net:\[([1-9][0-9]*)\]',x)
    g.require(m is not None,stage+'_NETNS_FORMAT','MALFORMED')
    return m[1]
def qualify(adb,admin,host,sleep):
    host('PRE_PROFILE')
    p=g.profile(adb,'PROFILE1');sleep()
    g.require(g.profile(adb,'PROFILE2')==p,'PROFILE_REPEAT')
    a.adb_unprivileged(adb,'PRE_ADB')
    bid=g.bootid(adb,'PRE_ADB');ni=inode(adb,'PRE_ADB')
    host('PRE_NETNS_ADMIN')
    admin(ni)
    host('POST_NETNS_ADMIN')
    a.adb_unprivileged(adb,'LIVE_ADB')
    g.require(g.bootid(adb,'LIVE_ADB')==bid,'LIVE_ADB_SAME_BOOT')
    g.require(inode(adb,'LIVE_ADB')==ni,'LIVE_ADB_SAME_NETNS')
    script='set -e\n'+''.join('echo __'+name+'__\n'+' '.join(args)+'\n' for name,args in g.PROBES)
    raw=g.checked(adb,'BATCH_COMMAND',['-T','sh','-s',script])
    try:p=g.batch_parse(raw)
    except g.Hold as e:g.emit(e.stage,'MATCH',e.actual);raise
    g.emit('BATCH_PARSE','MATCH','MATCH');g.profile_check(p,'BATCH_PROFILE')
    host('FINAL')
    g.emit('NETNS_DIAGNOSTIC','PASS','PASS_NO_APP_NO_PNG')
def main():
    adb,port,serial,home,guard,cid,name,owner=sys.argv[1:]
    if serial!='127.0.0.1:16555' or port!='16556' or not re.fullmatch(r'[0-9a-f]{64}',cid) or not re.fullmatch(r'synthetic-api34-[0-9]{1,14}',name) or owner!=name:return 2
    env={'HOME':home,'PATH':'/usr/bin:/bin'}
    hostenv={**env,'DOCKER_CONFIG':str(pathlib.Path(home).parent/'docker')}
    def adb_run(args):
        data=None
        if args[:3]==['-T','sh','-s']: args,data=args[:3],args[3]+'\n'
        p=subprocess.run([adb,'-P',port,'-s',serial,'shell',*args],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8',errors='strict',timeout=8,env=env)
        return p.returncode,p.stdout
    def host(stage):g.checked(lambda a:(subprocess.run([guard],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=40,env=hostenv).returncode,''),stage+'_HOST_GUARD',[])
    def admin(ni):
        # Child emits only fixed typed categories. No raw stdout/stderr from commands.
        p=subprocess.run(['/usr/bin/sudo','-n','/usr/bin/python3','-I',str(pathlib.Path(__file__).with_name('netns_admin.py')),cid,name,owner,ni,home],stderr=subprocess.DEVNULL,timeout=180,env=hostenv)
        g.require(p.returncode==0,'NETNS_ADMIN_RETURN','NONZERO')
    try:qualify(adb_run,admin,host,lambda:time.sleep(2))
    except g.Hold:return 2
    except subprocess.TimeoutExpired:g.emit('NETNS_DIAGNOSTIC','PASS','TIMEOUT');return 2
    except Exception:g.emit('NETNS_DIAGNOSTIC','PASS','INTERNAL_ERROR');return 2
    return 0
if __name__=='__main__':sys.exit(main())
