"""맥의 작은 설치 파일이 받아서 까는지. 빌드 컴퓨터에서만(hosts, 믿는 인증서, /Applications, ~/Library를 건드림).
  python3 packaging/check_small_mac.py "묶은 폴더(dist)" [--shots 폴더] [이름…]     이름: look fresh cancel resume wrong away over full race home marked load
가짜 GitHub(fake_github.py)에서 받게 하고, 설치 파일은 손대지 않은 그대로를 씀. 창은 손쉬운 사용으로 읽고 누름(check_ax.swift)."""
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fake_github import HOSTS, Hub                                                                       # noqa: E402

CHIP = "apple" if platform.machine() == "arm64" else "intel"
ZIP, JSON, PACK = (f"Karly-Music-Player-mac-{CHIP}.{x}" for x in ("zip", "json", "pack"))
NAME, LIB = "Karly Music Player", Path.home() / "Library"                                             # 파일 이름. 화면의 이름은 name.json
NAMES = json.loads((HERE.parent / "karly_app/name.json").read_text(encoding="utf-8"))
APPS = [Path("/Applications"), Path.home() / "Applications"]
APP, GOT, DATA, LOG = APPS[0] / f"{NAME}.app", LIB / "Caches/Karly/setup", LIB / "Application Support/Karly", LIB / "Logs/Karly/karly.log"
TMP = Path(tempfile.gettempdir())
bad, shots, hub, ax = [], None, None, None


def check(name, ok, detail=""):
    print("통과" if ok else "실패", name, "" if ok else str(detail)[-2500:], flush=True)
    if not ok:
        bad.append(name)
    return bool(ok)


def until(what, seconds=30, every=0.2):
    end = time.time() + seconds
    while not (r := what()) and time.time() < end:
        time.sleep(every)
    return r


def left(app=True):
    """남은 것. app이 False면 앱과 앱의 설정 폴더는 있어도 됨."""
    out = subprocess.run(["find", *(str(p) for p in LIB.iterdir() if p.name not in ("Android", "Developer")), *map(str, APPS), str(TMP), "-maxdepth", "3", "-iname", "*karly*", "-prune"], capture_output=True, text=True).stdout.split("\n")[:-1]
    fine = [str(APP), str(DATA), str(LIB / "Logs/Karly"), str(LIB / "Caches/Karly"), *(str(p) for p in LIB.rglob("com.karly.player*"))] if not app else []
    # 임시 폴더의 com.karly.player는 맥이 앱의 자리로 만들어 두고 스스로 비우는 것
    return [p for p in out if p not in fine and "DiagnosticReports" not in p and not (p.startswith(str(TMP)) and p.endswith("com.karly.player"))] + ([str(GOT)] if GOT.exists() else [])


def pids(what=f"{NAME}.app/Contents/MacOS"):
    return subprocess.run(["pgrep", "-f", what], capture_output=True, text=True).stdout.split()


def clean():
    for p in pids():
        subprocess.run(["kill", "-9", p])
    subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/com.karly.player.discord"], capture_output=True)
    time.sleep(0.5)
    for p in [*(a / n for a in APPS for n in (f"{NAME}.app", f"{NAME}.karly-new.app", f"{NAME}.karly-old.app")), LIB / "LaunchAgents/com.karly.player.discord.plist", *map(Path, left())]:
        subprocess.run(["rm", "-rf", str(p)])


class Win:
    def __init__(self, exe):
        self.p = p = subprocess.Popen([str(exe)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.pid = p.pid
        if not until(lambda: self.look()["texts"], 40, 0.1):
            raise SystemExit(f"창이 안 뜸: {self.p.poll()}")

    def ask(self, *a):
        ax.stdin.write("\t".join(map(str, a)) + "\n")
        ax.stdin.flush()
        return json.loads(ax.stdout.readline())

    def look(self):
        return self.ask("look", self.pid)

    def text(self):
        return " ".join(self.look()["texts"]).replace("\n", " ")

    def buttons(self):
        return self.look()["buttons"]

    def see(self, words, seconds=30):
        if until(lambda: words in self.text(), seconds):
            return True
        print("  보이는 글:", self.text(), flush=True)
        if "기록 복사" in self.buttons():                  # 설치 파일이 적어 둔 까닭
            self.press("기록 복사")
            time.sleep(0.5)
            print(subprocess.run(["pbpaste"], capture_output=True, env={**os.environ, "LANG": "en_US.UTF-8"}).stdout.decode("utf-8", "replace"), flush=True)
        return False

    def press(self, name):
        # 닫는 단추를 누르면 답하기 전에 끝남
        # 바쁜 맥은 눌러 놓고도 못 눌렀다고 답할 때가 있음: 있던 단추가 누른 뒤에 사라졌으면 눌린 것
        had = until(lambda: name in self.buttons() or self.p.poll() is not None, 15)
        return until(lambda: self.ask("press", self.pid, name)["done"] or self.p.poll() is not None or had and name not in self.buttons(), 15) or check(f"'{name}' 단추가 있음", False, self.look())

    def percent(self):
        t = [x for x in self.look()["texts"] if x.endswith("%")]
        return int(t[0][:-1]) if t else -1

    def shot(self, name):
        if shots:
            time.sleep(0.5)
            subprocess.run(["screencapture", "-x", "-o", "-l", str(self.look()["id"]), str(shots / f"{name}.png")])

    def film(self, name, seconds):
        """진짜 화면을 찍은 영상. 그동안 다른 일을 하려면 돌려받은 것을 나중에 기다림."""
        if not shots:
            return None
        for p in subprocess.run(["pgrep", "-x", "UserNotificationCenter"], capture_output=True, text=True).stdout.split():      # 검사용 서버(Python) 때문에 맥이 묻는 창이 가리지 않게
            print("  맥이 묻던 창:", self.ask("look", p)["texts"][:1], self.ask("press", p, "Don\u2019t Allow")["done"], flush=True)
        time.sleep(1)
        b = self.look()["box"]
        return subprocess.Popen(["screencapture", "-x", "-v", f"-V{seconds}", f"-R{int(b['X'])},{int(b['Y'])},{int(b['Width'])},{int(b['Height'])}", str(shots / f"{name}.mov")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def gone(self, seconds=15):
        return until(lambda: self.p.poll() is not None, seconds)


def begin(exe, agree="동의하고 설치"):
    w = Win(exe)
    w.press(agree)
    return w


def got():
    return max([f.stat().st_size for f in GOT.glob("*.part")] or [0]) if GOT.exists() else 0


def log():
    return LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() else ""


def opened(name):
    ok = until(lambda: "화면이 떴어요" in log(), 90)
    time.sleep(2)
    return check(name, ok and not any(x in log() for x in (" ERROR ", " CRITICAL ", "Traceback")), log())


def wiped():
    """앱의 '모두 지우고 닫기'와 같은 길(앱이 자기를 휴지통으로 옮김)은 check_first_mac.py가 봄. 여기서는 앱이 제 것을 지우는지."""
    for p in pids():
        subprocess.run(["kill", p])
    until(lambda: not pids(), 15)
    subprocess.run([str(APP / "Contents/MacOS" / NAME), "--uninstall-data", "--yes"], capture_output=True, timeout=90)
    shutil.rmtree(APP, ignore_errors=True)
    time.sleep(1)
    return left()


def cut(w):
    w.press("닫기 단추")
    w.press("닫기 단추")
    return w.gone()


# ------------------------------------------------------------------------------------------------ 검사들
def look(exe):
    hub.speed = len(hub.real[PACK]) / 24
    w = Win(exe); time.sleep(2); w.shot("01-동의"); w.press("부품과 라이선스 자세히"); w.shot("01-부품"); w.press("돌아가기")
    w.press("동의하고 설치"); f = w.film("움직임", 22); time.sleep(2); w.shot("02-받는-중"); time.sleep(8); w.shot("03-받는-중-둘째")
    hub.off = True; w.see("끊겼어요", 15); w.shot("04-끊김"); time.sleep(2); hub.off = False; w.see("다운로드 중", 20); w.shot("05-다시"); w.press("설치 취소"); w.shot("06-취소할까"); w.press("계속하기")
    if f: f.wait(60)
    hub.speed = 0; until(lambda: "설치 중" in w.text(), 60, 0.05); w.shot("07-설치-중"); f = w.film("끝", 30); w.see("설치 완료", 120); time.sleep(3); w.shot("08-끝")
    if f: f.wait(60)
    w.press("나중에"); w.gone(); clean()
    w = Win(exe); w.press("동의 안 해요"); time.sleep(1); w.shot("09-안-함"); w.press("닫기"); w.gone(); clean()


def fresh(exe):
    t = time.time(); w = Win(exe); print(f"  창이 뜨기까지 {time.time() - t:.1f}초", flush=True)
    check("동의 화면이 바로 뜨고 무엇을 받는지 말함", w.see("GitHub에서") and all(x in w.text() for x in ("설치할까요?", "FFmpeg", "yt-dlp", "WebKit", "모두 지우고 닫기")), w.text())
    check("받을 크기를 알게 되면 보여 줌", w.see(f"{(len(hub.real[PACK]) + 500000) // 1000000}MB를 받아요", 15), w.text())
    w.press("부품과 라이선스 자세히"); check("부품 자세히", w.see("GPL")); w.press("돌아가기")
    mine = [p for p in left() if "com.karly.setup" not in p]; check("동의하기 전에는 아무것도 안 남기고 짐도 안 받음", not mine and not any(PACK in a for a, _ in hub.asked), mine)
    w.press("동의 안 해요"); check("동의 안 하면 안 깔았다고 말함", w.see("설치하지 않았어요")); subprocess.run(["pkill", "Safari"]); w.press("닫기"); w.gone(); check("그때 남는 것이 없음", until(lambda: not left(), 5), left())
    w = begin(exe); t = time.time()
    if not check("받아서 깔림", w.see("설치 완료", 240) and APP.exists(), w.text()):
        return
    print(f"  동의부터 끝까지 {time.time() - t:.0f}초(이 컴퓨터 안에서 받음)", flush=True)
    check("받은 것은 바로 지움", not GOT.exists()); w.press(f"{NAMES['short']} 시작하기"); opened("시작하기로 앱이 뜨고 기록에 오류가 없음"); check("앱이 동의를 또 묻지 않음", "동의를 물음" not in log(), log()); check("설치 창은 닫힘", w.gone())
    rows = {n: (s, h) for n, s, h, *_ in json.loads(hub.real[JSON])["files"]}
    have = {p.relative_to(APP).as_posix() for p in APP.rglob("*") if p.is_symlink() or p.is_file()}; check("깔린 파일이 부품표와 같음", have == set(rows), have ^ set(rows))
    check("서명이 맞고 받은 파일 표시가 없음", subprocess.run(["codesign", "--verify", "--deep", str(APP)]).returncode == 0 and "quarantine" not in subprocess.run(["xattr", "-lr", str(APP)], capture_output=True, text=True).stdout)
    check("앱이 지우면 남는 것이 없음", not wiped(), left())


def cancel(exe):
    hub.speed = 4_000_000
    w = begin(exe); until(lambda: got() > 6_000_000, 30); w.press("설치 취소"); check("취소할지 한 번 물음", w.see("모두 지워요") and got() > 0); a = got(); time.sleep(1.5); check("묻는 동안에도 계속 받음", got() > a)
    w.press("계속하기"); check("계속하기면 그대로", w.see("이어받아요") and w.p.poll() is None); w.press("설치 취소"); w.press("취소하고 지우기"); check("취소하면 멈춤", w.see("그만뒀어요")); w.press("닫기"); w.gone(); check("남는 것이 없음", not left(), left())
    w = begin(exe); until(lambda: got() > 3_000_000, 30); w.press("닫기 단추"); check("받는 중에 X를 누르면 먼저 물음", w.see("모두 지워요") and w.p.poll() is None); w.press("닫기 단추"); check("한 번 더 누르면 지우고 닫힘", w.gone() and not left(), left())
    hub.speed = 0; w = begin(exe); until(lambda: "놓고 있어요" in w.text(), 60, 0.02); w.press("설치 취소"); w.press("취소하고 지우기"); check("넣는 중에 취소하면 멈춤", w.see("그만뒀어요", 30)); w.press("닫기"); w.gone(); check("그때도 남는 것이 없음", not left(), left())


def resume(exe):
    n = len(hub.real[PACK]); hub.speed = 6_000_000
    w = begin(exe); until(lambda: got() > n * .3, 60); hub.off = True; check("끊기면 말함", w.see("끊겼어요", 20) and w.see("저절로 이어받아요"), w.text()); a = got(); time.sleep(6); check("끊긴 동안 그대로 기다림", got() == a and w.p.poll() is None)
    hub.asked.clear(); hub.off = False; check("이어지면 저절로 다시 받음", w.see("다운로드 중", 30)); first = lambda: next((r for p, r in hub.asked if p.startswith(HOSTS[2]) and p.endswith(PACK)), None)      # noqa: E731
    r = first(); check("받던 글자부터 이어 받음", r and int(r[6:].split("-")[0]) >= a - 1, (r, a))
    until(lambda: got() > n * .6, 60); w.p.kill(); w.p.wait(); a = got(); check("컴퓨터가 갑자기 꺼지면 받던 것이 남음", a > n * .5); hub.asked.clear()
    w = begin(exe); until(first, 20); r = first(); check("다시 열면 거기서부터(끝 1MB만 다시)", r and a - (1 << 20) - 1 <= int(r[6:].split("-")[0]) <= a, (r, a))
    hub.speed = 0; check("그대로 깔림", w.see("설치 완료", 240), w.text()); w.press("나중에"); w.gone(); subprocess.run(["open", str(APP)]); opened("이어 받은 앱이 켜짐"); check("지우면 남는 것이 없음", not wiped(), left()); clean()
    hub.speed = 6_000_000; hub.stop_at = n // 2; w = begin(exe); until(lambda: got() >= n // 2 - (1 << 17), 60); time.sleep(3); hub.stop_at = None; hub.code = 503; check("GitHub이 잠깐 안 되는 것도 기다림", w.see("답하지 않아요", 30), w.text()); hub.code = 0; hub.speed = 0; check("되면 이어서 끝냄", w.see("설치 완료", 240)); w.press("나중에"); w.gone(); clean()
    w = begin(exe); w.see("놓고 있어요", 60); w.p.kill(); w.p.wait(); check("푸는 중에 꺼지면 임시 폴더에만 남음", not APP.exists() and list(TMP.glob("KarlySetup-*")), left()); w = begin(exe); check("다시 하면 깔리고 그것도 치움", w.see("설치 완료", 240) and not list(TMP.glob("KarlySetup-*")), left()); w.press("나중에"); w.gone(); clean()


def wrong(exe):
    p = hub.real[PACK]; hub.files[PACK] = p[:-9000] + bytes([p[-9000] ^ 1]) + p[-8999:]
    w = begin(exe); check("짐이 한 글자라도 다르면 한 번 더 받아 보고 멈춤", w.see("원래 파일과 달라요", 120) and sum(a.startswith(HOSTS[2]) and a.endswith(PACK) for a, _ in hub.asked) == 2, (w.text(), hub.asked)); w.press("닫기"); w.gone(); check("그때 남는 것이 없음", not left(), left())
    for name, to in (("GitHub 밖으로 넘기면", "https://example.com/x"), ("https가 아니면", f"http://{HOSTS[2]}/x")):
        hub.reset(); hub.go = to; w = begin(exe); check(f"{name} 안 받음", w.see("이어지지 않아요", 30) and not got(), w.text()); cut(w)
    for name, x in (("깨진 표", b"{"), ("버전이 이상한 표", hub.real[JSON].replace(f'"version":"{hub.version}"'.encode(), b'"version":"../../x"'))):
        hub.reset(); hub.files[JSON] = x; w = begin(exe); check(f"{name}면 받지 않음", w.see("이상한 답", 30) and not any(a.endswith(PACK) for a, _ in hub.asked), w.text()); cut(w)
    # 지문은 맞는데 안이 나쁜 짐: 앱 밖에 쓰려는 이름, 밖을 가리키는 링크
    import hashlib, lzma, struct                                                                         # noqa: E401
    for name, rows in (("앱 밖에 쓰려는 짐", [("../../밖", 0o100644, b"x")]), ("밖을 가리키는 링크가 든 짐", [("Contents/a", 0o120755, b"../../../../../etc")]), ("목록과 다른 짐", [("Contents/a", 0o100644, None)])):
        head = "".join(f"{len(d or b'x')}\t{hashlib.sha256(d or b'y').hexdigest()}\t{m:o}\t{n}\n" for n, m, d in rows).encode(); f = b"KPK2" + struct.pack("<I", len(head)) + head + lzma.compress(b"".join(d or b"x" for *_, d in rows), check=lzma.CHECK_CRC32)
        t = json.loads(hub.real[JSON]); t["setup"]["pack"].update(size=len(f), sha256=hashlib.sha256(f).hexdigest()); hub.reset(); hub.files[PACK] = f; hub.files[JSON] = json.dumps(t).encode()
        w = begin(exe); check(f"{name}은 안 놓음", w.see("온전하지 않아요", 40) and not APP.exists(), w.text()); w.press("닫기"); w.gone()
    hub.trust(False); hub.reset(); time.sleep(1); w = begin(exe); check("모르는 인증서면(중간에서 가로채는 곳) 받지 않음", w.see("안전하게 이어지지", 30) and not hub.asked, (w.text(), hub.asked)); cut(w); hub.trust(True); check("그 모두 남는 것이 없음", not left(), left())


def away(exe):
    hub.off = True; w = Win(exe); check("인터넷이 없어도 동의 화면은 뜸", w.see("설치할까요?") and "동의하고 설치" in w.buttons()); w.press("동의하고 설치"); check("동의하면 끊겼다고 말하고 기다림", w.see("끊겼어요", 30)); hub.off = False; check("이어지면 저절로 끝까지 함", w.see("설치 완료", 240), w.text()); w.press("나중에"); w.gone(); clean()
    hub.reset(); hub.files.pop(JSON); w = begin(exe); check("릴리스에 파일이 없으면 까닭과 다른 방법을 말함", w.see("지금은 받을 수 없어요", 30) and "다른 방법으로 받기" in w.buttons(), w.text()); w.press("닫기"); w.gone(); check("남는 것이 없음", not left(), left())


def over(exe):
    """이미 깔려 있을 때: 같은 버전, 켜 둔 채로, 옛 앱, 인터넷 없음."""
    w = begin(exe); w.see("설치 완료", 240); w.press(f"{NAMES['short']} 시작하기"); opened("앱이 켜짐"); (DATA / "settings.json").write_text('{"volume": 0.33, "discord_start": false}', encoding="utf-8")
    v = subprocess.run(["plutil", "-extract", "CFBundleShortVersionString", "raw", str(APP / "Contents/Info.plist")], capture_output=True, text=True).stdout.strip()
    if v == "0.0.0": subprocess.run(["plutil", "-replace", "CFBundleShortVersionString", "-string", hub.version, str(APP / "Contents/Info.plist")])      # 0.2.3까지의 앱으로 시험할 때
    w = Win(exe); check("같은 버전이면 켜기부터 권함", w.see("켜기만 하면 돼요", 15) and f"{NAMES['short']} 켜기" in w.buttons(), w.text()); w.press("다시 깔기"); check("켜져 있는 것을 앎", w.see("앱을 끌게요"), w.text()); old = pids(); w.press("동의하고 바꾸기"); check("켜 둔 채로 다시 깔림", w.see("설치 완료", 240), w.text()); check("켜져 있던 앱은 끝남", not set(old) & set(pids()), (old, pids()))
    check("설정은 그대로", "0.33" in (DATA / "settings.json").read_text(encoding="utf-8")); check("옛 앱이나 임시 폴더가 안 남음", not left(False), left(False)); LOG.unlink(missing_ok=True); w.press(f"{NAMES['short']} 시작하기"); opened("새 앱이 켜짐"); w.gone()
    for p in pids(): subprocess.run(["kill", "-9", p])
    subprocess.run(["plutil", "-replace", "CFBundleShortVersionString", "-string", "0.0.0", str(APP / "Contents/Info.plist")]); hub.off = True; w = Win(exe); check("인터넷이 없어도 켤 수 있음", w.see("인터넷이 안 되는", 40) and f"{NAMES['short']} 켜기" in w.buttons(), w.text()); hub.off = False; check("버전을 모르는 옛 앱이면 바꿀지 물음", w.see(f"{hub.version}{'으로' if hub.version[-1] in '036' else '로'} 바꿀까요?", 40) and "그대로 남아요" in w.text(), w.text()); w.press("닫기 단추"); w.gone()
    t = json.loads(hub.real[JSON]); t["version"], v = "9.9.9", hub.version; hub.version = "9.9.9"; hub.files[JSON] = json.dumps(t).encode(); was = APP.stat().st_ino
    w = Win(exe); w.see("9.9.9로 바꿀까요?", 15); w.press("동의하고 바꾸기"); check("받은 앱의 버전이 말과 다르면 바꾸지 않음", w.see("켜지지 않아요", 240)); w.press("닫기"); w.gone(); check("쓰던 앱과 설정은 그대로", APP.stat().st_ino == was and "0.33" in (DATA / "settings.json").read_text(encoding="utf-8") and not left(False), left(False)); hub.version = v; clean()


def full(exe):
    """받을 자리가 모자람: 부품표가 말하는 크기를 디스크보다 크게."""
    t = json.loads(hub.real[JSON]); t["setup"]["sizes"]["all"] = 9 << 40; hub.files[JSON] = json.dumps(t).encode()
    w = begin(exe); check("자리가 모자라면 받기 전에 말함", w.see("저장 공간이 모자라요", 60) and not any(a.endswith(PACK) for a, _ in hub.asked), (w.text(), hub.asked)); w.press("닫기"); w.gone(); check("남는 것이 없음", not left(), left())


def race(exe):
    """받고 푸는 동안 앱이 켜짐: 앱이 받던 것이나 푼 것을 치우면 안 됨."""
    w = begin(exe); w.see("설치 완료", 240); w.press("나중에"); w.gone()
    hub.speed = 3_000_000; w = Win(exe); until(lambda: any(b in w.buttons() for b in ("다시 깔기", "동의하고 바꾸기")), 20)
    if "다시 깔기" in w.buttons(): w.press("다시 깔기")
    w.press("동의하고 바꾸기"); until(lambda: got() > 5_000_000, 30); subprocess.run(["open", str(APP)]); opened("받는 동안 앱이 켜짐"); time.sleep(6); a = got(); check("앱이 받던 것을 안 치움", a > 5_000_000, a)
    hub.speed = 0; check("그대로 깔리고 앱은 꺼짐", w.see("설치 완료", 240) and not pids(), (w.text(), pids())); w.press("나중에"); w.gone(); check("남은 것이 없음", not left(False), left(False)); clean()
    hub.speed = 6_000_000; w = begin(exe); until(lambda: got() > 5_000_000, 30); w.p.kill(); w.p.wait(); check("받다 꺼지면 남음", got() > 0); subprocess.run(["ditto", "-x", "-k", str(DIST / ZIP), "/tmp/old-one"]); shutil.move(str(next(Path("/tmp/old-one").glob("*/*.app"))), APP); shutil.rmtree("/tmp/old-one")
    DATA.mkdir(parents=True, exist_ok=True); (DATA / "settings.json").write_text('{"volume": 0.33, "discord_start": false}', encoding="utf-8")      # 쓰던 사람. 처음이면 동의를 묻는 동안 앱이 아무것도 안 건드림
    subprocess.run(["open", str(APP)]); opened("그 뒤에 앱이 켜짐"); check("앱이 버려진 것을 치움", until(lambda: not GOT.exists(), 30) or os.environ.get("OLD_APP"), left(False)); clean()


def home(exe):
    """응용 프로그램 폴더에 못 쓰는 계정: 내 폴더 안의 응용 프로그램 폴더에 깖."""
    mode = oct(APPS[0].stat().st_mode & 0o7777)[2:]; subprocess.run(["sudo", "chmod", "755", "/Applications"]); own = APPS[0].stat().st_uid == os.getuid()
    try:
        if own: return print("  이 계정이 폴더의 주인이라 못 봄", flush=True)
        w = begin(exe); check("내 폴더에 깔림", w.see("설치 완료", 240) and (APPS[1] / f"{NAME}.app").exists() and not APP.exists(), w.text()); w.press(f"{NAMES['short']} 시작하기"); opened("거기서 켜짐"); w.gone()
    finally:
        subprocess.run(["sudo", "chmod", mode, "/Applications"]); clean()


def marked(exe):
    """친구들처럼: 브라우저로 받은 표시가 붙은 zip을 풀어 파인더가 여는 길로 켬. '그래도 열기'를 누른 뒤의 모양은 표시에 허락 자국을 더해 흉내 냄(이 컴퓨터에서만)."""
    d = Path.home() / "Downloads/karly 시험"; shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True); subprocess.run(["ditto", "-x", "-k", str(DIST / "Karly-Music-Player-mac.zip"), str(d)], check=True); a = next(d.glob("*.app"))
    subprocess.run(["xattr", "-w", "com.apple.quarantine", f"0083;{int(time.time()):x};Safari;", str(a)]); print("  맥의 판단:", subprocess.run(["spctl", "-a", "-vv", str(a)], capture_output=True, text=True).stderr.strip().replace("\n", " / "), flush=True)
    subprocess.run(["xattr", "-w", "com.apple.quarantine", f"01e3;{int(time.time()):x};Safari;", str(a)]); subprocess.run(["open", str(a)]); p = until(lambda: pids(r"[.]app/Contents/MacOS/Setup$"), 25)
    if not p:
        subprocess.run(["screencapture", "-x", str(shots / "30-막힘.png")]) if shots else None; subprocess.run(["pkill", "-f", r"[.]app/Contents/MacOS/Setup$"]); shutil.rmtree(d, ignore_errors=True); return print("  이 컴퓨터에서는 허락 자국만으로 안 열려서 못 봄", flush=True)
    w = Win.__new__(Win); w.p = subprocess.Popen(["/bin/sh", "-c", f"while kill -0 {p[0]} 2>/dev/null; do sleep 0.2; done"]); w.pid = int(p[0]); print("  켜진 자리:", subprocess.run(["ps", "-o", "comm=", "-p", p[0]], capture_output=True, text=True).stdout.strip(), flush=True)
    check("받은 표시가 있어도 창이 뜸", until(lambda: "설치할까요?" in w.text(), 30), w.look()); w.press("동의하고 설치"); check("받아서 깔림", w.see("설치 완료", 240), w.text()); w.press(f"{NAMES['short']} 시작하기"); opened("앱이 더 묻지 않고 켜짐"); check("깔린 앱에는 받은 표시가 없음", "quarantine" not in subprocess.run(["xattr", "-lr", str(APP)], capture_output=True, text=True).stdout)
    shutil.rmtree(d, ignore_errors=True); check("지우면 남는 것이 없음", not wiped(), left()); clean()


def load(exe):
    """받는 동안의 부담."""
    def used(pid): t = subprocess.run(["ps", "-o", "time=", "-p", str(pid)], capture_output=True, text=True).stdout.strip().replace("-", ":").split(":"); return sum(float(x) * 60 ** i for i, x in enumerate(reversed(t)))
    server = subprocess.run(["pgrep", "WindowServer"], capture_output=True, text=True).stdout.split()[0]
    hub.speed = 1_500_000; w = begin(exe); time.sleep(5); a, s, t = used(w.p.pid), used(server), time.time(); time.sleep(20); d = time.time() - t
    mem = subprocess.run(["ps", "-o", "rss=", "-p", str(w.p.pid)], capture_output=True, text=True).stdout.strip(); print(f"  받는 동안: 코어 하나의 {(used(w.p.pid) - a) / d * 100:.0f}%, 맥이 화면을 그리는 데 {(used(server) - s) / d * 100:.0f}% (코어 {os.cpu_count()}개), 메모리 {int(mem) / 1000:.0f}MB", flush=True); cut(w); check("남는 것이 없음", not left(), left())


def main() -> int:
    global hub, ax, shots, DIST
    if os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("빌드 컴퓨터에서만 돌려요")
    sys.stdout.reconfigure(encoding="utf-8"); a = sys.argv[1:]
    if "--shots" in a:
        i = a.index("--shots"); shots = Path(a[i + 1]).absolute(); shots.mkdir(exist_ok=True); del a[i:i + 2]
    DIST = Path(a[0]).absolute(); d = Path(tempfile.mkdtemp(prefix="ch-", dir="/tmp"))
    subprocess.run(["swiftc", "-O", str(HERE / "check_ax.swift"), "-o", str(d / "ax")], check=True); subprocess.run(["ditto", "-x", "-k", str(DIST / "Karly-Music-Player-mac.zip"), str(d)], check=True)
    # 빌드 맥은 '동작 줄이기'가 켜져 있어서, 그대로 두면 레코드도 바늘도 안 움직이고 부담도 가볍게 나옴
    subprocess.run(["defaults", "write", "com.apple.universalaccess", "reduceMotion", "-bool", "false"]); subprocess.run(["killall", "cfprefsd"]); time.sleep(2)
    exe = next(d.glob("*.app")) / "Contents/MacOS/Setup"; ax = subprocess.Popen([str(d / "ax")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    ax.stdin.write("ok\n"); ax.stdin.flush(); can = json.loads(ax.stdout.readline()); check("움직임이 켜진 맥에서 봄", can["ok"] and not can["still"], can); print("손쉬운 사용:", can, "/ 작은 파일", (DIST / "Karly-Music-Player-mac.zip").stat().st_size, "/ 짐", (DIST / PACK).stat().st_size, flush=True)
    clean(); hub = Hub(DIST, JSON, PACK)
    try:
        for name in a[1:] or ["fresh", "cancel", "resume", "wrong", "away", "over", "full", "race", "home", "marked", "load"]:
            print("==", name, flush=True); t = time.time(); hub.reset()
            try:
                globals()[name](exe)
            except BaseException as e:
                import traceback
                check(name, False, traceback.format_exc() if not isinstance(e, SystemExit) else e)
                clean()
            print(f"   {time.time() - t:.0f}초", flush=True); subprocess.run(["pkill", "-9", "-f", str(exe)])
    finally:
        hub.close()
    print("RESULT", "FAIL" if bad else "OK", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
