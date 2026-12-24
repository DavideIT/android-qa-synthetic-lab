#!/usr/bin/env python3
"""Deterministic clean-boot/snapshot benchmark protocol. No ADB or GitHub side effects.
Backend supplies real or synthetic operations; strict state equality before every installation.
"""
from __future__ import annotations
import dataclasses,hashlib,json,pathlib,re,secrets,time
from typing import Protocol
PACKAGES=tuple(f'org.example.avdlab.case{i}' for i in range(1,6))
ACTIVITY='org.example.avdlab.fixture.MainActivity'
class Stop(RuntimeError):pass
def need(ok,msg):
 if not ok:raise Stop(msg)
def sha_file(p):
 with pathlib.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canon_sha(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':')).encode()).hexdigest()
@dataclasses.dataclass(frozen=True)
class Fixture:
 case:int;package:str;activity:str;apk:pathlib.Path;sha256:str;bytes:int;dex_sha256:str;cert_sha256:str
 def validate(self):
  need(type(self.case) is int and 1<=self.case<=5 and self.package==PACKAGES[self.case-1] and self.activity==ACTIVITY,'fixture identity invalid')
  need(self.apk.name==f'case{self.case}.apk' and self.apk.is_file() and not self.apk.is_symlink() and type(self.bytes) is int and self.bytes>0 and self.apk.stat().st_size==self.bytes,'fixture file/length invalid')
  need(all(re.fullmatch('[a-f0-9]{64}',x) for x in (self.sha256,self.dex_sha256,self.cert_sha256)) and sha_file(self.apk)==self.sha256,'fixture bytes changed')
  return self
@dataclasses.dataclass(frozen=True)
class Host:
 pid:int;start_ticks:int;avd:str;serial:str='emulator-5554'
 def validate(self):
  need(type(self.pid) is int and self.pid>0 and type(self.start_ticks) is int and self.start_ticks>0 and re.fullmatch(r'lab_(?:cold[1-5]|warm)_[a-f0-9]{12}',self.avd) and self.serial=='emulator-5554','host process identity invalid');return self
@dataclasses.dataclass(frozen=True)
class Guest:
 avd:str;serial:str;boot_id:str;android_id:str;fingerprint:str;abi:str;sdk:int;boot_completed:bool;packages:tuple[str,...];all_packages:tuple[str,...];third_party:tuple[str,...];dirty_markers:tuple[str,...]
 def validate(self):
  need(self.serial=='emulator-5554' and isinstance(self.avd,str) and re.fullmatch(r'lab_(?:cold[1-5]|warm)_[a-f0-9]{12}',self.avd),'guest identity invalid')
  need(re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}',self.boot_id) and re.fullmatch('[a-f0-9]{16}',self.android_id),'guest boot or Android identity invalid')
  need(self.boot_completed is True and self.abi=='x86_64' and self.sdk==30 and 10<=len(self.fingerprint)<=512,'guest bootstrap not ready')
  for p in (self.packages,self.all_packages,self.third_party):need(isinstance(p,tuple) and p==tuple(sorted(set(p))) and all(re.fullmatch(r'[A-Za-z0-9_.]+',x) for x in p),'package inventory incomplete/duplicate')
  need('android' in self.packages and set(self.packages)<=set(self.all_packages) and set(self.third_party)<=set(self.packages),'bootstrap package inventory invalid')
  need(isinstance(self.dirty_markers,tuple) and self.dirty_markers==tuple(sorted(set(self.dirty_markers))) and all(re.fullmatch('avd-lab-[a-f0-9]{32}',x) for x in self.dirty_markers),'dirty marker inventory invalid')
  return self
 def clean(self):
  self.validate();need(not (set(PACKAGES)&set(self.all_packages)) and not self.dirty_markers,'dirty guest or stale fixture package');return self
 def system_key(self):return (self.fingerprint,self.abi,self.sdk,self.packages,self.all_packages,self.third_party)
 def digest(self):return canon_sha(dataclasses.asdict(self))
@dataclasses.dataclass(frozen=True)
class CaseResult:
 package:str;nonce:str;device_apk_sha256:str;clean_private_data:bool;first_run_clean:bool;counter:int;marker_nonce:str;dirty_marker_present:bool;center_red:bool;corner_blue:bool;gl_error:int;renderer:str;vendor:str;version:str
 def validate(self,fixture,nonce):
  need(self.package==fixture.package and self.nonce==nonce and self.marker_nonce==nonce and self.device_apk_sha256==fixture.sha256,'actual fixture/result identity mismatch')
  need(self.clean_private_data is True and self.first_run_clean is True and type(self.counter) is int and self.counter==1 and self.dirty_marker_present is True,'fixture private-data contamination')
  need(self.center_red is True and self.corner_blue is True and type(self.gl_error) is int and self.gl_error==0,'synthetic GLES probe failed')
  gl=' '.join((self.renderer,self.vendor,self.version)).lower();need(all(isinstance(x,str) and 1<=len(x)<=300 for x in (self.renderer,self.vendor,self.version)) and 'angle' in gl and 'swiftshader' in gl,'swangle renderer not independently observed')
  return self
class Backend(Protocol):
 def boot(self,tag:str)->Host:...
 def host(self)->Host:...
 def observe(self,host:Host)->Guest:...
 def snapshot_save(self,host:Host,name:str)->None:...
 def snapshot_load(self,host:Host,name:str)->None:...
 def run_case(self,host:Host,fixture:Fixture,nonce:str)->CaseResult:...
 def close(self,host:Host)->None:...
class Bench:
 def __init__(self,backend:Backend,fixtures:list[Fixture],cases:int=2,clock=time.monotonic,nonce_factory=lambda:secrets.token_hex(16)):
  need(type(cases) is int and cases in (2,5),'exact 2-case pilot or explicit five cases only');need(len(fixtures)==5 and [x.case for x in fixtures]==list(range(1,6)),'exact fixture inventory missing');self.backend=backend;self.fixtures=[x.validate() for x in fixtures];need(len({x.sha256 for x in fixtures})==5 and len({x.cert_sha256 for x in fixtures})==1 and len({x.dex_sha256 for x in fixtures})==1,'same signed fixture corpus identity missing');self.n=cases;self.clock=clock;self.nonce_factory=nonce_factory;self.seen_nonces=set();self.baseline_system=None;self.seen_boots=set();self.seen_hosts=set();self.live=None;self.saved=False;self.warm_baseline=None;self.events=[];self.results={'cold':[],'warm':[]};self.cold_total=None;self.warm_total=None
 def now(self):return self.clock()
 def event(self,kind,arm,**fields):self.events.append({'type':kind,'arm':arm,**fields})
 def host_exact(self,h):need(self.backend.host().validate()==h,'host process PID/start ticks/AVD changed')
 def observe_clean(self,h,expected=None):
  self.host_exact(h);g=self.backend.observe(h).clean();self.host_exact(h);need(g.avd==h.avd and g.serial==h.serial,'ADB transport changed')
  if expected is not None:need(g==expected,'stale/dirty snapshot or bootstrap identity mismatch')
  if self.baseline_system is None:self.baseline_system=g.system_key()
  else:need(g.system_key()==self.baseline_system,'cold/warm bootstrap packages or system mismatch')
  return g
 def boot_clean(self,tag,arm):
  start=self.now();need(self.live is None,'prior host still live');h=self.backend.boot(tag).validate();self.live=h;self.host_exact(h);g=self.observe_clean(h);need(g.boot_id not in self.seen_boots and (h.pid,h.start_ticks) not in self.seen_hosts,'cold boot is stale/reused');self.seen_boots.add(g.boot_id);self.seen_hosts.add((h.pid,h.start_ticks));self.event('boot_clean',arm,seconds=self.now()-start,bootstrap_sha256=g.digest(),package_sha256=canon_sha(g.system_key()),host_identity_sha256=canon_sha(dataclasses.asdict(h)),boot_id_sha256=hashlib.sha256(g.boot_id.encode()).hexdigest(),installed_packages=len(g.packages),all_known_packages=len(g.all_packages),third_party_packages=len(g.third_party),dirty_marker_count=len(g.dirty_markers));return h,g
 def close(self,h,arm):
  t=self.now();need(self.live==h,'close identity mismatch');self.backend.close(h);self.live=None;self.event('closed',arm,seconds=self.now()-t)
 def restore(self,h,name,base,arm='warm'):
  need(self.saved and self.warm_baseline==base and self.live==h,'no admitted clean snapshot');self.host_exact(h);t=self.now();self.backend.snapshot_load(h,name);self.host_exact(h);g=self.observe_clean(h,base);self.event('restore_clean',arm,seconds=self.now()-t,bootstrap_sha256=g.digest(),host_identity_sha256=canon_sha(dataclasses.asdict(h)),snapshot_tag_sha256=hashlib.sha256(name.encode()).hexdigest(),dirty_marker_count=len(g.dirty_markers));return g
 def execute_case(self,h,fixture,clean,arm):
  # Reconfirm clean immediately before mutable app install; never count guessed state.
  t=self.now();self.observe_clean(h,clean);fixture.validate();nonce=self.nonce_factory();need(re.fullmatch('[a-f0-9]{32}',nonce) and nonce not in self.seen_nonces,'bad/reused synthetic nonce');self.seen_nonces.add(nonce)
  r=self.backend.run_case(h,fixture,nonce).validate(fixture,nonce);self.host_exact(h);dirty=self.backend.observe(h).validate();need(dirty.avd==h.avd and dirty.serial==h.serial and (dirty.boot_id,dirty.android_id,dirty.fingerprint)==(clean.boot_id,clean.android_id,clean.fingerprint),'dirty result guest changed');need(set(dirty.packages)==set(clean.packages)|{fixture.package} and set(dirty.all_packages)==set(clean.all_packages)|{fixture.package} and set(dirty.third_party)==set(clean.third_party)|{fixture.package} and dirty.dirty_markers==('avd-lab-'+nonce,),'unexpected package or dirty marker after fixture');self.host_exact(h)
  d={'case':fixture.case,'package':fixture.package,'apk_sha256':fixture.sha256,'clean_state_sha256':clean.digest(),'dirty_state_sha256':dirty.digest(),'host_identity_sha256':canon_sha(dataclasses.asdict(h)),'seconds':self.now()-t,'first_run_clean':True,'gles_pixel_probe':True,'renderer':r.renderer,'vendor':r.vendor,'version':r.version};self.results[arm].append(d);self.event('case_accepted',arm,case=fixture.case,seconds=d['seconds'])
 def cold(self):
  t=self.now()
  for f in self.fixtures[:self.n]:
   h,g=self.boot_clean('cold'+str(f.case),'cold');try_close=True
   try:self.execute_case(h,f,g,'cold')
   finally:
    if try_close:self.close(h,'cold')
  self.cold_total=self.now()-t
 def warm(self):
  t=self.now();h,g=self.boot_clean('warm','warm');self.warm_baseline=g
  try:
   # Snapshot exists only after a fresh process, exact clean baseline and no prior case.
   need(not self.saved and not self.results['warm'],'snapshot save after fixture forbidden');self.observe_clean(h,g);name='clean_'+self.nonce_factory();need(re.fullmatch('clean_[a-f0-9]{32}',name),'snapshot name invalid');start=self.now();self.backend.snapshot_save(h,name);self.host_exact(h);self.observe_clean(h,g);self.saved=True;self.event('saved_clean', 'warm',seconds=self.now()-start,bootstrap_sha256=g.digest(),host_identity_sha256=canon_sha(dataclasses.asdict(h)),snapshot_tag_sha256=hashlib.sha256(name.encode()).hexdigest(),before_any_fixture=True,dirty_marker_count=len(g.dirty_markers))
   for f in self.fixtures[:self.n]:
    clean=self.restore(h,name,g);self.execute_case(h,f,clean,'warm')
   self.restore(h,name,g);self.event('final_clean_verified','warm')
  finally:self.close(h,'warm')
  self.warm_total=self.now()-t
 def run(self,order='cold-first'):
  need(order in ('cold-first','warm-first'),'benchmark arm order invalid')
  try:
   for fn in ((self.cold,self.warm) if order=='cold-first' else (self.warm,self.cold)):fn()
   need(len(self.results['cold'])==len(self.results['warm'])==self.n and self.cold_total is not None and self.warm_total is not None and self.cold_total>0 and self.warm_total>0,'complete benchmark not accepted')
   need([a['apk_sha256'] for a in self.results['cold']]==[a['apk_sha256'] for a in self.results['warm']],'paired APK corpus changed')
   need(len([e for e in self.events if e['type']=='restore_clean'])==self.n+1 and len([e for e in self.events if e['type']=='final_clean_verified'])==1,'restore coverage incomplete')
   return self.report(order,None)
  except Exception as e:
   # Never retry a dirty snapshot or start a new process after uncertain cleanup.
   # The live backend owns shutdown/ephemeral cleanup if an arm failed before its finally.
   return self.report(order,type(e).__name__+': '+str(e)[:250])
 def report(self,order,error):
  m={'schema':'synthetic-avd-clean-queue-v1','scope':'synthetic Java GLES fixtures only; no native bridge/game parity','cases_requested':self.n,'order':order,'accepted_cases':{k:len(v) for k,v in self.results.items()},'results':self.results,'events':self.events,'cold_wall_seconds':self.cold_total,'warm_wall_seconds':self.warm_total,'error':error,'passed':error is None,'gold_credit':0,'raw_game_assets':0}
  if not error:
   m['measured_speedup']=self.cold_total/self.warm_total;m['measured_savings_fraction']=(self.cold_total-self.warm_total)/self.cold_total;m['measured_seconds_saved']=self.cold_total-self.warm_total
  else:m['measured_speedup']=m['measured_savings_fraction']=m['measured_seconds_saved']=None
  return m
