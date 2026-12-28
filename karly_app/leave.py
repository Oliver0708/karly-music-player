"""창의 X를 눌렀을 때: 완전히 종료할지, 앱은 켜 두고 창만 닫을지. 처음에는 묻고, 고른 것은 설정의 close_to("" | "tray" | "quit").

컴퓨터를 끌 때, 새 버전으로 바꿀 때, 메뉴의 끝내기, Mac의 Cmd+Q는 여기를 거치지 않음.
묻는 창이 안 보이면(화면이 멈춤 등) 예전처럼 그냥 닫힘: 못 닫는 앱이 되지 않게.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable

log = logging.getLogger("karly.leave")
ANSWER_S = 2.0          # 이 안에 화면이 "물어보고 있어요"라고 답해야 함
AGAIN_S = 1.0           # 묻고 있는데 이만큼 지나 X를 또 누르면 닫음


class Leave:
    def __init__(self, how: Callable[[], str], can: Callable[[], bool], ask: Callable[[], None], stay: Callable[[], None], close: Callable[[], None]) -> None:
        self.how, self.can, self._ask, self._stay, self.close = how, can, ask, stay, close
        self.at, self.seen = 0.0, False

    def press(self) -> bool:
        """X를 누름. True면 닫고, False면 닫지 않음(숨겼거나 묻는 중)."""
        try:
            how = self.how()
            if how == "quit" or not self.can():
                return True
            if how == "tray":
                log.info("창만 닫고 켜 둠")
                self._stay()
                return False
            now = time.monotonic()
            if self.at:
                return now - self.at > AGAIN_S
            self.at, self.seen = now, False
            log.info("창을 닫을 때 어떻게 할지 물어봄")
            self._ask()
            t = threading.Timer(ANSWER_S, self._late, (now,))
            t.daemon = True
            t.start()
            return False
        except Exception as e:
            log.warning("닫을 때 묻지 못함: %s %s", type(e).__name__, e)
            return True

    def _late(self, at: float) -> None:
        if self.at == at and not self.seen:
            log.warning("묻는 창이 안 떠서 그냥 닫음")
            self.close()

    def answer(self, what: str) -> None:
        """화면이 알려 줌: asked(묻는 중), stay(취소), tray, quit."""
        if what == "asked":
            self.seen = True
            return
        self.at = 0.0
        log.info("고른 것: %s", {"tray": "창만 닫고 켜 둠", "quit": "완전히 종료"}.get(what, "취소"))
        if what == "tray":
            self._stay()
        elif what == "quit":
            self.close()
