#!/usr/bin/env python3
"""Install pinned Python wheels only. Count dependency setup wall and CPU separately."""
import json,os,pathlib,platform,resource,subprocess,sys,time

def cpu():
 return sum(getattr(resource.getrusage(w),k) for w in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN) for k in ('ru_utime','ru_stime'))
if __name__=='__main__':
 if sys.version_info[:2]!=(3,12) or platform.machine()!='x86_64':raise SystemExit('STOP_CPYTHON312_X64_ONLY')
 root=pathlib.Path(sys.argv[1]);lock=pathlib.Path(__file__).with_name('requirements.lock');target=root/'adbutils-deps';target.mkdir(exist_ok=False)
 env={k:v for k,v in os.environ.items()if k in ('PATH','HOME','LANG','LC_ALL','SSL_CERT_FILE','SSL_CERT_DIR')};env.update(PIP_CONFIG_FILE=os.devnull,PIP_NO_INPUT='1',PIP_DISABLE_PIP_VERSION_CHECK='1')
 t=time.perf_counter();c=cpu()
 subprocess.run([sys.executable,'-m','pip','--isolated','install','--only-binary=:all:','--require-hashes','--no-cache-dir','--no-input','--index-url','https://pypi.org/simple','--target',str(target),'-r',str(lock)],env=env,check=True,timeout=120)
 row={'wall_s':time.perf_counter()-t,'cpu_s':cpu()-c};(root/'adbutils-deps-timing.json').write_text(json.dumps(row));print('ADBUTILS_PINNED_DEPENDENCY_SETUP '+json.dumps(row))
