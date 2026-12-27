"""작업표시줄 아이콘의 작은 플레이어: 놓는 자리, 열고 닫기, 안 될 때. 윈도우 창 기능은 가짜. 진짜 창은 packaging/check_frame.py."""
import ctypes, logging, sys, time, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from karly_app import tray as T
NS = types.SimpleNamespace; bad = []
logging.getLogger("karly.tray").addHandler(type("H", (logging.Handler,), {"emit": lambda s, r: bad.append(r.getMessage())})())
def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else (d, bad), flush=True); assert ok
class Ev(list):
    def __iadd__(s, fn): s.append(fn); return s
    def fire(s, *a): return [fn(*a) for fn in list(s)]

# ---- 자리: 작업표시줄에 붙은, 시계가 있는 구석
full, size, low = (0, 0, 1920, 1080), (290, 241), (0, 0, 1920, 1032)
check("자리: 아래", T.place(full, low, (1700, 1060), size, 1) == T.place(full, low, (400, 1060), size, 1) == (1622, 783))
check("자리: 위", T.place(full, (0, 48, 1920, 1080), (1700, 20), size, 1) == (1622, 56)); check("자리: 왼쪽", T.place(full, (62, 0, 1920, 1080), (30, 1000), size, 1) == (70, 831)); check("자리: 오른쪽", T.place(full, (0, 0, 1858, 1080), (1890, 1000), size, 1) == (1560, 831))
check("자리: 숨는 작업표시줄", T.place(full, full, (1700, 1070), size, 1) == (1622, 783) and T.place(full, full, (1700, 5), size, 1) == (1622, 56))
check("자리: 왼쪽에 붙은 둘째 화면", T.place((-1920, 0, 0, 1080), (-1920, 0, 0, 1032), (-100, 1060), size, 1) == (-298, 783)); check("자리: 배율 150%", T.place((0, 0, 2880, 1620), (0, 0, 2880, 1548), (2800, 1600), (435, 362), 1.5) == (2433, 1174))
# 숨은 아이콘 창이 안 닫히면
lid = (1690, 890, 1898, 1020); check("비키기: 숨은 아이콘 창 바로 왼쪽에, 아래는 작업표시줄에 붙여서", T.place(full, low, (1700, 905), size, 1, lid) == (1392, 783)); check("비키기: 왼쪽에 자리가 없으면 위로", T.place((0, 0, 600, 900), (0, 0, 600, 852), (300, 800), size, 1, (200, 700, 580, 840)) == (302, 451)); check("비키기: 배율 150%", T.place((0, 0, 2880, 1620), (0, 0, 2880, 1548), (2500, 1400), (435, 362), 1.5, (2535, 1335, 2847, 1530)) == (2088, 1174)); check("비키기: 둘째 화면", T.place((1920, 0, 3840, 1080), (1920, 0, 3840, 1032), (3600, 900), size, 1, (3610, 890, 3818, 1020)) == (3312, 783)); check("비키기: 왼쪽 작업표시줄이면 오른쪽에", T.place(full, (62, 0, 1920, 1080), (30, 900), size, 1, (74, 860, 282, 1068)) == (290, 831))
check("비키기: 큰 플레이어도 옆으로", T.place((0, 0, 1280, 720), (0, 0, 1280, 672), (1100, 600), (340, 446), 1, (1040, 440, 1250, 660)) == (692, 218)); check("비키기: 위쪽 작업표시줄이면 왼쪽에, 위는 붙여서", T.place(full, (0, 48, 1920, 1080), (1700, 100), size, 1, (1690, 60, 1898, 190)) == (1392, 56))
check("비키기: 안 겹치면 그대로", T.place(full, low, (300, 900), size, 1, (300, 890, 500, 1020)) == (1622, 783)); check("비키기: 비킬 데가 없으면 구석에", T.place((0, 0, 500, 500), (0, 0, 500, 452), (400, 400), (340, 430), 1, (200, 300, 490, 440)) == (152, 14))
over = lambda x, y, w, h, o: x < o[2] and o[0] < x + w and y < o[3] and o[1] < y + h; hits = 0
for s in (1, 1.25, 1.5, 2, 3):
    for W, H in ((1280, 720), (1366, 768), (1920, 1080), (3840, 2160)):
        for wk in ((0, 0, W, H - 48), (0, 48, W, H), (62, 0, W, H), (0, 0, W - 62, H), (0, 0, W, H)):
            for at in ((0, 0), (W - 1, H - 1), (W // 2, H // 2), (W - 1, 0), (0, H - 1)):
                w, h = round(340 * s), min(round(470 * s), wk[3] - wk[1] - round(16 * s)); x, y = T.place((0, 0, W, H), wk, at, (w, h), s)
                assert (w > W - 90 * s) or (wk[0] <= x and x + w <= wk[2]), (s, W, wk, at, x, y); assert wk[1] <= y, (s, W, H, wk, at, y); assert y + h <= wk[3] or wk == (0, 0, W, H), (s, W, H, wk, at, y, h)
                o = (wk[2] - round(230 * s), wk[3] - round(140 * s), wk[2] - round(20 * s), wk[3] - round(12 * s)); w, h = round(290 * s), round(241 * s)      # 작게, 오른쪽 아래의 숨은 아이콘 창
                if wk[2] == W and wk[3] == H - 48 and h + round(160 * s) < H - 48: x, y = T.place((0, 0, W, H), wk, at, (w, h), s, o); assert not over(x, y, w, h, o) and x + w <= wk[2] and y >= wk[1], (s, W, H, x, y, o); hits += 1
check("자리: 화면과 배율을 바꿔도 안 넘치고 안 겹침", hits > 50, hits)

# ---- 창
class Form:
    def __init__(s):
        s.did, s.FormClosing, s.Deactivate, s.Handle, s.InvokeRequired = [], Ev(), Ev(), NS(ToInt64=lambda: 77), False
        s.browser = NS(webview=NS(Focus=lambda: None, CoreWebView2=NS(ExecuteScriptAsync=s.js)))
    def js(s, code): s.did.append(code); s.answer and code == "wake()" and s.answer()
    answer = None
    def Show(s): s.did.append("보임"); fg[0] = 77
    def Hide(s): s.did.append("숨김"); fg[0] = 1; s.Deactivate.fire()
    def Activate(s): pass
    def BeginInvoke(s, fn): fn()
    def Close(s): s.did.append("닫힘")
fg, made, big, down, lids = [1], [], [], {}, {}
class Timer:
    def __init__(s): s.Tick, s.on = Ev(), False
    def Start(s): s.on = True
    def Stop(s): s.on = False
Forms = types.ModuleType("System.Windows.Forms"); Forms.Timer = Timer; Forms.Cursor = NS(Position=NS(X=1700, Y=1060)); Forms.CloseReason = NS(UserClosing=3); Forms.CreateParams = lambda: None; Forms.NativeWindow = lambda: NS(CreateHandle=lambda p: None, Handle=NS(ToInt64=lambda: 55))
R = lambda l, t, r, b: NS(Left=l, Top=t, Right=r, Bottom=b); Forms.Screen = NS(FromPoint=lambda p: NS(WorkingArea=R(0, 0, 1920, 1032), Bounds=R(0, 0, 1920, 1080)))
System, Win, Draw = types.ModuleType("System"), types.ModuleType("System.Windows"), types.ModuleType("System.Drawing"); System.Action = lambda f: f; Win.Forms = Forms; Draw.Point = lambda x, y: (x, y)
Draw.Rectangle = lambda x, y, w, h: NS(box=(x, y, w, h), Contains=lambda p: x <= p.X < x + w and y <= p.Y < y + h)
u = NS(GetWindowLongW=lambda *a: 0x40000, SetWindowLongW=lambda h, i, v: made.append(v), GetDpiForWindow=lambda h: 96, GetAsyncKeyState=lambda k: down.pop(k, 0), GetForegroundWindow=lambda: fg[0])
class Call:
    def __init__(s, f): s.f = f
    def __call__(s, *a): return s.f(*a)
def rect(h, box): box[:] = lids["box"]; return 1
def front(h): fg[0] = h.value; lids.get("closes") and lids.clear(); return 1       # 앞을 뺏기면 닫히는 숨은 아이콘 창
u.FindWindowW = Call(lambda name, _: 99 if lids.get("name") == name else None); u.IsWindowVisible = lambda h: 1; u.GetWindowRect = rect; u.SetForegroundWindow = front
ctypes.windll = NS(user32=u, dwmapi=NS(DwmSetWindowAttribute=lambda *a: 0, DwmGetWindowAttribute=lambda *a: 0)); webview = types.ModuleType("webview"); webview.windows = []; hook = [None]
def create_window(name, url, **k):
    w = NS(native=Form(), url=url, k=k); w.destroy = lambda: w.native.Close(); webview.windows.append(w); hook[0] and hook[0](w); return w
webview.create_window = create_window; sys.modules.update({"System": System, "System.Windows": Win, "System.Windows.Forms": Forms, "System.Drawing": Draw, "webview": webview})
main = NS(native=Form()); T.FIRST_S = T.LATER_S = .4; T.LID_S = .15
def until(f):
    for _ in range(100):
        if f(): return True
        time.sleep(.01)
def new(): m = T.Mini(main, "http://127.0.0.1:1/mini?k=K", lambda: big.append(1), lambda: "#f3efe4 #202020"); webview.windows[:] = [main]; big.clear(); bad.clear(); hook[0] = None; return m

m = new(); m.click(); check("열기: 처음에 만듦", until(lambda: m.form) and not m.up); f = m.form; k = m.win.k
check("창: 테두리 없이, 숨은 채로, 작업표시줄에 안 나오게", k["frameless"] and k["hidden"] and k["on_top"] and not k["easy_drag"] and k["background_color"] == "#f3efe4" and made[-1] == 0x80)
m.tell("size", 290, 241); check("열기: 다 그린 뒤에 보임", m.up and f.did == ["보임"] and f.Bounds.box == (1622, 783, 290, 241) and m.timer.on); m.tell("size", 340, 470); check("크기를 바꾸면 자리도", f.Bounds.box == (1572, 554, 340, 470) and f.did == ["보임"]); m.tell("size", 9999, 5); check("이상한 크기는 무시", f.Bounds.box[2] == 340)
m.tell("hide"); check("Esc: 숨고 앱과 끊음", not m.up and f.did == ["보임", "숨김", "rest()"] and not m.timer.on); m.hid = 0; f.did.clear(); f.answer = lambda: m.tell("size", 290, 157)
m.click(); check("다시 열기: 같은 창", f.did == ["wake()", "보임"] and len(webview.windows) == 2); f.did.clear(); f.Deactivate.fire(); check("바깥을 누르면 숨음", f.did == ["숨김", "rest()"]); f.did.clear(); m.click(); check("열린 채로 아이콘을 누르면 닫기만", not f.did and not m.up); m.click(); check("그다음에는 다시 열림", m.up)
f.did.clear(); e = NS(CloseReason=3, Cancel=False); f.FormClosing.fire(None, e); check("Alt+F4는 숨기기만", e.Cancel and f.did == ["숨김", "rest()"]); m.hid = 0
m.click(); f.did.clear(); m.tell("open"); check("Karly 열기 버튼", f.did == ["숨김", "rest()"] and big == [1]); m.hid = 0; big.clear()
m.click(); m.focused = False; fg[0] = 1; m._watch(); check("앞으로 못 나왔어도 그대로", m.up); down[1] = 1; Forms.Cursor.Position = NS(X=100, Y=100); m._watch(); check("그때 바깥을 누르면 숨음", not m.up); m.hid = 0; Forms.Cursor.Position = NS(X=1700, Y=1060)
f.did.clear(); m.end(); check("앱을 끝내면 같이 닫힘", f.did == ["닫힘"] and not main.native.did); e = NS(CloseReason=3, Cancel=False); f.FormClosing.fire(None, e); check("그때는 안 막음", not e.Cancel); time.sleep(.4); check("여기까지 오류 없음", not bad and not big)

for name in T.OVERFLOW:
    m = new(); hook[0] = lambda w: m.tell("size", 290, 241); lids.update(name=name, box=(1690, 890, 1898, 1020), closes=True); fg[0] = 1; m.click(); ok = until(lambda: m.up); check("숨은 아이콘 창에서 누름: 앞을 가져오면 닫히고, 구석에 뜸", ok and m.form.Bounds.box == (1622, 783, 290, 241) and not bad); m.hide()
    m = new(); hook[0] = lambda w: m.tell("size", 290, 241); lids.update(name=name, box=(1690, 890, 1898, 1020)); t0 = time.monotonic(); m.click(); ok = until(lambda: m.up); took = time.monotonic() - t0; check("안 닫히면 조금 기다렸다 그 바로 왼쪽에", ok and m.form.Bounds.box == (1392, 783, 290, 241) and .13 < took < .35 and m.form.did == ["보임"], took)
    lids.clear(); m.tell("size", 290, 300); check("열려 있는 동안에는 자리를 안 옮김", m.form.Bounds.box == (1392, 724, 290, 300)); m.hide(); m.hid = 0; m.form.answer = lambda: m.tell("size", 290, 241); m.click(); check("다음에는 구석에", m.form.Bounds.box[:2] == (1622, 783))
m = new(); hook[0] = lambda w: m.tell("size", 290, 241); real, u.FindWindowW, u.SetForegroundWindow = (u.FindWindowW, u.SetForegroundWindow), 1, 1; m.click(); check("윈도우가 답을 안 해도 열림", until(lambda: m.up) and not big and len(bad) == 2); u.FindWindowW, u.SetForegroundWindow = real
m = new(); hook[0] = lambda w: m.tell("size", 290, 241); m.click(); check("화면이 창보다 먼저 준비돼도 보임", until(lambda: m.up) and not big)
m = new(); hook[0] = lambda w: 1 / 0; m.click(); check("못 만들면 큰 창", until(lambda: big == [1]) and not m.asked); m.click(); until(lambda: len(big) == 2); n = len(webview.windows); m.click(); check("두 번 안 되면 그 뒤로는 바로 큰 창", big == [1, 1, 1] and len(webview.windows) == n)
m = new(); m.click(); until(lambda: m.form); f = m.form; check("답이 없으면 큰 창", until(lambda: big == [1]) and f.did == ["닫힘"] and m.form is None); m.tell("size", 290, 241); check("늦은 답은 무시", not m.up)
m = new(); hook[0] = lambda w: time.sleep(.5); m.click(); check("만드는 데 오래 걸리면 큰 창", until(lambda: big == [1])); time.sleep(.4); check("늦게 만들어진 창은 닫음", webview.windows[-1].native.did == ["닫힘"] and m.form is None and big == [1])
print("모두 통과")
