"""지금 듣는 곡을 같은 서버 친구에게 보여 주기. 본인이 켠 사람만(설정 now_shown), 처음 한 번 오른쪽 창에서 물어봄.

보내는 것은 제목과 가수, 그리고 같이 듣자는 요청을 받을 수 있는지뿐입니다. 자리, 기록, 링크, 파일 이름은 보내지 않고,
내 PC에 있는 곡은 이름 없이 '내 PC에 있는 곡'이라고만 알립니다. 멈추거나, 고른 사람과 같이 듣거나, 끄면 지웁니다.
누구에게 보여 줄지는 칼리가 정하고, 칼리도 저장하지 않습니다. 칼리 쪽이 옛 버전이면 아무것도 보내지 않습니다.
"""
from __future__ import annotations

import asyncio
import time
from typing import Optional

SETTLE_S = 3.0      # 이만큼 들은 곡만 알림(넘겨 가며 고르는 동안에는 안 보냄)
QUIET_S = 5.0       # 이만큼 멈춰 있으면 지움(곡과 곡 사이의 짧은 틈에는 깜박이지 않게)


class Showing:
    def __init__(self, core):
        self.core = core
        self._told: Optional[dict] = None                    # 칼리에게 마지막으로 알린 것
        self._seen: Optional[dict] = None
        self._since = 0.0

    @property
    def chosen(self) -> Optional[bool]:
        """보여 주기로 했는지. 아직 고르지 않았으면 None."""
        s = self.core.settings
        return bool(s.get("now_shown")) if s.get("now_asked") else None

    @property
    def allowed(self) -> bool:
        core = self.core
        return bool("now_song" in core.features and core.rooms.on and self.chosen and core.settings.get("show_me")
                    and not core.party.role and not core.access.shut)

    def _hearing(self) -> Optional[dict]:
        core, t = self.core, self.core.current
        if not t or not self.allowed:
            return None
        if core.together:
            run = core.together.get("run")
            on = bool(run) and run.track is t and run.phase == "live"
        else:
            on = core.player.playing and not core.player.paused and core.player.track is t
        if not on:
            return None
        song = {"title": t.title[:120], "artist": t.artist[:120]} if t.kind == "web" else {"own": True}
        return {**song, "join": bool(core.settings.get("party_asks")) and not core.together}

    def tick(self) -> None:
        """1초마다, 그리고 설정이나 같이 듣기가 바뀔 때."""
        want, now = self._hearing(), time.monotonic()
        if want != self._seen:
            self._seen, self._since = want, now
        if want == self._told:
            return
        same = bool(want and self._told) and {**want, "join": 0} == {**self._told, "join": 0}
        if same or want is None and not self.allowed or now - self._since >= (SETTLE_S if want else QUIET_S):
            self._told = want
            asyncio.ensure_future(self.core.gate.send({"type": "now", "on": bool(want), **(want or {})}))

    def online(self) -> None:
        """새 연결: 칼리는 아무것도 모름. 듣는 중이면 곧 다시 알림."""
        self._told = None
