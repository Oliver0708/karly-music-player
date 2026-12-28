"""디스코드 옆 좁은 창(karly_app/beside.py)을 진짜 창 두 개로 봄. 배포 전 검사로만 씀. 디스코드 대신 이 스크립트의 창을 따라다니게 함.
  python packaging/check_beside.py "앱 실행 파일"(또는 src) [화면 사진.png]
앱 설정은 임시 폴더에 둠. FAIL이 하나라도 있으면 1."""
import json, os, subprocess, sys, tempfile, time, tkinter
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
WIN, bad, home = sys.platform == "win32", [], Path(tempfile.mkdtemp())
if WIN:
    import ctypes
    from ctypes import wintypes as W
    u, dwm, P = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi"), ctypes.c_void_p
    u.SetProcessDpiAwarenessContext.argtypes = (P,); u.SetProcessDpiAwarenessContext(P(-4)); dwm.DwmGetWindowAttribute.argtypes = (P, W.DWORD, P, W.DWORD); u.GetWindowThreadProcessId.argtypes = (P, P); u.IsWindowVisible.argtypes = (P,)
    EACH = ctypes.WINFUNCTYPE(ctypes.c_int, P, P); u.EnumWindows.argtypes = (EACH, P)


def windows(pid):
    """그 프로세스의 보이는 창들의 자리(x, y, 너비, 높이), 큰 것부터."""
    out = []
    if WIN:
        def one(h, _):
            n, r = W.DWORD(), (ctypes.c_long * 4)(); u.GetWindowThreadProcessId(h, ctypes.byref(n))
            if n.value == pid and u.IsWindowVisible(h) and dwm.DwmGetWindowAttribute(h, 9, r, 16) == 0: out.append((r[0], r[1], r[2] - r[0], r[3] - r[1]))
            return 1
        u.EnumWindows(EACH(one), None)
    else:
        import Quartz as Q
        for r in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly, 0) or []:
            b = r["kCGWindowBounds"]
            if r["kCGWindowOwnerPID"] == pid and r["kCGWindowLayer"] == 0: out.append(tuple(round(b[k]) for k in ("X", "Y", "Width", "Height")))
    return sorted(out, key=lambda b: -b[2] * b[3])


def step(name, ok, more=""):
    print("OK  " if ok else "FAIL", name, more, flush=True)
    if not ok: bad.append(name)
    return ok


tk = tkinter.Tk(); tk.title("Stand-in"); tk.configure(bg="#313338"); tk.geometry("520x520+20+70"); tk.update()
screen = tk.winfo_screenwidth(), tk.winfo_screenheight(); print("화면", screen)
(home / "data").mkdir(); (home / "data/settings.json").write_text(json.dumps({"discord_start": False, "auto_update": False, "close_to": "quit"}))
p = subprocess.Popen([*([sys.executable, "-m", "karly_app"] if sys.argv[1] == "src" else [sys.argv[1]]), "--beside-test", "python.exe" if WIN else "Python"], env={**os.environ, "KARLY_HOME": str(home)})
me = lambda: (windows(os.getpid()) or [(0, 0, 0, 0)])[0]
app = lambda: (windows(p.pid) or [(0, 0, 0, 0)])[0]
near = lambda a, b: abs(a - b) <= 2


def wait(fn, sec):
    end = time.time() + sec
    while time.time() < end and p.poll() is None:
        tk.update()
        if fn(): return True
        time.sleep(0.005)
    return False


def beside(right=True):
    a, d = app(), me(); return near(a[0], d[0] + d[2]) if right else near(a[0] + a[2], d[0])


if step("앱의 창이 뜸", wait(lambda: app()[2] > 500, 60), app()):
    was = app(); step("오른쪽에 좁게 붙음", wait(beside, 20) and app()[2] < was[2] and near(app()[1], me()[1]), (app(), me()))
    late = []
    for i in range(50):
        tk.geometry(f"520x520+{20 + i}+{70 + i}"); tk.update(); late.append(abs(app()[0] - me()[0] - me()[2])); time.sleep(0.016)
    step("옮기는 동안 따라옴", wait(beside, 2) and near(app()[1], me()[1]), f"옮기는 동안 벌어진 칸: 가운데 {sorted(late)[25]}, 가장 {max(late)}")
    if len(sys.argv) > 2: subprocess.run(["screencapture", "-x", sys.argv[2]] if not WIN else ["powershell", "-c", f"Add-Type -A System.Windows.Forms,System.Drawing;$b=[Windows.Forms.SystemInformation]::VirtualScreen;$i=New-Object Drawing.Bitmap $b.Width,$b.Height;[Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size);$i.Save('{sys.argv[2]}')"])
    tk.geometry(f"520x520+{screen[0] - 540}+70"); step("오른쪽이 좁으면 왼쪽으로", wait(lambda: beside(False), 3), (app(), me()))
    tk.geometry("560x460+20+70"); step("크기를 바꾸면 높이도 같이", wait(lambda: beside() and near(app()[3], me()[3]), 3), (app(), me()))
    stood = app(); tk.iconify(); wait(lambda: False, 0.6); step("최소화해도 앱은 그 자리에", app() == stood, (app(), stood)); tk.deiconify(); step("다시 꺼내면 옆에", wait(beside, 4), (app(), me()))
    step("떼면 처음 크기와 자리로", wait(lambda: app() == was, 30), (app(), was))
try: p.wait(30)
except subprocess.TimeoutExpired: p.kill()
log = (home / "logs/karly.log").read_text(encoding="utf-8", errors="replace"); print("\n".join(l for l in log.splitlines() if "옆" in l or "ERROR" in l or "Traceback" in l)); step("앱의 화면도 좁은 모양", "좁은 화면 GOOD" in log); step("오류 없음", "Traceback" not in log and p.returncode == 0, p.returncode)
sys.exit(1 if bad else 0)
