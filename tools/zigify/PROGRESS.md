# Phone test bridge development progress

Purpose: a game-agnostic Android agent bridge for opening apps, reading visible accessibility controls, tapping, typing, pressing keys, and capturing screenshots on the owner's phone.

Completed verification (2026-11-15):
- Actions build #50 succeeded; it changed documentation only over build #49.
- The installed app reported versionCode 49 and accessibility bound.
- Pause/resume, abort, replacement, and repeat were exercised through the phone and completed as expected.
- A generic app launch succeeded. A screenshot command has not yet returned a result after the repository rename.

Current step: ship the canonical repository endpoint and parallel route changes, install that build on the phone, then verify a remote screenshot end-to-end and inspect the uploaded image. Keep GitHub polling active alongside ntfy; whichever route delivers first wins, with duplicate command IDs suppressed.

Findings: the installed app code and README still referenced the former repository slug. Result and screenshot uploads depend on that GitHub endpoint, so this is the first fix to validate. The current screenshot path uses Android's AccessibilityService screenshot API on Android 11+; MediaProjection remains an owner-consented path for recording and manual capture.

## zigify route (2026-12-01)

- Decision: add a third command route for fast updates, a Zig implementation of the Gotify shape embedded in the app and bound on the tailnet, instead of a public broker. GitHub polling and ntfy stay; first copy wins, ids deduped.
- Route survey (Jarvis): both push/poll routes enter at SteeringBase — poll() for GitHub, submit(command) for ntfy, both converging on the private handle() with its seen-id, sequence and expiry gates. submit() hardcodes channel "ntfy"; generalizing it is step 1 of the integration.
- Standalone core written and verified on the build host (health, token gate, JSON/id gate, _receivedMs stamp, queue handoff). See zigify/README.md.
- Jarvis's first bridge command (report, 2026-12-01 17:02 UTC via the GitHub route) took minutes to be picked up, which is the latency this route removes.

## zigify integration (2026-12-01)

- SteeringBase.submit generalized with a route name (ntfy default, zigify stamps its own channel).
- ZigifySettings + ZigifyBridge/ZigifyListener added, mirroring the ntfy pair; PollService syncs the listener with the remote service; the setup screen shows zigify state and port/token fields.
- zigify.zig now also builds as libzigify.so (JNI exports nativeStart/nativeNext/nativeStop/nativeState); a Gradle buildZigify task compiles it for aarch64-linux-android into jniLibs (the CI workflow file itself is untouched: the GitHub App lacks workflow permission, so the step lives in Gradle). Standalone exe mode and its tests unchanged.
- Next: install the new build over the old one, confirm the setup screen shows "zigify route: listening on 8734", then send a live command over the tailnet with the token from the setup screen.
