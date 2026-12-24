#!/usr/bin/env bash
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
out="${1:?}"; mkdir -p "$out/classes" "$out/dex"
bt="${SYNTHETIC_BUILD_TOOLS:?}"; jar="${SYNTHETIC_ANDROID_JAR:?}"
javac -source 8 -target 8 -bootclasspath "$jar" -d "$out/classes" "$here"/src/org/synthetic/inputclock/*.java
"$bt/d8" --min-api 30 --lib "$jar" --output "$out/dex" "$out"/classes/org/synthetic/inputclock/*.class
"$bt/aapt" package -f -M "$here/AndroidManifest.xml" -I "$jar" -F "$out/unsigned.apk"
(cd "$out/dex" && zip -q -0 ../unsigned.apk classes.dex)
"$bt/zipalign" -f 4 "$out/unsigned.apk" "$out/aligned.apk"
export PROBE_PASSWORD="$(openssl rand -hex 24)"
keytool -genkeypair -keystore "$out/probe.p12" -storetype PKCS12 -storepass:env PROBE_PASSWORD -keypass:env PROBE_PASSWORD -alias probe -keyalg RSA -keysize 2048 -validity 365 -dname 'CN=Synthetic Input Clock' >/dev/null 2>&1
"$bt/apksigner" sign --ks "$out/probe.p12" --ks-key-alias probe --ks-pass env:PROBE_PASSWORD --key-pass env:PROBE_PASSWORD --out "$out/probe.apk" "$out/aligned.apk"
unset PROBE_PASSWORD; rm "$out/probe.p12"
"$bt/apksigner" verify "$out/probe.apk"
"$bt/aapt" dump permissions "$out/probe.apk" | grep -q '^package: org.synthetic.inputclock$'
if "$bt/aapt" dump permissions "$out/probe.apk" | grep -q INTERNET; then exit 2; fi
