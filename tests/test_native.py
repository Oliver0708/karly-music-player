"""작업표시줄 아이콘, 창 꺼내기, 두 번 켜지지 않게 하기, 왜 닫히는지. 윈도우와 Mac의 창 기능은 가짜(부르는 순서와 갈림만 봄).
진짜 창으로 보는 것은 packaging/check_autostart.py."""
import ctypes, logging, sys, threading, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from karly_app import autostart as A, native as N
bad = []; logging.getLogger("karly.native").addHandler(type("H", (logging.Handler,), {"emit": lambda s, r: bad.append(r.getMessage())})())
NS = types.SimpleNamespace


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else (d, bad), flush=True); assert ok


class Ev(list):
    def __iadd__(s, fn): s.append(fn); return s
    def wait(s, t=None): return True
    def fire(s, *a): return [fn(*a) for fn in list(s)]


did = []
# ---------------------------------------------------------------- 윈도우
class Item:
    def __init__(s, *a): s.a, s.Click, s.MouseClick, s.MouseDoubleClick, s.Items = a, Ev(), Ev(), Ev(), NS(Add=lambda i: s.kids.append(i)); s.kids = []
    def Dispose(s): did.append("dispose")


Forms = types.ModuleType("System.Windows.Forms")
Forms.CloseReason, Forms.MouseButtons = NS(WindowsShutDown=1, UserClosing=3, TaskManagerClosing=4), NS(Left=1, Right=2)
Forms.FormWindowState = NS(Normal=0, Minimized=1); Forms.ContextMenuStrip = Forms.ToolStripMenuItem = Forms.NotifyIcon = Item
System, Win = types.ModuleType("System"), types.ModuleType("System.Windows")
Draw = types.ModuleType("System.Drawing"); Draw.Icon, Forms.SystemInformation = lambda f, size=0: (Path(f).name, size) if Path(f).is_file() else 1 / 0, NS(SmallIconSize=16)
System.Func, System.Type, Win.Forms, System.Windows = {None: lambda f: f}, None, Forms, Win
form = NS(Icon="그림", FormClosing=Ev(), FormClosed=Ev(), InvokeRequired=False, WindowState=1, Show=lambda: did.append("Show"), Activate=lambda: did.append("Activate"), Invoke=lambda f: f())
w = NS(native=form, events=NS(before_show=Ev(), shown=Ev(), loaded=Ev()), hide=lambda: did.append("hide"), minimize=lambda: did.append("minimize"), restore=lambda: did.append("restore"), show=lambda: did.append("show"))


class K32:
    """이름 붙은 신호와 자물쇠. 신호는 기다리는 쪽이 하나 가져가면 꺼짐(auto-reset)."""
    def __init__(s): s.lock, s.set, s.mutex, s.err, s.cv = 0, False, 0, 0, threading.Condition()
    def CreateMutexW(s, *a): ctypes.set_last_error(183 if s.mutex else 0); s.mutex += 1; return "m"
    def CreateEventW(s, *a): return "e"
    def CloseHandle(s, h): s.mutex -= h == "m"; return 1
    def SetEvent(s, h):
        with s.cv: s.set = True; s.cv.notify()
        return 1
    def WaitForSingleObject(s, h, ms):
        with s.cv:
            if not s.set and not s.cv.wait_for(lambda: s.set, None if ms == 0xFFFFFFFF else ms / 1000): return 0x102
            s.set = False; return 0


if sys.platform != "win32":
    last = [0]; ctypes.get_last_error, ctypes.set_last_error = lambda: last[0], lambda v: last.__setitem__(0, v)
    ctypes.windll = NS(user32=NS(AllowSetForegroundWindow=lambda n: 1, GetSystemMetrics=lambda n: down[0] if n == 0x2000 else 0))
    sys.modules.update({"System": System, "System.Windows": Win, "System.Windows.Forms": Forms, "System.Drawing": Draw}); down = [0]
    N.WIN, N.MAC = True, False; k = K32(); A._k32 = lambda: k
    show = N.attach(w, True, lambda: did.append("quit")); w.events.before_show.fire(); icon = N._icon
    check("윈도우: 아이콘이 생김", icon.Visible and icon.Icon == ("icon-violet.ico", 16) and form.Icon == ("icon-violet.ico", 0) and icon.Text == "Karly Music Player" and N.window_args(True) == {"hidden": True} and N.window_args(False) == {})
    real, Draw.Icon = Draw.Icon, None; other = NS(Icon="그림", FormClosing=Ev(), FormClosed=Ev()); N._tray(NS(native=other), show, None, lambda: "violet"); check("윈도우: 그림을 못 읽어도 아이콘은 있음", N._icon.Icon == "그림" and N._icon.Visible and len(bad) == 1, bad); bad.clear(); N._icon = icon; Draw.Icon = real
    now = ["bright"]; N.set_picture(w, lambda: now[0]); check("윈도우: 고른 그림이 창과 작은 아이콘에", form.Icon == ("icon-bright.ico", 0) and icon.Icon == ("icon-bright.ico", 16) and not bad, bad)
    now[0] = "없는것"; N.set_picture(w, lambda: now[0]); check("윈도우: 못 읽으면 처음 그림", form.Icon == ("icon-violet.ico", 0) and icon.Icon == ("icon-violet.ico", 16) and len(bad) == 1, bad); bad.clear()
    w2 = NS(native=NS(Icon="그림", FormClosing=Ev(), FormClosed=Ev()), events=NS(before_show=Ev())); N.attach(w2, False, None, lambda: "pink"); w2.events.before_show.fire(); check("윈도우: 켤 때부터 고른 그림", w2.native.Icon == ("icon-pink.ico", 0) and N._icon.Icon == ("icon-pink.ico", 16)); N._icon = icon
    told = []; ctypes.windll.shell32 = NS(SHChangeNotify=lambda *a: told.append(a)); N.redraw(None); check("윈도우: 바꾼 뒤 그림을 다시 읽게", told == [(0x08000000, 0x1000, None, None)])
    icon.MouseClick.fire(None, NS(Button=2)); check("윈도우: 오른쪽 버튼은 메뉴만", not did)
    icon.MouseClick.fire(None, NS(Button=1)); check("윈도우: 누르면 창이 나오고 최소화도 풀림", did == ["Show", "Activate"] and form.WindowState == 0, did)
    did.clear(); [i.Click.fire(None, None) for i in icon.ContextMenuStrip.kids]; check("윈도우: 메뉴는 열기와 끝내기", did == ["Show", "Activate", "quit"], did)
    did.clear(); one = NS(look=lambda: "", click=lambda: did.append("작은"), big=lambda: did.append("큰"), end=lambda: did.append("작은 끝")); from karly_app import tray; real_dress, tray.dress = tray.dress, lambda m, l: did.append("색")
    f3 = NS(Icon="그림", FormClosing=Ev(), FormClosed=Ev()); N._tray(NS(native=f3), show, None, lambda: "violet", lambda s: one); i3 = N._icon; i3.MouseClick.fire(None, NS(Button=1)); i3.MouseClick.fire(None, NS(Button=2)); i3.MouseDoubleClick.fire(None, NS(Button=1)); f3.FormClosed.fire(None, None)
    check("윈도우: 누르면 작은 플레이어, 두 번 누르면 큰 창, 끝낼 때 같이", did == ["색", "작은", "큰", "dispose", "작은 끝"] and not i3.Visible, did)
    did.clear(); tray.dress = lambda m, l: 1 / 0; N._tray(NS(native=NS(Icon="그림", FormClosing=Ev(), FormClosed=Ev())), show, lambda: did.append("quit"), lambda: "violet", lambda s: one); N._icon.MouseClick.fire(None, NS(Button=1)); [i.Click.fire(None, None) for i in N._icon.ContextMenuStrip.kids]
    check("윈도우: 꾸미기가 안 돼도 창과 메뉴는 그대로", did == ["Show", "Activate", "Show", "Activate", "quit"] and len(bad) == 1, did); bad.clear(); tray.dress = real_dress; N._icon = icon
    did.clear(); N.hide(w); check("윈도우: 숨겨 두기", did == ["hide"])
    check("윈도우: 첫 앱은 켜짐", N.only_one(False) and N._mutex == "m")
    did.clear(); mine = N._mutex; check("윈도우: 또 켜면 켜진 앱의 창이 나오고 새 앱은 끝남", N.only_one(False) is False and k.mutex == 1); N._mutex = mine
    for _ in range(50):
        if did: break
        threading.Event().wait(.02)
    check("윈도우: 신호를 받은 앱이 창을 보임", did[:2] == ["Show", "Activate"], did)
    check("윈도우: 디스코드가 또 켜려 하면 조용히 끝남", N.only_one(True) is False and k.mutex == 1 and N._mutex == mine)
    N.let_go(); check("윈도우: 닫히는 중이면 새로 켤 수 있음", k.mutex == 0 and N.only_one(False)); N.let_go()
    deaf = K32(); A._k32 = lambda: deaf; deaf.mutex = 1
    check("윈도우: 켜진 앱이 멈춰서 답이 없으면 새로 켜짐", N.only_one(False) is True); A._k32 = lambda: k
    check("윈도우: 보통은 끄는 중이 아님", N.ending() is False)
    form.FormClosing.fire(None, NS(CloseReason=1)); check("윈도우: 컴퓨터를 끄느라 닫힘", N.ending() is True)
    form.FormClosing.fire(None, NS(CloseReason=3)); check("윈도우: 끄기가 취소된 뒤 직접 닫으면 직접 끈 것", N.ending() is False)
    down[0] = 1; check("윈도우: 윈도우가 끄는 중이라고 하면 그것도", N.ending() is True); down[0] = 0
    did.clear(); form.FormClosed.fire(None, None); check("윈도우: 닫히면 아이콘도 사라짐", did == ["dispose"] and icon.Visible is False)

# ---------------------------------------------------------------- Mac
if sys.platform != "darwin":
    class App:
        def activateIgnoringOtherApps_(s, v): did.append("앞으로")
        def setMainMenu_(s, m): did.append("menu")
        def isRunning(s): return False
    real, added = App(), []
    cocoa = types.ModuleType("webview.platforms.cocoa"); cocoa.BrowserView = NS(app=real, AppDelegate="D", instances={"a": NS(pywebview_window=w)})
    plats = types.ModuleType("webview.platforms"); plats.cocoa = cocoa; wv = types.ModuleType("webview"); wv.platforms = plats
    objc = types.ModuleType("objc"); objc.selector = lambda fn, signature: fn; objc.classAddMethods = lambda c, m: added.extend(m)
    why = [None]; Foundation = types.ModuleType("Foundation")
    event = NS(attributeDescriptorForKeyword_=lambda c: NS(typeCodeValue=lambda: N._code(why[0])) if c == N._code("why?") and why[0] else None); now = [event]
    Foundation.NSAppleEventManager = NS(sharedAppleEventManager=lambda: NS(currentAppleEvent=lambda: now[0]))
    sys.modules.update({"webview": wv, "webview.platforms": plats, "webview.platforms.cocoa": cocoa, "objc": objc, "Foundation": Foundation})
    N.WIN, N.MAC = False, True; did.clear(); w.events.shown.clear()
    N.attach(w, True, None); V = cocoa.BrowserView
    V.app.setMainMenu_(1); assert V.app.isRunning() is False; V.app.activateIgnoringOtherApps_(True)
    check("Mac: 켜질 때 앞으로 나서지 않고, 그 뒤에는 진짜 앱 그대로", did == ["menu"] and V.app is real, did)
    w.events.shown.fire(); check("Mac: 켜질 때 최소화를 거치지 않고 숨은 채로(macOS 26에서 다시 열어도 창이 안 나오던 것)", did == ["menu"] and N.window_args(True) == {"hidden": True}, did)
    did.clear(); added[0](None, None, True); assert not did; added[0](None, None, False); check("Mac: 독의 아이콘을 누르면 창이 나옴", did == ["restore", "show"], did)
    did.clear(); N.hide(w); check("Mac: 숨겨 두기는 독으로", did == ["minimize"])
    did.clear(); w.events.shown.clear(); N.attach(w, False, None); check("Mac: 직접 열면 보통대로", V.app is real and not w.events.shown and N.window_args(False) == {})
    dock = []; Kit = types.ModuleType("AppKit"); Kit.NSImage = NS(alloc=lambda: NS(initWithContentsOfFile_=lambda f: Path(f).name if Path(f).is_file() else None)); Kit.NSApplication = NS(sharedApplication=lambda: NS(setApplicationIconImage_=dock.append))
    Tools = types.ModuleType("PyObjCTools"); Tools.AppHelper = NS(callAfter=lambda fn, *a: fn(*a)); sys.modules.update({"AppKit": Kit, "PyObjCTools": Tools}); pick = ["pink"]
    N.attach(w, True, None, lambda: pick[0]); w.events.loaded.fire(); pick[0] = "violet"; N.set_picture(w, lambda: pick[0]); check("Mac: 숨은 채로 켜져도 독이 고른 그림, 처음 것을 고르면 앱의 그림으로", dock == ["dock-pink.icns", None], dock)
    N.set_picture(w, lambda: "없는것"); check("Mac: 못 읽으면 앱의 그림", dock[2:] == [None] and len(bad) == 1); bad.clear()
    check("Mac: 직접 끔(까닭이 없음)", N.ending() is False); now[0] = None; check("Mac: 창을 닫음(신호가 없음)", N.ending() is False); now[0] = event
    for c in ("rlgo", "rest", "shut"): why[0] = c; check(f"Mac: 로그아웃이나 끄기({c})", N.ending() is True)
check("그동안 안 된 것이 없음", not bad, bad)
print("모두 통과")
