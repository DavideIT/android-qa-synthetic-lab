#!/usr/bin/env bash
# Run only inside isolated loopback namespace, with unprivileged user.
set -euo pipefail
umask 077
tmp="${1:?}"; adb="${2:?}"; mode="${3:?}"; gpu="${4:?}"
case "$mode:$gpu" in swiftshader:0|swiftshader:1|swangle:1|angle:1) ;; *) exit 2;; esac
em="$tmp/sdk/emulator/emulator"
test "$(id -u)" != 0
test "$(awk -F: 'NR>2{gsub(/ /,"",$1);print $1}' /proc/net/dev)" = lo
test "$(wc -l </proc/net/route)" = 1
export ADB_SERVER_PORT=5037
name=synthetic_arm64_capability
avd="$tmp/avd/$name.avd"; mkdir -p "$avd"
printf 'avd.ini.encoding=UTF-8\npath=%s\ntarget=android-30\n' "$avd" > "$tmp/avd/$name.ini"
cat > "$avd/config.ini" <<'CONFIG'
AvdId=synthetic_arm64_capability
avd.ini.encoding=UTF-8
abi.type=x86_64
hw.cpu.arch=x86_64
hw.cpu.ncore=2
hw.ramSize=3072
hw.lcd.width=720
hw.lcd.height=1280
hw.lcd.density=320
hw.gpu.enabled=yes
hw.gpu.mode=GPU_MODE_PLACEHOLDER
disk.dataPartition.size=3G
image.sysdir.1=system-images/android-30/google_apis/x86_64/
tag.id=google_apis
tag.display=Google APIs
PlayStore.enabled=false
CONFIG
sed -i "s/GPU_MODE_PLACEHOLDER/$mode/" "$avd/config.ini"
"$adb" start-server >/dev/null 2>&1
start="$(date +%s)"
"$em" -avd "$name" -port 5556 -accel on -cores 2 -memory 3072 -no-window -gpu "$mode" -no-snapshot -wipe-data -no-boot-anim -no-audio -no-metrics > "$tmp/evidence/emulator.log" 2>&1 &
epid=$!
cleanup() { kill "$epid" 2>/dev/null || true; wait "$epid" 2>/dev/null || true; "$adb" kill-server >/dev/null 2>&1 || true; }
trap cleanup EXIT
A=("$adb" -s emulator-5556)
booted=0
while test "$(( $(date +%s)-start ))" -lt 180; do
 kill -0 "$epid" || { echo STOP_EMULATOR_EXIT; exit 2; }
 if test "$(timeout 3 "${A[@]}" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)" = 1; then booted=1; break; fi
 sleep 2
done
test "$booted" = 1 || { echo STOP_BOOT_TIMEOUT; exit 2; }
echo "boot_s=$(( $(date +%s)-start ))"
test "$("${A[@]}" shell getprop ro.build.version.sdk | tr -d '\r')" = 30
test "$("${A[@]}" shell getprop ro.product.cpu.abi | tr -d '\r')" = x86_64
abi64="$("${A[@]}" shell getprop ro.product.cpu.abilist64 | tr -d '\r')"
case ",$abi64," in *,arm64-v8a,*) ;; *) echo STOP_NO_ARMV8_ABI; exit 2;; esac
bridge="$("${A[@]}" shell getprop ro.dalvik.vm.native.bridge | tr -d '\r')"
test -n "$bridge" && test "$bridge" != 0 || { echo STOP_NO_NATIVE_BRIDGE; exit 2; }
echo "abilist64=$abi64 native_bridge_present=true"
test "$(awk -F: 'NR>2{gsub(/ /,"",$1);print $1}' /proc/net/dev)" = lo
# No original, candidate or other fixture. Synthetic app only.
pkg=org.synthetic.arm64probe
"${A[@]}" install "$tmp/probe/arm64-probe.apk"
"${A[@]}" shell dumpsys package "$pkg" | grep -Eq 'primaryCpuAbi=arm64-v8a([[:space:]]|$)'
"${A[@]}" shell am force-stop "$pkg"
"${A[@]}" logcat -c
timeout 30 "${A[@]}" shell am start -W -n "$pkg/.MainActivity"
# Bounded fresh PID and JNI token wait; activity startup and log flush are asynchronous.
pid=''; proved=0
for i in $(seq 1 15); do
 next_pid="$(timeout 3 "${A[@]}" shell pidof "$pkg" 2>/dev/null | tr -d '\r' || true)"
 if [[ "$next_pid" =~ ^[0-9]+$ ]]; then
  if [[ -n "$pid" && "$pid" != "$next_pid" ]]; then echo STOP_FIXTURE_PID_CHANGED; exit 2; fi
  pid="$next_pid"
  timeout 3 "${A[@]}" logcat -d --pid="$pid" -s SyntheticArm64Probe:I '*:S' > "$tmp/evidence/jni.log" || true
  if grep -Fq ARM64_JNI_FAIL "$tmp/evidence/jni.log"; then echo STOP_JNI_FAIL; exit 2; fi
  if grep -Fq 'ARM64_JNI_OK token=47513634' "$tmp/evidence/jni.log"; then proved=1; break; fi
 fi
 sleep 1
done
test "$proved" = 1 || { echo STOP_JNI_TOKEN_ABSENT; exit 2; }
"${A[@]}" shell dumpsys activity activities > "$tmp/evidence/activities.txt"
grep -Eq '(mResumedActivity|topResumedActivity).*org\.synthetic\.arm64probe/' "$tmp/evidence/activities.txt"
"${A[@]}" logcat -d --pid="$pid" -s SyntheticArm64Probe:I '*:S' > "$tmp/evidence/jni.log"
grep -Fq 'ARM64_JNI_OK token=47513634' "$tmp/evidence/jni.log"
! grep -Fq 'ARM64_JNI_FAIL' "$tmp/evidence/jni.log"
# Independently verify text in synthetic app hierarchy and two actual lossless screen frames.
"${A[@]}" shell uiautomator dump /data/local/tmp/synthetic_probe.xml >/dev/null
"${A[@]}" exec-out cat /data/local/tmp/synthetic_probe.xml > "$tmp/evidence/probe.xml"
"${A[@]}" shell rm /data/local/tmp/synthetic_probe.xml
"${A[@]}" exec-out screencap -p > "$tmp/evidence/A.png"
sleep 0.3
"${A[@]}" exec-out screencap -p > "$tmp/evidence/B.png"
test "$("${A[@]}" shell pidof "$pkg" | tr -d '\r')" = "$pid"
"${A[@]}" logcat -d -b crash > "$tmp/evidence/crash.txt"
! grep -Fq "$pkg" "$tmp/evidence/crash.txt"
python3 "$(dirname "$0")/verify-synthetic.py" "$tmp/evidence"
echo "ARM64_JNI_OK token=47513634; synthetic_only=true; application_credit=0"

if test "$gpu" = 1; then
  "${A[@]}" logcat -c
  timeout 30 "${A[@]}" shell am start -W -n "$pkg/.GpuHealthActivity"
  proved=0
  for i in $(seq 1 15); do
    test "$("${A[@]}" shell pidof "$pkg" | tr -d '\r')" = "$pid"
    timeout 3 "${A[@]}" logcat -d --pid="$pid" -s SyntheticGpuHealth:I '*:S' > "$tmp/evidence/gpu-health.log"
    ! grep -Fq GPU_HEALTH_FAIL "$tmp/evidence/gpu-health.log" || { echo STOP_GPU_HEALTH_FAILED; exit 2; }
    if grep -Fq 'GPU_HEALTH_OK samples=4 depth=true' "$tmp/evidence/gpu-health.log"; then proved=1; break; fi
    sleep 1
  done
  test "$proved" = 1 || { echo STOP_GPU_HEALTH_MARKER_ABSENT; exit 2; }
  "${A[@]}" shell dumpsys activity activities > "$tmp/evidence/gpu-activities.txt"
  grep -Eq '(mResumedActivity|topResumedActivity).*org\.synthetic\.arm64probe/.*GpuHealthActivity' "$tmp/evidence/gpu-activities.txt"
  sleep 1
  "${A[@]}" exec-out screencap -p > "$tmp/evidence/gpu-A.png"
  sleep 0.3
  "${A[@]}" exec-out screencap -p > "$tmp/evidence/gpu-B.png"
  python3 "$(dirname "$0")/verify-gpu.py" "$tmp/evidence" "$mode"
  echo "SYNTHETIC_GPU_HEALTH_PASS mode=$mode application_credit=0"
fi
