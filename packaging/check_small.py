"""작은 설치 파일(Karly-Music-Player.exe)이 받아서 까는지. 빌드 컴퓨터에서만(hosts, 믿는 인증서, 설치 폴더, 레지스트리를 건드림). pythonnet이 있어야 함.
  python packaging/check_small.py "묶은 폴더(dist)" [--shots 폴더] [이름…]     이름: look fresh cancel resume wrong away over full korean load
이 컴퓨터 안에 가짜 GitHub을 켜고(check_from_old.py와 같은 방법), 설치 파일은 손대지 않은 그대로를 씀. 속도를 늦추고, 끊고, 파일을 바꿔 가며 봄."""
import ctypes
import http.server
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_setup as S                                                                                  # noqa: E402
from check_from_old import HOSTS, certs                                                                  # noqa: E402
from check_setup import HERE, LIST, LOCAL, Place, Win, check, clean, opens, until, value                 # noqa: E402

REPO = os.environ.get("GITHUB_REPOSITORY", "")
JSON, PACK = "Karly-Music-Player-windows.json", "Karly-Music-Player-windows.pack"
GOT = LOCAL / "Karly/Cache/setup"


class Hub:
    """가짜 GitHub. files: 이름 → 글자들. speed: 1초에 보낼 글자(0이면 마음껏)"""
    def __init__(self, dist: Path) -> None:
        self.real = {n: (dist / n).read_bytes() for n in (JSON, PACK)}
        self.version = json.loads(self.real[JSON])["version"]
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
        self.s = Srv(("127.0.0.1", 443), H)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.d / "leaf.pem", self.d / "key.pem")
        self.s.socket = ctx.wrap_socket(self.s.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        subprocess.run(["certutil", "-addstore", "Root", str(self.d / "ca.pem")], check=True, capture_output=True)
        self.hosts = Path(os.environ["SystemRoot"]) / "System32/drivers/etc/hosts"
        self.was = self.hosts.read_bytes()
        self.hosts.write_bytes(self.was + b"\r\n" + "".join(f"127.0.0.1 {h}\r\n" for h in HOSTS).encode())
        subprocess.run(["ipconfig", "/flushdns"], capture_output=True)

    def reset(self) -> None:
        self.files, self.speed, self.off, self.code, self.go, self.stop_at, self.asked, self.sent = dict(self.real), 0, False, 0, None, None, [], 0

    def close(self) -> None:
        self.hosts.write_bytes(self.was)
        subprocess.run(["certutil", "-delstore", "Root", "karly-check"], capture_output=True)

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
            if self.off or (name == PACK and self.stop_at is not None and i >= self.stop_at):
                h.close_connection = True
                return h.connection.close()
            h.wfile.write(data[i:i + step])
            if name == PACK:
                self.sent = i + step
                if self.speed:
                    time.sleep(step / self.speed)


hub: Hub = None                                                                                          # type: ignore


def got() -> int:
    return max([f.stat().st_size for f in GOT.glob("*.part")] or [0]) if GOT.exists() else 0


def percent(w) -> int:
    t = [n for _, n, _ in w.all() if n.endswith("%")]
    return int(t[0][:-1]) if t else -1


def begin(exe, place=HERE, agree="동의하고 설치"):
    w = Win([exe], place)
    w.press(agree)
    return w


def frames(w, folder: str, seconds: float, every=0.1):
    """움직이는 그림용: 창을 every초마다 찍음."""
    if not S.shots:
        return time.sleep(seconds)
    from System.Drawing import Bitmap, Graphics, Imaging, Size
    d = S.shots / folder
    d.mkdir(exist_ok=True)
    r = w.w.Current.BoundingRectangle
    n, end, nxt = len(list(d.glob("*.jpg"))), time.time() + seconds, time.time()
    while time.time() < end:
        b = Bitmap(int(r.Width), int(r.Height))
        Graphics.FromImage(b).CopyFromScreen(int(r.X), int(r.Y), 0, 0, Size(b.Width, b.Height))
        b.Save(str(d / f"{n:04d}.jpg"), Imaging.ImageFormat.Jpeg)
        n, nxt = n + 1, nxt + every
        time.sleep(max(0, nxt - time.time()))


def cpu(pid: int) -> float:
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = ctypes.c_void_p(k.OpenProcess(0x1000, False, pid))
    t = [ctypes.c_ulonglong() for _ in range(4)]
    k.GetProcessTimes(h, *(ctypes.byref(x) for x in t))
    k.CloseHandle(h)
    return (t[2].value + t[3].value) / 1e7


def moving(on: bool) -> None:
    """윈도우의 '애니메이션 효과'. 빌드 컴퓨터에는 꺼져 있음."""
    ctypes.windll.user32.SystemParametersInfoW(0x1043, 0, ctypes.c_void_p(1 if on else 0), 0)


# ------------------------------------------------------------------------------------------------ 검사들
def look(exe):
    """화면을 찍음: 네 가지 움직임."""
    n = len(hub.real[PACK]); moving(True)
    hub.speed = n / 26
    w = Win([exe]); time.sleep(1.5); w.shot("01-동의")
    w.press("동의하고 설치"); time.sleep(1)
    w.shot("02-받는-중"); frames(w, "움직임", 15)
    w.shot("03-받는-중-둘째"); hub.off = True; frames(w, "움직임", 4); w.shot("04-끊김")
    hub.off = False; frames(w, "움직임", 6); w.shot("05-다시"); w.press("설치 취소"); time.sleep(0.4); w.shot("06-취소할까"); w.press("계속하기")
    hub.speed = 0; until(lambda: "설치 중" in w.text(), 60); w.shot("07-설치-중"); until(lambda: percent(w) > 90, 120, 0.05)
    frames(w, "끝", 8, 0.066); w.see("설치 완료", 100); time.sleep(2); w.shot("08-끝"); w.press("나중에"); until(lambda: w.p.poll() is not None, 10)
    if S.shots:                                              # 찍은 것을 짧은 영상으로(깐 앱의 ffmpeg로)
        for d, fps in (("움직임", 10), ("끝", 15)):
            print("  ", d, len(list((S.shots / d).glob("*"))), "장", flush=True)
            subprocess.run([str(HERE.app / "_internal/karly_app/bin/ffmpeg.exe"), "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(S.shots / d / "%04d.jpg"), "-c:v", "libx264", "-crf", "24", "-pix_fmt", "yuv420p", str(S.shots / f"{d}.mp4")])
            shutil.rmtree(S.shots / d)
    clean()


def fresh(exe):
    t = time.time()
    w = Win([exe])
    print(f"  창이 뜨기까지 {time.time() - t:.1f}초, 파일 {exe.stat().st_size:,}", flush=True)
    check("동의 화면이 바로 뜨고 무엇을 받는지 말함", w.see("GitHub에서") and all(x in w.text() for x in ("설치할까요?", "FFmpeg", "yt-dlp", "WebView2", "모두 지우고 닫기")), w.text())
    check("받을 크기를 알게 되면 보여 줌", w.see(f"{(len(hub.real[PACK]) + 500000) // 1000000}MB를 받아요", 15), w.text())
    w.press("부품과 라이선스 자세히"); check("부품 자세히", w.see("GPL")); w.press("돌아가기")
    check("동의하기 전에는 아무것도 안 남기고 짐도 안 받음", not HERE.left() and not any(PACK in a for a, _ in hub.asked), HERE.left())
    w.press("동의 안 해요"); check("동의 안 하면 안 깔고 남는 것이 없음", w.see("설치하지 않았어요") and not HERE.left(), HERE.left()); S.browsers_off()
    w.press("마음이 바뀌었어요"); t = time.time(); w.press("동의하고 설치")
    if not check("받아서 깔림", w.see("설치 완료", 240), w.text()):
        return
    print(f"  동의부터 끝까지 {time.time() - t:.0f}초(이 컴퓨터 안에서 받음)", flush=True)
    check("받은 것은 바로 지움", until(lambda: not GOT.exists(), 5) or not got(), list(GOT.glob("*")) if GOT.exists() else "")
    w.press(f"{S.APP} 시작하기")
    log = LOCAL / "Karly/Logs/karly.log"
    check("시작하기로 앱이 뜸", until(lambda: log.exists() and "화면이 떴어요" in log.read_text(encoding="utf-8", errors="replace"), 90))
    check("설치 창은 닫히고 받은 폴더도 없음", until(lambda: w.p.poll() is not None, 10) and not GOT.exists())
    for p in S.pids():
        subprocess.run(["taskkill", "/F", "/PID", p], capture_output=True)
    time.sleep(1)
    want = {n: s for n, s, *_ in json.loads(hub.real[JSON])["files"]}
    have = {f.relative_to(HERE.app).as_posix(): f.stat().st_size for f in HERE.app.rglob("*") if f.is_file()}
    check("깔린 파일이 부품표와 같음", want == have, set(want.items()) ^ set(have.items()))
    check("시작 메뉴와 앱 목록에 가장 새 버전으로 적힘", HERE.link.exists() and value(LIST, "DisplayVersion") == hub.version, value(LIST, "DisplayVersion"))
    check("지우면 남는 것이 없음", not clean(), HERE.left())


def cancel(exe):
    hub.speed = 4_000_000
    w = begin(exe); until(lambda: got() > 6_000_000, 30); w.press("설치 취소")
    check("취소할지 한 번 물음", w.see("모두 지워요") and got() > 0); a = got(); time.sleep(1.5); check("묻는 동안에도 계속 받음", got() > a)
    w.press("계속하기"); check("계속하기면 그대로", w.see("이어받아요") and w.p.poll() is None)
    w.press("설치 취소"); w.press("취소하고 지우기"); check("취소하면 멈추고 남는 것이 없음", w.see("그만뒀어요") and not HERE.left(), HERE.left()); w.close()
    w = begin(exe); until(lambda: got() > 3_000_000, 30)
    w.press("닫기"); check("받는 중에 X를 누르면 먼저 물음", w.see("모두 지워요") and w.p.poll() is None)
    w.press("닫기"); check("한 번 더 누르면 지우고 닫힘", until(lambda: w.p.poll() is not None, 15) and not HERE.left(), HERE.left())
    hub.speed = 0; w = begin(exe); until(lambda: "놓고 있어요" in w.text(), 60, 0.02); w.press("설치 취소"); w.press("취소하고 지우기")
    check("넣는 중에 취소해도 남는 것이 없음", w.see("그만뒀어요", 30) and not HERE.left(), HERE.left()); w.close()


def resume(exe):
    n = len(hub.real[PACK]); hub.speed = 8_000_000
    w = begin(exe); until(lambda: got() > n * .3, 60); hub.off = True
    check("끊기면 말함", w.see("끊겼어요", 20) and w.see("저절로 이어받아요"), w.text()); a = got(); time.sleep(8); check("끊긴 동안 그대로 기다림", got() == a and w.p.poll() is None)
    hub.asked.clear(); hub.off = False
    check("이어지면 저절로 다시 받음", w.see("다운로드 중", 30)); first = next((r for p, r in hub.asked if p.startswith(HOSTS[2]) and p.endswith(PACK)), None)
    check("받던 글자부터 이어 받음", first and int(first[6:].split("-")[0]) >= a - 1, (first, a))
    until(lambda: got() > n * .6, 60); w.p.kill(); w.p.wait(); a = got()
    check("컴퓨터가 갑자기 꺼지면 받던 것이 남음", a > n * .5); hub.asked.clear()
    w = begin(exe); until(lambda: any(p.endswith(PACK) and p.startswith(HOSTS[2]) for p, _ in hub.asked), 20)
    first = next(r for p, r in hub.asked if p.startswith(HOSTS[2]) and p.endswith(PACK)); check("다시 열면 거기서부터(끝 1MB만 다시)", first and a - (1 << 20) - 1 <= int(first[6:].split("-")[0]) <= a, (first, a))
    hub.speed = 0; check("그대로 깔림", w.see("설치 완료", 240), w.text()); w.press("나중에"); until(lambda: w.p.poll() is not None, 10)
    opens("이어 받은 앱이 켜짐"); check("지우면 남는 것이 없음", not clean(), HERE.left())
    hub.speed = 8_000_000; hub.stop_at = n // 2; w = begin(exe); until(lambda: got() >= n // 2 - (1 << 17), 60); time.sleep(3); hub.stop_at = None; hub.code = 503
    check("GitHub이 잠깐 안 되는 것도 기다림", w.see("답하지 않아요", 30), w.text()); hub.code = 0; hub.speed = 0; check("되면 이어서 끝냄", w.see("설치 완료", 240)); w.press("나중에"); until(lambda: w.p.poll() is not None, 10); clean()


def wrong(exe):
    p = hub.real[PACK]; hub.files[PACK] = p[:-9000] + bytes([p[-9000] ^ 1]) + p[-8999:]
    w = begin(exe); check("짐이 한 글자라도 다르면 한 번 더 받아 보고 멈춤", w.see("원래 파일과 달라요", 120) and sum(a.startswith(HOSTS[2]) and a.endswith(PACK) for a, _ in hub.asked) == 2, (w.text(), hub.asked)); w.shot("20-다른-파일")
    w.close(); check("그때 남는 것이 없음", not HERE.left(), HERE.left())
    hub.reset(); hub.go = "https://example.com/x"; w = begin(exe); check("GitHub 밖으로 넘기면 안 받음", w.see("이어지지 않아요", 30) and not got(), w.text()); w.press("닫기"); w.press("닫기"); until(lambda: w.p.poll() is not None, 15)
    hub.reset(); hub.go = f"http://{HOSTS[2]}/x"; w = begin(exe); check("https가 아니면 안 받음", w.see("이어지지 않아요", 30) and not got(), w.text()); w.press("닫기"); w.press("닫기"); until(lambda: w.p.poll() is not None, 15)
    for name, bad in (("깨진 표", b"{"), ("버전이 이상한 표", hub.real[JSON].replace(f'"version":"{hub.version}"'.encode(), b'"version":"../../x"'))):
        hub.reset(); hub.files[JSON] = bad; w = begin(exe); check(f"{name}면 받지 않음", w.see("이상한 답", 30) and not any(a.endswith(PACK) for a, _ in hub.asked), w.text()); w.press("닫기"); w.press("닫기"); until(lambda: w.p.poll() is not None, 15)
    subprocess.run(["certutil", "-delstore", "Root", "karly-check"], capture_output=True); hub.reset()
    w = begin(exe); check("모르는 인증서면(중간에서 가로채는 곳) 받지 않음", w.see("안전하게 이어지지", 30) and not hub.asked, (w.text(), hub.asked)); w.shot("21-안전하지-않음"); w.press("닫기"); w.press("닫기"); until(lambda: w.p.poll() is not None, 15)
    subprocess.run(["certutil", "-addstore", "Root", str(hub.d / "ca.pem")], check=True, capture_output=True); check("그 모두 남는 것이 없음", not HERE.left(), HERE.left())


def away(exe):
    """처음부터 인터넷이 없음, 릴리스에 아직 파일이 없음, 받는 사이에 릴리스가 바뀜."""
    hub.off = True; w = Win([exe]); check("인터넷이 없어도 동의 화면은 뜸", w.see("설치할까요?") and "동의하고 설치" in w.buttons()); w.press("동의하고 설치"); check("동의하면 끊겼다고 말하고 기다림", w.see("끊겼어요", 30)); w.shot("22-처음부터-끊김")
    hub.off = False; check("이어지면 저절로 끝까지 함", w.see("설치 완료", 240), w.text()); w.press("나중에"); until(lambda: w.p.poll() is not None, 10); clean()
    hub.reset(); hub.files.pop(JSON); w = begin(exe); check("릴리스에 파일이 없으면 까닭과 다른 방법을 말함", w.see("지금은 받을 수 없어요", 30) and "다른 방법으로 받기" in w.buttons(), w.text()); w.shot("23-아직-없음"); w.close(); check("남는 것이 없음", not HERE.left(), HERE.left())
    hub.reset(); w = Win([exe]); w.see("MB를 받아요", 15); v = hub.version; t = json.loads(hub.real[JSON]); hub.version = "0.9.9"; t["version"] = "0.9.9"; hub.files[JSON] = json.dumps(t).encode()
    w.press("동의하고 설치"); time.sleep(4); check("그 사이 새 버전이 나왔으면 그것을 받음", any("v0.9.9" in a and a.endswith(PACK) for a, _ in hub.asked), hub.asked); hub.version = v; w.see("켜지지 않아요", 200); w.close(); clean()


def over(exe):
    """이미 깔려 있을 때: 같은 버전, 옛 버전, 인터넷 없음."""
    w = begin(exe); w.see("설치 완료", 240); w.press("나중에"); until(lambda: w.p.poll() is not None, 10)
    note = S.ROAM / "Karly/settings.json"; note.parent.mkdir(exist_ok=True); note.write_text('{"volume": 0.33}', encoding="utf-8")
    w = Win([exe]); check("같은 버전이 깔려 있으면 켜기부터 권하고 받지 않음", w.see("켜기만 하면 돼요", 15) and f"{S.APP} 켜기" in w.buttons(), w.text()); w.close()
    hub.off = True; w = Win([exe]); check("인터넷이 없어도 켤 수 있음", w.see("인터넷이 안 되는", 30) and f"{S.APP} 켜기" in w.buttons(), w.text()); w.shot("24-깔려-있고-끊김"); hub.off = False; check("이어지면 저절로 봄", w.see("켜기만 하면 돼요", 40), w.text()); w.close()
    t = json.loads(hub.real[JSON]); t["version"], v = "9.9.9", hub.version; hub.version = "9.9.9"; hub.files[JSON] = json.dumps(t).encode()
    w = Win([exe]); check("더 새 버전이 있으면 바꿀지 묻고 크기를 말함", w.see("9.9.9로 바꿀까요?", 15) and "MB를 받아요" in w.text() and "그대로 남아요" in w.text(), w.text()); w.shot("25-새-버전")
    was = HERE.exe.stat().st_ctime_ns; w.press("동의하고 바꾸기"); check("받은 앱의 버전이 말과 다르면 바꾸지 않음", w.see("켜지지 않아요", 240)); w.close(); check("쓰던 앱과 설정은 그대로", HERE.exe.stat().st_ctime_ns == was and "0.33" in note.read_text(encoding="utf-8") and not HERE.left(False), HERE.left(False))
    hub.version = v; clean()


def full(exe):
    d = Path(tempfile.mkdtemp()); vhd, script = d / "small.vhdx", d / "make.txt"
    script.write_text(f'create vdisk file="{vhd}" maximum=260 type=expandable\nselect vdisk file="{vhd}"\nattach vdisk\ncreate partition primary\nformat fs=ntfs quick\nassign letter=Q\n')
    subprocess.run(["diskpart", "/s", str(script)], capture_output=True)
    small = Place(Path("Q:/Local"), Path("Q:/Roaming"), Path("Q:/Temp"))
    for p in (small.local, small.roam, small.temp):
        p.mkdir(parents=True)
    w = begin(exe, small); check("자리가 모자라면 받기 전에 얼마나 비울지 말함", w.see("저장 공간이 모자라요", 60) and "MB" in w.text() and not any(a.endswith(PACK) for a, _ in hub.asked), (w.text(), hub.asked)); w.close(); check("남는 것이 없음", not small.left(), small.left())
    script.write_text(f'select vdisk file="{vhd}"\ndetach vdisk\n'); subprocess.run(["diskpart", "/s", str(script)], capture_output=True)


def korean(exe):
    u = Path("C:/Users/\ud64d \uae38\ub3d9"); who = Place(u / "AppData/Local", u / "AppData/Roaming", u / "AppData/Local/Temp")
    for p in (who.temp, who.link.parent, u / "Downloads"):
        p.mkdir(parents=True, exist_ok=True)
    mine = u / "Downloads/Karly-Music-Player (1).exe"; shutil.copy(exe, mine)
    with open(str(mine) + ":Zone.Identifier", "w", newline="") as f:
        f.write("[ZoneTransfer]\r\nZoneId=3\r\n")
    w = begin(mine, who); check("한글 이름의 다운로드 폴더에서 받아서 깔림", w.see("설치 완료", 240) and who.exe.exists(), w.text()); w.press("나중에"); until(lambda: w.p.poll() is not None, 10)
    marked = [str(f) for f in who.app.rglob("*") if f.is_file() and os.path.exists(str(f) + ":Zone.Identifier")]; check("깔린 파일에 '받은 파일' 표시가 없음", not marked, marked[:3])
    opens("거기에 깐 앱이 켜짐", who); check("거기서도 남김없이 지워짐", not clean(who), who.left())


def load(exe):
    """받는 동안의 부담(그래픽 카드가 없는 컴퓨터에서 재서 가장 나쁜 값)."""
    moving(True); hub.speed = 1_500_000; w = begin(exe); time.sleep(6); cores = os.cpu_count()
    out = []
    for _ in range(3):
        a, t = cpu(w.p.pid), time.time(); time.sleep(7); out.append((cpu(w.p.pid) - a) / (time.time() - t) * 100)
    mem = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {w.p.pid}).WorkingSet64"], capture_output=True, text=True).stdout.strip()
    print(f"  받는 동안: 코어 하나의 {', '.join(f'{x:.0f}%' for x in out)} (코어 {cores}개라 전체로는 {sum(out) / 3 / cores:.1f}%), 메모리 {int(mem or 0) / 1e6:.0f}MB", flush=True)
    hub.off = True; w.see("끊겼어요", 20); time.sleep(3); a, t = cpu(w.p.pid), time.time(); time.sleep(6); print(f"  끊겨서 멈춘 동안: 코어 하나의 {(cpu(w.p.pid) - a) / (time.time() - t) * 100:.0f}%", flush=True)
    w.press("닫기"); w.press("닫기"); until(lambda: w.p.poll() is not None, 15); check("남는 것이 없음", not HERE.left(), HERE.left())


def main() -> int:
    global hub
    if os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("빌드 컴퓨터에서만 돌려요")
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if "--shots" in a:
        i = a.index("--shots"); S.shots = Path(a[i + 1]).absolute(); S.shots.mkdir(exist_ok=True); del a[i:i + 2]
    dist = Path(a[0]).absolute()
    exe = dist / "Karly-Music-Player.exe"
    hub = Hub(dist)
    try:
        for name in a[1:] or ["fresh", "cancel", "resume", "wrong", "away", "over", "full", "korean", "load"]:
            print("==", name, flush=True)
            t = time.time()
            hub.reset()
            try:
                globals()[name](exe)
            except BaseException as e:
                import traceback
                check(name, False, traceback.format_exc() if not isinstance(e, SystemExit) else e)
            print(f"   {time.time() - t:.0f}초", flush=True)
            subprocess.run(["taskkill", "/F", "/IM", "Karly-Music-Player*"], capture_output=True)
    finally:
        hub.close()
    print("RESULT", "FAIL" if S.bad else "OK", S.bad)
    return 1 if S.bad else 0


if __name__ == "__main__":
    sys.exit(main())
