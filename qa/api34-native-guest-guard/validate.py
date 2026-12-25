#!/usr/bin/env python3
"""Generic one-shot guard and exact readback admission. No application content."""
import json,re,struct,sys,os,zlib
REPO='DavideIT/android-qa-synthetic-lab'
REF='refs/heads/qa/api34-native-guest-guard-once-20261225'
BASE='5f6b6490f2272e4dd2665247c67a35b77daecf55'
IMAGE='redroid/redroid@sha256:a3e654caad74faed03cd5ead057a989e06f507778cda678e5d3b9772e0092f1c'
def require(ok, code):
    if not ok: raise ValueError(code)
def event_guard(e,env):
    want={'GITHUB_ACTIONS':'true','GITHUB_EVENT_NAME':'push','GITHUB_REPOSITORY':REPO,'GITHUB_REPOSITORY_ID':'1509988974','GITHUB_ACTOR':'DavideIT','GITHUB_ACTOR_ID':'19571992','GITHUB_TRIGGERING_ACTOR':'DavideIT','GITHUB_REF':REF,'GITHUB_RUN_ATTEMPT':'1','RUNNER_ENVIRONMENT':'github-hosted','RUNNER_ARCH':'ARM64','RUNNER_OS':'Linux'}
    require(all(env.get(k)==v for k,v in want.items()),'STOP_ENV_IDENTITY')
    sha=env.get('GITHUB_SHA','')
    require(re.fullmatch('[0-9a-f]{40}',sha) is not None and sha!=BASE,'STOP_SHA')
    repo=e['repository'];sender=e['sender']
    require(type(repo['id']) is int and repo['id']==1509988974 and repo['full_name']==REPO and repo['private'] is False,'STOP_REPO')
    require(sender['login']=='DavideIT' and type(sender['id']) is int and sender['id']==19571992,'STOP_ACTOR')
    require(e['ref']==REF and e['before']==BASE and e['after']==sha and all(e[k] is False for k in ('created','deleted','forced')),'STOP_EVENT')
def png_profile(data):
    require(data[:8]==b'\x89PNG\r\n\x1a\n','STOP_PNG_SIGNATURE')
    pos=8;ihdr=None;idat=[];end=False
    while pos+12<=len(data):
        n=struct.unpack_from('>I',data,pos)[0]; tag=data[pos+4:pos+8]
        require(n<=32*1024*1024 and pos+12+n<=len(data),'STOP_PNG_CHUNK')
        content=data[pos+8:pos+8+n];crc=struct.unpack_from('>I',data,pos+8+n)[0]
        require(zlib.crc32(tag+content)&0xffffffff==crc,'STOP_PNG_CRC')
        if ihdr is None:
            require(tag==b'IHDR' and n==13,'STOP_PNG_IHDR')
            ihdr=struct.unpack('>IIBBBBB',content)
            require(ihdr[:2]==(720,1280) and ihdr[2]==8 and ihdr[3] in (2,6) and ihdr[4:]==(0,0,0),'STOP_PNG_PROFILE')
        elif tag==b'IHDR': raise ValueError('STOP_PNG_IHDR')
        if tag==b'IDAT':idat.append(content)
        pos+=12+n
        if tag==b'IEND':
            require(n==0 and pos==len(data),'STOP_PNG_END');end=True;break
    require(ihdr is not None and idat and end,'STOP_PNG_INCOMPLETE')
    stride=720*(3 if ihdr[3]==2 else 4)+1
    expected=stride*1280
    decoder=zlib.decompressobj(); decoded=decoder.decompress(b''.join(idat),expected+1)
    require(len(decoded)==expected and decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data and all(decoded[i] in range(5) for i in range(0,expected,stride)),'STOP_PNG_SCANLINES')
    return {'size':[720,1280],'color_type':ihdr[3],'crc_verified':True,'scanlines_verified':True}
def profile(p, png):
    require(p['boot']=='1' and re.fullmatch(r'package:/[^\s]+',p['package']) is not None,'STOP_ANDROID_READY')
    require(p['sdk']=='34' and p['abi']=='arm64-v8a' and 'arm64-v8a' in p['abi64'].split(',') and p['machine']=='aarch64' and p['bridge'] in ('','0'),'STOP_NATIVE_IDENTITY')
    require(p['size'].splitlines() in (['Physical size: 720x1280'],['Physical size: 720x1280','Override size: 720x1280']),'STOP_DISPLAY_SIZE')
    require(p['density'].splitlines() in (['Physical density: 320'],['Physical density: 320','Override density: 320']),'STOP_DISPLAY_DENSITY')
    require(p['gles_prop'].isdigit(),'STOP_GLES_PROP')
    gles=int(p['gles_prop']); require(gles>=0x20000 and gles<=0x40000,'STOP_GLES_VERSION')
    render=[x.strip() for x in p['surface'].splitlines() if x.strip().startswith('GLES:')]
    require(len(render)==1 and len(render[0])<400 and render[0].isascii() and all(32<=ord(c)<127 for c in render[0]) and 'OpenGL ES' in render[0] and len(render[0].split(','))>=3,'STOP_RENDERER_READBACK')
    return {'sdk':34,'abi':p['abi'],'machine':p['machine'],'native_bridge':p['bridge'] or 'unset','gles_property':gles,'surface_gles_actual':render[0],'png':png_profile(png)}
def docker_meta(container,image_env,network_id,owner,cid,image_id):
    require(container['Id']==cid and container['Image']==image_id and container['Config']['Labels']['org.synthetic.owner']==owner,'STOP_CONTAINER_OWNERSHIP')
    h=container['HostConfig']; n=container['NetworkSettings']; c=container['Config']
    require(h['NetworkMode'] in ('default','bridge') and h['Privileged'] is True and h['Binds'] in (None,[]) and all(m['Type']=='volume' for m in container['Mounts']),'STOP_CONTAINER_BIND_OR_MODE')
    require(h['RestartPolicy']['Name']=='no' and h['RestartPolicy']['MaximumRetryCount']==0,'STOP_CONTAINER_RESTART')
    require(h.get('Dns')==['192.0.2.1'],'STOP_CONTAINER_DNS')
    ports={'5555/tcp':[{'HostIp':'127.0.0.1','HostPort':'16555'}]}
    require(h['PortBindings']==ports and n['Ports']==ports,'STOP_CONTAINER_PORTS')
    require(set(n['Networks'])=={'bridge'},'STOP_CONTAINER_NETWORK')
    bridge=n['Networks']['bridge']
    require(bridge['NetworkID']==network_id and bridge['GlobalIPv6Address']=='' and bridge['GlobalIPv6PrefixLen']==0,'STOP_CONTAINER_NETWORK')
    env=c['Env'] or []
    require(env==(image_env or []) and all('TO'+'KEN' not in x.split('=',1)[0].upper() and 'SECRET' not in x.split('=',1)[0].upper() and 'CRED' not in x.split('=',1)[0].upper() and 'PASS' not in x.split('=',1)[0].upper() for x in env),'STOP_CONTAINER_ENV')
    return {'container_identity':True,'host_bind_mounts':0,'explicit_loopback_adb':True,'only_default_bridge':True,'guest_ipv6_disabled':True,'container_env_equals_public_image':True}
def main():
    if sys.argv[1]=='event':
        with open(os.environ['GITHUB_EVENT_PATH']) as f:event_guard(json.load(f),os.environ)
        print('GENERIC_EVENT_IDENTITY_PASS')
    elif sys.argv[1]=='profile':
        d=sys.argv[2]
        names=['boot','package','sdk','abi','abi64','machine','bridge','size','density','gles_prop','surface']
        p={k:open(d+'/'+k,encoding='utf-8').read().replace('\r','').strip() for k in names}
        print(json.dumps(profile(p,open(d+'/screen.png','rb').read()),sort_keys=True))
    elif sys.argv[1]=='docker':
        d,owner,cid,image_id,network_id=sys.argv[2:]
        c=json.load(open(d+'/container.json')); env=json.load(open(d+'/image-env.json'))
        require(isinstance(c,list) and len(c)==1,'STOP_CONTAINER_OWNERSHIP')
        print(json.dumps(docker_meta(c[0],env,network_id,owner,cid,image_id),sort_keys=True))
    else: raise ValueError('STOP_UNKNOWN_MODE')
if __name__=='__main__':
    try:main()
    except Exception as e:
        print(str(e) if isinstance(e,ValueError) and re.fullmatch(r'STOP_[A-Z_]+',str(e)) else 'STOP_MALFORMED_GENERIC_READBACK',file=sys.stderr)
        sys.exit(2)
