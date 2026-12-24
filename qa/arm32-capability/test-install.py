import importlib.util,tempfile,pathlib,unittest,hashlib,xml.etree.ElementTree as ET
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('i',pathlib.Path(__file__).with_name('install-sdk-packages.py'));i=importlib.util.module_from_spec(spec);spec.loader.exec_module(i)
TEXT='Synthetic scoped package license.\n';SHA1=hashlib.sha1(TEXT.encode()).hexdigest();SHA256=hashlib.sha256(TEXT.strip().encode()).hexdigest()
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=pathlib.Path(self.t.name);self.sdk=self.root/'sdk';self.temp=self.root/'temp';self.sdk.mkdir();self.temp.mkdir();self.p1=patch.object(i.p,'SHA1',SHA1);self.p2=patch.object(i.p,'SHA256',SHA256);self.p3=patch.object(i.p,'LAYOUT_SHA256',hashlib.sha256(i.p.layout_normalized(TEXT).encode()).hexdigest());self.p1.start();self.p2.start();self.p3.start();self.addCleanup(self.p1.stop);self.addCleanup(self.p2.stop);self.addCleanup(self.p3.stop)
 def mock(self,wrong=False,missing=False,other=False):
  data=b'archive synthetic!';pin={'package.zip':(len(data),hashlib.sha1(data).hexdigest())};path=self.temp/'package.zip';manager=self.root/'mock-sdkmanager'
  prompt='License '+('unrelated' if other else i.p.LICENSE)+':\n---------------------------------------\n'+TEXT+'\n---------------------------------------\nAccept? (y/N): '
  code='#!/usr/bin/env python3\nimport sys,time\nfrom pathlib import Path\nassert sys.argv[2:]==["--channel=0","--install","emulator","system-images;android-30;google_apis;x86_64"]\nprint('+repr(prompt)+',end="",flush=True)\nassert input()=="y"\nroot=Path('+repr(str(self.sdk))+')\n(root/"licenses").mkdir();(root/"licenses/android-sdk-license").write_text('+repr(SHA1+'\n')+')\n'
  if not missing:
   code+='p=Path('+repr(str(path))+');p.write_bytes('+repr(b'X'+data[1:] if wrong else data)+');time.sleep(.6);p.unlink()\n'
  manager.write_text(code);manager.chmod(0o700);return lambda:i.run_install(manager,self.sdk,self.temp,timeout=4,pins=pin)
 def test_valid_readonly_fd_survives_deletion(self):
  result=self.mock()();self.assertIn('package.zip',result);self.assertFalse((self.temp/'package.zip').exists())
 def test_changed_checksum(self):
  with self.assertRaisesRegex(i.p.Stop,'DIGEST_MISMATCH'):self.mock(wrong=True)()
 def test_missing_archive(self):
  with self.assertRaisesRegex(i.p.Stop,'NOT_OBSERVED'):self.mock(missing=True)()
 def test_unrelated_prompt_never_accepts(self):
  with self.assertRaisesRegex(i.p.Stop,'UNRELATED_PACKAGE_LICENSE'):self.mock(other=True)()
  self.assertFalse((self.sdk/'licenses').exists())
 def test_bad_text(self):
  m=i.Prompt();s=('License android-sdk-license:\n'+'-'*39+'\nWRONG\n'+'-'*39+'\nAccept? (y/N): ').encode()
  with self.assertRaisesRegex(i.p.Stop,'DIGEST_MISMATCH'):m.decision(s)
  self.assertFalse(m.accepted)
 def test_incomplete_installed_revision(self):
  em=self.sdk/'emulator';em.mkdir();(em/'source.properties').write_text('Pkg.Revision=37.3.11\n');im=self.sdk/'system-images/android-30/google_apis/x86_64';im.mkdir(parents=True);(im/'source.properties').write_text('Pkg.Revision=16\nAndroidVersion.ApiLevel=30\nSystemImage.Abi=x86_64\nSystemImage.TagId=google_apis\n')
  with self.assertRaisesRegex(i.p.Stop,'REVISION_MISMATCH'):i.verify_installed(self.sdk)
 def test_archive_replaced(self):
  path=self.temp/'pkg.zip';path.write_bytes(b'old');watch=i.ArchiveWatch([self.temp],{'pkg.zip':(3,hashlib.sha1(b'old').hexdigest())})
  self.addCleanup(watch.close);watch.scan();path.unlink();path.write_bytes(b'old')
  with self.assertRaisesRegex(i.p.Stop,'REPLACED'):watch.scan()
 def test_partial_archive(self):
  path=self.temp/'pkg.zip';path.write_bytes(b'old');watch=i.ArchiveWatch([self.temp],{'pkg.zip':(4,hashlib.sha1(b'old').hexdigest())})
  self.addCleanup(watch.close);watch.scan()
  with self.assertRaisesRegex(i.p.Stop,'SIZE_MISMATCH'):watch.verify()
 def test_prompt_partial_repeated_ambiguous(self):
  m=i.Prompt();s=('License android-sdk-license:\n'+'-'*39+'\n'+TEXT+'\n'+'-'*39+'\nAccept? (y/N): ').encode()
  self.assertIsNone(m.decision(s[:-9]));self.assertFalse(m.accepted)
  with self.assertRaisesRegex(i.p.Stop,'AMBIGUOUS'):m.decision(b'License unknown:\n'+s)
  self.assertEqual(m.decision(s),b'y\n')
  with self.assertRaisesRegex(i.p.Stop,'REPEATED'):m.decision(s)
 def test_actual_scope_dependency_exact_archives(self):
  # The real official XMLs stay outside the publication tree. Test fixture only.
  self.assertEqual(i.PACKAGES,('emulator','system-images;android-30;google_apis;x86_64'))
  self.assertEqual(sum(v[0] for v in i.ARCHIVES.values()),1788255505)
  self.assertEqual(set(i.ARCHIVES),{'emulator-linux_x64-16970787.zip','x86_64-30_r16.zip'})
 def test_scoped_layout_only(self):
  m=i.Prompt();s=('License android-sdk-license:\n'+'-'*39+'\nSynthetic   scoped\npackage\tlicense.\n'+'-'*39+'\nAccept? (y/N): ').encode();self.assertEqual(m.decision(s),b'y\n');self.assertTrue(m.accepted)
 def test_scoped_layout_adversarial(self):
  for body in ('Synthetic scoped license.','Synthetic scoped package license!','Synthetic package scoped license.','Synthetic scoped package\u00a0license.','Synthetic scoped package\u200b license.','Synthetic scoped package license. extra','Synthetic scoped package\x1b[31m license.'):
   m=i.Prompt();s=('License android-sdk-license:\n'+'-'*39+'\n'+body+'\n'+'-'*39+'\nAccept? (y/N): ').encode();self.assertRaisesRegex(i.p.Stop,'DIGEST_MISMATCH',m.decision,s);self.assertFalse(m.accepted)
 def test_scoped_exact_id_even_rewrapped(self):
  m=i.Prompt();s=('License android-sdk-preview-license:\n'+'-'*39+'\nSynthetic   scoped\npackage\tlicense.\n'+'-'*39+'\nAccept? (y/N): ').encode();self.assertRaisesRegex(i.p.Stop,'UNRELATED_PACKAGE_LICENSE',m.decision,s);self.assertFalse(m.accepted)
if __name__=='__main__':unittest.main()
