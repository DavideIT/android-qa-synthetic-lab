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
