"""내보낸 소리의 길이와 곡 안의 위치를 서로 바꿔 줌: 배속과 건너뛸 구간(광고)이 있어도 위치가 맞게.

혼자 듣기(player)와 다 같이 듣기(gate, encoder)가 같은 것을 씁니다. 화면, 칼리 이어받기, 가사에는 늘 '곡 안의 위치'가 갑니다.
건너뛸 구간은 ffmpeg가 푸는 도중에 빼므로, 자리를 옮길 때처럼 소리가 끊기지 않습니다.
"""
from __future__ import annotations

import functools
import logging
import subprocess
from typing import Iterable, Optional

from .media import _no_window, tool

log = logging.getLogger("karly.timeline")
SLOWEST, FASTEST, SPEED_STEP = 0.75, 2.0, 0.05
# 음정을 지키는 배속은 Rubber Band의 고음질(R3) 방식. ffmpeg에는 그 이름이 없어서 숫자(0x20000000)로 켬. 이 숫자를 빼면 옛 방식이 되어
# atempo보다도 화음이 흐려지니 빼지 말 것. channels=together: 왼쪽과 오른쪽을 같이 다뤄 가운데 소리가 안 퍼지게
FINE = "smoothing=536870912:channels=together"
FINE_RATE = 48000                   # 배속 중에만 이만큼으로. 96kHz 그대로 하면 CPU를 세 배 쓰는데 귀에 들리는 차이는 없음
LATE = 2048                         # Rubber Band가 처음에 흘려버리는 샘플 수(48kHz까지)
MIN_LEFT_MS = 200
JOIN_MS = 500                       # 이보다 가까운 두 구간은 하나로(음악봇과 같음)


def clean_skips(skips: Iterable, duration_ms: int = 0) -> list[tuple[int, int]]:
    """건너뛸 구간을 차례대로, 겹치면 하나로. 1초 안 되는 것과 곡을 거의 다 없애는 것은 안 씀."""
    out: list[tuple[int, int]] = []
    for a, b in sorted((max(0, int(a)), int(b)) for a, b in skips):
        if duration_ms:
            b = min(b, duration_ms)
        if b - a < 1000:
            continue
        if out and a <= out[-1][1] + JOIN_MS:
            out[-1] = (out[-1][0], max(b, out[-1][1]))
        else:
            out.append((a, b))
    if duration_ms and sum(b - a for a, b in out) > duration_ms * 0.8:
        return []
    return out


@functools.lru_cache(maxsize=1)
def can_fine() -> bool:
    """이 ffmpeg에 Rubber Band가 들어 있는지(앱에 넣은 것에는 늘 있음. 따로 설치한 ffmpeg에는 없을 수 있음)."""
    try:
        r = subprocess.run([tool("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-f", "lavfi", "-i", "anullsrc=d=0.2",
                            "-af", f"rubberband=tempo=1.5:{FINE}", "-f", "null", "-"], stdin=subprocess.DEVNULL, capture_output=True, timeout=20, **_no_window())
        ok = r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        ok = False
    if not ok:
        log.warning("이 ffmpeg에는 고음질 배속이 없어서 예전 방식(atempo)을 씀")
    return ok


def speed_filters(speed: float, keep_pitch: bool, rate: int) -> list[str]:
    """배속 거르개. rate: 내보낼 샘플레이트. 보통 빠르기면 빈 목록."""
    if speed == 1.0:
        return []
    if not keep_pitch:              # 테이프처럼: 잘라 붙이지 않고 그대로 빨리 돌림. 음정도 같이 바뀜
        return [f"aresample={rate}", f"asetrate={round(rate * speed)}", f"aresample=osr={rate}:filter_size=64:cutoff=0.98"]
    if not can_fine():
        return [f"atempo={speed:g}"]
    rate = min(rate, FINE_RATE)
    # Rubber Band는 처음 2048샘플을 흘려버려 첫 박이 사라지고 소리가 20ms쯤 밀림: 앞에 그만큼 채웠다가 나온 뒤 도로 뺌
    return [f"aresample={rate}", f"adelay={LATE}S:all=1", f"rubberband=tempo={speed:g}:{FINE}", f"atrim=start_sample={LATE}", "asetpts=N/SR/TB"]


LESS_WIN = 4096


def less_voice() -> list[str]:
    """노래방: 목소리 줄이기. 노래는 대개 한가운데에 있으므로, 음높이마다 양쪽이 똑같은 만큼을 뺌(반주는 스테레오 그대로, 북과 저음은 170Hz 아래를 안 건드려 살림).
    없어지지는 않고 작아짐. afftfilt가 늦추는 만큼(LESS_WIN의 4분의 3)은 뒤에 채우고 앞에서 뺌."""
    even = "min(1,2*hypot(real(b,0)-real(b,1),imag(b,0)-imag(b,1))/(hypot(real(b,0),imag(b,0))+hypot(real(b,1),imag(b,1))+1e-9))"
    lo, hi, late = round(170 * LESS_WIN / FINE_RATE), round(9000 * LESS_WIN / FINE_RATE), LESS_WIN * 3 // 4
    keep = f"if(between(b,{lo},{hi}),{even},1)"
    return [f"aresample={FINE_RATE}", "aformat=sample_fmts=fltp:channel_layouts=stereo", f"apad=pad_len={late}",
            f"afftfilt=real='re*{keep}':imag='im*{keep}':win_size={LESS_WIN}:overlap=0.75", f"atrim=start_sample={late}", "asetpts=N/SR/TB"]


def key_filters(semi: int) -> list[str]:
    """노래방의 키: 반음 semi개만큼 음정만 옮김(빠르기 그대로). 테이프처럼 돌린 뒤 Rubber Band로 길이를 되돌리는 것이 음정만 바꾸는 것보다 깨끗함."""
    if not semi:
        return []
    r = 2 ** (semi / 12)
    back = f"rubberband=tempo={1 / r:.8f}:{FINE}" if can_fine() else f"atempo={1 / r:.8f}"
    late = LATE if can_fine() else 0
    return [f"aresample={FINE_RATE}", f"asetrate={round(FINE_RATE * r)}", f"aresample=osr={FINE_RATE}:filter_size=64:cutoff=0.98", f"adelay={late}S:all=1", back, f"atrim=start_sample={late}", "asetpts=N/SR/TB"]


class Timeline:
    def __init__(self, start_ms: int = 0, speed: float = 1.0, skips: Iterable = (), keep_pitch: bool = True):
        self.speed = float(speed) if speed else 1.0
        self.keep_pitch = keep_pitch
        start = max(0, int(start_ms))
        for a, b in skips:
            if a <= start + MIN_LEFT_MS and start < b:      # 건너뛸 자리에서 시작하면 그 끝부터
                start = b
        self.start_ms = start
        self.skips = [(a, b) for a, b in skips if a > start]

    def at(self, out_ms: float) -> int:
        """시작한 뒤 out_ms만큼 내보냈을 때 곡 안의 위치."""
        pos = self.start_ms + out_ms * self.speed
        for a, b in self.skips:
            if pos < a:
                break
            pos += b - a
        return int(pos)

    def length(self, duration_ms: int) -> float:
        """끝까지 내보내면 걸리는 시간(ms)."""
        song = duration_ms - self.start_ms
        for a, b in self.skips:
            song -= max(0, min(b, duration_ms) - min(a, duration_ms))
        return max(0.0, song / self.speed)

    @property
    def plain(self) -> bool:
        return self.speed == 1.0 and not self.skips

    def filters(self, between: Iterable[str] = (), rate: int = 48000) -> list[str]:
        """ffmpeg 소리 거르개: 건너뛰기, between(크기 맞추기), 배속. 셋 다 없으면 빈 목록(원음 그대로)."""
        f: list[str] = []
        if self.skips:
            cut = "+".join(f"between(t,{(a - self.start_ms) / 1000:.3f},{(b - self.start_ms) / 1000:.3f})" for a, b in self.skips)
            f += ["asetnsamples=n=480:p=0", f"aselect='not({cut})'", "asetpts=N/SR/TB"]
        return f + list(between) + speed_filters(self.speed, self.keep_pitch, rate)


def speed_of(v) -> Optional[float]:
    """화면에서 온 배속: 0.75~2배, 0.05배 단위로 맞춤. 벗어나면 None."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if not SLOWEST - 0.001 <= v <= FASTEST + 0.001:         # NaN도 여기서 걸림
        return None
    return round(round(v / SPEED_STEP) * SPEED_STEP, 2)


# 같이 듣기에서는 칼리가 정해진 값만 전해 주므로, '음정도 같이'를 배속 숫자의 끝에 실어 보냄(1.5 → 1.4996)
PITCH_MARK = 0.0004


def pack_speed(speed: float, keep_pitch: bool) -> float:
    return speed if keep_pitch or speed == 1.0 else round(speed - PITCH_MARK, 4)


def unpack_speed(v: float) -> tuple[float, bool]:
    """(배속, 음정 그대로인지)"""
    speed = round(v + PITCH_MARK, 4)
    return (round(speed, 2), False) if abs(speed - round(speed, 2)) < 1e-6 else (v, True)
