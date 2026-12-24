import zipfile
import importlib.util,tempfile,pathlib,unittest,hashlib,xml.etree.ElementTree as ET
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('i',pathlib.Path(__file__).with_name('install-sdk-packages.py'));i=importlib.util.module_from_spec(spec);spec.loader.exec_module(i)
TEXT='Synthetic scoped package license.\n';SHA1=hashlib.sha1(TEXT.encode()).hexdigest();SHA256=hashlib.sha256(TEXT.strip().encode()).hexdigest()
class Tests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=pathlib.Path(self.t.name);self.sdk=self.root/'sdk';self.temp=self.root/'temp';self.sdk.mkdir();self.temp.mkdir();self.p1=patch.object(i.p,'SHA1',SHA1);self.p2=patch.object(i.p,'SHA256',SHA256);self.p3=patch.object(i.p,'LAYOUT_SHA256',hashlib.sha256(i.p.layout_normalized(TEXT).encode()).hexdigest());self.p1.start();self.p2.start();self.p3.start();self.addCleanup(self.p1.stop);self.addCleanup(self.p2.stop);self.addCleanup(self.p3.stop)
 def mock(self,wrong=False,missing=False,other=False,body=TEXT,receipt=None,no_receipt=False,extra_license=False):
  data=b'archive synthetic!';pin={'package.zip':(len(data),hashlib.sha1(data).hexdigest())};path=self.temp/'package.zip';manager=self.root/'mock-sdkmanager'
  prompt='License '+('unrelated' if other else i.p.LICENSE)+':\n---------------------------------------\n'+body+'\n---------------------------------------\nAccept? (y/N): '
  code='#!/usr/bin/env python3\nimport sys,time\nfrom pathlib import Path\nassert sys.argv[2:]==["--channel=0","--install","emulator","system-images;android-32;google_apis;x86_64"]\nprint('+repr(prompt)+',end="",flush=True)\nassert input()=="y"\nroot=Path('+repr(str(self.sdk))+')\n'
  if not no_receipt:
   marker=b'\n'+hashlib.sha1(body.encode()).hexdigest().encode() if receipt is None else receipt
   code+='(root/"licenses").mkdir();(root/"licenses/android-sdk-license").write_bytes('+repr(marker)+')\n'
  if extra_license:code+='(root/"licenses/unrelated-license").write_bytes(b"other")\n'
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
  em=self.sdk/'emulator';em.mkdir();(em/'source.properties').write_text('Pkg.Revision=37.3.11\n');im=self.sdk/'system-images/android-32/google_apis/x86_64';im.mkdir(parents=True);(im/'source.properties').write_text('Pkg.Revision=8\nAndroidVersion.ApiLevel=32\nSystemImage.Abi=x86_64\nSystemImage.TagId=google_apis\n')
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
  self.assertEqual(i.PACKAGES,('emulator','system-images;android-32;google_apis;x86_64'))
  self.assertEqual(sum(v[0] for v in i.ARCHIVES.values()),1888861746)
  self.assertEqual(set(i.ARCHIVES),{'emulator-linux_x64-16970787.zip','x86_64-32_r08.zip'})
 def test_scoped_layout_only(self):
  m=i.Prompt();s=('License android-sdk-license:\n'+'-'*39+'\nSynthetic   scoped\npackage\tlicense.\n'+'-'*39+'\nAccept? (y/N): ').encode();self.assertEqual(m.decision(s),b'y\n');self.assertTrue(m.accepted)
 def test_scoped_layout_adversarial(self):
  for body in ('Synthetic scoped license.','Synthetic scoped package license!','Synthetic package scoped license.','Synthetic scoped package\u00a0license.','Synthetic scoped package\u200b license.','Synthetic scoped package license. extra','Synthetic scoped package\x1b[31m license.'):
   m=i.Prompt();s=('License android-sdk-license:\n'+'-'*39+'\n'+body+'\n'+'-'*39+'\nAccept? (y/N): ').encode();self.assertRaisesRegex(i.p.Stop,'DIGEST_MISMATCH|UNEXPECTED_CONTROL',m.decision,s);self.assertFalse(m.accepted)
 def test_scoped_exact_id_even_rewrapped(self):
  m=i.Prompt();s=('License android-sdk-preview-license:\n'+'-'*39+'\nSynthetic   scoped\npackage\tlicense.\n'+'-'*39+'\nAccept? (y/N): ').encode();self.assertRaisesRegex(i.p.Stop,'UNRELATED_PACKAGE_LICENSE',m.decision,s);self.assertFalse(m.accepted)
 def test_scoped_exact_receipt_preserves_body_newlines(self):
  body='\nSynthetic   scoped\r\npackage\tlicense.\n\n';p=i.Prompt();s=('License android-sdk-license:\n'+'-'*39+'\n'+body+'\n'+'-'*39+'\nAccept? (y/N): ').encode();self.assertEqual(p.decision(s),b'y\n');self.assertEqual(p.expected_receipt_sha1,hashlib.sha1(body.encode()).hexdigest());self.assertNotEqual(p.expected_receipt_sha1,SHA1)
 def test_manager_correct_rewrapped_exact_receipt(self):
  body='\nSynthetic   scoped\npackage\tlicense.\n\n';self.assertIn('package.zip',self.mock(body=body)())
 def test_manager_wrong_receipt_denied(self):
  with self.assertRaisesRegex(i.p.Stop,'MANAGER_RECEIPT_MISMATCH'):self.mock(receipt=b'\n'+b'0'*40)()
 def test_manager_missing_receipt_denied(self):
  with self.assertRaisesRegex(i.p.Stop,'MANAGER_RECEIPT_MISMATCH'):self.mock(no_receipt=True)()
 def test_manager_extra_license_denied(self):
  with self.assertRaisesRegex(i.p.Stop,'MANAGER_RECEIPT_MISMATCH'):self.mock(extra_license=True)()
 def test_manager_extra_hash_duplicate_and_layout_denied(self):
  for wrong in (b'\n'+SHA1.encode()+b'\n'+b'0'*40,b'\n'+SHA1.encode()+b'\n'+SHA1.encode(),SHA1.encode()+b'\n',b''):
   with self.assertRaisesRegex(i.p.Stop,'MANAGER_RECEIPT_MISMATCH'):i.verify_scoped_license_change({}, {i.p.LICENSE:wrong}, SHA1)
 def test_scoped_wrong_boundary_and_invalid_utf8_denied(self):
  for body in (b'License android-sdk-license:\n----------\n'+TEXT.encode()+b'\n----------\nAccept? (y/N): ',b'License android-sdk-license:\n'+b'-'*39+b'\n'+TEXT.encode()+b'\xff\n'+b'-'*39+b'\nAccept? (y/N): '):
   m=i.Prompt();self.assertRaises(i.p.Stop,m.decision,body);self.assertFalse(m.accepted);self.assertIsNone(m.expected_receipt_sha1)
class API32LegacyMetadataTests(unittest.TestCase):
 RAW=b"Pkg.Desc=System Image x86_64 with Google APIs.\nPkg.Revision=4\nPkg.Dependencies=emulator#30.7.3\nAndroidVersion.ApiLevel=32\nSystemImage.Abi=x86_64\nSystemImage.TagId=google_apis\nSystemImage.TagDisplay=Google APIs\nSystemImage.GpuSupport=true\nAddon.VendorId=google\nAddon.VendorDisplay=Google Inc.\n\n"
 XML=b"""<repository><localPackage path="system-images;android-32;google_apis;x86_64"><type-details><api-level>32</api-level><tag><id>google_apis</id></tag><vendor><id>google</id></vendor><abi>x86_64</abi></type-details><revision><major>8</major></revision><uses-license ref="android-sdk-license"/><dependencies><dependency path="emulator"><min-revision><major>30</major><minor>7</minor><micro>3</micro></min-revision></dependency></dependencies></localPackage></repository>"""
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.sdk=pathlib.Path(self.t.name);em=self.sdk/'emulator';em.mkdir();(em/'source.properties').write_text('Pkg.Revision=37.3.10\n');(em/'emulator').touch()
  self.im=self.sdk/'system-images/android-32/google_apis/x86_64';self.im.mkdir(parents=True);(self.im/'system.img').touch();(self.im/'source.properties').write_bytes(self.RAW);(self.im/'package.xml').write_bytes(self.XML)
 def test_exact_legacy_raw_and_local_xml_revision8(self):i.verify_installed(self.sdk)
 def test_rewritten_revision8_source_rejected(self):
  (self.im/'source.properties').write_bytes(self.RAW.replace(b'Pkg.Revision=4',b'Pkg.Revision=8'));self.assertRaises(i.p.Stop,i.verify_installed,self.sdk)
 def test_wrong_local_xml_revision_api_abi_dependency_license(self):
  for old,new in ((b'<major>8</major>',b'<major>4</major>'),(b'<api-level>32</api-level>',b'<api-level>30</api-level>'),(b'<abi>x86_64</abi>',b'<abi>x86</abi>'),(b'<minor>7</minor>',b'<minor>8</minor>'),(b'android-sdk-license',b'other-license'),(b'android-32',b'android-31')):
   (self.im/'package.xml').write_bytes(self.XML.replace(old,new));self.assertRaises(i.p.Stop,i.verify_installed,self.sdk)
 def test_missing_and_malformed_local_xml(self):
  (self.im/'package.xml').unlink();self.assertRaises(i.p.Stop,i.verify_installed,self.sdk)
  (self.im/'package.xml').write_bytes(b'<broken');self.assertRaises(i.p.Stop,i.verify_installed,self.sdk)
 def test_exact_archive_member_and_wrong_raw(self):
  z=self.sdk/'image.zip'
  with zipfile.ZipFile(z,'w') as f:f.writestr(i.API32_SOURCE_MEMBER,self.RAW)
  with z.open('rb') as f:i.verify_archive_source_member(f.fileno())
  with zipfile.ZipFile(z,'w') as f:f.writestr(i.API32_SOURCE_MEMBER,self.RAW.replace(b'Pkg.Revision=4',b'Pkg.Revision=8'))
  with z.open('rb') as f:self.assertRaises(i.p.Stop,i.verify_archive_source_member,f.fileno())
if __name__=='__main__':unittest.main()
