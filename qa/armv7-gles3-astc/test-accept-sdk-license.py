#!/usr/bin/env python3
"""Offline synthetic and exact real-text prompt tests; never contacts SDK or writes real licenses."""
import importlib.util,tempfile,unittest,hashlib,xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('license_accept',Path(__file__).with_name('accept-sdk-license.py'))
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
TEXT='Synthetic license fixture, not real SDK terms.\n\nOnly synthetic test.\n'
S1=hashlib.sha1(TEXT.encode()).hexdigest();S2=hashlib.sha256(TEXT.strip().encode()).hexdigest()
def review(count=3,total=6):
 return (f'{count} of {total} SDK package '+('license' if count==1 else 'licenses')+' not accepted.\nReview '+('license that has' if count==1 else 'licenses that have')+' not been accepted (y/N)? ').encode()
def prompt(name='android-sdk-license',text=TEXT,index=1,total=3):return (f'\n{index}/{total}: License {name}:\n---------------------------------------\n{text}\n---------------------------------------\nAccept? (y/N): ').encode()
class Tests(unittest.TestCase):
 def setUp(self):
  self.p1=patch.object(a,'SHA1',S1);self.p2=patch.object(a,'SHA256',S2);self.p3=patch.object(a,'LAYOUT_SHA256',hashlib.sha256(a.layout_normalized(TEXT).encode()).hexdigest());self.p1.start();self.p2.start();self.p3.start();self.addCleanup(self.p1.stop);self.addCleanup(self.p2.stop);self.addCleanup(self.p3.stop)
 def reviewed(self,count=3):
  p=a.Prompts();self.assertEqual(p.decision(review(count)),b'y\n');return p
 def test_target_exact_only(self):
  p=self.reviewed();self.assertEqual(p.decision(prompt('android-sdk-preview-license',index=1)),b'n\n');self.assertEqual(p.decision(prompt(index=2)),b'y\n');self.assertEqual(p.decision(prompt('unrelated-license',index=3)),b'n\n');self.assertTrue(p.complete());self.assertEqual(p.declined,2)
 def test_no_mutated_prompt_acceptance(self):
  p=self.reviewed();self.assertRaises(a.Stop,p.decision,prompt(text=TEXT+'changed'));self.assertFalse(p.accepted)
 def test_no_accept_without_review(self):self.assertRaises(a.Stop,a.Prompts().decision,prompt())
 def test_ambiguous_prompt_rejected(self):
  p=self.reviewed();self.assertRaises(a.Stop,p.decision,b'1/3: License other:\n'+prompt());self.assertFalse(p.accepted)
 def test_unrelated_declined_even_if_exact_text(self):
  p=self.reviewed();self.assertEqual(p.decision(prompt('unknown-license')),b'n\n');self.assertFalse(p.accepted)
 def test_repeat_target_rejected(self):
  p=self.reviewed();self.assertEqual(p.decision(prompt()),b'y\n');self.assertRaises(a.Stop,p.decision,prompt(index=2))
 def test_license_file_actual_change_check(self):
  before={'unrelated-license':b'old\n','android-sdk-license':b'old-hash\n'};after={**before,'android-sdk-license':b'old-hash\n'+S1.encode()+b'\n'}
  self.assertTrue(a.verify_license_change(before,after));self.assertRaises(a.Stop,a.verify_license_change,before,{**after,'unrelated-license':b'changed\n'});self.assertRaises(a.Stop,a.verify_license_change,before,{**after,'android-sdk-license':after['android-sdk-license']+b'unknown\n'});self.assertRaises(a.Stop,a.verify_license_change,before,before)
 def test_metadata_pins_and_applicable_license(self):
  root=ET.Element('sdk-repository');ET.SubElement(root,'license',id=a.LICENSE).text=TEXT;p=ET.SubElement(root,'remotePackage',path='demo');r=ET.SubElement(p,'revision');ET.SubElement(r,'major').text='1';ET.SubElement(p,'uses-license',ref=a.LICENSE);arc=ET.SubElement(ET.SubElement(ET.SubElement(p,'archives'),'archive'),'complete');ET.SubElement(arc,'url').text='demo.zip';ET.SubElement(arc,'size').text='7';ET.SubElement(arc,'checksum').text='hash'
  pin=('https://dl.google.com/example','demo',(1,),'demo.zip',7,'hash');self.assertTrue(a.verify_metadata(ET.tostring(root),pin));p.find('uses-license').set('ref','other');self.assertRaises(a.Stop,a.verify_metadata,ET.tostring(root),pin);p.find('uses-license').set('ref',a.LICENSE);arc.find('size').text='8';self.assertRaises(a.Stop,a.verify_metadata,ET.tostring(root),pin)
 def test_partial_prompt_yields_no_reply(self):
  p=self.reviewed();self.assertIsNone(p.decision(prompt()[:-10]));self.assertFalse(p.accepted)
 def test_singular_review_and_numbered_target(self):
  p=self.reviewed(1);self.assertEqual(p.decision(prompt(total=1)),b'y\n');self.assertTrue(p.complete())
 def test_wrong_count_index_and_unrelated_grammar(self):
  for index,total in ((2,3),(1,4),(1,1),(4,3)):
   p=self.reviewed();self.assertRaises(a.Stop,p.decision,prompt(index=index,total=total));self.assertFalse(p.accepted)
  for text in (review(7,6),review(1).replace(b'SDK package license',b'SDK package licenses'),review(2).replace(b'licenses that have',b'license that has')):
   self.assertRaises(a.Stop,a.Prompts().decision,text)
 def test_missing_number_and_repeated_or_skipped_index(self):
  p=self.reviewed();self.assertRaises(a.Stop,p.decision,prompt().replace(b'1/3: ',b''));self.assertFalse(p.accepted)
  p=self.reviewed();self.assertEqual(p.decision(prompt('other',index=1)),b'n\n');self.assertRaises(a.Stop,p.decision,prompt(index=3));self.assertFalse(p.accepted)
  p=self.reviewed();self.assertEqual(p.decision(prompt('other',index=1)),b'n\n');self.assertRaises(a.Stop,p.decision,prompt(index=1));self.assertFalse(p.accepted)
 def test_incomplete_sequence_not_success(self):
  p=self.reviewed();self.assertEqual(p.decision(prompt()),b'y\n');self.assertFalse(p.complete())
 def test_layout_only_rewrap(self):
  p=self.reviewed(1);self.assertEqual(p.decision(prompt(text='Synthetic  license\tfixture,\nnot real SDK terms.\nOnly synthetic test.',total=1)),b'y\n');self.assertTrue(p.complete())
 def test_no_punctuation_case_word_or_unicode_change(self):
  for mutation in (TEXT.replace('fixture,','fixture.'),TEXT.replace('Synthetic','synthetic'),TEXT.replace('not real','real not'),TEXT.replace('not real','real'),TEXT.replace('not real','not\u00a0real'),TEXT.replace('not real','not\u200breal'),TEXT.replace('not real','not\vreal'),TEXT.replace('not real','not\x1b[31m real')):
   p=self.reviewed(1);self.assertRaises(a.Stop,p.decision,prompt(text=mutation,total=1));self.assertFalse(p.accepted)
if __name__=='__main__':unittest.main()
