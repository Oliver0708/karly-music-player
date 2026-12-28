"""다 들어 있는 윈도우 설치 파일(Karly-Music-Player-full.exe)을 친구들처럼 눌러 가며 봄. 빌드 컴퓨터에서만(설치 폴더, Karly 설정, 레지스트리를 건드림). pythonnet이 있어야 함.
  python packaging/check_setup.py "exe" [--shots 폴더] [이름…]        이름을 주면 그 검사만 (fresh over old cut full korean remove view2, 깔기만 하는 put)
받아서 까는 작은 설치 파일은 check_small.py가 봄. 창의 단추는 화면을 읽는 프로그램(UI Automation)이 누르는 방법으로 누름."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from pathlib import Path

import clr
sys.path.append(os.environ["SystemRoot"] + r"\Microsoft.NET\Framework64\v4.0.30319\WPF")
for a in ("UIAutomationClient", "UIAutomationTypes", "System.Drawing", "System.Windows.Forms", "WindowsBase"):
    clr.AddReference(a)
from System.Diagnostics import FileVersionInfo                                                          # noqa: E402
from System.Drawing import Bitmap, Graphics, Imaging, Size                                              # noqa: E402
from System.Windows.Automation import AutomationElement as El, ControlType, InvokePattern, PropertyCondition, TreeScope, Condition      # noqa: E402

FILE = "Karly Music Player"                # 파일 이름. 보이는 이름은 name.json
NAMES = json.loads((Path(__file__).resolve().parent.parent / "karly_app/name.json").read_text(encoding="utf-8")); APP = NAMES["short"]
RUN, LIST = r"Software\Microsoft\Windows\CurrentVersion\Run", r"Software\Microsoft\Windows\CurrentVersion\Uninstall\KarlyMusicPlayer"
VIEW2 = r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
LOCAL, ROAM = Path(os.environ["LOCALAPPDATA"]), Path(os.environ["APPDATA"])
bad = []
shots = None


class Place:
    """설치되는 자리. 다른 사용자인 척할 때는 환경 변수를 바꿔서 줌."""
    def __init__(self, local=LOCAL, roam=ROAM, temp=None):
        self.local, self.roam, self.temp = local, roam, temp or Path(tempfile.gettempdir())
        self.app, self.exe = local / "Programs" / FILE, local / "Programs" / FILE / f"{FILE}.exe"
        self.link = roam / f"Microsoft/Windows/Start Menu/Programs/{NAMES['name']}.lnk"; self.olds = [self.link.with_name(f"{n}.lnk") for n in NAMES["before"]]
        self.env = {**os.environ, "LOCALAPPDATA": str(local), "APPDATA": str(roam), "TEMP": str(self.temp), "TMP": str(self.temp)}

    def left(self, app=True):
        """남은 것. app이 False면 설치 폴더와 바로가기는 있어도 됨."""
        side = [p for p in self.app.parent.glob(f"{FILE}*") if p != self.app] if self.app.parent.exists() else []
        some = [*side, *self.temp.glob("KarlySetup-*"), *([self.app, self.link, *self.olds, self.roam / "Karly", self.local / "Karly"] if app else [])]
        return [str(p) for p in some if p.exists()] + ([LIST] if app and value(LIST, "DisplayName") else []) + ([RUN] if app and value(RUN, FILE) else [])


HERE = Place()


def value(key, name, root=winreg.HKEY_CURRENT_USER):
    try:
        with winreg.OpenKey(root, key) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


def check(name, ok, detail=""):
    print("통과" if ok else "실패", name, "" if ok else str(detail)[-2500:], flush=True)
    if not ok:
        bad.append(name)
    return bool(ok)


def until(what, seconds=30, every=0.25):
    end = time.time() + seconds
    while True:
        if got := what():
            return got
        if time.time() > end:
            return got
        time.sleep(every)


class Win:
    def __init__(self, cmd, place=HERE, title="설치"):
        self.p = subprocess.Popen(cmd if isinstance(cmd, str) else [str(x) for x in cmd], env=place.env, cwd=str(place.temp))
        names = [f"{n} {title}" for n in (NAMES["name"], *NAMES["before"])]      # 옛 설치 파일의 창은 옛 이름
        self.w = until(lambda: next((w for n in names if (w := El.RootElement.FindFirst(TreeScope.Children, PropertyCondition(El.NameProperty, n)))), None), 40)
        if not self.w:
            raise SystemExit(f"창이 안 뜸: {cmd} 끝난 값 {self.p.poll()}")

    def all(self):
        try:
            return [(e.Current.ControlType, str(e.Current.Name), e) for e in self.w.FindAll(TreeScope.Descendants, Condition.TrueCondition)]
        except Exception:                                # 화면이 바뀌는 순간
            return []

    def text(self):
        return " ".join(n for t, n, _ in self.all() if t == ControlType.Text).replace("\n", " ")

    def buttons(self):
        return [n for t, n, _ in self.all() if t == ControlType.Button]

    def see(self, words, seconds=30):
        got = until(lambda: next((x for x in [self.text()] if words in x), "") or ("기록 복사" in self.buttons() and self.text()), seconds)      # 안 됐다는 화면이면 더 안 기다림
        if got and words in got:
            return True
        print("  보이는 글:", self.text(), flush=True)
        if "기록 복사" in self.buttons():                  # 설치 파일이 적어 둔 까닭
            self.press("기록 복사"); time.sleep(1)
            print(subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"], capture_output=True, timeout=60).stdout.decode("utf-8", "replace"), flush=True)
        return False

    def press(self, name):
        b = until(lambda: next((e for t, n, e in self.all() if t == ControlType.Button and n == name and e.Current.IsEnabled), None), 15)
        if not b:
            return check(f"'{name}' 단추가 있음", False, self.text())
        b.GetCurrentPattern(InvokePattern.Pattern).Invoke()
        return True

    def shot(self, name):
        if shots:
            time.sleep(0.4)
            r = self.w.Current.BoundingRectangle
            b = Bitmap(int(r.Width), int(r.Height))
            Graphics.FromImage(b).CopyFromScreen(int(r.X), int(r.Y), 0, 0, Size(b.Width, b.Height))
            b.Save(str(shots / f"{name}.png"), Imaging.ImageFormat.Png)

    def close(self):
        if self.p.poll() is None:
            self.press("닫기")
        until(lambda: self.p.poll() is not None, 15)
        return self.p.poll()


def install(exe, place=HERE, agree="동의하고 설치", end="나중에"):
    w = Win([exe], place)
    if "다시 깔기" in w.buttons():
        w.press("다시 깔기")
    if not w.press(agree):
        w.close()
        return False
    ok = until(lambda: "다 됐어요" in w.text() or "설치 완료" in w.text() or "기록 복사" in w.buttons(), 240) and "다 됐어요" in w.text() or w.see("설치 완료", 5)      # 앞의 것은 0.2.2와 0.2.3의 설치 파일
    if ok:
        w.press(until(lambda: next((b for b in (end, "나중에 켜기") if b in w.buttons()), None), 15) or end)      # 버튼은 조금 뒤에 올라옴. 뒤의 이름은 0.2.2와 0.2.3의 것
    else:
        print("  단추:", w.buttons(), flush=True)
    until(lambda: w.p.poll() is not None, 15)
    return ok


def browsers_off():
    for n in ("msedge.exe", "chrome.exe", "firefox.exe", "iexplore.exe"):
        subprocess.run(["taskkill", "/F", "/T", "/IM", n], capture_output=True)


def pids(place=HERE):
    out = subprocess.run(["powershell", "-NoProfile", "-Command", f"Get-Process | Where-Object {{ $_.Path -like '{place.app}\\*' }} | ForEach-Object {{ $_.Id }}"], capture_output=True, text=True).stdout
    return out.split()


def opens(name, place=HERE, seconds=60, keep=False):
    log = place.local / "Karly/Logs/karly.log"
    log.unlink(missing_ok=True)
    p = subprocess.Popen([str(place.exe)], env=place.env, cwd=str(place.app))
    text = lambda: log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""      # noqa: E731
    up = until(lambda: "화면이 떴어요" in text() or p.poll() is not None, seconds)
    check(name, up and "화면이 떴어요" in text() and not any(w in text() for w in (" ERROR ", " CRITICAL ", "Traceback")), text())
    if not keep:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
        p.wait()
        time.sleep(1)
    return p


def clean(place=HERE):
    """다음 검사를 위해 조용히 지움(윈도우의 앱 제거가 부르는 것과 같은 줄)."""
    line = value(LIST, "QuietUninstallString")
    if line:
        subprocess.run(line, env=place.env, timeout=120)
        until(lambda: not place.left(), 60)
    return place.left()


# ------------------------------------------------------------------------------------------------ 검사들
def fresh(exe):
    t = time.time()
    w = Win([exe])
    print(f"  창이 뜨기까지 {time.time() - t:.1f}초", flush=True)
    check("무엇이 깔리는지 다 보임", all(x in w.text() for x in ("설치할까요?", "FFmpeg", "yt-dlp", "Python", "WebView2", "이미 있어요", "모두 지우고 닫기")), w.text())
    w.shot("01-동의")
    w.press("부품과 라이선스 자세히"); check("부품 자세히", w.see("GPL")); w.shot("02-부품")
    w.press("전체 글 보기"); time.sleep(0.5); w.shot("03-전체-글"); w.press("돌아가기"); w.press("돌아가기")
    w.see("설치할까요?")
    w.press("동의 안 해요")
    check("동의 안 하면 안 깐다고 말함", w.see("설치하지 않았어요"))
    song = until(lambda: "dQw4w9WgXcQ" in subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | ForEach-Object { $_.CommandLine }"], capture_output=True, text=True, errors="replace").stdout, 15)
    check("브라우저에 위로곡을 엶", song)
    browsers_off()
    w.shot("04-동의-안-함")
    check("동의 안 하면 남는 것이 없음", not HERE.left(), HERE.left())
    w.press("마음이 바뀌었어요"); w.press("동의하고 설치")
    if w.see("FFmpeg를 놓고 있어요", 60):
        w.shot("05-설치-중")
    if not check("설치가 끝남", w.see("설치 완료", 240)):
        return print("  단추:", w.buttons())
    print(f"  처음부터 {time.time() - t:.0f}초", flush=True)
    w.shot("06-끝")
    w.press(f"{APP} 시작하기")
    log = LOCAL / "Karly/Logs/karly.log"
    check("시작하기로 앱이 뜸", until(lambda: log.exists() and "화면이 떴어요" in log.read_text(encoding="utf-8", errors="replace"), 90))
    check("설치 창은 닫힘", until(lambda: w.p.poll() is not None, 10))
    time.sleep(3)
    app = El.RootElement.FindFirst(TreeScope.Children, PropertyCondition(El.NameProperty, NAMES["name"]))
    if app:
        w.w = app; seen = until(lambda: "디스코드로 로그인" in " ".join(n for _, n, _ in w.all()), 20)
        check("앱에 바로 디스코드 로그인이 나옴(동의를 또 묻지 않음)", seen and "동의하고 시작" not in w.buttons(), w.buttons()); w.shot("07-앱")
        print("  앱에 보이는 버전:", [n for _, n, _ in w.all() if "버전" in n][:3], flush=True)
    else:
        check("앱 창을 찾음", False)
    marked = [str(f) for f in HERE.app.rglob("*") if f.is_file() and os.path.exists(str(f) + ":Zone.Identifier")]
    check("시작 메뉴와 앱 목록에 있고, 앱 옆과 임시 폴더는 깨끗함", HERE.link.exists() and value(LIST, "InstallLocation") == str(HERE.app) and not HERE.left(False) and not marked, f"{HERE.left(False)} {marked[:3]}")
    check("앱 파일에 버전이 적혀 있음", FileVersionInfo.GetVersionInfo(str(HERE.exe)).ProductVersion == value(LIST, "DisplayVersion"))
    for p in pids():
        subprocess.run(["taskkill", "/F", "/PID", p], capture_output=True)
    time.sleep(1)
    # 앱 안의 '모두 지우고 닫기'
    subprocess.run([sys.executable, "-c", f"import keyring; keyring.set_password({FILE!r}, 'device-token', 'test')"], check=False)
    p = subprocess.Popen([str(HERE.exe), "--wipe-test"], cwd=str(HERE.app))          # 창이 뜨면 스스로 '모두 지우고 닫기'를 함
    check("모두 지우고 닫기: 앱이 닫힘", until(lambda: p.poll() is not None, 60))
    check("모두 지우고 닫기: 앱 폴더까지 남는 것이 없음", until(lambda: not HERE.left(), 60), HERE.left())
    check("로그인도 지워짐", "Karly" not in subprocess.run(["cmdkey", "/list"], capture_output=True, text=True, errors="replace").stdout)


def over(exe):
    """깔려 있는 위에: 켜 둔 채로. 거절하면 그대로, 하면 바뀌고 설정이 남음."""
    if not install(exe):
        return check("먼저 깔기", False)
    (ROAM / "Karly").mkdir(exist_ok=True)
    (ROAM / "Karly/settings.json").write_text('{"volume": 0.33, "bg_color": "#123456", "bg_mode": "color"}', encoding="utf-8")
    note = HERE.app / "내 메모.txt"
    note.write_text("x", encoding="utf-8")
    old = opens("깔린 앱을 켜 둠", keep=True)
    before = {str(f): f.stat().st_mtime_ns for f in HERE.app.rglob("*") if f.is_file()}
    w = Win([exe])
    check("이미 깔려 있으면 켜기부터 권함", "이미 깔려 있어요" in w.text() and f"{APP} 켜기" in w.buttons(), w.text()); w.shot("09-이미-같은-버전")
    w.press("다시 깔기"); w.see("다시 깔까요?")
    check("깔려 있고 켜져 있는 것을 앎", "다시 깔까요?" in w.text() and "켜져 있어요" in w.text(), w.text())
    w.shot("10-이미-있음")
    w.press("동의 안 해요")
    check("거절하면 지금 앱은 그대로라고 말함", w.see("그대로예요"))
    browsers_off(); w.shot("11-이미-있는데-거절"); w.close()
    check("거절하면 앱, 설정, 켜진 것까지 그대로", old.poll() is None and before == {str(f): f.stat().st_mtime_ns for f in HERE.app.rglob("*") if f.is_file()} and '"volume": 0.33' in (ROAM / "Karly/settings.json").read_text(encoding="utf-8"))
    was = HERE.exe.stat().st_ctime_ns
    check("켜 둔 채로 다시 깖", install(exe, agree="동의하고 바꾸기"))
    log = (LOCAL / "Karly/Logs/karly.log").read_text(encoding="utf-8", errors="replace")
    check("켜져 있던 앱은 정리하고 끝남", old.poll() == 0 and " 끝" in log[-400:] and "Traceback" not in log and " ERROR " not in log, f"{old.poll()} {log[-1500:]}")
    check("앱은 새것이고 설정과 사람이 둔 파일은 남음", HERE.exe.stat().st_ctime_ns != was and note.exists() and '"volume": 0.33' in (ROAM / "Karly/settings.json").read_text(encoding="utf-8") and not HERE.left(False), HERE.left(False))
    opens("다시 깐 앱이 켜짐")
    clean()
    check("지워도 사람이 둔 파일은 남음", note.exists() and [p.name for p in HERE.app.iterdir()] == [note.name] and not HERE.link.exists() and not (ROAM / "Karly").exists(), list(HERE.app.iterdir()) if HERE.app.exists() else "폴더 없음")
    shutil.rmtree(HERE.app, ignore_errors=True)


def cut(exe):
    """도중에 그만두기, 도중에 꺼짐, 파일이 잠김."""
    w = Win([exe]); w.press("동의하고 설치"); w.see("놓고 있어요", 60); w.press("설치 취소"); w.press("취소하고 지우기")
    check("그만두면 멈춤", w.see("그만뒀어요", 60)); w.shot("20-그만둠")
    check("그만두면 남는 것이 없음", not HERE.left(), HERE.left()); w.close()
    w = Win([exe]); w.press("동의하고 설치"); w.see("FFmpeg를 놓고 있어요", 60); w.p.kill(); w.p.wait()
    check("놓다가 꺼지면 쓰는 자리는 그대로", not HERE.app.exists() and HERE.app.with_name(f"{FILE}.karly-setup").exists())
    for t in HERE.temp.glob("KarlySetup-*"):
        shutil.rmtree(t, ignore_errors=True)
    check("다시 열면 이어서 깔리고 남은 것도 치움", install(exe) and not HERE.left(False), HERE.left(False))
    HERE.app.rename(HERE.app.with_name(f"{FILE}.karly-old"))                       # 이름을 바꾸는 순간에 꺼진 것처럼
    w = Win([exe]); w.press("동의하고 설치")
    check("이름을 바꾸다 꺼진 뒤에도 깔림", w.see("설치 완료", 240) and not HERE.left(False), HERE.left(False)); w.press("나중에")
    import ctypes
    k = ctypes.windll.kernel32; k.CreateFileW.restype = ctypes.c_void_p
    h = k.CreateFileW(str(HERE.app / "_internal/python313.dll"), 0x80000000, 1, None, 3, 0, None)      # 지우기를 허락하지 않고 붙잡음
    was = HERE.exe.stat().st_ctime_ns
    w = Win([exe]); w.press("다시 깔기"); w.press("동의하고 바꾸기")
    check("다른 프로그램이 붙잡고 있으면 말함", w.see("바꾸지 못했어요", 300)); w.shot("21-못-바꿈")
    check("그때 쓰던 앱은 그대로", HERE.exe.stat().st_ctime_ns == was and not HERE.left(False), HERE.left(False))
    k.CloseHandle(ctypes.c_void_p(h)); w.close()
    opens("쓰던 앱이 켜짐")
    check("앱 제거로 지워짐", not clean(), HERE.left())


def full(exe):
    """받다 만 파일, 빈 자리가 모자란 디스크."""
    d = Path(tempfile.mkdtemp())
    data = exe.read_bytes()
    for name, part in (("덜-받음.exe", data[:len(data) // 2]), ("한-글자-다름.exe", data[:-5_000_000] + bytes([data[-5_000_000] ^ 1]) + data[-4_999_999:])):
        (d / name).write_bytes(part)
        w = Win([d / name]); w.press("동의하고 설치")
        check(f"{name}: 다시 받으라고 말하고 안 깖", w.see("온전하지 않아요", 60) and not HERE.left(), HERE.left()); w.close()
    vhd = d / "small.vhdx"
    script = d / "make.txt"
    script.write_text(f'create vdisk file="{vhd}" maximum=260 type=expandable\nselect vdisk file="{vhd}"\nattach vdisk\ncreate partition primary\nformat fs=ntfs quick\nassign letter=Q\n')
    print("  ", subprocess.run(["diskpart", "/s", str(script)], capture_output=True, text=True, errors="replace").stdout[-200:].strip().replace("\n", " "))
    small = Place(Path("Q:/Local"), Path("Q:/Roaming"), Path("Q:/Temp"))
    for p in (small.local, small.roam, small.temp):
        p.mkdir(parents=True)
    w = Win([exe], small); w.press("동의하고 설치")
    check("자리가 모자라면 얼마나 비울지 말함", w.see("저장 공간이 모자라요", 60) and "MB" in w.text() and not small.left(), small.left()); w.shot("22-자리-없음"); w.close()
    script.write_text(f'select vdisk file="{vhd}"\ndetach vdisk\n')
    subprocess.run(["diskpart", "/s", str(script)], capture_output=True)
    shutil.rmtree(d, ignore_errors=True)


def korean(exe):
    """사용자 이름에 한글과 빈칸."""
    u = Path("C:/Users/\ud64d \uae38\ub3d9")
    who = Place(u / "AppData/Local", u / "AppData/Roaming", u / "AppData/Local/Temp")
    for p in (who.temp, who.link.parent, u / "Downloads"):
        p.mkdir(parents=True, exist_ok=True)
    mine = u / "Downloads/Karly-Music-Player (1).exe"
    shutil.copy(exe, mine)
    with open(str(mine) + ":Zone.Identifier", "w", newline="") as f:           # 받은 표시: 켤 때 윈도우가 묻는 것은 여기서 못 봄
        f.write("[ZoneTransfer]\r\nZoneId=3\r\n")
    check("한글 이름의 다운로드 폴더에서 깔림", install(mine, who) and who.exe.exists() and not who.left(False), who.left(False))
    r = subprocess.run(["powershell", "-NoProfile", "-Command", f"[Console]::OutputEncoding = [Text.Encoding]::UTF8; (New-Object -ComObject Shell.Application).NameSpace('{who.link.parent}').ParseName('{who.link.name}').GetLink.Path"], capture_output=True, encoding="utf-8", errors="replace").stdout.strip()
    check("시작 메뉴 바로가기가 맞는 곳을 가리킴", Path(r) == who.exe, r)
    opens("거기에 깐 앱이 켜짐", who)
    check("거기서도 남김없이 지워짐", not clean(who), who.left())


def remove(exe):
    """윈도우의 앱 제거. 앱이 고장 나서 안 켜질 때도."""
    check("깔기", install(exe))
    opens("한 번 켬")
    HERE.exe.write_bytes(b"broken")
    w = Win(value(LIST, "UninstallString"), title="지우기")
    check("지우기 전에 물음", w.see("지울까요?")); w.shot("30-지우기")
    w.press("그만두기"); until(lambda: w.p.poll() is not None, 10)
    check("그만두면 그대로", HERE.exe.exists() and HERE.link.exists())
    w = Win(value(LIST, "UninstallString"), title="지우기"); w.press("모두 지우기")
    check("고장 난 앱도 지워짐", w.see("다 지웠어요", 90)); w.shot("31-지움"); w.press("닫기")
    check("남는 것이 없음", until(lambda: not HERE.left(), 40), HERE.left())


def put(exe):
    """깔기만 함(다른 검사와 workflow가 씀)."""
    check("깔림", install(exe, agree="동의하고 바꾸기" if HERE.exe.exists() else "동의하고 설치"), HERE.left(False))


def old(exe):
    """이미 나간 앱(그때의 Install.cmd로 깐 것)이 켜져 있고 디스코드 감시도 도는 위에."""
    import urllib.request
    import zipfile
    d = Path(tempfile.mkdtemp())
    for v in ("0.2.1", "0.2.0", "0.1.10"):
        z = d / f"{v}.zip"
        urllib.request.urlretrieve(f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/releases/download/v{v}/Karly-Music-Player-windows.zip", z)
        zipfile.ZipFile(z).extractall(d / v)
        subprocess.run(["cmd", "/c", "Install.cmd"], cwd=d / v / FILE, input=b"\n", capture_output=True, timeout=180)
        (ROAM / "Karly").mkdir(exist_ok=True)
        (ROAM / "Karly/settings.json").write_text('{"volume": 0.33, "bg_color": "#123456", "bg_mode": "color"}', encoding="utf-8")
        (ROAM / "Karly/access.json").write_text(json.dumps({"at": int(time.time()), "who": "test"}), encoding="utf-8")      # 확인된 적이 있는 사람: 아니면 앱이 감시를 스스로 뺌(access.may_watch)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            winreg.SetValueEx(k, FILE, 0, winreg.REG_SZ, f'"{HERE.exe}" --watch-discord')
        watch = subprocess.Popen([str(HERE.exe), "--watch-discord"], cwd=os.environ["SystemRoot"]); time.sleep(5)      # 앱이 또 하나를 켜기 전에 자리를 잡게
        app = opens(f"{v}이 깔려서 켜짐", keep=True)
        w = Win([exe])
        check(f"{v} 위: 바꿀지 묻고, 켜진 것을 앎", "바꿀까요?" in w.text() and "켜져 있어요" in w.text() and "플레이리스트는 그대로" in w.text(), w.text())
        w.press("동의 안 해요"); w.see("그대로예요"); browsers_off()
        check(f"{v} 위: 거절하면 앱도 감시도 그대로", app.poll() is None and watch.poll() is None and (HERE.app / "Install.cmd").exists() and "0.33" in (ROAM / "Karly/settings.json").read_text(encoding="utf-8"), [app.poll(), watch.poll(), value(RUN, FILE)])
        w.press("마음이 바뀌었어요"); w.press("동의하고 바꾸기")
        check(f"{v} 위: 바뀜", w.see("설치 완료", 240)); w.press("나중에")
        check(f"{v} 위: 켜져 있던 앱과 감시가 끝남", until(lambda: app.poll() is not None and watch.poll() is not None, 5) and not pids(), pids())
        check(f"{v} 위: 옛 설치 파일은 없고 설정과 디스코드 감시 설정은 남음", not (HERE.app / "Install.cmd").exists() and "0.33" in (ROAM / "Karly/settings.json").read_text(encoding="utf-8") and value(RUN, FILE) and (ROAM / "Karly/access.json").exists() and not HERE.left(False), [HERE.left(False), value(RUN, FILE)])
        check(f"{v} 위: 시작 메뉴에는 새 이름 하나만", HERE.link.exists() and not any(p.exists() for p in HERE.olds), list(HERE.link.parent.glob("*.lnk")))
        opens(f"{v} 위: 새 앱이 켜짐")
        check(f"{v} 위: 새 앱은 동의를 또 묻지 않음", "동의를 물음" not in (LOCAL / "Karly/Logs/karly.log").read_text(encoding="utf-8", errors="replace"))
        check(f"{v} 위: 지우면 남는 것이 없음", not clean(), HERE.left())


def race(exe):
    """설치 파일이 새 앱을 푸는 동안 앱이 켜짐: 앱이 그 폴더를 치우면 안 되고, 버려진 것이면 치워야 함."""
    put(exe); spot = HERE.app.with_name(f"{FILE}.karly-setup")
    for n in (1, 2, 3):
        w = Win([exe]); w.press("다시 깔기"); w.press("동의하고 바꾸기"); until(spot.exists, 60, .02)
        app = subprocess.Popen([str(HERE.exe)], cwd=os.environ["SystemRoot"])
        check(f"{n}: 푸는 동안 앱이 켜져도 끝까지 깔림", w.see("설치 완료", 240)); w.press("나중에"); check(f"{n}: 앱은 꺼지고 남은 폴더는 없음", until(lambda: app.poll() is not None, 10) is not False and not HERE.left(False), HERE.left(False))
    w = Win([exe]); w.press("다시 깔기"); w.press("동의하고 바꾸기"); w.see("FFmpeg를 놓고 있어요", 60); w.p.kill(); w.p.wait(); check("풀다 꺼지면 폴더가 남음", spot.exists())
    app = opens("그 뒤에 앱이 켜짐", keep=True); check("앱이 버려진 폴더를 치움", until(lambda: not spot.exists() and not spot.with_name(f"{FILE}.karly-new").exists(), 60), HERE.left(False))
    check("지우면 남는 것이 없음", not clean(), HERE.left())


def view2(exe):
    """WebView2가 없는 윈도우 10처럼: 정말 지우고, 설치 파일이 Microsoft에서 받아 까는지."""
    own = next(iter(sorted(Path("C:/Program Files (x86)/Microsoft/EdgeWebView/Application").glob("*/Installer/setup.exe"))), None)
    if own:
        r = subprocess.run([str(own), "--uninstall", "--msedgewebview", "--system-level", "--force-uninstall"], capture_output=True, timeout=180)
        print("   WebView2 지우기:", r.returncode, flush=True)
    has = lambda: value(VIEW2, "pv", winreg.HKEY_LOCAL_MACHINE) or value(r"Software\Microsoft\EdgeUpdate\Clients" + VIEW2[VIEW2.rindex("\\"):], "pv")      # noqa: E731
    if not check("이 컴퓨터에서 WebView2를 치움", until(lambda: not has(), 60), has()):
        return
    w = Win([exe])
    check("없으면 내려받는다고 먼저 말함", "내려받아요" in w.text() and "Microsoft에서 받아" in w.text(), w.text()); w.shot("40-웹뷰-없음")
    w.press("동의 안 해요"); w.see("설치하지 않았어요"); browsers_off()
    check("거절하면 받지 않음", not has() and not HERE.left())
    w.press("마음이 바뀌었어요"); w.press("동의하고 설치")
    if w.see("WebView2를 받아", 60):
        w.shot("41-웹뷰-받는-중")
    check("받아서 깔고 끝남", w.see("설치 완료", 400), w.text()); w.press("나중에")
    print("   받은 WebView2:", has(), flush=True)
    opens("앱이 켜짐")
    check("지워짐", not clean(), HERE.left())


def main() -> int:
    global shots
    if os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("빌드 컴퓨터에서만 돌려요")
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if "--shots" in a:
        i = a.index("--shots"); shots = Path(a[i + 1]).absolute(); shots.mkdir(exist_ok=True); del a[i:i + 2]
    exe = Path(a[0]).absolute()
    for name in a[1:] or ["fresh", "over", "old", "race", "cut", "full", "korean", "remove", "view2"]:
        print("==", name, flush=True)
        t = time.time()
        try:
            globals()[name](exe)
        except BaseException as e:
            import traceback
            check(name, False, traceback.format_exc() if not isinstance(e, SystemExit) else e)
        print(f"   {time.time() - t:.0f}초", flush=True)
        subprocess.run(["taskkill", "/F", "/IM", exe.name], capture_output=True)
    print("RESULT", "FAIL" if bad else "OK", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
