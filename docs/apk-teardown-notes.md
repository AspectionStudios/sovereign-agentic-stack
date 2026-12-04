# TikTok 47.4.3 teardown — what this artifact is and isn't

Local artifact: `~/workspace/apk/` — `tiktok.apk` (154 MB), `apktool_out/` (1.8 GB),
`decompiled/` (228 MB), `classes.dex` / `classes2.dex`. Teardown date: Oct 18, 2026.

## Identity

- App: `com.zhiliaoapp.musically` — TikTok **47.4.3**, versionCode **2024704030**
- 22,985 files in the APK, 15 dex files (`smali_classes2`–`smali_classes15`)
- **Zero native libraries.** This is the base APK of a split install; the `.so` files
  ship in split APKs that were never captured.

## For the signing work: almost nothing here

The metasec package is present only as a stub — two files, both near-empty:

- `apktool_out/smali_classes5/com/bytedance/mobsec/metasec/ov/MS.smali`
- `apktool_out/smali_classes5/com/bytedance/mobsec/metasec/ov/MSB.smali`

Both are bare subclasses of obfuscated parents, no methods, no signatures.
30 other smali files mention metasec, but only as references — none of them
holds the implementation either. (32 files mention it in total, including the
two stubs.) Do not dig here for the signing core
(X-Gorgon / X-Argus / metasec): neither the Java implementation nor the native
layer is in this artifact. A future teardown needs the split APKs that carry
`lib/` to be worth anything for signing.

## For the live-chat reader: this is the useful part

The live client exists at the Java layer, decompiled to readable sources:

- `decompiled/sources/com/bytedance/android/livesdk/` (8.9 MB, 2,069 Java
  files) — chatroom, feed, anchor certification, boost card, envelope,
  game, battle, and more
- `decompiled/sources/com/bytedance/android/live/` (4.6 MB) and `live_settings/`

The Java-layer live client is the place to map how rooms, chat, and the
websocket path are wired before the native layer gets involved.

## Open investigation item

- `apktool_out/assets/builtin_network_config` is an obfuscated/encoded blob,
  not plaintext. Decoding it is a concrete task — it likely holds the endpoint
  configuration the app ships with.

## Bottom line

Pin this note so nobody re-digs: base APK only, no natives, metasec is a stub,
live SDK Java code is the one real asset in this teardown.
