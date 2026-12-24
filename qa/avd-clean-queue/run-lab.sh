#!/usr/bin/env bash
# This entry runs only in an explicitly reviewed public synthetic CI job.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
[[ "${GITHUB_ACTIONS:-}" = true && "${GITHUB_EVENT_NAME:-}" = workflow_dispatch && "${RUNNER_ENVIRONMENT:-}" = github-hosted && "${RUNNER_ARCH:-}" = X64 && "${RUNNER_OS:-}" = Linux && "$(uname -m)" = x86_64 ]]
[[ "${1:-}" = 2 || "${1:-}" = 5 ]]
[[ "${2:-}" = cold-first || "${2:-}" = warm-first ]]
[[ "${3:-}" = reviewed-qualified-synthetic-lab ]]
python3 - <<'PY'
import json,os
assert json.load(open(os.environ['GITHUB_EVENT_PATH']))['repository']['private'] is False
PY
# Use only the independently qualified package-specific installer; no SDK substitution,
# blanket license acceptance, receipt fabrication or reuse of a private SDK.
base="${ANDROID_HOME:?existing SDK build tools required}"
bt="$base/build-tools/36.0.0"; jar="$base/platforms/android-36/android.jar"
jdk="${JAVA_HOME:?existing JDK required}/bin"; manager="$base/cmdline-tools/latest/bin/avdmanager"
sdkmanager="$base/cmdline-tools/latest/bin/sdkmanager"
installer="$here/../arm32-capability/install-sdk-packages.py"
license="$here/../arm32-capability/accept-sdk-license.py"
test -x "$base/platform-tools/adb" && test -x "$manager" && test -x "$sdkmanager"
test -x "$bt/aapt2" && test -x "$bt/d8" && test -f "$jar" && test -x "$jdk/javac"
printf '%s  %s\n' 567f560ef2c69076d78b38e0161a9be97ffac9f38a548854d633e6888eaa04e7 "$installer" 0e65001e6b1900a6a9409e5f8234493a42d46243d013a83cab734ee43bd278c5 "$license" | sha256sum --strict -c >/dev/null
test -c /dev/kvm || { echo STOP_KVM_ABSENT; exit 2; }
free="$(df -B1 --output=avail "${RUNNER_TEMP:?}" | tail -1 | tr -d ' ')"; test "$free" -ge 12884901888 || { echo STOP_EPHEMERAL_DISK; exit 2; }
tmp="$(mktemp -d "$RUNNER_TEMP/synthetic-avd-queue.XXXXXXXX")"; changed=0
cleanup() { local prior=$? rc=0; trap - EXIT; if [[ "$changed" = 1 ]]; then sudo setfacl --restore="$tmp/kvm.acl" >/dev/null 2>&1 || { echo STOP_KVM_ACL_RESTORE_UNCONFIRMED; rc=2; }; fi; rm -rf "$tmp" || { echo STOP_EPHEMERAL_CLEANUP_UNCONFIRMED; rc=2; }; (( rc == 0 )) || exit "$rc"; exit "$prior"; }
trap cleanup EXIT
sdk="$tmp/sdk"
mkdir -m 700 "$sdk" "$tmp/sdk-install-tmp"
ln -s "$base/platform-tools" "$sdk/platform-tools"
command -v getfacl >/dev/null; command -v setfacl >/dev/null; getfacl -p /dev/kvm > "$tmp/kvm.acl"
if ! test -r /dev/kvm || ! test -w /dev/kvm; then sudo setfacl -m "u:$(id -un):rw" /dev/kvm; changed=1; fi
python3 - <<'PY'
import fcntl
with open('/dev/kvm','rb+',buffering=0) as f:assert fcntl.ioctl(f,0xae00,0)==12
PY
python3 -m unittest discover -s "$here" -p 'test*.py'
start="$(date +%s)"
python3 "$here/fixture/build.py" --out "$tmp/fixtures" --build-tools "$bt" --android-jar "$jar" --jdk-bin "$jdk"
printf 'fixture_build_s %s\n' "$(( $(date +%s) - start ))"
# EXACT official SDK acquisition once for both arms. The existing pinned installer
# validates the package metadata, raw prompt, manager-written one license receipt,
# downloaded archive identities and installed revisions before accepting execution.
start="$(date +%s)"
python3 "$installer" "$sdkmanager" "$sdk" "$tmp/sdk-install-tmp"
printf 'sdk_install_s %s\n' "$(( $(date +%s) - start ))"

# Compare arms only with sufficient time remaining. The shared SDK setup and fixture build
# are outside the measured arm ratio, and neither is repeated per case.
now="$(date +%s)"; job_start="${LAB_JOB_START_EPOCH:?job setup start required}"; [[ "$job_start" =~ ^[0-9]+$ ]]
remaining=$((900 - now + job_start - 90)); (( remaining <= 720 )) || remaining=720
if [[ "$1" = 5 ]]; then (( remaining >= 600 )) || { echo STOP_INSUFFICIENT_FIVE_CASE_BUDGET; exit 2; }; else (( remaining >= 300 )) || { echo STOP_INSUFFICIENT_PILOT_BUDGET; exit 2; }; fi
# The existing mount namespace can expose a host-bound sysfs view after unshare
# --net. Query the actual kernel network namespace via netlink instead, and retain
# the unprivileged runner.py socket.if_nameindex() check as an independent gate.
echo LAB_NETWORK_NAMESPACE_START
sudo unshare --net -- bash -c 'set -euo pipefail; ip link set lo up || { echo STOP_NAMESPACE_LOOPBACK_SETUP >&2; exit 2; }; actual="$(ip -o link show)" || { echo STOP_NAMESPACE_NETLINK_QUERY >&2; exit 2; }; { [[ "$(printf "%s\n" "$actual" | wc -l)" = 1 ]] && [[ "$actual" =~ ^[0-9]+:[[:space:]]lo:[[:space:]] ]]; } || { echo STOP_NAMESPACE_INTERFACE_INVENTORY >&2; exit 2; }; echo LAB_NETWORK_NAMESPACE_NETLINK_LOOPBACK_ONLY; exec runuser -u "$1" -- env -i PATH=/usr/bin:/bin HOME="$2" JAVA_HOME="$3" GITHUB_ACTIONS=true RUNNER_ENVIRONMENT=github-hosted RUNNER_ARCH=X64 GITHUB_EVENT_PATH="$4" python3 "$5/runner.py" --sdk-root "$6" --avdmanager "$7" --fixtures "$2/fixtures" --work "$2/work" --cases "$8" --order "$9" --budget-seconds "${10}" --reviewed-qualified-synthetic-lab' _ "$(id -un)" "$tmp" "$JAVA_HOME" "$GITHUB_EVENT_PATH" "$here" "$sdk" "$manager" "$1" "$2" "$remaining"
