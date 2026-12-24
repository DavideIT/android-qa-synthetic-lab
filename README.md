# Synthetic Android ARMv7 emulator QA

This standalone capability probe checks whether a standard public GitHub-hosted
x64 Linux runner can execute a source-built synthetic ARMv7-only Android JNI app
through the Android emulator native bridge. It does not install or inspect any
other Android app and is not an application compatibility claim.

Manual workflow dispatch only, standard `ubuntu-24.04`, 15-minute limit,
no repository token permissions, no secrets, no artifacts, cache, releases or
external data uploads. The isolated SDK installation requests only two pinned
official packages and checks the exact Android SDK license; it accepts no other
license. Unknown metadata, license prompts, archive checksums, absent KVM or
missing native bridge fail closed. The emulator and ADB execute in an isolated
loopback-only network namespace. The source-built fixture, ephemeral signing
key, local logs and synthetic screenshots are removed at the end of the run.

Only dispatch if you are authorized to accept the applicable official Android
SDK license. A successful run demonstrates only this exact synthetic JNI, UI
hierarchy and stable-screen probe. It provides no evidence about other apps.

Offline test suite (requires Python and Pillow):

```sh
(cd qa/arm32-capability && python3 -m unittest -v test-install test-accept-sdk-license test-verify-synthetic)
```

## Additional optional probes

- `Synthetic ARM64 app capability (x64 host)` builds an ELF64 AArch64-only JNI
  fixture. It explicitly requires an x86_64 guest, a real arm64-v8a native
  bridge ABI, primary APK ABI arm64-v8a, and a fresh exact ARM64 JNI token.
  This is **ARM64 app compatibility on a translated x64 guest**, not native Arm-host
  emulation. No fallback or dual-ABI package is permitted.
- `Synthetic two-task queue benchmark` compares the same two independent cold
  tasks at 1 worker (sequential) and 2 workers (parallel). Choose the same app ABI
  for both independent manual dispatches. Use job timestamps, per-task durations,
  and end-to-end wall time from the two runs; compare only if all four tasks pass.
  Cold work count is held constant, no cache/artifact storage and no warm reuse.
- `Synthetic GPU health comparison` optionally tests the same source GLES2 scene
  with `swiftshader` and `swangle` in separate x64-host ARM64-app jobs, only when
  each exact mode is advertised by the pinned emulator. It verifies source-defined
  triangle geometry, depth, four pixel blocks and stable real PNG ROI hashes.
  A missing mode or unsupported ARM64 bridge fails closed. This is a renderer
  health probe, not optical equivalence for any other app.
