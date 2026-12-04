# zigify

A Gotify-shaped fast command route for the phone test bridge, implemented in
Zig. It exists because the GitHub route's effective latency is minutes in
practice (poll plus backoff), while a command pushed to the phone should land
in milliseconds.

## Shape

- A small HTTP listener (zigify.zig, std-only, hand-rolled HTTP/1.1) runs
  embedded in the app, bound on the tailnet interface. Tailscale/WireGuard is
  the transport security; the token header is the app-layer check.
- POST /command with header `x-zigify-token: <token>` and the bridge command
  JSON as the body. The body passes the same gate as every route: a JSON
  object with a string `id`.
- zigify stamps `_receivedMs` (epoch milliseconds) right after the opening
  brace, exactly as NtfyListener does before onCommand, and hands the command
  to the bridge.
- Results keep flowing back over the existing routes (GitHub files, ntfy
  push). zigify is inbound only.
- GET /health answers {"ok":true,"route":"zigify"}.

## Standalone core (this directory)

zigify.zig is the testable core. The handoff seam is an append-only ndjson
queue file:

    ZIGIFY_TOKEN=<token> ZIGIFY_PORT=8734 ZIGIFY_QUEUE=queue.ndjson ./zigify
    curl -X POST localhost:8734/command -H "x-zigify-token: <token>" -d '{"id":"t-001","op":"report"}'

Verified 2026-12-01 on the build host: health ok; valid command accepted and
queued with the stamp; wrong token rejected; non-JSON rejected; missing id
rejected.

Env: ZIGIFY_PORT (8734), ZIGIFY_TOKEN (required), ZIGIFY_QUEUE,
ZIGIFY_BIND (0.0.0.0; the app binds the tailnet address).

## APK integration (landed)

- The Gradle build cross-compiles libzigify.so from this source
  (aarch64-linux-android) into app/src/main/jniLibs via a buildZigify task
  that fetches Zig 0.15.1; the .so is ~10 KB.
- The JNI surface is four exports on ZigifyBridge: nativeStart(port, token),
  nativeNext() (blocking pop of the next stamped command, null on stop),
  nativeStop(), nativeState(). Only three JNI functions are used
  (NewStringUTF 167, GetStringUTFChars 169, ReleaseStringUTFChars 170;
  indices verified against jni.h). The queue file stays as the standalone
  test seam only.
- SteeringBase.submit(command, route) is generalized; ntfy keeps the default
  route name and zigify stamps channel "zigify" so results say how they
  arrived.
- ZigifySettings mirrors NtfySettings: enabled flag, port, token. The token
  is generated once at first read and stored in the bridge preferences (the
  one-time device binding; persists across upgrades, an uninstall wipes it).
- PollService syncs the listener with the remote service like ntfy, and the
  setup screen shows a zigify state line plus port/token fields next to the
  ntfy ones.

Duplicate command ids are already suppressed across routes and restarts, so
zigify races GitHub/ntfy safely: first copy wins.
