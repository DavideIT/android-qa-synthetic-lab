#!/usr/bin/env python3
"""Offline-reviewed package-specific official SDK install; never writes license hashes.
Two exact named packages (image and its only explicit dependency emulator), one
applicable official license. Retain read-only archive FDs through installer deletion.
If real installer archive format/location differs, stop rather than waive checksum.
"""
import hashlib,importlib.util,json,os,re,selectors,signal,stat,subprocess,sys,time,zipfile,xml.etree.ElementTree as ET
from pathlib import Path
spec=importlib.util.spec_from_file_location('license_pin',Path(__file__).with_name('accept-sdk-license.py'));p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
PACKAGES=('emulator','system-images;android-32;google_apis;x86_64')
ARCHIVES={entry[3]:(entry[4],entry[5]) for entry in p.METADATA}
API32_ARCHIVE='x86_64-32_r08.zip'
# Official repository lists rev8, but bounded read of the official R08 ZIP
# central directory + source.properties member (CRC checked) reveals exact legacy
# Pkg.Revision=4. Verify the pinned full archive first, the actual member bytes,
# and the SDK-manager-generated authoritative local package.xml revision8.
API32_SOURCE_MEMBER='x86_64/source.properties'
API32_SOURCE_BYTES=293
API32_SOURCE_SHA256='0d899ec09983dd45e45303ea5bfbc28f70b4d5303bda5e3778cbf0a3409b233e'
# Android SDK cmdline-tools 24.0 SdkManagerCli.printLicense prints the
# exact License.getValue() with println and 39-hyphen separator lines.
# Parse the raw Linux console bytes, never strip or rewrap the license body
# used for the manager receipt hash. Only canonical word matching (in p)
# tolerates ASCII layout differences when authorizing the pinned terms.
HEADER=re.compile(rb'(?m)(?:^|(?<=\r))License ([a-z0-9._-]+):[ \t]*(?=\n)')
ACCEPT=re.compile(rb'Accept\? \(y/N\):[ \t\r\n]*$')
BOUNDARY=b'\n'+b'-'*39+b'\n'

def verify_dependencies(doc,entry):
 p.verify_metadata(doc,entry);_,pkg,rev,*_=entry
 root=ET.fromstring(doc)
 for x in root.findall('remotePackage'):
  if x.get('path')!=pkg:continue
  rr=x.find('revision');v=tuple(int(rr.findtext(k)) for k in ('major','minor','micro') if rr.find(k) is not None)
  if v!=rev:continue
  dependencies=[(d.get('path'),tuple(int(d.findtext('min-revision/'+k)) for k in ('major','minor','micro') if d.find('min-revision/'+k) is not None)) for d in x.findall('dependencies/dependency')]
  p.need(dependencies==([] if pkg=='emulator' else [('emulator',(30,7,3))]),'UNEXPECTED_PACKAGE_DEPENDENCY')
  return
 raise p.Stop('PACKAGE_DEPENDENCY_PIN_NOT_FOUND')

class Prompt:
 def __init__(self):self.accepted=False;self.expected_receipt_sha1=None
 def decision(self,buf):
  m=ACCEPT.search(buf)
  if not m:return None
  headers=list(HEADER.finditer(buf[:m.start()]));p.need(len(headers)==1,'PACKAGE_LICENSE_PROMPT_ID_AMBIGUOUS')
  h=headers[0];p.need(h.group(1).decode('ascii')==p.LICENSE,'UNRELATED_PACKAGE_LICENSE_REFUSED');p.need(not self.accepted,'PACKAGE_LICENSE_REPEATED')
  section=buf[h.end():m.start()]
  p.need(section.startswith(BOUNDARY) and section.endswith(BOUNDARY) and len(section)>2*len(BOUNDARY),'PACKAGE_LICENSE_BOUNDARY_MISMATCH')
  # The trailing LF before the closing separator is println's delimiter,
  # not part of getValue(). Preserve all other bytes including final LF(s).
  body=section[len(BOUNDARY):-len(BOUNDARY)]
  try:text=body.decode('utf-8','strict')
  except UnicodeDecodeError:raise p.Stop('PACKAGE_LICENSE_INVALID_UTF8')
  p.need(all(ord(ch)>=32 or ch in '\r\n\t' for ch in text),'PACKAGE_LICENSE_UNEXPECTED_CONTROL')
  p.need(p.prompt_text_matches(text.strip(' \t\r\n')),'PACKAGE_LICENSE_PROMPT_DIGEST_MISMATCH')
  self.expected_receipt_sha1=hashlib.sha1(body).hexdigest()
  print(json.dumps({'manager_prompt_exact_raw_sha1':self.expected_receipt_sha1,'manager_prompt_exact_raw_bytes':len(body),'pinned_terms_verified':True}),flush=True)
  self.accepted=True;return b'y\n'

def verify_scoped_license_change(before,after,expected):
 # SDK License.setAccepted uses APPEND/CREATE with String.format("%n%s", hash).
 # An empty isolated SDK on Linux must contain precisely its one marker.
 # Never write that marker ourselves; any absent or unrelated marker fails.
 p.need(not before,'ISOLATED_SDK_LICENSES_NOT_EMPTY')
 p.need(isinstance(expected,str) and re.fullmatch(r'[0-9a-f]{40}',expected),'SDK_LICENSE_PROMPT_HASH_ABSENT')
 expected_file=b'\n'+expected.encode('ascii')
 observed=after.get(p.LICENSE,b'')
 if after!={p.LICENSE:expected_file}:
  print(json.dumps({'expected_manager_prompt_sha1':expected,'observed_target_sha1_lines':[line.decode('ascii') for line in observed.splitlines() if re.fullmatch(rb'[0-9a-f]{40}',line)],'license_file_count':len(after),'target_present':p.LICENSE in after,'target_bytes':len(observed)}),flush=True)
  raise p.Stop('SDK_LICENSE_MANAGER_RECEIPT_MISMATCH')
 print(json.dumps({'manager_written_exact_prompt_sha1_verified':expected,'only_target_license_file':True}),flush=True)
 return True

def verify_archive_source_member(fd):
 with os.fdopen(os.dup(fd),'rb') as f,zipfile.ZipFile(f) as z:
  matches=[i for i in z.infolist() if i.filename==API32_SOURCE_MEMBER]
  p.need(len(matches)==1 and matches[0].file_size==API32_SOURCE_BYTES,'API32_ARCHIVE_SOURCE_MEMBER_IDENTITY')
  raw=z.read(matches[0]);p.need(len(raw)==API32_SOURCE_BYTES and hashlib.sha256(raw).hexdigest()==API32_SOURCE_SHA256,'API32_ARCHIVE_SOURCE_MEMBER_DIGEST_MISMATCH')
 print(json.dumps({'api32_archived_source_properties_exact_sha256':API32_SOURCE_SHA256,'archive_source_member_bytes':API32_SOURCE_BYTES,'legacy_source_property_revision':4,'authoritative_remote_package_revision':8}),flush=True)
class ArchiveWatch:
 def __init__(self,roots,pins=ARCHIVES):self.roots=roots;self.pins=pins;self.fds={};self.inodes={}
 def scan(self):
  for root in self.roots:
   for edir,dirs,files in os.walk(root,followlinks=False):
    # Installed/unpacked package ZIP assets are not SDK manager transfer archives.
    dirs[:]=[d for d in dirs if d not in ('unzip','system-images','emulator','platform-tools')]
    for name in files:
     if name not in self.pins:continue
     path=Path(edir)/name
     try:fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
     except FileNotFoundError:continue # if too fast, verification fails below
     st=os.fstat(fd)
     if not stat.S_ISREG(st.st_mode):os.close(fd);raise p.Stop('SDK_ARCHIVE_NOT_REGULAR')
     inode=(st.st_dev,st.st_ino)
     if name in self.fds:
      os.close(fd);p.need(self.inodes[name]==inode,'SDK_ARCHIVE_REPLACED')
     else:self.fds[name]=fd;self.inodes[name]=inode
 def verify(self):
  p.need(set(self.fds)==set(self.pins),'SDK_ARCHIVE_NOT_OBSERVED');out={}
  for name,fd in self.fds.items():
   size,digest=self.pins[name];p.need(os.fstat(fd).st_size==size,'SDK_ARCHIVE_SIZE_MISMATCH');os.lseek(fd,0,os.SEEK_SET);h=hashlib.sha1();n=0
   while True:
    b=os.read(fd,8*1024*1024)
    if not b:break
    h.update(b);n+=len(b)
   p.need(n==size and h.hexdigest()==digest and os.fstat(fd).st_size==size,'SDK_ARCHIVE_DIGEST_MISMATCH')
   if name==API32_ARCHIVE:verify_archive_source_member(fd)
   out[name]={'bytes':size,'sha1':digest}
  return out
 def close(self):
  for fd in self.fds.values():os.close(fd)
  self.fds.clear()

def run_install(manager,sdk,temp,timeout=500,pins=ARCHIVES):
 p.need(sdk.is_dir() and temp.is_dir() and not sdk.is_symlink() and not temp.is_symlink(),'SDK_ISOLATION_REQUIRED')
 # Redirect both native and JVM temporary roots into monitored isolated trees.
 # SDK manager may place downloads in its SDK-specific .temp dir or java.io.tmpdir.
 # No managed runner SDK license file is read or written.
 home=temp/'home';java_temp=temp/'java';home.mkdir(mode=0o700);java_temp.mkdir(mode=0o700)
 before=p.snapshot(sdk);p.need(not before,'ISOLATED_SDK_LICENSES_NOT_EMPTY')
 watcher=ArchiveWatch([sdk,temp],pins);prompt=Prompt();env=dict(os.environ);env.update({'ANDROID_HOME':str(sdk),'ANDROID_SDK_ROOT':str(sdk),'TMPDIR':str(temp),'ANDROID_USER_HOME':str(temp/'android-user-home'),'HOME':str(home),'JAVA_TOOL_OPTIONS':'-Djava.io.tmpdir='+str(java_temp)})
 proc=subprocess.Popen([str(manager),'--sdk_root='+str(sdk),'--channel=0','--install',*PACKAGES],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True,env=env)
 sel=selectors.DefaultSelector();sel.register(proc.stdout,selectors.EVENT_READ);buf=b'';deadline=time.monotonic()+timeout
 try:
  while True:
   remain=deadline-time.monotonic();p.need(remain>0,'SDK_PACKAGE_INSTALL_TIMEOUT');watcher.scan()
   if not sel.select(min(.2,remain)):
    if proc.poll() is not None:break
    continue
   b=os.read(proc.stdout.fileno(),65536)
   if not b:break
   buf+=b
   # Retain exact prompt text until answered; bounded diagnostic progress.
   p.need(len(buf)<=2_000_000,'SDK_PACKAGE_OUTPUT_LIMIT')
   answer=prompt.decision(buf)
   if answer is not None:proc.stdin.write(answer);proc.stdin.flush();buf=b''
  rc=proc.wait(timeout=max(1,int(deadline-time.monotonic())));watcher.scan()
  p.need(rc==0 and prompt.accepted,'SDK_PACKAGE_OR_LICENSE_NOT_CONFIRMED')
  verify_scoped_license_change(before,p.snapshot(sdk),prompt.expected_receipt_sha1);return watcher.verify()
 finally:
  sel.close();watcher.close()
  if proc.poll() is None:
   os.killpg(proc.pid,signal.SIGTERM)
   try:proc.wait(timeout=3)
   except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
  proc.stdout.close();proc.stdin.close()

def properties(path):
 return dict(line.split('=',1) for line in path.read_text().splitlines() if '=' in line and not line.startswith('#'))
def bounded_meta(v):
 if isinstance(v,str) and re.fullmatch(r'[A-Za-z0-9._;# +/-]{1,120}',v):return v
 return None
def verify_local_package_xml(path):
 p.need(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=262144,'API32_LOCAL_PACKAGE_XML_MISSING_OR_OVERSIZED')
 raw=path.read_bytes()
 try:root=ET.fromstring(raw)
 except ET.ParseError:raise p.Stop('API32_LOCAL_PACKAGE_XML_MALFORMED')
 pkgs=[x for x in root.iter() if x.tag.rsplit('}',1)[-1]=='localPackage']
 p.need(len(pkgs)==1,'API32_LOCAL_PACKAGE_XML_AMBIGUOUS')
 x=pkgs[0]
 def child(parent,name):
  rows=[r for r in parent if r.tag.rsplit('}',1)[-1]==name]
  p.need(len(rows)==1,'API32_LOCAL_PACKAGE_XML_FIELD_MISSING_OR_AMBIGUOUS_'+name)
  return rows[0]
 def field(parent,name):return child(parent,name).text
 rev=child(x,'revision');major=field(rev,'major')
 rem={z.tag.rsplit('}',1)[-1]:z.text for z in rev if z.tag.rsplit('}',1)[-1]!='major'}
 p.need(set(rem)<={'minor','micro'} and all(v=='0' for v in rem.values()) and len(rev)==1+len(rem),'API32_LOCAL_PACKAGE_XML_REVISION_SHAPE')
 typ=child(x,'type-details');api=field(typ,'api-level');abi=field(typ,'abi');tag=field(child(typ,'tag'),'id');vendor=field(child(typ,'vendor'),'id')
 lic=child(x,'uses-license').get('ref');dep=child(x,'dependencies');deps=[r for r in dep if r.tag.rsplit('}',1)[-1]=='dependency']
 dep_values=[]
 for e in deps:
  mr=child(e,'min-revision');dep_values.append((e.get('path'),tuple(field(mr,k) for k in ('major','minor','micro'))))
 report={'api32_local_package_xml_sha256':hashlib.sha256(raw).hexdigest(),'path':bounded_meta(x.get('path')),'revision':bounded_meta(major),'api':bounded_meta(api),'abi':bounded_meta(abi),'tag':bounded_meta(tag),'vendor':bounded_meta(vendor),'license':bounded_meta(lic),'dependency_count':len(deps),'dependency_matches':dep_values==[('emulator',('30','7','3'))]}
 print(json.dumps(report),flush=True)
 p.need((x.get('path'),major,api,abi,tag,vendor,lic)==('system-images;android-32;google_apis;x86_64','8','32','x86_64','google_apis','google','android-sdk-license') and dep_values==[('emulator',('30','7','3'))] and len(dep)==1,'API32_LOCAL_PACKAGE_XML_AUTHORITATIVE_METADATA_MISMATCH')
 return True
def verify_installed(sdk):
 em=properties(sdk/'emulator/source.properties');root=sdk/'system-images/android-32/google_apis/x86_64';p.need(em.get('Pkg.Revision','').strip()=='37.3.10','INSTALLED_EMULATOR_REVISION_MISMATCH')
 src=root/'source.properties';p.need(src.is_file() and not src.is_symlink() and 0<src.stat().st_size<=16384,'API32_INSTALLED_SOURCE_PROPERTIES_MISSING_OR_OVERSIZED')
 raw=src.read_bytes();im=properties(src);observed={k:bounded_meta(im.get(k,'').strip()) for k in ('Pkg.Revision','AndroidVersion.ApiLevel','SystemImage.Abi','SystemImage.TagId','Pkg.Dependencies')}
 print(json.dumps({'api32_installed_legacy_source_properties_sha256':hashlib.sha256(raw).hexdigest(),'source_properties_bytes':len(raw),'observed_allowlisted_fields':observed,'exact_archived_legacy_source_sha256':API32_SOURCE_SHA256,'expected_authoritative_package_revision':8,'package_xml_present':(root/'package.xml').is_file()}),flush=True)
 p.need(len(raw)==API32_SOURCE_BYTES and hashlib.sha256(raw).hexdigest()==API32_SOURCE_SHA256 and observed=={'Pkg.Revision':'4','AndroidVersion.ApiLevel':'32','SystemImage.Abi':'x86_64','SystemImage.TagId':'google_apis','Pkg.Dependencies':'emulator#30.7.3'},'API32_INSTALLED_LEGACY_SOURCE_MEMBER_MISMATCH')
 verify_local_package_xml(root/'package.xml')
 p.need((sdk/'emulator/emulator').is_file() and (root/'system.img').is_file(),'INSTALLED_PACKAGE_FILES_MISSING')
 print(json.dumps({'api32_exact_archived_legacy_source_and_authoritative_manager_revision_verified':True,'legacy_source_revision':4,'manager_local_package_revision':8}),flush=True)

def main():
 manager,sdk,temp=(Path(x).resolve() for x in sys.argv[1:]);p.need(manager.is_file() and os.access(manager,os.X_OK),'SDKMANAGER_MISSING')
 for entry in p.METADATA:verify_dependencies(p.read_sdk_meta(entry[0]),entry)
 archives=run_install(manager,sdk,temp);verify_installed(sdk)
 print(json.dumps({'manager_written_exact_sdk_license_verified':True,'exact_installed_package_pins_verified':True,'archives':archives,'duplicate_download':False,'synthetic_only':True,'application_credit':0}))
if __name__=='__main__':
 try:main()
 except p.Stop as e:print('STOP_'+str(e),file=sys.stderr);sys.exit(2)
