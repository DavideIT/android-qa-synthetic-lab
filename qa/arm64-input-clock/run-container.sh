#!/usr/bin/env bash
# Synthetic-only, standard ephemeral ARM64 hosted runner, official pinned reDroid image.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
test "${GITHUB_ACTIONS:-}" = true
test "${GITHUB_EVENT_NAME:-}" = workflow_dispatch
test "${RUNNER_ENVIRONMENT:-}" = github-hosted
test "${RUNNER_ARCH:-}" = ARM64
test "$(uname -m)" = aarch64
python3 - <<'PY'
import os,json
assert json.load(open(os.environ['GITHUB_EVENT_PATH']))['repository']['private'] is False
PY
command -v docker >/dev/null
# Load only vendor-supplied existing binder module, as upstream documents. No kernel changes, compilation, permissions or bypass fallback.
sudo modprobe binder_linux devices="binder,hwbinder,vndbinder" || { echo STOP_STANDARD_BINDER_MODULE_UNAVAILABLE; exit 2; }
test -d /sys/module/binder_linux || { echo STOP_BINDER_MODULE_ABSENT; exit 2; }
image='redroid/redroid@sha256:60b0810684be4578733a847be3314c50b70f73bc92405b5a627ebe9b633ebb5e'
tmp="$(mktemp -d "${RUNNER_TEMP:?}/synthetic-clock.XXXXXXXX")"
mkdir -p "$tmp/home"
export ADB_SERVER_PORT=5038 ANDROID_USER_HOME="$tmp/home" HOME="$tmp/home"
net="synthetic-clock-net-$$"; container="synthetic-clock-guest-$$"
cleanup(){
  local rc=$? container_absent=false network_absent=false
  adb disconnect >/dev/null 2>&1 || true; adb kill-server >/dev/null 2>&1 || true
  timeout 12 docker stop -t 8 "$container" >/dev/null 2>&1 || true
  docker rm -f "$container" >/dev/null 2>&1 || true
  docker network rm "$net" >/dev/null 2>&1 || true
  if ! docker inspect "$container" >/dev/null 2>&1; then container_absent=true; fi
  if ! docker network inspect "$net" >/dev/null 2>&1; then network_absent=true; fi
  rm -rf "$tmp"
  printf 'SYNTHETIC_FAILURE_OR_EXIT_CLEANUP container_absent=%s network_absent=%s prior_exit=%s\n' "$container_absent" "$network_absent" "$rc"
}
trap cleanup EXIT
# Only signed synthetic probe built from this exact workflow SHA by previous job.
python3 "$here/verify_payload.py" "$tmp/probe.apk"
# Official runner distribution ADB package only. No external keys, bootstrap scripts or SDK license.
if ! command -v adb >/dev/null; then timeout 90 sudo apt-get update -qq && timeout 90 sudo apt-get install -y --no-install-recommends adb; fi
timeout 240 docker pull --platform linux/arm64 "$image"
test "$(docker image inspect -f '{{.Architecture}}' "$image")" = arm64
docker network create --internal "$net" >/dev/null
test "$(docker network inspect -f '{{.Internal}}' "$net")" = true
# Upstream reDroid requires Docker privileged mode; only on disposable hosted public runner, no mounts, host networking, payload inputs or port publishing.
docker run -d --name "$container" --network "$net" --privileged --memory=7g "$image" androidboot.use_memfd=true androidboot.redroid_width=720 androidboot.redroid_height=1280 androidboot.redroid_dpi=300 androidboot.redroid_gpu_mode=guest >/dev/null
test -z "$(docker port "$container")"
# Before any synthetic fixture install, inspect only bounded state/properties/boot diagnostics.
# Preserve identical network isolation, GPU mode, image pin and boot deadline.
python3 "$here/boot_diag.py" "$container" || { echo STOP_CONTAINER_BOOT_DIAGNOSIS;exit 2; }
host="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$container")"
[[ "$host" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]
adb connect "$host:5555"
A=(adb -s "$host:5555")
test "$("${A[@]}" shell getprop ro.build.version.sdk | tr -d '\r')" = 30
test "$("${A[@]}" shell getprop ro.product.cpu.abi | tr -d '\r')" = arm64-v8a
test "$("${A[@]}" shell uname -m | tr -d '\r')" = aarch64
"${A[@]}" shell wm size | grep -F '720x1280'
# Fixed independent owned synthetic cases, reuse exact boot; no device reboot.
boot_id="$("${A[@]}" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r')"
[[ "$boot_id" =~ ^[0-9a-f-]{36}$ ]]
pkg=org.synthetic.inputclock
for case_id in 0 1 2 3; do
  test "$("${A[@]}" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r')" = "$boot_id"
  if "${A[@]}" shell pm path "$pkg" | grep -q '^package:'; then
    "${A[@]}" uninstall "$pkg" | grep -Fx Success
  fi
  ! "${A[@]}" shell pm path "$pkg" | grep -q '^package:'
  "${A[@]}" install "$tmp/probe.apk" | grep -Fx Success
  apk_path="$("${A[@]}" shell pm path "$pkg" | tr -d '\r' | sed -n 's/^package://p')"
  [[ "$apk_path" =~ ^/data/app/[A-Za-z0-9_~./=-]+/base.apk$ ]]
  test "$("${A[@]}" shell sha256sum "$apk_path" | cut -d' ' -f1)" = "$FIXTURE_SHA256"
  "${A[@]}" shell pm clear "$pkg" | grep -Fx Success
  "${A[@]}" logcat -c
  start_ns="$(date +%s%N)"
  # Collect owned relative receiver diagnostics even when instrumentation rejects the gesture.
  instrument_rc=0
  timeout 35 "${A[@]}" shell am instrument -w -e case_id "$case_id" "$pkg/.ProbeInstrumentation" | tee "$tmp/instrumentation-$case_id.txt" || instrument_rc=$?
  "${A[@]}" logcat -d -s SyntheticInputClock:I '*:S' > "$tmp/motion-$case_id.log"
  python3 "$here/verify.py" "$tmp/motion-$case_id.log" "$case_id"
  test "$instrument_rc" = 0
  grep -Fq 'SYNTHETIC_GESTURE_INJECTED' "$tmp/instrumentation-$case_id.txt"
  grep -Eq '^INSTRUMENTATION_CODE: -1[[:space:]]*$' "$tmp/instrumentation-$case_id.txt"
  end_ns="$(date +%s%N)"
  echo "SYNTHETIC_CASE_DONE case=$case_id elapsed_ms=$(( (end_ns-start_ns)/1000000 ))"
  "${A[@]}" shell am force-stop "$pkg"
  "${A[@]}" uninstall "$pkg" | grep -Fx Success
  ! "${A[@]}" shell pm path "$pkg" | grep -q '^package:'
  test "$("${A[@]}" shell cat /proc/sys/kernel/random/boot_id | tr -d '\r')" = "$boot_id"
done
echo SYNTHETIC_FOUR_CASES_ONE_BOOT_PASS
adb disconnect "$host:5555"
adb kill-server
timeout 15 docker stop -t 10 "$container" >/dev/null
docker rm "$container" >/dev/null
docker network rm "$net" >/dev/null
! docker inspect "$container" >/dev/null 2>&1
! docker network inspect "$net" >/dev/null 2>&1
echo SYNTHETIC_NATIVE_ARM64_ANDROID11_CONTAINER_MOTION_CLOCK_PASS_NO_PHYSICAL_CLOCK_OR_APP_CREDIT
