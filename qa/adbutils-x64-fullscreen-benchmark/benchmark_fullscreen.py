#!/usr/bin/env python3
"""Distinct fullscreen fixture preflight. Existing transport/PNG/identity gates are unchanged."""
import io,json,pathlib,sys,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'adbutils-x64-benchmark'))
from benchmark import Stock,SocketClient,Rejected,must,local_namespace,batch,timed,assess,sha,identify,png_sha

def fullscreen_stock_batch(stock):
    a=identify(stock);raw=stock.exec("screencap -p");digest=png_sha(raw);b=identify(stock);must(a==b,"identity changed during fullscreen preflight")
    # Additional owned-fixture visual guard: entire top/bottom 96 rows and side border must be white.
    # This is not the parity metric; full PNG SHA remains mandatory for all captures.
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as im:
        rgb=im.convert("RGB");w,h=rgb.size;must((w,h)==(720,1280),"fullscreen fixture viewport")
        for area in [(0,0,w,96),(0,h-96,w,h),(0,96,8,h-96),(w-8,96,w,h-96)]:
            must(rgb.crop(area).getextrema()==((255,255),(255,255),(255,255)),"nonwhite perimeter: fullscreen system bars/overlay not ruled out")
    return a,digest
def static_preflight(stock,delay=time.sleep,read=fullscreen_stock_batch):
    rows=[]
    # Four complete stock batches: before/after boot/serial/PID/focus and CRC/PNG full hash.
    for i in range(4):
        identity,digest=read(stock);rows.append((identity,digest))
        if i!=3:delay(.3)
    must(len(set(rows))==1,'stock-only full PNG or identity not stable; no benchmark')
    return rows[0]
def compare(stock,sock,initial,setup,dep,common):
    methods={'stock':stock,'socket':sock};rows=[]
    for pair in range(5):
        for label in (('stock','socket')if pair%2==0 else('socket','stock')):
            (identity,digest),timing=timed(lambda:batch(methods[label]))
            must((identity,digest)==initial,'full PNG or identity drift against stock-only preflight; no substitution')
            rows.append({'pair':pair+1,'method':label,'identity':sha(json.dumps(identity,separators=(',',':')).encode()),'png_sha256':digest,**timing})
    local_namespace()
    return assess(rows,setup,dep,common)
def main():
    local_namespace();adb=pathlib.Path(sys.argv[1]);deps=pathlib.Path(sys.argv[2]);must(adb.is_file()and adb.is_absolute(),'explicit stock adb path');must(deps.is_dir(),'pinned dependency directory');dep=json.loads((deps.parent/'adbutils-deps-timing.json').read_text());must(all(isinstance(dep[k],(int,float)) and dep[k]>0 for k in ('wall_s','cpu_s')),'dependency setup receipt');sys.path.insert(0,str(deps))
    stock,st=timed(lambda:Stock(adb));initial,pre=timed(lambda:static_preflight(stock));identity,digest=initial;print('ADBUTILS_FULLSCREEN_STOCK_PREFLIGHT '+json.dumps({'stock_full_png_stable':True,'fullscreen_white_perimeter_verified':True,'captures':4,'full_png_sha256':digest,'identity_sha256':sha(json.dumps(identity,separators=(',',':')).encode()),'wall_s':pre['wall_s'],'cpu_s':pre['cpu_s'],'application_credit':0}),flush=True)
    common=time.perf_counter()-float((deps.parent/'common-start.txt').read_text())-dep['wall_s']-st['wall_s'];must(common>=0,'common fixture timing')
    # Only now create the persistent Python client. No socket timing before stock preflight passes.
    sock,so=timed(lambda:SocketClient(adb));result=compare(stock,sock,initial,{'stock':st,'socket':so},dep,common);result['stock_preflight_captures']=4;result['stock_preflight_wall_s']=pre['wall_s'];result['stock_preflight_cpu_s']=pre['cpu_s'];result['full_hash_matches_preflight']=True;print('ADBUTILS_FULLSCREEN_BENCHMARK_RESULT '+json.dumps(result,sort_keys=True));return result
if __name__=='__main__':
    try:main()
    except Exception as exc:
        print('ADBUTILS_FULLSCREEN_BENCHMARK_REJECTED '+json.dumps({'reason_type':type(exc).__name__,'reason':str(exc)[:180] if isinstance(exc,Rejected) else 'transport/setup check failed','adopt':False,'application_credit':0}));raise SystemExit(2)
