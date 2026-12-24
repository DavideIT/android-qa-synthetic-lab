"""Bounded synthetic fixture handoff; disallow additional payload files."""
import os,base64,hashlib,zipfile,sys,io,re
def decode(s,h):
    if not 0<len(s)<40000 or not re.fullmatch(r'[0-9a-f]{64}',h):raise ValueError('input bound/hash')
    b=base64.b64decode(s,validate=True)
    if not 0<len(b)<30000 or hashlib.sha256(b).hexdigest()!=h:raise ValueError('size or digest')
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        names=z.namelist()
        if len(set(names))!=len(names) or not {'AndroidManifest.xml','classes.dex'}<=set(names):raise ValueError('duplicate or absent critical entries')
        if any(not (n in {'AndroidManifest.xml','classes.dex','resources.arsc'} or re.fullmatch(r'META-INF/[A-Z0-9_.-]+\.(?:SF|RSA|MF)',n)) for n in names):raise ValueError('unapproved APK member')
        if sum(i.file_size for i in z.infolist())>100000 or z.testzip() is not None:raise ValueError('archive expansion/CRC')
    return b
if __name__=='__main__':open(sys.argv[1],'wb').write(decode(os.environ['FIXTURE_BASE64'],os.environ['FIXTURE_SHA256']))
