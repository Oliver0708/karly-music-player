"""윈도우의 Alt+Tab에 나오는 작은 그림이 창과 같은 비율인지 봄. 진짜 창에서 크기를 여러 방법으로 바꾼 뒤 잼. 빌린 컴퓨터에서만.
  python packaging/look_alttab.py 결과폴더"""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as W
from pathlib import Path

from PIL import ImageGrab

sys.stdout.reconfigure(encoding="utf-8")
out = Path(sys.argv[1]).absolute(); out.mkdir(parents=True, exist_ok=True)
ROOT = Path(__file__).resolve().parent.parent
u, d = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
P, N = ctypes.c_void_p, ctypes.c_ssize_t
u.SetProcessDpiAwarenessContext.argtypes = (P,); u.SetProcessDpiAwarenessContext(P(-4))
for name, res, *args in (("GetWindowRect", W.BOOL, P, P), ("GetClientRect", W.BOOL, P, P), ("ShowWindow", W.BOOL, P, ctypes.c_int), ("SetForegroundWindow", W.BOOL, P), ("SetWindowPos", W.BOOL, P, P, *[ctypes.c_int] * 4, W.UINT),
                         ("GetWindowPlacement", W.BOOL, P, P), ("GetWindowThreadProcessId", W.DWORD, P, P), ("GetWindowTextW", ctypes.c_int, P, W.LPWSTR, ctypes.c_int), ("IsWindowVisible", W.BOOL, P), ("PostMessageW", W.BOOL, P, W.UINT, ctypes.c_size_t, N),
                         ("FindWindowExW", P, P, P, W.LPCWSTR, W.LPCWSTR), ("CreateWindowExW", P, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, *[ctypes.c_int] * 4, P, P, P, P), ("GetWindowLongPtrW", N, P, ctypes.c_int)):
    f = getattr(u, name); f.restype, f.argtypes = res, args
for name, *args in (("DwmGetWindowAttribute", P, W.DWORD, P, W.DWORD), ("DwmRegisterThumbnail", P, P, P), ("DwmQueryThumbnailSourceSize", P, P), ("DwmUnregisterThumbnail", P)):
    f = getattr(d, name); f.restype, f.argtypes = ctypes.c_long, args
mine = u.CreateWindowExW(0, "STATIC", "look", 0, 0, 0, 10, 10, None, None, None, None)


def rect(fn, h):
    r = W.RECT(); fn(h, ctypes.byref(r)); return r.left, r.top, r.right, r.bottom


def numbers(h):
    size = lambda r: f"{r[2] - r[0]}x{r[3] - r[1]}"
    f = W.RECT(); d.DwmGetWindowAttribute(h, 9, ctypes.byref(f), 16)
    pl = (ctypes.c_uint32 * 11)(44); u.GetWindowPlacement(h, ctypes.byref(pl)); n = [ctypes.c_int32(v).value for v in pl[7:11]]
    t, s = P(), (ctypes.c_long * 2)(); r = d.DwmRegisterThumbnail(mine, h, ctypes.byref(t)); d.DwmQueryThumbnailSourceSize(t, ctypes.byref(s)); d.DwmUnregisterThumbnail(t)
    return f"창 {size(rect(u.GetWindowRect, h))} 안 {size(rect(u.GetClientRect, h))} 보이는 틀 {size((f.left, f.top, f.right, f.bottom))} 보통 크기 {size(n)} 작은 그림의 본 크기 {s[0]}x{s[1]} {r:#x}"


def alttab(name):
    u.keybd_event(0x12, 0, 0, 0); time.sleep(.1); u.keybd_event(9, 0, 0, 0); u.keybd_event(9, 0, 2, 0); time.sleep(1.6)
    im = ImageGrab.grab().convert("RGB"); im.thumbnail((1600, 1600)); im.save(out / f"{name}.jpg", quality=75)
    u.keybd_event(0x1B, 0, 0, 0); u.keybd_event(0x1B, 0, 2, 0); u.keybd_event(0x12, 0, 2, 0); time.sleep(.8)


def drag(x, y, dx, dy):
    u.SetCursorPos(x, y); time.sleep(.3); u.mouse_event(2, 0, 0, 0, 0)
    for i in range(1, 21):
        u.SetCursorPos(x + dx * i // 20, y + dy * i // 20); time.sleep(.03)
    time.sleep(.2); u.mouse_event(4, 0, 0, 0, 0); time.sleep(.8)


def find(pid, title):
    got = []

    @ctypes.WINFUNCTYPE(W.BOOL, P, N)
    def each(h, _):
        p, t = W.DWORD(), ctypes.create_unicode_buffer(99); u.GetWindowThreadProcessId(h, ctypes.byref(p)); u.GetWindowTextW(h, t, 99)
        if (p.value == pid or pid is None) and title in t.value and u.IsWindowVisible(h):
            got.append(h)
        return True
    u.EnumWindows(each, 0); return got[0] if got else None


def keys(*codes):
    for c in codes: u.keybd_event(c, 0, 1 if c in (0x5B, 0x25, 0x26, 0x27, 0x28) else 0, 0); time.sleep(.05)
    for c in reversed(codes): u.keybd_event(c, 0, 3 if c in (0x5B, 0x25, 0x26, 0x27, 0x28) else 2, 0); time.sleep(.05)
    time.sleep(1.2)


def slot(im):
    """Alt+Tab 창의 첫 칸(흰 바탕의 어두운 네모)이 아니라 그림으로 봄."""


def go(tag, h):
    def say(step):
        print(f"{tag} {step}: {numbers(h)}", flush=True); alttab(f"{tag}-{step}")
    def front(): u.ShowWindow(h, 9); u.SetForegroundWindow(h); time.sleep(.5)
    R = lambda: rect(u.GetWindowRect, h)
    front(); u.SetWindowPos(h, None, 120, 80, 1200, 780, 0x14); time.sleep(1); say("01-처음")
    r = R(); drag(r[2] - 4, r[3] - 4, -1000, -600); say("02-끝까지 작게")
    r = R(); drag(r[2] - 4, r[3] - 4, 468, 115); say("03-거기서 넓게")
    r = R(); drag(r[2] - 4, r[3] - 4, -800, -300); r = R(); drag(r[2] - 4, r[1] + 200, 468, 0); say("04-작게 했다 옆만 넓게")
    r = R(); drag(r[2] - 4, r[3] - 4, -800, -300); drag(r[0] + 200, r[1] + 12, 60, 60); u.ShowWindow(h, 6); time.sleep(1); front(); r = R(); drag(r[2] - 4, r[3] - 4, 468, 115); say("05-작게, 최소화, 펴고 넓게")
    r = R(); drag(r[2] - 4, r[3] - 4, -800, -300); u.ShowWindow(h, 3); time.sleep(1); say("06-작은 창을 최대화"); u.ShowWindow(h, 9); time.sleep(1); r = R(); drag(r[2] - 4, r[3] - 4, 468, 115); say("07-돌아와 넓게")
    r = R(); drag(r[2] - 4, r[3] - 4, -800, -300); keys(0x5B, 0x25); keys(0x1B); say("08-작은 창을 왼쪽에 붙임"); r = R(); drag(r[0] + 200, r[1] + 12, 300, 200); say("09-떼어 냄"); r = R(); drag(r[2] - 4, r[3] - 4, 468, 115); say("10-떼어서 넓게")
    e = find(None, "Edge") or find(None, "GitHub")
    u.SetForegroundWindow(h); r = R(); drag(r[2] - 4, r[3] - 4, -800, -300); r = R(); drag(r[2] - 4, r[3] - 4, 468, 115); u.ShowWindow(h, 6); time.sleep(1); say("11-넓게 하고 최소화"); front()
    u.keybd_event(0x5B, 0, 1, 0); u.keybd_event(9, 0, 0, 0); u.keybd_event(9, 0, 2, 0); u.keybd_event(0x5B, 0, 3, 0); time.sleep(2); keys(0x1B); say("12-작업 보기 다녀와서")
    time.sleep(20); say("13-스무 초 뒤")


exe = Path(sys.argv[2]).absolute()                 # 나온 판의 진짜 앱
for tag, own in (("own", True), ("plain", False)):
    H = Path(tempfile.mkdtemp()); (H / "data").mkdir()
    (H / "data/settings.json").write_text(json.dumps({"discord_start": False, "auto_update": False, "close_to": "quit", "own_bar": own}), encoding="utf-8")
    p = subprocess.Popen([str(exe)], cwd=exe.parent, env={**os.environ, "KARLY_HOME": str(H), "KARLY_TOKEN_FILE": str(H / "tok")}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    h = None
    for _ in range(600):
        h = find(None, "Karly Music Player")
        if h and "화면이 떴어요" in ((H / "logs/karly.log").read_text(encoding="utf-8", errors="replace") if (H / "logs/karly.log").exists() else ""):
            break
        time.sleep(.1)
    time.sleep(2); go(tag, h); u.PostMessageW(h, 0x10, 0, 0)
    try: p.wait(20)
    except subprocess.TimeoutExpired: p.kill()
