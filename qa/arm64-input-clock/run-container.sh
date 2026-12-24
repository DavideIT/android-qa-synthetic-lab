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
cleanup(){ adb disconnect >/dev/null 2>&1 || true; adb kill-server >/dev/null 2>&1 || true; docker rm -f "$container" >/dev/null 2>&1 || true; docker network rm "$net" >/dev/null 2>&1 || true; rm -rf "$tmp"; }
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
docker run -d --name "$container" --network "$net" --privileged --memory=7g "$image" androidboot.use_memfd=true androidboot.redroid_width=720 androidboot.redroid_height=1280 androidboot.redroid_dpi=320 androidboot.redroid_gpu_mode=guest >/dev/null
test -z "$(docker port "$container")"
booted=0
for i in $(seq 1 60); do
 if test "$(docker exec "$container" getprop sys.boot_completed 2>/dev/null || true)" = 1; then booted=1;break;fi
 sleep 2
done
test "$booted" = 1 || { echo STOP_CONTAINER_BOOT_TIMEOUT;exit 2; }
host="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$container")"
[[ "$host" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]
adb connect "$host:5555"
A=(adb -s "$host:5555")
test "$("${A[@]}" shell getprop ro.build.version.sdk | tr -d '\r')" = 30
test "$("${A[@]}" shell getprop ro.product.cpu.abi | tr -d '\r')" = arm64-v8a
test "$("${A[@]}" shell uname -m | tr -d '\r')" = aarch64
"${A[@]}" shell wm size | grep -F '720x1280'
"${A[@]}" install "$tmp/probe.apk"
"${A[@]}" logcat -c
timeout 35 "${A[@]}" shell am instrument -w org.synthetic.inputclock/.ProbeInstrumentation | tee "$tmp/instrumentation.txt"
grep -Fq 'SYNTHETIC_GESTURE_INJECTED' "$tmp/instrumentation.txt"
grep -Eq '^INSTRUMENTATION_CODE: -1[[:space:]]*$' "$tmp/instrumentation.txt"
"${A[@]}" logcat -d -s SyntheticInputClock:I '*:S' > "$tmp/motion.log"
python3 "$here/verify.py" "$tmp/motion.log"
"${A[@]}" shell am force-stop org.synthetic.inputclock
adb disconnect "$host:5555"
adb kill-server
timeout 15 docker stop -t 10 "$container" >/dev/null
docker rm "$container" >/dev/null
docker network rm "$net" >/dev/null
! docker inspect "$container" >/dev/null 2>&1
! docker network inspect "$net" >/dev/null 2>&1
echo SYNTHETIC_NATIVE_ARM64_ANDROID11_CONTAINER_MOTION_CLOCK_PASS_NO_PHYSICAL_CLOCK_OR_APP_CREDIT
