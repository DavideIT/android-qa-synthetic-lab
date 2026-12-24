#!/usr/bin/env python3
"""Synthetic deterministic GLES geometry visual gate, standard library only."""
import hashlib,struct,zlib,sys,json
from pathlib import Path
SIZE=(720,1280)
def need(ok,msg):
 if not ok:raise ValueError(msg)
def paeth(a,b,c):
 p=a+b-c;pa,pb,pc=abs(p-a),abs(p-b),abs(p-c)
 return a if pa<=pb and pa<=pc else b if pb<=pc else c
def png_rgb(f):
 b=f.read_bytes();need(b[:8]==b'\x89PNG\r\n\x1a\n','not PNG');i=8;data=[];head=None;ended=False
 while i+12<=len(b):
  n=struct.unpack_from('>I',b,i)[0];t=b[i+4:i+8];d=b[i+8:i+8+n];need(i+n+12<=len(b),'truncated chunk')
  need(zlib.crc32(t+d)&0xffffffff==struct.unpack_from('>I',b,i+8+n)[0],'PNG CRC mismatch')
  if t==b'IHDR':head=struct.unpack('>IIBBBBB',d)
  if t==b'IDAT':data.append(d)
  if t==b'IEND':ended=True;break
  i+=n+12
 need(ended and head is not None,'missing PNG header/end')
 w,h,depth,c,comp,flt,interlace=head
 need((w,h)==SIZE and depth==8 and c in (2,6) and comp==0 and flt==0 and interlace==0,'wrong screenshot viewport/format')
 stride=3 if c==2 else 4;row_bytes=w*stride
 dec=zlib.decompressobj();raw=dec.decompress(b''.join(data),h*(row_bytes+1)+1)
 need(dec.eof and len(raw)==h*(row_bytes+1),'PNG inflated size mismatch')
 prev=bytearray(row_bytes);pixels=bytearray()
 for y in range(h):
  k=y*(row_bytes+1);filt=raw[k];row=bytearray(raw[k+1:k+1+row_bytes])
  need(filt<=4,'unexpected PNG row filter')
  if filt:
   for j in range(row_bytes):
    a=row[j-stride] if j>=stride else 0;bb=prev[j];cc=prev[j-stride] if j>=stride else 0
    q=a if filt==1 else bb if filt==2 else (a+bb)//2 if filt==3 else paeth(a,bb,cc)
    row[j]=(row[j]+q)&255
  for x in range(w):pixels.extend(row[x*stride:x*stride+3])
  prev=row
 return b,pixels

def check_frame(path):
 raw,pixels=png_rgb(path);w,h=SIZE
 # Source NDC points map to Android top-left PNG coordinates. Five-by-five
 # blocks well inside each primitive detect gross geometry/depth corruption.
 samples={'red':(.30,.55,(255,0,0)),'green':(.70,.55,(0,255,0)),
          'blue':(.50,.35,(0,0,255)),'clear':(.10,.15,(16,32,64)),
          'astc_left_upper':(.25,.025,(32,144,224)),'astc_right_upper':(.75,.025,(224,112,32)),
          'astc_left_lower':(.25,.075,(32,144,224)),'astc_right_lower':(.75,.075,(224,112,32))}
 for name,(u,v,expected) in samples.items():
  x,y=int(w*u),int(h*v)
  for yy in range(y-2,y+3):
   for xx in range(x-2,x+3):
    rgb=pixels[3*(yy*w+xx):3*(yy*w+xx)+3]
    need(all(abs(a-b)<=3 for a,b in zip(rgb,expected)),'source geometry pixel mismatch '+name)
 roi=b''.join(pixels[3*(y*w+90):3*(y*w+630)] for y in range(10,1050))
 return {'png_sha256':hashlib.sha256(raw).hexdigest(),'roi_pixel_sha256':hashlib.sha256(roi).hexdigest(),'source_color_blocks':len(samples)}
def verify(root,mode):
 need(mode in ('swiftshader','swangle','angle'),'unapproved GPU mode')
 a=check_frame(root/'gpu-A.png');b=check_frame(root/'gpu-B.png')
 need(a['roi_pixel_sha256']==b['roi_pixel_sha256'],'unstable synthetic GLES ROI')
 return {'mode':mode,'synthetic_gpu_source_geometry_and_astc6x6':True,'actual_screen_roi_stable':True,'A':a,'B':b,'application_credit':0}
if __name__=='__main__':print(json.dumps(verify(Path(sys.argv[1]),sys.argv[2])))
