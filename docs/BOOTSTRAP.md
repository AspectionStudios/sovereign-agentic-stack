# BOOTSTRAP — restore the stack from instructions alone

Purpose: a fresh box (or a box that lost pieces in a swap) gets back to a
working TikTok stack by following this file top to bottom. No step may
depend on a human remembering anything. If a step fails, fix this file,
not just the box.

Verified working end-to-end: 2026-10-17 (Amkrah Amun live co-watch).
Re-verified piece by piece: 2026-11-30.

## 0. Base tools

- `ffmpeg` (8.1.2 known good)
- `python3` + `pip`
- `git`, `cmake`, a C/C++ compiler (for whisper.cpp)
- Zig 0.15.1

**Zig stdlib patch (required behind the sandbox egress proxy):**
`std/crypto/Certificate.zig` in Zig 0.15.1 maps UTCTime years as
`2000 + YY` unconditionally. RFC 5280 says YY ≥ 50 → 19YY. The egress CA
issues leaf certs with notBefore 1975, so unpatched Zig TLS verification
fails `CertificateNotYetValid` (reads it as 2075). Patch `parseTime` so
the year is `(if (bytes[0] >= '5') 1900 else 2000) + YY`. Re-apply after
any toolchain restore. Symptom if missing: every Zig HTTPS call fails
certificate validation through the proxy.

## 1. yt-dlp (stream resolution)

```
pip install --break-system-packages yt-dlp
```
(a venv works too; the flag is for system python). Version 2026.11.23
known good.

Used for: resolving a live's stream URL.

```
yt-dlp -g -f flv-hd "https://www.tiktok.com/@<user>/live"
```

- **FLV, not HLS.** The HLS URL returns 5XX from TikTok's CDN; the FLV
  format (`flv-hd`) records fine. This is settled, do not re-derive it.
- Empty result = user is not live (or yt-dlp is blocked).

Recorded videos do NOT go through yt-dlp: use `scripts/tiktok-video.sh`
(tikwm API). Photo/slideshow posts return an audio-only file from tikwm;
the slides are in the tikwm API response's `images` array.

## 2. whisper.cpp (hearing)

Do NOT use pip `openai-whisper` — its install failed repeatedly with a
phantom "No space left on device" while `df` showed ~7.4G free (cause
never found). Build whisper.cpp from source:

```
git clone https://github.com/ggml-org/whisper.cpp
cd whisper.cpp && git checkout v1.7.4
cmake -B build && cmake --build build -j
```

Models (into `whisper-cpp/models/`):
- `ggml-tiny.bin` — live chunks; rough but followable, speed matters.
- `ggml-small.en.bin` — quality passes on recorded audio.

Binary: `whisper-cpp/build/bin/whisper-cli`.

## 3. Live co-watch (the form factor)

This is what "watching a live" means here. Three parts run together,
in sync, while the live is live:

1. **Ears** — `scripts/live-transcribe.sh <user> [seconds]`, or manually:
   resolve the FLV URL (§1), record with ffmpeg in **25–45 second
   chunks**, extract 16kHz mono WAV, transcribe each chunk with the
   tiny model as it lands. Near-live, not after the fact.
2. **Eyes** — screenshots of the live page via the Chromium/CDP path
   (`zig/cdp-shot/`, gif-sheet's browser plumbing). The host's props,
   on-screen text, and layout come from here. Audio alone is not
   watching.
3. **Chat** — the live-chat reader (§4) streaming the room alongside.

A single long recording transcribed afterwards is a recording, not a
co-watch. Do not substitute it.

## 4. live-chat reader (`zig/live-chat/`)

Pure Zig, no dependencies. Build with Zig 0.15.1:

```
cd zig/live-chat && zig build -Doptimize=ReleaseSafe
# binary: zig-out/bin/live-chat
```

Usage:
- `live-chat <username>` — room lookup from the live page, then connects
  to `webcast-ws` and prints chat (WebcastChatMessage frames).
- `live-chat --history <room_id>` — signed fetch against the webcast API
  (X-Gorgon signatures from `xgorgon.zig`; signing is solved, TikTok
  accepts them, status 0).
- `live-chat --field-dump <room_id>` — raw frame field dump (research).

Known limits, settled 2026-10-18, do not re-derive:
- **Full chat history is UNSOLVED.** The history API exists — the TikTok
  APK contains `HistoryCommentRequest`/`HistoryCommentResponse`
  (room_id, cursor, count; messages, cursor, hasMore) and the app's
  pattern is `webcast_room_msg_fetch` → `history_comment_cursor` →
  `webcast_room_history_msg_fetch`, 10 per page. But the endpoint URL is
  constructed at runtime in the app; ~15 guessed paths 404 or return
  "url does not match", and `webcast/im/fetch/` — a real endpoint —
  returns status 0 with empty data. Static analysis is exhausted.
- **Residential proxy: COMING SOON.** The planned route to full chat
  history: query the mobile API as a phone, from a residential IP, once
  the endpoint is identified (remaining identification routes: live app
  traffic capture, or a backend that already found it).
- **Network assumption (rotted once, watch for it):** the reader
  connects directly. On 2026-11-30 its room lookup failed instantly and
  a direct websocket connect was refused (`ConnectionRefused`) while
  curl/yt-dlp through the egress proxy worked fine. If direct egress is
  refused on a future box, the reader needs its lookup and websocket
  tunneled through the proxy (CONNECT) — that is a code change, not a
  setting.

## 5. Proxies on this class of box

- Outbound goes through an egress proxy (`http://198.19.0.1:3128`, Basic
  auth from `$https_proxy`); it MITMs TLS with its own CA. curl and
  Python trust it from env vars.
- Chromium/Playwright cannot use it directly (auth handshake fails).
  Workaround: a local no-auth shim on `127.0.0.1:3129` that adds
  `Proxy-Authorization` and forwards CONNECT; launch Chromium with
  `--proxy-server=http://127.0.0.1:3129 --ignore-certificate-errors
  --no-sandbox`. (gif-sheet already does this; see its source.)

## 6. Smoke tests (run all after a restore)

1. `yt-dlp -g -f flv-hd` on any live `@user/live` URL prints an FLV URL.
2. `whisper-cli -m models/ggml-tiny.bin` on a 10s WAV prints text.
3. `scripts/tiktok-video.sh <video-url>` downloads an MP4 with a video
   stream (check: photo posts are the known audio-only exception, §1).
4. `live-chat <username>` on a live room prints chat lines within ~15s.
   If it fails at lookup/connect while test 1 passes, see §4's network
   note before debugging anything else.

If any smoke test fails on a fresh restore, the restore is not done and
the failure belongs in this file.
