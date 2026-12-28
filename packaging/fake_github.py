"""작은 설치 파일의 검사가 쓰는 가짜 GitHub(윈도우 check_small.py, 맥 check_small_mac.py). 빌드 컴퓨터에서만: hosts와 믿는 인증서를 바꾸고 끝나면 되돌림."""
import http.server
import json
import os
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from check_from_old import HOSTS, certs

REPO, MAC = os.environ.get("GITHUB_REPOSITORY", ""), sys.platform == "darwin"


class Hub:
    """가짜 GitHub. files: 이름 → 글자들. speed: 1초에 보낼 글자(0이면 마음껏)"""
    def __init__(self, dist: Path, table: str, pack: str) -> None:
        self.real, self.pack = {n: (dist / n).read_bytes() for n in (table, pack)}, pack
        self.version = json.loads(self.real[table])["version"]
        self.reset()
        self.d = Path(tempfile.mkdtemp())
        certs(self.d)
        hub = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                hub.answer(self)

            def log_message(self, *a):
                pass

        class Srv(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, *a):
                pass
        self.s = Srv(("" if MAC else "127.0.0.1", 443), H)      # 맥은 관리자가 아니면 443을 모든 주소로만 열어 줌
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.d / "leaf.pem", self.d / "key.pem")
        self.s.socket = ctx.wrap_socket(self.s.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.trust(True)
        self.hosts = Path("/etc/hosts") if MAC else Path(os.environ["SystemRoot"]) / "System32/drivers/etc/hosts"
        self.was = self.hosts.read_bytes()
        self.names(self.was + b"\n" + "".join(f"127.0.0.1 {h}\n" for h in HOSTS).encode())

    def names(self, text: bytes) -> None:
        if MAC:
            subprocess.run(["sudo", "tee", str(self.hosts)], input=text, check=True, stdout=subprocess.DEVNULL)
            subprocess.run(["sudo", "dscacheutil", "-flushcache"]); subprocess.run(["sudo", "killall", "-HUP", "mDNSResponder"])
        else:
            self.hosts.write_bytes(text)
            subprocess.run(["ipconfig", "/flushdns"], capture_output=True)

    def trust(self, on: bool) -> None:
        ca = str(self.d / "ca.pem")
        if MAC:
            subprocess.run(["sudo", "security", "add-trusted-cert", "-d", "-r", "trustRoot", "-k", "/Library/Keychains/System.keychain", ca] if on else ["sudo", "security", "delete-certificate", "-c", "karly-check", "/Library/Keychains/System.keychain"], check=on, capture_output=True, stdin=subprocess.DEVNULL, timeout=40)
        else:
            subprocess.run(["certutil", *(["-addstore", "Root", ca] if on else ["-delstore", "Root", "karly-check"])], check=on, capture_output=True)

    def reset(self) -> None:
        self.files, self.speed, self.off, self.code, self.go, self.stop_at, self.asked, self.sent = dict(self.real), 0, False, 0, None, None, [], 0

    def close(self) -> None:
        self.names(self.was)
        self.trust(False)

    def answer(self, h) -> None:
        host, path = h.headers.get("Host", ""), h.path.split("?")[0]
        name, rng = path.rsplit("/", 1)[-1], h.headers.get("Range")
        self.asked.append((host + path, rng))

        def say(code, body=b"", **more):
            h.send_response(code)
            for k, v in {"Content-Length": str(len(body)), **more}.items():
                h.send_header(k.replace("_", "-"), v)
            h.end_headers()
            h.wfile.write(body)
        if self.off:
            h.close_connection = True
            return h.connection.close()
        if self.code:
            return say(self.code)
        if host == HOSTS[1] and path == f"/{REPO}/releases/latest/download/{name}":
            return say(302, Location=f"https://github.com/{REPO}/releases/download/v{self.version}/{name}")
        if host == HOSTS[1] and path == f"/{REPO}/releases/download/v{self.version}/{name}" and name in self.files:
            return say(302, Location=self.go or f"https://{HOSTS[2]}/{name}?sig=x")
        if host != HOSTS[2] or name not in self.files:
            return say(404, b"no")
        data = self.files[name]
        a = int(rng[6:].split("-")[0]) if rng else 0
        h.send_response(206 if rng else 200)
        h.send_header("Content-Length", str(len(data) - a))
        if rng:
            h.send_header("Content-Range", f"bytes {a}-{len(data) - 1}/{len(data)}")
        h.end_headers()
        step = 1 << 16
        for i in range(a, len(data), step):
            if self.off or (name == self.pack and self.stop_at is not None and i >= self.stop_at):
                h.close_connection = True
                return h.connection.close()
            h.wfile.write(data[i:i + step])
            if name == self.pack:
                self.sent = i + step
                if self.speed:
                    time.sleep(step / self.speed)
