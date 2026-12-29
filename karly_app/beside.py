"""디스코드 옆에 좁은 창으로 붙어, 디스코드 창을 옮기면 따라감. 디스코드 창은 보기만 하고(자리와 크기) 건드리지 않음. 안의 글이나 이름도 읽지 않음.

내가 창을 끌어 옮기거나 크기를 바꾸거나 최대화하면 완전히 떨어지고, 창은 놓은 자리에 그 크기로 있음. 살짝 건드린 것(TWITCH)이면 제자리로. 좁은 폭(360~460) 안에서 바꾼 폭은 다음에 붙을 때 씀.
디스코드가 닫히거나 최소화되거나 옆에 자리가 없어지면 떨어지지 않고 그 자리에서 기다림. 내 손이 아니라 윈도우가 바꾼 것(배율이 다른 화면, 모니터를 뺌)은 다시 맞춤.
어디에 놓을지(place)와 무엇을 할지(Beside.tick)는 가짜 창으로 시험하고, 진짜 창은 Windows와 Mac이 맡음."""
from __future__ import annotations

import ctypes
import logging
import os
import threading
import time
from typing import Callable, NamedTuple, Optional

from .native import MAC, WIN

log = logging.getLogger("karly.beside")
NARROW, WIDE, FIRST, LOW = 360, 460, 400, 420      # 붙었을 때 폭의 끝과 처음 폭, 가장 낮은 높이(100% 화면 기준)
EXES = {"discord.exe", "discordptb.exe", "discordcanary.exe"}
NAMES = {"Discord", "Discord PTB", "Discord Canary"}
TWITCH = 16, 4                  # 옮긴 것과 크기를 바꾼 것으로 안 치는 만큼(100% 화면 기준)
SEAM = 120                      # 이어진 두 화면 사이에 끼어 있을 수 있는 작업표시줄(메뉴 막대)의 두께
STILL, MOVING = (0.04, 0.008) if WIN else (0.1, 0.016)      # 다시 보는 사이. 디스코드가 움직이는 동안만 자주


class Box(NamedTuple):
    x: int
    y: int
    w: int
    h: int

    @property
    def right(self) -> int: return self.x + self.w

    @property
    def bottom(self) -> int: return self.y + self.h


def _cover(a0: int, a1: int, parts: list[tuple[int, int]]) -> bool:
    """이어 붙인 조각들이 a0부터 a1까지를 다 담는지. 조각 사이는 작업표시줄이나 Mac의 메뉴 막대만큼 떠 있을 수 있음."""
    at = None
    for lo, hi in sorted(parts):
        if at is None and lo <= a0 < hi or at is not None and lo - at <= SEAM:
            at = max(at or hi, hi)
    return at is not None and at >= a1


def _room(x: int, d: Box, screens: list[Box], w: int, whole: bool) -> Optional[Box]:
    """x부터 폭 w로 설 수 있는 자리(위아래의 끝). 디스코드와 가장 많이 겹치는 화면으로 하고, 위아래로 이어진 화면에 걸쳐 있으면 둘을 하나로 봄."""
    side = lambda s: min(s.bottom, d.bottom) - max(s.y, d.y)               # 디스코드와 위아래로 겹치는 만큼
    if whole:
        fit = sorted((s for s in screens if x >= s.x and x + w <= s.right and side(s) > 0), key=lambda s: s.y)
    else:                                              # 좌우로 이어진 두 화면에 걸침: 둘에 다 있는 높이만
        fit = [s for s in screens if x < s.right and x + w > s.x and side(s) > 0]
        if not _cover(x, x + w, [(s.x, s.right) for s in fit]):
            return None
        top, end = max(s.y for s in fit), min(s.bottom for s in fit)
        return Box(x, top, w, end - top) if end - top >= min(d.h, 200) else None
    if not fit:
        return None
    best = max(fit, key=side)
    y, bottom = best.y, best.bottom
    for s in reversed(fit):
        if 0 <= y - s.bottom <= SEAM:
            y = s.y
    for s in fit:
        if 0 <= s.y - bottom <= SEAM:
            bottom = s.bottom
    return Box(x, y, w, bottom - y)


def place(d: Box, screens: list[Box], w: int, low: int, side: str = "right") -> tuple[Optional[Box], str]:
    """디스코드의 자리와 화면들(작업표시줄을 뺀) → 놓을 자리와 쪽. 지금 쪽에 자리가 있으면 그대로, 없으면 반대쪽, 둘 다 없으면 None.
    디스코드가 두 화면에 걸쳐 있으면 똑같이 걸친 채로 따라감."""
    for s in screens:                                  # 최대화한 창은 화면 밖으로 몇 칸 나가 있음: 화면 끝까지로 봄
        if s.x <= d.x + d.w // 2 < s.right:
            left, right = (s.x if 0 < s.x - d.x <= 16 else d.x), (s.right if 0 < d.right - s.right <= 16 else d.right)
            full = 0 < s.y - d.y <= 16 and 0 < d.bottom - s.bottom <= 16       # 위아래는 양쪽 다 삐져나왔을 때만: 아니면 두 화면에 살짝 걸친 것
            d = Box(left, s.y if full else d.y, right - left, s.h if full else d.h)
            break
    ways = (side, "left" if side == "right" else "right")
    for whole in (True, False):                        # 한 화면에 다 들어가는 쪽부터. 두 화면에 걸치는 것은 그런 쪽이 없을 때만
        for at in ways:
            room = _room(d.right if at == "right" else d.x - w, d, screens, w, whole)
            if room:
                h = min(max(d.h, low), room.h)
                return Box(d.right if at == "right" else d.x - w, max(room.y, min(d.y, room.bottom - h)), w, h), at
    return None, side


class Beside:
    """api: discord() 자리 | None(없음, 최소화), mine(), screens(), scale(), move(Box), held() 내가 이 창을 옮기거나 크기를 바꾸는 중인지, plain() 보통 창인지(최대화·전체 화면 아님),
    hidden() 안 보이는지, front() 디스코드가 맨 앞인지, lift() 디스코드 바로 뒤에 둠, begin(가장 작은 크기) 원래 자리를 돌려줌, end(원래 자리),
    wide() 붙기 전의 가장 작은 크기보다 큰지, usual() 그 가장 작은 크기로 되돌림, run(fn) 창의 스레드에서, rest(쉬어도 되는지)."""

    def __init__(self, api, tell: Callable[[dict], None], keep: Callable[[int], None] = lambda w: None) -> None:
        self.api, self.tell, self.keep = api, tell, keep
        self.on, self.width, self.side, self.want, self.seen, self.front, self.scale, self.until, self.back, self.fails = False, FIRST, "right", None, None, False, 1.0, 0.0, None, 0
        self.narrow, self.hand, self.redo, self.again, self.view, self.said = False, False, False, 0, [], None      # narrow: 떨어졌지만 아직 좁은 창, hand: 내가 창을 만지는 것을 봄, redo: 다시 옆에 놓아야 함
        self.wake, self.lock, self.turn, self.shape = threading.Event(), threading.RLock(), 0, None

    def start(self, width: int = FIRST) -> dict:
        got: list = []

        def go():
            with self.lock:
                got.append(self._start(width))
        try:
            self.api.run(go)
        except Exception as e:
            log.warning("디스코드 옆에 붙이지 못함: %s %s", type(e).__name__, e)
        return got[0] if got else {"ok": False, "message": "지금은 붙일 수 없어요. 창이 전체 화면이면 풀고 다시 눌러 주세요."}

    def _start(self, width: int) -> dict:
        if self.on:
            return {"ok": True}
        d = self.api.discord()
        if d is None:
            return {"ok": False, "message": "디스코드 창이 안 보여요. 디스코드를 열어 둔 채로 다시 눌러 주세요."}
        self.width, self.scale = max(NARROW, min(WIDE, int(width or FIRST))), self.api.scale(d)
        at, side = place(d, self.api.screens(), round(self.width * self.scale), round(LOW * self.scale))
        if at is None:
            return {"ok": False, "message": "디스코드 옆에 자리가 없어요. 디스코드 창을 조금 줄이고 다시 눌러 주세요."}
        back = self.api.begin((NARROW, LOW))
        self.back = self.back or back                               # 떼면 돌아갈 자리. 좁은 채로 다시 붙일 때는 처음 것
        self.on, self.side, self.seen, self.front, self.fails = True, side, d, self.api.front(), 0
        self.narrow, self.hand, self.redo, self.again, self.view, self.until = False, False, False, 0, self.api.screens(), time.monotonic() + 0.5
        self._move(at)
        self.api.lift()
        self._say()
        self.turn += 1
        threading.Thread(target=self._loop, args=(self.turn,), daemon=True).start()
        log.info("디스코드 옆에 붙음: %s", side)
        return {"ok": True}

    def stop(self) -> None:
        """원래 크기와 자리로."""
        def go():
            with self.lock:
                self._stop()
        self.api.run(go)

    def _stop(self) -> None:
        back, self.on, self.narrow, self.back = self.back, False, False, None
        self.wake.set()
        if back is not None:
            self.api.end(back)
        self._say()

    def _say(self, narrow: bool = False) -> None:
        """화면에 알림. on: 붙어 있음, narrow: 떨어졌지만 아직 좁은 창(넓은 창으로 돌아가는 버튼을 보임)."""
        now = {"on": self.on, "narrow": narrow}
        if now != self.said:
            self.said = now
            self.tell(dict(now))

    def _let_go(self) -> None:
        """내가 창을 옮기거나 크기를 바꿈: 놓은 자리에 그 크기로 두고 완전히 떨어짐. 아직 좁으면 가장 작은 크기는 넓어질 때까지 그대로(바로 되돌리면 창이 튐)."""
        self.on, self.narrow, self.hand, self.redo = False, True, False, False
        self.api.rest(True)
        log.info("디스코드 옆에서 떨어짐")
        self._watch()

    def _watch(self) -> float:
        """떨어진 좁은 창이 넓어졌는지. 넓어지면 가장 작은 크기를 되돌리고 돌아갈 자리도 잊음(다음에 붙을 때 그때의 자리를 새로 적음)."""
        if self.api.hidden():
            return 1.0
        plain = self.api.plain()
        if plain and not self.api.held() and self.api.wide():
            self.api.usual()
            self.narrow, self.back = False, None
        self._say(self.narrow and plain)
        return 0.5

    def _why(self, d: Optional[Box], now: float) -> bool:
        """내 손이 닿은 것을 못 봤는데 창이 달라졌을 때, 내가 아니라 컴퓨터가 바꾼 것으로 볼 까닭이 있는지. 없으면 Win+화살표처럼 내가 바꾼 것."""
        return now < self.until or self.api.screens() != self.view or d is not None and (d != self.seen or self.api.scale(d) != self.scale)

    def _mine(self, mine: Box, d: Optional[Box], now: float) -> bool:
        """창이 내가 놓은 자리에 없음. 떨어지면 True."""
        want, slip = self.want, max(abs(mine.x - self.want.x), abs(mine.y - self.want.y))
        size = max(abs(mine.w - want.w), abs(mine.h - want.h))
        hand, self.hand = self.hand, False
        if slip <= TWITCH[0] * self.scale and size <= TWITCH[1] * self.scale or not hand and self._why(d, now):
            self.again += 1
            self.redo, self.want = self.redo or hand or self.again <= 5, mine       # 다른 것이 자꾸 옮기면 싸우지 않고 그 자리에 둠. 디스코드가 움직이면 다시 맞춤
            return False
        w = round(mine.w / self.scale)
        if abs(mine.w - want.w) > TWITCH[1] * self.scale and NARROW <= w <= WIDE and min(abs(mine.x - want.x), abs(mine.right - want.right)) <= 2:      # 한쪽 끝을 잡고 좁은 폭 안에서 바꿈
            self.width = w
            self.keep(w)
        self._let_go()
        return True

    def _move(self, at: Box) -> None:
        self.api.move(at)
        self.want, self.redo = self.api.mine(), False               # 창이 받아들인 자리(가장 작은 크기 때문에 다를 수 있음)

    def tick(self) -> float:
        """한 번 보고 다음에 볼 때까지의 초."""
        api, now = self.api, time.monotonic()
        if not self.on:
            return self._watch() if self.narrow else STILL
        if api.hidden():
            return 0.3
        if not api.plain():
            self._let_go()
            return STILL
        d, mine = api.discord(), api.mine()
        if mine == self.want:
            self.hand = False
            if now >= self.until:
                self.again = 0
        elif api.held():
            self.hand = True
            return STILL                                            # 끌고 있는 동안에는 싸우지 않음
        elif self._mine(mine, d, now):
            return STILL
        if d and self.seen and api.SETTLE and d[2:] not in (self.seen[2:], self.shape):      # 맥: 독으로 빨려 들어가거나 나오는 동안에는 크기가 줄곧 바뀜. 크기가 멈춘 다음에만 따라감
            self.shape = d[2:]
            return 0.06
        if d is None:
            self.front = False
            return 0.3
        front = api.front()
        if front and not self.front:
            api.lift()
        self.front = front
        if d != self.seen or self.redo:
            self.until = now + 0.5
            self.seen, self.scale, self.view, self.redo = d, api.scale(d), api.screens(), False
            at, side = place(d, self.view, round(self.width * self.scale), round(LOW * self.scale), self.side)
            if at is None:
                self.want = mine                                    # 최대화하거나 구석으로 감: 자리가 날 때까지 그대로
            else:
                self.side = side
                if at != mine:
                    self._move(at)
        return MOVING if now < self.until else STILL

    def _loop(self, turn: int) -> None:
        while (self.on or self.narrow) and turn == self.turn:
            wait = [STILL]

            def go():
                with self.lock:
                    if turn == self.turn:
                        wait[0] = self.tick()
            try:
                self.api.run(go)
            except Exception as e:
                self.fails += 1
                log.warning("디스코드 옆: %s %s", type(e).__name__, e)
                if self.fails >= 3:                                 # 자꾸 안 되면 그만 따라감. 창은 그대로
                    self.on = self.narrow = False
                    self.api.run(lambda: self.api.rest(True))
                    self._say(True)
            self.wake.wait(wait[0])
            self.wake.clear()


# -------------------------------------------------------------------- 진짜 윈도우
class Windows:
    SETTLE = False

    def __init__(self, form, exes=EXES) -> None:
        from ctypes import wintypes as W
        P, I = ctypes.c_void_p, ctypes.c_int
        self.form, self.h, self.exes, self.d, self.looked, self.low = form, form.Handle.ToInt64(), exes, None, 0.0, None
        u = self.u = ctypes.WinDLL("user32")
        for name, res, *args in (("IsWindow", I, P), ("IsWindowVisible", I, P), ("IsIconic", I, P), ("IsZoomed", I, P), ("GetForegroundWindow", P), ("GetWindowRect", I, P, P), ("GetWindow", P, P, W.UINT),
                                 ("GetWindowThreadProcessId", W.DWORD, P, P), ("SetWindowPos", I, P, P, I, I, I, I, W.UINT), ("GetGUIThreadInfo", I, W.DWORD, P), ("GetWindowLongW", ctypes.c_long, P, I), ("ShowWindow", I, P, I), ("MonitorFromWindow", P, P, W.DWORD),
                                 ("GetMonitorInfoW", I, P, P)):
            f = getattr(u, name)
            f.restype, f.argtypes = res, args
        self.dwm, self.k = ctypes.WinDLL("dwmapi"), ctypes.WinDLL("kernel32")
        self.dwm.DwmGetWindowAttribute.argtypes = (P, W.DWORD, P, W.DWORD)
        self.k.OpenProcess.restype, self.k.OpenProcess.argtypes = P, (W.DWORD, I, W.DWORD)
        self.k.QueryFullProcessImageNameW.argtypes, self.k.CloseHandle.argtypes = (P, W.DWORD, P, P), (P,)
        self.each, self.eachm = ctypes.WINFUNCTYPE(I, P, P), ctypes.WINFUNCTYPE(I, P, P, P, P)
        u.EnumWindows.argtypes, u.EnumDisplayMonitors.argtypes = (self.each, P), (P, P, self.eachm, P)

    def run(self, fn) -> None:
        fn()                                                        # 창을 옮기는 일은 어느 스레드에서나 됨

    def _ui(self, fn) -> None:
        from System import Action
        self.form.Invoke(Action(fn)) if self.form.InvokeRequired else fn()

    def _rect(self, h, seen: bool) -> Optional[Box]:
        """seen: 눈에 보이는 테두리까지(윈도우는 창 둘레에 안 보이는 몇 칸을 더 둠)."""
        r = (ctypes.c_long * 4)()
        if not (seen and self.dwm.DwmGetWindowAttribute(h, 9, r, 16) == 0) and not self.u.GetWindowRect(h, r):
            return None
        return Box(r[0], r[1], r[2] - r[0], r[3] - r[1])

    def _exe(self, h) -> str:
        pid, n, text = ctypes.c_ulong(), ctypes.c_ulong(1024), ctypes.create_unicode_buffer(1024)
        self.u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        p = self.k.OpenProcess(0x1000, 0, pid.value)                # 이름만 볼 수 있는 권한
        if not p:
            return ""
        try:
            return os.path.basename(text.value).lower() if self.k.QueryFullProcessImageNameW(p, 0, text, ctypes.byref(n)) else ""
        finally:
            self.k.CloseHandle(p)

    def _find(self):
        """보이는 디스코드 창 가운데 가장 큰 것(알림이나 영상만 뺀 작은 창 말고)."""
        got: list = []

        def one(h, _l):
            if h != self.h and self.u.IsWindowVisible(h) and not self.u.GetWindow(h, 4):         # 다른 창에 딸린 창은 아님
                r = self._rect(h, True)
                if r and (self.u.IsIconic(h) or r.w >= 400 and r.h >= 300) and self._exe(h) in self.exes:
                    got.append((0 if self.u.IsIconic(h) else r.w * r.h, h))
            return 1
        self.u.EnumWindows(self.each(one), None)
        return max(got)[1] if got else None

    def discord(self) -> Optional[Box]:
        if not (self.d and self.u.IsWindow(self.d) and self.u.IsWindowVisible(self.d)):
            if time.monotonic() - self.looked < 1 and self.d is not None:
                return None
            self.looked, self.d = time.monotonic(), self._find() or 0
        return None if not self.d or self.u.IsIconic(self.d) else self._rect(self.d, True)

    def mine(self) -> Box:
        return self._rect(self.h, True)

    def screens(self) -> list[Box]:
        out: list = []

        class Info(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("all", ctypes.c_long * 4), ("work", ctypes.c_long * 4), ("flags", ctypes.c_ulong)]

        def one(m, _dc, _r, _l):
            i = Info(ctypes.sizeof(Info))
            if self.u.GetMonitorInfoW(m, ctypes.byref(i)):
                a, b, c, d = i.work
                out.append(Box(a, b, c - a, d - b))
            return 1
        self.u.EnumDisplayMonitors(None, None, self.eachm(one), None)
        return out

    def scale(self, _d: Box) -> float:
        try:
            x, y = ctypes.c_uint(96), ctypes.c_uint(96)
            ctypes.WinDLL("shcore").GetDpiForMonitor(ctypes.c_void_p(self.u.MonitorFromWindow(self.d or self.h, 2)), 0, ctypes.byref(x), ctypes.byref(y))
            return x.value / 96
        except (OSError, AttributeError):
            return 1.0

    def move(self, at: Box) -> None:
        full, seen = self._rect(self.h, False), self._rect(self.h, True)
        self.u.SetWindowPos(self.h, None, at.x - (seen.x - full.x), at.y - (seen.y - full.y), at.w + full.w - seen.w, at.h + full.h - seen.h, 0x214)     # 순서와 고른 창은 그대로

    def held(self) -> bool:
        """이 창을 끌거나 크기를 바꾸는 중인지(마우스, 손가락, 키보드 모두). 마우스만 보면 디스코드를 끄는 중과 헷갈림."""
        P = ctypes.c_void_p

        class Info(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("flags", ctypes.c_ulong), *((n, P) for n in ("active", "focus", "capture", "menu", "moving", "caret")), ("rect", ctypes.c_long * 4)]
        i = Info(ctypes.sizeof(Info))
        return bool(self.u.GetGUIThreadInfo(self.u.GetWindowThreadProcessId(self.h, None), ctypes.byref(i)) and i.flags & 2 and i.moving == self.h)      # GUI_INMOVESIZE

    def hidden(self) -> bool:
        return bool(self.u.IsIconic(self.h)) or not self.u.IsWindowVisible(self.h)

    def plain(self) -> bool:
        return not self.u.IsZoomed(self.h) and not self._full()

    def _full(self) -> bool:
        """영상의 전체 화면(full.py): 창틀이 없음."""
        return self.u.GetWindowLongW(self.h, -16) & 0xC00000 != 0xC00000

    def front(self) -> bool:
        return bool(self.d) and self.u.GetForegroundWindow() == self.d

    def lift(self) -> None:
        self.u.SetWindowPos(self.h, self.d, 0, 0, 0, 0, 0x13)      # 디스코드 바로 뒤로. 고른 창은 안 바꿈

    def begin(self, low: tuple) -> tuple:
        if self._full():
            raise RuntimeError("전체 화면")
        big = bool(self.u.IsZoomed(self.h))
        if big:
            self.u.ShowWindow(self.h, 9)
        back = (self._rect(self.h, False), big)
        from System.Drawing import Size

        def go():
            k = self.form.DeviceDpi / 96
            self.low = self.low or self.form.MinimumSize
            self.form.MinimumSize = Size(round(low[0] * k), round(low[1] * k))
        self._ui(go)
        return back

    def rest(self, on: bool) -> None:
        pass

    def end(self, back: tuple) -> None:
        r, big = back
        if self.u.IsZoomed(self.h):
            self.u.ShowWindow(self.h, 9)
        self.u.SetWindowPos(self.h, None, r.x, r.y, r.w, r.h, 0x214)
        self.usual()
        if big:
            self.u.ShowWindow(self.h, 3)

    def wide(self) -> bool:
        r = self._rect(self.h, False)
        return self.low is None or bool(r) and r.w >= self.low.Width and r.h >= self.low.Height

    def usual(self) -> None:
        def go():
            if self.low:
                self.form.MinimumSize, self.low = self.low, None
        self._ui(go)


# -------------------------------------------------------------------- 진짜 Mac
class Mac:
    """다른 앱 창의 자리는 허락 없이도 볼 수 있음(창의 이름과 그림만 허락이 있어야 함). 자리는 왼쪽 위에서부터 셈."""
    SETTLE = True

    def __init__(self, win, names=NAMES) -> None:
        self.win, self.names, self.d, self.looked, self.low, self.awake = win, names, 0, 0.0, None, None

    def run(self, fn) -> None:
        if threading.current_thread() is threading.main_thread():
            return fn()
        from PyObjCTools import AppHelper
        done, bad = threading.Event(), []

        def go():
            try:
                fn()
            except Exception as e:
                bad.append(e)
            finally:
                done.set()
        AppHelper.callAfter(go)
        done.wait(5)
        if bad:
            raise bad[0]

    @staticmethod
    def _top() -> float:
        import AppKit
        return AppKit.NSScreen.screens()[0].frame().size.height

    def _box(self, f) -> Box:
        return Box(round(f.origin.x), round(self._top() - f.origin.y - f.size.height), round(f.size.width), round(f.size.height))

    def discord(self) -> Optional[Box]:
        import Quartz as Q
        if self.d:
            rows = Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionIncludingWindow, self.d) or []
            for r in rows:
                if r.get("kCGWindowOwnerName") in self.names and r.get("kCGWindowIsOnscreen"):
                    b = self._bounds(r)
                    return b if b.w >= 400 and b.h >= 300 else None      # 독으로 빨려 들어가거나 나오는 동안의 작아진 자리는 안 따라감
            self.d = 0
        if time.monotonic() - self.looked < 0.25:
            return None
        self.looked, best = time.monotonic(), None
        for r in Q.CGWindowListCopyWindowInfo(Q.kCGWindowListOptionOnScreenOnly | Q.kCGWindowListExcludeDesktopElements, Q.kCGNullWindowID) or []:
            if r.get("kCGWindowOwnerName") in self.names and r.get("kCGWindowLayer") == 0 and r.get("kCGWindowOwnerPID") != os.getpid():
                b = self._bounds(r)
                if b.w >= 400 and b.h >= 300 and (best is None or b.w * b.h > best.w * best.h):
                    best, self.d = b, int(r["kCGWindowNumber"])
        return best

    @staticmethod
    def _bounds(r) -> Box:
        b = r["kCGWindowBounds"]
        return Box(round(b["X"]), round(b["Y"]), round(b["Width"]), round(b["Height"]))

    def mine(self) -> Box:
        return self._box(self.win.frame())

    def screens(self) -> list[Box]:
        import AppKit
        return [self._box(s.visibleFrame()) for s in AppKit.NSScreen.screens()]

    def scale(self, _d: Box) -> float:
        return 1.0

    def move(self, at: Box) -> None:
        import AppKit
        self.win.setFrame_display_(AppKit.NSMakeRect(at.x, self._top() - at.y - at.h, at.w, at.h), True)

    def held(self) -> bool:
        import AppKit
        return bool(AppKit.NSEvent.pressedMouseButtons()) and bool(AppKit.NSApplication.sharedApplication().isActive())      # 다른 앱(디스코드)을 끄는 중에는 이 앱이 앞에 없음

    def hidden(self) -> bool:
        return bool(self.win.isMiniaturized()) or not self.win.isVisible()

    def plain(self) -> bool:
        return not self.win.styleMask() & (1 << 14)                 # 전체 화면이 아님

    def front(self) -> bool:
        import AppKit
        app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        return bool(app) and app.localizedName() in self.names

    def lift(self) -> None:
        self.win.orderFrontRegardless()                             # 앞에 보이기만 하고 고른 앱은 안 바꿈

    def begin(self, low: tuple) -> tuple:
        if not self.plain():
            raise RuntimeError("전체 화면")
        import AppKit
        back = self.mine()
        self.low = self.low or (self.win.minSize(), self.win.contentMinSize())
        self.win.setMinSize_(AppKit.NSMakeSize(*low))
        self.win.setContentMinSize_(AppKit.NSMakeSize(*low))
        self.rest(False)
        return back

    def rest(self, on: bool) -> None:
        """맥은 앞에 없는 앱을 재움(App Nap): 그러면 몇 초씩 늦게 따라감. 따라다니는 동안만 재우지 말라고 함. 컴퓨터가 잠드는 것은 안 막음."""
        from Foundation import NSProcessInfo
        info = NSProcessInfo.processInfo()
        if on and self.awake is not None:
            info.endActivity_(self.awake)
            self.awake = None
        elif not on and self.awake is None:
            self.awake = info.beginActivityWithOptions_reason_(0xFF00EFFFFF, "디스코드 창을 따라다니는 중")

    def end(self, back: Box) -> None:
        self.rest(True)
        if self.plain():
            self.move(back)
        self.usual()

    def wide(self) -> bool:
        m = self.mine()
        return self.low is None or m.w >= self.low[0].width and m.h >= self.low[0].height

    def usual(self) -> None:
        if self.low:
            self.win.setMinSize_(self.low[0])
            self.win.setContentMinSize_(self.low[1])
            self.low = None


def make(w, tell: Callable[[dict], None], keep: Callable[[int], None]) -> Optional[Callable[[], Beside]]:
    """창이 뜬 뒤 처음 쓸 때 만듦. 이 컴퓨터에서 안 되면 None."""
    if not (WIN or MAC):
        return None
    box: list = []

    def get() -> Beside:
        if not box:
            box.append(Beside((Windows if WIN else Mac)(w.native), tell, keep))
        return box[0]
    return get
