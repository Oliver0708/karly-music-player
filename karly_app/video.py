"""유튜브 영상 보기: 혼자, 또는 고른 사람과 같이(party). 영상과 소리는 유튜브의 공식 플레이어가 저마다의 PC에서 직접 틉니다.

여기서 정하는 것은 '어느 영상을, 어디서, 멈춤인지'(시간표)와 다음 영상 목록뿐이고, 플레이어는 화면(ui/watch.js)이 움직입니다.
- 혼자 볼 때는 플레이어가 가는 대로 시간표가 따라감. 같이 볼 때는 모두가 칼리 시계로 셈한 시간표를 따라감.
- 같이 볼 때 시간표와 목록의 주인은 만든 사람의 앱. 손님은 부탁만 하고(party_want), 만든 사람 앱이 정해서 다시 알림.
- 칼리는 번호와 시각만 전함. 목록은 어디에도 안 적고, 방이 끝나면 사라짐.
- 처음 한 번 묻기 전에는(설정 video_ok) 유튜브에 아무것도 안 감. 로그인, 나이, 지역에 막힌 영상은 돌아가지 않고 못 본다고 말함.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Optional

from . import media
from .media import Track
from .titles import joined

log = logging.getLogger("karly.video")
ID = re.compile(r"[\w-]{11}", re.A)
LIST_MAX, EACH_MAX = 20, 5          # 다음 영상: 방에, 한 사람이
BEGIN_S = 10.0                      # 같이 볼 때 내 쪽이 광고 등으로 늦어도 이만큼 뒤에는 모두 시작
NEXT_S = 5.0                        # 끝나고 다음 영상까지
END_MS = 2000                       # 알려진 길이를 이만큼 넘기면 끝난 것(내 창이 내려가 있어도 이어지게)
FAILS = 3                           # 이어서 이만큼 못 열면 멈춤
REACTS = 5                          # 반응의 가짓수
LOOK_S = 12.0
BLOCKED = "이 영상은 여기서 볼 수 없어요."
GONE = {100: "지워졌거나 비공개인 영상이에요.", 101: "올린 사람이 다른 곳에서 못 보게 막은 영상이에요.", 150: "올린 사람이 다른 곳에서 못 보게 막은 영상이에요."}
NOT_ADDED = {"rate": "영상은 1분에 6개까지 넣을 수 있어요.", "bad": "넣을 수 없는 영상이에요."}


def clean(d) -> Optional[dict]:
    """영상 하나: 번호, 제목, 올린 사람, 길이. 번호가 이상하면 None."""
    if not isinstance(d, dict):
        return None
    vid = str(d.get("id") or media.video_id(str(d.get("url") or d.get("page_url") or "")))
    if not ID.fullmatch(vid):
        return None
    try:
        ms = min(86400_000, max(0, int(d.get("ms") or d.get("duration_ms") or 0)))
    except (TypeError, ValueError, OverflowError):
        ms = 0
    return {"id": vid, "title": " ".join(joined(str(d.get("title") or "")).split())[:200] or "제목 없음", "artist": " ".join(joined(str(d.get("artist") or "")).split())[:200], "ms": ms}


def look(vid: str) -> dict:
    """영상의 제목, 길이, 퍼가기가 되는지(작업 스레드에서). 소리나 영상 주소는 찾지 않음. 지워진 영상이면 예외."""
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "socket_timeout": 8, "extractor_retries": 1}
    with yt_dlp.YoutubeDL(opts) as ydl:
        i = ydl.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False, process=False) or {}
    return {"id": vid, "title": joined(str(i.get("title") or "")), "artist": joined(str(i.get("channel") or i.get("uploader") or "")), "ms": int((i.get("duration") or 0) * 1000),
            "embed": i.get("playable_in_embed") is not False, "live": i.get("live_status") in ("is_live", "is_upcoming")}


class Video:
    def __init__(self, core):
        self.core = core
        self.on = False
        self.load = 0                       # 화면이 새 영상을 싣는 번호
        self.jump = 0                       # 멈춤, 재생, 자리 옮기기를 한 횟수(화면이 새로 따라야 할 때)
        self.wire = 0                       # 같이 볼 때 칼리에 알린 번호(party.gen)
        self.count = 0
        self.shown = True                   # 창이 보이는지. 안 보이는 채로는 틀지 않음
        self._loop_task: Optional[asyncio.Task] = None
        self._adding: set = set()
        self._clear()

    def _clear(self) -> None:
        self.video: Optional[dict] = None   # {id, title, artist, ms, by, who}
        self.track: Optional[Track] = None
        self.playing = False
        self.t0 = 0.0                       # 처음 자리가 나온 시각(내 시계, 초)
        self.out_ms = 0.0                   # 멈춘 자리
        self.begun = False                  # 시간표가 가기 시작함
        self._asked_at = 0.0
        self._sync: Optional[dict] = None   # 손님: 만든 사람이 알려 준 시각
        self._sent: Optional[float] = None
        self._stale = False
        self.items: list[dict] = []
        self.free = True                    # 누구나 멈추고 자리를 옮김
        self.at: Optional[float] = None     # 다음 영상으로 넘어갈 시각(내 시계)
        self.fails = 0
        self.over = False                   # 끝까지 봄
        self.note = ""
        self.spot = ""                      # 내 플레이어: ready | catching | blocked | sound(눌러야 소리가 남) | paused
        self.me_paused = False
        self._told = ""
        self._rest = False                  # 창이 내려가서 멈춘 것(혼자 볼 때)

    # ---------------------------------------------------------------- 상태
    @property
    def party(self):
        return self.core.party

    @property
    def guest(self) -> bool:
        return self.party.guest

    @property
    def me(self) -> str:
        return str(self.core.me.get("user_id") or "")

    @property
    def can(self) -> bool:
        """멈추고 자리를 옮길 수 있는지."""
        return not self.guest or self.free

    @property
    def mine(self) -> bool:
        return bool(self.video) and str(self.video.get("by") or "") == self.me

    def pos(self) -> float:
        now = time.monotonic()
        if self.guest and self._sync and self.playing:
            at = self.party.clock.to_local(float(self._sync.get("t0") or 0))
        elif self.playing:
            at = self.t0
        else:
            return self.out_ms
        ms = max(0.0, (now - at) * 1000)
        return min(ms, self.video["ms"]) if self.video and self.video["ms"] else ms

    def public(self) -> dict:
        v = self.video
        face = lambda w: self.core._decorate_person(w) if w else {}
        return {"on": self.on, "ok": bool(self.core.settings.get("video_ok")), "supported": "party_video" in self.core.features,
                "load": self.load, "jump": self.jump, "id": v["id"] if v else "", "song": self.track.public() if self.track else None, "who": face(v.get("who")) if v else {},
                "playing": self.playing, "begun": self.begun, "pos_ms": round(self.pos()), "follow": bool(self.party.role) and self.begun, "together": bool(self.party.role),
                "hosting": self.party.hosting, "can": self.can, "skip": not self.guest or self.mine, "free": self.free, "me_paused": self.me_paused, "shown": self.shown,
                "items": [{**{k: i[k] for k in ("n", "id", "title", "ms", "bad")}, "who": face(i.get("who")), "mine": not self.guest or str((i.get("who") or {}).get("user_id") or i.get("by") or "") == self.me} for i in self.items],
                "in_ms": None if self.at is None else max(0, round((self.at - time.monotonic()) * 1000)), "over": self.over, "note": self.note, "spot": self.spot}

    def state(self) -> dict:
        """맨 아래 재생바와 작은 플레이어가 음악과 같은 모양으로 읽는 것."""
        p = self.core.player.state()
        moving = self.playing and not self.me_paused or bool(self.video) and not self.begun and not self.over and self.spot != "blocked"
        return {**p, "playing": moving, "paused": not moving, "position_ms": round(self.pos()), "speed": 1.0, "error": "", "fading": False}

    def changed(self) -> None:
        self.core.emit("video", self.public())
        self.core._player_changed()

    # ---------------------------------------------------------------- 시작과 끝
    async def open(self, video: dict) -> dict:
        """영상을 바로 틂. 만든 사람이면 모두에게, 손님이면 목록에 넣는 것이 됨."""
        v = clean(video)
        if not v:
            return {"ok": False, "message": "유튜브 영상이 아니라서 볼 수 없어요."}
        if self.guest:
            return await self.add(v)
        if self.core.together:
            return {"ok": False, "message": "서버에서 재생하는 중이에요. 먼저 서버 재생을 끝내 주세요."}
        if self.party.hosting and "party_video" not in self.core.features:
            return {"ok": False, "message": "칼리 쪽을 새로 넣으면 같이 볼 수 있어요. 지금은 혼자 볼 때만 돼요."}
        self.fails = 0
        self._begin({**v, "by": self.me, "who": dict(self.core.me)})
        return {"ok": True}

    def _begin(self, v: dict) -> None:
        self._enter()
        self.load, self.jump = self.load + 1, self.jump + 1
        self.video, self.playing, self.begun, self.out_ms, self.over, self.at, self.note, self.spot, self._told = v, False, False, 0.0, False, None, "", "", ""
        self.me_paused, self._asked_at, self._sync, self._sent, self._rest = False, time.monotonic(), None, None, False
        self.track = Track(title=v["title"], artist=v.get("artist") or "", duration_ms=v["ms"], kind="web", page_url=f"https://www.youtube.com/watch?v={v['id']}",
                           thumb=f"https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg")
        if self.core.settings.get("video_ok"):
            self._spawn(self._cover(self.track))
        if self.party.hosting:
            self._spawn(self._tell_video())
        self.changed()

    def _spawn(self, coro) -> asyncio.Task:
        return self.party._spawn(coro)

    async def _cover(self, t: Track) -> None:
        for url in media.cover_urls(t.thumb):
            name = await self.core.images.fetch(url)
            if name:
                t.cover = name
                if self.track is t:
                    self.changed()
                return

    def _enter(self) -> None:
        """음악을 쉬게 하고 영상으로."""
        if self.on:
            return
        self.on = True
        core, p = self.core, self.core.player
        core._prep_gen = getattr(core, "_prep_gen", 0) + 1
        core.preparing = ""
        core._busy("")
        if not self.guest:
            pos = p.position_ms if p.track is core.current and not p.at_end else 0
            p.stop()
            if core.current:
                p.park(core.current, pos)
        if self._loop_task is None or self._loop_task.done():
            self._loop_task = self._spawn(self._loop())
        core._want_lyrics()

    def leave(self, tell: bool = True) -> None:
        """영상을 끝냄. 음악은 멈춰 있던 자리 그대로. 같이 보는 방이 남아 있으면 다음 영상 목록은 그대로 둠."""
        if not self.on:
            return
        keep = (self.items, self.free) if self.party.role else None
        if tell and self.party.hosting:
            self.party.gen += 1
            self._spawn(self.party._send("video", gen=self.party.gen, video=None))
        self.on = False
        self._clear()
        if keep:
            self.items, self.free = keep
        if self._loop_task:
            self._loop_task.cancel()
            self._loop_task = None
        self.core._want_lyrics()
        self.changed()

    async def close(self) -> dict:
        """화면의 '음악으로 돌아가기'. 손님은 방에서 나가야 끝남."""
        if self.guest:
            return {"ok": False, "message": "만든 사람이 음악으로 바꾸거나, 같이 보기에서 나가면 돼요."}
        self.leave()
        return {"ok": True}

    def party_over(self, guest: bool) -> None:
        """같이 보기가 끝남: 손님은 음악으로, 만든 사람은 보던 영상을 혼자 이어서 봄."""
        if guest:
            self.on and self.leave(tell=False)
        elif self.on:
            self.free, self.jump = True, self.jump + 1
            self.changed()
        self.items = [] if guest or not self.on else [i for i in self.items if str(i.get("by") or "") == self.me]

    # ---------------------------------------------------------------- 움직이기: 재생바, 플레이어의 단추, 손님의 부탁이 모두 여기로
    def _line(self, playing: bool, ms: float) -> None:
        """시간표를 바꿈(만든 사람이거나 혼자)."""
        if self.video and self.video["ms"]:
            ms = min(ms, self.video["ms"])
        ms = max(0.0, float(ms))
        self.playing, self.out_ms, self.t0 = playing, ms, time.monotonic() - ms / 1000
        self.begun, self.over, self.at, self.jump = True, False, None, self.jump + 1
        self._told_next()
        self._spawn(self._tell_sync())
        self.changed()

    async def _want(self, act: str, **d) -> None:
        await self.party._send("want", gen=self.wire, act=act, **d)

    async def play(self, on: bool, ms: Optional[float] = None) -> None:
        if not self.video:
            return
        if self.guest and (self.me_paused and on or not self.free):       # 나만 멈추고, 다시 누르면 지금 자리로
            self.me_paused = not on
            self.jump += 1
            self._report()
            return self.changed()
        if self.guest:
            return await self._want("play" if on else "pause")
        if self.over and on:
            ms = 0
        self._rest = on and not self.shown and not self.party.role
        self._line(on and not self._rest, self.pos() if ms is None else ms)      # 창이 안 보이면 보일 때 이어서

    async def toggle(self) -> None:
        if self.at is not None:
            await self.skip()
        elif self.guest:
            await self.play(self.me_paused or not self.playing)
        elif not self.begun and self.video and not self.over:             # 아직 안 나오는 영상에서 누르면 다시 틀어 봄
            self.jump += 1
            self.changed()
        else:
            await self.play(not self.playing)

    async def seek(self, ms: float) -> None:
        if not self.video or not self.can:
            return
        if self.guest:
            return await self._want("seek", ms=max(0, round(float(ms))))
        self._line(self.playing or not self.begun or self.over, ms)

    async def skip(self) -> dict:
        """다음 영상으로. 만든 사람, 그리고 지금 영상을 넣은 사람."""
        if self.guest:
            if self.at is None and not self.mine:
                return {"ok": False, "message": "영상은 만든 사람과 그 영상을 넣은 사람이 넘길 수 있어요."}
            await self._want("skip")
            return {"ok": True}
        if not self._next():
            return {"ok": False, "message": "다음에 볼 영상이 없어요."}
        return {"ok": True}

    async def hold(self) -> dict:
        """'5초 뒤 다음 영상'을 멈춤."""
        if self.guest:
            await self._want("hold")
        elif self.at is not None:
            self.at = None
            self._told_next()
            self.changed()
        return {"ok": True}

    async def set_free(self, on: bool) -> dict:
        if self.guest:
            return {"ok": False}
        self.free = bool(on)
        self._told_next()
        self.changed()
        return {"ok": True}

    def show(self, on: bool) -> None:
        """창이 내려갔거나 다시 보임."""
        if self.shown == bool(on):
            return
        self.shown = bool(on)
        if self.on:
            if not self.party.role and self.begun:
                if not self.shown and self.playing:
                    self._rest = True
                    self._line(False, self.pos())
                elif self.shown and self._rest:
                    self._rest = False
                    self._line(True, self.out_ms)
            self._report()
            self.changed()

    # ---------------------------------------------------------------- 다음 영상 목록
    def _why_not(self, vid: str, by: str) -> str:
        if len(self.items) >= LIST_MAX:
            return "다음 영상은 20개까지 넣을 수 있어요."
        if any(i["id"] == vid for i in self.items):
            return "벌써 들어 있어요."
        if self.party.role and sum(1 for i in self.items if str((i.get("who") or {}).get("user_id") or i.get("by") or "") == by) >= EACH_MAX:
            return "한 사람이 5개까지 넣을 수 있어요. 본 다음에 더 넣어 주세요."
        return ""

    async def look(self, q: str) -> dict:
        """붙여넣은 유튜브 링크 하나의 제목과 길이."""
        vid = media.video_id(str(q or ""))
        if not vid:
            return {"ok": False, "message": "유튜브 영상 링크가 아니에요."}
        return await self._look(vid)

    async def _look(self, vid: str) -> dict:
        try:
            i = await asyncio.wait_for(asyncio.to_thread(look, vid), LOOK_S)
        except (Exception, asyncio.TimeoutError) as e:
            gone = re.search(r"private|unavailable|removed|terminated|does not exist", str(e), re.I)
            log.info("video not looked up: %s", type(e).__name__)
            return {"ok": False, "gone": bool(gone), "message": GONE[100] if gone else "유튜브가 지금 대답하지 않아요. 잠시 뒤 다시 해 주세요."}
        return {"ok": True, "video": {**clean(i), "embed": i["embed"], "live": i["live"]}}

    async def add(self, video: dict) -> dict:
        """다음 영상에 넣기. 넣는 사람의 앱이 여기서 볼 수 있는 영상인지 먼저 봄."""
        v = clean(video)
        if not v:
            return {"ok": False, "message": "유튜브 영상이 아니라서 넣을 수 없어요."}
        why = self._why_not(v["id"], self.me)
        if why or v["id"] in self._adding:
            return {"ok": not why, "message": why}
        self._adding.add(v["id"])
        try:
            got = await self._look(v["id"])
        finally:
            self._adding.discard(v["id"])
        if got["ok"]:
            i = got["video"]
            if i["live"]:
                return {"ok": False, "message": "생방송은 끝이 없어서 목록에 못 넣어요. 바로 보기만 돼요."}
            if not i["embed"]:
                return {"ok": False, "blocked": True, "id": v["id"], "message": GONE[150]}
            v = {**v, "title": i["title"] if i["title"] != "제목 없음" else v["title"], "artist": i["artist"] or v["artist"], "ms": i["ms"] or v["ms"]}
        elif got.get("gone"):
            return {"ok": False, "message": got["message"]}
        if not self.on:
            return {"ok": False, "message": "그 사이 영상 보기가 끝났어요."}
        why = self._why_not(v["id"], self.me)
        if why:
            return {"ok": False, "message": why}
        if self.guest:
            await self._want("add", video={k: v[k] for k in ("id", "title", "ms")})
        else:
            self._put(v, self.me, dict(self.core.me))
        return {"ok": True, "message": "다음 영상에 넣었어요."}

    def _put(self, v: dict, by: str, who: dict) -> None:
        self.count += 1
        self.items.append({"n": self.count, "id": v["id"], "title": v["title"], "artist": v.get("artist") or "", "ms": v["ms"], "by": by, "who": who, "bad": ""})
        if self.at is None and (self.over or self.video is None):          # 다 보고 기다리던 중이면 이어짐
            self._count_down()
        self._told_next()
        self.changed()

    async def drop(self, n: int) -> dict:
        i = next((i for i in self.items if i["n"] == n), None)
        if not i:
            return {"ok": False, "message": "이미 빠졌어요."}
        if self.guest:
            await self._want("drop", n=n)
        else:
            self._out(n)
        return {"ok": True}

    def _out(self, n: int) -> None:
        self.items = [i for i in self.items if i["n"] != n]
        if not any(not i["bad"] for i in self.items):
            self.at = None
        self._told_next()
        self.changed()

    async def move(self, n: int, to: int) -> dict:
        """순서 바꾸기는 만든 사람만."""
        i = next((i for i in self.items if i["n"] == n), None)
        if self.guest or not i:
            return {"ok": False}
        self.items.remove(i)
        self.items.insert(max(0, min(len(self.items), int(to))), i)
        self._told_next()
        self.changed()
        return {"ok": True}

    def _next(self) -> bool:
        while self.items:
            i = self.items.pop(0)
            if not i["bad"]:
                self._begin({k: i[k] for k in ("id", "title", "artist", "ms", "by", "who")})
                self._told_next()
                return True
        self.at = None
        self._told_next()
        self.changed()
        return False

    def _count_down(self) -> None:
        self.at = time.monotonic() + NEXT_S if any(not i["bad"] for i in self.items) and self.fails < FAILS else None

    def _ended(self) -> None:
        self.playing, self.begun, self.over, self.out_ms = False, True, True, float(self.video["ms"])
        self.jump += 1
        self._count_down()
        self._told_next()
        self._spawn(self._tell_sync())
        self.changed()

    # ---------------------------------------------------------------- 화면의 플레이어가 알려 주는 것
    async def said(self, load: int, what: str, ms: float = 0, jump: int = -1, dur: float = 0, code: int = 0) -> dict:
        v = self.video
        if not self.on or not v or load != self.load:
            return {"ok": False}
        ms = max(0.0, min(86400_000.0, float(ms)))
        solo = not self.party.role
        if dur and not v["ms"] and 0 < dur < 86400_000:
            v["ms"] = self.track.duration_ms = int(dur)
        if what in ("at", "moving"):                        # 나오는 중. 혼자면 시간표가 플레이어를 따라감
            if self.spot != "ready":
                self.spot = "ready"
                self.note, self.fails = "", 0
            if self.guest or not solo and self.begun:
                self._report()
                return {"ok": True}
            if jump == self.jump and (not self.begun or not self.playing or abs(self.pos() - ms) > 400):
                self.playing, self.begun, self.over, self.t0 = True, True, False, time.monotonic() - ms / 1000
                self._spawn(self._tell_sync())
                self.changed()
        elif what in ("play", "pause", "seek"):             # 유튜브 플레이어의 단추를 직접 누름
            if what == "seek":
                if self.can:
                    await self.seek(ms)
                else:
                    self.jump += 1
                    self.changed()
            else:
                await self.play(what == "play", ms if solo else None)
        elif what == "ended":
            if not self.guest and not self.over and (solo or not v["ms"] or self.pos() > v["ms"] - 5000):
                v["ms"] = v["ms"] or int(ms)
                self._ended()
        elif what == "catching" and self.spot != "catching":
            self.spot = "catching"
            self._report()
            self.changed()
        elif what == "sound":                               # 저절로 틀기가 막힘: 소리 없이 틀지 않고 눌러 달라고 함
            self.spot = "sound"
            self.changed()
        elif what == "error":
            self._blocked(int(code))
        return {"ok": True}

    def _blocked(self, code: int) -> None:
        why = GONE.get(code, BLOCKED)
        log.info("video blocked: %s", code)
        self.spot = "blocked"
        self._report()
        if self.guest:
            self.note = f"{why} 다음 영상부터 같이 봐요."
        else:
            self.playing, self.over, self.begun = False, True, False
            self.fails += 1
            self._count_down()
            self.note = why if self.at is None else f"{why} 5초 뒤 다음 영상으로 넘어가요."
            if self.fails >= FAILS and self.items:
                self.note = "영상 세 개를 이어서 열지 못해서 멈췄어요. 인터넷을 확인하고 다시 눌러 주세요."
                self.fails = 0
            self._told_next()
        self.changed()

    def _report(self) -> None:
        """손님: 내가 잘 따라가고 있는지 만든 사람에게."""
        s = "paused" if self.me_paused or not self.shown else self.spot if self.spot in ("catching", "blocked") else "ready"
        if self.guest and self.video and s != self._told:
            self._told = s
            self._spawn(self.party._send("state", gen=self.wire, state=s))

    # ---------------------------------------------------------------- 만든 사람: 알리기
    async def _tell_video(self) -> None:
        v = self.video
        self.party.gen += 1
        self.wire, self._sent = self.party.gen, None
        self._stale = not await self.party._send("video", gen=self.wire, video={k: v[k] for k in ("id", "title", "ms", "by")})
        await self._tell_next()
        await self._tell_sync()

    async def _tell_sync(self) -> None:
        if self.party.hosting and self.video and self.wire:
            t0 = self._sent = self.party.clock.to_gate(self.t0)
            self._stale = not await self.party._send("sync", gen=self.wire, playing=self.playing, **({"t0": t0} if self.playing else {"out_ms": self.out_ms})) or self._stale

    def _told_next(self) -> None:
        if self.party.hosting:
            self._spawn(self._tell_next())

    async def _tell_next(self) -> None:
        if self.party.hosting:
            await self.party._send("next", items=[{k: i[k] for k in ("n", "id", "title", "ms", "by", "bad")} for i in self.items], free=self.free,
                                   at=None if self.at is None else self.party.clock.to_gate(self.at))

    def begin_party(self) -> None:
        """혼자 보다가 사람을 부름: 보던 자리 그대로 같이."""
        if self.on and self.video:
            self.jump += 1
            self._spawn(self._tell_video())

    def back(self) -> None:
        """만든 사람이 끊겼다 돌아옴. 못 알린 것이 있으면 영상부터 다시."""
        if self.on and self.video:
            self._spawn(self._tell_video() if self._stale else self._again())

    async def _again(self) -> None:
        await self._tell_next()
        await self._tell_sync()

    async def _loop(self) -> None:
        while self.on:
            await asyncio.sleep(0.25)
            try:
                self._step()
            except Exception as e:
                log.warning("video: %s: %s", type(e).__name__, e)

    def _step(self) -> None:
        if self.guest or not self.video:
            return
        now = time.monotonic()
        if self.at is not None and now >= self.at:
            self._next()
        elif self.party.hosting and not self.begun and not self.over and now - self._asked_at > BEGIN_S:
            self._line(True, 0)                             # 내 쪽이 늦음(광고, 창이 내려가 있음): 먼저 시작하고 나는 뒤에 따라감
        elif self.playing and self.party.hosting:
            if self.video["ms"] and (now - self.t0) * 1000 > self.video["ms"] + END_MS:
                self._ended()
            elif self._sent is None or abs(self.party.clock.to_gate(self.t0) - self._sent) > 120:      # 시계를 더 잘 맞추게 됨
                self._spawn(self._tell_sync())

    # ---------------------------------------------------------------- 칼리가 전해 준 것
    def on_msg(self, kind: str, d: dict) -> bool:
        """party가 넘겨 줌. 내가 볼 것이 아니면 False."""
        if kind == "party_react":
            who = d.get("who") or {}
            if self.on and type(d.get("e")) is int and 0 <= d["e"] < REACTS:
                self.core.emit("react", {"e": d["e"], "n": max(1, min(9, int(d.get("n") or 1))), "name": str(who.get("name") or "")[:40], "id": str(who.get("user_id") or "")})
        elif kind == "party_want_no":
            self.core.emit("toast", {"text": NOT_ADDED.get(str(d.get("reason")), NOT_ADDED["bad"])})
        elif kind == "party_want" and self.party.hosting:
            self._asked(d)
        elif kind == "party_video" and self.guest:
            self._got_video(d)
        elif kind == "party_sync" and self.guest and self.on:
            if int(d.get("gen") or 0) == self.wire:
                self._got_sync(d)
        elif kind == "party_next" and self.guest and isinstance(d.get("items"), list):
            self._got_next(d)
        else:
            return False
        return True

    def _asked(self, d: dict) -> None:
        """손님의 부탁. 들어줄 수 있는 것만."""
        act, who = d.get("act"), d.get("who") or {}
        by, same = str(who.get("user_id") or ""), int(d.get("gen") or 0) == self.wire
        if not self.on or not by:
            return
        if act == "add":
            v = clean(d.get("video"))
            if v and not self._why_not(v["id"], by):
                self._put(v, by, who)
        elif act == "drop":
            i = next((i for i in self.items if i["n"] == d.get("n")), None)
            if i and str(i["by"]) == by:
                self._out(i["n"])
        elif not same:
            return                                          # 그 사이 바뀐 영상에 대한 부탁
        elif act == "skip":
            if self.at is not None and self.free or self.video and str(self.video.get("by") or "") == by:
                self._next()
        elif act == "hold" and self.free:
            self._spawn(self.hold())
        elif act in ("play", "pause") and self.free and self.at is None:
            if self.begun and self.playing != (act == "play"):
                self._spawn(self.play(act == "play"))
        elif act == "seek" and self.free:
            self._spawn(self.seek(float(d.get("ms") or 0)))

    def _got_video(self, d: dict) -> None:
        gen, v = int(d.get("gen") or 0), clean(d.get("video"))
        if gen <= self.wire and self.on:                    # 끊겼다 붙었을 때 온 같은 영상
            return
        self.wire = self.party.gen = gen
        self.party.no_song()
        if not v:                                           # 만든 사람이 다음 것을 고르는 중
            self.leave(tell=False)
            self.party.note = "만든 사람이 다음에 볼 것을 고르는 중이에요."
            return self.party.changed()
        self.party.note = ""
        self._begin({**v, "by": (d["video"].get("who") or {}).get("user_id"), "who": d["video"].get("who") or {}})
        self._spawn(self.core._cache_people([self.video["who"]]))
        self.party.changed()

    def _got_sync(self, d: dict) -> None:
        self._sync, was = d, (self.playing, self.begun)
        self.playing, self.out_ms = d.get("playing") is True, max(0.0, float(d.get("out_ms") or 0))
        self.begun = self.begun or self.playing or self.out_ms > 0
        end = self.video["ms"] if self.video else 0
        self.over = not self.playing and bool(end) and self.out_ms >= end
        if self.playing:
            self.over = False
        if was == (self.playing, self.begun) and self.playing and abs(self.pos() - self._was_pos()) < 200:
            return
        self._mark = (time.monotonic(), self.pos())
        self.jump += 1
        self.changed()

    _mark = (0.0, -1e9)

    def _was_pos(self) -> float:
        at, ms = self._mark
        return ms + (time.monotonic() - at) * 1000

    def _got_next(self, d: dict) -> None:
        items = []
        for i in d["items"][:LIST_MAX]:
            v = clean(i)
            if v and isinstance(i.get("n"), int):
                items.append({**v, "n": i["n"], "who": i.get("who") or {}, "by": (i.get("who") or {}).get("user_id"), "bad": str(i.get("bad") or "")[:60]})
        self.items, self.free = items, d.get("free") is not False
        self.at = self.party.clock.to_local(float(d["at"])) if d.get("at") is not None else None
        self._spawn(self.core._cache_people([i["who"] for i in items if i["who"]]))
        self.changed()

    # ---------------------------------------------------------------- 반응
    async def react(self, e: int, n: int = 1) -> dict:
        if not self.on or not self.party.role or type(e) is not int or not 0 <= e < REACTS:
            return {"ok": False}
        return {"ok": await self.party._send("react", e=e, n=max(1, min(9, int(n))))}
