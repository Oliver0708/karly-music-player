"""신청곡: 고른 사람과 같이 듣는 방에서 손님이 '이 곡 다음에 틀어 주세요'라고 하고, 만든 사람이 받거나 거절함.

칼리 쪽에 새로 넣을 것이 없게, 신청도 대답도 그 방의 채팅 글로 오감. 그래서 옛 앱에서는 보통 글로 보이고, 새 앱은 카드로 그림.
- 신청: "신청곡: 제목 · 가수 링크" (손으로 '신청곡 링크'라고 써도 됨). 링크로 못 여는 곡(내 PC 파일)은 신청할 수 없음.
- 대답: 그 글에 다는 만든 사람의 답장(ANSWERS). 새 앱은 답장 대신 카드의 글이 바뀜. 만든 사람이 쓴 것만 대답으로 침.
- 대답을 못 받았어도(끊겼거나, 만든 사람이 옛 앱) 그 곡이 다음 곡으로 오르거나 나오면 카드가 알아챔.
어디에도 저장하지 않고, 방이 끝나면 사라짐.
"""
from __future__ import annotations

import asyncio
import re
import time
from typing import Optional

from . import cards
from .library import clean_song, track_of

ROOM = "party"
MARK = re.compile(r"\s*신청곡(?![가-힣])")
ANSWERS = {"yes": "신청곡을 다음 곡으로 넣었어요.", "no": "이 신청곡은 이번에는 못 틀어요."}      # 옛 앱에는 이 글이 답장으로 보임. 버전이 달라도 알아보게 바꾸지 않음
SAID = {v: k for k, v in ANSWERS.items()}
MINE_MAX = 3                        # 한 사람이 대답을 기다리게 둘 수 있는 곡
ALL_MAX = 20                        # 방 전체. 넘치면 그냥 곡 카드로만 보임
GAP_S = 1.6                         # 대답을 잇달아 보낼 때 사이(너무 빠르면 칼리가 안 받음)
AGAIN_S = 4.0                       # 신청 단추를 잇달아 눌러도 한 번만
TEXT_MAX = 500


def text_of(song: dict) -> str:
    url = cards.song_url(song["url"])
    name = " · ".join(filter(None, (" ".join(song["title"].split()), " ".join(song.get("artist", "").split()))))
    return f"신청곡: {name[:TEXT_MAX - len(url) - 6]} {url}"


class Wishes:
    def __init__(self, core):
        self.core = core
        self.open: dict[int, dict] = {}                      # 만든 사람: 아직 대답하지 않은 신청(글 번호 → 메시지), 온 차례대로
        self._just: dict[str, float] = {}
        self._out: list[tuple[int, str]] = []                # 보낼 대답
        self._sending: Optional[asyncio.Task] = None
        self._now = ""

    # ---------------------------------------------------------------- 상태
    @property
    def party(self):
        return self.core.party

    @property
    def can(self) -> bool:
        """지금 신청할 수 있는지: 남의 방에서 음악을 듣는 중이고, 칼리가 답장을 아는 때(0.1.8부터)."""
        p = self.party
        return p.guest and p._online and not self.core.video.on and self.core.rooms.on and self.core.rooms.marks

    def _rows(self) -> list[dict]:
        return [m for m in self.core.rooms.data.get(ROOM, {}).get("messages", ()) if m.get("wish")]

    def public(self) -> list[dict]:
        """만든 사람의 화면에 보일 신청들."""
        return [{"id": m["id"], "user_id": str(m["user_id"]), "name": m["name"], "img": m.get("img"), "song": self._song(m)} for m in self.open.values()]

    @staticmethod
    def _song(m: dict) -> dict:
        s = m["songs"][0]
        return {k: s.get(k) or d for k, d in (("url", ""), ("title", "제목 없음"), ("artist", ""), ("thumb", ""), ("duration_ms", 0), ("plain", False))}

    def clear(self) -> None:
        self.open.clear()
        self._out.clear()
        self._now = ""

    # ---------------------------------------------------------------- 손님
    async def ask(self, song: Optional[dict]) -> dict:
        core, s = self.core, clean_song(song or {})
        host = self.party.host.get("name") or "만든 사람"
        if not self.party.guest:
            return {"ok": False, "message": "친구 방에서 같이 듣는 동안에 신청할 수 있어요."}
        if not self.can:
            return {"ok": False, "message": "지금은 신청할 수 없어요."}
        url = cards.song_url((s or {}).get("url", ""))
        if not url:
            return {"ok": False, "message": "내 PC에만 있는 곡은 신청할 수 없어요. 링크가 있는 곡이면 돼요."}
        if (core.rooms.muted_until or 0) > time.time():
            return {"ok": False, "message": "채팅이 잠시 막혀 있어서 신청할 수 없어요."}
        if self._link(self.party.song) == url:
            return {"ok": False, "message": "지금 나오는 곡이에요."}
        if self._link(self.party.next) == url:
            return {"ok": False, "message": "다음에 나올 곡이에요."}
        waiting = [m for m in self._rows() if m["wish"]["state"] == "wait" and not m.get("deleted")]
        if any(m["songs"][0]["url"] == url for m in waiting) or self._just.get(url, 0) > time.monotonic():
            return {"ok": False, "message": "벌써 신청한 곡이에요."}
        if sum(bool(m["mine"]) for m in waiting) >= MINE_MAX:
            return {"ok": False, "message": f"대답을 기다리는 신청곡이 {MINE_MAX}곡이에요. {host}님이 고른 다음에 더 신청할 수 있어요."}
        self._just = {k: v for k, v in self._just.items() if v > time.monotonic()} | {url: time.monotonic() + AGAIN_S}
        r = await core.rooms.send(ROOM, text_of({**s, "url": url}))
        if not r["ok"]:
            self._just.pop(url, None)
            return r
        return {"ok": True, "message": f"{host}님에게 신청했어요."}

    # ---------------------------------------------------------------- 채팅에 온 글
    def got(self, m: dict) -> bool:
        """이 방에 온 새 글. 신청이면 표시를 붙이고, 만든 사람의 대답이면 그 신청에 적은 뒤 True(글로는 안 보임)."""
        host = str(self.party.host.get("user_id") or "")
        uid, to = str(m.get("user_id")), (m.get("reply") or {}).get("id")
        if uid == host and to is not None and m["text"] in SAID:
            was = next((x for x in self._rows() if x["id"] == to), None)
            if was is None:
                return False
            if was["wish"]["state"] == "wait":                # 대답보다 '다음 곡'이 먼저 바뀌어 올 수도 있음
                self._put(was, SAID[m["text"]], tell=was["mine"])
            return True
        songs = m.get("songs")
        if not songs or uid == host or not MARK.match(m["text"]) or m.get("reply"):
            return False
        m["songs"] = [{**songs[0], **cards.named(m["text"])}]      # 신청은 한 글에 한 곡. 진짜 이름을 물어보는 동안은 글에 적힌 이름으로
        wait = [x for x in self._rows() if x["wish"]["state"] == "wait" and not x.get("deleted")]
        if len(wait) >= ALL_MAX or sum(str(x["user_id"]) == uid for x in wait) >= MINE_MAX:
            return False
        m["wish"] = {"state": "wait"}
        if self.party.hosting:
            self.open[m["id"]] = m
        return False

    def came(self, m: dict) -> None:
        """신청 글이 방에 들어간 뒤: 만든 사람에게 알림."""
        if m.get("id") in self.open:
            self.core.emit("wish", {"id": m["id"], "n": len(self.open), "name": m["name"], "title": self._song(m)["title"]})
            self.party.changed()
        self._just.pop(m["songs"][0]["url"], None) if m.get("wish") and m["mine"] else None

    def gone(self, ids) -> None:
        """신청한 사람이 글을 지움 = 신청을 거둠."""
        if [self.open.pop(i) for i in list(self.open) if i in set(ids)]:
            self.party.changed()

    def fresh(self, m: dict) -> None:
        """카드의 제목을 새로 알게 됨."""
        if m.get("id") in self.open:
            self.party.changed()

    def _put(self, m: dict, state: str, tell: bool = False) -> None:
        if m["wish"]["state"] == state:
            return
        m["wish"] = {"state": state}
        self.core.rooms._set(ROOM, [m])
        if tell and state in ("yes", "no"):
            host, title = self.party.host.get("name") or "만든 사람", self._song(m)["title"]
            self.core.emit("toast", {"text": f"{host}님이 신청곡을 받았어요: {title}" if state == "yes" else f"{host}님이 이번에는 못 튼대요: {title}"})

    @staticmethod
    def _link(t) -> str:
        return cards.song_url(t.page_url) if t is not None and t.kind == "web" else ""

    def look(self) -> None:
        """지금 곡과 다음 곡이 바뀜: 신청 카드에 그대로 보임. 만든 사람이 직접 튼 곡이면 신청도 끝난 것."""
        p = self.party
        now = self._link(p.song if p.guest else self.core.current) if p.role else ""
        nxt = self._link(p.next) if p.guest else ""
        for m in self._rows():
            url, st = m["songs"][0]["url"], m["wish"]["state"]
            if m.get("deleted") or st == "done":
                continue
            if url == now and st != "no":
                self.open.pop(m["id"], None) and p.changed()
                self._put(m, "now")
            elif st == "now":
                self._put(m, "done")
            elif url == nxt and st == "wait":
                self._put(m, "yes", tell=m["mine"])

    # ---------------------------------------------------------------- 만든 사람
    async def answer(self, ids: list, ok: bool) -> dict:
        """신청을 받거나 거절함. ids가 비었으면 모두. 받은 곡은 지금 곡 다음에, 앞서 받은 신청곡이 있으면 그 뒤에."""
        core = self.core
        if not self.party.hosting:
            return {"ok": False, "message": "같이 듣기가 이미 끝났어요."}
        pick = [self.open[i] for i in ([int(i) for i in ids] if ids else list(self.open)) if i in self.open]
        if not pick:
            return {"ok": False, "message": "신청이 이미 끝났어요."}
        for m in pick:
            self.open.pop(m["id"])
        if ok:
            tracks = []
            for m in pick:
                t = track_of(self._song(m))
                t.thumb, t.by, t.by_id = t.thumb or self._song(m)["thumb"], str(m["name"])[:60], str(m["user_id"])
                tracks.append(t)
            await core.add_wished(tracks)
        for m in pick:
            self._put(m, "yes" if ok else "no")
            self._out.append((m["id"], ANSWERS["yes" if ok else "no"]))
        if self._sending is None or self._sending.done():
            self._sending = self.party._spawn(self._send())
        self.party.changed()
        n = len(pick)
        return {"ok": True, "n": n, "message": ("다음 곡으로 넣었어요." if n == 1 else f"{n}곡을 다음에 나오게 넣었어요.") if ok else ""}

    async def _send(self) -> None:
        """대답을 하나씩. 채팅이 막혀 있으면 안 보냄(곡이 나오면 상대 앱이 알아챔)."""
        while self._out and self.party.hosting:
            mid, text = self._out.pop(0)
            if (self.core.rooms.muted_until or 0) <= time.time():
                await self.core.rooms.send(ROOM, text, mid)
            await asyncio.sleep(GAP_S)
