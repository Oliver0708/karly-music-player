"""내보낸 소리의 길이와 곡 안의 위치를 서로 바꿔 줌: 배속과 건너뛸 구간(광고)이 있어도 위치가 맞게.

혼자 듣기(player)와 다 같이 듣기(gate, encoder)가 같은 것을 씁니다. 화면, 칼리 이어받기, 가사에는 늘 '곡 안의 위치'가 갑니다.
건너뛸 구간은 ffmpeg가 푸는 도중에 빼므로, 자리를 옮길 때처럼 소리가 끊기지 않습니다.
"""
from __future__ import annotations

from typing import Iterable, Optional

SPEEDS = (0.75, 1.0, 1.25, 1.5, 1.75, 2.0)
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


class Timeline:
    def __init__(self, start_ms: int = 0, speed: float = 1.0, skips: Iterable = ()):
        self.speed = float(speed) if speed else 1.0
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

    def filters(self, between: Iterable[str] = ()) -> list[str]:
        """ffmpeg 소리 거르개: 건너뛰기, between(크기 맞추기), 배속. 셋 다 없으면 빈 목록(원음 그대로)."""
        f: list[str] = []
        if self.skips:
            cut = "+".join(f"between(t,{(a - self.start_ms) / 1000:.3f},{(b - self.start_ms) / 1000:.3f})" for a, b in self.skips)
            f += ["asetnsamples=n=480:p=0", f"aselect='not({cut})'", "asetpts=N/SR/TB"]
        f += between
        if self.speed != 1.0:
            f.append(f"atempo={self.speed:g}")
        return f


def speed_of(v) -> Optional[float]:
    """화면에서 온 배속. 정해 둔 단계만."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return next((s for s in SPEEDS if abs(s - v) < 0.001), None)
