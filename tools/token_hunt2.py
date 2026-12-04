import base64, hashlib, itertools, os, re, socket

TARGET = "100.111.108.4:8899"
BASE = list("nejJBGn9KlEEDs-ocqHrwsD4")
AMBIG = {5: ["G", "6"], 9: ["l", "L", "1", "I"], 16: ["c", "q", "g"], 17: ["q", "c", "g"], 21: ["s", "S"]}

hp = (os.environ.get("HTTPS_PROXY") or "").split("://", 1)[-1]
creds, _, hostport = hp.rpartition("@")
thost = hostport.split(":", 1)[0]

def b64(s): return base64.b64encode(s.encode()).decode()

def read_line(s, timeout=30):
    s.settimeout(timeout); buf = b""
    while b"\r\n" not in buf:
        c = s.recv(4096)
        if not c: break
        buf += c
    return buf.split(b"\r\n", 1)[0].decode(errors="replace")

def try_token(tok):
    try:
        tun = socket.create_connection((thost, 3130), timeout=15)
        auth = f"Proxy-Authorization: Basic {b64(creds)}\r\n" if creds else ""
        tun.sendall(f"CONNECT {TARGET} HTTP/1.1\r\nHost: {TARGET}\r\n{auth}\r\n".encode())
        if " 200 " not in read_line(tun):
            tun.close(); return "hop1-fail"
        tun.sendall(f"CONNECT ipinfo.io:443 HTTP/1.1\r\nHost: ipinfo.io:443\r\nProxy-Authorization: Basic {b64('relay:' + tok)}\r\n\r\n".encode())
        line = read_line(tun)
        tun.close()
        return line
    except Exception as e:
        return f"err {type(e).__name__}"

positions = sorted(AMBIG)
tried = 0
for combo in itertools.product(*[AMBIG[p] for p in positions]):
    cand = BASE.copy()
    for p, ch in zip(positions, combo):
        cand[p] = ch
    tok = "".join(cand)
    tried += 1
    res = try_token(tok)
    if " 200 " in res:
        print(f"WINNER after {tried} tries | len {len(tok)} | sha256[:12] {hashlib.sha256(tok.encode()).hexdigest()[:12]}")
        path = os.path.expanduser("~/workspace/your_files/home-relay/home_proxy.py")
        src = open(path).read()
        src = re.sub(r"TOKEN\s*=\s*['\"][^'\"]*['\"]", f'TOKEN = "{tok}"', src, count=1)
        open(path, "w").write(src)
        print("local home_proxy.py token updated to winner")
        break
else:
    print(f"no winner in {tried} combos")
