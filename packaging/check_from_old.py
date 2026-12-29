"""이미 나간 앱이 새 버전으로 정말 바뀌는지, 버튼을 누르는 데서부터 끝까지. GitHub의 빌드 컴퓨터에서만 씀(이 컴퓨터의 hosts와 믿는 인증서를 바꿈).
  python packaging/check_from_old.py "옛 앱" "새 zip" 태그      옛 앱: Mac은 .app, 윈도우는 설치 폴더
이 컴퓨터 안에 가짜 GitHub을 켜서, 새 버전을 공개한 뒤와 같은 답을 줌(파일 이름, 크기, sha256, 받을 주소, 파일을 두는 곳으로 넘기기까지).
옛 앱은 손대지 않은 그대로이고, 가짜 GitHub을 믿도록 인증서 하나만 더해 줌. 끝나면 되돌림."""
import ctypes
import hashlib
import http.server
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

REPO = os.environ.get("GITHUB_REPOSITORY", "")
sent: list = []                                            # 내준 글자 수
MAC, NAME = sys.platform == "darwin", "Karly Music Player"                # 파일 이름. 보이는 이름은 버전마다 다를 수 있음
NAMES = json.loads((Path(__file__).resolve().parent.parent / "karly_app/name.json").read_text(encoding="utf-8"))
HOSTS = ("api.github.com", "github.com", "release-assets.githubusercontent.com")
CNF = f"""[req]
distinguished_name=dn
prompt=no
[dn]
CN=karly-check
[ca]
basicConstraints=critical,CA:TRUE
keyUsage=critical,keyCertSign,cRLSign
subjectKeyIdentifier=hash
[leaf]
basicConstraints=critical,CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectKeyIdentifier=hash
authorityKeyIdentifier=keyid
subjectAltName={",".join("DNS:" + h for h in HOSTS)}
"""


def certs(d: Path) -> None:
    """오늘만 쓰는 인증서: ca.pem(믿을 것), leaf.pem과 key.pem(가짜 GitHub 것)."""
    ssl_ = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
    (d / "c.cnf").write_text(CNF)

    def run(*a):
        subprocess.run([ssl_, *a], cwd=d, check=True, capture_output=True)
    run("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-config", "c.cnf", "-extensions", "ca", "-keyout", "cakey.pem", "-out", "ca.pem")
    run("req", "-newkey", "rsa:2048", "-nodes", "-config", "c.cnf", "-keyout", "key.pem", "-out", "leaf.csr")
    run("x509", "-req", "-in", "leaf.csr", "-CA", "ca.pem", "-CAkey", "cakey.pem", "-CAcreateserial", "-days", "2", "-extfile", "c.cnf", "-extensions", "leaf", "-out", "leaf.pem")


def github(d: Path, zip_: Path, tag: str, asked: list) -> http.server.ThreadingHTTPServer:
    """공개된 릴리스 하나가 있는 가짜 GitHub. zip 옆에 부품표(.json)가 있으면 같이 올라가 있는 것으로 침."""
    files = {p.name: p.read_bytes() for p in (zip_, zip_.with_suffix(".json")) if p.exists()}
    base = f"https://github.com/{REPO}/releases/download/{tag}/"
    rel = {"tag_name": tag, "draft": False, "prerelease": False, "html_url": f"https://github.com/{REPO}/releases/tag/{tag}",
           "assets": [{"name": n, "state": "uploaded", "size": len(b), "digest": "sha256:" + hashlib.sha256(b).hexdigest(), "browser_download_url": base + n} for n, b in files.items()]}

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"                      # 진짜처럼 답한 뒤에도 연결을 바로 안 끊음

        def do_GET(self):
            host, path = self.headers.get("Host", ""), self.path
            asked.append(host + path)
            if (host, path) == (HOSTS[0], f"/repos/{REPO}/releases/latest"):
                self.answer(200, json.dumps(rel).encode())
            elif ("https://" + host + path).startswith(base) and path.rsplit("/", 1)[-1] in files:
                self.answer(302, b"", ("Location", f"https://{HOSTS[2]}/{path.rsplit('/', 1)[-1]}"))
            elif host == HOSTS[2] and path[1:] in files:
                data, want = files[path[1:]], re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
                if want:                                     # 진짜 GitHub처럼 한 부분만 달라고 하면 그만큼만
                    a, b = int(want[1]), min(int(want[2] or len(data) - 1), len(data) - 1)
                    sent.append(b - a + 1)
                    self.answer(206, data[a:b + 1], ("Content-Range", f"bytes {a}-{b}/{len(data)}"))
                else:
                    sent.append(len(data))
                    self.answer(200, data)
            else:
                self.answer(404, b"{}")

        def answer(self, code, body, *more):
            self.send_response(code)
            for k, v in (("Content-Length", str(len(body))), *more):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    s = http.server.ThreadingHTTPServer(("", 443), H)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(d / "leaf.pem", d / "key.pem")
    s.socket = ctx.wrap_socket(s.socket, server_side=True)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def main() -> int:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("빌드 컴퓨터에서만 돌려요")
    sys.stdout.reconfigure(encoding="utf-8")
    app, zip_, tag = Path(sys.argv[1]).absolute(), Path(sys.argv[2]).absolute(), sys.argv[3]
    exe = app / "Contents/MacOS" / NAME if MAC else app / f"{NAME}.exe"
    if MAC:
        lib = Path.home() / "Library"
        data, cache, log, hosts = lib / "Application Support/Karly", lib / "Caches/Karly", lib / "Logs/Karly/karly.log", Path("/etc/hosts")
    else:
        local = Path(os.environ["LOCALAPPDATA"])
        data, cache, log = Path(os.environ["APPDATA"]) / "Karly", local / "Karly/Cache", local / "Karly/Logs/karly.log"
        hosts = Path(os.environ["SystemRoot"]) / "System32/drivers/etc/hosts"
    d, asked, bad = Path(tempfile.mkdtemp()), [], []

    def sh(*a, **k):
        return subprocess.run(a, capture_output=True, text=True, errors="replace", timeout=90, **k).stdout.strip()

    def text(p=log):
        try:
            return p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def pids():
        if MAC:
            return sh("pgrep", "-f", str(exe)).split()
        return sh("powershell", "-NoProfile", "-Command", f"Get-CimInstance Win32_Process -Filter \"Name='{NAME}.exe'\" | Where-Object {{ $_.CommandLine -notlike '*--watch-discord*' }} | ForEach-Object {{ $_.ProcessId }}").split()

    def address():
        """윈도우: 앱 창이 연 주소. 여기로 화면의 버튼과 같은 부탁을 보냄."""
        return sh("powershell", "-NoProfile", "-Command", f"""
            Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes; $A = [System.Windows.Automation.AutomationElement]; $T = [System.Windows.Automation.TreeScope]
            $w = $null; foreach ($n in {", ".join(f"'{n}'" for n in (NAMES["name"], *NAMES["before"]))}) {{ if (-not $w) {{ $w = $A::RootElement.FindFirst($T::Children, (New-Object System.Windows.Automation.PropertyCondition($A::NameProperty, $n))) }} }}
            if ($w) {{ foreach ($d in $w.FindAll($T::Descendants, [System.Windows.Automation.Condition]::TrueCondition)) {{
                $v = $null; if ($d.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$v) -and $v.Current.Value -like 'http://127.0.0.1:*') {{ $v.Current.Value; break }} }} }}""")

    def peek():
        """주소를 못 읽었을 때: 창에서 보이는 것들."""
        return sh("powershell", "-NoProfile", "-Command", """
            Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes; $A = [System.Windows.Automation.AutomationElement]; $T = [System.Windows.Automation.TreeScope]
            foreach ($w in $A::RootElement.FindAll($T::Children, [System.Windows.Automation.Condition]::TrueCondition)) { "[$($w.Current.Name)]"
                foreach ($d in $w.FindAll($T::Descendants, [System.Windows.Automation.Condition]::TrueCondition) | Select-Object -First 40) { "  $($d.Current.ControlType.ProgrammaticName) $($d.Current.Name)" } }""")

    def mouse(x, y):
        """Mac: 진짜 마우스처럼 한 번 누름."""
        class P(ctypes.Structure):
            _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]
        q = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        q.CGEventCreateMouseEvent.restype = ctypes.c_void_p
        q.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, P, ctypes.c_uint32]
        q.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        for kind in (5, 1, 2):                               # 옮기기, 누르기, 떼기
            q.CGEventPost(0, q.CGEventCreateMouseEvent(None, kind, P(x, y), 0))
            time.sleep(0.1)

    def press():
        """Mac의 창은 안의 주소를 밖에 안 알려 줌. 왼쪽 메뉴의 맨 아래부터 조금씩 올라가며 눌러서, 업데이트 버튼이 눌려 받기 시작하는지 봄."""
        box = sh("osascript", "-e", f'tell application "System Events" to tell (first process whose unix id is {pids()[0]})', "-e", "set frontmost to true", "-e", "get {position, size} of window 1", "-e", "end tell")
        x, y, _, h = (int(n) for n in re.findall(r"-?\d+", box))
        for up in range(14, 200, 12):
            mouse(x + 90, y + h - up)
            if wait(lambda: any("/releases/download/" in a for a in asked), 1.5):
                print(f"  창 {box}, 아래에서 {up}번째 점을 눌러 받기 시작", flush=True)
                return True
        return False

    def wait(what, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if got := what():
                return got
            time.sleep(0.5)
        return None

    def check(name, ok, detail=""):
        print("통과" if ok else "실패", name, "" if ok else detail, flush=True)
        if not ok:
            bad.append(name)
        return ok

    def left():
        return [str(p) for p in [*app.parent.glob(f"{NAME}.karly-*"), cache / "update"] if p.exists()]

    certs(d)
    before = hosts.read_text(encoding="utf-8", errors="replace")
    after = before.rstrip("\n") + "\n" + "".join(f"127.0.0.1 {h}\n" for h in HOSTS)

    def put(s):
        if MAC:
            subprocess.run(["sudo", "tee", str(hosts)], input=s, text=True, check=True, stdout=subprocess.DEVNULL)
            subprocess.run(["sudo", "killall", "-HUP", "mDNSResponder"])
        else:
            hosts.write_text(s, encoding="utf-8")
            subprocess.run(["ipconfig", "/flushdns"], stdout=subprocess.DEVNULL)
    if MAC:
        for p in {p.resolve() for p in app.rglob("certifi/cacert.pem")}:
            p.write_text(p.read_text(encoding="utf-8") + "\n" + (d / "ca.pem").read_text(), encoding="utf-8")
    else:
        subprocess.run(["certutil", "-addstore", "Root", str(d / "ca.pem")], check=True, stdout=subprocess.DEVNULL)
    data.mkdir(parents=True, exist_ok=True)
    # 0.1.8부터는 켜지고 20초 뒤에 알아서 받음. 느린 Mac에서는 그것이 먼저 시작되어 버튼이 눌린 줄 알았으므로, Mac에서는 꺼 두고 버튼만 봄(윈도우는 켠 채로)
    (data / "settings.json").write_text(json.dumps({"volume": 0.33, "bg_color": "#123456", "bg_mode": "color", **({"auto_update": False} if MAC else {})}), encoding="utf-8")
    (data / "access.json").write_text(json.dumps({"at": int(time.time()), "who": ""}), encoding="utf-8")      # 한 번 확인된 사람처럼: 그래야 디스코드 감시가 있어서, 바꾼 뒤에도 남는지 볼 수 있음
    log.unlink(missing_ok=True)
    server = github(d, zip_, tag, asked)
    old = None
    try:
        put(after)
        old = subprocess.Popen([str(exe)], cwd=str(app.parent))
        threading.Thread(target=old.wait, daemon=True).start()       # 끝난 앱을 바로 거둬야 도우미가 꺼진 줄 앎(친구들의 Mac에서는 Mac이 해 줌)
        check("옛 앱이 켜짐", bool(wait(lambda: "화면이 떴어요" in text(), 90)), text()[-1500:])
        print("  옛 앱:", next((x.split(" INFO ")[-1] for x in text().splitlines() if "시작 (" in x), "?"), flush=True)
        if MAC:
            time.sleep(6)                                    # 새 버전을 물어보고 버튼이 켜질 때까지
            check("새 버전이 있는지 물어봄", any(a.endswith("/releases/latest") for a in asked), str(asked))
            start = time.time()
            if not check("버튼을 눌러 받기 시작함", press(), f"물은 곳 {asked}"):
                subprocess.run(["screencapture", "-x", "-t", "jpg", "press.jpg"])
                return 1
        else:
            url = wait(address, 40)
            if not check("앱 창의 주소를 읽음", bool(url), peek()[:3000]):
                return 1
            base, key = url.split("/?k=")

            def ask(method):
                r = urllib.request.Request(f"{base}/api/{method}", b"{}", {"X-Karly-Key": key, "Content-Type": "application/json"})
                return json.load(urllib.request.urlopen(r, timeout=30))

            def state():
                s = ask("snapshot")
                return (s.get("value") or s)["update"]
            ready = wait(lambda: state().get("available"), 30)
            now = state()
            check("새 버전을 찾아 버튼이 켜짐", bool(ready) and now["latest"] == tag.lstrip("v") and now.get("auto"), json.dumps(now, ensure_ascii=False) + " " + str(asked))
            start = time.time()
            check("버튼을 누름", ask("update_now").get("ok"))
        done = wait(lambda: f"업데이트를 마쳤어요: {tag.lstrip('v')}" in text() and not left() and old.poll() is not None, 240)
        took = round(time.time() - start)
        few = "바뀐 부분만 받아요" in text()
        print(f"  받은 것 {sum(sent):,}글자, {len(sent)}번 ({'바뀐 부분만' if few else '통째로'}, zip은 {zip_.stat().st_size:,})", flush=True)
        if "--few" in sys.argv:
            check("바뀐 부분만 받음", few and "통째로 받아요" not in text() and sum(sent) < zip_.stat().st_size * 0.7, sent)      # 맥에서 FFmpeg가 바뀐 버전은 반 넘게 받음(0.2.6: 63MB 가운데 38MB)
        check(f"받아서 바꾸고 새 앱이 켜짐({took}초)", bool(done) and len(pids()) >= 1, f"끝난 값 {old.poll()}, 켜진 앱 {pids()}, 남은 것 {left()}, 물은 곳 {asked}")
        time.sleep(4)
        kept = json.loads(text(data / "settings.json") or "{}")
        check("설정이 그대로", kept.get("volume") == 0.33 and kept.get("bg_color") == "#123456", str(kept))
        print("  새 앱:", [x.split(" INFO ")[-1] for x in text().splitlines() if "시작 (" in x][-1:], flush=True)
        # 이미 나간 옛 앱의 기록은 고칠 수 없으니 보여 주기만 하고, 새 앱의 기록만 봄
        check("쓰던 사람에게는 동의를 묻지 않음", "동의를 물음" not in text())
        if not MAC:
            check("윈도우의 앱 목록에 새 버전으로 적힘", tag.lstrip("v") in sh("reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\KarlyMusicPlayer", "/v", "DisplayVersion"))
            menu = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
            mine = sorted(p.stem for p in menu.glob("*.lnk") if p.stem in (NAMES["name"], *NAMES["before"]))
            check("시작 메뉴에는 새 이름 하나만", mine == [NAMES["name"]], mine)
            check("앱 목록의 이름도 새것", NAMES["name"] in sh("reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\KarlyMusicPlayer", "/v", "DisplayName"))
            check("디스코드 감시는 그대로 하나", sh("reg", "query", r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run").count("--watch-discord") == 1)
        else:
            shown = sh("osascript", "-l", "JavaScript", "-e", f'ObjC.import("AppKit"); $.NSFileManager.defaultManager.displayNameAtPath("{app}").js + "|" + $.NSRunningApplication.runningApplicationWithProcessIdentifier({(pids() or [0])[0]}).localizedName.js')
            check("Finder와 독에 보이는 이름", shown.replace(".app", "") == "|".join([NAMES["name"]] * 2), shown)
            agents = [p.name for p in (lib / "LaunchAgents").glob("*karly*")]
            check("디스코드 감시는 그대로 하나", agents == ["com.karly.player.discord.plist"] and (data / NAMES["latin"]).is_file() and not (data / NAME).exists(), f"{agents} {sorted(p.name for p in data.iterdir())}")
        lines = text().splitlines()
        cut = next((i for i, x in enumerate(lines) if f" {tag.lstrip('v')} 시작 (" in x), len(lines))
        wrong = [[x for x in part if any(w in x for w in (" ERROR ", " CRITICAL ", "Traceback"))] for part in (lines[:cut], lines[cut:])]
        print("  옛 앱의 기록에 있던 오류:", wrong[0][:5] or "없음", flush=True)
        check("새 앱의 기록에 오류가 없음", cut < len(lines) and not wrong[1], "\n".join(wrong[1][:10]))
        if bad:
            print(text()[-5000:], "\n--- swap.log\n", text(cache / "update/swap.log")[-3000:], flush=True)
    finally:
        put(before)
        server.shutdown()
        for p in pids():
            subprocess.run(["kill", "-9", p] if MAC else ["taskkill", "/F", "/T", "/PID", p], capture_output=True)
        if not MAC:
            subprocess.run(["certutil", "-delstore", "Root", "karly-check"], stdout=subprocess.DEVNULL)
    print("RESULT", "FAIL" if bad else "OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
