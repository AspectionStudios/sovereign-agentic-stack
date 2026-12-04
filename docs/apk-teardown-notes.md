# TikTok APK teardown — notes worth investigating

Status: **worth investigating** (noted 2026-12-03)
Artifact: base APK of a split install, torn down 2026-10-18 (local `~/workspace/apk/`).
Package `com.zhiliaoapp.musically`, TikTok **47.4.3**, versionCode **2024704030**.
22,985 files, 15 dexes.

## Findings

1. **Metasec Java bridge is present.** `smali_classes5/com/bytedance/mobsec/metasec`
   holds the Java layer of the signing SDK — the full API surface that calls into
   native: method signatures, what the app hands the signer and gets back. For the
   pure-Zig signing work, this is the map of the Java/native boundary.

2. **Live SDK at the Java layer.** `decompiled/sources/com/bytedance/android/livesdk`
   and `com/bytedance/android/live` — the live client's Java code: room and chat
   handling above the native layer. Relevant to the live-chat reader.

3. **`assets/builtin_network_config` is encoded, not plaintext.** The baked-in
   network config ships as an obfuscated blob. Decoding it is an open item; it
   likely holds the endpoint configuration the app ships with.

4. **Negative finding — the native layer is not in this artifact.** Zero `.so`
   files in the APK. The signing core ships in split APKs that were never pulled.
   Only the Java bridge is here; do not dig in this teardown for native signing.
