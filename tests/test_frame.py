"""맨 위 줄(frame.py): 자리 계산과, 윈도우가 보내는 말에 하는 답. 진짜 창은 packaging/check_frame.py가 봄."""
import ctypes
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from karly_app import core, frame as f, server, settings  # noqa: E402


class Api:
    """가짜 윈도우. 원래 하던 일(old)은 제목 줄 31칸과 가장자리 8칸을 비우는 진짜 윈도우처럼."""
    def __init__(self):
        self.z = self.i = False; self.said = []; self.bars = []; self.d = 96; self.box = (100, 50, 1300, 830); self.inner = None; self.hit = 1
    def old(self, m, w, l):
        self.said.append(("old", m, w))
        if m == f.NCCALCSIZE:
            r = f.RECT.from_address(l); r.left += 8; r.top += 31; r.right -= 8; r.bottom -= 8
        if m == f.NCHITTEST:
            return self.hit
        if m == f.POSCHANGED and self.inner:
            self.inner()
        return 0
    def zoomed(self): return self.z
    def iconic(self): return self.i
    def dpi(self): return self.d
    def grip(self): return f.px(8, self.d)
    def client(self): return self.box
    def hidden_taskbars(self): return self.bars
    def __getattr__(self, name):
        return lambda *a: self.said.append((name, *a))


def at(x, y):
    return (y & 0xFFFF) << 16 | x & 0xFFFF


a = Api(); s = f.Strip(a)
# ---- 자리
for dpi in (96, 120, 144, 192):
    w, b, h = 1200 * dpi // 96, f.px(46, dpi), f.px(32, dpi)
    assert f.spot(w - 1, 0, w, dpi, 8, False) == f.HTCLOSE and f.spot(w - b, h - 1, w, dpi, 8, False) == f.HTCLOSE, "오른쪽 위 구석까지 닫기"
    assert f.spot(w - b - 1, 5, w, dpi, 8, False) == f.HTMAX and f.spot(w - 2 * b - 1, 5, w, dpi, 8, False) == f.HTMIN
    assert f.spot(w - 3 * b - 1, 20, w, dpi, 8, False) == f.HTCAPTION and f.spot(0, 9, w, dpi, 8, False) == f.HTCAPTION
    assert f.spot(300, 0, w, dpi, 8, False) == f.HTTOP and f.spot(300, 0, w, dpi, 8, True) == f.HTCAPTION, "최대화하면 맨 위도 제목(끌어서 내리기)"
    assert f.spot(300, h, w, dpi, 8, False) == f.HTCLIENT and f.spot(300, -1, w, dpi, 8, False) == f.HTCLIENT
    for code in f.BUTTONS:
        for zoomed in (False, True):
            for kind, *v in f.glyph(code, zoomed, dpi):
                xs = (v[0], v[2]) if kind == "line" else (v[0], v[0] + v[2]); ys = (v[1], v[3]) if kind == "line" else (v[1], v[1] + v[3])
                assert all(-f.px(6, dpi) <= n <= f.px(6, dpi) for n in xs + ys), "버튼 그림이 버튼 안에"

# ---- 창의 안쪽 크기: 위만 넓히고 나머지는 윈도우가 정한 그대로
def calc():
    r = f.RECT(100, 50, 1316, 838); s.message(f.NCCALCSIZE, 1, ctypes.addressof(r)); return r.left, r.top, r.right, r.bottom
assert calc() == (108, 50, 1308, 830)
a.z = True; assert calc() == (108, 58, 1308, 830), "최대화하면 화면 밖으로 나간 만큼 내림"
a.bars = [("bottom", -2), ("left", 2)]; assert calc() == (110, 58, 1308, 828), "저절로 숨는 작업표시줄을 부를 틈"
a.z, a.i, a.bars = False, True, []; assert calc() == (108, 81, 1308, 830), "최소화한 동안은 안 건드림"
a.i = False

# ---- 누른 곳
hit = lambda x, y: s.message(f.NCHITTEST, 0, at(x, y))
assert hit(700, 70) == f.HTCAPTION and hit(1290, 60) == f.HTCLOSE and hit(700, 52) == f.HTTOP and hit(700, 400) == f.HTCLIENT
was = calc(); s.full = True; assert calc() == (100, 50, 1316, 838) and {hit(*p) for p in ((700, 70), (1290, 60), (700, 52), (700, 400))} == {f.HTCLIENT}, "영상의 전체 화면: 줄도 단추도 없이 창 전체가 화면"
s.full = False; assert calc() == was and hit(1290, 60) == f.HTCLOSE, "끄면 그대로"
a.hit = 17; assert hit(1290, 60) == 17, "가장자리와 구석은 윈도우의 답 그대로"; a.hit = 1
a.box = (-1900, -200, -700, 580); assert hit(-710, -190) == f.HTCLOSE and hit(-1500, -180) == f.HTCAPTION, "왼쪽이나 위에 둔 두 번째 화면(좌표가 음수)"
a.box = (100, 50, 1300, 830)

# ---- 버튼
def press(code, up=None):
    a.said.clear(); s.message(f.NCDOWN, code, 7); s.message(f.NCUP, up or code, 7); return [x[2] for x in a.said if x[0] == "post"]
assert press(f.HTMIN) == [f.SC_MIN] and press(f.HTMAX) == [f.SC_MAX] and press(f.HTCLOSE) == [f.SC_CLOSE]
a.z = True; assert press(f.HTMAX) == [f.SC_RESTORE]; a.z = False
assert press(f.HTCLOSE, f.HTMAX) == [] and press(f.HTCAPTION, f.HTCLOSE) == [], "다른 데서 떼면 아무 일 없음"
a.said.clear(); s.message(f.NCDOWN, f.HTCLOSE, 0); s.message(f.NCLEAVE, 0, 0); s.message(f.NCUP, f.HTCLOSE, 0); assert not [x for x in a.said if x[0] == "post"], "밖으로 나갔다 오면 취소"
for m in (f.NCDOWN, f.NCDBL, f.NCUP):
    a.said.clear(); s.message(m, f.HTCAPTION, 0); assert ("old", m, f.HTCAPTION) in a.said, "옮기기와 두 번 누르기는 윈도우가"
    a.said.clear(); s.message(m, f.HTMAX, 0); assert not [x for x in a.said if x[0] == "old"], "버튼은 윈도우가 옛 모양 버튼을 그리지 않게 앱이"
a.said.clear(); assert s.message(f.NCRDOWN, f.HTCAPTION, at(-5, 60)) == 0 and not a.said      # 누른 것을 윈도우에 넘기면 뗀 것이 안 옴
a.said.clear(); s.message(f.NCRUP, f.HTCAPTION, at(-5, 60)); assert ("menu", -5, 60) in a.said
s.message(f.NCMOVE, f.HTMAX, 0); assert s.hover == f.HTMAX; s.message(f.NCMOVE, f.HTCAPTION, 0); assert s.hover == 0
s.message(f.NCMOVE, f.HTMIN, 0); s.message(f.SIZE, 1, 0); assert s.hover == 0, "최소화했다 오면 버튼이 눌린 색으로 안 남음"
s.message(f.ACTIVATE, 0, 0); assert not s.active; s.message(f.ACTIVATE, 0x200001, 0); assert s.active

# ---- 최대화나 최소화에서 돌아올 때 창이 커지지 않게
def nested():
    p = f.WINDOWPOS(cx=1216, cy=819); s.message(f.POSCHANGING, 0, ctypes.addressof(p)); got.append(p.flags)
for which in ("z", "i"):
    got = []; a.inner = nested
    setattr(a, which, True); s.message(f.POSCHANGED, 0, 0); setattr(a, which, False); s.message(f.POSCHANGED, 0, 0); s.message(f.POSCHANGED, 0, 0)
    assert got == [0, f.NOSIZE | f.NOMOVE, 0], got
a.inner = None; got = []; nested(); assert got == [0], "평소에 크기를 바꾸는 것은 그대로"

# ---- 화면을 읽어 주는 프로그램에게 버튼 자리
t = f.TITLEBARINFOEX(); s.message(f.TITLEINFO, 0, ctypes.addressof(t)); r = t.rects[5]; assert (r.left, r.top, r.right, r.bottom) == (1254, 50, 1300, 82) and t.rects[2].left == 1162

# ---- 무엇이 잘못되어도 창은 돎. 세 번이면 원래 제목 줄로 한 번만
a.said.clear(); a.dpi = lambda: 1 / 0
assert [hit(700, 70) for _ in range(5)] == [1] * 5 and [x for x in a.said if x[0] == "give_up"] == [("give_up",)] and sum(x[0] == "old" for x in a.said) == 5, a.said
s.message(f.NCDESTROY, 0, 0); assert ("release",) in a.said

# ---- 색
assert f.colors("#F3EFE4 #101014") == ("#f3efe4", "#101014") and f.colors("") == f.colors(None) == f.colors("red; x") == f.DARK
assert f.mix("#000000", "#ffffff", .5) == "#808080" and f.dark("#0a0a0d") and not f.dark("#f3efe4")


# ---- 켜고 끄기: 안 되면 원래 제목 줄, 설정을 끄면 원래대로
class Ev(list):
    def __iadd__(self, fn): self.append(fn); return self
class Real:
    ok, broken, made = True, False, 0
    def __init__(self, win, bg, fg, picture, lost): Real.made += 1; self.on, self.lost, self.at = False, lost, (bg, fg, picture)
    def start(self):
        if Real.broken: raise OSError("x")
        self.on = Real.ok; return self.on
    def stop(self): self.on = False
    def look(self, *c): self.at = (*c, self.at[2])
    def picture(self, n): self.at = (*self.at[:2], n)
class W:
    native = None
    class events: before_show = Ev()
old = f.WIN, f.MAC, f.Windows, f.Frame._soon
f.WIN, f.Windows, f.Frame._soon = True, Real, lambda self, fn: fn()
want, told = [True], []
fr = f.Frame(W, lambda: want[0], lambda: "#ffffff #000000", lambda: "pink", told.append)
W.events.before_show[-1](); assert told == [True] and fr.real.at == ("#ffffff", "#000000", "pink")
fr.look("#111111", "#eeeeee"); assert fr.real.at[:2] == ("#111111", "#eeeeee"); fr.apply(); assert Real.made == 1 and told == [True, True], "켜진 채 또 켜도 하나"
want[0] = False; fr.apply(); assert told[-1] is False and fr.real is None; fr.look("#111111", "#eeeeee"); fr.picture()
want[0] = True; fr.apply(); assert told[-1] is True; fr.real.lost(); assert told[-1] is False
for Real.ok, Real.broken in ((False, False), (True, True)):
    fr.real = None; fr.apply(); assert told[-1] is False and fr.real is None, "안 되면 원래 제목 줄"
f.WIN, f.MAC, f.Windows, f.Frame._soon = old

# ---- 화면이 색을 알려 줌
import asyncio, tempfile, pathlib  # noqa: E402,E401
assert settings.DEFAULTS["own_bar"] is True and "own_bar" in core.LOOK_KEYS
assert "window_bar" in server.METHODS and "window_bar" in server.LOCKED_OK


class C:
    settings = dict(settings.DEFAULTS); seen = []; bar = None
    window_ops = {"bar_look": lambda *c: C.seen.append(c)}
    def emit(self, *a): self.seen.append(a)
for bad in (("", ""), ("#fff", "#000"), ("#ffffff", "red"), ("#ffffff #000000", ""), ("#ffffff", "#000000\n")):
    assert core.Core.window_bar(C(), *bad) == {"ok": False}
assert core.Core.window_bar(C(), "#FFFFFF", "#000000")["ok"] and C.settings["bar_look"] == "#ffffff #000000" and C.seen == [("#ffffff", "#000000")]
core.Core.bar_is(c := C(), True); assert c.bar is True and C.seen[-1] == ("bar", {"on": True})
# 켠 다음에 잘못되면 되돌리고, 원래 제목 줄이라고 알림
class Real:
    def __init__(self, *a): self.on = False; self.stopped = 0
    def start(self): self.on = True; return True
    def stop(self): self.on = False; self.stopped += 1
told = []; f.Mac = f.Windows = Real; fr = f.Frame.__new__(f.Frame)
fr.fail, fr.w, fr.want, fr.colors, fr.which, fr.tell, fr.real = True, type("W", (), {"native": 1})(), lambda: True, lambda: "", lambda: "violet", told.append, None
fr._apply(); assert told == [False] and fr.real is None; fr.fail = False; fr._apply(); assert told == [False, True] and fr.real.on
print("맨 위 줄 시험 통과")
