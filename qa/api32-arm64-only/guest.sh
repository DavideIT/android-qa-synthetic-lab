#!/usr/bin/env bash
# One fresh generic API32 ARM64-only KVM AVD. No game payload, no snapshot.
set -euo pipefail
umask 077
tmp="${1:?}";adb="${2:?}";em="$tmp/sdk/emulator/emulator"
test "$(id -u)" != 0
test "$(awk -F: 'NR>2{gsub(/ /,"",$1);print $1}' /proc/net/dev)" = lo
test "$(wc -l </proc/net/route)" = 1
export ADB_SERVER_PORT=5037
name=synthetic_api32_arm64_only
avd="$tmp/avd/$name.avd";test ! -e "$avd";mkdir -p "$avd"
printf 'avd.ini.encoding=UTF-8\npath=%s\ntarget=android-32\n' "$avd" > "$tmp/avd/$name.ini"
cat > "$avd/config.ini" <<'CONFIG'
AvdId=synthetic_api32_arm64_only
avd.ini.encoding=UTF-8
abi.type=x86_64
hw.cpu.arch=x86_64
hw.cpu.ncore=2
hw.ramSize=3072
hw.lcd.width=720
hw.lcd.height=1280
hw.lcd.density=320
hw.gpu.enabled=yes
hw.gpu.mode=swiftshader
disk.dataPartition.size=3G
image.sysdir.1=system-images/android-32/google_apis/x86_64/
tag.id=google_apis
tag.display=Google APIs
PlayStore.enabled=false
CONFIG
"$adb" start-server >/dev/null 2>&1
test "$("$adb" devices | awk 'NR>1 && NF{n++}END{print n+0}')" = 0
start="$(date +%s)"
"$em" -avd "$name" -port 5556 -accel on -cores 2 -memory 3072 -no-window -gpu swiftshader -no-snapshot -wipe-data -no-boot-anim -no-audio -no-metrics > "$tmp/evidence/emulator.log" 2>&1 &
epid=$!
ticks="$(sed 's/.*) //' "/proc/$epid/stat" | awk '{print $20}')"
cleanup() {
  local prior=$? rc=0;trap - EXIT
  if kill -0 "$epid" 2>/dev/null;then
    if [[ "$(sed 's/.*) //' "/proc/$epid/stat" | awk '{print $20}')" = "$ticks" ]];then
      kill "$epid" 2>/dev/null || rc=2
      for _ in $(seq 1 15);do kill -0 "$epid" 2>/dev/null || break;sleep 1;done
      if kill -0 "$epid" 2>/dev/null;then
        [[ "$(sed 's/.*) //' "/proc/$epid/stat" | awk '{print $20}')" = "$ticks" ]] && kill -KILL "$epid" 2>/dev/null || rc=2
      fi
    else rc=2;fi
  fi
  if [[ "$rc" = 0 ]];then wait "$epid" 2>/dev/null || true;fi
  "$adb" kill-server >/dev/null 2>&1 || rc=2
  ((rc==0)) || exit "$rc";echo SYNTHETIC_API32_HOST_CLEANUP_CONFIRMED;exit "$prior"
}
trap cleanup EXIT;trap 'exit 130' INT TERM HUP
A=("$adb" -s emulator-5556)
booted=0
while test "$(( $(date +%s)-start ))" -lt 180;do
 kill -0 "$epid" || { echo STOP_EMULATOR_EXIT;exit 2; }
 if test "$(timeout 3 "${A[@]}" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)" = 1;then booted=1;break;fi
 sleep 2
done
test "$booted" = 1 || { echo STOP_BOOT_TIMEOUT;exit 2; }
echo "boot_s=$(( $(date +%s)-start ))"
# Actual boot binary identity matches installed archive; no separate -version launcher path.
grep -Eq 'Android emulator version 37\.3\.10(\.0)? \(build_id 16970787\)' "$tmp/evidence/emulator.log" || { echo STOP_RUNTIME_EMULATOR_BUILD_ID;exit 2; }
python3 "$(dirname "$0")/arm64_probe.py" "$tmp" "$adb"
