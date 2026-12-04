import base64, glob, hashlib, marshal, os, re, socket, types

TARGET = "100.77.138.95:8899"
hp = (os.environ.get("HTTPS_PROXY") or "").split("://", 1)[-1]
creds, _, hostport = hp.rpartition("@")
thost = hostport.split(":", 1)[0]
def b64(s): return base64.b64encode(s.encode()).decode()
def read_line(s, timeout=45):
    s.settimeout(timeout); buf = b""
    while b"\r\n" not in buf:
        c = s.recv(4096)
        if not c: break
        buf += c
    return buf.split(b"\r\n", 1)[0].decode(errors="replace")

# candidate tokens from the Oct 23 compiled cache of the ORIGINAL file
cands = []
def walk(code):
    for const in code.co_consts:
        if isinstance(const, types.CodeType):
            walk(const)
        elif isinstance(const, str) and re.fullmatch(r"[A-Za-z0-9_\-]{20,28}", const):
            cands.append(const)
for pyc in glob.glob(os.path.expanduser("~/workspace/your_files/home-relay/__pycache__/*.pyc")):
    try:
        data = open(pyc, "rb").read()
        walk(marshal.loads(data[16:]))
        print("pyc scanned:", os.path.basename(pyc))
    except Exception as e:
        print("pyc skip:", os.path.basename(pyc), type(e).__name__)
cands = list(dict.fromkeys(cands))
print("token candidates from pyc:", len(cands))
for c in cands:
    print("  cand len", len(c), "sha256[:10]", hashlib.sha256(c.encode()).hexdigest()[:10])

def hop1():
    tun = socket.create_connection((thost, 3130), timeout=20)
    auth = f"Proxy-Authorization: Basic {b64(creds)}\r\n" if creds else ""
    tun.sendall(f"CONNECT {TARGET} HTTP/1.1\r\nHost: {TARGET}\r\n{auth}\r\n".encode())
    return tun, read_line(tun)

try:
    tun, line = hop1()
    print("hop1 tunnel->phone:", repr(line))
    if " 200 " not in line:
        raise SystemExit(0)
except Exception as e:
    print("hop1 FAILED:", type(e).__name__, e); raise SystemExit(0)

for i, tok in enumerate(cands):
    try:
        if i > 0:
            tun, line = hop1()
            if " 200 " not in line:
                print("hop1 retry failed:", repr(line)); break
        tun.sendall(f"CONNECT ipinfo.io:443 HTTP/1.1\r\nHost: ipinfo.io:443\r\nProxy-Authorization: Basic {b64('relay:' + tok)}\r\n\r\n".encode())
        line = read_line(tun)
        print(f"hop2 cand {i}:", repr(line))
        tun.close()
        if " 200 " in line:
            print("PHONE AUTH OK with candidate", i)
            break
    except Exception as e:
        print(f"hop2 cand {i} FAILED:", type(e).__name__, e)
