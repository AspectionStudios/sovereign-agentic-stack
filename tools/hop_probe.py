import base64, os, re, socket, sys
TARGET = sys.argv[1] if len(sys.argv) > 1 else "100.111.108.4:8899"
hp = (os.environ.get("HTTPS_PROXY") or "").split("://", 1)[-1]
creds, _, hostport = hp.rpartition("@")
thost = hostport.split(":", 1)[0]
def read_headers(s, timeout=60):
    s.settimeout(timeout); buf = b""
    while b"\r\n\r\n" not in buf:
        c = s.recv(4096)
        if not c: break
        buf += c
    return buf
def b64(s): return base64.b64encode(s.encode()).decode()
try:
    tun = socket.create_connection((thost, 3130), timeout=30)
    auth = f"Proxy-Authorization: Basic {b64(creds)}\r\n" if creds else ""
    tun.sendall(f"CONNECT {TARGET} HTTP/1.1\r\nHost: {TARGET}\r\n{auth}\r\n".encode())
    r = read_headers(tun)
    print("hop1 tunnel->target:", repr(r.split(b"\r\n", 1)[0].decode(errors="replace")))
    if b" 200 " not in r.split(b"\r\n", 1)[0]:
        sys.exit(0)
except Exception as e:
    print("hop1 FAILED:", type(e).__name__, e); sys.exit(0)
tok = re.search(r"TOKEN\s*=\s*['\"]([^'\"]+)['\"]", open(os.path.expanduser("~/workspace/your_files/home-relay/home_proxy.py")).read()).group(1)
try:
    tun.sendall(f"CONNECT ipinfo.io:443 HTTP/1.1\r\nHost: ipinfo.io:443\r\nProxy-Authorization: Basic {b64('relay:' + tok)}\r\n\r\n".encode())
    r = read_headers(tun)
    print("hop2 home_proxy->ipinfo:", repr(r.split(b"\r\n", 1)[0].decode(errors="replace")))
except Exception as e:
    print("hop2 FAILED:", type(e).__name__, e)
