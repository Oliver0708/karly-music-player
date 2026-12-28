"""맨 위 줄(karly_app/frame.py)을 진짜 윈도우 창에서 봄. 배포 전 검사로만 씀. 마우스를 직접 움직이므로 도는 동안 컴퓨터를 만지지 말 것.
  python packaging/check_frame.py "설치된 앱 폴더" [화면 사진.png]
앱 설정은 임시 폴더에 두어 쓰던 것을 안 건드림. FAIL이 하나라도 있으면 1. INFO는 이 컴퓨터에서 안 될 수도 있어 적기만 하는 것.
사람이 봐야 하는 것(배율이 다른 화면 두 개, 최대화 버튼에 올리면 나오는 배치 고르기, 터치)은 여기에 없음."""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as W
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
TITLE = json.loads((Path(__file__).resolve().parent.parent / "karly_app/name.json").read_text(encoding="utf-8"))["name"]
app, shot = Path(sys.argv[1]).absolute() / "Karly Music Player.exe", sys.argv[2] if len(sys.argv) > 2 else None
u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
P, N = ctypes.c_void_p, ctypes.c_ssize_t
u.SetProcessDpiAwarenessContext.argtypes = (P,)
u.SetProcessDpiAwarenessContext(P(-4))          # 화면 배율이 바뀌어도 진짜 칸으로 잼
for name, res, *args in (("SendMessageTimeoutW", N, P, W.UINT, ctypes.c_size_t, N, W.UINT, W.UINT, P), ("GetWindowRect", W.BOOL, P, P), ("GetClientRect", W.BOOL, P, P), ("ClientToScreen", W.BOOL, P, P),
                         ("IsZoomed", W.BOOL, P), ("IsIconic", W.BOOL, P), ("IsWindowVisible", W.BOOL, P), ("ShowWindow", W.BOOL, P, ctypes.c_int), ("SetForegroundWindow", W.BOOL, P),
                         ("SetWindowPos", W.BOOL, P, P, *[ctypes.c_int] * 4, W.UINT), ("GetDC", P, P), ("ReleaseDC", ctypes.c_int, P, P), ("FindWindowW", P, W.LPCWSTR, W.LPCWSTR), ("GetForegroundWindow", P),
                         ("GetWindowThreadProcessId", W.DWORD, P, P), ("GetWindowTextW", ctypes.c_int, P, W.LPWSTR, ctypes.c_int), ("GetDpiForWindow", W.UINT, P), ("PostMessageW", W.BOOL, P, W.UINT, ctypes.c_size_t, N),
                         ("GetAncestor", P, P, W.UINT), ("WindowFromPoint", P, W.POINT), ("GetClassNameW", ctypes.c_int, P, W.LPWSTR, ctypes.c_int), ("FindWindowExW", P, P, P, W.LPCWSTR, W.LPCWSTR)):
    f = getattr(u, name); f.restype, f.argtypes = res, args
g.GetPixel.restype, g.GetPixel.argtypes = W.DWORD, (P, ctypes.c_int, ctypes.c_int)
HIT = {0: "NOWHERE", 1: "CLIENT", 2: "CAPTION", 8: "MIN", 9: "MAX", 10: "LEFT", 11: "RIGHT", 12: "TOP", 13: "TOPLEFT", 14: "TOPRIGHT", 15: "BOTTOM", 16: "BOTTOMLEFT", 17: "BOTTOMRIGHT", 20: "CLOSE"}
bad, tmp = [], Path(tempfile.mkdtemp())


def step(name, ok, more="", must=True):
    print(("OK  " if ok else "FAIL" if must else "INFO"), name, more, flush=True)
    if not ok and must:
        bad.append(name)
    return ok


def wait(fn, sec=10):
    end = time.time() + sec
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.1)
    return False


class Win:
    """켠 앱 하나와 그 창."""

    def __init__(self, *args, **settings):
        self.home = Path(tempfile.mkdtemp(dir=tmp))
        (self.home / "data").mkdir()
        (self.home / "data/settings.json").write_text(json.dumps({"discord_start": False, "auto_update": False, "close_to": "quit", **settings}), encoding="utf-8")
        self.p = subprocess.Popen([str(app), *args], env={**os.environ, "KARLY_HOME": str(self.home)})
        self.h = None

    def log(self):
        try:
            return (self.home / "logs/karly.log").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def find(self, hidden=False, sec=40):
        def look():
            self.h = None

            @ctypes.WINFUNCTYPE(W.BOOL, P, N)
            def each(h, _):
                pid, t = W.DWORD(), ctypes.create_unicode_buffer(99)
                u.GetWindowThreadProcessId(h, ctypes.byref(pid)); u.GetWindowTextW(h, t, 99)
                if pid.value == self.p.pid and t.value == TITLE and (hidden or u.IsWindowVisible(h)):
                    self.h = h
                return True
            u.EnumWindows(each, 0)
            return self.h and "화면이 떴어요" in self.log()
        ok = wait(look, sec)
        time.sleep(2)
        return ok

    def rect(self):
        r = W.RECT(); u.GetWindowRect(self.h, ctypes.byref(r)); return r.left, r.top, r.right, r.bottom

    def client(self):
        r, p = W.RECT(), W.POINT(); u.GetClientRect(self.h, ctypes.byref(r)); u.ClientToScreen(self.h, ctypes.byref(p)); return p.x, p.y, p.x + r.right, p.y + r.bottom

    def ask(self, m, w=0, l=0):
        out = ctypes.c_ssize_t(); ok = u.SendMessageTimeoutW(self.h, m, w, l, 2, 5000, ctypes.byref(out))
        return out.value if ok else None

    def hit(self, x, y):
        return HIT.get(v := self.ask(0x84, 0, (y & 0xFFFF) << 16 | x & 0xFFFF), v)

    def place(self, x=60, y=60, w=900, h=600):
        u.ShowWindow(self.h, 9); u.SetWindowPos(self.h, None, x, y, w, h, 0x14); u.SetForegroundWindow(self.h); time.sleep(0.6)
        return self.rect()

    def button(self, name):
        x0, y0, x1, _ = self.client(); b, bar = round(46 * self.scale()), round(32 * self.scale())
        return x1 - b * ({"CLOSE": 0, "MAX": 1, "MIN": 2}[name]) - b // 2, y0 + bar // 2

    def scale(self):
        return u.GetDpiForWindow(self.h) / 96

    def big(self): return bool(u.IsZoomed(self.h))
    def down(self): return bool(u.IsIconic(self.h))

    def close(self):
        if self.p.poll() is None:
            u.PostMessageW(self.h, 0x10, 0, 0) if self.h else None
            try:
                self.p.wait(20)
            except subprocess.TimeoutExpired:
                self.p.kill()


def move(x, y): u.SetCursorPos(int(x), int(y)); time.sleep(0.05)
def mouse(flag): u.mouse_event(flag, 0, 0, 0, 0); time.sleep(0.05)


def click(x, y, right=False, times=1):
    move(x, y); time.sleep(0.15)
    for _ in range(times):
        mouse(8 if right else 2); mouse(16 if right else 4)
    time.sleep(0.9)


def drag(x, y, dx, dy):
    move(x, y); time.sleep(0.2); mouse(2)
    for i in range(1, 11):
        move(x + dx * i / 10, y + dy * i / 10)
    time.sleep(0.2); mouse(4); time.sleep(0.6)


def color(x, y):
    dc = u.GetDC(None); c = g.GetPixel(dc, int(x), int(y)); u.ReleaseDC(None, dc)
    return "#" + "".join(f"{c >> s & 255:02x}" for s in (0, 8, 16))


def close_to(a, b, n=3): return all(abs(int(a[i:i + 2], 16) - int(b[i:i + 2], 16)) <= n for i in (1, 3, 5))
def near(a, b, n=1): return all(abs(p - q) <= n for p, q in zip(a, b))


def work():
    r = W.RECT(); u.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0); return r.left, r.top, r.right, r.bottom


def menus():
    """화면에 떠 있는 메뉴 창. 윈도우가 숨겨 둔 빈 메뉴 창도 있어서 하나만 찾으면 안 됨."""
    h, out = u.FindWindowExW(None, None, "#32768", None), []
    while h:
        out.append((h, bool(u.IsWindowVisible(h)))); h = u.FindWindowExW(None, h, "#32768", None)
    return out


def picture(name):
    if shot:
        out = str(Path(shot).absolute()).replace(".png", f"-{name}.png")
        subprocess.run(["powershell", "-NoProfile", "-Command", "Add-Type -Name D -Namespace K '[DllImport(\"user32.dll\")] public static extern bool SetProcessDPIAware();';$null=[K.D]::SetProcessDPIAware();Add-Type -AssemblyName System.Windows.Forms,System.Drawing;$b=[Windows.Forms.Screen]::PrimaryScreen.Bounds;"
                        f"$m=New-Object Drawing.Bitmap $b.Width,$b.Height;[Drawing.Graphics]::FromImage($m).CopyFromScreen(0,0,0,0,$m.Size);$m.Save('{out}')"], timeout=60)


def key(code):
    for up in (0, 2):
        u.keybd_event(code, 0, up, 0); time.sleep(0.05)
    time.sleep(0.8)


def leaving():
    """창의 X: 처음에는 물어보고, 고른 대로. 자판으로 고름(켜질 때 '작업표시줄에 남기기'에 가 있음)."""
    a = Win(close_to="")
    if not step("닫기: 창이 뜸", a.find(), a.log()[-1500:] if not a.h else ""):
        return a.close()
    seen, alive = lambda: bool(u.IsWindowVisible(a.h)), lambda: a.p.poll() is None
    asked = lambda: a.log().count("어떻게 할지 물어봄")
    a.place(); click(*a.button("CLOSE")); time.sleep(1); picture("leave")
    step("닫기: 물어보고 안 닫힘", asked() == 1 and alive() and seen() and "안 떠서" not in a.log(), a.log()[-600:])
    key(0x1B); step("닫기: Esc는 취소", "고른 것: 취소" in a.log() and alive() and seen(), a.log()[-300:])
    click(*a.button("CLOSE")); key(0x0D)
    step("닫기: 남기기를 고르면 창만 닫힘", asked() == 2 and alive() and wait(lambda: not seen(), 5), a.log()[-300:])
    subprocess.Popen([str(app)], env={**os.environ, "KARLY_HOME": str(a.home)}).wait(30); step("닫기: 다시 열면 나옴", wait(seen, 15)); time.sleep(1)
    a.place(); a.ask(0x112, 0xF060); time.sleep(1); step("닫기: Alt+F4와 창 메뉴의 닫기도 물어봄", asked() == 3 and alive())
    key(0x09); key(0x0D); step("닫기: 완전히 종료를 고르면 끝남", wait(lambda: not alive(), 20) and a.p.returncode == 0 and "고른 것: 완전히 종료" in a.log(), f"{a.p.returncode} {a.log()[-300:]}")
    a.close()
    a = Win(close_to="tray")
    if step("닫기: 남기기로 정해 둠", a.find()):
        a.place(); click(*a.button("CLOSE")); step("닫기: 안 묻고 창만 닫힘", alive2(a) and not u.IsWindowVisible(a.h) and "물어봄" not in a.log()); a.p.kill()
    a.close()


def alive2(a): return a.p.poll() is None


def tray(tag=""):
    """작업표시줄의 작은 플레이어와 메뉴. 앱이 스스로 열고 닫아 보고(selftest.tray), 여기서는 사진과 메모리를 봄."""
    a, done = Win("--tray-test"), set()
    def follow():
        for line in a.log().splitlines():
            name = line.partition("시험 사진: ")[2].strip()
            if name and name not in done:
                done.add(name); picture(tag + name)
                ps = "$p=Get-Process msedgewebview2,'Karly Music Player' -ErrorAction SilentlyContinue; '{0:N0} MB, {1}' -f (($p|Measure-Object PrivateMemorySize64 -Sum).Sum/1MB),@($p).Count"
                print("     메모리", name, subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip(), flush=True)
        return a.p.poll() is not None
    ended = wait(follow, 240)
    for line in a.log().splitlines():
        if "작은 플레이어" in line or "메뉴를" in line:
            print("    ", line)
    step(f"{tag}작은 플레이어", ended and a.p.returncode == 0 and "작은 플레이어 결과: GOOD" in a.log(), f"{a.p.returncode} {a.log()[-1500:]}")
    if not ended:
        picture(tag + "tray-stuck"); a.p.kill()


def all_of_it(tag=""):
    a = Win()
    if not step(tag + "창이 뜸", a.find(), a.log()[-1500:] if not a.h else ""):
        return a.close()
    step(tag + "앱이 그린다고 적힘", "제목 줄: 앱이 그림" in a.log(), a.log()[-600:])
    s = a.scale(); bar = round(32 * s); r0 = a.place()
    if u.GetForegroundWindow() != a.h:          # 다른 창이 앞에 있으면 마우스가 거기로 감
        click(r0[0] + 300 * s, r0[1] + bar / 2)
    r0 = a.place(); x0, y0, x1, y1 = a.client()
    print("     배율", s, "창", r0, "안쪽", (x0, y0, x1, y1), "작업 영역", work())
    step(tag + "제목 줄 자리를 앱이 씀", y0 == r0[1], f"{y0} {r0[1]}")
    mid = y0 + bar // 2
    got = {"제목": a.hit(x0 + 300, mid), "아이콘 옆": a.hit(x0 + 3, mid), **{n: a.hit(*a.button(n)) for n in ("CLOSE", "MAX", "MIN")}, "오른쪽 위 구석": a.hit(x1 - 1, y0 + 12),
           "위": a.hit(x0 + 300, y0 + 1), "왼쪽": a.hit(r0[0] + 3, mid + 200), "오른쪽": a.hit(r0[2] - 3, mid + 200), "아래": a.hit(x0 + 300, r0[3] - 3), "왼쪽 아래": a.hit(r0[0] + 3, r0[3] - 3), "오른쪽 아래": a.hit(r0[2] - 3, r0[3] - 3)}
    want = {"제목": "CAPTION", "아이콘 옆": "CAPTION", "CLOSE": "CLOSE", "MAX": "MAX", "MIN": "MIN", "오른쪽 위 구석": "CLOSE", "위": "TOP", "왼쪽": "LEFT", "오른쪽": "RIGHT", "아래": "BOTTOM", "왼쪽 아래": "BOTTOMLEFT", "오른쪽 아래": "BOTTOMRIGHT"}
    step(tag + "어디가 무엇인지", got == want, str({k: v for k, v in got.items() if v != want[k]}))
    corners = a.hit(r0[0] + 3, y0 + 2), a.hit(r0[2] - 3, y0 + 2)
    step(tag + "위쪽 두 구석", corners == ("TOPLEFT", "TOPRIGHT"), str(corners), must=False)
    top = u.GetAncestor(u.WindowFromPoint(W.POINT(x0 + 300, mid)), 2)
    step(tag + "제목 줄 위에 다른 것이 없음", top == a.h and u.WindowFromPoint(W.POINT(x0 + 300, mid)) == a.h)
    # 색: 줄과 바로 아래 왼쪽 메뉴가 같은 색
    move(x0 + 300, y0 + 300); time.sleep(0.5)
    line, side = color(x0 + 300 * s, mid), color(x0 + 4 * s, y0 + bar + 60 * s)
    step(tag + "줄의 색", close_to(line, "#0a0a0d") and close_to(line, side), f"{line} {side}")
    seen = {color(x, y) for x in range(int(x0 + 36 * s), int(x0 + 150 * s)) for y in range(int(mid - 5 * s), int(mid + 6 * s), 3)}
    step(tag + "이름이 보임", any(int(c[1:3], 16) > 150 for c in seen))
    cx, cy = a.button("CLOSE"); move(cx, cy); time.sleep(0.6)
    step(tag + "닫기에 올리면 빨강", close_to(color(cx - 14 * s, cy + 8 * s), "#c42b1c", 6), color(cx - 14 * s, cy + 8 * s))
    picture((tag.strip() or "basic").replace("%", ""))
    move(x0 + 300, y0 + 300); time.sleep(0.6)
    step(tag + "벗어나면 돌아옴", close_to(color(cx - 14 * s, cy + 8 * s), "#0a0a0d"), color(cx - 14 * s, cy + 8 * s))
    # 옮기기
    drag(x0 + 300, mid, 70, 45); r = a.rect()
    step(tag + "끌어서 옮기기", near(r, (r0[0] + 70, r0[1] + 45, r0[2] + 70, r0[3] + 45), 12) and (r[2] - r[0], r[3] - r[1]) == (r0[2] - r0[0], r0[3] - r0[1]), f"{r0} -> {r}")
    # 가장자리로 크기 바꾸기
    for name, at, by, side in (("오른쪽", lambda r: (r[2] - 3, r[1] + 250), (60, 0), 2), ("아래", lambda r: (r[0] + 300, r[3] - 3), (0, 40), 3), ("위", lambda r: (r[0] + 300, r[1] + 1), (0, 30), 1), ("왼쪽", lambda r: (r[0] + 3, r[1] + 250), (-30, 0), 0)):
        b = a.place(h=round(520 * s)); drag(*at(b), *by); r = a.rect(); moved = sum(by)
        step(tag + f"{name} 가장자리", abs(r[side] - b[side] - moved) <= 12 and all(r[i] == b[i] for i in range(4) if i != side), f"{b} -> {r}")
    # 최대화와 돌아오기: 화면을 딱 채우고, 돌아오면 한 칸도 안 달라짐
    b = a.place()
    for i in range(3):
        click(*a.button("MAX")); c, k = a.client(), work()
        step(tag + f"최대화 {i + 1}", a.big() and c == k, f"{c} {k}")
        if i == 0:
            step(tag + "최대화한 줄의 맨 위", a.hit(k[2] - 1, k[1]) == "CLOSE" and a.hit(k[0] + 400, k[1]) == "CAPTION", f"{a.hit(k[2] - 1, k[1])} {a.hit(k[0] + 400, k[1])}")
            picture((tag.strip() + "max").replace("%", ""))
        click(*a.button("MAX"))
        step(tag + f"최대화에서 돌아오기 {i + 1}", not a.big() and a.rect() == b, f"{b} -> {a.rect()}")
    for i in range(3):
        click(*a.button("MIN")); down = a.down(); u.ShowWindow(a.h, 9); time.sleep(0.8)
        step(tag + f"최소화했다 펴기 {i + 1}", down and a.rect() == b and a.client()[1] == b[1], f"{down} {b} -> {a.rect()}")
    click(x0 + 300, a.client()[1] + bar // 2, times=2)
    big = a.big(); click(*a.button("MIN")); u.ShowWindow(a.h, 9); time.sleep(0.8); still = a.big() and a.client() == work()
    step(tag + "두 번 눌러 최대화, 최소화했다 펴도 최대화", big and still, f"{big} {still} {a.client()}")
    k = work(); click(k[0] + 400, k[1] + bar // 2, times=2)
    step(tag + "두 번 눌러 돌아오기", not a.big() and a.rect() == b, f"{b} -> {a.rect()}")
    click(*a.button("MAX")); drag(k[0] + 400, k[1] + 5, 20, 160)
    step(tag + "최대화한 창을 끌어 내리기", not a.big() and near((a.rect()[2] - a.rect()[0], a.rect()[3] - a.rect()[1]), (b[2] - b[0], b[3] - b[1])), f"{a.rect()}", must=False)
    # 버튼을 누른 채 밖에서 떼면 아무 일 없음
    b = a.place(); x, y = a.button("CLOSE"); move(x, y); mouse(2); move(x - 300, y + 5); mouse(4); time.sleep(0.8)
    step(tag + "닫기를 누른 채 밖에서 떼기", a.p.poll() is None and not a.down() and a.rect() == b)
    # 오른쪽 버튼의 창 메뉴
    b = a.place(); click(b[0] + 300, b[1] + bar // 2, right=True); menu = menus(); picture((tag.strip() + "menu").replace("%", ""))
    for k2 in (0, 2):
        u.keybd_event(0x1B, 0, k2, 0)
    time.sleep(0.5); step(tag + "오른쪽 버튼 메뉴", any(seen for _, seen in menu), str(menu))
    # 화면 반쪽(Win+왼쪽)
    b = a.place()
    for key, up in ((0x5B, 0), (0x25, 0), (0x25, 2), (0x5B, 2)):
        u.keybd_event(key, 0, up | 1, 0); time.sleep(0.05)
    time.sleep(1.2); c, k = a.client(), work()
    for key, up in ((0x1B, 0), (0x1B, 2)):
        u.keybd_event(key, 0, up, 0)
    step(tag + "Win+왼쪽으로 반쪽", near((c[0], c[1], c[3]), (k[0], k[1], k[3]), 10) and abs(c[2] - (k[0] + k[2]) // 2) <= 10, f"{c}", must=False)
    # 가장 작은 크기
    a.place(60, 60, 200, 150); r = a.rect()
    step(tag + "가장 작은 크기", near((r[2] - r[0], r[3] - r[1]), (480 * s, 420 * s), 2) and a.hit(*a.button("CLOSE")) == "CLOSE" and a.hit(a.client()[0] + 200, a.client()[1] + bar // 2) == "CAPTION", str(r))
    picture((tag.strip() + "small").replace("%", ""))

    class T(ctypes.Structure):       # 화면을 읽어 주는 프로그램이 보는 버튼 자리
        _fields_ = [("size", W.DWORD), ("bar", W.RECT), ("state", W.DWORD * 6), ("rects", W.RECT * 6)]
    t = T(ctypes.sizeof(T)); u.SendMessageW.argtypes = (P, W.UINT, ctypes.c_size_t, P); u.SendMessageW(a.h, 0x33F, 0, ctypes.byref(t)); r, x = t.rects[5], a.button("CLOSE")
    step(tag + "읽어 주는 프로그램용 버튼 자리", r.left <= x[0] < r.right and r.top <= x[1] < r.bottom, f"{r.left},{r.top},{r.right},{r.bottom} {x}", must=False)
    # 닫기
    a.place(); click(*a.button("CLOSE"))
    ended = wait(lambda: a.p.poll() is not None, 20)
    step(tag + "닫기 버튼으로 끝남", ended and a.p.returncode == 0, str(a.p.returncode))
    odd = [x for x in a.log().splitlines() if "제목 줄" in x and "앱이 그림" not in x or " ERROR " in x or "Traceback" in x]
    step(tag + "기록에 오류 없음", not odd, "\n".join(odd[:10]))
    a.close()


try:
    all_of_it()
    # 안 되는 컴퓨터, 설정에서 끈 경우: 원래 제목 줄. 버튼과 옮기기도 원래대로
    for name, a in (("못 그리는 척", lambda: Win("--bar-fail")), ("설정에서 끔", lambda: Win(own_bar=False))):
        a = a()                    # 하나씩: 앱은 한 번에 하나만 뜸
        if step(f"{name}: 창이 뜸", a.find(), "" if "화면이 떴어요" in a.log() else a.log()[-1500:]):
            r = a.place(); c = a.client()
            step(f"{name}: 원래 제목 줄", c[1] - r[1] >= 20 and a.hit(c[0] + 300, r[1] + 16) == "CAPTION" and "제목 줄: 원래대로" in a.log(), f"{r} {c} {a.hit(c[0] + 300, r[1] + 16)} {a.log()[-500:]}")
            step(f"{name}: 화면이 그 아래를 다 채움", close_to(color(c[0] + 5, c[1] + 60), "#0a0a0d"), color(c[0] + 5, c[1] + 60))
            picture("off")
            drag(c[0] + 300, r[1] + 16, 50, 30); step(f"{name}: 옮기기", near(a.rect(), (r[0] + 50, r[1] + 30, r[2] + 50, r[3] + 30), 12), str(a.rect()))
            b = a.rect(); a.ask(0x112, 0xF030); time.sleep(0.8); big = a.big(); a.ask(0x112, 0xF120); time.sleep(0.8)
            step(f"{name}: 최대화했다 돌리기", big and a.rect() == b, f"{b} {a.rect()}")
        a.close(); step(f"{name}: 끝남", a.p.poll() == 0, str(a.p.poll()))
    # 밝은 배경: 처음 켤 때부터 적어 둔 색, 화면이 뜬 뒤에도 같은 색
    a = Win(bg_mode="color", bg_color="#f3efe4", bar_look="#f6f3ea #1b1b1e")
    if step("밝은 배경: 창이 뜸", a.find()):
        a.place(); c = a.client(); s = a.scale(); line = color(c[0] + 300 * s, c[1] + 16 * s); side = color(c[0] + 4 * s, c[1] + 92 * s)
        step("밝은 배경: 줄과 메뉴의 색", close_to(line, side) and int(line[1:3], 16) > 200, f"{line} {side}"); picture("light")
    a.close()
    # 디스코드와 함께 열릴 때처럼 숨어서 시작했다가 나와도 그대로
    a = Win("--with-discord")
    if step("숨어서 시작: 창이 있음", a.find(hidden=True)):
        hidden = not u.IsWindowVisible(a.h) or a.down()
        second = subprocess.Popen([str(app)], env={**os.environ, "KARLY_HOME": str(a.home)}); second.wait(30)       # 또 열면 그 창이 나옴
        shown = wait(lambda: u.IsWindowVisible(a.h) and not a.down(), 15); time.sleep(1); r, c = a.rect(), a.client()
        step("숨어서 시작: 나온 창", hidden and shown and c[1] == r[1] and a.hit(*a.button("CLOSE")) == "CLOSE", f"{hidden} {shown} {r} {c}")
    a.close()
    leaving()
    tray()
    # 확대한 화면(150%). 이 컴퓨터가 바꿀 수 있을 때만
    if u.SystemParametersInfoW(0x9F, 2, None, 1):
        time.sleep(3); a = Win(); a.find(); s = a.scale() if a.h else 0; a.close()
        if s > 1.01:
            all_of_it(f"{round(s * 100)}% ")
            tray(f"{round(s * 100)}-")
        else:
            print("INFO 확대한 화면은 이 컴퓨터에서 못 봄:", s)
        u.SystemParametersInfoW(0x9F, 0, None, 1)
    else:
        print("INFO 확대한 화면은 이 컴퓨터에서 못 봄")
finally:
    subprocess.run(["taskkill", "/f", "/im", app.name], capture_output=True)
    time.sleep(1); shutil.rmtree(tmp, ignore_errors=True)
print("결과:", "FAIL " + ", ".join(bad) if bad else "OK")
sys.exit(1 if bad else 0)
