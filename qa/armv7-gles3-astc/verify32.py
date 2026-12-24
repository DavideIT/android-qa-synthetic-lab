#!/usr/bin/env python3
"""Independent synthetic UI hierarchy and lossless raw PNG pixel check, stdlib only."""
import hashlib,struct,zlib,sys,json,xml.etree.ElementTree as ET
from pathlib import Path
SIZE=(720,1280);TEXT='SYNTHETIC ARM32 JNI OK';PKG='org.synthetic.arm32probe'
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
 prev=bytearray(row_bytes);roi=bytearray();black=white=0
 # TextView is full-screen white with black text centered; no other UI content intersects this ROI.
 x0,x1,y0,y1=70,650,450,830
 for y in range(h):
  k=y*(row_bytes+1);filt=raw[k];row=bytearray(raw[k+1:k+1+row_bytes])
  need(filt<=4,'unexpected PNG row filter')
  if filt:
   for j in range(row_bytes):
    a=row[j-stride] if j>=stride else 0;bb=prev[j];cc=prev[j-stride] if j>=stride else 0
    q=a if filt==1 else bb if filt==2 else (a+bb)//2 if filt==3 else paeth(a,bb,cc)
    row[j]=(row[j]+q)&255
  if y0<=y<y1:
   for x in range(x0,x1):
    r,g,bv=row[x*stride:x*stride+3];roi.extend((r,g,bv))
    black+=int(max(r,g,bv)<80);white+=int(min(r,g,bv)>235)
  prev=row
 need(black>200 and white>100000,'synthetic text screen blank/incorrect')
 return {'png_sha256':hashlib.sha256(b).hexdigest(),'roi_pixel_sha256':hashlib.sha256(roi).hexdigest(),'dark_pixels':black,'white_pixels':white}
def verify(root):
 xml=ET.parse(root/'probe.xml').getroot()
 need(any(n.attrib.get('package')==PKG and n.attrib.get('text')==TEXT for n in xml.iter('node')),'exact synthetic JNI UI text absent')
 a=png_rgb(root/'A.png');b=png_rgb(root/'B.png')
 need(a['roi_pixel_sha256']==b['roi_pixel_sha256'],'synthetic screen ROI not stable')
 return {'synthetic_ui_text_verified':True,'actual_screen_roi_stable':True,'A':a,'B':b,'application_credit':0}
if __name__=='__main__':print(json.dumps(verify(Path(sys.argv[1]))))
