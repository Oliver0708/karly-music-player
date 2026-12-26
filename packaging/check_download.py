"""인터넷에서 받은 앱이 진짜 PC에서처럼 켜지는지. 윈도우의 빌드 컴퓨터에서만 씀(설치 폴더, Karly 설정, WebView2의 레지스트리 값을 건드림).
  python packaging/check_download.py "zip"               다 해 봄
  python packaging/check_download.py --unzip "zip" "폴더"   '받은 파일' 표시를 붙이고 탐색기로 풀기만 함
빌드 컴퓨터의 파일에는 '받은 파일' 표시가 없어서, 표시 때문에 안 켜지는 것을 다른 검사로는 못 봄. 여기서는 zip에 표시를 붙이고 탐색기의 방법으로 풂."""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
import zipfile
from pathlib import Path

NAME, MARK = "Karly Music Player", ":Zone.Identifier"
EXE = f"{NAME}.exe"
VIEW2 = r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
bad = []


def ps(code, **k):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", code], capture_output=True, text=True, errors="replace", timeout=180, **k)
    return (r.stdout + r.stderr).strip()


def marked(p) -> bool:
    try:
        open(str(p) + MARK).close()
        return True
    except OSError:
        return False


def marks(folder) -> list:
    return sorted(str(f.relative_to(folder)) for f in Path(folder).rglob("*") if f.is_file() and marked(f))


def unzip(zip_: Path, to: Path) -> int:
    """브라우저로 받은 것처럼 표시를 붙이고, 탐색기의 '압축 풀기'로 풂. 표시가 붙은 파일 수."""
    to.mkdir(parents=True)
    mine = Path(tempfile.mkdtemp()) / zip_.name
    shutil.copy(zip_, mine)
    with open(str(mine) + MARK, "w", newline="") as f:
        f.write("[ZoneTransfer]\r\nZoneId=3\r\nReferrerUrl=https://github.com/\r\n")
    ps(f"$s = New-Object -ComObject Shell.Application; $s.NameSpace('{to}').CopyHere($s.NameSpace('{mine}').Items(), 0x14)")
    want = sum(1 for i in zipfile.ZipFile(zip_).infolist() if not i.filename.replace("\\", "/").endswith("/"))
    end = time.time() + 180
    while sum(1 for f in to.rglob("*") if f.is_file()) < want and time.time() < end:
        time.sleep(1)
    time.sleep(2)
    return len(marks(to))


def boxes(pid):
    """그 프로그램이 띄운 창: [(제목, 안의 글)]"""
    u, out = ctypes.windll.user32, []
    kind = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def text(h):
        b = ctypes.create_unicode_buffer(2000)
        u.GetWindowTextW(ctypes.c_void_p(h), b, 2000)
        return b.value

    def each(h, _):
        q = ctypes.c_ulong()
        u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(q))
        if q.value == pid and u.IsWindowVisible(ctypes.c_void_p(h)):
            inside = []
            u.EnumChildWindows(ctypes.c_void_p(h), kind(lambda c, _x: inside.append(text(c)) or True), None)
            out.append((text(h), " ".join(x for x in inside if x)))
        return True
    u.EnumWindows(kind(each), None)
    return out


def start(exe: Path, env=None, seconds=60):
    """켜서 창이 뜨거나 알림 창이 나올 때까지. (화면이 떴는지, 알림 창의 글, 기록)"""
    env = {**os.environ, **(env or {})}
    log = Path(env["LOCALAPPDATA"]) / "Karly/Logs/karly.log"
    log.unlink(missing_ok=True)
    try:
        p, end, said = subprocess.Popen([str(exe)], cwd=str(exe.parent), env=env), time.time() + seconds, ""
    except OSError as e:
        return False, f"켜지도 못함: {e}", ""
    while time.time() < end and p.poll() is None:
        time.sleep(0.5)
        text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        if "화면이 떴어요" in text:
            break
        said = next((f"{t}: {x}" for t, x in boxes(p.pid) if "exception" in t.lower() or "\uc694." in x), "")
        if said:
            break
    text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    p.wait()
    time.sleep(1)
    return "화면이 떴어요" in text, said, text


def check(name, ok, detail=""):
    print("통과" if ok else "실패", name, "" if ok else str(detail)[-2500:], flush=True)
    if not ok:
        bad.append(name)


def opens(name, exe, env=None):
    up, said, text = start(exe, env)
    check(name, up and not said and not any(w in text for w in (" ERROR ", " CRITICAL ", "Traceback")), f"{said}\n{text}")


def install(folder: Path, env=None):
    r = subprocess.run(["cmd", "/c", "Install.cmd"], cwd=folder, input="\n", capture_output=True, text=True, errors="replace", env={**os.environ, **(env or {})}, timeout=180)
    return r.stdout + r.stderr


def main() -> int:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("빌드 컴퓨터에서만 돌려요")
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "--unzip":
        print("표시가 붙은 파일", unzip(Path(sys.argv[2]).absolute(), Path(sys.argv[3]).absolute()))
        return 0
    zip_, w = Path(sys.argv[1]).absolute(), Path(tempfile.mkdtemp())
    n = unzip(zip_, w / "받은 폴더")
    app = w / "받은 폴더" / NAME
    parts = [f for f in marks(app) if f.endswith(("Python.Runtime.dll", "WebView2.Core.dll", EXE))]
    check(f"탐색기로 풀면 파일마다 표시가 붙음({n}개)", n > 100 and len(parts) == 3, marks(app)[:9])
    kept = w / "그대로"
    ps(f"robocopy '{app}' '{kept}' /E /NFL /NDL /NJH /NJS")          # 표시까지 복사됨
    note = app / "내 메모.txt"
    note.write_text("x")
    open(str(note) + MARK, "w").close()
    opens("받아서 푼 폴더에서 바로 켜짐", app / EXE)
    check("우리 파일의 표시만 뗌(실행 파일과 남의 파일은 그대로)", marks(app) == sorted([EXE, note.name]), marks(app)[:9])

    dest, lnk = Path(os.environ["LOCALAPPDATA"]) / "Programs" / NAME, Path(os.environ["APPDATA"]) / f"Microsoft/Windows/Start Menu/Programs/{NAME}.lnk"
    said = install(kept)
    check("받아서 바로 Install.cmd로 설치됨", (dest / EXE).exists() and lnk.exists() and marks(dest) == [EXE], f"{said} {marks(dest)[:9]}")
    opens("설치한 앱이 켜짐", dest / EXE)
    r = subprocess.run([sys.executable, str(Path(__file__).with_name("check_update.py")), str(dest), str(zip_)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    check("받아서 설치한 앱도 스스로 새 버전으로 바뀜", r.returncode == 0, r.stdout + r.stderr)

    # 읽기만 되는 폴더: 표시를 못 떼니, 오류 대신 할 일을 말해야 함
    no = f"{os.environ['USERNAME']}:(OI)(CI)(WD,AD,WEA,WA,DE,DC)"      # 읽기와 실행은 되고, 쓰기와 지우기만 막음
    ro = w / "못 쓰는 폴더"
    ps(f"robocopy '{kept}' '{ro}' /E /NFL /NDL /NJH /NJS; icacls '{ro}' /deny '{no}' /Q")
    up, said, text = start(ro / EXE)
    check("표시를 못 떼는 폴더면 설치하라고 말함", not up and "Install.cmd" in said, f"{up} {said} {len(marks(ro))}\n{text}")
    ps(f"icacls '{ro}' /remove:d '{os.environ['USERNAME']}' /Q")

    # 사용자 이름에 한글과 빈칸
    u = Path("C:/Users/\ud64d \uae38\ub3d9")
    for x in ("Downloads", "AppData/Local/Temp", "AppData/Roaming/Microsoft/Windows/Start Menu/Programs"):
        (u / x).mkdir(parents=True)
    env = {"USERPROFILE": str(u), "LOCALAPPDATA": str(u / "AppData/Local"), "APPDATA": str(u / "AppData/Roaming"), "TEMP": str(u / "AppData/Local/Temp"), "TMP": str(u / "AppData/Local/Temp")}
    ps(f"robocopy '{kept}' '{u / 'Downloads' / NAME}' /E /NFL /NDL /NJH /NJS")
    opens("한글 사용자 이름의 다운로드 폴더에서 켜짐", u / "Downloads" / NAME / EXE, env)
    ps(f"robocopy '{kept}' '{u / 'Downloads' / 'b' / NAME}' /E /NFL /NDL /NJH /NJS")
    said = install(u / "Downloads" / "b" / NAME, env)
    lnk2, dest2 = u / f"AppData/Roaming/Microsoft/Windows/Start Menu/Programs/{NAME}.lnk", u / "AppData/Local/Programs" / NAME
    to = ps(f"(New-Object -ComObject Shell.Application).NameSpace('{lnk2.parent}').ParseName('{lnk2.name}').GetLink.Path | ForEach-Object {{ Test-Path -LiteralPath $_ }}") if lnk2.exists() else ""
    check("한글 사용자 이름에서도 설치되고 시작 메뉴 바로가기가 맞음", (dest2 / EXE).exists() and to == "True", f"{said} {to}")
    if (dest2 / EXE).exists():
        opens("거기에 설치한 앱이 켜짐", dest2 / EXE, env)

    # WebView2가 없는 윈도우 10처럼
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, VIEW2, 0, winreg.KEY_ALL_ACCESS) as k:
        was = winreg.QueryValueEx(k, "pv")[0]
        winreg.SetValueEx(k, "pv", 0, winreg.REG_SZ, "0")
        try:
            up, said, text = start(app / EXE)
            check("WebView2가 없으면 까닭과 받는 곳을 말함", not up and "WebView2" in said and "exception" not in said, f"{up} {said}\n{text}")
        finally:
            winreg.SetValueEx(k, "pv", 0, winreg.REG_SZ, was)

    subprocess.run(["cmd", "/c", "Uninstall.cmd", "-Yes"], cwd=dest, input="\n", capture_output=True, text=True, timeout=120)
    end = time.time() + 40
    while time.time() < end and (dest.exists() or lnk.exists()):
        time.sleep(1)
    check("지우면 남는 것이 없음", not dest.exists() and not lnk.exists(), [str(x) for x in dest.rglob("*")][:5])
    print("RESULT", "FAIL" if bad else "OK")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
