"""노래방을 고른 친구에게 들려주기: 반주(플레이어가 스피커에 넘기는 소리)와 목소리(voice.py가 만든 것)를 부른 사람의 귀에 들린 때로 맞춰 섞고, Opus 조각으로.

목소리는 들려주기를 켠 동안에만 여기로 오고, 메모리의 몇 초짜리 통에만 있음. 파일로 안 적음.
목소리는 부른 다음에야 있으므로 친구는 DELAY_MS만큼 늦게 들음. 보내고 맞추는 것은 party.py가 내 PC 파일을 보낼 때와 같은 길로 함.
"""
from __future__ import annotations

import asyncio
import base64
import logging
import subprocess
import sys
import threading
import time
from collections import deque
from typing import AsyncIterator, Callable, Optional

from .media import tool
from .ogg import OggPacketReader, opus_audio_packets

log = logging.getLogger("karly.air")
DELAY_MS = 2000                 # 친구에게는 이만큼 늦게 들림: 섞고, 보내고, 받는 앱이 풀 시간
WAIT_S = 0.3                    # 귀에 들린 뒤 이만큼 있다가 섞음(목소리가 여기까지 오는 시간)
BITRATE_K = 160
KEEP_S = 8                      # 통의 길이
PULL, JUMP_S = 0.004, 0.025     # 목소리를 읽는 빠르기를 바꾸는 한계, 이보다 어긋나면 한 번에 옮김
VOL_MIN = 0.3                   # 반주를 아주 작게 해 두었어도 목소리가 너무 커지지 않게


def middle(xs) -> float:
    xs = sorted(xs)
    return xs[len(xs) // 2]


class Line:
    """목소리 통. 샘플 번호로 넣고, 마이크에 들어온 시각으로 읽음."""

    def __init__(self, rate: int):
        import numpy as np
        self.np, self.rate, self.size = np, rate, rate * KEEP_S
        self.b = np.zeros((self.size, 2), np.float32)
        self.end = self.first = -1                           # 넣은 끝, 처음 번호
        self.off: deque = deque(maxlen=41)                   # 조각마다 (처음 번호, 0번 샘플이 마이크에 들어온 시각)
        self.p: Optional[float] = None                       # 읽던 자리

    def put(self, i: int, at: float, a) -> None:
        np = self.np
        if self.end < 0:
            self.end = self.first = i
        if i < self.end or i - self.end > self.size:         # 처음부터 다시(마이크를 새로 엶)
            self.end = self.first = i
            self.off.clear()
            self.p = None
        for k in range(self.end, i, 4800):                   # 빠진 데는 조용히
            self.b[np.arange(k, min(i, k + 4800)) % self.size] = 0
        self.b[np.arange(i, i + len(a)) % self.size] = a
        self.end = i + len(a)
        self.off.append((i, at - i / self.rate))

    def read(self, at: float, n: int, rate: int):
        """마이크에 at초에 들어온 것부터 n샘플(rate로). 없으면 조용함."""
        np, out = self.np, self.np.zeros((n, 2), self.np.float32)
        if not self.off:
            return out
        want, step, off = 0.0, self.rate / rate, list(self.off)
        for k in range(len(off) - 1, -1, -1):                # 그때 소리가 든 조각과 그 둘레의 시각을 따름: 마이크가 끊겼다 이어지면 그 앞뒤가 다름
            want = (at - middle(o for _, o in off[max(0, k - 2):k + 3])) * self.rate
            if want >= off[k][0]:
                break
        fresh = self.p is None or abs(want - self.p) > JUMP_S * self.rate
        if fresh:
            self.p = want
        else:
            step *= 1 + max(-PULL, min(PULL, (want - self.p) / self.rate / 1.0))
        x = self.p + np.arange(n) * step
        self.p += n * step
        i = np.floor(x).astype(np.int64)
        ok = (i - 1 >= max(self.first, self.end - self.size)) & (i + 2 < self.end)
        if ok.any():
            t, i, b = (x - i).astype(np.float32)[ok][:, None], i[ok], self.b
            a, c, d, e = (b[(i + k) % self.size] for k in (-1, 0, 1, 2))
            out[ok] = c + 0.5 * t * (d - a + t * (2 * a - 5 * c + 4 * d - e + t * (3 * (c - d) + e - a)))
        if fresh:
            out *= np.linspace(0, 1, n, dtype=np.float32)[:, None]
        return out


class Air:
    def __init__(self, volume: Callable[[], float] = lambda: 1.0, early: Callable[[], float] = lambda: 0.0):
        self.volume, self.early = volume, early              # 반주 소리 크기(0~1), 스피커가 말한 것보다 더 늦게 들리는 만큼(초)
        self.lock = threading.Lock()
        self.track = None                                    # 지금 모으는 player.Voice
        self.back: deque = deque()                           # (처음 샘플 번호, 소리)
        self.line: Optional[Line] = None
        self.on = True                                       # 목소리도 섞음

    # ---- 받기
    def tap(self, v, first: int, a) -> None:
        """재생 스레드: 스피커에 넘기는 소리(소리 크기를 곱하기 전)."""
        with self.lock:
            if v is not self.track:
                self.track = v
                self.back.clear()
            self.back.append((first, a.copy()))
            while self.back and self.back[0][0] < first - v.rate * KEEP_S:
                self.back.popleft()

    def voice(self, d: dict) -> None:
        """목소리 조각. 끄는 중에 늦게 온 것은 버림."""
        if not self.on:
            return
        import numpy as np
        a = np.frombuffer(base64.b64decode(d["b"]), dtype="<i2").reshape(-1, 2).astype(np.float32) / 32767
        if self.line is None or self.line.rate != int(d["rate"]):
            self.line = Line(int(d["rate"]))
        self.line.put(int(d["i"]), float(d["at"]), a)

    def mute(self, off: bool) -> None:
        self.on = not off
        if off:
            self.line = None                                 # 통에 남은 목소리도 버림

    # ---- 섞기
    def _slice(self, v, first: int, n: int):
        """반주의 그 자리. 아직 다 안 왔으면 None, 이미 지워졌으면 조용함."""
        import numpy as np
        with self.lock:
            if v is not self.track or not self.back or self.back[-1][0] + len(self.back[-1][1]) < first + n:
                return None
            out = np.zeros((n, 2), np.float32)
            for at, a in self.back:
                i, j = max(at, first), min(at + len(a), first + n)
                if i < j:
                    out[i - first:j - first] = a[i - at:j - at]
            return out

    def mix(self, back, heard: float, rate: int):
        """귀에 들린 것과 같은 크기 비율로 섞음. 넘치는 곳은 부드럽게 누름."""
        import numpy as np
        g = max(VOL_MIN, min(1.0, self.volume())) ** 2
        y = back * 0.8
        if self.on and self.line is not None:
            y = y + self.line.read(heard + self.early(), len(back), rate) * (0.8 / g if g > 0.25 else 3.2)
        big = np.abs(y) > 0.8
        if big.any():
            y[big] = np.sign(y[big]) * (0.8 + 0.19 * np.tanh((np.abs(y[big]) - 0.8) / 0.19))
        return y.astype(np.float32)

    async def frames(self, v) -> AsyncIterator[tuple]:
        """(조각 순번, Opus). 순번은 이 재생(v)의 처음부터 20ms마다 하나. v가 끝나면 끝남."""
        ffmpeg = tool("ffmpeg")
        if not ffmpeg:
            raise RuntimeError("ffmpeg가 없어요")
        n = v.rate // 50
        kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        proc = await asyncio.create_subprocess_exec(
            ffmpeg, "-hide_banner", "-loglevel", "error", "-probesize", "32", "-analyzeduration", "0", "-f", "f32le", "-ar", str(v.rate), "-ac", "2", "-i", "pipe:0",
            "-ar", "48000", "-c:a", "libopus", "-b:a", f"{BITRATE_K}k", "-frame_duration", "20", "-application", "audio", "-page_duration", "20000", "-flush_packets", "1", "-f", "ogg", "pipe:1",
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **kw)
        k = first = int(v.frames // n) + (1 if v.frames else 0)
        bases: deque = deque(maxlen=15)
        reader, got = OggPacketReader(), 0
        reading = None
        try:
            while True:
                now = time.monotonic()
                if v.stamp:
                    bases.append(now - v.heard_ms / 1000)
                else:
                    bases.clear()                            # 멈춤: 다시 나오면 새로 셈
                parts = []
                while bases:
                    heard = middle(bases) + k * 0.02
                    if now < heard + 0.02 + WAIT_S:
                        break
                    a = self._slice(v, k * n, n)
                    if a is None:
                        break
                    parts.append(self.mix(a, heard, v.rate).tobytes())
                    k += 1
                if parts:
                    proc.stdin.write(b"".join(parts))
                    await proc.stdin.drain()
                reading = reading or asyncio.ensure_future(proc.stdout.read(8192))
                await asyncio.wait({reading}, timeout=0.04)
                if reading.done():
                    chunk, reading = reading.result(), None
                    if not chunk:
                        return
                    for p in opus_audio_packets(reader.feed(chunk)):
                        yield first + got, p
                        got += 1
        except (BrokenPipeError, ConnectionResetError):
            log.warning("노래방 소리를 만들던 것이 끝남")
        finally:
            if reading:
                reading.cancel()
            if proc.returncode is None:
                proc.kill()
                try:
                    await proc.wait()
                except Exception:
                    pass
