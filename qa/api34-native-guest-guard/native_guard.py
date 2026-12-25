#!/usr/bin/env python3
"""Generic native API34 readback diagnostic. No apps, credentials or pixels."""
import subprocess,sys,json,re,os
GLES='GLES: Google Inc. (Google), ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (LLVM 10.0.0) (0x0000C0DE)), SwiftShader driver-5.0.0), OpenGL ES 3.1.0 (ANGLE 2.1.1 git hash: 35552d8fca88)'
PROBES=[('BOOT',['getprop','sys.boot_completed']),('PACKAGE',['cmd','package','path','android']),('SDK',['getprop','ro.build.version.sdk']),('ABI',['getprop','ro.product.cpu.abi']),('ABI64',['getprop','ro.product.cpu.abilist64']),('MACHINE',['uname','-m']),('BRIDGE',['getprop','ro.dalvik.vm.native.bridge']),('SIZE',['wm','size']),('DENSITY',['wm','density']),('GLES_PROP',['getprop','ro.opengles.version']),('SURFACE',['dumpsys','SurfaceFlinger'])]
CHAIN='GENERIC_NATIVE_OUT'
RULES=[['-o','lo','-j','RETURN'],['-m','conntrack','--ctstate','ESTABLISHED','-j','RETURN'],['-j','DROP']]
class Hold(Exception):
    def __init__(self,stage,actual):self.stage=stage;self.actual=actual
def emit(stage,expected,actual):
    print(json.dumps({'stage':stage,'expected':expected,'actual':actual},sort_keys=True),flush=True)
def require(cond,stage,actual='MISMATCH'):
    if not cond:
        emit(stage,'MATCH',actual);raise Hold(stage,actual)
    emit(stage,'MATCH','MATCH')
def checked(run,stage,args):
    try: rc,out=run(args)
    except subprocess.TimeoutExpired: rc,out=124,''
    except (OSError,UnicodeError): rc,out=125,''
    actual={0:'OK',124:'TIMEOUT',125:'EXEC_ERROR'}.get(rc,'NONZERO')
    emit(stage,'OK',actual)
    if rc!=0:raise Hold(stage,actual)
    return out.strip().replace('\r','')
def profile_check(p,prefix):
    checks={'BOOT':p['BOOT']=='1','PACKAGE':bool(re.fullmatch(r'package:/[^\s]+',p['PACKAGE'])),'SDK':p['SDK']=='34','ABI':p['ABI']=='arm64-v8a','ABI64':'arm64-v8a' in p['ABI64'].split(','),'MACHINE':p['MACHINE']=='aarch64','BRIDGE':p['BRIDGE']=='0','SIZE':p['SIZE'].splitlines() in (['Physical size: 720x1280'],['Physical size: 720x1280','Override size: 720x1280']),'DENSITY':p['DENSITY'].splitlines() in (['Physical density: 320'],['Physical density: 320','Override density: 320']),'GLES_PROP':p['GLES_PROP']=='196610','SURFACE':[x.strip() for x in p['SURFACE'].splitlines() if x.strip().startswith('GLES:')]==[GLES]}
    for name in checks:require(checks[name],prefix+'_'+name)
    # Exact same qualified profile fields, not volatile package path or unrelated SF data.
    return tuple(checks)
def profile(run,prefix):
    p={name:checked(run,prefix+'_CMD_'+name,args) for name,args in PROBES}
    return profile_check(p,prefix)
def bootid(run,prefix):
    x=checked(run,prefix+'_BOOT_ID_COMMAND',['cat','/proc/sys/kernel/random/boot_id'])
    require(bool(re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',x)),prefix+'_BOOT_ID_FORMAT')
    return x
def uid(run,prefix):
    x=checked(run,prefix+'_UID_COMMAND',['id','-u'])
    cat='ROOT' if x=='0' else 'UNPRIVILEGED' if re.fullmatch(r'[1-9][0-9]*',x) else 'MALFORMED'
    emit(prefix+'_UID','ROOT',cat)
    if cat!='ROOT':raise Hold(prefix+'_UID',cat)
def install(run,tool):
    # No adbd restart, escalation, root workaround, rule replacement or retry.
    checked(run,tool+'_NEW_CHAIN',[tool,'-N',CHAIN])
    for n,r in enumerate(RULES):checked(run,tool+'_ADD_'+str(n+1),[tool,'-A',CHAIN,*r])
    checked(run,tool+'_INSERT_OUTPUT',[tool,'-I','OUTPUT','1','-j',CHAIN])
def readback(run,tool,prefix):
    lines=checked(run,prefix+'_'+tool+'_OUTPUT_COMMAND',[tool,'-S','OUTPUT']).splitlines()
    actual=next((x for x in lines if x.startswith('-A ')),None)
    require(actual=='-A OUTPUT -j '+CHAIN,prefix+'_'+tool+'_OUTPUT_FIRST','EMPTY' if actual is None else 'OTHER_RULE_FIRST')
    for n,r in enumerate(RULES):checked(run,prefix+'_'+tool+'_CHECK_'+str(n+1),[tool,'-C',CHAIN,*r])
    got=checked(run,prefix+'_'+tool+'_CHAIN_COMMAND',[tool,'-S',CHAIN]).splitlines()
    actual=[x for x in got if x.startswith('-A ')]
    expected=['-A '+CHAIN+' '+' '.join(r) for r in RULES]
    # Check order in addition to the prior R8 presence/count gate.
    require(actual==expected,prefix+'_'+tool+'_CHAIN_ORDER','WRONG_COUNT' if len(actual)!=3 else 'WRONG_ORDER_OR_RENDERING')
def batch_parse(raw):
    raw=raw.replace('\r','')
    parts=raw.strip().split('\n__')
    if not parts or not parts[0].startswith('__BOOT__\n'):raise Hold('BATCH_PARSE','FIRST_MARKER')
    parts[0]=parts[0][2:]
    if len(parts)!=len(PROBES):raise Hold('BATCH_PARSE','WRONG_FIELD_COUNT')
    p={}
    for (name,_),part in zip(PROBES,parts):
        mark=name+'__\n'
        if not part.startswith(mark):raise Hold('BATCH_PARSE','MARKER_ORDER')
        p[name]=part[len(mark):].strip()
    return p
def diagnose(run,host_guard,sleep):
    host_guard('PRE_PROFILE')
    a=profile(run,'PROFILE1');sleep()
    b=profile(run,'PROFILE2');require(a==b,'PROFILE_REPEAT')
    uid(run,'PRE_INSTALL');bid=bootid(run,'PRE_INSTALL')
    # Retain exact prior attempt order: v4 before v6; never relax either.
    for tool in ('iptables','ip6tables'):install(run,tool)
    host_guard('POST_INSTALL')
    uid(run,'LIVE');require(bootid(run,'LIVE')==bid,'SAME_BOOT')
    for tool in ('iptables','ip6tables'):readback(run,tool,'LIVE')
    # The exact R8 batched transport option and parser, with fixed generic commands.
    script='set -e\n'+''.join('echo __'+name+'__\n'+' '.join(args)+'\n' for name,args in PROBES)
    raw=checked(run,'BATCH_COMMAND',['-T','sh','-s',script])
    try:p=batch_parse(raw)
    except Hold as e:emit(e.stage,'MATCH',e.actual);raise
    emit('BATCH_PARSE','MATCH','MATCH')
    profile_check(p,'BATCH_PROFILE')
    host_guard('FINAL')
    emit('DIAGNOSTIC','PASS','PASS_NO_APP_NO_PNG')
def main():
    adb,port,serial,home,guard=sys.argv[1:]
    if not re.fullmatch(r'127\.0\.0\.1:16555',serial) or port!='16556':return 2
    env={'HOME':home,'PATH':'/usr/bin:/bin'}
    def run(args):
        data=None
        if args[:3]==['-T','sh','-s']: args,data=args[:3],args[3]+'\n'
        p=subprocess.run([adb,'-P',port,'-s',serial,'shell',*args],input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf8',errors='strict',timeout=8,env=env)
        return p.returncode,p.stdout
    def host_guard(stage):
        checked(lambda args: (subprocess.run([guard],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=40,env=env).returncode,''),stage+'_HOST_GUARD',[])
    try:
        import time
        diagnose(run,host_guard,lambda:time.sleep(2))
    except Hold:return 2
    except Exception:emit('DIAGNOSTIC','PASS','INTERNAL_ERROR');return 2
    return 0
if __name__=='__main__':sys.exit(main())
