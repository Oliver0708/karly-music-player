"""노래방: 마이크 소리에 울림을 넣어 바로 들려줌. numpy와 sounddevice만 씀. 목소리는 메모리에만 있고 저장하거나 보내지 않음.

마이크와 스피커는 시계가 다른 두 장치라서 따로 엶. 그 사이의 통(Ring)에서 읽는 빠르기를 0.4%까지만 바꿔 늦음을 가장 작게 지킴.
늦음은 통에 가장 적게 남았던 양으로 셈(조각이 몰려서 와도 맞음). 소리가 모자라 끊기면 여유를 조금 늘림.
반주는 여기를 지나지 않음: 앱의 스피커로 따로 나가고 컴퓨터가 섞음.
"""
from __future__ import annotations

import math
import sys
import threading
import time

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

    def hear(self, x) -> None:
        self.ring.put(x)
        self.mic = max(float(np.abs(x).max()) if len(x) else 0.0, self.mic * 0.85)

    def say(self, n: int):
        t = time.perf_counter()
        r = self.ring
        first = r.out
        x = r.get(n)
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
