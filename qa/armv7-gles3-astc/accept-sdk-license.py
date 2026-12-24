#!/usr/bin/env python3
"""One applicable official Android SDK license only, via interactive sdkmanager.
Never creates a license file/hash or sends blanket yes. Unknown prompts fail closed.
The caller must hold explicit user permission for this exact license and use.
"""
import hashlib,json,os,re,selectors,subprocess,sys,time,urllib.request,urllib.parse,xml.etree.ElementTree as ET
from pathlib import Path
LICENSE='android-sdk-license'; SHA1='efa68a6b3c661d18699d5c026771d5911cdc2f83'; SHA256='de5fa465e908e7f098e718082f013135b9a36ee706d032cf510f4f1153424b2a'
# Exact word/character sequence; only ASCII layout whitespace may differ.
LAYOUT_SHA256='1268aeee833b3a62463b58bd6df146b7835a0a94d8905511223ac415fe733f57'
METADATA=(
 ('https://dl.google.com/android/repository/repository2-3.xml','emulator',(37,3,10),'emulator-linux_x64-16970787.zip',350068887,'5f7314368fc6c05c937f6991bb4106214dc389e7'),
 ('https://dl.google.com/android/repository/sys-img/google_apis/sys-img2-3.xml','system-images;android-30;google_apis;x86_64',(16,),'x86_64-30_r16.zip',1438186618,'6ae21030eaadc041078444d3798e4b399f3e787d'))
REVIEW=re.compile(r'(?m)^([1-9]\d*) of ([1-9]\d*) SDK package (license|licenses) not accepted\.[ \t]*\nReview (license that has|licenses that have) not been accepted \(y/N\)\?[ \t]*$')
ACCEPT=re.compile(r'Accept\? \(y/N\):\s*$')
HEADER=re.compile(r'(?m)^([1-9]\d*)/([1-9]\d*): License ([a-z0-9._-]+):[ \t]*$')
SEP=re.compile(r'^-{10,}\s*$')
ANSI=re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
class Stop(RuntimeError):pass

def need(ok,msg):
 if not ok:raise Stop(msg)
def layout_normalized(text):
 # Only ASCII whitespace differences (e.g. console word wrapping) are allowed.
 # No Unicode/punctuation/case normalization, no removal or reordering of words.
 return re.sub(r'[ \t\r\n]+',' ',text).strip(' ')
def prompt_text_matches(text):
 raw=hashlib.sha256(text.encode()).hexdigest()
 normalized=layout_normalized(text)
 layout=hashlib.sha256(normalized.encode()).hexdigest()
 if raw==SHA256 and layout==LAYOUT_SHA256:return True
 if layout==LAYOUT_SHA256:
  print('SDK_LICENSE_PROMPT_LAYOUT_ONLY_MATCH exact_words=true',flush=True)
  return True
 # Diagnostic hashes and lengths only, never raw terms or console content.
 print(json.dumps({'license_prompt_raw_sha256':raw,'license_prompt_layout_sha256':layout,
                   'license_prompt_utf8_bytes':len(text.encode()),'license_prompt_words':len(normalized.split(' ')),
                   'expected_layout_sha256':LAYOUT_SHA256}),flush=True)
 return False

def read_sdk_meta(url):
 with urllib.request.urlopen(url,timeout=20) as r:
  need(urllib.parse.urlparse(r.geturl()).hostname=='dl.google.com','SDK_METADATA_UNEXPECTED_HOST')
  b=r.read(3_000_001);need(len(b)<=3_000_000,'SDK_METADATA_TOO_BIG');return b

def verify_metadata(doc,entry):
 _,pkg,rev,filename,size,checksum=entry;root=ET.fromstring(doc)
 lic=[x for x in root.findall('license') if x.get('id')==LICENSE]
 need(len(lic)==1 and lic[0].text is not None,'SDK_METADATA_LICENSE_MISSING')
 raw=lic[0].text
 need(hashlib.sha1(raw.encode()).hexdigest()==SHA1 and hashlib.sha256(raw.strip().encode()).hexdigest()==SHA256 and hashlib.sha256(layout_normalized(raw).encode()).hexdigest()==LAYOUT_SHA256,'SDK_METADATA_LICENSE_DIGEST_MISMATCH')
 matches=[]
 for x in root.findall('remotePackage'):
  if x.get('path')!=pkg:continue
  rr=x.find('revision');v=tuple(int(rr.findtext(k)) for k in ('major','minor','micro') if rr.find(k) is not None)
  if v==rev:matches.append(x)
 need(len(matches)==1,'SDK_METADATA_PACKAGE_REVISION_MISMATCH')
 x=matches[0];need(x.find('uses-license').get('ref')==LICENSE,'SDK_METADATA_PACKAGE_LICENSE_MISMATCH')
 archives=[a for a in x.findall('archives/archive/complete') if a.findtext('url')==filename]
 need(len(archives)==1 and int(archives[0].findtext('size'))==size and archives[0].findtext('checksum')==checksum,'SDK_METADATA_ARCHIVE_PIN_MISMATCH')
 return True

def snapshot(sdk):
 p=sdk/'licenses'
 if not p.exists():return {}
 need(p.is_dir() and not p.is_symlink(),'SDK_LICENSE_DIRECTORY_UNSAFE')
 result={}
 for f in p.iterdir():
  need(f.is_file() and not f.is_symlink() and f.stat().st_size<100_000,'SDK_LICENSE_FILE_UNSAFE')
  result[f.name]=f.read_bytes()
 return result

def accepted_hash(data):return SHA1.encode() in data.get(LICENSE,b'').splitlines()
def verify_license_change(before,after):
 need(accepted_hash(after),'SDK_LICENSE_ACCEPTANCE_NOT_CONFIRMED')
 need({k:v for k,v in before.items() if k!=LICENSE}=={k:v for k,v in after.items() if k!=LICENSE},'UNRELATED_SDK_LICENSE_CHANGED')
 old=before.get(LICENSE,b'').splitlines();new=after[LICENSE].splitlines()
 need({x for x in new if x.strip()}==({x for x in old if x.strip()}|{SHA1.encode()}),'UNEXPECTED_SDK_LICENSE_HASH_CHANGE')
 return True

class Prompts:
 def __init__(self):self.reviewed=False;self.accepted=False;self.declined=0;self.expected=0;self.seen=0
 def complete(self):return self.reviewed and self.accepted and self.seen==self.expected and self.declined==self.expected-1
 def decision(self,buf):
  # SDK Manager progress uses CR; normalize line endings only before parsing.
  s=buf.decode('utf-8','replace').replace('\r\n','\n').replace('\r','\n')
  review=REVIEW.search(s)
  if review:
   need(not self.reviewed and not self.accepted,'REPEATED_SDK_LICENSE_REVIEW')
   count,total=int(review.group(1)),int(review.group(2));need(1<=count<=total<=1000,'SDK_LICENSE_REVIEW_COUNT_MISMATCH')
   singular=count==1;need(review.group(3)==('license' if singular else 'licenses') and review.group(4)==('license that has' if singular else 'licenses that have'),'SDK_LICENSE_REVIEW_GRAMMAR_MISMATCH')
   self.expected=count;self.reviewed=True;return b'y\n' # review, never license acceptance
  m=ACCEPT.search(s)
  if not m:return None
  need(self.reviewed,'SDK_LICENSE_PROMPT_WITHOUT_REVIEW')
  headers=list(HEADER.finditer(s[:m.start()]));need(len(headers)==1,'SDK_LICENSE_PROMPT_ID_AMBIGUOUS')
  h=headers[0];index,total=int(h.group(1)),int(h.group(2));name=h.group(3)
  need(total==self.expected and index==self.seen+1 and index<=total,'SDK_LICENSE_PROMPT_COUNT_MISMATCH')
  self.seen=index
  if name!=LICENSE:self.declined+=1;return b'n\n'
  need(not self.accepted,'SDK_LICENSE_TARGET_REPEATED')
  lines=s[h.end():m.start()].strip(' \t\r\n').split('\n');need(len(lines)>=3 and SEP.fullmatch(lines[0]) and SEP.fullmatch(lines[-1]),'SDK_LICENSE_TEXT_BOUNDARY_MISMATCH')
  title='\n'.join(lines[1:-1]).strip(' \t\r\n')
  need(prompt_text_matches(title),'SDK_LICENSE_PROMPT_DIGEST_MISMATCH')
  self.accepted=True;return b'y\n'

def interactive(sdk,manager,timeout=60):
 p=subprocess.Popen([str(manager),'--sdk_root='+str(sdk),'--licenses'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
 sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ);buf=b'';prompts=Prompts();deadline=time.monotonic()+timeout
 try:
  while True:
   remain=deadline-time.monotonic();need(remain>0,'SDK_LICENSE_CLI_TIMEOUT')
   ready=sel.select(min(1,remain))
   if not ready:
    if p.poll() is not None:break
    continue
   b=os.read(p.stdout.fileno(),65536)
   if not b:break
   buf+=b;need(len(buf)<=1_000_000,'SDK_LICENSE_CLI_OUTPUT_LIMIT')
   answer=prompts.decision(buf)
   if answer is not None:
    p.stdin.write(answer);p.stdin.flush();buf=b''
  rc=p.wait(timeout=max(1,int(deadline-time.monotonic())))
  # Declined unrelated licenses can cause an overall nonzero status; target
  # still must have been accepted exactly and actual SDK manager file verified.
  need(prompts.complete(),'SDK_LICENSE_TARGET_OR_PROMPT_SEQUENCE_NOT_CONFIRMED')
  return {'sdkmanager_returncode':rc,'target_acceptance_sent':True,'unrelated_declined':prompts.declined}
 finally:
  sel.close()
  if p.poll() is None:
   import signal
   os.killpg(p.pid,signal.SIGTERM)
   try:p.wait(timeout=3)
   except subprocess.TimeoutExpired:os.killpg(p.pid,signal.SIGKILL);p.wait()

def main():
 sdk=Path(sys.argv[1]).resolve();need(sdk==Path(os.environ['ANDROID_HOME']).resolve(),'SDK_ROOT_MISMATCH')
 manager=sdk/'cmdline-tools/latest/bin/sdkmanager';need(manager.is_file() and os.access(manager,os.X_OK),'SDK_MANAGER_MISSING')
 for entry in METADATA:verify_metadata(read_sdk_meta(entry[0]),entry)
 before=snapshot(sdk)
 if accepted_hash(before):
  print('SDK_LICENSE_ALREADY_ACCEPTED_METADATA_VERIFIED');return
 receipt=interactive(sdk,manager);after=snapshot(sdk);verify_license_change(before,after)
 print(json.dumps({'sdk_license':LICENSE,'official_sha1':SHA1,'prompt_text_sha256':SHA256,'actual_sdkmanager_acceptance_verified':True,**receipt}))
if __name__=='__main__':
 try: main()
 except Stop as e: print('STOP_'+str(e),file=sys.stderr);sys.exit(2)
