"""내 PC에서 혼자 듣기: ffmpeg로 풀어서(원래 샘플레이트 그대로, 32bit float) 스피커로 보냄.

장치가 그 샘플레이트를 받으면 하이레스(예: 96kHz)를 그대로 내보내고, 안 받으면 48kHz로 바꿉니다.
곡이 저절로 끝날 때는 다음 곡과 겹치게 할 수 있습니다(plan_fade). 두 곡을 저마다 스피커로 내보내고 크기만 바꿉니다.
소리 장치가 없거나 sounddevice가 없으면 시간만 흐르는 '무음 출력'으로 동작합니다(시험, 서버 PC).
나가던 장치가 바뀌거나 빠지면 그 자리에서 새 장치로 옮기고, 무음 출력이다가 장치가 생기면 소리가 다시 나옵니다(speaker.py).
"""
from __future__ import annotations

import logging
import math
import subprocess
import sys
import threading
import time
from collections import deque
from typing import Callable, Optional

from . import speaker
from .media import AudioError, Track, ffmpeg_input_args, tool
from .timeline import Timeline

log = logging.getLogger("karly.player")
CHANNELS = 2
BLOCK = 2048
HOLD_MS = 10_000                # 겹치기 이만큼 전에 다음 곡을 미리 풀어 놓음(유튜브가 늦게 열어 줄 때가 있어서 넉넉히)
LATE_MIN_MS = 1500              # 다음 곡이 늦게 열리면 남은 만큼만 겹침. 이만큼도 안 남았으면 겹치지 않음
CUT_MS = 5000                   # 링크 곡이 끝까지 이만큼 넘게 남았는데 오류를 남기고 끝났으면 도중에 끊긴 것
HOLD_MAX_S = 3.0                # 같이 듣기에서 시작 시각을 기다리는 시간
GLIDE, QUICK = 1.5, 30.0       # 소리 크기 맞추기가 듣는 중에 바뀔 때 1초에 옮기는 크기(dB): 곡을 다 재서 알게 됐을 때는 표 안 나게, 켜고 끌 때는 곧바로
MOVE_S = 1.5                    # 장치를 옮길 때 다른 곡이 스피커를 비켜 주기를 기다리는 시간


def late_ms(fade_ms: int) -> int:
    """앞 곡이 이보다 적게 남았으면 겹치지 않음."""
    return min(LATE_MIN_MS, fade_ms // 2)


class Voice:
    """스피커로 나가는 곡 하나. 곡이 겹치는 동안에는 둘이 같이 나감(저마다 자기 샘플레이트로)."""

    def __init__(self, track: Track, start_ms: int, gen: int, speed: float = 1.0, keep_pitch: bool = True):
        self.line = Timeline(start_ms, speed, track.skips, keep_pitch)       # 배속과 건너뛸 구간: 내보낸 만큼이 곡의 어디인지
        self.track, self.base_ms, self.gen = track, self.line.start_ms, gen
        self.rate = speaker.pick_rate(track.sample_rate or 48000, CHANNELS)
        self.frames = 0                          # 내보낸 샘플 수
        self.go = threading.Event()              # 다음 곡은 미리 풀어 놓고 이 신호를 기다림
        self.ready = False                       # 첫 조각과 스피커까지 준비됨
        self.dropped = False                     # 준비했지만 안 쓰게 됨
        self.null = False                        # 소리 장치가 없음
        self.retry = 0.0                         # 장치를 못 열었을 때 다시 해 볼 시각
        self.proc: Optional[subprocess.Popen] = None
        self.fade_in = self.fade_out = 0         # 겹치는 길이(샘플)
        self.out_from = 0                        # 작아지기 시작한 자리(샘플)
        # 고른 사람과 같이 듣기(party): 정한 시각에 시작하고, 조금 어긋나면 표 안 나게 맞춤
        self.holding = False                     # 첫 조각까지 풀어 놓고 party가 시각을 정해 주기를 기다림
        self.when: Optional[float] = None        # 소리를 시작할 시각(time.monotonic)
        self.catch_up = False                    # 그 시각을 지나서 준비됐으면 지난 만큼 건너뛰고 시작
        self.origin_ms = 0.0                     # 만든 사람의 소리로 치면 몇 ms째에서 시작했는지
        self.latency_ms = 0.0                    # 스피커에 넘긴 뒤 들리기까지
        self.stamp = 0.0                         # 마지막 조각을 넘긴 시각. 멈춰 있으면 0
        self.mark = (0.0, 0)                     # 소리가 나기 시작한(멈췄다 다시 나온 것도) 시각과 그때까지 내보낸 샘플 수
        self.realign = False                     # 다시 틀 때 when에 맞춰 기다리거나 넘김
        self.nudge = 0                           # 더 건너뛸(+), 늘일(-) 샘플. 한 번에 1%씩
        self.leap = 0                            # 한 번에 건너뛸(+), 쉬었다 이을(-) 샘플. 뚝 소리가 안 나게 앞 조각은 작아지고 뒤 조각은 커짐
        self._dim = 0                            # 1: 작아져서 곧 뜀, 2: 뛰었고 이제 커짐
        self.began = False                       # 소리가 나가기 시작함
        self.db = 0.0                            # 소리 크기 맞추기: 이 곡 전체에 거는 크기(dB). 0이면 원음 그대로

    @property
    def pos_ms(self) -> int:
        return self.line.at(self.frames * 1000 / self.rate)

    @property
    def left_ms(self) -> float:
        """끝까지 남은 실제 시간(배속과 건너뛸 구간을 셈)."""
        return self.line.length(self.track.duration_ms) - self.frames * 1000 / self.rate

    @property
    def heard_ms(self) -> float:
        """시작한 뒤 귀에 들린 만큼(실제 시간). 조각 단위로만 세면 40ms씩 튀어서, 마지막 조각을 넘긴 뒤 흐른 시간을 더함."""
        frames, at = self.frames, self.stamp
        extra = min((time.monotonic() - at) * 1000, BLOCK * 1000 / self.rate) if at else 0.0
        return max(0.0, frames * 1000 / self.rate - self.latency_ms + extra)

    def shift(self, a, n: int):
        """nudge만큼 이번 조각을 아주 조금 줄이거나 늘림. (바뀐 조각, 내보낼 샘플 수). a가 없으면 수만."""
        k = max(-(n // 100), min(n // 100, self.nudge, n - 1))
        self.nudge -= k
        m = n - k
        if a is None or not k:
            return a, m
        import numpy as np
        x = np.linspace(0, n - 1, m)
        i = np.minimum(x.astype(np.int64), n - 2)
        f = (x - i).astype(np.float32)[:, None]
        return a[i] * (1 - f) + a[i + 1] * f, m

    def dip(self, a):
        """leap 앞뒤의 조각: 작아지거나 커짐. a가 없으면(무음 출력) 차례만 넘어감."""
        way, self._dim = self._dim, 0 if self._dim == 2 else 1
        if a is None:
            return None
        import numpy as np
        ramp = np.linspace(0, 1, len(a), dtype=np.float32)
        return a * (ramp if way == 2 else ramp[::-1])[:, None]

    @property
    def done(self) -> bool:
        return bool(self.fade_out) and self.frames >= self.out_from + self.fade_out

    def even(self, n: int, aim: float, rate: float):
        """이번 조각에 걸 맞춤 크기. 보통은 곡 내내 같은 수 하나이고, 바뀌는 동안에만 조각 안에서 이어지게 옮김(뚝 소리가 안 나게)."""
        was, step = self.db, rate * n / self.rate
        self.db = aim if abs(aim - was) <= step else was + (step if aim > was else -step)
        if self.db == was:
            return 10 ** (was / 20)
        import numpy as np
        return (10 ** (np.linspace(was, self.db, n + 1, dtype=np.float32)[1:] / 20))[:, None]

    def gain(self, n: int):
        """이번 조각의 크기. 겹치지 않을 때는 None(원음 그대로)."""
        if not self.fade_out and self.frames >= self.fade_in:
            return None
        import numpy as np
        g = np.ones((n, 1), dtype=np.float32)
        if self.fade_in:
            g *= np.clip((np.arange(n) + self.frames) / self.fade_in, 0.0, 1.0)[:, None]
        if self.fade_out:
            g *= np.clip(1.0 - (np.arange(n) + self.frames - self.out_from) / self.fade_out, 0.0, 1.0)[:, None]
        return g


class LocalPlayer:
    def __init__(self, on_end: Callable[[Track], None], volume: float = 0.7,
                 on_error: Callable[[str], None] = lambda text: None,
                 on_cross: Callable[[Track, Track, int], None] = lambda old, new, gen: None,
                 on_change: Callable[[], None] = lambda: None,
                 on_broken: Optional[Callable[[Track, int, AudioError, int, bool], None]] = None):
        self.on_end = on_end
        self.on_error = on_error
        self.on_cross = on_cross        # 다음 곡과 겹치기 시작함(이때부터 다음 곡이 지금 곡)
        self.on_change = on_change
        self.on_broken = on_broken      # 링크 곡의 음원을 못 열거나 끊김: (곡, 위치, 까닭, gen, 미리 풀던 다음 곡인지)
        self.volume = volume
        self.meter, self.loud, self._loud_at = False, None, 0.0      # 소리 크기를 셀지(core가 정함), 마지막 크기, 센 시각
        self.speed = 1.0
        self.tap = None                 # 노래방을 친구에게 들려줄 때(air.py): 스피커에 넘기는 소리를 (Voice, 처음 샘플, 소리)로도 줌
        self.tone: list[str] = []       # 노래방(sing.py)이 거는 거르개: 목소리 줄이기와 키. 다음에 여는 곡부터
        self.level: Callable[[Track], float] = lambda track: 0.0      # 소리 크기 맞추기: 이 곡에 걸 크기(dB). core가 정함(loudness.py)
        self._quick = 0.0               # 켜거나 끈 뒤 이때까지는 빨리 옮김
        self.keep_pitch = True          # 배속에도 음정 그대로. 끄면 테이프처럼 같이 바뀜
        self.track: Optional[Track] = None
        self.playing = False
        self.paused = False
        self.out_rate = 0
        self._base_ms = 0
        self._threads: list[threading.Thread] = []
        self._spawning = threading.Lock()                       # _threads에는 이미 시작한 스레드만 보이게
        self._gen = 0                   # 사람이 곡이나 위치를 바꿀 때마다 늘어남(옛 스레드 정리). 겹쳐서 넘어갈 때는 그대로
        self._lock = threading.Lock()
        self._procs: set[subprocess.Popen] = set()
        self._voice: Optional[Voice] = None                     # 지금 곡
        self._ended: Optional[Voice] = None                     # 끝까지 튼 곡(위치를 그 끝으로 보여 줌)
        self._tail: Optional[Voice] = None                      # 겹치며 작아지는 앞 곡
        self._plan: Optional[tuple[Track, int]] = None          # (다음 곡, 겹치는 ms)
        self._held: Optional[Voice] = None                      # 미리 풀어 둔 다음 곡
        self.crossed_ms = 0                                     # 마지막으로 겹친 길이
        self.no_cross = ""                                      # 겹치려다 못 한 까닭(기록에 남김)
        self.null_output = False
        self.error = ""
        self.hold = False                                       # 참이면 새 곡을 풀어만 놓고 party가 시작 시각을 정함

    # ---- 위치
    @property
    def voice(self) -> Optional[Voice]:
        return self._voice

    @property
    def position_ms(self) -> int:
        v = self._voice or self._ended
        if not self.track or v is None:
            return self._base_ms
        return v.pos_ms

    @property
    def at_end(self) -> bool:
        """끝까지 튼 채로 멈춰 있음(다시 누르면 처음부터여야 함)."""
        v = self._ended
        return v is not None and v.track.duration_ms > 0 and v.left_ms < 1500

    @property
    def ended_early_ms(self) -> float:
        """끝까지 튼 곡이 알려진 길이보다 얼마나 일찍 끝났는지."""
        v = self._ended
        return max(0.0, v.left_ms) if v else 0.0

    @property
    def left_ms(self) -> float:
        v = self._voice
        return v.left_ms if v else 0.0

    @property
    def gen(self) -> int:
        return self._gen

    def _listen(self, a) -> None:
        """지금 소리의 크기 하나(0~1). 레코드에 새겨지는 홈의 굵기로만 씀. 0.5초에 한 번, 드문드문 뽑아 셈해서 소리를 늦추지 않음."""
        now = time.monotonic()
        if now - self._loud_at < 0.5:
            return
        self._loud_at = now
        try:
            x = a[::16]
            self.loud = round(max(0.0, min(1.0, 1.15 + math.log10(float((x * x).mean()) + 1e-9) / 3.4)), 2)      # 대략 -39dB부터 -4dB까지를 0~1로
        except Exception:
            self.meter, self.loud = False, None

    def state(self) -> dict:
        return {"playing": self.playing and not self.paused, "paused": self.paused,
                "position_ms": self.position_ms, "speed": self.speed, "keep_pitch": self.keep_pitch, "out_rate": self.out_rate, "volume": self.volume,
                "null_output": self.null_output, "error": self.error, "fading": self._tail is not None, "even_db": round(v.db, 1) if (v := self._voice) else 0.0}

    # ---- 조작
    def play(self, track: Track, start_ms: int = 0, paused: bool = False) -> None:
        self._begin(track, start_ms, paused, self.hold)

    def cue(self, track: Track, start_ms: int, origin_ms: float, when: Optional[float]) -> Voice:
        """같이 듣기를 받는 쪽: when에 맞춰 시작. 아직 모르면(None) 풀어 놓고 release를 기다림."""
        return self._begin(track, start_ms, False, when is None, when, origin_ms, True)

    def release(self, v: Voice, when: Optional[float]) -> None:
        v.when, v.holding = when, False
        v.go.set()

    def _begin(self, track: Track, start_ms: int, paused: bool, hold: bool, when: Optional[float] = None, origin_ms: float = 0.0,
               catch_up: bool = False) -> Voice:
        self.stop()
        self.track = track
        with self._lock:
            self._gen += 1
            v = Voice(track, start_ms, self._gen, self.speed, self.keep_pitch)
            v.holding, v.when, v.origin_ms, v.catch_up = hold, when, origin_ms, catch_up
            if not hold:
                v.go.set()
            self._take(v)
        self.playing, self.paused, self.error = True, paused, ""
        self._spawn(v)
        return v

    def _take(self, v: Voice) -> None:
        """v를 지금 곡으로."""
        self._voice, self._ended, self.track, self.no_cross = v, None, v.track, ""
        self._base_ms, self.out_rate, self.null_output = v.base_ms, v.rate, v.null

    def _spawn(self, v: Voice) -> None:
        th = threading.Thread(target=self._run, args=(v,), daemon=True)
        with self._spawning:                    # 막 만드는 사이에 끄면 시작도 안 한 것을 기다리다 오류가 나던 것
            self._threads = [t for t in self._threads if t.is_alive()] + [th]
            th.start()

    def park(self, track: Track, pos_ms: int) -> None:
        """틀지는 않고 자리만 잡아 둠: 재생을 누르면 그 자리부터."""
        self.track, self._ended, self._base_ms = track, None, pos_ms

    def pause(self) -> None:
        if self.playing:
            self.paused = True

    def resume(self, when: Optional[float] = None) -> None:
        """when: 이 곡의 첫소리가 났어야 하는 시각. 주면 그 시각에 맞는 자리에서 이어짐(같이 듣기를 받는 쪽)."""
        v = self._voice
        if v and when is not None:
            v.when, v.nudge, v.realign = when, 0, True
        if self.playing:
            self.paused = False

    def seek(self, pos_ms: int) -> None:
        if self.track:
            self.play(self.track, pos_ms, **({"paused": True} if self.paused else {}))

    def set_speed(self, v: float, keep_pitch: Optional[bool] = None) -> None:
        """배속과 음정. 듣는 중이면 지금 자리에서 바로 바뀜(자리 옮기기와 같은 방식)."""
        old = (self.speed, self.speed == 1.0 or self.keep_pitch)
        self.speed, self.keep_pitch = v, self.keep_pitch if keep_pitch is None else keep_pitch
        if self.playing and old != (v, v == 1.0 or self.keep_pitch):
            self.seek(self.position_ms)

    def set_volume(self, v: float) -> None:
        self.volume = max(0.0, min(1.0, float(v)))

    def level_changed(self) -> None:
        """소리 크기 맞추기를 켜거나 끔: 듣는 곡도 바로(짧게 이어서) 바뀜."""
        self._quick = time.monotonic() + 2.0

    def plan_fade(self, now: Track, nxt: Optional[Track], fade_ms: int = 0) -> None:
        """지금 곡(now)이 저절로 끝날 때 nxt와 fade_ms 동안 겹치게 해 둠. nxt가 없으면 그 계획을 없앰.
        곡을 바꾸거나 멈추거나 자리를 옮기면 계획도 없어지므로 다시 불러야 함."""
        with self._lock:
            plan = (nxt, fade_ms) if nxt is not None and fade_ms > 0 and self._voice and self._voice.track is now else None
            old = self._plan
            if (plan is None and old is None) or (plan and old and plan[0] is old[0] and plan[1] == old[1]):
                return                                          # 그대로
            self._plan = plan
            self._drop_held()

    def _drop_held(self) -> None:
        v, self._held = self._held, None
        if v:
            v.dropped = True
            if v.proc and v.proc.poll() is None:
                v.proc.kill()

    def stop(self) -> None:
        """멈추고 위치는 기억(다 같이 듣기가 끝나면 그 자리부터 다시 틀 수 있게)."""
        with self._lock:
            keep = self.position_ms
            self._gen += 1
            self._voice = self._ended = self._tail = self._plan = None
            self._drop_held()
            self.playing = False
            self.paused = False
            self._base_ms, self.error = keep, ""
        self._close()

    def quit(self, timeout: float = 2.0) -> bool:
        """앱을 끌 때: 멈추고 재생 스레드가 스피커를 다 닫을 때까지 기다림.
        소리를 쓰는 중에 프로그램이 끝나면 '예기치 않게 종료'가 뜸."""
        self.stop()
        until = time.monotonic() + timeout
        with self._spawning:
            threads = [t for t in self._threads if t is not threading.current_thread()]
        for t in threads:
            t.join(max(0.0, until - time.monotonic()))
        return not any(t.is_alive() for t in threads)

    def _close(self) -> None:
        """ffmpeg만 끊음. 스피커는 그걸 쓰는 재생 스레드가 직접 닫음: 소리를 쓰는 도중에
        다른 스레드가 닫으면 PortAudio가 -9986 오류를 냄."""
        for p in list(self._procs):
            if p.poll() is None:
                p.kill()

    # ---- 겹치기 (지금 곡의 스레드가 부름)
    def _maybe_cross(self, v: Voice) -> None:
        plan = self._plan
        if plan is None or v is not self._voice:
            return
        nxt, fade_ms = plan
        left = v.left_ms - fade_ms
        if left > HOLD_MS:
            return
        with self._lock:
            if v.gen != self._gen or v is not self._voice or self._plan is not plan:
                return
            late = late_ms(fade_ms)
            if self._held is None and v.left_ms > late:         # 조금 앞서 다음 곡을 풀어 놓기 시작
                self._held = Voice(nxt, 0, v.gen, self.speed, self.keep_pitch)
                self._spawn(self._held)
            if self._held is None:                              # 끝나기 직전에 정해진 계획
                self._plan, self.no_cross = None, "끝나기 직전에 정해짐"
                return
            if left > 0 or (not self._held.ready and v.left_ms > late):         # 늦게 열리면 남은 만큼이라도 겹치게 기다림
                return
            held, self._plan = self._held, None
            # 끝날 때까지 준비가 안 됐거나, 스피커를 하나 더 못 열었거나, 거의 다 끝났으면 겹치지 않고 보통대로 넘어감
            if not held.ready or (held.null and not v.null) or v.left_ms <= late:
                self.no_cross = "다음 곡이 끝날 때까지 안 열림" if not held.ready else "스피커를 하나 더 못 엶" if held.null and not v.null else "너무 늦게 준비됨"
                self._drop_held()
                if not held.ready:
                    self._broken(held, "겹칠 때까지 열리지 않음", True)
                return
            self.crossed_ms = fade_ms = int(min(fade_ms, v.left_ms))           # 늦게 준비됐으면 남은 만큼만
            v.fade_out, v.out_from = max(1, v.rate * fade_ms // 1000), v.frames
            held.fade_in = max(1, held.rate * fade_ms // 1000)
            self._held, self._tail = None, v
            self._take(held)
            held.go.set()
        self.on_cross(v.track, held.track, v.gen)

    def _broken(self, v: Voice, said: str, held: bool = False) -> bool:
        """링크 곡의 음원을 못 씀: 까닭을 기록하고 core에 알림(새 주소로 다시 해 보게)."""
        e = AudioError(said)
        log.warning("음원을 열지 못함%s: %s (%s), 위치 %d초", " (미리 준비하던 다음 곡)" if held else "", e, e.why, v.pos_ms // 1000)
        if v.track.kind != "web" or self.on_broken is None:
            return False
        self.on_broken(v.track, v.pos_ms, e, v.gen, held)
        return True

    # ---- 본체 (스레드)
    def _run(self, v: Voice) -> None:
        def live() -> bool:
            return v.gen == self._gen and not v.dropped

        def fail(text: str) -> None:
            if live() and v is self._voice:
                self.error, self.playing = text, False
        ffmpeg = tool("ffmpeg")
        if not ffmpeg:
            return fail("ffmpeg가 없어요")
        feed = getattr(v.track, "feed", None)        # 같이 듣는 사람의 앱이 보내 주는 소리(배속과 건너뛰기는 이미 되어 있음)
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
               *(feed.INPUT if feed else ffmpeg_input_args(v.track, v.base_ms / 1000)), "-map", "0:a:0", "-vn",
               *(["-af", ",".join(v.line.filters(self.tone, v.rate))] if (self.tone or not v.line.plain) and not feed else []),
               "-ac", str(CHANNELS), "-ar", str(v.rate), "-f", "f32le", "pipe:1"]
        kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    stdin=subprocess.PIPE if feed else subprocess.DEVNULL, **kw)
        except OSError as e:
            return fail(f"재생 실패: {e}")
        self._procs.add(proc)
        v.proc = proc
        said: deque[bytes] = deque(maxlen=20)        # ffmpeg가 남긴 말의 끝부분: 못 열었을 때 까닭을 알려고

        def listen() -> None:
            for part in iter(lambda: proc.stderr.read1(2000), b""):
                said.append(part)
        ear = threading.Thread(target=listen, daemon=True)
        ear.start()

        def last_words() -> str:
            ear.join(1.0)
            return b"".join(said).decode("utf-8", "replace").strip()
        if not live():
            proc.kill()
            self._procs.discard(proc)
            return
        if feed:
            threading.Thread(target=feed.pump, args=(proc.stdin, live), daemon=True).start()
        bytes_per_frame = 4 * CHANNELS
        got_any = failed = False
        broken = ""                                  # 링크 곡을 못 열었거나 도중에 끊김: ffmpeg가 남긴 말
        raw, due = b"", 0.0
        out = self._open_output(v)
        if out is not None:
            v.latency_ms = min(500.0, max(0.0, out.latency * 1000))
        try:
            if not v.go.is_set():                    # 겹칠 다음 곡: 첫 조각까지 받아 두고 신호를 기다림
                raw = proc.stdout.read(BLOCK * bytes_per_frame)
                v.ready = bool(raw)
                if not raw and live() and v is not self._voice:      # 지금 곡(시작 시각을 기다리는 것)은 아래에서 처리함
                    self._broken(v, last_words(), True)
                until = time.monotonic() + HOLD_MAX_S
                while live() and not v.go.wait(0.02):
                    if self._moved(v, out):
                        out = self._move(v, out, live, False)
                    if v.holding and not v.catch_up and (not raw or time.monotonic() > until):
                        v.go.set()                   # party가 시각을 안 정해 줘도 내 소리는 나가야 함
            if v.when is not None and live():
                raw = self._line_up(v, proc, raw, bytes_per_frame, live)
            if out is not None and live():
                try:
                    out.start()
                except Exception as e:
                    out = self._no_speaker(v, e, out)
            if out is not None:
                v.latency_ms = min(500.0, max(0.0, out.latency * 1000))
            v.began = True
            while live() and not v.done:
                if self._moved(v, out):
                    out, due = self._move(v, out, live), 0.0
                    continue
                if self.paused:
                    due = v.stamp = 0.0
                    time.sleep(0.05)
                    continue
                if v.realign:
                    v.realign = False
                    raw = self._line_up(v, proc, raw, bytes_per_frame, live)
                    continue
                if v._dim == 1:
                    raw = self._leap(v, proc, raw, bytes_per_frame, live, out)
                self._maybe_cross(v)
                raw = raw or proc.stdout.read(BLOCK * bytes_per_frame)
                if not raw:
                    if live() and v is self._voice:
                        cut = got_any and v.track.kind == "web" and v.track.duration_ms and v.left_ms > CUT_MS
                        if not got_any or cut:                    # 한 조각도 못 받았거나 도중에 끊김: 곡이 끝난 게 아님
                            words = last_words()
                            if not got_any or words:
                                broken = words or "ffmpeg가 말없이 끝남"
                    break
                got_any = True
                n = len(raw) // bytes_per_frame
                if not v.stamp:                      # 소리가 막 나기 시작함(멈췄다 다시 나온 것도)
                    v.mark, v.db = (time.monotonic(), v.frames), self.level(v.track)
                dip = bool(v.leap or v._dim)
                if out is None:                      # 무음 출력: 재생 속도로 시간만 흐름
                    dip and v.dip(None)
                    if self.tap:
                        import numpy as np
                        self.tap(v, v.frames, np.frombuffer(raw[:n * bytes_per_frame], dtype=np.float32).reshape(-1, CHANNELS))
                    now = time.monotonic()           # 조금씩 늦게 깨어나도 밀리지 않게, 다음에 깰 시각을 이어서 셈
                    due = max(due or now, now - 1.0) + (v.shift(None, n)[1] if v.nudge else n) / v.rate
                    time.sleep(max(0.0, due - now))
                else:
                    import numpy as np
                    a = np.frombuffer(raw[:n * bytes_per_frame], dtype=np.float32).reshape(-1, CHANNELS)
                    g = v.gain(n)
                    if g is not None:
                        a = a * g
                    if v.nudge:
                        a = v.shift(a, n)[0]
                    if dip:
                        a = v.dip(a)
                    if self.meter:
                        self._listen(a)
                    aim = self.level(v.track)
                    if aim or v.db:
                        a = a * v.even(len(a), aim, QUICK if time.monotonic() < self._quick else GLIDE)
                    if self.tap:
                        self.tap(v, v.frames, np.asarray(a, dtype=np.float32))
                    try:
                        out.write((a * (self.volume ** 2)).astype(np.float32))   # 귀에 자연스럽게 제곱 곡선
                    except Exception as e:
                        if speaker.system is None or not live():
                            raise
                        log.info("스피커가 소리를 안 받음: %s", e)             # 장치가 빠짐: 남은 장치로 옮기고, 하나도 없으면 시간만 흐름
                        out, due = self._move(v, out, live), 0.0
                raw = b""
                with self._lock:
                    v.frames += n
                    v.stamp = time.monotonic()
        except Exception as e:
            failed = True
            if live():                               # 이미 넘긴 옛 곡의 오류는 지금 곡에 표시하지 않음
                log.warning("playback error: %s", e)
                if v is self._voice:
                    self.error = f"재생 오류: {type(e).__name__}"
        finally:
            proc.kill() if proc.poll() is None else None
            self._procs.discard(proc)
            if out is not None:
                try:
                    # 끝까지 튼 곡은 남은 소리까지, 넘긴 곡은 바로 끊음
                    out.close("" if not v.go.is_set() else "stop" if live() and not failed else "abort")
                except Exception as e:
                    log.info("speaker close: %s", e)
            with self._lock:
                mine = v.gen == self._gen and v is self._voice
                if mine:
                    self.playing, self._voice, self._ended, self._plan = False, None, v, None
                    self._drop_held()
                faded = self._tail is v
                if faded:
                    self._tail = None
            if mine:
                if broken and self._broken(v, broken):
                    pass
                elif broken or self.error:
                    self.error = self.error or "이 파일을 열지 못했어요. 파일이 없어졌거나 깨졌을 수 있어요."
                    log.warning("local playback failed: %s", self.error)
                    self.on_error(self.error)
                else:
                    self.on_end(v.track)
            elif faded:
                self.on_change()

    def _line_up(self, v: Voice, proc, raw: bytes, size: int, live) -> bytes:
        """정한 시각까지 기다림. 이미 지났으면 지난 만큼은 소리 내지 않고 넘김(푸는 게 듣는 것보다 훨씬 빠름)."""
        while live() and not self.paused and (left := v.when + v.frames / v.rate - time.monotonic()) > 0:
            time.sleep(min(left, 0.05))
        until = time.monotonic() + HOLD_MAX_S * 3
        while v.catch_up and live() and not self.paused and time.monotonic() < until:
            late = int((time.monotonic() - v.when) * v.rate) - v.frames
            if late <= 0:
                break
            raw = raw or proc.stdout.read(BLOCK * size)
            if not raw:
                break
            cut = min(len(raw) // size, late)
            raw = raw[cut * size:]
            with self._lock:
                v.frames += cut
        return raw

    def _leap(self, v: Voice, proc, raw: bytes, size: int, live, out) -> bytes:
        """v.leap만큼: +면 그만큼을 소리 내지 않고 넘기고, -면 그만큼 쉼(곡의 자리는 그대로)."""
        n, v.leap, v._dim = v.leap, 0, 2
        while n > 0 and live():
            raw = raw or proc.stdout.read(BLOCK * size)
            if not raw:
                break
            cut = min(len(raw) // size, n)
            raw, n = raw[cut * size:], n - cut
            with self._lock:
                v.frames += cut
        while n < 0 and live() and not self.paused:
            k = min(BLOCK, -n)
            if out is None:
                time.sleep(k / v.rate)
            else:
                import numpy as np
                out.write(np.zeros((k, CHANNELS), dtype=np.float32))
            n += k
            v.stamp = time.monotonic()
        return raw

    def _open_output(self, v: Voice):
        """스피커 하나를 열어 둠(소리는 start부터)."""
        try:
            until = time.monotonic() + MOVE_S
            while True:
                try:
                    return speaker.Speaker(v.rate, BLOCK, CHANNELS, time.monotonic() > until)
                except speaker.Busy:                 # 다른 곡이 스피커를 놓는 중
                    time.sleep(0.02)
        except Exception as e:
            return self._no_speaker(v, e)

    @staticmethod
    def _moved(v: Voice, out) -> bool:
        if out is not None:
            return out.stale()
        return speaker.system is not None and v.null and time.monotonic() > v.retry and speaker.wanted() is not None

    def _move(self, v: Voice, out, live, started: bool = True):
        """소리가 나갈 장치가 바뀜: 이 곡의 스피커만 닫고 새 장치로 다시 엶. 곡을 푸는 일은 그대로라 자리는 안 바뀜."""
        if out is not None:
            try:
                out.close("abort" if started else "")
            except Exception as e:
                log.info("speaker close: %s", e)
        was, v.null = v.null, False
        new = self._open_output(v) if live() else None
        if new is not None and started:
            try:
                new.start()
                v.latency_ms = min(500.0, max(0.0, new.latency * 1000))
            except Exception as e:
                new = self._no_speaker(v, e, new)
        with self._lock:
            v.stamp = 0.0                            # 같이 듣기: 막 다시 나오기 시작한 것으로 셈
            if v is self._voice:
                self.null_output = v.null
        if v.when is not None and v.catch_up:
            v.realign = True                         # 같이 듣기를 받는 쪽: 끊긴 동안을 건너뛰고 맞춤
        if new is not None or not was:
            log.info("소리가 나가는 장치를 바꿈" if new is not None else "소리가 나갈 장치가 없음")
            speaker.on_move()
        return new

    def _no_speaker(self, v: Voice, e: Exception, out=None) -> None:
        if not v.retry:
            log.info("no audio output, using silent clock: %s", e)
        if out is not None:
            try:
                out.close()
            except Exception as x:
                log.info("speaker close: %s", x)
        v.null, v.retry = True, time.monotonic() + 2
        if v is self._voice:
            self.null_output = True
        return None
