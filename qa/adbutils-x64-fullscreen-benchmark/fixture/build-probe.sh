#!/usr/bin/env bash
# Synthetic owned test APK only. No device or APK install.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
out="${1:?output directory required}"; mkdir -p "$out"; out="$(cd "$out" && pwd)"
bt="${SYNTHETIC_BUILD_TOOLS:?existing Android SDK build tools directory}"
androidjar="${SYNTHETIC_ANDROID_JAR:?existing android.jar}"
ndk="${SYNTHETIC_NDK_HOME:?existing official installed NDK}"
cc="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/armv7a-linux-androideabi21-clang"
test -x "$cc"; test -f "$androidjar"
mkdir -p "$out/classes" "$out/staging/lib/armeabi-v7a"
javac -source 8 -target 8 -bootclasspath "$androidjar" -d "$out/classes" "$here/src/org/synthetic/arm32probe/MainActivity.java"
"$bt/d8" --min-api 21 --lib "$androidjar" --output "$out/staging" "$out/classes/org/synthetic/arm32probe/MainActivity.class"
"$cc" -fPIC -shared -O2 -Wl,--no-undefined -Wl,-soname,libsyntheticarmprobe.so -o "$out/staging/lib/armeabi-v7a/libsyntheticarmprobe.so" "$here/probe.c"
readelf -h "$out/staging/lib/armeabi-v7a/libsyntheticarmprobe.so" > "$out/elf.txt"
grep -Eq 'Class:\s+ELF32' "$out/elf.txt"
grep -Eq 'Machine:\s+ARM' "$out/elf.txt"
"$bt/aapt" package -f -M "$here/AndroidManifest.xml" -I "$androidjar" -F "$out/unsigned.apk"
(cd "$out/staging"; zip -q -0 "$out/unsigned.apk" classes.dex lib/armeabi-v7a/libsyntheticarmprobe.so)
"$bt/zipalign" -f 4 "$out/unsigned.apk" "$out/aligned.apk"
export SYNTHETIC_PROBE_PASS="$(openssl rand -hex 24)"
keytool -genkeypair -keystore "$out/probe-qa.p12" -storetype PKCS12 -storepass:env SYNTHETIC_PROBE_PASS -keypass:env SYNTHETIC_PROBE_PASS -alias synthetic-probe -keyalg RSA -keysize 2048 -validity 3650 -dname 'CN=Synthetic ARM32 Probe' >/dev/null 2>&1
"$bt/apksigner" sign --ks "$out/probe-qa.p12" --ks-key-alias synthetic-probe --ks-pass env:SYNTHETIC_PROBE_PASS --key-pass env:SYNTHETIC_PROBE_PASS --out "$out/arm32-probe.apk" "$out/aligned.apk"
unset SYNTHETIC_PROBE_PASS
"$bt/apksigner" verify --verbose --print-certs "$out/arm32-probe.apk" > "$out/signature.txt"
"$bt/aapt" dump badging "$out/arm32-probe.apk" > "$out/badging.txt"
grep -Fx "native-code: 'armeabi-v7a'" "$out/badging.txt"
python3 - "$out/arm32-probe.apk" <<'PYAPK'
import sys, zipfile, struct
with zipfile.ZipFile(sys.argv[1]) as z:
    assert z.testzip() is None
    libs=[n for n in z.namelist() if n.startswith("lib/") and n.endswith(".so")]
    assert libs==["lib/armeabi-v7a/libsyntheticarmprobe.so"], libs
    b=z.read(libs[0]); assert len(b)>=52 and b[:6]==b"\x7fELF\x01\x01"
    assert struct.unpack_from("<HH",b,16)==(3,40), "not ARM32 shared ELF"
print("SYNTHETIC_ARM32_ELF_ONLY_PASS")
PYAPK
sha256sum "$out/arm32-probe.apk"
