"""길이가 다른 영상의 소리를 음원과 견줘, 음원의 시간을 영상의 시간으로 옮김.

뮤직비디오는 앞에 이야기가 있거나 가운데가 끊겨서 음원보다 깁니다. 가사의 시간은 음원의 것이라 그대로 쓰면 어긋납니다.
같은 녹음이면 소리의 무늬가 똑같으므로, 음원을 8초씩 잘라 영상의 어디에 있는지 찾으면 얼마나 밀렸는지 압니다.
토막마다 자리가 제각각이면(라이브, 커버, 빠르게 돌린 것, 다른 노래) 모른다고 합니다: 틀린 시간보다 없는 게 나음.

소리는 작게(8kHz, 한쪽) 풀어 견주기만 하고 남기지 않습니다. 4분짜리 두 개를 견주는 데 1초가 안 걸립니다.
"""
from __future__ import annotations

import subprocess
import threading
from collections import Counter
from typing import Optional

from .media import Track, _no_window, ffmpeg_input_args, tool

RATE, HOP, WIN, BANDS = 8000, 320, 1024, 20
FPS = RATE / HOP                    # 1초에 25칸: 40ms까지 앎
PIECE_S, STEP_S = 8.0, 2.0
SAME_S = 0.13                       # 자리가 이만큼 안에서 같으면 같은 자리
LEAST = 5                           # 이어진 토막이 이만큼은 같은 자리를 가리켜야 믿음(16초)
AGREE = 0.75                        # 음원의 토막 가운데 믿을 자리에 놓인 것이 이만큼은 되어야 같은 녹음
ALIKE = 0.3                         # 닮은 정도의 바닥. 진짜 노래로 재니 다른 노래끼리는 0.12를 넘지 않음
SAME = 0.6                          # 믿을 자리에 놓인 토막들의 가운데 값. 같은 녹음은 0.9 위(압축이 달라도), 다시 녹음한 것이나 반주는 0.3에서 0.6
LINES = 0.85                        # 가사 줄 가운데 소리로 확인된 것이 이만큼은 되어야 씀. 나머지는 앞뒤 줄로 짐작하거나 뺌
MAX_MS = 12 * 60_000                # 이보다 긴 것은 풀지 않음
READ_S = 90


def pcm(t: Track, stop: Optional[threading.Event] = None):
    """곡의 소리를 작게 푼 것(int16). 못 읽었거나 그만두라고 하면 None."""
    import numpy as np
    if not t.src or not 0 < t.duration_ms <= MAX_MS:
        return None
    cmd = [tool("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-threads", "1", *ffmpeg_input_args(t, 0.0), "-map", "0:a:0", "-vn",
           "-ac", "1", "-ar", str(RATE), "-t", str(MAX_MS // 1000), "-f", "s16le", "-"]
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **_no_window())
    done = threading.Event()

    def watch() -> None:                                    # 곡이 바뀌거나 너무 오래 걸리면 그만 읽음
        waited = 0.0
        while not done.wait(0.2):
            waited += 0.2
            if waited > READ_S or stop is not None and stop.is_set():
                p.kill()
                return
    threading.Thread(target=watch, daemon=True).start()
    try:
        raw = p.stdout.read()
        code = p.wait()
    finally:
        done.set()
        p.stdout.close()
    x = np.frombuffer(raw[:len(raw) // 2 * 2], np.int16)
    return x if not code and len(x) >= t.duration_ms / 1000 * RATE * 0.97 else None      # 도중에 끊긴 소리로는 안 견줌


def marks(x):
    """소리의 무늬: 40ms마다 스무 음역의 크기가 어떻게 변하는지. 전체 크기나 압축 방식이 달라도 비슷함."""
    import numpy as np
    n = max(0, (len(x) - WIN) // HOP + 1)
    out = np.zeros((n, BANDS), np.float32)
    if not n:
        return out
    band = np.searchsorted(np.geomspace(150, 3600, BANDS + 1), np.fft.rfftfreq(WIN, 1 / RATE), "right") - 1
    mix = np.zeros((len(band), BANDS), np.float32)
    for i, k in enumerate(band):
        if 0 <= k < BANDS:
            mix[i, k] = 1
    mix /= np.maximum(1, mix.sum(0))
    win = np.hanning(WIN).astype(np.float32)
    for a in range(0, n, 2000):                             # 한꺼번에 하면 메모리를 많이 씀
        at = np.arange(WIN)[None] + HOP * np.arange(a, min(n, a + 2000))[:, None]
        out[a:a + 2000] = (np.abs(np.fft.rfft(x[at].astype(np.float32) / 32768 * win, axis=1)) ** 2) @ mix
    loud = np.log(out + 1e-7)
    loud -= loud.mean(1, keepdims=True) * 0.5
    d = np.zeros_like(loud)
    d[2:] = loud[2:] - loud[:-2]
    return np.clip(d, -3, 3)


def places(song, video) -> list[tuple[float, Optional[float], float]]:
    """음원의 토막마다 (음원의 초, 영상에서 얼마나 뒤인지 초, 닮은 정도). 소리가 거의 없는 토막은 자리가 None."""
    import numpy as np
    size, step, n = int(PIECE_S * FPS), int(STEP_S * FPS), len(video)
    if n < size or len(song) < size:
        return []
    f = 1 << (n + size - 1).bit_length()
    whole = np.fft.rfft(video, f, axis=0)
    e = np.concatenate([[0.0], np.cumsum((video ** 2).sum(1), dtype=np.float64)])
    floor = 1e-3 * size
    there = np.maximum(e[size:] - e[:-size], floor)
    out = []
    for a in range(0, len(song) - size + 1, step):
        piece = song[a:a + size]
        mine = float((piece ** 2).sum())
        if mine < floor:
            out.append((a / FPS, None, 0.0))
            continue
        c = np.fft.irfft((whole * np.conj(np.fft.rfft(piece, f, axis=0))).sum(1), f)[:n - size + 1] / np.sqrt(there * mine)
        k = int(np.argmax(c))
        out.append((a / FPS, (k - a) / FPS, float(c[k])))
    return out


def shifts(found: list) -> list[float]:
    """토막들이 함께 가리키는 자리들. 이어서 같은 곳을 가리키는 것만: 되풀이되는 후렴이 딴 후렴을 가리킨 것은 여기서 빠짐."""
    out: list[float] = []
    runs: list[list[float]] = []
    for _, at, like in found:
        if at is None or like < ALIKE:
            continue
        for r in runs[-3:]:                                 # 사이에 한두 토막이 튀어도 이어진 것으로
            if abs(r[-1] - at) <= SAME_S:
                r.append(at)
                break
        else:
            runs.append([at])
    for r in runs:
        mid = Counter(r).most_common(1)[0][0]
        if len(r) >= LEAST and all(abs(mid - o) > SAME_S for o in out):
            out.append(mid)
    return out


def alike(song, video, at_s: float, shift: float) -> float:
    """음원의 at_s 둘레 6초가 영상의 shift만큼 뒤와 얼마나 닮았는지."""
    import numpy as np
    a, b = max(0, int((at_s - 1.5) * FPS)), min(len(song), int((at_s + 4.5) * FPS))
    k = round(shift * FPS)
    a, b = max(a, -k), min(b, len(video) - k)
    if b - a < 2 * FPS:
        return 0.0
    x, y = song[a:b], video[a + k:b + k]
    return float((x * y).sum() / np.sqrt(max(1e-3, float((x ** 2).sum())) * max(1e-3, float((y ** 2).sum()))))


def seats(lines: list, ways: list[float], song, video) -> list[Optional[float]]:
    """줄마다 어느 자리인지. 시간이 거꾸로 가지 않는 길 가운데 가장 닮은 것: 되풀이되는 후렴이 딴 후렴에 붙지 않게. 어디에도 없는 줄은 None."""
    import numpy as np
    spots = [(i, o, ms / 1000 + o, like) for i, (ms, _) in enumerate(lines) for o in ways if (like := alike(song, video, ms / 1000, o)) >= ALIKE]
    if not spots:
        return [None] * len(lines)
    row, way, at, like = (np.array(x, float) for x in zip(*spots))
    total, back = like.copy(), np.full(len(spots), -1)
    for n in range(1, len(spots)):
        ok = (row[:n] < row[n]) & (at[:n] < at[n])
        if ok.any():
            got = np.where(ok, total[:n] - 0.3 * (way[:n] != way[n]), -1.0)
            k = int(np.argmax(got))
            if got[k] > 0:
                total[n], back[n] = like[n] + got[k], k
    out: list[Optional[float]] = [None] * len(lines)
    n = int(np.argmax(total))
    while n >= 0:
        out[int(row[n])], n = float(way[n]), int(back[n])
    return out


def fit(lines: list, song, video) -> Optional[list]:
    """음원 시간의 가사 줄 → 영상 시간의 줄. song, video는 marks의 답. 확실하지 않으면 None."""
    found = places(song, video)
    heard = [x for x in found if x[1] is not None]
    ways = shifts(found)
    if len(heard) < LEAST or not ways or len(ways) > 6:
        return None
    part = min(1.0, len(video) / len(song))                 # 짧게 자른 영상이면 그만큼만 있으면 됨
    there = sorted(like for _, at, like in heard if like >= ALIKE and any(abs(at - o) <= SAME_S for o in ways))
    if part < 0.4 or len(there) < AGREE * part * len(heard) or there[len(there) // 2] < SAME:
        return None
    out = [[ms, words, o] for (ms, words), o in zip(lines, seats(lines, ways, song, video))]
    sung, sure = sum(bool(x[1]) for x in out), sum(bool(x[1]) and x[2] is not None for x in out)
    if not sung or sure < LINES * part * sung:
        return None
    done: list[list] = []
    for i, (ms, words, o) in enumerate(out):
        if o is None:                                       # 이야기나 효과음에 묻힌 줄: 앞뒤가 같은 자리면 그 자리
            near = [next((x[2] for x in part if x[2] is not None), None) for part in (reversed(out[:i]), out[i + 1:])]
            near = [x for x in near if x is not None]
            if not near or len(near) == 2 and near[0] != near[1] or len(near) == 1 and part < 0.98:
                continue
            o = near[0]
        at = round(ms + o * 1000)
        if not -SAME_S * 1000 <= at <= len(video) / FPS * 1000 + WIN / RATE * 1000:
            continue
        if done and at <= done[-1][0]:                      # 거꾸로 가면 믿을 수 없음
            return None
        done.append([max(0, at), words])
    return done
