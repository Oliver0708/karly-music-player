"""디스코드 상태 표시(Rich Presence): 같은 PC에서 켜져 있는 디스코드 데스크톱 앱에 직접 알림.

칼리는 관여하지 않습니다. 디스코드 개발자 페이지의 앱 ID(discord_client_id)가 있어야 하고,
디스코드 프로필에는 '그 앱 이름 듣는 중'으로 뜹니다. 그래서 이 앱의 이름으로 만든 디스코드 앱의 ID를 넣습니다(defaults.json, 비밀이 아님).
"""
from __future__ import annotations

import logging
import os
import sys
import tempfile
import threading
import time
from typing import Optional

from .names import SHORT, fit

log = logging.getLogger("karly.presence")
ANSWER_S, AGAIN_S = 10.0, 2.0     # 이어질 때 대답을 기다리는 시간, 처음 안 됐을 때 다시 해 보기까지


def near() -> bool:
    """디스코드 앱이 켜져 있는지: 디스코드가 만들어 두는 연결 통로의 이름만 봄. 열지도, 무엇을 보내지도 않음."""
    if sys.platform == "win32":
        roots = [r"\\?\pipe"]
    else:
        top = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
        roots = [top, os.path.join(top, "snap.discord"), os.path.join(top, "app/com.discordapp.Discord")]
    for root in roots:
        try:
            if any(n.startswith("discord-ipc-") for n in os.listdir(root)):
                return True
        except OSError:
            pass
    return False


class Presence:
    def __init__(self) -> None:
        self.client_id = ""
        self.enabled = False
        self.asking = False          # 아직 안 물어봄: 디스코드가 켜져 있고 곡이 나오면 status가 ask(화면이 한 번 물어봄)
        self.status = "off"          # off | ask | no_id | no_discord(꺼져 있음) | no_answer(켜져 있는데 안 이어짐) | on
        self._rpc = None
        self._want: Optional[dict] = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = False
        threading.Thread(target=self._loop, daemon=True).start()

    def configure(self, client_id: str, enabled: bool, asking: bool = False) -> None:
        with self._lock:
            if client_id != self.client_id:
                self._close()
            self.client_id, self.enabled, self.asking = client_id.strip(), enabled, asking and not enabled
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
        for name in ("clear", "close") if self._rpc is not None else ():      # 지우지 못해도 끊기는 함
            try:
                getattr(self._rpc, name)()
            except Exception:
                pass
        self._rpc = None

    @staticmethod
    def _connect(cid: str):
        import asyncio

        from pypresence import Presence as RPC

        class Line(RPC):
            async def handshake(self):                      # 받기만 하고 대답이 없으면 끝없이 기다리던 것
                await asyncio.wait_for(super().handshake(), ANSWER_S)

            async def create_reader_writer(self, path):
                await super().create_reader_writer(path)
                self.sock_reader.read = self.sock_reader.readexactly      # 긴 대답이 나뉘어 오면 앞부분만 읽고 틀렸다고 하던 것
        rpc = Line(cid)
        rpc.connect()
        return rpc

    def _loop(self) -> None:
        import asyncio
        asyncio.set_event_loop(asyncio.new_event_loop())      # pypresence가 스레드 안에서 루프를 씀
        last, missed, said = None, 0, ""
        while not self._stop:
            self._wake.wait(AGAIN_S if missed == 1 else 15)
            self._wake.clear()
            with self._lock:
                cid, enabled, want, asking = self.client_id, self.enabled, self._want, self.asking
            if not enabled:
                self._close()
                self.status, last, missed = "ask" if asking and cid and want and near() else "off", None, 0
                continue
            if not cid:
                self.status = "no_id"
                continue
            try:
                if self._rpc is None:
                    self._rpc, last = self._connect(cid), None
                if want != last:
                    if want is None:
                        self._rpc.clear()
                    else:
                        self._rpc.update(**self._activity(want))
                    last = want
                self.status, missed, said = "on", 0, ""
            except Exception as e:             # 디스코드 앱이 꺼져 있음 등. 켜져 있으면 곧 한 번 더, 그다음부터는 15초마다
                here, why, missed = near(), f"{type(e).__name__} {e}", missed + 1
                if why != said:                # 같은 까닭을 15초마다 적지 않음
                    log.info("디스코드 상태를 못 띄움(디스코드 %s): %s", "켜져 있음" if here else "꺼져 있음", why)
                said = why
                self._close()
                if not here:
                    self.status = "no_discord"
                elif missed > 1:
                    self.status = "no_answer"
        self._close()

    @staticmethod
    def _activity(w: dict) -> dict:
        act = {"details": (w["title"] or SHORT)[:128].ljust(2),                 # 디스코드는 한 글자를 안 받음
               "state": ((w["artist"] + " · ") if w["artist"] else "") + ("칼리로 다 같이 듣는 중" if w["together"] else fit("{앱}에서 듣는 중"))}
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
