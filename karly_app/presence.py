"""디스코드 상태 표시(Rich Presence): 같은 PC에서 켜져 있는 디스코드 데스크톱 앱에 직접 알림.

칼리는 관여하지 않습니다. 디스코드 개발자 페이지의 앱 ID(discord_client_id)가 있어야 하고,
디스코드 프로필에는 '그 앱 이름 듣는 중'으로 뜹니다. 그래서 앱 이름을 Karly로 만든 디스코드 앱의 ID를 넣습니다.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Optional

log = logging.getLogger("karly.presence")


class Presence:
    def __init__(self) -> None:
        self.client_id = ""
        self.enabled = True
        self.status = "off"          # off | no_id | no_discord | on
        self._rpc = None
        self._want: Optional[dict] = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = False
        threading.Thread(target=self._loop, daemon=True).start()

    def configure(self, client_id: str, enabled: bool) -> None:
        with self._lock:
            if client_id != self.client_id:
                self._close()
            self.client_id, self.enabled = client_id.strip(), enabled
        self._wake.set()

    def show(self, title: str, artist: str, position_ms: int, duration_ms: int, together: bool,
             paused: bool = False) -> None:
        with self._lock:
            self._want = {"title": title, "artist": artist, "pos": position_ms, "dur": duration_ms,
                          "together": together, "paused": paused}
        self._wake.set()

    def clear(self) -> None:
        with self._lock:
            self._want = None
        self._wake.set()

    def shutdown(self) -> None:
        self._stop = True
        self._wake.set()

    def _close(self) -> None:
        if self._rpc is not None:
            try:
                self._rpc.clear()
                self._rpc.close()
            except Exception:
                pass
        self._rpc = None

    def _loop(self) -> None:
        import asyncio
        asyncio.set_event_loop(asyncio.new_event_loop())      # pypresence가 스레드 안에서 루프를 씀
        last = None
        while not self._stop:
            self._wake.wait(15)
            self._wake.clear()
            with self._lock:
                cid, enabled, want = self.client_id, self.enabled, self._want
            if not enabled:
                self._close()
                self.status, last = "off", None
                continue
            if not cid:
                self.status = "no_id"
                continue
            try:
                if self._rpc is None:
                    from pypresence import Presence as RPC
                    rpc = RPC(cid)
                    rpc.connect()
                    self._rpc, last = rpc, None
                if want != last:
                    if want is None:
                        self._rpc.clear()
                    else:
                        self._rpc.update(**self._activity(want))
                    last = want
                self.status = "on"
            except Exception as e:             # 디스코드 앱이 꺼져 있음 등: 15초 뒤 다시
                log.info("presence unavailable: %s", e)
                self._rpc = None
                self.status = "no_discord"
        self._close()

    @staticmethod
    def _activity(w: dict) -> dict:
        act = {"details": (w["title"] or "Karly")[:128],
               "state": ((w["artist"] + " · ") if w["artist"] else "") + ("칼리로 다 같이 듣는 중" if w["together"] else "Karly에서 듣는 중"),
               "large_text": "Karly에서 듣는 중"}
        try:
            from pypresence import ActivityType
            act["activity_type"] = ActivityType.LISTENING
        except Exception:
            pass
        if not w["paused"] and w["dur"]:
            start = int(time.time() - w["pos"] / 1000)
            act["start"], act["end"] = start, start + int(w["dur"] / 1000)
        act["state"] = act["state"][:128]
        return act
