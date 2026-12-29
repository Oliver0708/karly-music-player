"""https를 다시 싸는 백신이 있는 윈도우와, 인증서 목록이 덜 찬 윈도우에서 앱과 작은 설치 파일이 되는지. 버리는 윈도우 시험 컴퓨터에서만(hosts와 믿는 인증서를 바꾸고 되돌림). pythonnet이 있어야 함.
  python packaging/check_certs.py app "앱.exe" 막힘|됨       옛 앱은 막힘, 고친 앱은 됨이어야 함
  python packaging/check_certs.py small "작은 설치 파일.exe"
안내소는 가짜로 답함(503 = 칼리가 꺼짐): 진짜 칼리에게는 아무것도 안 감. 나머지는 진짜 사이트로 그대로 넘김."""
import hashlib, json, os, socket, ssl, subprocess, sys, tempfile, threading, time
from pathlib import Path
from urllib.parse import urlsplit
sys.stdout.reconfigure(encoding="utf-8")
if os.environ.get("GITHUB_ACTIONS") != "true": sys.exit("시험 컴퓨터에서만")
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "packaging")]
from make_certs import make                                                                # noqa: E402
import check_setup as S; from System import Int32       # noqa: E402
from check_setup import El, ControlType, InvokePattern, PropertyCondition, TreeScope, Condition, check, until     # noqa: E402
FRONT = urlsplit(json.loads((ROOT / "karly_app/defaults.json").read_text(encoding="utf-8"))["front"]).hostname
SITES = ["api.github.com", "github.com", "release-assets.githubusercontent.com", FRONT]
HOSTS = Path(os.environ["SystemRoot"]) / "System32/drivers/etc/hosts"
S.shots = Path("shots"); S.shots.mkdir(exist_ok=True)


def cert(*a): return subprocess.run(["certutil", *a], capture_output=True, timeout=30)


class Shield:
    """백신 흉내: 이름을 이 컴퓨터로 돌리고, 제 인증서로 다시 싸서 진짜 사이트로 넘김."""
    def __init__(self, kind):
        self.real = {h: socket.gethostbyname(h) for h in SITES}; self.ca, leaf, key = make(Path(tempfile.mkdtemp()) / "s", kind, SITES); self.seen = []
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); self.ctx.load_cert_chain(leaf, key); self.ctx.sni_callback = lambda s, name, c: setattr(s, "karly", name)
        self.s = socket.create_server(("127.0.0.1", 443), backlog=50); threading.Thread(target=self.serve, daemon=True).start()
        assert not cert("-addstore", "Root", str(self.ca)).returncode
        self.was = HOSTS.read_bytes(); HOSTS.write_bytes(self.was + b"\r\n" + "".join(f"127.0.0.1 {h}\r\n" for h in SITES).encode()); subprocess.run(["ipconfig", "/flushdns"], capture_output=True)

    def serve(self):
        while True:
            try: c, _ = self.s.accept()
            except OSError: return
            threading.Thread(target=self.one, args=(c,), daemon=True).start()

    def one(self, raw):
        try:
            raw.settimeout(20); c = self.ctx.wrap_socket(raw, server_side=True); host = getattr(c, "karly", None) or ""; self.seen.append(host)
            if host == FRONT:
                c.recv(65536); c.sendall(b"HTTP/1.1 503 off\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); return c.close()
            up = ssl.create_default_context().wrap_socket(socket.create_connection((self.real[host], 443), 10), server_hostname=host)
            def pump(a, b):
                try:
                    while (d := a.recv(65536)): b.sendall(d)
                except OSError: pass
                for x in (a, b):
                    try: x.shutdown(socket.SHUT_RDWR)
                    except OSError: pass
            threading.Thread(target=pump, args=(c, up), daemon=True).start(); pump(up, c)
        except OSError as e: self.seen.append(f"거절당함 {type(e).__name__}")

    def __enter__(self): return self
    def __exit__(self, *a):
        HOSTS.write_bytes(self.was); subprocess.run(["ipconfig", "/flushdns"], capture_output=True); cert("-delstore", "Root", hashlib.sha1(ssl.PEM_cert_to_DER_cert(self.ca.read_text())).hexdigest()); self.s.close(); print("   백신이 본 것:", sorted(set(self.seen)), flush=True)


class Bare:
    """그 사이트들의 루트가 없는 윈도우. 오래 빼 두면 시험 컴퓨터가 GitHub과 끊기므로 곧바로 되돌림."""
    def __enter__(self):
        self.was = {hashlib.sha1(c).hexdigest(): c for c, k, _ in ssl.enum_certificates("ROOT") if k == "x509_asn"}; self.out = set()
        for h in SITES:
            with ssl.create_default_context().wrap_socket(socket.create_connection((h, 443), 10), server_hostname=h) as t: self.out.add(hashlib.sha1(bytes(t.get_verified_chain()[-1])).hexdigest())
        for x in self.out:
            for st in ("Root", "AuthRoot"): cert("-delstore", st, x)
        assert not self.back(), "안 빠짐"
        return self
    def back(self): return self.out & {hashlib.sha1(c).hexdigest() for c, _, _ in ssl.enum_certificates("ROOT")}
    def __exit__(self, *a):
        print(f"   뺀 루트 {len(self.out)}개 가운데 그 사이에 윈도우가 되살린 것 {len(self.back())}개", flush=True)
        for x in self.out:
            f = Path(tempfile.mkdtemp()) / "a.cer"; f.write_bytes(self.was[x]); cert("-addstore", "Root", str(f))


def app(exe, name):
    """켜서 업데이트 확인을 기다리고 로그인을 누름: (화면의 글, 기록)"""
    H = Path(tempfile.mkdtemp()); (H / "data").mkdir(); (H / "data/settings.json").write_text('{"discord_start": false, "close_to": "quit", "auto_update": false}')
    p = subprocess.Popen([exe], env={**os.environ, "KARLY_HOME": str(H), "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--force-renderer-accessibility"}); log = H / "logs/karly.log"
    read = lambda: log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    until(lambda: "화면이 떴어요" in read(), 40)
    w = until(lambda: next(iter(El.RootElement.FindAll(TreeScope.Children, PropertyCondition(El.ProcessIdProperty, Int32(p.pid)))), None), 10)
    def all_():
        try: return [(e.Current.ControlType, str(e.Current.Name), e) for e in w.FindAll(TreeScope.Descendants, Condition.TrueCondition)]
        except Exception: return []
    b = until(lambda: next((e for t, n, e in all_() if t == ControlType.Button and n == "디스코드로 로그인"), None), 15)
    if b: b.GetCurrentPattern(InvokePattern.Pattern).Invoke()
    until(lambda: "안내소" in read(), 12); time.sleep(1.5)
    said = " / ".join(dict.fromkeys(n for _, n, _ in all_() if n.strip()))
    try:
        from System.Drawing import Bitmap, Graphics, Imaging, Size
        r = w.Current.BoundingRectangle; m = Bitmap(int(r.Width), int(r.Height)); Graphics.FromImage(m).CopyFromScreen(int(r.X), int(r.Y), 0, 0, Size(m.Width, m.Height)); m.Save(str(S.shots / f"{name}.png"), Imaging.ImageFormat.Png)
    except Exception as e: print("   못 찍음", e)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True); time.sleep(1)
    print(f"-- {name}\n   화면: {said[:900]}\n   기록:", *[x[24:] for x in read().splitlines() if any(k in x for k in ("update", "front", "ERROR", "Trace"))], sep="\n      ", flush=True)
    return said, read()


def main():
    what, exe = sys.argv[1], str(Path(sys.argv[2]).absolute())
    if what == "app":
        good = sys.argv[3] == "됨"
        for title, box in (("백신이 옛 방법으로 싼 https", lambda: Shield("loose")), ("백신이 요즘 방법으로 싼 https", lambda: Shield("neat")), ("루트가 없는 윈도우", Bare)):
            with box() as b:
                said, log = app(exe, title)
                ff = next(Path(exe).parent.rglob("ffmpeg.exe")); r = subprocess.run([str(ff), "-hide_banner", "-i", "https://api.github.com/zen"], capture_output=True, text=True, errors="replace", timeout=40).stderr; opened = "Invalid data" in r or "Input #0" in r      # 그 주소는 부를 때마다 다른 글을 줘서, 가끔 글을 그림으로 잘못 봄. 그래도 연 것임
                if box is not Bare: check(f"{title}: ffmpeg도 https를 엶(음악이 아니라는 말까지 감)", opened, r)
                else: print("   ffmpeg(윈도우의 목록만 봄. 아직 안 고침):", "열림" if opened else "막힘", flush=True)
            stuck = log.count("Certificate")
            if isinstance(b, Shield):
                if title.startswith("백신이 옛") and not good: check(f"{title}: 옛 앱은 두 곳 다 막힘", stuck >= 2 and "인터넷을 확인하고" in said, log)
                else: check(f"{title}: 이어짐", not stuck and "칼리가 지금 꺼져 있어요" in said and "api.github.com" in b.seen, log + said)
            elif good: check(f"{title}: 이어짐", not stuck and "안내소에 부탁" not in log and "새 버전 확인 실패" not in log, log + said)
            else: check(f"{title}: 옛 앱은 막힘", stuck >= 1, log)
    else:
        for title, box in (("백신이 옛 방법으로 싼 https", lambda: Shield("loose")), ("루트가 없는 윈도우", Bare)):
            with box():
                w = S.Win([exe]); check(f"작은 설치 파일이 GitHub에 이어짐: {title}", w.see("MB를 받아요", 25), w.text()); w.shot(f"small-{title}"); subprocess.run(["taskkill", "/F", "/T", "/PID", str(w.p.pid)], capture_output=True)
    sys.exit(1 if S.bad else 0)


main()
