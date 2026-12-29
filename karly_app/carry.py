"""넘기거나 앱을 끈 뒤 칼리가 남은 대기열까지 이어서 트는 것의 앱 쪽.

공유하는 동안 다음 곡들을 페이지 주소와 함께 칼리에게 알려 두고(칼리의 메모리에만 있음), 앱이 돌아오면 칼리가 틀던 곡부터 이어받음.
켜져 있던 앱이 잠깐 끊겼다 돌아온 것이면 저절로, 새로 켠 앱이면 사람이 고른 뒤에만: 컴퓨터를 켤 때 같이 켜진 앱이 갑자기 방송을 시작하지 않게.
"""
from __future__ import annotations

import asyncio
import time
from typing import Optional

from .library import clean_song, track_of
from .media import Track
from .net import link_in

KEEP = 50                    # 미리 알려 두는 곡 수
SHOW = 10                    # 그것을 못 받는 옛 접속구에는 이만큼, 이름만
SITES = ("youtube.com", "youtu.be", "soundcloud.com", "bandcamp.com", "vimeo.com")      # 칼리가 직접 여는 곳(접속구와 같은 목록)


def opens(t: Track) -> bool:
    """칼리가 앱 없이 스스로 틀 수 있는 곡인지."""
    return t.kind == "web" and bool(link_in(t.page_url, SITES))


class Carry:
    def __init__(self, core):
        self.core = core
        self.items: list[dict] = []          # 칼리가 알려 준 것: 서버마다 지금 트는 내 곡과 남은 곡
        self.hidden = False                  # '그대로 두기'를 누름

    @property
    def can(self) -> bool:
        return "carry_queue" in self.core.features

    # ---- 칼리에게 알려 둘 다음 곡
    def left(self) -> list[Track]:
        """지금 곡 뒤에 남은 곡. 전체 반복이어도 한 번만(사람 없이 끝없이 돌지 않게)."""
        o = self.core.order
        return o.queue[o.index + 1:][:KEEP] if o.current else []

    def rows(self, up: list[int]) -> list[dict]:
        o, can = self.core.order, self.can
        rest = len(o.queue) - o.index - 1
        out = []
        for i, t in ((i, o.queue[i]) for i in up[:KEEP if can else SHOW]):
            row = {"title": t.title[:200], "artist": t.artist[:100], "ms": t.duration_ms, "auto": t.auto}      # 파일 위치는 안 보냄
            if can and len(out) < rest:
                row.update({"n": t.id, "url": link_in(t.page_url, SITES), "thumb": t.thumb} if opens(t) else {"n": t.id, "file": True})
            out.append(row)
        return out

    def count(self) -> Optional[dict]:
        """넘기면 칼리가 이어서 틀 곡 수와 건너뛸 곡 수. 할 수 없으면 None."""
        if not self.can or not self.core.together:
            return None
        left = self.left()
        n = sum(map(opens, left))
        return {"songs": n, "skips": len(left) - n}

    # ---- 칼리가 이어서 트는 중
    def item(self, guild_id: str = "") -> Optional[dict]:
        return next((i for i in self.items if guild_id in ("", str(i.get("guild_id")))), None)

    def public(self) -> Optional[dict]:
        """왼쪽 아래 칸에 보일 것. 내가 공유하는 중이면 그 칸이 대신 말함."""
        it = self.item()
        if not it or self.hidden or self.core.together:
            return None
        gid = str(it["guild_id"])
        return {"guild_id": gid, "guild_name": next((g["name"] for g in self.core.guilds if str(g.get("id")) == gid), "통화방"),
                "now": str((it.get("now") or {}).get("title") or ""), "left": len(it.get("songs") or ()), "files": int(it.get("files") or 0)}

    def say(self) -> str:
        """공유가 끊긴 칸에 붙일 말."""
        it = self.item(str((self.core.together or {}).get("guild_id")))
        if not it or not it.get("started"):
            return ""
        left = len(it.get("songs") or ())
        return f"칼리가 남은 곡을 이어서 틀고 있어요{f' ({left}곡 더 있어요)' if left else ''}. 다시 송출하기를 누르면 칼리가 틀던 곡부터 이어받아요."

    def tell(self) -> None:
        self.core.emit("rest", self.public())

    def on_msg(self, d: dict) -> bool:
        if d.get("type") != "share_rest":
            return False
        items = [i for i in d.get("items") or () if isinstance(i, dict) and str(i.get("guild_id") or "").isdigit()]
        if not items:
            self.hidden = False
        self.items = items
        self.core.resume.follow(self.item())
        self.tell()
        core, run = self.core, (self.core.together or {}).get("run")
        if run and run.cut_off and not run.replaced and self.item(core.together["guild_id"]):
            if (text := self.say()):
                core.together["message"] = text
            core.together["can_resend"] = True
            core.emit("together", core._together_public())
            from .core import BACK_REST_S
            if time.monotonic() - core._back_at > BACK_REST_S:      # 켜져 있던 앱이 돌아옴. 인터넷이 계속 나쁘면 되풀이하지 않게
                core._back_at = time.monotonic()
                asyncio.ensure_future(self._come_back(run))
        return True

    def offline(self) -> None:
        """칼리와 끊김: 다시 이어지면 새로 알려 줌."""
        if self.items:
            self.items = []
            self.tell()

    async def _come_back(self, run) -> None:
        from .core import BACK_WAIT_S
        await asyncio.sleep(BACK_WAIT_S)
        core = self.core
        if core.together and core.together.get("run") is run and run.cut_off and not run.replaced and self.item(core.together["guild_id"]):
            await self.take(core.together["guild_id"])

    async def take(self, guild_id: str = "") -> dict:
        """이어받기: 칼리가 틀던 내 곡(남의 곡이 나오는 중이면 내 다음 곡)부터 내 PC에서 보냄."""
        core, it = self.core, self.item(str(guild_id or ""))
        if core.party.role:
            return {"ok": False, "message": "고른 사람과 같이 듣는 중이에요. 먼저 같이 듣기를 끝내 주세요."}
        rows = [r for r in [(it or {}).get("now"), *((it or {}).get("songs") or ())] if isinstance(r, dict)]
        if not rows:
            return {"ok": False, "message": "칼리가 이어서 틀던 곡이 이미 끝났어요."}
        i = next((i for i, t in enumerate(core.queue) if rows[0].get("n") and t.id == rows[0]["n"]), None)
        if i is None:                                    # 새로 켠 앱: 칼리가 알려 준 곡들로 대기열을 만듦
            songs = [s for r in rows if (s := clean_song({**r, "duration_ms": r.get("ms")})) and s.get("url")]
            if not songs:
                return {"ok": False, "message": "이어받을 곡을 읽지 못했어요."}
            tracks = [track_of(s) for s in songs]
            core.order.add(tracks, tracks[0], behind=True)
            if core.order.shuffle:                       # 섞는 중이어도 칼리가 틀던 차례 그대로
                rest = {id(t) for t in tracks}
                core.queue[:] = [t for t in core.queue if id(t) not in rest] + tracks
            i = core.order.find(tracks[0])
        gid = str(it["guild_id"])
        self.items = []
        core.order.go(i)
        if core.together and str(core.together["guild_id"]) == gid:
            core.together.pop("can_resend", None)
            core.together["message"] = ""
            core._queue_changed()
            await core._share_current(0)
            return {"ok": True}
        res = await core.start_together(gid)
        core._queue_changed()
        self.tell()
        return res

    async def end(self) -> dict:
        """칼리가 이어서 트는 것을 끝냄."""
        it = self.item()
        ok = bool(it) and await self.core.gate.send({"type": "share_stop", "guild_id": str(it["guild_id"])})
        return {"ok": ok, "message": "" if ok else "칼리에 연결되어 있지 않아요."}

    def keep(self) -> dict:
        """그대로 두기: 칸만 치움."""
        self.hidden = True
        self.tell()
        return {"ok": True}
