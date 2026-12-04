#!/usr/bin/env python3
"""Round 2: webcast/feed/ exists (10011 params error). Find the param set it wants."""
import sys, urllib.request, http.cookiejar, random
sys.path.insert(0, '/home/hatch/workspace/tiktoklive/signatures')
from xgorgon_clean import getxg

# fetch the 3 cookies like the Zig client does
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
req = urllib.request.Request("https://www.tiktok.com/", headers={
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"})
opener.open(req, timeout=15)
cookies = "; ".join(f"{c.name}={c.value}" for c in cj)
print("COOKIES:", cookies[:120], "\n")

DEV_ID = str(random.randint(7000000000000000000, 7999999999999999999))
IID = str(random.randint(7000000000000000000, 7999999999999999999))

WEB_FULL = ("aid=1988&app_name=tiktok_web&app_language=en-US&browser_language=en-US"
            "&browser_name=Mozilla&browser_online=true&browser_platform=Win32"
            "&browser_version=5.0%20(Windows%20NT%2010.0%3B%20Win64%3B%20x64)%20AppleWebKit%2F537.36%20(KHTML%2C%20like%20Gecko)%20Chrome%2F120.0.0.0%20Safari%2F537.36"
            "&cookie_enabled=true&device_platform=web&screen_height=1080&screen_width=1920"
            "&tz_name=America%2FPhoenix&webcast_language=en&count=30")
APP_FULL = (f"aid=1233&app_name=musical_ly&device_platform=android&device_id={DEV_ID}&iid={IID}"
            "&version_code=340303&version_name=34.3.3&os_version=14&os_api=34&device_type=Pixel%208"
            "&channel=googleplay&language=en&app_language=en&resolution=1080*2400&dpi=420"
            "&carrier_region=US&region=US&tz_name=America%2FPhoenix&count=30")

CASES = [
    ("web-full, no cookies", WEB_FULL, ""),
    ("web-full + cookies", WEB_FULL, cookies),
    ("web-full + live_id=12", WEB_FULL + "&live_id=12", cookies),
    ("app-full, no cookies", APP_FULL, ""),
    ("app-full + live_id=12", APP_FULL + "&live_id=12", ""),
    ("minimal + cookies", "aid=1988&count=30", cookies),
]

for name, params, cookie in CASES:
    sig = getxg(params, "", cookie)
    url = f"https://webcast.tiktok.com/webcast/feed/?{params}"
    headers = {"X-Gorgon": sig["X-Gorgon"], "X-Khronos": sig["X-Khronos"],
               "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"}
    if cookie:
        headers["Cookie"] = cookie
    r = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            body = resp.read()[:500].decode('utf8', 'ignore')
    except Exception as e:
        try:
            body = "ERR " + e.read()[:400].decode('utf8', 'ignore')
        except Exception:
            body = f"ERR {str(e)[:80]}"
    print(f"[{name}] -> {body[:300]!r}\n")
