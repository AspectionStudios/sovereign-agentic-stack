#!/usr/bin/env python3
"""Probe TikTok live FEED endpoints with guest device identity + X-Gorgon.
Goal: find a feed request TikTok answers with live room data, no login.
Success = body has room/author data, not 'Url does not match', not empty data.
"""
import sys, urllib.request, json, random
sys.path.insert(0, '/home/hatch/workspace/tiktoklive/signatures')
from xgorgon_clean import getxg

random.seed()
DEV_ID = str(random.randint(7000000000000000000, 7999999999999999999))
IID = str(random.randint(7000000000000000000, 7999999999999999999))

COMMON_APP = (f"aid=1233&app_name=musical_ly&device_platform=android"
              f"&device_id={DEV_ID}&iid={IID}&version_code=340303"
              f"&version_name=34.3.3&os_version=14&device_type=Pixel%208"
              f"&channel=googleplay&language=en&app_language=en")
COMMON_WEB = ("aid=1988&app_name=tiktok_web&device_platform=web"
              "&browser_language=en-US&browser_platform=Win32&language=en")

CASES = []
hosts = ["webcast.tiktok.com",
         "api16-normal-c-useast1a.tiktokv.com",
         "api19-normal-c-useast1a.tiktokv.com"]
paths = ["/webcast/feed/", "/webcast/feed"]
for h in hosts:
    for p in paths:
        CASES.append((h, p, COMMON_APP + "&count=30"))
        CASES.append((h, p, COMMON_WEB + "&count=30"))
        CASES.append((h, p, "aid=1233&count=30"))

def probe(host, path, params):
    try:
        sig = getxg(params, "", "")
    except Exception as e:
        return f"SIGFAIL {e}"
    url = f"https://{host}{path}?{params}"
    req = urllib.request.Request(url, headers={
        "X-Gorgon": sig["X-Gorgon"], "X-Khronos": sig["X-Khronos"],
        "User-Agent": "com.zhiliaoapp.musically/340303 (Linux; U; Android 14; en; Pixel 8)",
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.read()[:600].decode('utf8', 'ignore')
    except Exception as e:
        body = ""
        try:
            body = e.read()[:300].decode('utf8', 'ignore')
        except Exception:
            pass
        return f"ERR {str(e)[:60]} :: {body}"

for h, p, params in CASES:
    body = probe(h, p, params)
    low = body.lower()
    interesting = body and "does not match" not in low and "doesn't match" not in low
    tag = "  <<<< INTERESTING" if interesting else ""
    print(f"{h}{p} [{params[:40]}...] -> {body[:180]!r}{tag}")
    print()
