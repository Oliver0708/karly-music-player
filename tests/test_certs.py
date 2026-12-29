"""https를 믿는 방법: 백신이 다시 싼 것은 되고, 모르는 인증서, 다른 이름, 지난 날짜는 여전히 안 됨. 안 됐을 때의 까닭과 말. (인터넷 필요 없음)"""
import json, os, ssl, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); H = Path(tempfile.mkdtemp())
from make_certs import make


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok, d


# 묶은 앱처럼 켠 파이썬 하나: 정해 준 인증서를 '같이 넣은 목록'으로 믿고, 여러 https를 네 길로 열어 봄
CHILD = r'''
import asyncio, json, os, ssl, sys, threading, http.server, socketserver
sys.path.insert(0, sys.argv[1]); ca, app, sites = sys.argv[2], sys.argv[3] == "app", json.loads(sys.argv[4])
from karly_app import paths
if app: paths.windows_certs(ca)
else:                                                          # 전의 앱: 백신의 것이 윈도우의 목록에 있는 것과 같음
    import ssl as x; more = open(ca, encoding="utf-8").read(); load = x.SSLContext.load_default_certs; x.SSLContext.load_default_certs = lambda s, *a: (load(s, *a), s.load_verify_locations(cadata=more))[0]
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self): self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"{}")
    def log_message(self, *a): pass
class S(http.server.ThreadingHTTPServer):
    daemon_threads = True
    def server_bind(self): socketserver.TCPServer.server_bind(self); self.server_name, self.server_port = self.server_address      # 원래 것은 컴퓨터의 이름을 찾느라 맥이 '로컬 네트워크의 기기 찾기'를 묻고, 그 창이 뒤의 마우스 시험을 막음
    def handle_error(self, *a): pass
def serve(leaf, key):
    s = S(("127.0.0.1", 0), H); c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain(leaf, key); s.socket = c.wrap_socket(s.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=s.serve_forever, daemon=True).start(); return s.server_address[1]
import socket; find = socket.getaddrinfo; socket.getaddrinfo = lambda h, p, f=0, *a, **k: find(h, p, socket.AF_INET, *a, **k)      # localhost를 한 주소로만
import aiohttp, urllib.request, yt_dlp
from karly_app import front, gate, net, updater
import logging; said = []; h = logging.Handler(); h.emit = lambda r: said.append(r.getMessage()); logging.getLogger("karly").addHandler(h); logging.getLogger("karly").setLevel(logging.INFO)
async def main():
    out = {}
    for name, (leaf, key) in sites.items():
        url = f"https://localhost:{serve(leaf, key)}/"; r = out[name] = {}; said.clear()
        try: r["look"] = (await updater.look(url)).get("latest")
        except updater.Stop as e: r["look"] = str(e)
        try: await front.ask(url, "ab" * 32, {})
        except front.FrontError as e: r["front"] = e.text
        r["log"] = list(said)
        def lib():
            with urllib.request.urlopen(url, timeout=5) as x: return x.status
        def yt():
            with yt_dlp.YoutubeDL({"quiet": True, "compat_opts": ["no-certifi"]}) as y: return y.urlopen(url).status
        for k, f in (("urllib", lib), ("ytdlp", yt)):
            try: r[k] = await asyncio.to_thread(f)
            except Exception as e: r[k] = "안 됨"
        async with aiohttp.ClientSession() as s:
            for k, pin in (("pin", __import__("hashlib").sha256(ssl.PEM_cert_to_DER_cert(open(leaf).read()[open(leaf).read().index("-----BEGIN"):])).hexdigest()), ("otherpin", "ab" * 32)):
                try:
                    async with s.get(url, ssl=net.ssl_for(url.replace("https", "wss"), pin)) as x: r[k] = x.status
                except aiohttp.ServerFingerprintMismatch: r[k] = "지문"
    print(json.dumps(out))
asyncio.run(main())
'''


def run(ca, app, **sites):
    r = subprocess.run([sys.executable, "-c", CHILD, str(Path(__file__).resolve().parent.parent), str(ca), "app" if app else "old", json.dumps({k: [str(a), str(b)] for k, (a, b) in sites.items()})],
                       env={**os.environ, "KARLY_HOME": str(H / "home"), "PYTHONUTF8": "1"}, capture_output=True, text=True, encoding="utf-8", timeout=90)
    assert not r.returncode, r.stderr[-3000:]
    return json.loads(r.stdout.splitlines()[-1])


loose, neat, wrong, past, stranger = make(H / "김마루 loose", "loose", ["localhost"]), make(H / "neat", "neat", ["localhost"]), make(H / "wrong", "loose", ["other.example"]), make(H / "past", "loose", ["localhost"], old=True), make(H / "stranger", "neat", ["localhost"])
both = H / "김마루 폴더.pem"; both.write_text("".join(x[0].read_text() for x in (loose, neat, wrong, past)))
sites = {"loose": loose[1:], "neat": neat[1:], "wrong": wrong[1:], "past": past[1:], "stranger": stranger[1:]}
was, now = run(both, False, **sites), run(both, True, **sites); OK = "새 버전 정보를 읽지 못했어요."                # 가짜 사이트의 답이 {}라서: 열리기는 함
if hasattr(ssl, "VERIFY_X509_STRICT") and sys.version_info >= (3, 13):
    check("전에는 옛 방법으로 적힌 백신 인증서에서 막혔음(친구의 기록과 같음)", "ClientConnectorCertificateError" in was["loose"]["log"][0] and was["loose"]["urllib"] == "안 됨", was["loose"])
for k in ("loose", "neat"):
    r = now[k]; check(f"이제 됨: {k}", r["look"] == OK and r["urllib"] == r["ytdlp"] == 200 and "가로채는지" not in r["front"] and "404" not in str(r["log"]), r)
TIP = "백신이나 VPN이 마루의 연결을 가로채는지 확인해 주세요."
for k, code in (("wrong", "cert ClientConnectorCertificateError 62"), ("stranger", "cert ClientConnectorCertificateError "), ("past", "clock ClientConnectorCertificateError 10")):
    r = now[k]; tip = TIP if k != "past" else "이 컴퓨터의 날짜와 시각이 맞지 않는 것 같아요."
    check(f"여전히 안 믿음: {k}", r["urllib"] == r["ytdlp"] == "안 됨" and r["look"] == tip and r["front"] == f"지금은 로그인할 수 없어요. {tip}", r)
    check(f"기록에 까닭: {k}", len(r["log"]) == 2 and all(code in x for x in r["log"]) and "other.example" not in str(r["log"]) and "localhost" not in str(r["log"]), r["log"])
if hasattr(ssl, "VERIFY_X509_STRICT") and sys.version_info >= (3, 13): check("전에도 요즘 방법으로 적힌 것은 됐음", was["neat"]["look"] == OK, was["neat"])
check("지문을 박은 연결은 인증서를 누가 보증하든 지문만 봄", all(r["pin"] == 200 and r["otherpin"] == "지문" for r in now.values()), now)

import asyncio, socket                                   # noqa: E402
import aiohttp                                           # noqa: E402
from karly_app import net                                # noqa: E402
key = type("K", (), {"ssl": True, "host": "h", "port": 1, "is_ssl": True})()
for e, kind in ((aiohttp.ClientConnectorDNSError(key, socket.gaierror(11001, "x")), "offline"), (aiohttp.ClientConnectorError(key, PermissionError(13, "x")), "blocked"), (aiohttp.ClientConnectorError(key, OSError(101, "x")), "offline"),
                (asyncio.TimeoutError(), "slow"), (aiohttp.ClientConnectorError(key, ConnectionRefusedError(111, "x")), "other"), (ValueError("https://secret"), "other"), (aiohttp.ServerDisconnectedError(), "other")):
    got = net.trouble(e); check(f"까닭 {kind}: {type(e).__name__}", got[0] == kind and "secret" not in got[1] and "x" not in got[1].split(), got)
    net.mend(kind)
r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(Path(__file__).resolve().parent.parent)!r}); import ssl, time, certifi; from karly_app import paths; paths.windows_certs(certifi.where()); t = time.perf_counter(); c = [ssl.create_default_context() for _ in range(10)][0]; print(len(c.get_ca_certs()), round((time.perf_counter() - t) * 100, 1))"], capture_output=True, text=True)
check(f"진짜 목록도 읽힘(개수, 하나 만드는 데 ms): {r.stdout.strip()}", not r.returncode and int(r.stdout.split()[0]) > 100, r.stderr)
print("다 통과")
