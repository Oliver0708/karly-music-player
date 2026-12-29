"""맨 위 줄(아이콘, 이름, 최소화·최대화·닫기)을 앱의 색으로 그리기.

윈도우: 창 자체는 진짜 윈도우 창 그대로 두고, 제목 줄 자리만 앱이 받아서 그림. 어디가 제목이고 어디가 버튼인지만 윈도우에 알려 주므로
옮기기, 두 번 눌러 최대화, 화면 반쪽에 붙이기, 크기 조절, 그림자, Alt+F4와 Alt+Space는 윈도우가 하던 그대로 함.
이 줄은 화면(WebView2) 위가 아니라 창에 직접 그림. 그래서 화면이 멈추거나 아직 안 떴어도 옮기고 닫을 수 있음.
Mac: 진짜 제목 줄과 버튼 셋을 그대로 두고 색만 앱과 같게 함.
하나라도 안 되면 원래 제목 줄로 돌아감. 설정의 own_bar로 끌 수 있음.
"""
from __future__ import annotations

import ctypes
import logging
import re
from typing import Callable, Optional

from . import paths
from .names import NAME
from .native import MAC, WIN

log = logging.getLogger("karly.frame")
BAR, BUTTON = 32, 46                   # 100% 화면에서의 높이와 버튼 너비(윈도우 11의 제목 줄과 같음)
DARK = ("#0a0a0d", "#eceaf2")          # 화면이 색을 알려 주기 전의 바탕과 글씨
_kept: list = []                       # 윈도우에 넘겨 준 함수들. 다 쓴 뒤에도 버리면 안 됨(그 안에서 불린 일이 끄는 일일 수 있음)
FAILS = 3                              # 이만큼 잘못되면 원래 제목 줄로

HTCLIENT, HTCAPTION, HTMIN, HTMAX, HTTOP, HTCLOSE = 1, 2, 8, 9, 12, 20
BUTTONS = (HTCLOSE, HTMAX, HTMIN)      # 오른쪽 끝부터
SIZE, ACTIVATE, POSCHANGING, POSCHANGED, NCDESTROY, NCCALCSIZE, NCHITTEST = 0x05, 0x06, 0x46, 0x47, 0x82, 0x83, 0x84
NCMOVE, NCDOWN, NCUP, NCDBL, NCRDOWN, NCRUP, NCLEAVE = 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x2A2
SYSCOMMAND, DPICHANGED, TITLEINFO = 0x112, 0x2E0, 0x33F
SC_MIN, SC_MAX, SC_CLOSE, SC_RESTORE = 0xF020, 0xF030, 0xF060, 0xF120
NOSIZE, NOMOVE, NOZORDER, NOACTIVATE, FRAMECHANGED = 1, 2, 4, 0x10, 0x20


class RECT(ctypes.Structure):
    _fields_ = [(n, ctypes.c_long if WIN else ctypes.c_int) for n in ("left", "top", "right", "bottom")]


class WINDOWPOS(ctypes.Structure):
    _fields_ = [("hwnd", ctypes.c_void_p), ("after", ctypes.c_void_p), *((n, ctypes.c_int) for n in ("x", "y", "cx", "cy")), ("flags", ctypes.c_uint)]


class TITLEBARINFOEX(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("bar", RECT), ("state", ctypes.c_uint32 * 6), ("rects", RECT * 6)]


# -------------------------------------------------------------------- 자리 계산 (컴퓨터를 안 가림, tests/test_frame.py)
def px(n: float, dpi: int) -> int:
    return round(n * dpi / 96)


def button_rects(width: int, dpi: int) -> dict[int, tuple[int, int, int, int]]:
    """버튼마다 창 안에서의 (왼쪽, 위, 오른쪽, 아래)."""
    b, h = px(BUTTON, dpi), px(BAR, dpi)
    return {code: (width - b * (i + 1), 0, width - b * i, h) for i, code in enumerate(BUTTONS)}


def spot(x: int, y: int, width: int, dpi: int, grip: int, zoomed: bool) -> int:
    """제목 줄에서 (x, y)가 무엇인지. 줄 밖이면 HTCLIENT. grip: 위쪽 가장자리를 잡아 크기를 바꾸는 높이."""
    if not 0 <= y < px(BAR, dpi):
        return HTCLIENT
    for code, (left, _, right, _) in button_rects(width, dpi).items():
        if left <= x < right:
            return code
    return HTTOP if y < grip and not zoomed else HTCAPTION


def glyph(code: int, zoomed: bool, dpi: int) -> list[tuple]:
    """버튼 그림. 가운데가 (0, 0)인 ("line", x1, y1, x2, y2)와 ("box", x, y, 너비, 높이)."""
    s = px(10, dpi)
    a = s // 2
    if code == HTMIN:
        return [("line", -a, 0, s - a, 0)]
    if code == HTCLOSE:
        return [("line", -a, -a, s - a, s - a), ("line", s - a, -a, -a, s - a)]
    if not zoomed:
        return [("box", -a, -a, s, s)]
    d = max(2, px(2, dpi))
    n = s - d
    return [("box", -a, -a + d, n, n), ("line", -a + d, -a + d, -a + d, -a), ("line", -a + d, -a, s - a, -a),
            ("line", s - a, -a, s - a, -a + n), ("line", s - a, -a + n, -a + n, -a + n)]


def mix(a: str, b: str, t: float) -> str:
    x, y = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#" + "".join(f"{round(p + (q - p) * t):02x}" for p, q in zip(x, y))


def colors(text: str) -> tuple[str, str]:
    """설정에 적어 둔 "#바탕 #글씨". 이상하면 처음 색."""
    m = re.fullmatch(r"(#[0-9a-f]{6}) (#[0-9a-f]{6})", str(text or "").lower())
    return (m[1], m[2]) if m else DARK


def dark(bg: str) -> bool:
    r, g, b = (int(bg[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b < 128


# -------------------------------------------------------------------- 윈도우가 창에 보내는 말을 앱이 먼저 받음
class Strip:
    """제목 줄 하나. api는 윈도우의 기능(시험에서는 가짜)."""

    def __init__(self, api) -> None:
        self.api, self.hover, self.press, self.active, self.fails = api, 0, 0, True, 0
        self.big = False               # 최소화나 최대화된 채인지
        self.back = False              # 방금 거기서 돌아오는 중인지
        self.full = False              # 영상의 전체 화면(full.py): 줄이 없음

    def message(self, m: int, w: int, l: int) -> int:
        """안에서 무엇이 잘못되어도 창은 원래대로 돎."""
        done: list[int] = []

        def old() -> int:
            if not done:
                done.append(self.api.old(m, w, l))
            return done[0]
        try:
            fn = self.ON.get(m)
            return old() if fn is None else fn(self, w, l, old)
        except Exception as e:
            self.fails += 1
            if self.fails <= FAILS:    # 마우스가 움직일 때마다 적히지 않게
                log.warning("제목 줄: %#x %s %s", m, type(e).__name__, e)
            if self.fails == FAILS:
                self.api.give_up()
            return old()

    def _calc(self, w, l, old):
        if self.full:                  # 창 전체가 화면
            return 0
        r = RECT.from_address(l)
        top = r.top
        res = old()                    # 왼쪽, 오른쪽, 아래의 가장자리는 윈도우가 정한 그대로
        if self.api.iconic():
            return res
        r.top = top
        if self.api.zoomed():          # 최대화한 창은 화면보다 조금 크게 놓임: 위가 잘리지 않게 그만큼 내림
            r.top += self.api.grip()
            for side, by in self.api.hidden_taskbars():        # 저절로 숨는 작업표시줄: 마우스로 부를 수 있게 그쪽을 조금 비움
                setattr(r, side, getattr(r, side) + by)
        return res

    def _hit(self, w, l, old):
        if self.full:
            return HTCLIENT
        res = old()
        if res != HTCLIENT:
            return res
        x, y = ctypes.c_short(l & 0xFFFF).value, ctypes.c_short(l >> 16 & 0xFFFF).value
        left, top, right, _ = self.api.client()
        return spot(x - left, y - top, right - left, self.api.dpi(), self.api.grip(), self.api.zoomed())

    def _over(self, code: int) -> None:
        code = code if code in BUTTONS else 0
        if code != self.hover:
            self.hover = code
            self.api.paint_again()

    def _move(self, w, l, old):
        self.api.watch_leave()
        self._over(w)
        return old()

    def _leave(self, w, l, old):
        self.press = 0
        self._over(0)
        return old()

    def _down(self, w, l, old):
        self.press = w if w in BUTTONS else 0
        if not self.press:
            return old()               # 옮기기, 두 번 눌러 최대화, 위쪽 크기 조절은 윈도우가
        self.api.paint_again()
        return 0

    def _up(self, w, l, old):
        hit, self.press = self.press if self.press == w else 0, 0
        if w not in BUTTONS:
            return old()
        self.api.paint_again()
        if hit:
            self.api.post(SYSCOMMAND, {HTMIN: SC_MIN, HTMAX: SC_RESTORE if self.api.zoomed() else SC_MAX, HTCLOSE: SC_CLOSE}[hit], l)
        return 0

    def _right(self, w, l, old):
        if w not in BUTTONS and w != HTCAPTION:
            return old()
        if w == HTCAPTION:
            self.api.menu(ctypes.c_short(l & 0xFFFF).value, ctypes.c_short(l >> 16 & 0xFFFF).value)
        return 0

    def _changing(self, w, l, old):
        if self.back:                  # 창 부품(WinForms)이 돌아온 창에 옛 제목 줄 높이를 더해 다시 맞추려는 것. 그대로 두면 한 번에 31칸씩 커짐
            WINDOWPOS.from_address(l).flags |= 0 if self.full else NOSIZE | NOMOVE
        return old()

    def _changed(self, w, l, old):
        now = self.api.zoomed() or self.api.iconic()
        nested, self.back = self.back, self.big and not now
        try:
            return old()
        finally:
            self.back, self.big = nested, now

    def _sized(self, w, l, old):
        res = old()
        if w == 1:                     # 최소화: 마우스가 떠났다는 말이 안 옴
            self.hover = self.press = 0
        self.api.paint_again()         # 버튼은 오른쪽 끝을 따라감
        return res

    def _active(self, w, l, old):
        self.active = bool(w & 0xFFFF)
        self.api.paint_again()
        return old()

    def _dpi(self, w, l, old):
        res = old()
        self.api.fit()
        return res

    def _info(self, w, l, old):
        """화면을 읽어 주는 프로그램이 버튼 자리를 물음."""
        res, t = old(), TITLEBARINFOEX.from_address(l)
        left, top, right, _ = self.api.client()
        dpi = self.api.dpi()
        t.bar = RECT(left, top, right, top + px(BAR, dpi))
        for code, (a, b, c, d) in button_rects(right - left, dpi).items():
            t.rects[{HTMIN: 2, HTMAX: 3, HTCLOSE: 5}[code]] = RECT(left + a, top + b, left + c, top + d)
        return res

    def _gone(self, w, l, old):
        self.api.release()
        return old()

    ON = {NCCALCSIZE: _calc, NCHITTEST: _hit, NCMOVE: _move, NCLEAVE: _leave, NCDOWN: _down, NCDBL: _down, NCUP: _up, NCRDOWN: lambda s, w, l, old: 0 if w in BUTTONS or w == HTCAPTION else old(),      # 윈도우에 넘기면 떼는 것을 윈도우가 가져가서 메뉴를 못 띄움
         
          NCRUP: _right, POSCHANGING: _changing, POSCHANGED: _changed, SIZE: _sized, ACTIVATE: _active, DPICHANGED: _dpi, TITLEINFO: _info, NCDESTROY: _gone}


# -------------------------------------------------------------------- 진짜 윈도우
class Windows:
    """Strip이 쓰는 윈도우 기능과 그리기. 모두 창과 같은 스레드에서 불림."""

    def __init__(self, form, bg: str, fg: str, picture: str, lost: Callable[[], None]) -> None:
        P, U, I = ctypes.c_void_p, ctypes.c_uint, ctypes.c_int
        N = ctypes.c_ssize_t
        self.form, self.bg, self.fg, self.name, self.lost = form, bg, fg, picture, lost
        self.h, self.on, self.icon, self.before = P(int(form.Handle.ToInt64())), False, None, None
        u = self.u = ctypes.WinDLL("user32", use_last_error=True)          # pywebview가 쓰는 것과 따로(부르는 모양을 서로 안 바꾸게)
        for name, res, *args in (("SetWindowLongPtrW", N, P, I, N), ("CallWindowProcW", N, N, P, U, ctypes.c_size_t, N), ("PostMessageW", I, P, U, ctypes.c_size_t, N),
                                 ("SetWindowPos", I, P, P, I, I, I, I, U), ("GetWindowRect", I, P, P), ("GetClientRect", I, P, P), ("ClientToScreen", I, P, P), ("IsZoomed", I, P),
                                 ("IsIconic", I, P), ("InvalidateRect", I, P, P, I), ("TrackMouseEvent", I, P), ("GetSystemMenu", P, P, I), ("EnableMenuItem", I, P, U, U),
                                 ("SetMenuDefaultItem", I, P, U, U), ("TrackPopupMenu", I, P, U, I, I, I, P, P), ("GetSystemMetrics", I, I), ("MonitorFromWindow", P, P, U), ("GetMonitorInfoW", I, P, P)):
            f = getattr(u, name)
            f.restype, f.argtypes = res, args
        self.strip = Strip(self)
        self.proc = ctypes.WINFUNCTYPE(N, P, U, ctypes.c_size_t, N)(lambda h, m, w, l: self.strip.message(m, w, l))
        _kept.append(self.proc)
        self.prev, self.painter, self.font, self.off = 0, self._paint, None, 0

    # ---- 켜고 끄기
    def start(self) -> bool:
        """제목 줄을 받아 옴. 하나라도 이상하면 원래대로 돌리고 False."""
        from System.Windows.Forms import SystemInformation
        on = ctypes.c_int(0)
        if ctypes.windll.dwmapi.DwmIsCompositionEnabled(ctypes.byref(on)) or not on.value or SystemInformation.HighContrast:
            log.info("이 컴퓨터의 화면 설정에서는 원래 제목 줄을 씀")
            return False
        self.before = (self.form.BackColor, self.form.Padding)
        self.form.Paint += self.painter
        self._smooth()
        ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(self.h, ctypes.byref((ctypes.c_int * 4)()))      # pywebview가 1칸씩 넓혀 둔 가장자리. 그대로 두면 줄의 끝이 비쳐 보일 수 있음
        self.strip.big = self.zoomed() or self.iconic()
        self.prev = self.u.SetWindowLongPtrW(self.h, -4, ctypes.cast(self.proc, ctypes.c_void_p).value)      # GWLP_WNDPROC
        if not self.prev:
            raise ctypes.WinError(ctypes.get_last_error())
        self.on = True
        self.look(self.bg, self.fg)
        self.fit()
        w, c = self.rect(), self.client()
        off = c[1] - w[1] - (self.grip() if self.zoomed() else 0)
        if not self.iconic() and abs(off) > 3:
            log.warning("제목 줄 자리가 맞지 않음: %s %s", w, c)
            self.stop()
            return False
        return True

    def stop(self) -> None:
        """원래 제목 줄로."""
        if not self.on:
            return
        self.release()
        self.form.Paint -= self.painter
        self.form.BackColor, self.form.Padding = self.before
        self._frame_changed()
        self.u.InvalidateRect(self.h, None, 1)

    def release(self) -> None:
        if self.on:
            self.on = False
            self.u.SetWindowLongPtrW(self.h, -4, self.prev)

    def give_up(self) -> None:
        log.warning("제목 줄이 거듭 잘못되어 원래 제목 줄로 돌아감")
        self._later(self.stop, self.lost)

    def _later(self, *fns) -> None:
        """지금 받은 말을 다 처리한 다음에. 여기서 난 오류가 밖으로 나가면 앱이 죽으므로 적기만 함."""
        from System import Action

        def run():
            for fn in fns:
                try:
                    fn()
                except Exception as e:
                    log.warning("제목 줄: %s %s", type(e).__name__, e)
        self.form.BeginInvoke(Action(run))

    def whole(self, on: bool) -> None:
        """영상의 전체 화면에서는 줄의 자리까지 화면이 씀."""
        self.strip.full, self.strip.hover, self.strip.press, self.off = on, 0, 0, 0
        self.fit()

    def fit(self) -> None:
        from System.Windows.Forms import Padding
        self.form.Padding = Padding(0, 0 if self.strip.full else px(BAR, self.dpi()), 0, 0)
        self.form.PerformLayout()
        self._frame_changed()
        self.paint_again()

    def _frame_changed(self) -> None:
        self.u.SetWindowPos(self.h, None, 0, 0, 0, 0, NOSIZE | NOMOVE | NOZORDER | NOACTIVATE | FRAMECHANGED)

    def _smooth(self) -> None:
        """그릴 때 깜빡이지 않게. 안 되어도 그만."""
        try:
            from System.Reflection import BindingFlags as B
            self.form.GetType().GetProperty("DoubleBuffered", B.Instance | B.NonPublic).SetValue(self.form, True, None)
        except Exception as e:
            log.info("두 번 그리기 없이: %s", type(e).__name__)

    # ---- Strip이 묻는 것
    def old(self, m, w, l) -> int:
        return self.u.CallWindowProcW(self.prev, self.h, m, w, l)

    def dpi(self) -> int:
        try:
            return int(self.u.GetDpiForWindow(self.h)) or 96
        except AttributeError:         # 아주 옛 윈도우 10
            return 96

    def _metric(self, i: int) -> int:
        try:
            return int(self.u.GetSystemMetricsForDpi(i, self.dpi()))
        except AttributeError:
            return int(self.u.GetSystemMetrics(i))

    def grip(self) -> int:
        return self._metric(33) + self._metric(92)             # SM_CYSIZEFRAME, SM_CXPADDEDBORDER

    def zoomed(self) -> bool:
        return bool(self.u.IsZoomed(self.h)) and not self.iconic()

    def iconic(self) -> bool:
        return bool(self.u.IsIconic(self.h))

    def rect(self) -> tuple:
        r = RECT()
        self.u.GetWindowRect(self.h, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def client(self) -> tuple:
        r, p = RECT(), (ctypes.c_long * 2)()
        self.u.GetClientRect(self.h, ctypes.byref(r))
        self.u.ClientToScreen(self.h, ctypes.byref(p))
        return p[0], p[1], p[0] + r.right, p[1] + r.bottom

    def hidden_taskbars(self) -> list[tuple[str, int]]:
        class DATA(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("hwnd", ctypes.c_void_p), ("msg", ctypes.c_uint), ("edge", ctypes.c_uint), ("rc", RECT), ("l", ctypes.c_ssize_t)]
        ask = ctypes.WinDLL("shell32").SHAppBarMessage
        ask.restype, ask.argtypes = ctypes.c_size_t, (ctypes.c_uint32, ctypes.c_void_p)
        d = DATA(ctypes.sizeof(DATA))
        if not ask(4, ctypes.byref(d)) & 1:                    # ABM_GETSTATE, ABS_AUTOHIDE
            return []
        info = (ctypes.c_uint32 * 10)(40)
        self.u.GetMonitorInfoW(self.u.MonitorFromWindow(self.h, 2), ctypes.byref(info))
        d.rc = RECT(*(ctypes.c_int32(v).value for v in info[1:5]))
        out = []
        for edge, (side, by) in enumerate((("left", 2), ("top", 2), ("right", -2), ("bottom", -2))):
            d.edge = edge
            if ask(0xB, ctypes.byref(d)):                      # ABM_GETAUTOHIDEBAREX
                out.append((side, by))
        return out

    def post(self, m, w, l) -> None:
        self.u.PostMessageW(self.h, m, w, l)

    def paint_again(self) -> None:
        c = self.client()
        r = RECT(0, 0, c[2] - c[0], px(BAR, self.dpi()))
        self.u.InvalidateRect(self.h, ctypes.byref(r), 0)

    def watch_leave(self) -> None:
        class T(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint32), ("flags", ctypes.c_uint32), ("hwnd", ctypes.c_void_p), ("hover", ctypes.c_uint32)]
        self.u.TrackMouseEvent(ctypes.byref(T(ctypes.sizeof(T), 0x12, self.h, 0)))      # TME_LEAVE | TME_NONCLIENT

    def menu(self, x: int, y: int) -> None:
        """오른쪽 버튼: 윈도우의 창 메뉴 그대로."""
        m, big = self.u.GetSystemMenu(self.h, 0), self.zoomed()
        for cmd, can in ((SC_RESTORE, big), (0xF010, not big), (0xF000, not big), (SC_MIN, True), (SC_MAX, not big), (SC_CLOSE, True)):
            self.u.EnableMenuItem(m, cmd, 0 if can else 1)
        self.u.SetMenuDefaultItem(m, SC_CLOSE, 0)
        cmd = self.u.TrackPopupMenu(m, 0x102, x, y, 0, self.h, None)                    # TPM_RETURNCMD | TPM_RIGHTBUTTON
        if cmd:
            self.post(SYSCOMMAND, cmd, 0)

    # ---- 그리기
    def look(self, bg: str, fg: str) -> None:
        from System.Drawing import ColorTranslator
        self.bg, self.fg = bg, fg
        if not self.on:
            return
        self.form.BackColor = ColorTranslator.FromHtml(bg)
        line = int("".join(mix(bg, fg, .14)[i:i + 2] for i in (5, 3, 1)), 16)            # 윈도우 11: 창 둘레의 가는 줄(윈도우 10은 모르는 값이라 무시)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(self.h, 34, ctypes.byref(ctypes.c_uint32(line)), 4)
        self.paint_again()

    def picture(self, name: str) -> None:
        self.name, self.icon = name, None
        if self.on:
            self.paint_again()

    def _paint(self, _sender, e) -> None:
        try:
            if self.on and not self.strip.full and e.ClipRectangle.Top < px(BAR, self.dpi()):
                self._draw(e.Graphics)
                want = px(BAR, self.dpi())
                self.off = self.off + 1 if self.form.webview.Top != want or self.form.Padding.Top != want else 0
                if self.off == 6:      # 화면이 줄을 덮거나 떨어져 있음
                    log.warning("화면 자리 %s, 줄 %s", self.form.webview.Top, want)
                    self.give_up()
                elif 0 < self.off < 6:       # 창이 처음 뜰 때 창 부품이 화면 배율만큼 한 번 더 키우는 수가 있음
                    self._later(self.fit)
        except Exception as x:         # 그리다 난 오류가 밖으로 나가면 윈도우가 빨간 X를 그림
            self.strip.fails += 1
            if self.strip.fails <= FAILS:
                log.warning("제목 줄을 그리지 못함: %s %s", type(x).__name__, x)
            if self.strip.fails == FAILS:
                self.give_up()

    def _draw(self, g) -> None:
        from System.Drawing import ColorTranslator, Icon, Pen, Rectangle, SolidBrush, SystemFonts
        from System.Drawing.Drawing2D import SmoothingMode
        from System.Windows.Forms import TextFormatFlags as F, TextRenderer
        dpi, s, c = self.dpi(), self.strip, self.client()
        width, high, color = c[2] - c[0], px(BAR, dpi), ColorTranslator.FromHtml
        ink = self.fg if s.active else mix(self.bg, self.fg, .5)
        back = SolidBrush(color(self.bg))
        g.FillRectangle(back, 0, 0, width, high)
        back.Dispose()
        rects = button_rects(width, dpi)
        n, x = px(16, dpi), px(12, dpi)
        if self.icon is None:
            self.icon = self._icon(Icon, n)
        if self.icon:
            g.DrawIcon(self.icon, Rectangle(x, (high - n) // 2, n, n))
        x += n + px(8, dpi)
        self.font = self.font or SystemFonts.CaptionFont
        TextRenderer.DrawText(g, NAME, self.font, Rectangle(x, 0, max(0, rects[HTMIN][0] - x - px(8, dpi)), high), color(ink),
                              F.VerticalCenter | F.Left | F.NoPrefix | F.EndEllipsis | F.SingleLine)
        for code, (a, b, c2, d) in rects.items():
            ink2 = ink
            if s.hover == code:
                down, close = s.press == code, code == HTCLOSE
                ink2 = "#ffffff" if close else self.fg
                fill = SolidBrush(color(("#b32618" if down else "#c42b1c") if close else mix(self.bg, self.fg, .16 if down else .1)))
                g.FillRectangle(fill, a, b, c2 - a, d - b)
                fill.Dispose()
            pen = Pen(color(ink2), float(max(1, px(1, dpi))))
            g.SmoothingMode = SmoothingMode.AntiAlias if code == HTCLOSE else getattr(SmoothingMode, "None")
            mx, my = (a + c2) // 2, (b + d) // 2
            for kind, *v in glyph(code, self.zoomed(), dpi):
                if kind == "line":
                    g.DrawLine(pen, mx + v[0], my + v[1], mx + v[2], my + v[3])
                else:
                    g.DrawRectangle(pen, mx + v[0], my + v[1], v[2], v[3])
            pen.Dispose()

    def _icon(self, Icon, n: int):
        for one in dict.fromkeys((self.name, "violet")):
            try:
                return Icon(str(paths.resource("ui", f"icon-{one}.ico")), n, n)
            except Exception as e:
                log.warning("제목 줄의 그림을 읽지 못함: %s %s", one, type(e).__name__)
        return False


# -------------------------------------------------------------------- 진짜 Mac
class Mac:
    def __init__(self, win, bg: str, fg: str, *_a) -> None:
        self.win, self.bg, self.fg, self.on, self.before = win, bg, fg, False, None

    def start(self) -> bool:
        self.before = (self.win.backgroundColor(), self.win.appearance())
        self.win.setTitlebarAppearsTransparent_(True)          # 버튼 셋, 옮기기, 두 번 누르기는 Mac 그대로. 줄의 바탕만 창의 색이 비침
        if self.win.respondsToSelector_("setTitlebarSeparatorStyle:"):
            self.win.setTitlebarSeparatorStyle_(1)             # 줄 아래의 선 없음
        self.on = True
        self.look(self.bg, self.fg)
        if not self.win.titlebarAppearsTransparent():
            self.stop()
        return self.on

    def stop(self) -> None:
        if self.on:
            self.on = False
            self.win.setTitlebarAppearsTransparent_(False)
            self.win.setBackgroundColor_(self.before[0])
            self._strip(self.before[0])
            self.win.setAppearance_(self.before[1])

    def look(self, bg: str, fg: str) -> None:
        import AppKit
        self.bg, self.fg = bg, fg
        if not self.on:
            return
        r, g, b = (int(bg[i:i + 2], 16) / 255 for i in (1, 3, 5))
        color = AppKit.NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, 1.0)
        self.win.setBackgroundColor_(color)
        self._strip(color)
        self.win.setAppearance_(AppKit.NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua" if dark(bg) else "NSAppearanceNameAqua"))      # 이름과 버튼이 읽히게

    def _strip(self, color) -> None:
        """pywebview가 제목 줄에 따로 칠해 둔 색(기본 회색). 그대로 두면 창의 색이 안 비침."""
        top = self.win.contentView().superview().subviews().lastObject()
        if top is not None and top != self.win.contentView() and top.respondsToSelector_("setBackgroundColor:"):
            top.setBackgroundColor_(color)

    def picture(self, _name: str) -> None:
        pass


# -------------------------------------------------------------------- 앱이 쓰는 것
class Frame:
    """main.py가 하나 만듦. state: None(이 컴퓨터에는 없음) | True(앱이 그림) | False(원래 제목 줄)."""

    def __init__(self, w, want: Callable[[], bool], look: Callable[[], str], picture: Callable[[], str], tell: Callable[[Optional[bool]], None], fail: bool = False) -> None:
        self.fail = fail               # 배포 전 검사: 다 켠 다음에 잘못된 척
        self.w, self.want, self.colors, self.which, self.tell, self.real = w, want, look, picture, tell, None
        if WIN or MAC:
            w.events.before_show += self.apply

    def _soon(self, fn) -> None:
        """창과 같은 스레드에서."""
        def run():
            try:
                fn()
            except Exception as e:
                log.warning("제목 줄: %s %s", type(e).__name__, e)
        if WIN:
            from System import Action
            form = self.w.native
            if form is not None:
                form.BeginInvoke(Action(run)) if form.InvokeRequired else run()
        elif MAC:
            import threading
            if threading.current_thread() is threading.main_thread():
                return run()
            from PyObjCTools import AppHelper
            AppHelper.callAfter(run)

    def apply(self) -> None:
        """설정대로 켜거나 끔."""
        self._soon(self._apply)

    def _apply(self) -> None:
        on = False
        try:
            if self.want():
                if self.real is None:
                    self.real = (Windows if WIN else Mac)(self.w.native, *colors(self.colors()), self.which(), lambda: self.tell(False))
                on = self.real.on or self.real.start()
                if self.fail:
                    raise RuntimeError("시험")
            elif self.real:
                self.real.stop()
        except Exception as e:
            on = False
            log.warning("원래 제목 줄을 씀: %s %s", type(e).__name__, e)
            try:
                self.real and self.real.stop()
            except Exception as e2:
                log.warning("제목 줄을 되돌리지 못함: %s %s", type(e2).__name__, e2)
        if not on:
            self.real = None
        log.info("제목 줄: %s", "앱이 그림" if on else "원래대로")
        self.tell(on)

    def look(self, bg: str, fg: str) -> None:
        self._soon(lambda: self.real and self.real.look(bg, fg))

    def picture(self) -> None:
        self._soon(lambda: self.real and self.real.picture(self.which()))
