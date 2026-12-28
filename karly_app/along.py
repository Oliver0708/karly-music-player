"""다 같이 듣는 동안 내 PC에서도 듣기(설정의 hear_while_sharing).

통화방에 나가는 곡을 내 PC에서도 원음으로 틂. 무엇을 틀지와 언제 넘어갈지는 늘 송출(gate.ShareRun)이 정하고, 여기는 따라가기만 함:
대기열을 넘기거나 들은 횟수를 세는 일은 하지 않음. 칼리는 소리를 조금 모은 뒤에 틀므로, 그만큼 보낸 순간에 맞춰 내 PC의 소리도 시작함.

칼리가 1초마다 알려 주는 자리(tell)와 견줘 어긋난 만큼 맞춤: 조금이면 표 안 나게 1%씩 당기거나 늘리고, 크면 한 번 뜀.
칼리가 내보낸 소리가 디스코드를 거쳐 내 귀에 닿기까지는 앱이 잴 수 없음: 그만큼은 설정의 hear_delay_ms(막대)로 늦춤.
"""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from typing import TYPE_CHECKING, Optional

from . import media
from .timeline import Timeline

if TYPE_CHECKING:
    from .core import Core
    from .gate import ShareRun
    from .player import Voice

log = logging.getLogger("karly.along")
FAR_MS = 1200                   # 통화방과 이만큼 넘게 어긋난 채로
FAR_N = 3                       # 이만큼 잇달아 보이면 다시 맞춤(소식은 1초에 한 번)
NEAR_MS, LEAP_MS, TOLD = 30, 150, 3      # 통화방과 이만큼 어긋나면 맞춤, 이만큼이면 한 번에 뜀, 이만큼 재 본 가운데 값으로
HALF_MS = 10                    # 칼리는 방금 내보낸 20ms 조각의 끝을 알려 줌: 가운데로 봄
DELAY_MAX = 1500
AGAIN_S = 20.0                  # 내 PC의 소리만 끊겼을 때 다시 틀어 보는 간격


class Along:
    def __init__(self, core: "Core"):
        self.core = core
        self.run: Optional["ShareRun"] = None        # 지금 따라가는 송출
        self.voice: Optional["Voice"] = None         # 그 곡의 내 PC 소리
        self.began: tuple = (None, 0, 0.0)           # 마지막으로 소리가 나기 시작한 (송출, 자리, 때)
        self.far = 0
        self.diffs: deque[float] = deque(maxlen=TOLD)      # +면 내 PC가 앞섬(귀에 들리는 시간으로 ms)
        self.off_ms: Optional[int] = None                  # 마지막으로 잰 어긋남(기록과 시험)
        self.lag = 0.0                               # 스피커에 넘긴 뒤 들리기까지(초). 그만큼 먼저 넘김
        self.broke_at = -AGAIN_S

    @property
    def wanted(self) -> bool:
        c = self.core
        return bool(c.together and c.settings.get("hear_while_sharing")) and not c.party.role and not c.video.on and not c.access.shut

    @property
    def delay(self) -> float:
        """내 PC의 소리를 통화방보다 늦출 시간(초)."""
        try:
            return max(0, min(DELAY_MAX, int(self.core.settings.get("hear_delay_ms")))) / 1000
        except (TypeError, ValueError):
            return 0.0

    @property
    def on(self) -> bool:
        """내가 튼 소리가 아직 이 PC의 지금 소리인지."""
        return self.voice is not None and self.core.player.voice is self.voice

    def stop(self) -> None:
        """내 PC의 소리만 멈춤. 통화방은 그대로."""
        if self.on:
            self.core.player.stop()
        self.run = self.voice = None
        self.far = 0

    # ---- 송출이 알려 주는 것
    def load(self, run: "ShareRun", pos_ms: int) -> None:
        """곧 pos_ms부터 나감(새 곡, 옮긴 자리): 첫 조각까지 풀어 놓고 begin을 기다림."""
        if not self.wanted or not self._mine(run):
            return
        self._cue(run, pos_ms, None)

    def begin(self, run: "ShareRun", pos_ms: int, when: float) -> None:
        """pos_ms의 소리가 when에 통화방에서 나기 시작함."""
        self.began = (run, pos_ms, when)
        if not self.wanted or not self._mine(run):
            return
        if self.run is run and self.on and self.voice.holding:
            self.lag = self.voice.latency_ms / 1000 or self.lag
            self.core.player.release(self.voice, when + self.delay - self.lag)
        else:
            self._cue(run, pos_ms, when)

    def tell(self, run: "ShareRun", pos_ms: int, when: float) -> None:
        """칼리가 pos_ms를 when에 내보냈음: 내 PC의 소리와 견줘 맞춤."""
        v, p, speed = self.voice, self.core.player, run.speed or 1.0
        if self.run is not run or not self.on or v.holding or not v.stamp or p.paused or v.nudge or v.leap or v._dim or time.monotonic() < v.mark[0] + 0.7:
            return
        now, self.lag = time.monotonic(), v.latency_ms / 1000
        room = pos_ms - HALF_MS * speed + (now - when - self.delay) * 1000 * speed      # 지금 내 귀에 들려야 할 자리
        self.diffs.append((v.line.at(v.heard_ms) - room) / speed)
        if len(self.diffs) < TOLD:
            return
        d = sorted(self.diffs)[TOLD // 2]
        self.off_ms = round(d)
        if abs(d) >= NEAR_MS and abs(d) < FAR_MS:           # 그보다 크면 look이 처음부터 다시 맞춤
            self._shift(-d)

    def _shift(self, ms: float) -> None:
        """내 PC의 소리를 ms만큼 앞으로(+) 뒤로(-)."""
        v = self.voice
        n = int(ms * v.rate / 1000)
        if abs(ms) >= LEAP_MS:
            v.leap = n
        else:
            v.nudge = n
        self.diffs.clear()

    def delay_changed(self, was_ms: int) -> None:
        """막대를 움직임: 들으며 맞추는 것이라 바로."""
        ms = was_ms - self.delay * 1000
        if self.on and self.voice.began and not self.voice.holding and ms:
            v = self.voice
            v.leap, v.nudge = v.leap + v.nudge + int(ms * v.rate / 1000), 0
            self.diffs.clear()

    def _mine(self, run: "ShareRun") -> bool:
        t = self.core.together
        return bool(t) and t.get("run") is run and not run.replaced

    def _cue(self, run: "ShareRun", pos_ms: int, when: Optional[float]) -> None:
        p = self.core.player
        p.speed, p.keep_pitch = run.speed, run.keep_pitch
        self.run, self.far = run, 0
        self.diffs.clear()
        self.voice = p.cue(run.track, pos_ms, pos_ms, None if when is None else when + self.delay - self.lag)
        if run.phase == "paused":
            p.pause()

    def where(self, run: "ShareRun") -> Optional[float]:
        """통화방에서 지금 나는 자리. 모르면 None."""
        if run.phase in ("live", "paused"):
            who, pos, when = self.began
            gone = time.monotonic() - when
            if who is run and run.phase == "live" and not run.now_moving and 0 < gone < 2.5:      # 막 시작해서 칼리의 첫 소식이 아직 안 옴
                return Timeline(pos, run.speed, run.track.skips).at(gone * 1000)
            return run.now_ms
        if run.phase in ("karly", "error") and run.fallback and run.broke_at and run.speed == 1.0:      # 칼리가 직접 트는 중. 자리는 짐작
            at = run.played_ms + (time.monotonic() - run.broke_at) * 1000
            return at if not run.track.duration_ms or at < run.track.duration_ms + 2000 else None
        return None

    def speed(self, v: float, keep: bool) -> None:
        """배속이나 음정이 바뀌기 바로 전: 송출이 그 자리부터 다시 보내면 load로 이어짐."""
        if self.on and (v, v == 1.0 or keep) != (self.run.speed, self.run.speed == 1.0 or self.run.keep_pitch):
            self.stop()

    # ---- 1초마다, 그리고 송출의 모습이 바뀔 때마다
    def look(self) -> None:
        c = self.core
        run = c.together.get("run") if c.together else None
        if not self.wanted or run is None or run.replaced:
            if self.voice is not None:
                self.stop()
            return
        if self.run is not None and self.run is not run:                    # 앞 곡의 끝부분. 다음 곡이 준비되면 저절로 바뀜
            if self.run.end_reason != "finished":
                self.stop()
            return
        at = self.where(run)
        if at is None:
            if self.on and run.phase != "finished":                         # 줄을 서거나 끊김: 통화방에서 안 나는 곡은 내 PC에서도 안 남
                self.stop()
            return
        if not self.on:
            return
        if run.phase == "paused" or run.phase == "live":
            if c.player.paused != (run.phase == "paused"):
                c.player.pause() if run.phase == "paused" else c.player.resume()
                self.far = 0
                self.diffs.clear()
                return
        if run.phase != "live" or not run.now_moving or self.voice.holding or not self.voice.began:
            self.far = 0
            return
        self.far = self.far + 1 if abs(c.player.position_ms - (at + (self.lag - self.delay) * 1000 * run.speed)) > FAR_MS * run.speed else 0
        if self.far >= FAR_N:
            log.info("통화방과 %.1f초 어긋나서 다시 맞춤", (c.player.position_ms - at) / 1000)
            self._cue(run, int(at), time.monotonic())

    async def join(self) -> None:
        """도중에 켬(설정을 켰거나, 내 PC의 소리만 끊김): 지금 나는 자리부터."""
        c = self.core
        run = c.together.get("run") if c.together else None
        if not self.wanted or run is None or self.on or self.where(run) is None:
            return
        t = run.track
        if t.kind == "web" and not media.is_fresh(t):
            try:
                await c._make_ready(t)
            except Exception as e:
                return log.info("내 PC에서는 못 엶: %s", media.clean_error(e))
        at = self.where(run)
        if at is not None and self.wanted and self._mine(run) and not self.on and not (t.duration_ms and at > t.duration_ms - 1000):
            self._cue(run, int(at), time.monotonic())

    def broke(self) -> None:
        """내 PC의 소리만 끊김: 통화방은 그대로 두고 한 번 더 이어 봄."""
        self.voice = None
        run = self.run
        if run and run.track.kind == "web":
            media.forget_address(run.track)
        if time.monotonic() - self.broke_at >= AGAIN_S:
            self.broke_at = time.monotonic()
            asyncio.ensure_future(self.join())
