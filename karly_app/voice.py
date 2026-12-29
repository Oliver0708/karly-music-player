"""노래방: 마이크 소리에 울림을 넣어 바로 들려줌. 목소리는 메모리에만 있고 저장하지 않음.
친구에게 들려주기를 켠 동안에만(air) 앱에 목소리를 넘기고, 앱이 반주와 섞어 고른 친구에게 보냄(air.py). 끄면 이 프로그램 밖으로 안 나감.

앱이 바쁘면 목소리가 끊겨서, 이 파일은 따로 뗀 프로그램(같은 앱을 --voice로 켠 것)에서 돎. 앱(sing.py)과는 글 한 줄씩(JSON) 주고받고,
마이크는 open과 close 사이에만 열림. 앱이 꺼지면 받는 줄이 닫혀서 이 프로그램도 바로 끝나고 마이크도 닫힘.

마이크와 스피커는 시계가 다른 두 장치라서 따로 엶. 그 사이의 통(Ring)에서 읽는 빠르기를 0.4%까지만 바꿔 늦음을 가장 작게 지킴.
늦음은 통에 가장 적게 남았던 양으로 셈(조각이 몰려서 와도 맞음). 소리가 모자라 끊기면 여유를 조금 늘림.
반주는 여기를 지나지 않음: 앱의 스피커로 따로 나가고 컴퓨터가 섞음.
"""
from __future__ import annotations

import base64
import json
import math
import os
import queue
import re
import sys
import threading
import time
from collections import deque

import numpy as np

F = np.float32
SIZE = 1 << 18                  # 통의 길이(샘플, 5초 남짓)
MARGIN_MS, MARGIN_MAX_MS = 1.5, 30.0
PULL = 0.004                    # 빠르기를 바꾸는 한계: 음정이 7센트 안에서만 움직임
JUMP_MS = 25.0                  # 이보다 더 밀렸으면 한 번에 건너뜀


class Ring:
    """한쪽에서 넣고 한쪽에서 읽는 통. 읽는 쪽이 자기 시계에 맞춰 사이 값을 셈해서 읽음."""

    def __init__(self, rate_in: int, rate_out: int):
        self.b, self.w, self.pos = np.zeros(SIZE + 4, F), 0, 0.0
        self.ri, self.ro, self.base = rate_in, rate_out, rate_in / rate_out
        self.margin = MARGIN_MS
        self.on, self.low, self.seen, self.eps, self.gaps, self.jumps = False, 1e9, 0, 0.0, 0, 0
        self.path: list = []            # (나간 자리, 통의 자리, 걸음): keep일 때만 적음
        self.keep = False
        self.out = 0

    def put(self, x) -> None:
        i, n = self.w % SIZE, len(x)
        k = min(n, SIZE - i)
        self.b[i:i + k] = x[:k]
        if k < n:
            self.b[:n - k] = x[k:]
        self.b[SIZE:] = self.b[:4]
        self.w += n

    def back(self, n: int):
        """마지막 n샘플."""
        i = np.arange(self.w - n, self.w) % SIZE
        return self.b[i]

    def get(self, n: int):
        step = self.base * (1 + self.eps)
        need = n * step + 3
        have = self.w - self.pos
        m = self.margin * self.ri / 1000
        if not self.on:
            if have < need + m:
                self.out += n
                return np.zeros(n, F)
            self.pos = self.w - need - m
            self.on, fresh, self.low, self.seen = True, True, 1e9, 0
        else:
            fresh = False
            if have < need:                             # 모자람: 한 번 비우고 여유를 늘려 다시 모음
                self.on, self.gaps = False, self.gaps + 1
                self.margin = min(MARGIN_MAX_MS, self.margin + 1 + 0.6 * (need - have) * 1000 / self.ri)
                y = np.zeros(n, F)
                k = max(0, int((have - 3) / step))
                if k:
                    y[:k] = self._cut(k, step) * np.linspace(1, 0, k, dtype=F)
                self.pos = float(self.w)
                self.out += n
                return y
        if self.keep:
            self.path.append((self.out, self.pos, step))
        y = self._cut(n, step)
        self.pos += n * step
        self.out += n
        if fresh:
            y *= np.linspace(0, 1, n, dtype=F)
        left = self.w - self.pos - 3
        self.low, self.seen = min(self.low, left), self.seen + n
        if self.seen > self.ro * 0.4:                   # 0.4초마다: 가장 적게 남았던 양을 여유에 맞춤
            over = self.low - m
            if over > JUMP_MS * self.ri / 1000:
                old, self.pos = self._cut(n, step), self.pos + over      # 건너뛰는 자리는 겹쳐서 안 튀게
                self.jumps += 1
                self.tail = old * np.linspace(1, 0, n, dtype=F)
            self.eps = max(-PULL, min(PULL, over / self.ri / 2.0))
            self.low, self.seen = 1e9, 0
        return y

    def _cut(self, n: int, step: float):
        """세제곱 보간(4점)."""
        at = self.pos + np.arange(n) * step
        i = at.astype(np.int64)
        t = (at - i).astype(F)
        i %= SIZE
        b = self.b
        a, c, d, e = b[i], b[i + 1], b[i + 2], b[i + 3]
        return c + 0.5 * t * (d - a + t * (2 * a - 5 * c + 4 * d - e + t * (3 * (c - d) + e - a)))


class Room:
    """노래방 울림: 되돌아오는 메아리 하나와 방 울림(지연선 여덟 개를 섞음). 모두 직접 셈함."""
    D = np.array([29.7, 37.1, 41.1, 43.7, 50.3, 56.9, 61.7, 68.3])

    def __init__(self, rate: int):
        self.rate = rate
        self.d = (self.D * rate / 1000).astype(np.int64)
        self.L = int(rate * 0.5)
        self.lines = np.zeros((8, self.L), F)
        self.echo = np.zeros(self.L, F)
        self.w = 0
        h = np.array([[1]])
        for _ in range(3):
            h = np.block([[h, h], [h, -h]])
        self.H = (h / math.sqrt(8)).astype(F)
        self.left = np.array([1, 1, -1, 1, -1, 1, 1, -1], F) / 2.8
        self.right = np.array([1, -1, 1, 1, 1, -1, 1, 1], F) / 2.8
        self.M = int(rate * 0.005)
        self.past = np.zeros(self.M, F)
        self.set()

    def set(self, seconds: float = 1.7, echo_ms: float = 190.0, again: float = 0.36) -> None:
        self.g = (10 ** (-3 * self.D / 1000 / seconds)).astype(F)[:, None]
        self.e, self.fb = int(self.rate * echo_ms / 1000), again

    def _low_cut(self, x):
        """낮은 웅웅거림을 뺌: 5ms 평균을 뺀 것."""
        a = np.concatenate((self.past, x))
        c = np.cumsum(a, dtype=np.float64)
        y = a[self.M // 2:self.M // 2 + len(x)] - ((c[self.M:self.M + len(x)] - c[:len(x)]) / self.M).astype(F)
        self.past = a[-self.M:]
        return y

    def run(self, x):
        """목소리 → (왼쪽, 오른쪽) 울림."""
        if len(x) > self.d[0] - 2:
            k = int(self.d[0]) - 2
            a, b = self.run(x[:k]), self.run(x[k:])
            return np.concatenate((a[0], b[0])), np.concatenate((a[1], b[1]))
        n, L, w = len(x), self.L, self.w
        x = self._low_cut(x)
        at = np.arange(w, w + n)
        e = self.echo[(at[0] - self.e - 1 + np.arange(n + 2)) % L]
        e = 0.25 * e[:-2] + 0.5 * e[1:-1] + 0.25 * e[2:]                   # 되돌아올수록 둥글게
        self.echo[at % L] = x + self.fb * e
        r = self.lines[np.arange(8)[:, None], (w - self.d[:, None] - 1 + np.arange(n + 1)) % L]
        r = (0.35 * r[:, :-1] + 0.65 * r[:, 1:]) * self.g
        self.lines[:, at % L] = self.H @ r + (0.5 * x + 0.4 * e)
        self.w += n
        return 0.55 * e + self.left @ r, 0.55 * e + self.right @ r


class Guard:
    """삐 소리 막기. 한 음이 배음 없이 뾰족하게 솟아 이어지면 의심하고 목소리를 잠깐(0.13초, 6dB) 줄여 봄.
    되돌아온 소리면 그때 같이 작아지거나 계속 자라고, 사람이 내는 소리면 그대로임. 되돌아온 것이면 더 줄이고 천천히 되돌림."""
    N = 2048
    TRY = 0.5

    def __init__(self, rate: int):
        self.rate, self.win = rate, np.hanning(self.N).astype(F)
        self.lo, self.hi = int(150 * self.N / rate), int(min(10000, rate * 0.45) * self.N / rate)
        self.gain, self.top, self.run, self.bin, self.hits, self.tries, self.at = 1.0, 1.0, 0, 0, 0, 0, 0
        self.testing, self.was, self.human = 0, 0.0, -9

    def look(self, x) -> tuple:
        """(가장 큰 음의 크기 dB, 배음 없이 뾰족한지)"""
        p = np.abs(np.fft.rfft(x * self.win)) ** 2
        k = self.lo + int(p[self.lo:self.hi].argmax())
        top = float(p[k - 1:k + 2].sum())
        loud = 10 * math.log10(top / (self.N * self.N / 16) + 1e-12)
        rest = float(p[self.lo:self.hi].sum()) - float(p[k - 2:k + 3].sum())
        near = [float(p[int(k * m) - 2:int(k * m) + 3].max()) for m in (0.5, 1.5, 2, 3) if self.lo < k * m < self.hi - 3]
        sharp = loud > -45 and top > 60 * rest and all(top > 300 * q for q in near)
        self.run = self.run + 1 if sharp and abs(k - self.bin) <= 1 else int(sharp)
        if abs(k - self.human) > 1:
            self.human = -9
        self.bin = k
        return loud, sharp

    def feed(self, ring: Ring) -> None:
        if ring.w - self.at < self.N // 2 or ring.w < self.N:
            return
        gone, self.at = (ring.w - self.at) / self.rate, ring.w
        loud, sharp = self.look(ring.back(self.N))
        if self.testing:
            self.testing -= 1
            if not self.testing:                                    # 0.13초 뒤: 달라졌는지
                if abs(loud - self.was) > 1.8 or loud > -9:       # 마이크가 넘칠 만큼 크면 덜 줄어도 되돌아온 것
                    self.hits += 1
                    self.gain = max(0.08, self.gain * 0.35)
                    self.top = max(0.2, min(self.top, self.gain * 1.4))
                else:                                               # 사람: 이 음이 이어지는 동안은 다시 안 의심함
                    self.gain, self.human = min(self.top, self.gain / self.TRY), self.bin
            return
        if self.run >= 5 and self.human < 0:
            self.tries, self.testing, self.was = self.tries + 1, 6, loud
            self.gain = max(0.02, self.gain * self.TRY)
            return
        self.top = min(1.0, self.top * 10 ** (gone * 0.2 / 20))
        self.gain = min(self.top, self.gain * 10 ** (gone * 4 / 20))


class Voice:
    """dry: 바로 들리는 내 목소리, wet: 울림, level: 목소리 크기. 모두 0~1."""

    def __init__(self, rate_in: int, rate_out: int, speaker: bool = True):
        self.ring, self.room, self.guard = Ring(rate_in, rate_out), Room(rate_out), Guard(rate_in)
        self.dry, self.wet, self.level, self.speaker = 0.9, 0.45, 1.0, speaker
        self.now, self.press = 0.0, 1.0
        self.mic, self.took, self.worst, self.calls = 0.0, 0.0, 0.0, 0
        self.click: list = []                                       # (나갈 자리, 소리): 잴 때만
        self.mute = False
        self.air = None                                             # 친구에게 들려주기: (나간 자리, 마이크에 들어온 시각, 소리)를 받는 곳. 없으면 아무 데도 안 줌
        self.came, self.in_s = (0.0, 0), 0.0                        # 마지막 조각이 들어온 시각과 그때 통의 끝, 마이크가 말한 늦음(초)
        self.zero = None                                            # 0번으로 나간 샘플이 마이크에 들어온 시각
        self.starts: deque = deque(maxlen=100)                      # 0번 샘플이 들어온 시각을 조각마다 셈한 것

    def hear(self, x) -> None:
        self.ring.put(x)
        w = self.ring.w
        self.starts.append(time.monotonic() - w / self.ring.ri)     # 컴퓨터가 버거우면 조각이 늦게 올 수는 있어도 일찍 오지는 않으므로 가장 이른 것을 믿음
        self.came = (min(self.starts) + w / self.ring.ri, w)
        self.mic = max(float(np.abs(x).max()) if len(x) else 0.0, self.mic * 0.85)

    def say(self, n: int):
        t = time.perf_counter()
        r = self.ring
        first = r.out
        x = r.get(n)
        start = r.pos - n * r.base * (1 + r.eps)                    # 이 조각의 첫 샘플이 통의 어디였는지
        if getattr(r, "tail", None) is not None and len(r.tail) == n:
            x, r.tail = x * np.linspace(0, 1, n, dtype=F) + r.tail, None
        if self.speaker:
            self.guard.feed(r)
        peak = float(np.abs(x).max()) if n else 0.0
        want = self.level * (self.guard.gain if self.speaker else 1.0) * (0.0 if self.mute else 1.0)
        press = 1.0 if peak < 0.35 else (0.35 / peak) ** 0.6        # 크게 지르면 부드럽게 눌러 줌
        self.press = min(press, self.press + 0.05)
        g = want * self.press
        x = x * np.linspace(self.now, g, n, dtype=F)
        self.now = g
        a, b = self.room.run(x)
        air = self.air
        if air:                                                     # 친구에게는 '에코만'으로 부르는 중에도 바로 소리까지
            at, w = self.came
            if r.on:                                                # 끊긴 조각은 자리를 모르므로 앞 조각에 이어 셈
                self.zero = at - (w - start) / r.ri - self.in_s - first / r.ro
            if self.zero is not None:
                air(first, self.zero + first / r.ro, np.stack((0.95 * x + self.wet * a, 0.95 * x + self.wet * b), 1))
        y = np.empty((n, 2), F)
        y[:, 0], y[:, 1] = self.dry * x + self.wet * a, self.dry * x + self.wet * b
        for at, c in self.click:
            i, j = max(at, first), min(at + len(c), first + n)
            if i < j:
                y[i - first:j - first] += c[i - at:j - at, None]
        np.clip(y, -0.98, 0.98, out=y)
        t = time.perf_counter() - t
        self.took, self.worst, self.calls = self.took + t, max(self.worst, t), self.calls + 1
        return y


# -------------------------------------------------------------------- 늦음 재기
def tick(rate: int):
    """짧고 또렷한 '딱' 소리(3ms, 900Hz에서 7kHz로 훑음). 잡음 속에서도 자리를 정확히 찾을 수 있음."""
    t = np.arange(int(rate * 0.003)) / rate
    return (np.sin(2 * np.pi * (900 * t + (7000 - 900) / 0.006 * t * t)) * np.hanning(len(t)) * 0.8).astype(F)


def delays(v: Voice, marks: list) -> list:
    """낸 자리마다, 마이크로 돌아와 다시 스피커로 나갈 때까지 몇 ms인지. 못 들었으면 None.
    스피커에서 나간 딱 소리 → 공기 → 마이크 → 통 → 스피커. 내가 낸 소리가 내 귀에 다시 들릴 때까지와 같음(마이크까지의 거리 1m에 3ms 포함)."""
    r = v.ring
    path = np.array(r.path)
    if not len(path):
        return [None] * len(marks)
    k = tick(r.ri)
    out = []
    for at in marks:
        i = int(np.searchsorted(path[:, 0], at, "right")) - 1
        if i < 0:
            out.append(None)
            continue
        here = int(path[i, 1] + (at - path[i, 0]) * path[i, 2])      # 낼 때 통에서 읽던 자리: 듣는 자리는 이 뒤
        a, b = here, min(r.w, here + int(r.ri * 0.45))
        if a < r.w - SIZE or b - a < len(k) * 4:
            out.append(None)
            continue
        x = r.b[np.arange(a, b) % SIZE]
        x = x - x.mean()
        c = np.abs(np.correlate(x, k, "valid"))
        c = np.convolve(c, np.hanning(max(3, int(r.ri * 0.0004))), "same")
        top = float(c.max())
        noise = float(np.median(c)) + 1e-9
        j = int(np.argmax(c > top * 0.6))                             # 벽에 되튄 것보다 먼저 온 것
        j += int(c[j:j + int(r.ri * 0.001) + 1].argmax())
        if top < noise * 14 or top < 1e-3:
            out.append(None)
            continue
        q = a + j
        m = int(np.searchsorted(path[:, 1], q, "right")) - 1          # 그 소리가 다시 나간 자리
        back = path[m, 0] + (q - path[m, 1]) / path[m, 2]
        out.append((back - at) * 1000 / r.ro)
    return out


# -------------------------------------------------------------------- 진짜 장치
def ways(sd) -> list:
    """이 컴퓨터에서 해 볼 길: (이름표, host, 여는 말)."""
    if sys.platform != "win32":
        return [("fast", None, {})]
    names = [h["name"] for h in sd.query_hostapis()]
    out = []
    if "Windows WASAPI" in names:
        i = names.index("Windows WASAPI")
        out = [("fast", i, {}), ("raw", i, {"raw": True}), ("alone", i, {"exclusive": True})]
    if "MME" in names:
        out.append(("old", names.index("MME"), {"old": True, "latency": "high", "block": 2048}))
    return out


def extra(sd, how: dict):
    if sys.platform != "win32" or not (how.get("exclusive") or how.get("raw")):
        return None
    s = sd.WasapiSettings(exclusive=bool(how.get("exclusive")))
    if how.get("raw"):
        s._streaminfo.streamOption = 1                                # 마이크 앱이 손대기 전의 소리(잡음 줄이기, 자동 크기 끔)
    return s


class Live:
    """마이크와 스피커를 열어 돌림. with로 쓰고, 나가면 마이크가 바로 꺼짐."""

    def __init__(self, sd, mic: int, out: int, how: dict | None = None, speaker: bool = True):
        self.sd, self.how = sd, how or {}
        a, b = sd.query_devices(mic), sd.query_devices(out)
        self.ri, self.ro = int(a["default_samplerate"]), int(b["default_samplerate"])
        x = extra(sd, how or {})
        self.v = Voice(self.ri, self.ro, speaker)
        self.status = {"in": 0, "out": 0}
        self.lock = threading.Lock()

        def hear(d, n, t, s):
            if s:
                self.status["in"] += 1
            self.v.hear(d[:, 0] if d.shape[1] == 1 else d.mean(axis=1))

        def say(d, n, t, s):
            if s:
                self.status["out"] += 1
            d[:] = 0
            y = self.v.say(n)
            if d.shape[1] == 1:
                d[:, 0] = y.mean(axis=1)
            else:
                d[:, :2] = y
        self.i = self.o = None
        try:
            self.i = self._open(sd.InputStream, mic, self.ri, a["max_input_channels"], (1, 2), hear, x, self.how)
            self.o = self._open(sd.OutputStream, out, self.ro, b["max_output_channels"], (2, 1), say, None if self.how.get("raw") else x, self.how)
        except Exception:
            self.close()
            raise

    @staticmethod
    def _open(kind, dev, rate, most, want, fn, x, how):
        err = None
        for ch in dict.fromkeys([c for c in want if c <= most] + [most]):
            try:
                return kind(samplerate=rate, device=dev, channels=ch, dtype="float32", blocksize=how.get("block", 0 if sys.platform == "win32" else 256), latency=how.get("latency", "low"), callback=fn, extra_settings=x)
            except Exception as e:
                err = err or e
        raise err or OSError("no channels")

    def __enter__(self):
        try:
            self.i.start()
            self.o.start()
        except Exception:
            self.close()
            raise
        self.v.in_s = min(0.3, max(0.0, float(self.i.latency or 0)))
        return self

    def __exit__(self, *a):
        self.close()

    @property
    def alive(self) -> bool:
        """둘 다 돌고 있는지(장치가 빠지면 멈춤)."""
        try:
            return bool(self.i.active and self.o.active)
        except Exception:
            return False

    def close(self):
        for s in (self.o, self.i):
            if s is not None:
                try:
                    s.abort()
                except Exception:
                    pass
                try:
                    s.close()
                except Exception:
                    pass

    def measure(self, times: int = 6, gap: float = 0.5, stop=lambda: False) -> dict:
        """딱 소리를 times번 내고 늦음을 잼. 재는 동안 목소리는 안 내보냄."""
        v = self.v
        v.mute, v.ring.keep = True, True
        time.sleep(0.9)                                               # 통이 자리를 잡을 때까지
        k, first = tick(self.ro), v.ring.out + int(self.ro * 0.1)
        marks = [first + int(i * gap * self.ro) for i in range(times)]
        v.click = [(m, k) for m in marks]
        until = time.monotonic() + 0.1 + times * gap + 0.4
        while time.monotonic() < until and not stop():
            time.sleep(0.02)
        got = delays(v, marks)
        v.click, v.mute, v.ring.keep, v.ring.path = [], False, False, []
        ok = sorted(x for x in got if x is not None)
        return {"heard": len(ok), "of": times, "ms": round(ok[len(ok) // 2], 1) if ok else None, "from": round(ok[0], 1) if ok else None, "to": round(ok[-1], 1) if ok else None,
                "says_in": round(self.i.latency * 1000, 1), "says_out": round(self.o.latency * 1000, 1), "margin": v.ring.margin, "gaps": v.ring.gaps,
                "rate_in": self.ri, "rate_out": self.ro, "block_us": round(v.took / max(1, v.calls) * 1e6), "worst_us": round(v.worst * 1e6)}


# -------------------------------------------------------------------- 따로 뗀 프로그램
BT = re.compile(r"bluetooth|블루투스|airpods|에어팟|buds|버즈|hands-?free|\bbt\b|wh-\d|wf-\d|le audio", re.I)
SPK = re.compile(r"speaker|스피커|monitor|모니터|display|디스플레이|hdmi|nvidia|\btv\b", re.I)
HEAD = re.compile(r"head|헤드|earphone|이어폰|airpods|ear ", re.I)
ROOMS = {"short": (0.7, 110.0, 0.2), "noraebang": (1.7, 190.0, 0.36), "hall": (2.8, 260.0, 0.42)}       # 울리는 길이(초), 메아리 사이(ms), 되돌아오는 만큼
WAYS = ("fast", "raw")              # 혼자 쓰는 길은 반주와 다른 소리를 끊어서, 옛 길은 너무 늦어서 안 씀


def kind_of(name: str) -> str:
    """이름으로 짐작: head(선 있는 이어폰, 헤드셋) | bt | speaker. 틀리면 사람이 바꿈."""
    return "bt" if BT.search(name) else "head" if HEAD.search(name) else "speaker" if SPK.search(name) else "head"


class Desk:
    """앱의 말을 하나씩 받아 함. 장치는 모두 이 스레드에서 열고 닫음(윈도우의 소리 창구는 연 스레드에서 닫아야 안전함)."""

    def __init__(self, tell, sd=None):
        self.tell, self.sd, self.live = tell, sd, None
        self.want = {"mic": 72, "echo": 48, "room": "noraebang", "dry": True, "guard": True, "speaker": False, "air": False}
        self.out: queue.Queue = queue.Queue(200)          # 친구에게 갈 목소리: 소리를 내는 곳이 안 기다리게 여기 담고 따로 내보냄
        self.room, self.stop, self.told = "", False, 0.0
        self.since, self.heard = 0.0, False

    def sound(self):
        if self.sd is None:
            if sys.platform == "win32":
                import ctypes
                ctypes.windll.ole32.CoInitializeEx(None, 0)
            import sounddevice
            self.sd = sounddevice
        return self.sd

    def look(self, d: dict) -> None:
        """마이크와 듣는 곳의 목록. 마이크는 안 엶."""
        sd = self.sound()
        if not self.live:
            try:
                sd._terminate(); sd._initialize()                   # 새로 꽂은 것도 보이게
            except Exception:
                pass
        way = next(iter(ways(sd)), ("none", None, {}))
        blue = mac_blue() if sys.platform == "darwin" else set()
        kind = lambda n: "bt" if n in blue else kind_of(n)
        rows = [x for x in sd.query_devices() if way[1] is None or x["hostapi"] == way[1]]
        api = sd.query_hostapis(way[1] if way[1] is not None else 0) if rows else {"default_input_device": -1, "default_output_device": -1}
        self.tell(kind="devices", mics=[{"id": x["index"], "name": x["name"], "kind": kind(x["name"])} for x in rows if x["max_input_channels"] > 0],
                  outs=[{"id": x["index"], "name": x["name"], "kind": kind(x["name"])} for x in rows if x["max_output_channels"] > 0],
                  mic=api["default_input_device"], out=api["default_output_device"])

    def open(self, d: dict) -> None:
        self.close({})
        sd = self.sound()
        self.want.update({k: d[k] for k in self.want if k in d})
        how = next((h for k, _, h in ways(sd) if k in WAYS), {})
        try:
            self.live = Live(sd, int(d["mic_id"]), int(d["out_id"]), how, bool(self.want["speaker"] and self.want["guard"]))
            self.room = ""
            self.set({})
            self.live.__enter__()
        except Exception as e:
            self.live = None
            return self.tell(kind="failed", why=f"{type(e).__name__}: {e}"[:300])
        self.since, self.heard = time.monotonic(), False
        self.tell(kind="open", rate=self.live.ri, says_ms=round((float(self.live.i.latency or 0) + float(self.live.o.latency or 0)) * 1000, 1))

    def set(self, d: dict) -> None:
        w = self.want
        w.update({k: d[k] for k in w if k in d})
        v = self.live and self.live.v
        if not v:
            return
        v.dry, v.wet, v.level = 0.95 if w["dry"] else 0.0, (w["echo"] / 100) ** 1.3 * 1.15, (w["mic"] / 72) ** 2
        v.speaker = bool(w["speaker"] and w["guard"])
        v.air = self._air if w["air"] else None
        if self.room != w["room"] and w["room"] in ROOMS:
            self.room = w["room"]
            v.room.set(*ROOMS[self.room])

    def _air(self, i: int, at: float, y) -> None:
        try:
            self.out.put_nowait((i, at, y, self.live.ro if self.live else 0))
        except (queue.Full, AttributeError):
            pass

    def carry(self) -> None:
        """따로 도는 스레드: 담긴 목소리를 40ms쯤씩 모아 앱으로."""
        while not self.stop:
            try:
                rows = [self.out.get(timeout=0.2)]
            except queue.Empty:
                continue
            time.sleep(0.03)
            while not self.out.empty():
                rows.append(self.out.get_nowait())
            rows = [r for r in rows if r[3] and r[3] == rows[-1][3]]
            cuts = [0] + [k for k in range(1, len(rows)) if rows[k][0] != rows[k - 1][0] + len(rows[k - 1][2])] + [len(rows)]
            for a, b in zip(cuts, cuts[1:]):                    # 이어지지 않는 데서 나눔
                if a < b and self.want["air"]:
                    y = np.concatenate([r[2] for r in rows[a:b]])
                    self.tell(kind="air", i=rows[a][0], at=round(rows[a][1], 5), rate=rows[a][3], b=base64.b64encode((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()).decode())

    def measure(self, d: dict) -> None:
        if self.live:
            r = self.live.measure(5, 0.45, lambda: self.stop)
            self.tell(kind="measured", ms=r["ms"], heard=r["heard"], of=r["of"], gaps=r["gaps"])

    def close(self, d: dict) -> None:
        L, self.live = self.live, None
        if L:
            L.close()
            self.tell(kind="closed")

    def tick(self) -> None:
        """0.1초마다: 마이크에 들리는 크기, 장치가 빠졌는지, 켰는데 아무 소리도 안 오는지."""
        L = self.live
        if not L:
            return
        if not L.alive:
            self.close({})
            return self.tell(kind="lost")
        if not self.heard:
            self.heard = L.v.mic > 0
            if not self.heard and time.monotonic() - self.since > 2.0:
                self.since = float("inf")
                self.tell(kind="silent")
        self.tell(kind="level", level=round(min(1.0, L.v.mic), 3), guard=L.v.guard.hits)

    def run(self, q: queue.Queue) -> None:
        while not self.stop:
            try:
                d = q.get(timeout=0.1)
            except queue.Empty:
                d = {}
            if d is None:
                break
            do = d.get("do")
            try:
                if do in ("look", "open", "set", "measure", "close"):
                    getattr(self, do)(d)
                self.tick()
            except Exception as e:
                self.tell(kind="failed" if do == "open" else "error", why=f"{do}: {type(e).__name__}: {e}"[:300])
        self.close({})


def mac_blue() -> set:
    """Mac: 블루투스로 이어진 장치들의 이름(CoreAudio가 정확히 앎)."""
    try:
        from .speaker import Mac
        m = Mac()
        return {m._text(i, "lnam") for i in m._numbers(1, "dev#") if m._numbers(i, "tran")[:1] in ([int.from_bytes(b"blue", "big")], [int.from_bytes(b"blea", "big")])}
    except Exception:
        return set()


def _pipe(n: int, mode: str):
    """앱이 이어 준 줄. 묶은 윈도우 앱은 글자 창이 없어 sys.stdin이 비어 있을 수 있어서, 그때는 윈도우에게 직접 받음."""
    f = (sys.stdin, sys.stdout)[n]
    if f is not None:
        return getattr(f, "buffer", f)
    import ctypes
    import msvcrt
    ctypes.windll.kernel32.GetStdHandle.restype = ctypes.c_void_p
    return os.fdopen(msvcrt.open_osfhandle(ctypes.windll.kernel32.GetStdHandle(-10 - n), 0), mode)


def main() -> int:
    ear, mouth, lock, q = _pipe(0, "rb"), _pipe(1, "wb"), threading.Lock(), queue.Queue()

    def tell(**d) -> None:
        with lock:
            try:
                mouth.write((json.dumps(d, ensure_ascii=False) + "\n").encode("utf-8", "replace"))
                mouth.flush()
            except (OSError, ValueError):
                desk.stop = True
    desk = Desk(tell)

    def listen() -> None:
        try:
            for line in ear:
                try:
                    d = json.loads(line)
                    if d.get("do") == "bye":
                        break
                    q.put(d)
                except (ValueError, AttributeError):
                    pass
        except (OSError, ValueError):
            pass
        desk.stop = True
        q.put(None)
        time.sleep(2.0)                                 # 장치가 안 닫혀도 마이크를 쥔 채 남지 않게
        os._exit(0)
    threading.Thread(target=listen, daemon=True).start()
    threading.Thread(target=desk.carry, daemon=True).start()
    tell(kind="hi")
    desk.run(q)
    os._exit(0)


if __name__ == "__main__":
    main()
