#!/usr/bin/env bash
# Generic public synthetic capability only. No application, APK, credential, upload or private source.
set -euo pipefail
umask 077
here="$(cd "$(dirname "$0")" && pwd)"
python3 -I "$here/validate.py" event
test "$(uname -m)" = aarch64
[[ "$GITHUB_RUN_ID" =~ ^[0-9]{1,14}$ ]]
tmp="$(mktemp -d "$RUNNER_TEMP/synthetic-api34.XXXXXXXX")"
mkdir -p "$tmp/adb-home" "$tmp/docker" "$tmp/profile1" "$tmp/profile2"
export DOCKER_CONFIG="$tmp/docker"
image='redroid/redroid@sha256:a3e654caad74faed03cd5ead057a989e06f507778cda678e5d3b9772e0092f1c'
name="synthetic-api34-$GITHUB_RUN_ID"
owner="synthetic-api34-$GITHUB_RUN_ID"
fwd="S34F_$GITHUB_RUN_ID"; host="S34H_$GITHUB_RUN_ID"
serial='127.0.0.1:16555'
server_port=16556
cid=''; adb_started=0; created_fwd=0; created_host=0; jump_fwd=0; jump_host=0; ipv6f=0; ipv6i=0
stage='TOOLS'
stop(){ echo "STOP_$1" >&2; exit 2; }
# Both the transport listener and server are host-loopback only.
adb_exec(){ timeout 8 env -i HOME="$tmp/adb-home" PATH=/usr/bin:/bin "$adb" -P "$server_port" "$@"; }
cleanup(){
  rc=$?
  trap - EXIT INT TERM
  set +e
  safe=1
  if test -f "$tmp/container.cid"; then
    cid="$(cat "$tmp/container.cid")"
    if [[ "$cid" =~ ^[a-f0-9]{64}$ ]] &&
       test "$(docker inspect --format '{{.Id}}' "$name" 2>/dev/null)" = "$cid" &&
       test "$(docker inspect --format '{{index .Config.Labels "org.synthetic.owner"}}' "$cid" 2>/dev/null)" = "$owner"; then
      timeout 25 docker rm -f -v "$cid" >/dev/null 2>&1 || safe=0
    else
      safe=0
    fi
  fi
  # If ownership uncertain or ANY container remains, leave all deny rules intact.
  remaining="$(timeout 8 docker ps -aq 2>/dev/null)" || safe=0
  test -z "$remaining" || safe=0
  if test "$adb_started" = 1; then adb_exec kill-server >/dev/null 2>&1 || safe=0; fi
  if test "$safe" = 1; then
    if test "$ipv6i" = 1; then sudo ip6tables -D INPUT -i docker0 -m comment --comment "$owner" -j DROP || safe=0; fi
    if test "$ipv6f" = 1; then sudo ip6tables -D FORWARD -i docker0 -m comment --comment "$owner" -j DROP || safe=0; fi
    if test "$jump_host" = 1; then sudo iptables -D INPUT -i docker0 -j "$host" || safe=0; fi
    if test "$jump_fwd" = 1; then sudo iptables -D DOCKER-USER -i docker0 -j "$fwd" || safe=0; fi
    if test "$created_host" = 1; then sudo iptables -F "$host" && sudo iptables -X "$host" || safe=0; fi
    if test "$created_fwd" = 1; then sudo iptables -F "$fwd" && sudo iptables -X "$fwd" || safe=0; fi
  fi
  rm -rf -- "$tmp"
  if test "$safe" = 1; then
    echo SYNTHETIC_OWNED_CLEANUP_PASS
  else
    echo STOP_OWNED_CLEANUP_HOLD >&2
    rc=2
  fi
  if test "$rc" = 0; then echo SYNTHETIC_API34_NATIVE_BOOT_CAPABILITY_PASS_NO_APPLICATION_CREDIT; else echo "SYNTHETIC_FAILED_STAGE_$stage" >&2; fi
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# Only a dedicated empty hosted runner. Don't touch any unrelated Docker container/ADB server.
test -z "$(timeout 8 docker ps -aq)" || stop NONEMPTY_DOCKER
test -z "$(ss -H -ltn 'sport = :16555')" || stop ADB_PORT_BUSY
test -z "$(ss -H -ltn 'sport = :16556')" || stop SERVER_PORT_BUSY
# Existing sdk/tools may not be present on ARM64. Install only generic public adb.
if command -v adb >/dev/null; then adb="$(command -v adb)"
else
  sudo timeout 60 apt-get -qq update
  sudo timeout 60 apt-get -qq install -y --no-install-recommends adb
  adb="$(command -v adb)"
fi
test -x "$adb"
sudo modprobe binder_linux devices=binder,hwbinder,vndbinder
stage='IMAGE'
timeout 180 docker pull "$image" >/dev/null
test "$(docker image inspect --format '{{.Architecture}}' "$image")" = arm64
docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$image" | grep -Fxq "$image"
image_id="$(docker image inspect --format '{{.Id}}' "$image")"
[[ "$image_id" =~ ^sha256:[0-9a-f]{64}$ ]]
echo "GENERIC_IMAGE_ARM64_DIGEST_VERIFIED"
# Preserve the historical default-bridge topology while blocking guest new connections.
stage='NETWORK_GUARD'
network_id="$(docker network inspect --format '{{.Id}}' bridge)"
[[ "$network_id" =~ ^[0-9a-f]{64}$ ]]
test "$(docker network inspect --format '{{.EnableIPv6}}' bridge)" = false
test "$(docker network inspect --format '{{index .Options "com.docker.network.bridge.name"}}' bridge)" = docker0
test -d /sys/class/net/docker0
sudo iptables -C FORWARD -j DOCKER-USER
test "$(sudo iptables -S FORWARD | sed -n '/^-A /{p;q;}')" = '-A FORWARD -j DOCKER-USER'
if sudo iptables -S "$fwd" >/dev/null 2>&1 || sudo iptables -S "$host" >/dev/null 2>&1; then stop CHAIN_COLLISION; fi
sudo iptables -N "$fwd"; created_fwd=1
sudo iptables -A "$fwd" -m conntrack --ctstate ESTABLISHED -j RETURN
sudo iptables -A "$fwd" -j DROP
sudo iptables -I DOCKER-USER 1 -i docker0 -j "$fwd"; jump_fwd=1
sudo iptables -N "$host"; created_host=1
sudo iptables -A "$host" -m conntrack --ctstate ESTABLISHED -j RETURN
sudo iptables -A "$host" -j DROP
sudo iptables -I INPUT 1 -i docker0 -j "$host"; jump_host=1
sudo ip6tables -I FORWARD 1 -i docker0 -m comment --comment "$owner" -j DROP; ipv6f=1
sudo ip6tables -I INPUT 1 -i docker0 -m comment --comment "$owner" -j DROP; ipv6i=1
verify_network(){
  test "$(sudo iptables -S FORWARD | sed -n '/^-A /{p;q;}')" = '-A FORWARD -j DOCKER-USER'
  test "$(sudo iptables -S DOCKER-USER | sed -n '/^-A /{p;q;}')" = "-A DOCKER-USER -i docker0 -j $fwd"
  test "$(sudo iptables -S INPUT | sed -n '/^-A /{p;q;}')" = "-A INPUT -i docker0 -j $host"
  for c in "$fwd" "$host"; do
    sudo iptables -C "$c" -m conntrack --ctstate ESTABLISHED -j RETURN
    sudo iptables -C "$c" -j DROP
    test "$(sudo iptables -S "$c" | grep -c '^-A ')" = 2
  done
  sudo ip6tables -C FORWARD -i docker0 -m comment --comment "$owner" -j DROP
  sudo ip6tables -C INPUT -i docker0 -m comment --comment "$owner" -j DROP
  test "$(sudo ip6tables -S FORWARD | sed -n '/^-A /{p;q;}')" = "-A FORWARD -i docker0 -m comment --comment $owner -j DROP"
  test "$(sudo ip6tables -S INPUT | sed -n '/^-A /{p;q;}')" = "-A INPUT -i docker0 -m comment --comment $owner -j DROP"
}
verify_network
echo GENERIC_NETWORK_GUARD_VERIFIED
stage='CONTAINER'
# No volume mounts or secret/env passing; one exact container; no retry.
adb_exec start-server >/dev/null
adb_started=1
started="$SECONDS"
timeout 20 docker run -d --pull never --cidfile "$tmp/container.cid" --cgroupns=host --name "$name" --label "org.synthetic.owner=$owner" --privileged --dns 192.0.2.1 -p "$serial:5555" "$image" androidboot.redroid_gpu_mode=guest androidboot.redroid_width=720 androidboot.redroid_height=1280 androidboot.redroid_dpi=320 androidboot.use_memfd=true >/dev/null
cid="$(cat "$tmp/container.cid")"
[[ "$cid" =~ ^[0-9a-f]{64}$ ]]
test "$(docker inspect --format '{{.Id}}' "$name")" = "$cid"
test "$(docker inspect --format '{{.Image}}' "$cid")" = "$image_id"
test "$(docker inspect --format '{{index .Config.Labels "org.synthetic.owner"}}' "$cid")" = "$owner"
test "$(docker port "$cid" 5555/tcp)" = "$serial"
verify_docker(){
  timeout 8 docker inspect "$cid" >"$tmp/container.json"
  timeout 8 docker image inspect --format '{{json .Config.Env}}' "$image" >"$tmp/image-env.json"
  python3 -I "$here/validate.py" docker "$tmp" "$owner" "$cid" "$image_id" "$network_id"
}
verify_docker
verify_network
echo GENERIC_OWNED_CONTAINER_STARTED
stage='BOOT'
# Real elapsed deadline, per-call bounded by remaining time, never restart.
deadline="$((started+180))"
adb_boot(){
  left="$((deadline-SECONDS))"
  test "$left" -gt 0 || return 124
  if test "$left" -gt 5; then left=5; fi
  timeout "$left" env -i HOME="$tmp/adb-home" PATH=/usr/bin:/bin "$adb" -P "$server_port" "$@"
}
boot=0; adb_seen=0
while test "$SECONDS" -lt "$deadline"; do
  running="$(timeout 5 docker inspect --format '{{.State.Running}}' "$cid")" || stop CONTAINER_INSPECT
  if test "$running" != true; then
    code="$(timeout 5 docker inspect --format '{{.State.ExitCode}}' "$cid" 2>/dev/null || true)"
    if [[ "$code" =~ ^[0-9]{1,3}$ ]]; then echo "GENERIC_CONTAINER_EXIT_$code"; fi
    stop CONTAINER_STOPPED
  fi
  adb_boot connect "$serial" >/dev/null 2>&1 || true
  if test "$(adb_boot -s "$serial" get-state 2>/dev/null || true)" = device; then
    if test "$adb_seen" = 0; then echo GENERIC_ADB_CONNECTED; adb_seen=1; fi
    if test "$(adb_boot -s "$serial" shell getprop sys.boot_completed | tr -d '\r' || true)" = 1 &&
       adb_boot -s "$serial" shell cmd package path android | grep -q '^package:'; then boot=1; break; fi
  fi
  sleep 1
done
if test "$boot" != 1; then
  if test "$adb_seen" = 0; then stop ADB_TIMEOUT; else stop ANDROID_BOOT_TIMEOUT; fi
fi
echo "GENERIC_BOOT_COMPLETED_SECONDS_$((SECONDS-started))"
stage='READBACK'
capture(){
  local d="$1"
  verify_network
  verify_docker
  adb_exec -s "$serial" shell getprop sys.boot_completed >"$d/boot"
  adb_exec -s "$serial" shell cmd package path android >"$d/package"
  adb_exec -s "$serial" shell getprop ro.build.version.sdk >"$d/sdk"
  adb_exec -s "$serial" shell getprop ro.product.cpu.abi >"$d/abi"
  adb_exec -s "$serial" shell getprop ro.product.cpu.abilist64 >"$d/abi64"
  adb_exec -s "$serial" shell uname -m >"$d/machine"
  adb_exec -s "$serial" shell getprop ro.dalvik.vm.native.bridge >"$d/bridge"
  adb_exec -s "$serial" shell wm size >"$d/size"
  adb_exec -s "$serial" shell wm density >"$d/density"
  adb_exec -s "$serial" shell getprop ro.opengles.version >"$d/gles_prop"
  adb_exec -s "$serial" shell dumpsys SurfaceFlinger >"$d/surface"
  adb_exec -s "$serial" exec-out screencap -p >"$d/screen.png"
  python3 -I "$here/validate.py" profile "$d" >"$d/result.json"
  verify_network
  verify_docker
}
capture "$tmp/profile1"
sleep 2
capture "$tmp/profile2"
cmp -s "$tmp/profile1/result.json" "$tmp/profile2/result.json" || stop PROFILE_DRIFT
cat "$tmp/profile2/result.json"
echo GENERIC_NATIVE_API34_PROFILE_TWO_READBACKS_PASS
stage='CLEANUP'
