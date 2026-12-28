"""채팅 알림 소리: 낮은 두 음(미, 라), 0.6초. 받아 온 소리가 아니라 식으로 만든 것이고, 고른 출력 장치에서만 남.

울릴지는 화면이 아니라 여기서 정합니다(가려진 창의 화면 코드는 느려지거나 쉼). 화면은 지금 어느 방을 보고 있는지만 알려 줍니다.
음악과는 따로 여는 짧은 스피커라 음악을 줄이거나 끊지 않고, 통화방이나 친구에게 보내는 소리에도 안 섞입니다. 못 열면 조용히 넘어갑니다.
"""
from __future__ import annotations

import logging
import threading
import time

from . import speaker

log = logging.getLogger("karly.chime")
RATE, PARTY = 48000, "party"
QUIET_S, EVERY_S = 5.0, 20.0        # 이만큼 조용했으면 다시 울림. 쉬지 않고 쏟아져도 이만큼에 한 번
FIRST_VOL, FIRST_PEAK = .4, 10 ** (-13 / 20)       # 처음 크기(40%)일 때 가장 큰 곳: 고른 견본과 같은 -13dB


def tone(rate: int = RATE):
    """미 330Hz, 0.11초 뒤 라 440Hz. 앞뒤를 부드럽게 깎아 '툭' 소리가 없음. 가장 큰 곳이 1."""
    import numpy as np
    t = np.arange(int(rate * .6)) / rate
    out = np.zeros_like(t)
    for f, at, size in ((329.63, 0, 1.0), (440.0, .11, .75)):
        x = np.maximum(t - at, 0)
        out += (t >= at) * size * (np.sin(2 * np.pi * f * x) + .12 * np.sin(4 * np.pi * f * x) * np.exp(-x * 20)) * np.minimum(1, x / .012) * np.exp(-x * 9)
    out *= np.minimum(1, (t[-1] - t) / .04)
    return (out / np.abs(out).max()).astype(np.float32)


def wants(m: dict, mode: str, me: str, off=(), looking: str = "") -> bool:
    """울릴 글인지. 나에게 온 것(mine) = 내 글에 단 답장, 고른 사람끼리의 채팅. 누구에게 단 답장인지 모르면 안 울림."""
    if mode not in ("mine", "all") or str(m.get("user_id")) == me or m.get("room") in off or (looking and m.get("room") == looking):
        return False
    return mode == "all" or m.get("room") == PARTY or bool(me) and str((m.get("reply") or {}).get("user_id")) == me


class Bell:
    """몰려오면 한 번: 처음 것은 바로, 그 뒤 5초 안에 이어지는 것은 한 묶음."""

    def __init__(self) -> None:
        self.last_msg = self.last_ring = float("-inf")

    def hit(self, now: float) -> bool:
        ring = now - self.last_msg >= QUIET_S or now - self.last_ring >= EVERY_S
        self.last_msg = now
        if ring:
            self.last_ring = now
        return ring


class Chimer:
    def __init__(self, core) -> None:
        self.core, self.bell, self.looking = core, Bell(), ""       # looking: 지금 화면에 펼쳐져 있고 창이 맨 앞인 방
        self._busy = threading.Lock()
        self._tone = None

    def got(self, m: dict) -> None:
        """새 글이 옴."""
        s = self.core.settings
        off = [x for x in str(s.get("chat_sound_off") or "").split(",") if x]
        if s.get("chat_side") != "off" and wants(m, s.get("chat_sound"), str((self.core.me or {}).get("user_id") or ""), off, self.looking) and self.bell.hit(time.monotonic()):
            self.ring()

    def ring(self) -> bool:
        """한 번 울림. 앞의 소리가 아직 나는 중이거나 크기가 0이면 안 냄. 앱을 끌 때 기다리지 않게 따로 도는 줄에서."""
        vol = float(self.core.settings.get("chat_sound_vol") or 0)
        if vol <= 0 or not self._busy.acquire(blocking=False):
            return False
        threading.Thread(target=self._play, args=(min(1.0, vol),), daemon=True, name="chime").start()
        return True

    def _play(self, vol: float) -> None:
        import numpy as np
        out, how = None, "abort"
        try:
            if self._tone is None:
                self._tone = tone()
            a = np.repeat((self._tone * min(1.0, FIRST_PEAK * vol / FIRST_VOL))[:, None], 2, axis=1)
            began = time.monotonic()
            out = speaker.Speaker(RATE, 1024, 2, known=True)
            if time.monotonic() - began > 1.0:              # 장치가 늦게 열림: 한참 뒤에 울리면 헷갈림
                return
            out.start()
            for i in range(0, len(a), 1024):
                if len(a) - i < 1024:
                    a = np.concatenate((a, np.zeros((1024 - (len(a) - i), 2), np.float32)))
                out.write(a[i:i + 1024])
            how = "stop"
        except Exception as e:                              # 스피커가 없음, 음악이 새 장치를 여는 중: 알림은 없어도 되는 것
            log.info("chime skipped: %s", type(e).__name__)
        finally:
            try:
                if out:
                    out.close(how)
            except Exception as e:
                log.info("chime not closed: %s", type(e).__name__)
            self._busy.release()
