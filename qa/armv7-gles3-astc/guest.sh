#!/usr/bin/env bash
# Run only inside isolated loopback namespace, with unprivileged user.
set -euo pipefail
umask 077
tmp="${1:?}"; adb="${2:?}"; em="$tmp/sdk/emulator/emulator"
test "$(id -u)" != 0
test "$(awk -F: 'NR>2{gsub(/ /,"",$1);print $1}' /proc/net/dev)" = lo
test "$(wc -l </proc/net/route)" = 1
export ADB_SERVER_PORT=5037
name=synthetic_armv7_gles3_astc
avd="$tmp/avd/$name.avd"; mkdir -p "$avd"
printf 'avd.ini.encoding=UTF-8\npath=%s\ntarget=android-30\n' "$avd" > "$tmp/avd/$name.ini"
cat > "$avd/config.ini" <<'CONFIG'
AvdId=synthetic_armv7_gles3_astc
avd.ini.encoding=UTF-8
abi.type=x86_64
hw.cpu.arch=x86_64
hw.cpu.ncore=2
hw.ramSize=3072
hw.lcd.width=720
hw.lcd.height=1280
hw.lcd.density=300
hw.gpu.enabled=yes
hw.gpu.mode=swiftshader
disk.dataPartition.size=3G
image.sysdir.1=system-images/android-30/google_apis/x86_64/
tag.id=google_apis
tag.display=Google APIs
PlayStore.enabled=false
CONFIG
"$adb" start-server >/dev/null 2>&1
start="$(date +%s)"
"$em" -avd "$name" -port 5556 -accel on -cores 2 -memory 3072 -no-window -gpu swiftshader -feature -Vulkan -no-snapshot -wipe-data -no-boot-anim -no-audio -no-metrics > "$tmp/evidence/emulator.log" 2>&1 &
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
abi32="$("${A[@]}" shell getprop ro.product.cpu.abilist32 | tr -d '\r')"
case ",$abi32," in *,armeabi-v7a,*) ;; *) echo STOP_NO_ARMV7_ABI; exit 2;; esac
bridge="$("${A[@]}" shell getprop ro.dalvik.vm.native.bridge | tr -d '\r')"
test -n "$bridge" && test "$bridge" != 0 || { echo STOP_NO_NATIVE_BRIDGE; exit 2; }

python3 "$(dirname "$0")/probe.py" "$tmp" "$adb"
