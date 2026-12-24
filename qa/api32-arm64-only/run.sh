#!/usr/bin/env bash
# Public-safe synthetic-only capability; NO ORIGINAL/CANDIDATE/ASSETS/SECRETS.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
source="$here/../api32-dual-abi"
test "${GITHUB_ACTIONS:-}" = true
test "${GITHUB_EVENT_NAME:-}" = workflow_dispatch
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test "${RUNNER_ARCH:-}" = X64
test "${RUNNER_OS:-}" = Linux
test "$(uname -m)" = x86_64
python - <<'PY'
import os,json
assert json.load(open(os.environ['GITHUB_EVENT_PATH']))['repository']['private'] is False
PY
test -c /dev/kvm || { echo "STOP_KVM_DEVICE_ABSENT"; exit 2; }
sdk="${ANDROID_HOME:?existing SDK required}"
ndk="$sdk/ndk/27.3.13750724"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*27\.3\.13750724$' "$ndk/source.properties"
bt="$sdk/build-tools/36.0.0"; jar="$sdk/platforms/android-36/android.jar"
test -x "$bt/d8"; test -f "$jar"; test -x "$sdk/platform-tools/adb"
free="$(df -B1 --output=avail "${RUNNER_TEMP:?}" | tail -1 | tr -d ' ')"
test "$free" -ge 12884901888 || { echo "STOP_INSUFFICIENT_EPHEMERAL_DISK"; exit 2; }
tmp="$(mktemp -d "$RUNNER_TEMP/synthetic-api32-arm64-only.XXXXXXXX")"
mkdir -p "$tmp/home" "$tmp/sdk" "$tmp/avd" "$tmp/evidence" "$tmp/sdk-install-tmp"
ln -s "$sdk/platform-tools" "$tmp/sdk/platform-tools"
# Only dedicated ephemeral runner KVM device. Preserve existing ACL, never chmod world.
getfacl -p /dev/kvm > "$tmp/kvm.acl"
acl_changed=0
cleanup() {
  local prior=$? rc=0;trap - EXIT
  if [ "$acl_changed" = 1 ]; then sudo setfacl --restore="$tmp/kvm.acl" >/dev/null 2>&1 || rc=2; fi
  rm -rf "$tmp" || rc=2
  ((rc==0)) || { echo STOP_EPHEMERAL_CLEANUP_UNCONFIRMED;exit "$rc"; }
  echo SYNTHETIC_API32_EPHEMERAL_CLEANUP_CONFIRMED
  exit "$prior"
}
trap cleanup EXIT
if test ! -r /dev/kvm || test ! -w /dev/kvm; then
 sudo setfacl -m "u:$(id -un):rw" /dev/kvm
 acl_changed=1
fi
python - <<'PY'
import fcntl,os
with open('/dev/kvm','rb+',buffering=0) as f:assert fcntl.ioctl(f,0xae00,0)==12
PY
# Reuse exact already validated SDK installer and ARM64/GLES source pins.
(cd "$source"; sha256sum --strict -c <<'PINS'
accdf208068b5992dcd0c3f428d5784907f48461e244505416cfb5c3d6a36477  install-sdk-packages.py
daf1764501162a8c1a71584ea6cc2d66686d65f7ed0c1e1925a4d6b15e0295d9  accept-sdk-license.py
5083cb7bf1bb5738d34379d7748a44a85ff250b417e27edb89513e7816684ce9  fixture64/AndroidManifest.xml
5a6755ae77bb20bdf0c3b8e83caf6b87a18b6054c1958cc50393182830723e72  fixture64/build-probe.sh
9ed660533ab0ca58aa545920c23de678bfaf851bbb97f6d28ecf1dc72e2cb44c  fixture64/probe.c
a8342c4b6228e7eb17817f59b5a7bbdf44f9431f74ad3130e55c2dbcef4a7237  fixture64/src/org/synthetic/arm64probe/MainActivity.java
634788127ea55a91d623f5f117af7fcaedd8b9da357b4a8ba19cd421101fef14  fixture64/src/org/synthetic/arm64probe/GpuHealthActivity.java
c8b9c07d48e2408f94691973afaa04791b71c019206ce07ea0ce1b8b1014cffd  verify64.py
86933a666856fee5377a9a5315725df980eaeeae4a3cff53267923b850090ef3  verify_gpu.py
PINS
)
# Compile synthetic-only fixture before any network transfer.
phase() { printf '%s %s\n' "$1" "$2"; }
export SYNTHETIC_BUILD_TOOLS="$bt" SYNTHETIC_ANDROID_JAR="$jar" SYNTHETIC_NDK_HOME="$ndk"
start="$(date +%s)"
bash "$source/fixture64/build-probe.sh" "$tmp/probe64"
# QA signing keys are never needed in the guest.
rm "$tmp/probe64/probe-qa.p12"
phase fixture_build_s "$(( $(date +%s) - start ))"
# Explicitly authorized package-specific official SDK manager; only these two exact
# packages, exact scoped license text, actual manager-written acceptance, and
# archive bytes retained and verified before any emulator guest execution.
manager="$sdk/cmdline-tools/latest/bin/sdkmanager"
test -x "$manager"
start="$(date +%s)"
python3 "$source/install-sdk-packages.py" "$manager" "$tmp/sdk" "$tmp/sdk-install-tmp"
phase sdk_install_s "$(( $(date +%s) - start ))"
em="$tmp/sdk/emulator/emulator"
"$em" -accel-check > "$tmp/evidence/accel.txt" 2>&1
grep -Fxq 'KVM (version 12) is installed and usable.' "$tmp/evidence/accel.txt"
cat "$tmp/evidence/accel.txt"
"$em" -help-gpu > "$tmp/evidence/gpu.txt" 2>&1
grep -Eq '^[[:space:]]*swiftshader[[:space:]]+->' "$tmp/evidence/gpu.txt" || { echo "STOP_GPU_MODE_UNSUPPORTED"; exit 2; }
# Run emulator and normal ADB authentication in a new network namespace, loopback only.
# No private transfer or external listener. Drop to standard runner user.
sudo unshare --net -- bash -c 'set -euo pipefail; ip link set lo up; actual="$(ip -o link show)"; [[ "$(printf "%s\n" "$actual" | wc -l)" = 1 && "$actual" =~ ^[0-9]+:[[:space:]]lo:[[:space:]] ]]; exec runuser -u "$1" -- env -i HOME="$2/home" ANDROID_HOME="$2/sdk" ANDROID_SDK_ROOT="$2/sdk" ANDROID_AVD_HOME="$2/avd" ANDROID_EMULATOR_HOME="$2/home" PATH=/usr/bin:/bin bash "$3" "$2" "$4"' _ "$(id -un)" "$tmp" "$here/guest.sh" "$sdk/platform-tools/adb"
echo "SYNTHETIC_API32_ARM64_ONLY_COMPLETED_NO_APPLICATION_CREDIT"
