#!/usr/bin/env python3
"""Build five synthetic APKs from one source, no game files, no device access.
Generate an ephemeral local signing key, remove all intermediate material. Hash exact
signed artifacts for same-job paired benchmark; signature itself is not reproducible across jobs.
"""
import argparse,hashlib,json,os,pathlib,re,secrets,subprocess,tempfile,zipfile,time
HERE=pathlib.Path(__file__).resolve().parent
class Fail(RuntimeError):pass
def need(ok,msg):
 if not ok:raise Fail(msg)
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(*args,env=None):
 p=subprocess.run([str(x) for x in args],capture_output=True,timeout=120,env=env);need(p.returncode==0,'synthetic build command failed: '+pathlib.Path(args[0]).name);return (p.stdout+p.stderr).decode(errors='replace')
def build(out,bt,jar,jdk):
 need(out.parent.is_dir() and not out.exists(),'fresh fixture output directory required');out.mkdir(mode=0o700);start=time.monotonic();src=HERE/'MainActivity.java';need(src.is_file() and jar.is_file(),'exact SDK/source required');rows=[]
 with tempfile.TemporaryDirectory(prefix='synthetic-build-',dir=out) as d:
  d=pathlib.Path(d);(d/'classes').mkdir();(d/'dex').mkdir();key=d/'fixture.p12';env=dict(os.environ);env['LAB_EPHEMERAL_PASS']=secrets.token_urlsafe(32)
  run(jdk/'javac','-source','8','-target','8','-bootclasspath',jar,'-d',d/'classes',src)
  classes=sorted((d/'classes').rglob('*.class'));need(len(classes)>=2,'compiled fixture classes missing');run(bt/'d8','--min-api','24','--lib',jar,'--output',d/'dex',*classes);dex=d/'dex/classes.dex';need(dex.is_file(),'DEX missing');dex_sha=sha(dex)
  run(jdk/'keytool','-genkeypair','-keystore',key,'-storetype','PKCS12','-storepass:env','LAB_EPHEMERAL_PASS','-keypass:env','LAB_EPHEMERAL_PASS','-alias','synthetic','-keyalg','RSA','-keysize','2048','-validity','3650','-dname','CN=AVD Synthetic Fixture',env=env)
  cert=None
  for i in range(1,6):
   pkg=f'org.example.avdlab.case{i}';m=d/f'case{i}.xml';u=d/f'case{i}-unsigned.apk';a=d/f'case{i}-aligned.apk';p=out/f'case{i}.apk'
   m.write_text(f'<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="{pkg}" android:versionCode="1" android:versionName="1.0"><uses-sdk android:minSdkVersion="24" android:targetSdkVersion="30"/><uses-feature android:glEsVersion="0x00020000" android:required="true"/><application android:label="Synthetic AVD Fixture {i}" android:debuggable="true" android:allowBackup="false" android:usesCleartextTraffic="false" android:hasCode="true"><activity android:name="org.example.avdlab.fixture.MainActivity" android:exported="true"/></application></manifest>')
   run(bt/'aapt2','link','-I',jar,'--manifest',m,'-o',u)
   with zipfile.ZipFile(u,'a',compression=zipfile.ZIP_STORED) as z:z.write(dex,'classes.dex')
   run(bt/'zipalign','4',u,a);run(bt/'apksigner','sign','--ks',key,'--ks-type','PKCS12','--ks-key-alias','synthetic','--ks-pass','env:LAB_EPHEMERAL_PASS','--v1-signing-enabled','false','--v2-signing-enabled','true','--v3-signing-enabled','true','--v4-signing-enabled','false','--out',p,a,env=env)
   sig=run(bt/'apksigner','verify','--verbose','--print-certs',p);mcert=re.search(r'Signer #1 certificate SHA-256 digest: ([a-f0-9]{64})',sig);need(mcert is not None and 'Verified using v2 scheme (APK Signature Scheme v2): true' in sig and 'Verified using v3 scheme (APK Signature Scheme v3): true' in sig,'fixture signature');got=mcert.group(1);cert=cert or got;need(got==cert,'fixture cert changed')
   badging=run(bt/'aapt','dump','badging',p);need(f"package: name='{pkg}' versionCode='1' versionName='1.0'" in badging and 'uses-permission:' not in badging and 'native-code:' not in badging,'fixture manifest identity or permissions');run(bt/'zipalign','-c','4',p)
   with zipfile.ZipFile(p) as z:need(z.testzip() is None and hashlib.sha256(z.read('classes.dex')).hexdigest()==dex_sha,'fixture DEX/CRC');need(not any(n.startswith('lib/') for n in z.namelist()),'fixture contains native libs')
   rows.append({'case':i,'package':pkg,'activity':'org.example.avdlab.fixture.MainActivity','apk':p.name,'sha256':sha(p),'bytes':p.stat().st_size,'dex_sha256':dex_sha,'cert_sha256':cert,'signature_v2_v3_verified':True,'no_permissions':True,'no_native_libraries':True})
  del env['LAB_EPHEMERAL_PASS']
 receipt={'schema':'synthetic-avd-fixtures-v1','source_sha256':sha(src),'fixtures':rows,'same_signed_bytes_per_benchmark_arm':True,'build_seconds':round(time.monotonic()-start,3),'keys_retained':False,'runtime_tested':False};(out/'fixtures.json').write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n');print(json.dumps({'fixtures':len(rows),'manifest_sha256':sha(out/'fixtures.json'),'build_seconds':receipt['build_seconds'],'runtime_tested':False}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',type=pathlib.Path,required=True);p.add_argument('--build-tools',type=pathlib.Path,required=True);p.add_argument('--android-jar',type=pathlib.Path,required=True);p.add_argument('--jdk-bin',type=pathlib.Path,required=True);a=p.parse_args();build(a.out.resolve(),a.build_tools.resolve(),a.android_jar.resolve(),a.jdk_bin.resolve())
