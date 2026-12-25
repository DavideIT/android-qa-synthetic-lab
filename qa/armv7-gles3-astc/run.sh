#!/usr/bin/env bash
# Public-safe synthetic-only capability; NO ORIGINAL/CANDIDATE/ASSETS/SECRETS.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
test "${GITHUB_ACTIONS:-}" = true
test "${GITHUB_EVENT_NAME:-}" = push
test "${GITHUB_REPOSITORY:-}" = DavideIT/android-qa-synthetic-lab
test "${GITHUB_REPOSITORY_ID:-}" = 1509988974
test "${GITHUB_ACTOR:-}" = DavideIT
test "${GITHUB_ACTOR_ID:-}" = 19571992
test "${GITHUB_TRIGGERING_ACTOR:-}" = DavideIT
test "${GITHUB_REF:-}" = 'refs/heads/qa/api30-armv7-gles3-astc-v2-once-20261225'
test "${GITHUB_RUN_ATTEMPT:-}" = 1
[[ "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ ]]

test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test "${RUNNER_ARCH:-}" = X64
test "${RUNNER_OS:-}" = Linux
test "$(uname -m)" = x86_64
python -I - <<'PY'
import os,json
e=json.load(open(os.environ['GITHUB_EVENT_PATH']))
r=e['repository'];sender=e['sender']
assert type(r['id']) is int and r['id']==1509988974 and r['full_name']=='DavideIT/android-qa-synthetic-lab' and r['private'] is False
assert sender['login']=='DavideIT' and type(sender['id']) is int and sender['id']==19571992
assert e['ref']==os.environ['GITHUB_REF'] and e['before']=='9daa571df6be35a2d39ea57ffeb6c3b83e6bb1a2' and e['after']==os.environ['GITHUB_SHA']
assert e['created'] is False and e['deleted'] is False and e['forced'] is False

PY
test -c /dev/kvm || { echo "STOP_KVM_DEVICE_ABSENT"; exit 2; }
sdk="${ANDROID_HOME:?existing SDK required}"
ndk="$sdk/ndk/27.3.13750724"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*27\.3\.13750724$' "$ndk/source.properties"
bt="$sdk/build-tools/36.0.0"; jar="$sdk/platforms/android-36/android.jar"
test -x "$bt/d8"; test -f "$jar"; test -x "$sdk/platform-tools/adb"
free="$(df -B1 --output=avail "${RUNNER_TEMP:?}" | tail -1 | tr -d ' ')"
test "$free" -ge 12884901888 || { echo "STOP_INSUFFICIENT_EPHEMERAL_DISK"; exit 2; }
tmp="$(mktemp -d "$RUNNER_TEMP/synthetic-arm32-synthetic.XXXXXXXX")"
mkdir -p "$tmp/home" "$tmp/sdk" "$tmp/avd" "$tmp/evidence" "$tmp/sdk-install-tmp"
ln -s "$sdk/platform-tools" "$tmp/sdk/platform-tools"
# Only dedicated ephemeral runner KVM device. Preserve existing ACL, never chmod world.
getfacl -p /dev/kvm > "$tmp/kvm.acl"
acl_changed=0
cleanup() {
  if [ "$acl_changed" = 1 ]; then sudo setfacl --restore="$tmp/kvm.acl" >/dev/null 2>&1 || true; fi
  rm -rf "$tmp"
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
# Compile synthetic-only fixture before any network transfer.
phase() { printf '%s %s\n' "$1" "$2"; }
export SYNTHETIC_BUILD_TOOLS="$bt" SYNTHETIC_ANDROID_JAR="$jar" SYNTHETIC_NDK_HOME="$ndk"
start="$(date +%s)"
bash "$here/fixture/build-probe.sh" "$tmp/probe"
phase fixture_build_s "$(( $(date +%s) - start ))"
# Explicitly authorized package-specific official SDK manager; only these two exact
# packages, exact scoped license text, actual manager-written acceptance, and
# archive bytes retained and verified before any emulator guest execution.
manager="$sdk/cmdline-tools/latest/bin/sdkmanager"
test -x "$manager"
start="$(date +%s)"
python3 "$here/install-sdk-packages.py" "$manager" "$tmp/sdk" "$tmp/sdk-install-tmp"
phase sdk_install_s "$(( $(date +%s) - start ))"
em="$tmp/sdk/emulator/emulator"
"$em" -accel-check > "$tmp/evidence/accel.txt" 2>&1
grep -Eiq 'KVM.*(usable|installed)' "$tmp/evidence/accel.txt"
cat "$tmp/evidence/accel.txt"
"$em" -help-gpu > "$tmp/evidence/gpu.txt" 2>&1
grep -Eq '^[[:space:]]*swiftshader[[:space:]]+->' "$tmp/evidence/gpu.txt" || { echo "STOP_GPU_MODE_UNSUPPORTED"; exit 2; }
# Official supported feature-toggle help must be present in exact pinned emulator.
"$em" -help-feature > "$tmp/evidence/feature-help.txt" 2>&1
grep -Fq 'Force-enable or disable an emulator feature by name' "$tmp/evidence/feature-help.txt" || { echo STOP_FEATURE_TOGGLE_UNSUPPORTED; exit 2; }
# Guest independently verifies Android package-manager Vulkan absence; no inference from flag.
# Run emulator and normal ADB authentication in a new network namespace, loopback only.
# No private transfer or external listener. Drop to standard runner user.
sudo unshare --net -- bash -c 'ip link set lo up; exec runuser -u "$1" -- env -i HOME="$2/home" ANDROID_HOME="$2/sdk" ANDROID_SDK_ROOT="$2/sdk" ANDROID_AVD_HOME="$2/avd" ANDROID_EMULATOR_HOME="$2/home" PATH=/usr/bin:/bin bash "$3" "$2" "$4"' _ "$(id -un)" "$tmp" "$here/guest.sh" "$sdk/platform-tools/adb"
echo "SYNTHETIC_ARMV7_GLES3_ASTC_CAPABILITY_COMPLETED_NO_APPLICATION_CREDIT"
