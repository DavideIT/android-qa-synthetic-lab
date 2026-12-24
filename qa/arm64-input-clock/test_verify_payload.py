import unittest,base64,hashlib,io,zipfile
from verify_payload import decode
def payload(extra=None):
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w') as z:
        z.writestr('AndroidManifest.xml','manifest');z.writestr('classes.dex','dex')
        if extra:z.writestr(extra,'x')
    b=f.getvalue();return base64.b64encode(b).decode(),hashlib.sha256(b).hexdigest()
class Payload(unittest.TestCase):
    def test_exact(self):self.assertTrue(decode(*payload()))
    def test_bad_hash(self):
        with self.assertRaises(ValueError):decode(payload()[0],'0'*64)
    def test_extra(self):
        with self.assertRaises(ValueError):decode(*payload('assets/a'))
    def test_oversize(self):
        with self.assertRaises(ValueError):decode('A'*40000,'0'*64)
if __name__=='__main__':unittest.main()
