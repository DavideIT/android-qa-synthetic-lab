#!/usr/bin/env python3
"""Generic-only owned-container administrator qualification; no apps or pixels."""
import importlib.util,pathlib,subprocess,re,sys,time,os
spec=importlib.util.spec_from_file_location('native_guard',pathlib.Path(__file__).with_name('native_guard.py'))
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
def adb_unprivileged(run,prefix):
    x=g.checked(run,prefix+'_UID_COMMAND',['id','-u'])
    cat='ROOT' if x=='0' else 'UNPRIVILEGED' if re.fullmatch(r'[1-9][0-9]*',x) else 'MALFORMED'
    g.emit(prefix+'_UID','UNPRIVILEGED',cat)
    if cat!='UNPRIVILEGED':raise g.Hold(prefix+'_UID',cat)
def permitted_admin(args):
    allowed=[['id','-u'],['cat','/proc/sys/kernel/random/boot_id']]
    for tool in ('iptables','ip6tables'):
        allowed.extend([[tool,'-N',g.CHAIN],[tool,'-I','OUTPUT','1','-j',g.CHAIN],[tool,'-S','OUTPUT'],[tool,'-S',g.CHAIN]])
        for r in g.RULES:
            allowed.extend([[tool,'-A',g.CHAIN,*r],[tool,'-C',g.CHAIN,*r]])
    return args in allowed
def qualify(adb,admin,host,sleep):
    host('PRE_PROFILE')
    a=g.profile(adb,'PROFILE1');sleep()
    b=g.profile(adb,'PROFILE2');g.require(a==b,'PROFILE_REPEAT')
    adb_unprivileged(adb,'PRE_ADB')
    bid=g.bootid(adb,'PRE_ADB')
    host('PRE_ADMIN')
    g.uid(admin,'PRE_ADMIN')
    g.require(g.bootid(admin,'PRE_ADMIN')==bid,'ADMIN_ADB_SAME_BOOT')
    for tool in ('iptables','ip6tables'):g.install(admin,tool)
    host('POST_INSTALL')
    g.uid(admin,'LIVE_ADMIN')
    g.require(g.bootid(admin,'LIVE_ADMIN')==bid,'LIVE_ADMIN_SAME_BOOT')
    for tool in ('iptables','ip6tables'):g.readback(admin,tool,'LIVE_ADMIN')
    adb_unprivileged(adb,'LIVE_ADB')
    g.require(g.bootid(adb,'LIVE_ADB')==bid,'LIVE_ADB_SAME_BOOT')
    script='set -e\n'+''.join('echo __'+name+'__\n'+' '.join(args)+'\n' for name,args in g.PROBES)
    raw=g.checked(adb,'BATCH_COMMAND',['-T','sh','-s',script])
    try:p=g.batch_parse(raw)
    except g.Hold as e:g.emit(e.stage,'MATCH',e.actual);raise
    g.emit('BATCH_PARSE','MATCH','MATCH');g.profile_check(p,'BATCH_PROFILE')
    host('FINAL')
    g.emit('ADMIN_DIAGNOSTIC','PASS','PASS_NO_APP_NO_PNG')
def main():
    adb,port,serial,home,guard,cid=sys.argv[1:]
    if serial!='127.0.0.1:16555' or port!='16556' or not re.fullmatch(r'[0-9a-f]{64}',cid):return 2
    env={'HOME':home,'PATH':'/usr/bin:/bin'}
    hostenv={**env,'DOCKER_CONFIG':str(pathlib.Path(home).parent/'docker')}
    def execute(argv,env,data=None,timeout=8):
        p=subprocess.run(argv,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8',errors='strict',timeout=timeout,env=env)
        return p.returncode,p.stdout
    def adb_run(args):
        data=None
        if args[:3]==['-T','sh','-s']: args,data=args[:3],args[3]+'\n'
        return execute([adb,'-P',port,'-s',serial,'shell',*args],env,data)
    def admin_run(args):
        if not permitted_admin(args):raise g.Hold('ADMIN_COMMAND_POLICY','DENIED')
        # Ordinary owned-container administration; fixed direct executable, never
        # ADB root, arbitrary shell, guest application/data or host access.
        return execute(['/usr/bin/docker','exec','--user','0:0',cid,'/system/bin/'+args[0],*args[1:]],hostenv)
    def host(stage):g.checked(lambda a:(subprocess.run([guard],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=40,env=hostenv).returncode,''),stage+'_HOST_GUARD',[])
    try:qualify(adb_run,admin_run,host,lambda:time.sleep(2))
    except g.Hold as e:
        if e.stage=='ADMIN_COMMAND_POLICY':g.emit(e.stage,'ALLOWED',e.actual)
        return 2
    except Exception:g.emit('ADMIN_DIAGNOSTIC','PASS','INTERNAL_ERROR');return 2
    return 0
if __name__=='__main__':sys.exit(main())
