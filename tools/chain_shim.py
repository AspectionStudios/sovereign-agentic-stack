#!/usr/bin/env python3
"""Chain shim: local CONNECT proxy -> Tailscale tunnel proxy -> phone home_proxy -> internet.

Listens on 127.0.0.1:8898. For each CONNECT host:port:
  1. CONNECT via the runtime tunnel proxy (env HTTPS_PROXY host, port forced to 3130)
     to the phone's home_proxy at 100.77.138.95:8899.
  2. Send CONNECT host:port + Proxy-Authorization (token parsed at runtime from
     home_proxy.py, never written here) to home_proxy.
  3. Relay bytes both ways.

The auth token is read from ~/workspace/your_files/home-relay/home_proxy.py at
startup; it is never printed or logged.
"""

import base64
import os
import re
import socket
import socketserver
import threading

PHONE = "100.111.108.4:8899"
LISTEN = ("127.0.0.1", 8898)
TOKEN_RE = re.compile(r"TOKEN\s*=\s*['\"]([^'\"]+)['\"]")


def load_token():
    path = os.path.expanduser("~/workspace/your_files/home-relay/home_proxy.py")
    with open(path) as f:
        m = TOKEN_RE.search(f.read())
    if not m:
        raise SystemExit("token not found in home_proxy.py")
    return m.group(1)


TOKEN = load_token()


def tunnel_target():
    hp = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy") or ""
    hp = hp.split("://", 1)[-1]
    creds, _, hostport = hp.rpartition("@")
    host = hostport.split(":", 1)[0]
    return host, 3130, creds


def read_headers(sock, timeout=30):
    sock.settimeout(timeout)
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = sock.recv(4096)
        if not chunk:
            break
        buf += chunk
    return buf


def pump(src, dst):
    try:
        while True:
            data = src.recv(65536)
            if not data:
                break
            dst.sendall(data)
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(60)
        try:
            buf = read_headers(self.request, timeout=15)
            line = buf.split(b"\r\n", 1)[0].decode("iso-8859-1")
            parts = line.split(" ")
            if len(parts) < 2 or parts[0].upper() != "CONNECT":
                self.request.sendall(b"HTTP/1.1 405 Method Not Allowed\r\n\r\n")
                return
            target = parts[1]

            thost, tport, creds = tunnel_target()
            tun = socket.create_connection((thost, tport), timeout=30)
            auth = ""
            if creds:
                auth = "Proxy-Authorization: Basic " + base64.b64encode(
                    creds.encode()
                ).decode() + "\r\n"
            tun.sendall(
                f"CONNECT {PHONE} HTTP/1.1\r\nHost: {PHONE}\r\n{auth}\r\n".encode()
            )
            resp = read_headers(tun, timeout=30)
            if b" 200 " not in resp.split(b"\r\n", 1)[0]:
                self.request.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
                tun.close()
                return

            home_auth = base64.b64encode(("relay:" + TOKEN).encode()).decode()
            tun.sendall(
                f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n"
                f"Proxy-Authorization: Basic {home_auth}\r\n\r\n".encode()
            )
            resp = read_headers(tun, timeout=30)
            if b" 200 " not in resp.split(b"\r\n", 1)[0]:
                self.request.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
                tun.close()
                return

            self.request.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            t = threading.Thread(target=pump, args=(tun, self.request), daemon=True)
            t.start()
            try:
                while True:
                    data = self.request.recv(65536)
                    if not data:
                        break
                    tun.sendall(data)
            except OSError:
                pass
            finally:
                try:
                    tun.shutdown(socket.SHUT_WR)
                except OSError:
                    pass
                t.join(timeout=5)
                tun.close()
        except OSError:
            return


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    with Server(LISTEN, Handler) as srv:
        print(f"chain shim listening on {LISTEN[0]}:{LISTEN[1]} -> phone {PHONE}")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\nstopped")
