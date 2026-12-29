"""영상의 전체 화면: 창을 지금 있는 모니터에 꽉 채우고, 나올 때 들어가기 전의 자리와 최대화 그대로 돌려놓음.

창틀을 앱이 그리는 중(frame.py)이어도 됩니다. 이 컴퓨터에서 안 되면 False를 답하고, 화면(video.js)은 앱 창 안만 채웁니다. 창의 일은 모두 창과 같은 스레드에서.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
from typing import Callable

log = logging.getLogger("karly.full")
WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
STYLE, FRAME = -16, 0x00CF0000                  # GWL_STYLE, WS_OVERLAPPEDWINDOW
MAC_FULL, MAC_CAN = 1 << 14, 1 << 7             # NSWindowStyleMaskFullScreen, NSWindowCollectionBehaviorFullScreenPrimary


class Full:
    def __init__(self, w, bar, busy: Callable[[], bool] = lambda: False) -> None:
        """bar: 앱이 그리는 제목 줄(Frame), busy: 창의 크기를 다른 것이 정하는 중(디스코드 옆)."""
        self.w, self.bar, self.busy, self.on, self.back = w, bar, busy, False, None

    def set(self, on: bool, wait: float = 3.0) -> bool:
        """켜거나 끔. 작업 스레드에서 부름. 정말 그렇게 되었는지를 답함."""
        if not (WIN or MAC) or on and self.busy():
            return False
        done, got = threading.Event(), []

        def run():
            try:
                got.append((self._win if WIN else self._mac)(bool(on)))
            except Exception as e:
                log.warning("전체 화면: %s %s", type(e).__name__, e)
            finally:
                done.set()
        self.bar._soon(run)
        return done.wait(wait) and bool(got and got[0])

    # ---- 윈도우: 테두리를 떼고 모니터 크기로
    def _win(self, on: bool) -> bool:
        if on == self.on:
            return True
        from .frame import RECT
        P, U, I, N = ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ssize_t
        u, h = ctypes.WinDLL("user32", use_last_error=True), P(int(self.w.native.Handle.ToInt64()))
        for name, res, *args in (("GetWindowLongPtrW", N, P, I), ("SetWindowLongPtrW", N, P, I, N), ("GetWindowPlacement", I, P, P), ("SetWindowPlacement", I, P, P), ("IsIconic", I, P),
                                 ("SetWindowPos", I, P, P, I, I, I, I, U), ("MonitorFromWindow", P, P, U), ("GetMonitorInfoW", I, P, P)):
            f = getattr(u, name)
            f.restype, f.argtypes = res, args
        strip = getattr(getattr(self.bar.real, "strip", None), "api", None) and self.bar.real
        if on:
            if u.IsIconic(h):
                return False
            info, place = (ctypes.c_uint32 * 10)(40), (ctypes.c_uint32 * 11)(44)
            if not u.GetWindowPlacement(h, ctypes.byref(place)) or not u.GetMonitorInfoW(u.MonitorFromWindow(h, 2), ctypes.byref(info)):
                return False
            style = u.GetWindowLongPtrW(h, STYLE)
            r = RECT(*(ctypes.c_int32(v).value for v in info[1:5]))
            self.back, self.on = (style, place), True
            if strip:
                strip.whole(True)
            u.SetWindowLongPtrW(h, STYLE, style & ~FRAME)
            u.SetWindowPos(h, None, r.left, r.top, r.right - r.left, r.bottom - r.top, 0x0220)      # NOOWNERZORDER | FRAMECHANGED
            return True
        (style, place), self.back, self.on = self.back, None, False
        now = u.GetWindowLongPtrW(h, STYLE)
        u.SetWindowLongPtrW(h, STYLE, now | style & FRAME)
        if strip:
            strip.whole(False)
        u.SetWindowPlacement(h, ctypes.byref(place))
        u.SetWindowPos(h, None, 0, 0, 0, 0, 0x0227)                                                  # NOSIZE | NOMOVE | NOZORDER | NOOWNERZORDER | FRAMECHANGED
        return True

    # ---- Mac: 초록 버튼과 같은 전체 화면
    def _mac(self, on: bool) -> bool:
        win = self.w.native
        is_full = bool(win.styleMask() & MAC_FULL)
        if on:
            self.on, self.back = True, is_full                                                       # 들어가기 전부터 전체 화면이었으면 나올 때도 그대로
            if not is_full:
                win.setCollectionBehavior_(win.collectionBehavior() | MAC_CAN)
                win.toggleFullScreen_(None)
            return True
        was, self.on, self.back = self.back, False, None
        if is_full and was is False:
            win.toggleFullScreen_(None)
        return True
