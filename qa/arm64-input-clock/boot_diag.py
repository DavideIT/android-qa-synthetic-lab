"""Bounded read-only pre-install synthetic guest boot diagnosis. No raw inspect or full logcat."""
import json,re,subprocess,sys,time
from pathlib import Path
KEYS=('sys.boot_completed','dev.bootcomplete','ro.build.version.sdk','ro.product.cpu.abi','ro.boot.use_memfd','sys.use_memfd','ro.boot.redroid_gpu_mode','init.svc.zygote','init.svc.servicemanager','init.svc.hwservicemanager','init.svc.surfaceflinger','init.svc.bootanim','init.svc.adbd','init.svc.vold','init.svc.apexd')
STATE_FIELDS=('Status','Running','Restarting','OOMKilled','Dead','ExitCode')
MATCH=re.compile(r'binder|ashmem|memfd|surfaceflinger|egl|vulkan|gralloc|gpu|zygote|apexd|bootanim|servicemanager|fatal|oom|denied|segfault',re.I)
def invoke(args,timeout):
    try:
        p=subprocess.run(args,capture_output=True,timeout=timeout,check=False)
        return p.returncode,p.stdout.decode(errors='replace')[-24000:],p.stderr.decode(errors='replace')[-6000:]
    except subprocess.TimeoutExpired:return 124,'','timeout'
    except OSError:return 127,'','command_error'
def state(name,invoke=invoke,timeout=3):
    rc,s,_=invoke(['docker','inspect','--format','{{json .State}}',name],timeout)
    if rc!=0:return None
    try:d=json.loads(s)
    except ValueError:return None
    if not isinstance(d,dict):return None
    return {k:d.get(k) for k in STATE_FIELDS}
def props(name,invoke=invoke,timeout=4):
    rc,s,_=invoke(['docker','exec',name,'sh','-c','for p in "$@"; do printf "%s=" "$p"; getprop "$p"; done','props',*KEYS],timeout)
    if rc!=0:return {'rc':rc,'values':{}}
    out={}
    for l in s.splitlines():
        k,sep,v=l.partition('=')
        if sep and k in KEYS and re.fullmatch(r'[A-Za-z0-9._,;:\-]{0,80}',v):out[k]=v
    return {'rc':rc,'values':out}
def scrub(text):
    text=re.sub(r'(?is)-----BEGIN [^-]+PRIVATE KEY-----.*?-----END [^-]+PRIVATE KEY-----','[REDACTED]',text)
    text=re.sub(r'(?i)\b(?:gh[pousr]_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]{12,}|Bearer\s+\S+|(?:token|secret|password|api[_-]?key)\s*[:=]\s*[^\s,;]+)','[REDACTED]',text)
    text=re.sub(r'https?://\S+','[URL]',text)
    text=re.sub(r'\b(?:\d{1,3}\.){3}\d{1,3}\b','[IP]',text)
    text=re.sub(r'[\x00-\x1f\x7f]','?',text)
    return text[:240]
def logs(name,invoke=invoke):
    results={}
    for label,cmd in [('container',['docker','logs','--tail','100',name]),('guest_system',['docker','exec',name,'logcat','-d','-b','system','-b','crash','-t','80'])]:
        rc,s,e=invoke(cmd,5)
        results[label]={'rc':rc,'matched_tail':[scrub(l) for l in (s+'\n'+e).splitlines() if MATCH.search(l)][-18:]}
    return results
def binder(name,invoke=invoke):
    p=Path('/sys/module/binder_linux/parameters/devices')
    try:dev=p.read_text().strip();dev=dev if re.fullmatch(r'[a-z,]{0,80}',dev) else 'unknown'
    except OSError:dev='unreadable'
    rc,s,_=invoke(['docker','exec',name,'sh','-c','for p in /dev/binder /dev/hwbinder /dev/vndbinder /dev/binderfs /dev/ashmem; do if [ -e "$p" ]; then printf "%s present\n" "$p"; else printf "%s absent\n" "$p"; fi; done'],4)
    return {'host_module_present':p.parent.parent.is_dir(),'host_module_devices':dev,'guest_device_check_rc':rc,'guest_devices':[l for l in s.splitlines() if re.fullmatch(r'/dev/(?:binder|hwbinder|vndbinder|binderfs|ashmem) (?:present|absent)',l)]}
def classify(s,p):
    if s is None:return 'inspect_error'
    if s.get('Restarting'):return 'restarting'
    if s.get('OOMKilled'):return 'oom_killed'
    if not s.get('Running') or s.get('Dead'):return 'container_exited'
    if p['rc']!=0:return 'property_command_error'
    if p['values'].get('sys.boot_completed')=='1':return 'boot_completed'
    return 'boot_pending'
def watch(name,cap=120,invoke=invoke,clock=time.monotonic,sleep=time.sleep,emit=print):
    if cap!=120:raise ValueError('fixed boot cap only')
    start=clock();rows=[]
    while clock()-start<cap:
        remaining=cap-(clock()-start)
        s=state(name,invoke,min(3,remaining))
        remaining=cap-(clock()-start)
        p=props(name,invoke,min(4,remaining)) if remaining>0 and s and s.get('Running') else {'rc':125,'values':{}}
        c=classify(s,p)
        row={'elapsed_s':round(clock()-start,3),'category':c,'state':s,'props':p}
        rows.append(row)
        # Emit first, changes and every ~20s; no raw output or application data.
        if len(rows)==1 or c!=rows[-2]['category'] or len(rows)%10==0 or c=='boot_completed':emit(json.dumps({'boot_observation':row},sort_keys=True),flush=True)
        if c=='boot_completed':return True
        if c in ('oom_killed','container_exited'):break
        remaining=cap-(clock()-start)
        if remaining>0:sleep(min(2,remaining))
    emit(json.dumps({'boot_failure':rows[-1] if rows else 'no_observation','poll_count':len(rows),'binder':binder(name,invoke),'diagnostic':logs(name,invoke)},sort_keys=True),flush=True)
    return False
if __name__=='__main__':
    name=sys.argv[1]
    if not re.fullmatch(r'synthetic-clock-guest-\d+',name):raise ValueError('only synthetic fixture container')
    raise SystemExit(0 if watch(name) else 2)
