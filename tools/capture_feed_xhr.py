#!/usr/bin/env python3
"""Load tiktok.com/live in Lightpanda via CDP, capture all network request URLs.
Looking for the feed XHR the real web client fires."""
import json, time, sys
import websocket

ws = websocket.create_connection("ws://127.0.0.1:9222/", suppress_origin=True, timeout=30)
_id = 0
def send(method, params=None, session=None):
    global _id
    _id += 1
    msg = {"id": _id, "method": method, "params": params or {}}
    if session:
        msg["sessionId"] = session
    ws.send(json.dumps(msg))
    return _id

def recv_until(want_id, timeout=20):
    end = time.time() + timeout
    events = []
    while time.time() < end:
        ws.settimeout(max(1, end - time.time()))
        try:
            m = json.loads(ws.recv())
        except Exception:
            break
        if m.get("id") == want_id:
            return m, events
        events.append(m)
    return None, events

# create + attach target
i = send("Target.createTarget", {"url": "about:blank"})
r, _ = recv_until(i)
tid = r["result"]["targetId"]
i = send("Target.attachToTarget", {"targetId": tid, "flatten": True})
r, _ = recv_until(i)
sess = r["result"]["sessionId"]

send("Network.enable", {}, sess)
send("Page.enable", {}, sess)
i = send("Page.navigate", {"url": "https://www.tiktok.com/live?lang=en"}, sess)
recv_until(i)

# collect events for 18s
urls = []
end = time.time() + 18
while time.time() < end:
    ws.settimeout(max(1, end - time.time()))
    try:
        m = json.loads(ws.recv())
    except Exception:
        break
    if m.get("method") == "Network.requestWillBeSent":
        u = m["params"]["request"]["url"]
        urls.append(u)

print(f"total requests: {len(urls)}")
for u in urls:
    if any(u.split("?")[0].endswith(e) for e in (".js", ".css", ".png", ".jpg", ".svg", ".ico", ".woff2", ".webp")):
        continue
    if "tiktokcdn" in u:
        continue
    print(u[:500])
