"""서버별 채팅방(오른쪽 창)과, 같은 서버에서 앱을 켜 둔 사람. 칼리와 내가 함께 있는 서버마다 방이 하나씩 있음.

고른 사람과 같이 듣는 동안에는 그 사람들만의 방(party)이 맨 위에 하나 더 생깁니다. 채팅은 어디에도 저장하지 않습니다.
칼리 쪽이 옛 버전이면 꺼져 있고, core의 옛 채팅(통화방에 있을 때만)을 그대로 씁니다.
"""
from __future__ import annotations

import asyncio
import re
import time
from collections import deque
from typing import Optional

from . import cards
from .previews import first_link

KEEP = 200
PARTY = "party"
EMOJI = re.compile(r"<(a?):(\w{2,32}):(\d{5,25})>")
MARK_NO = {                                                  # 이모지, 지우기가 안 될 때
    "too_old": "오래된 글이라 이제 할 수 없어요.",
    "too_fast": "너무 빨라요. 잠깐 뒤에 해 주세요.",
    "too_many": "이 글에는 이모지를 더 남길 수 없어요.",
    "muted": "채팅이 잠시 막혀 있어요.",
    "not_yours": "내가 쓴 글만 고치거나 지울 수 있어요.",
    "too_many_edits": "이 글은 여러 번 고쳐서 더는 못 고쳐요.",
}


def short(text: str) -> str:
    """답장 위에 보일 한 줄(접속구가 줄이는 것과 같게)."""
    text = " ".join(EMOJI.sub(r":\2:", text).split())
    return text[:100] + ("…" if len(text) > 100 else "")


class Rooms:
    def __init__(self, core):
        self.core = core
        self.on = False
        self.marks = False                                   # 칼리 쪽이 이모지, 답장, 지우기를 아는지
        self.edits = False                                   # 내가 쓴 글 고치기를 아는지(0.2.8의 접속구부터)
        self.muted_until: Optional[int] = None
        self.lines = 0
        self.data: dict[str, dict] = {}                      # 서버 번호(또는 party) -> {messages, people, emojis}

    @staticmethod
    def _new() -> dict:
        return {"messages": deque(maxlen=KEEP), "people": [], "emojis": None}

    # ---------------------------------------------------------------- 화면으로
    def _room(self, key: str) -> dict:
        r = self.data.get(key) or self._new()
        g = next((g for g in self.core.guilds if g["id"] == key), {})
        core = self.core
        return {"id": key, "name": "고른 사람끼리" if key == PARTY else g.get("name") or "서버", "img": core.images.local_name(g.get("icon") or ""),
                "people": [core._decorate_person(p) for p in r["people"]],
                "emojis": [{**e, **core.images.emoji_names(e)} for e in r["emojis"] or [] if str(e.get("id", "")).isdigit()],
                "messages": [self._out(m) for m in r["messages"] if m["id"] not in core.hidden]}

    def _out(self, m: dict) -> dict:
        """화면으로 보낼 메시지. 내가 신고해서 가린 글은 답장 위에도 안 보이게."""
        if (m.get("reply") or {}).get("id") in self.core.hidden:
            return {**m, "reply": {"id": m["reply"]["id"], "gone": "hidden"}}
        return m

    @staticmethod
    def _emoji(e: dict) -> str:
        from .cache import emoji_url
        return emoji_url(e["id"], e.get("animated", False))

    def public(self) -> dict:
        ids = [PARTY] if self.core.party.role else []
        ids += [g["id"] for g in self.core.guilds] if self.on else []
        return {"on": self.on, "marks": self.marks, "edits": self.edits, "muted_until": self.muted_until, "rooms": [self._room(k) for k in ids]}

    def changed(self) -> None:
        self.core.emit("rooms", self.public())

    def _one(self, key: str) -> None:
        """그 방의 사람과 이모지만(메시지는 이미 화면에 있음)."""
        r = self._room(key)
        r.pop("messages")
        self.core.emit("room", r)

    def _set(self, key: str, rows: list[dict]) -> None:
        """바뀐 메시지만."""
        rows = [self._out(m) for m in rows if m["id"] not in self.core.hidden]
        if rows:
            self.core.emit("room_set", {"room": key, "messages": rows})

    # ---------------------------------------------------------------- 연결
    def online(self) -> None:
        self.on = "rooms" in self.core.features
        self.marks = self.on and "chat_marks" in self.core.features
        self.edits = self.marks and "chat_edit" in self.core.features
        self.changed()

    def sync(self, *keys: str) -> None:
        """끊겼다 다시 붙었을 때: 그 사이 지워진 글과 바뀐 이모지를 물어봄."""
        for key in keys:
            ids, where = [m["id"] for m in self.data.get(key, self._new())["messages"] if not m.get("deleted") and not m.get("line")], self._where(key)
            if self.marks and ids and where:
                asyncio.ensure_future(self.core.gate.send({"type": "chat_sync", "ids": ids, **where}))

    async def here(self) -> None:
        """이 앱이 켜져 있다고 알림. 설정에서 껐으면 목록에 안 보이고 초대도 안 옴."""
        if self.on:
            songs = self.core.showing.chosen                 # 아직 고르지 않았으면 말하지 않음(다른 기기에서 고른 것을 막지 않게)
            await self.core.gate.send({"type": "here", "visible": bool(self.core.settings.get("show_me")),
                                       "asks": bool(self.core.settings.get("party_asks")), "video": True, **({} if songs is None else {"songs": songs})})

    def forget(self) -> None:
        self.on, self.marks, self.edits, self.data, self.muted_until = False, False, False, {}, None
        self.changed()

    def party_ended(self) -> None:
        self.data.pop(PARTY, None)
        self.core.wishes.clear()
        self.changed()

    # ---------------------------------------------------------------- 칼리가 보낸 말
    def on_msg(self, d: dict) -> bool:
        kind, core = d.get("type"), self.core
        if kind == "rooms":
            self.muted_until = d.get("muted_until")
            for r in d.get("rooms") or []:
                self.data.setdefault(str(r["guild_id"]), self._new())["people"] = list(r.get("people") or [])
                asyncio.ensure_future(core._cache_people(r.get("people") or []))
            self.changed()
            self.sync(*(k for k in self.data if k != PARTY))
        elif kind == "room_people":
            key = str(d.get("guild_id"))
            self.data.setdefault(key, self._new())["people"] = list(d.get("people") or [])
            asyncio.ensure_future(core._cache_people(d.get("people") or []))
            self._one(key)
        elif kind == "room_info":
            key = str(d.get("guild_id"))
            self.data.setdefault(key, self._new())["emojis"] = list(d.get("emojis") or [])
            self._one(key)
            asyncio.ensure_future(core._cache_emojis(d.get("emojis") or []))
        elif kind == "guilds":                               # 서버에 들어가거나 나감
            core.guilds = list(d.get("guilds") or [])
            here = {g["id"] for g in core.guilds}
            self.data = {k: r for k, r in self.data.items() if k in here or k == PARTY}
            core.emit("me", {"me": core.me, "guilds": core.guilds, "features": core.features})
            asyncio.ensure_future(core._cache_people([{"avatar": g.get("icon")} for g in core.guilds]))
            self.changed()
        elif not self.on:
            return False                                     # 옛 접속구: core의 옛 채팅이 받음
        elif kind == "chat":
            self._take(PARTY if d.get("party_id") else str(d.get("guild_id")), d)
        elif kind in ("chat_marks", "chat_deleted", "chat_edited", "chat_state", "chat_mark_no"):
            self._changed_msgs(kind, PARTY if d.get("party_id") else str(d.get("guild_id")), d)
        elif kind == "chat_muted" or kind == "chat_denied" and d.get("reason") == "muted":
            self.muted_until = d.get("until")
            if kind == "chat_denied":
                core.emit("toast", {"text": "채팅이 잠시 막혀 있어요."})
            self.changed()
        elif kind == "chat_denied":
            core.emit("toast", {"text": "너무 빨라요. 잠깐 뒤에 보내 주세요." if d.get("reason") == "too_fast" else "지금은 이 방에 보낼 수 없어요."})
        else:
            return False
        return True

    def line(self, text: str) -> None:
        """같이 듣는 방에 넣는 작은 회색 한 줄(누가 들어왔는지). 이 앱에서만 보이고, 새 글로 세거나 소리를 내지 않음."""
        self.lines += 1
        m = {"id": f"line{self.lines}", "room": PARTY, "line": True, "text": text, "at": int(time.time()), "mine": False}
        self.data.setdefault(PARTY, self._new())["messages"].append(m)
        self.core.emit("room_msg", m)

    def _take(self, key: str, d: dict) -> None:
        core = self.core
        if key == PARTY and d.get("party_id") != core.party.id:
            return
        m = {"id": d.get("id"), "room": key, "party_id": d.get("party_id"), "user_id": d.get("user_id"), "name": d.get("name") or f"멤버 {str(d.get('user_id'))[-4:]}",
             "avatar": d.get("avatar"), "text": d.get("text", ""), "at": d.get("at") or int(time.time()), "mine": str(d.get("user_id")) == str(core.me.get("user_id"))}
        core._decorate_msg(m)
        if d.get("reply"):
            m["reply"] = dict(d["reply"])
            was = self._find(key, m["reply"].get("id"))
            if was and not m["reply"].get("gone") and not m["reply"].get("text"):      # 칼리는 글을 10분만 기억함: 내가 받아 둔 글로
                m["reply"]["text"] = short(was["text"])
        self._put_marks(m, d)
        if d.get("edits"):
            m["edits"] = int(d["edits"])
        songs, ask = self._songs(m), core.settings.get("link_previews")
        if key == PARTY and core.wishes.got(m):              # 만든 사람이 신청곡에 한 대답: 그 카드가 바뀌고, 글로는 안 보임
            return core.chimer.got(m)
        if songs and not ask:                                # 미리보기를 끔: 아무 데도 안 물음. 신청곡만 글에 적힌 이름으로, 커버 없이
            songs = []
            m["songs"] = [{**m["songs"][0], "wait": False, "plain": True}] if m.get("wish") else []
            if not m["songs"]:
                m.pop("songs")
        self._say(m)
        self.data.setdefault(key, self._new())["messages"].append(m)
        core.emit("room_msg", self._out(m))
        core.chimer.got(m)
        asyncio.ensure_future(core._cache_people([m]))
        core._cache_msg_emojis(m)
        core.wishes.came(m)
        if songs:
            asyncio.ensure_future(self._cards(key, m))
            return
        self._peek(m)

    @staticmethod
    def _songs(m: dict) -> list:
        songs = cards.find(m["text"])
        if songs:
            m["songs"] = [{"url": url, "raw": raw, "title": "", "artist": "", "wait": True} for raw, url in songs]
        return songs

    def _peek(self, m: dict) -> None:
        """곡이 아닌 링크의 제목 미리보기(전과 같음)."""
        link = first_link(m["text"])
        if link and not m.get("songs") and self.core.settings.get("link_previews"):
            asyncio.ensure_future(self.core._preview(m, link))

    # ---- 곡 링크는 카드로 (cards.py)
    @staticmethod
    def _say(m: dict) -> None:
        """카드로 보인 링크를 뺀, 화면에 보일 글."""
        if m.get("wish"):
            m["say"] = ""
        elif m.get("songs"):
            m["say"] = cards.rest(m["text"], m["songs"])
        else:
            m.pop("say", None)

    async def _cards(self, key: str, m: dict) -> None:
        """제목을 물어서 카드를 채움. 못 찾은 곡은 카드를 거두고 전처럼 링크로. 신청곡은 글에 적힌 이름으로라도 남음."""
        songs = m.get("songs")
        if not songs:                                        # 묻기도 전에 지웠거나 고침
            return
        found = await asyncio.gather(*(self.core.cards.look(s["url"]) for s in songs))
        if m.get("deleted") or m.get("songs") is not songs:  # 물어보는 사이에 지웠거나 고침
            return
        rows = [{**s, **c, "wait": False} if c else None for s, c in zip(m["songs"], found)]
        if m.get("wish") and rows[0] is None:
            rows = [{**m["songs"][0], "wait": False}]
        m["songs"] = [s for s in rows if s]
        if not m["songs"]:
            m.pop("songs")
            self._peek(m)
        self._say(m)
        self._set(key, [m])
        self.core.wishes.fresh(m)

    # ---- 이모지, 지우기
    def _find(self, key: str, mid) -> Optional[dict]:
        return next((m for m in self.data.get(key, self._new())["messages"] if m["id"] == mid), None)

    def _put_marks(self, m: dict, d: dict) -> bool:
        """이모지를 새 모습으로. 늦게 온 옛 소식은 버림."""
        if d.get("marks") is None or d.get("v", 0) < m.get("v", 0) or m.get("deleted"):
            return False
        had, m["v"], m["marks"], new = {x["e"] for x in m.get("marks", ())}, d.get("v", 0), [], []
        for x in d["marks"]:
            em = EMOJI.fullmatch(str(x.get("e")))
            m["marks"].append({"e": str(x.get("e")), "n": int(x.get("n") or 0), "me": bool(x.get("me")), "name": f":{em[2]}:" if em else "",
                               "img": self.core.images.local_name(self._emoji({"id": em[3], "animated": bool(em[1])})) if em else None})
            if em and x["e"] not in had:
                new.append({"id": em[3], "animated": bool(em[1])})
        if new:
            asyncio.ensure_future(self.core._cache_emojis(new))
        return True

    def _wipe(self, key: str, mid) -> list[dict]:
        """지운 글: 이 앱에서도 글과 미리보기를 없앰. 그 글에 단 답장 위의 글도."""
        out = []
        for m in self.data.get(key, self._new())["messages"]:
            if m["id"] == mid and not m.get("deleted"):
                for k in ("preview", "songs", "say", "wish"):
                    m.pop(k, None)
                self.core.wishes.gone([mid])
                m.update(deleted=True, text="", emoji_imgs={}, marks=[])
                out.append(m)
            elif (m.get("reply") or {}).get("id") == mid and m["reply"].get("gone") != "deleted":
                m["reply"] = {"id": mid, "gone": "deleted"}
                out.append(m)
        return out

    def _rewrite(self, key: str, mid, d: dict) -> list[dict]:
        """고친 글: 글과 카드, 미리보기를 새로. 그 글에 단 답장 위의 글도. 늦게 온 옛 소식은 버림."""
        m, n, core = self._find(key, mid), int(d.get("edits") or 0), self.core
        if not m or m.get("deleted") or n <= m.get("edits", 0):
            return []
        m["edits"] = n
        text = d.get("text")
        if text is None:                                     # 끊긴 사이에 고쳤는데 칼리도 이제 그 글을 모름(10분만 기억함)
            m["lost"] = True
            return [m]
        for k in ("preview", "songs", "say", "wish", "lost"):      # 신청곡을 고치면 신청은 거둔 것이고, 보통 글이 됨
            m.pop(k, None)
        core.wishes.gone([mid])
        m["text"] = text
        core._decorate_msg(m)
        core._cache_msg_emojis(m)
        if core.settings.get("link_previews"):
            if self._songs(m):
                asyncio.ensure_future(self._cards(key, m))
            else:
                self._peek(m)
        self._say(m)
        rows = [m]
        for x in self.data[key]["messages"]:
            if (x.get("reply") or {}).get("id") == mid and not x["reply"].get("gone"):
                x["reply"] = {**x["reply"], "text": short(text)}
                rows.append(x)
        return rows

    def _changed_msgs(self, kind: str, key: str, d: dict) -> None:
        if key == PARTY and d.get("party_id") != self.core.party.id:
            return
        if kind == "chat_deleted":
            return self._set(key, self._wipe(key, d.get("id")))
        if kind == "chat_edited":
            return self._set(key, self._rewrite(key, d.get("id"), d))
        if kind == "chat_marks":
            m = self._find(key, d.get("id"))
            return self._set(key, [m] if m and self._put_marks(m, d) else [])
        if kind == "chat_state":
            rows = [m for i in d.get("gone") or [] for m in self._wipe(key, i)]
            for x in d.get("marks") or []:
                m = self._find(key, x.get("id"))
                if m and x.get("marks") != [{k: y[k] for k in ("e", "n", "me")} for y in m.get("marks", ())] and self._put_marks(m, x):
                    rows.append(m)
            for x in d.get("edited") or []:
                rows += self._rewrite(key, x.get("id"), x)
            for i in d.get("old") or []:
                m = self._find(key, i)
                if m and not m.get("old"):
                    m["old"] = True
                    rows.append(m)
            return self._set(key, list({m["id"]: m for m in rows}.values()))
        m, why = self._find(key, d.get("id")), d.get("reason")
        if why == "too_old" and m:                           # 칼리가 이제 모르는 글: 버튼을 없앰
            m["old"] = True
            self._set(key, [m])
        if d.get("edit"):                                    # 고치던 칸을 다시 쓸 수 있게
            self.core.emit("edit_no", {"room": key, "id": d.get("id")})
            if why == "same":
                return
        if why == "muted":
            self.muted_until = d.get("until")
            self.changed()
        self.core.emit("toast", {"text": MARK_NO.get(why, "지금은 이 방에서 할 수 없어요.")})

    def draw_again(self) -> None:
        """캐시를 비운 뒤: 지금 보이는 프로필 그림과 이모지를 다시 받음."""
        core, p = self.core, self.core.party
        faces = [x for r in self.data.values() for x in (*r["people"], *r["messages"])]
        asyncio.ensure_future(core._cache_people([*faces, *p.members, p.host or {}, *(i["from"] for i in p.invites.values())]))
        emojis = [e for r in self.data.values() for e in r["emojis"] or []]
        if emojis:
            asyncio.ensure_future(core._cache_emojis(emojis))
        for r in self.data.values():
            for m in r["messages"]:
                core._cache_msg_emojis(m)
        marked = {(em[3], bool(em[1])) for r in self.data.values() for m in r["messages"] for x in m.get("marks", ()) if (em := EMOJI.fullmatch(x["e"]))}
        if marked:
            asyncio.ensure_future(core._cache_emojis([{"id": i, "animated": a} for i, a in marked]))

    # ---------------------------------------------------------------- 화면에서
    def _where(self, room: str) -> Optional[dict]:
        if room == PARTY:
            return {"party_id": self.core.party.id} if self.core.party.role else None
        return {"guild_id": room} if any(g["id"] == room for g in self.core.guilds) else None

    async def open(self, room: str) -> dict:
        """서버를 펼침: 이모지는 이때 한 번만 받음."""
        r = self.data.get(room)
        if self.on and room != PARTY and self._where(room) and (r is None or r["emojis"] is None):
            await self.core.gate.send({"type": "room_open", "guild_id": room})
        return {"ok": True}

    async def react(self, room: str, msg_id: int, emoji: str, on: bool) -> dict:
        return await self._mark(room, {"type": "chat_react", "id": int(msg_id), "emoji": str(emoji)[:64], "on": bool(on)})

    async def delete(self, room: str, msg_id: int) -> dict:
        return await self._mark(room, {"type": "chat_delete", "id": int(msg_id)})

    async def edit(self, room: str, msg_id: int, text: str) -> dict:
        """내가 쓴 글 고치기. 화면은 칼리의 대답이 와야 바뀜."""
        text, m = (text or "").strip(), self._find(str(room), int(msg_id))
        if not self.edits or not m or not m["mine"] or m.get("deleted") or m.get("old") or m.get("wish"):
            return {"ok": False, "message": "지금은 이 글을 고칠 수 없어요."}
        if not text:
            return {"ok": False, "message": "빈 글로는 고칠 수 없어요. 없애려면 지우기를 눌러 주세요."}
        if len(text) > 500:
            return {"ok": False, "message": "500자까지 쓸 수 있어요."}
        if text == m["text"]:
            return {"ok": True, "same": True}
        return await self._mark(room, {"type": "chat_edit", "id": int(msg_id), "text": text})

    async def _mark(self, room: str, msg: dict) -> dict:
        where = self._where(str(room))
        if not where or not self.marks:
            return {"ok": False, "message": "지금은 이 방에서 할 수 없어요."}
        ok = await self.core.gate.send({**msg, **where})     # 화면은 칼리의 대답이 와야 바뀜
        return {"ok": ok, "message": "" if ok else "칼리에 연결되어 있지 않아요."}

    async def send(self, room: str, text: str, reply_to: Optional[int] = None) -> dict:
        text, where = (text or "").strip(), self._where(str(room))
        if not text:
            return {"ok": False}
        if not where:
            return {"ok": False, "message": "지금은 이 방에 보낼 수 없어요."}
        if len(text) > 500:
            return {"ok": False, "message": "500자까지 보낼 수 있어요."}
        ok = await self.core.gate.send({"type": "chat", "text": text, **where, **({"reply_to": int(reply_to)} if reply_to and self.marks else {})})
        return {"ok": ok, "message": "" if ok else "칼리에 연결되어 있지 않아요."}

    async def report(self, room: str, msg_id: int, reason: str = "") -> dict:
        m = next((m for r in self.data.values() for m in r["messages"] if m["id"] == int(msg_id)), None)
        where = {"party_id": m["party_id"]} if m and m.get("party_id") else self._where(str(room))
        self.core.hidden.add(int(msg_id))                    # 신고한 메시지는 내 화면에서 바로 가림
        self.changed()
        return {"ok": bool(where) and await self.core.gate.send({"type": "chat_report", "id": int(msg_id), "reason": reason[:100], **where})}
