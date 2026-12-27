"""윈도우 작업표시줄 오른쪽 아이콘: 누르면 작은 플레이어(ui/mini.html), 오른쪽 버튼은 "Karly 열기"와 "끝내기".

작은 플레이어는 처음 누를 때 만들고, 숨어 있는 동안은 앱과 끊어 두어 아무 일도 안 함.
못 만들거나 답이 없으면 예전처럼 큰 창이 열림.
"""
from __future__ import annotations

import ctypes
import logging
import threading
import time
from typing import Callable, Optional

from . import frame
from .names import SHORT

log = logging.getLogger("karly.tray")
PLAYER = True                          # False면 아이콘을 누를 때 큰 창이 바로 열리고, 메뉴의 색만 남음
FIRST_S, LATER_S = 6.0, 2.5            # 이 안에 안 뜨면 큰 창을 엶(처음에는 창을 만드느라 더 걸림)
LID_S = 0.3                            # 숨은 아이콘 창이 닫히기를 기다리는 시간. 그래도 있으면 비켜서 엶
WIDTHS = (290, 340)                    # 작게, 크게(mini.html의 body 너비와 같음)


OVERFLOW = ("TopLevelWindowForOverflowXamlIsland", "NotifyIconOverflowWindow")      # ^를 누르면 나오는 숨은 아이콘 창: 윈도우 11, 10


def place(bounds: tuple, work: tuple, at: tuple, size: tuple, s: float, lid: Optional[tuple] = None) -> tuple[int, int]:
    """작은 플레이어의 왼쪽 위 자리: 시계나 소리 조절 창처럼 작업표시줄에 붙은 구석. bounds는 화면, work는 작업표시줄을 뺀 자리, at은 누른 곳,
    lid는 아직 열려 있는 숨은 아이콘 창(왼쪽, 위, 오른쪽, 아래). 그 창은 늘 앱보다 앞에 있어서, 겹치면 그 바로 옆(왼쪽)에 나란히, 자리가 없으면 그 위로."""
    (l, t, r, b), (wl, wt, wr, wb), (x, y), (w, h) = bounds, work, at, size
    gap = round(8 * s)
    if work == bounds:                                     # 작업표시줄이 숨는 설정: 누른 곳에서 가까운 쪽에 있다고 봄
        bar = round(48 * s)
        near = min((b - y, "b"), (y - t, "t"), (x - l, "l"), (r - x, "r"))[1]
        wl, wt, wr, wb = wl + bar * (near == "l"), wt + bar * (near == "t"), wr - bar * (near == "r"), wb - bar * (near == "b")
    else:
        near = "b" if wb < b else "t" if wt > t else "l" if wl > l else "r"
    x0, y0, x1, y1 = wl + gap, wt + gap, wr - gap - w, wb - gap - h                      # 놓을 수 있는 자리의 끝
    left, top = x0 if near == "l" else x1, y0 if near == "t" else y1                     # 시계가 있는 구석

    def clear(px: int, py: int) -> bool:
        return px >= x0 and py >= y0 and px <= x1 and py <= y1 and (px + w <= lid[0] or px >= lid[2] or py + h <= lid[1] or py >= lid[3])
    if lid and not clear(left, top):
        over, beside = (left, lid[3] + gap if near == "t" else lid[1] - gap - h), (lid[2] + gap if near == "l" else lid[0] - gap - w, top)
        left, top = next((p for p in (beside, over) if clear(*p)), (left, top))
    return max(x0, left), max(y0, top)


def overflow() -> Optional[tuple]:
    """지금 보이는 숨은 아이콘 창의 자리. 없으면 None."""
    u = ctypes.windll.user32
    u.FindWindowW.restype, u.FindWindowW.argtypes = ctypes.c_void_p, (ctypes.c_wchar_p, ctypes.c_wchar_p)
    for name in OVERFLOW:
        h = u.FindWindowW(name, None)
        if not h or not u.IsWindowVisible(ctypes.c_void_p(h)):
            continue
        gone, box = ctypes.c_int(0), (ctypes.c_long * 4)()
        ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(h), 14, ctypes.byref(gone), 4)      # 윈도우가 안 보이게 가려 둔 창
        if not gone.value and u.GetWindowRect(ctypes.c_void_p(h), box) and box[2] > box[0] and box[3] > box[1]:
            return tuple(box)
    return None


class Mini:
    def __init__(self, main, url: str, show: Callable[[], None], look: Callable[[], str]) -> None:
        self.main, self.url, self._big, self.look = main, url, show, look
        self.win = self.form = None
        self.up = self.ending = self.focused = False
        self.asked = self.hid = 0.0                        # 열어 달라고 한 때, 숨긴 때
        self.bad, self.drawn = 0, False
        self.lid = None                                    # 열 때 비켜야 했던 숨은 아이콘 창
        self.anchor = None                                 # 보이지 않는 창(_front)
        self.at, self.size, self.timer = (0, 0), (WIDTHS[0], 241), None

    # ---- 아이콘을 누름(창과 같은 스레드)
    def click(self) -> None:
        try:
            now = time.monotonic()
            if self.up or now - self.hid < 0.4:            # 열린 채로 누르면 닫기만. 누르는 순간 다른 곳을 누른 셈이라 먼저 숨기도 함
                self.hide()
                self.hid = 0.0
                return
            if self.asked:
                return
            if self.bad >= 2 or not PLAYER:
                return self._big()
            import System.Windows.Forms as Forms
            p = Forms.Cursor.Position
            self.at, self.asked = (p.X, p.Y), now
            self._front()
            first = self.form is None
            if first:
                self.drawn = False
                threading.Thread(target=self._make, daemon=True).start()
            else:
                self._js("wake()")
            t = threading.Timer(FIRST_S if first else LATER_S, self._late, (now,))
            t.daemon = True
            t.start()
        except Exception as e:
            self._fail(e)

    def _front(self) -> None:
        """누른 바로 그때 보이지 않는 창으로 앞을 차지해 둠(윈도우의 아이콘 메뉴가 하는 것과 같음). 숨은 아이콘 창이 닫히고,
        화면을 다 그린 뒤에 여는 작은 플레이어도 앞으로 나올 수 있음(윈도우는 뒤에 있던 앱이 늦게 앞으로 나오는 것을 막음)."""
        try:
            if self.anchor is None:
                import System.Windows.Forms as Forms
                a = Forms.NativeWindow()
                a.CreateHandle(Forms.CreateParams())
                self.anchor = a
            ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(int(self.anchor.Handle.ToInt64())))
        except Exception as e:                             # 안 돼도 비켜서 여는 것이 남아 있음
            log.warning("작은 플레이어를 미리 앞으로: %s %s", type(e).__name__, e)

    def _lid(self) -> Optional[tuple]:
        try:
            return overflow()
        except Exception as e:
            log.warning("숨은 아이콘 창을 못 봄: %s %s", type(e).__name__, e)
            return None

    def big(self) -> None:
        """큰 창 열기."""
        self.asked = 0.0
        self.hide()
        self._big()

    def _late(self, asked: float) -> None:
        if self.asked == asked and not self.ending:
            self._fail("답이 없음")

    def _fail(self, why) -> None:
        self.asked, self.bad = 0.0, self.bad + 1
        log.warning("작은 플레이어 대신 큰 창을 엶: %s", why if isinstance(why, str) else f"{type(why).__name__} {why}")
        win, self.win, self.form, self.up = self.win, None, None, False
        if self.ending:
            return
        try:
            if win is not None:
                win.destroy()
        except Exception as e:
            log.warning("작은 플레이어를 못 닫음: %s", type(e).__name__)
        self._big()

    # ---- 창
    def _make(self) -> None:
        asked = self.asked
        try:
            import webview
            bg = frame.colors(self.look())[0]
            win = webview.create_window(SHORT, self.url, width=self.size[0], height=self.size[1], min_size=(1, 1), resizable=False, frameless=True,
                                        easy_drag=False, hidden=True, on_top=True, background_color=bg)
            if win is None or win.native is None:
                raise RuntimeError("창이 안 만들어짐")
            self._ui(lambda: self._dress(win) if self.asked == asked else win.native.Close(), win.native)      # 다르면: 기다리다 큰 창을 연 뒤
        except Exception as e:
            if self.asked == asked and not self.ending:
                self._fail(e)

    def _dress(self, win) -> None:
        import System.Windows.Forms as Forms
        form, u = win.native, ctypes.windll.user32
        h = ctypes.c_void_p(int(form.Handle.ToInt64()))
        u.SetWindowLongW(h, -20, u.GetWindowLongW(h, -20) & ~0x40000 | 0x80)       # 작업표시줄과 Alt+Tab에 안 나오게
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 33, ctypes.byref(ctypes.c_int(2)), 4)      # 윈도우 11: 둥근 모서리. 10은 모르는 값이라 무시
        except Exception:
            pass

        def closing(_s, e):
            if not self.ending and self.form is form and e.CloseReason == Forms.CloseReason.UserClosing:      # Alt+F4
                e.Cancel = True
                self.hide()
        form.FormClosing += closing
        form.Deactivate += lambda *_: self.hide() if self.up and self.form is form else None
        t = Forms.Timer()
        t.Interval = 200
        t.Tick += lambda *_: self._watch()
        self.win, self.form, self.timer = win, form, t
        if self.drawn:                                     # 화면이 먼저 다 그려졌음
            self._reveal()

    def _ui(self, fn, form=None) -> None:
        form = form or self.form
        if form is None:
            return
        from System import Action

        def go() -> None:
            try:
                fn()
            except Exception as e:
                self._fail(e)
        form.BeginInvoke(Action(go))                       # 창의 스레드에서. 기다리지 않음(여기는 앱의 다른 일이 도는 스레드)

    def _js(self, code: str) -> None:
        core = self.form.browser.webview.CoreWebView2
        if core is not None:
            core.ExecuteScriptAsync(code)                  # 답을 기다리지 않음(기다리면 이 스레드가 멈춤)

    def tell(self, what: str, w: int = 0, h: int = 0) -> None:
        """작은 플레이어 화면이 알려 줌: size(그렸고 이만큼 큼), hide(Esc), open(큰 창)."""
        if what == "size":
            if w in WIDTHS and 60 <= h <= 2000:
                self.size, self.drawn = (w, h), True
                self._ui(self._reveal)
        elif what == "hide":
            self._ui(self.hide)
        elif what == "open":
            self._ui(self.big)

    def _reveal(self) -> None:
        form = self.form
        if form is None or not (self.asked or self.up):
            return
        lid = self._lid() if not self.up else None
        if lid and time.monotonic() - self.asked < LID_S:                # 닫히는 중일 수 있음. 조금 있다 다시
            again = threading.Timer(0.03, self._ui, (self._reveal,))
            again.daemon = True
            return again.start()
        if not self.up:
            self.lid = lid                                 # 열려 있는 동안 크기가 바뀌어도 같은 자리에서
        import System.Windows.Forms as Forms
        from System.Drawing import Point, Rectangle
        u, h = ctypes.windll.user32, int(form.Handle.ToInt64())
        screen = Forms.Screen.FromPoint(Point(*self.at))
        box = lambda q: (q.Left, q.Top, q.Right, q.Bottom)
        s = u.GetDpiForWindow(ctypes.c_void_p(h)) / 96 or 1.0
        work = box(screen.WorkingArea)
        size = round(self.size[0] * s), min(round(self.size[1] * s), work[3] - work[1] - round(16 * s))
        form.Bounds = Rectangle(*place(box(screen.Bounds), work, self.at, size, s, self.lid), *size)
        if not self.up:
            self.asked, self.up, self.bad = 0.0, True, 0
            u.GetAsyncKeyState(1), u.GetAsyncKeyState(2)   # 아이콘을 누른 것은 잊음
            form.Show()
            form.Activate()
            form.browser.webview.Focus()
            self.focused = u.GetForegroundWindow() == h
            self.timer.Start()

    def _watch(self) -> None:
        """열려 있는 동안만: 다른 창으로 옮겼거나 바깥을 눌렀으면 숨김. 앞으로 못 나온 채로 뜨면 Deactivate가 안 오기 때문."""
        form = self.form
        if form is None or not self.up:
            return
        u = ctypes.windll.user32
        if u.GetForegroundWindow() == int(form.Handle.ToInt64()):
            self.focused = True
            u.GetAsyncKeyState(1), u.GetAsyncKeyState(2)
            return
        import System.Windows.Forms as Forms
        pressed = [u.GetAsyncKeyState(k) & 0x8001 for k in (1, 2)]
        if self.focused or any(pressed) and not form.Bounds.Contains(Forms.Cursor.Position):
            self.hide()

    def hide(self) -> None:
        if not self.up:
            return
        self.up, self.hid = False, time.monotonic()
        self.timer.Stop()
        self.form.Hide()
        self._js("rest()")

    def end(self) -> None:
        """큰 창이 닫힘: 남은 창이 있으면 앱이 안 끝나므로 같이 닫음."""
        self.ending = True
        import webview
        for x in list(webview.windows):
            if x is not self.main and x.native is not None:
                try:
                    x.native.Close()
                except Exception as e:
                    log.warning("작은 플레이어를 못 닫아서 바로 끝냄: %s", type(e).__name__)
                    import System.Windows.Forms as Forms
                    Forms.Application.Exit()


def dress(menu, look: Callable[[], str]) -> None:
    """오른쪽 버튼 메뉴를 앱 색으로. 진짜 윈도우 메뉴에 색만 덧칠하고, 고대비 화면에서는 윈도우 것 그대로."""
    import System.Windows.Forms as Forms
    from System.Drawing import ColorTranslator, Pen, SolidBrush
    plain, now = menu.Renderer, {}
    color = ColorTranslator.FromHtml

    def fill(g, c, rect) -> None:
        brush = SolidBrush(color(c))
        g.FillRectangle(brush, rect)
        brush.Dispose()

    def back(_s, e) -> None:
        fill(e.Graphics, now["bg"], e.AffectedBounds)

    def item(_s, e) -> None:
        from System.Drawing import Rectangle
        r = Rectangle(0, 0, e.Item.Width, e.Item.Height)
        fill(e.Graphics, now["bg"], r)
        if e.Item.Selected:
            r.Inflate(-4, -1)
            fill(e.Graphics, now["over"], r)

    def edge(_s, e) -> None:
        pen = Pen(color(now["line"]))
        e.Graphics.DrawRectangle(pen, 0, 0, e.ToolStrip.Width - 1, e.ToolStrip.Height - 1)
        pen.Dispose()
    mine = Forms.ToolStripProfessionalRenderer()           # 이 이벤트들은 윈도우가 그린 뒤에 와서 위에 덧칠하는 것
    mine.RenderToolStripBackground += back
    mine.RenderMenuItemBackground += item
    mine.RenderToolStripBorder += edge

    def opening(_s, _e) -> None:
        try:
            if Forms.SystemInformation.HighContrast:
                menu.Renderer = plain
                menu.ResetForeColor()
                menu.ResetBackColor()
                return
            bg, fg = frame.colors(look())
            now.update(bg=bg, over=frame.mix(bg, fg, .12), line=frame.mix(bg, fg, .2))
            menu.Renderer, menu.BackColor, menu.ForeColor = mine, color(bg), color(fg)
            h = ctypes.c_void_p(int(menu.Handle.ToInt64()))
            ctypes.windll.dwmapi.DwmSetWindowAttribute(h, 33, ctypes.byref(ctypes.c_int(3)), 4)      # 윈도우 11: 조금 둥글게
        except Exception as e:
            log.warning("메뉴를 앱 색으로 못 칠함: %s %s", type(e).__name__, e)
            menu.Renderer = plain
    menu.ShowImageMargin = False
    menu.Opening += opening
