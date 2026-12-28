"""이 앱을 쓸 수 있는 사람인지에 따라 앱을 열고 닫음.

정하는 것은 칼리 접속구: 칼리가 허가한 서버에 한 곳이라도 같이 있는 사람만 받음. 앱은 그 답을 따르기만 하고 서버 목록은 모름.
칼리에 닿지 않을 때는 마지막으로 확인된 때부터 GRACE_S 동안 혼자 듣기만 됨. 칼리가 안 된다고 한 사람에게는 그 시간도 없음.

state  checking 묻는 중 | setup 처음이거나, 서버를 떠나 칼리 주소가 지워짐 | login 로그인해야 함 | ok 확인됨 | grace 칼리에 안 닿지만 얼마 전에 확인됨
       denied 쓸 수 없는 사람 | offline 확인할 수 없음 | update_required, gate_outdated 버전이 안 맞아 확인할 수 없음
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from typing import Optional

from . import paths

log = logging.getLogger("karly.access")
GRACE_S = 3 * 86400          # 칼리가 꺼져 있어도 혼자 들을 수 있는 시간(12월 26일 결정). 0이면 칼리가 켜져 있을 때만
ASK_S = 8.0                  # 켰을 때 칼리의 답이 이보다 늦으면, 얼마 전에 확인된 사람은 먼저 열어 줌
STAMP_S = 600                # 연결돼 있는 동안 확인된 때를 이만큼마다 새로 적음
WHY = {
    "not_approved": "칼리가 있는 서버에 있지만, 이 앱을 쓰도록 허가된 서버가 아니에요. 허가가 필요하면 칼리 관리자에게 물어봐 주세요.",
    "not_member": "허가된 서버에 없어서 연결을 지웠어요. 그 서버에 다시 들어간 뒤 로그인하면 돼요.",
}


class Access:
    def __init__(self, core):
        self.core = core
        self.path = paths.data_dir() / "access.json"         # 마지막으로 확인된 때. 로그인을 지우거나 막히면 같이 지움
        self.state, self.why, self.message = "checking", "", ""
        self.on = False                                      # 앱을 켠 뒤부터 잠금을 지킴(core.start)
        self._since = time.monotonic()
        self._live = False                                   # 지금 칼리와 이어져 있는지
        self._stamped = 0.0
        self._left_h: Optional[int] = None
        self._watched: Optional[bool] = None

    @property
    def open(self) -> bool:
        return self.state in ("ok", "grace")

    @property
    def shut(self) -> bool:
        return self.on and not self.open

    @property
    def may_watch(self) -> bool:
        """디스코드가 켜질 때 저절로 열려도 되는지: 한 번이라도 확인된 사람만(못 쓰는 앱이 자꾸 열리지 않게)."""
        return self.state != "denied" and (self.open or self.path.exists())

    def public(self) -> dict:
        return {"open": self.open, "state": self.state, "why": self.why, "message": self.message, "left_h": self._left_h}

    # ---------------------------------------------------------------- 마지막으로 확인된 때
    def _who(self) -> str:
        """어느 로그인으로 확인됐는지: 다른 계정으로 바꾸면 앞사람의 시간을 이어받지 않게."""
        return hashlib.sha256((self.core.vault.get() or "").encode()).hexdigest()[:16]

    def _stamp(self) -> None:
        self._stamped = time.monotonic()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"at": int(time.time()), "who": self._who()}), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            log.warning("확인된 때를 적지 못함: %s", type(e).__name__)

    def left_s(self) -> float:
        """칼리 없이 더 쓸 수 있는 시간. 확인된 적이 없거나 시계가 이상하면 0."""
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            gone = time.time() - float(d["at"])
        except (OSError, ValueError, KeyError, TypeError):
            return 0.0
        if d.get("who") != self._who() or gone < -600 or not self.core.vault.get():
            return 0.0
        return max(0.0, GRACE_S - max(0.0, gone))

    def forget(self) -> None:
        self.path.unlink(missing_ok=True)

    # ---------------------------------------------------------------- 칼리의 답
    def confirmed(self) -> None:
        self._live = True
        self._stamp()
        self._set("ok")

    def saw(self, conn: dict) -> None:
        """연결 상태가 바뀜(gate.py)."""
        st, message = conn.get("state"), conn.get("message") or ""
        if st == "online":                                   # 곧 이어서 confirmed가 옴
            return
        if self._live and st in ("connecting", "offline"):   # 방금까지 이어져 있었으니 지금부터 셈
            self._stamp()
        self._live = False
        if st == "denied":
            self.forget()
            self._set("denied", WHY.get(conn.get("why"), WHY["not_member"]), conn.get("why") or "")
        elif st == "off":
            self._set("setup", WHY["not_member"] if self.why == "not_member" else "", self.why if self.why == "not_member" else "")
        elif st == "login":
            self._set("login", WHY["not_member"] if self.why == "not_member" else message)
        elif st == "connecting":
            if self.state in ("login", "setup") or self.why == "not_member":
                self._set("checking")
        elif self.left_s() > 0:
            self._set("grace")
        else:
            self._set(st if st in ("update_required", "gate_outdated") else "offline", message)

    def tick(self) -> None:
        """1초마다."""
        if self.state == "ok" and self._live and time.monotonic() - self._stamped > STAMP_S:
            self._stamp()
        elif self.state == "checking" and time.monotonic() - self._since > ASK_S and self.left_s() > 0:
            self._set("grace")
        elif self.state == "grace":
            left = self.left_s()
            if left <= 0:
                self._set("offline", "칼리와 3일 넘게 연결되지 않았어요. 다시 연결되면 바로 열려요.")
            elif int(left // 3600) != self._left_h:
                self._left_h = int(left // 3600)
                self.core.emit("access", self.public())

    def _set(self, state: str, message: str = "", why: str = "") -> None:
        if (state, message, why) == (self.state, self.message, self.why):
            return
        was_open, was = self.open, self.state
        self.state, self.message, self.why = state, message, why
        self._left_h = int(self.left_s() // 3600) if state == "grace" else None
        if state == "checking":
            self._since = time.monotonic()
        if state != was:
            log.info("앱 사용: %s", state)
        self.core.emit("access", self.public())
        if was_open and not self.open and self.on:
            self.core.close_up()
        if self.may_watch != self._watched:
            self._watched = self.may_watch
            self.core.watch_again()
