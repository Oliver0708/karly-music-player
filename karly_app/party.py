"""고른 사람하고만 같이 듣기: 디스코드 통화방에는 안 나가고, 초대를 받은 사람의 앱에서만 같이 나옴.

만든 사람(host)의 앱은 평소처럼 혼자 듣기로 재생하고, '무슨 곡을, 어디서부터, 칼리 시계로 몇 시에'만 알립니다.
받는 사람(guest)의 앱은 같은 링크를 직접 열어 그 시각에 맞춰 틉니다. 링크로 못 여는 곡(내 PC 파일)은 만든 사람 앱이
소리를 Opus로 바꿔 칼리를 거쳐 보내고, 받는 앱은 그것을 같은 방법으로 맞춰 틉니다.
시각은 저마다 칼리에게 물어 맞추고(clock), 조금 어긋나면 표 안 나게 1%쯤 당기거나 늘려서, 많이 어긋나면 다시 맞춰 틂.
받는 사람의 대기열은 건드리지 않고 따로 된 플레이어(out)를 씀. 끝나면 듣던 곡으로 돌아옵니다.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import struct
import threading
import time
from collections import deque
from typing import Optional

from . import media
from .encoder import opus_frames
from .media import Track
from .net import link_in
from .ogg import OggOpusWriter
from .player import LocalPlayer, Voice
from .timeline import Timeline, pack_speed, unpack_speed
from .titles import joined
from .air import DELAY_MS

log = logging.getLogger("karly.party")
REACTS = 8                      # 반응의 가짓수: 0부터 넷까지는 영상에서도, 다섯부터(박수, 반함, 불)는 노래방에서만
SING_GAP_S = 0.8                # 노래방 화면에 보일 것은 아무리 빨리 바꿔도 이만큼에 한 번만
SING_LINES, SING_BYTES = 200, 40_000                        # 한 번에 보내는 가사 줄 수와 크기
SITES = ("youtube.com", "youtu.be", "soundcloud.com")       # 받는 앱이 직접 여는 링크(칼리 접속구와 같은 목록)
HEADER = struct.Struct(">II")                               # 곡 번호, 조각 순번
FRAME_MS = 20
BITRATE_K = 256
LEAD_S = 0.8                    # 내 쪽이 준비된 뒤 이만큼 있다가 다 같이 시작(알림이 가고 상대도 준비할 시간)
AHEAD_MS = 2500                 # 소리는 이만큼 앞서 보냄
JOIN_S = 1.0                    # 도중에 들어온 사람의 앱이 곡을 여는 데 걸릴 시간(더 걸리면 그만큼 건너뛰고 시작)
NEXT_S = 2.5                    # 다음에 나올 곡이 이만큼 그대로면 상대에게 알림
LIST_GAP_S = 1.5                # 대기열은 아무리 빨리 바꿔도 이만큼에 한 번만 알림(늘 마지막 모습으로)
LIST_MAX, LIST_BYTES = 100, 30_000                          # 한 번에 알리는 곡 수와 크기. 칼리는 64KB가 넘는 말을 받으면 연결을 끊음. 나머지는 몇 곡인지만
BLINK_S = 5.0                                                # 명단에서 사라졌다가 이 안에 돌아오면 나갔다고 안 함
SMALL_MS, BIG_MS = 60, 700      # 이보다 어긋나면 조금씩 맞춤, 다시 맞춰 틂
REOPEN_S = 45.0                 # 다시 연 곡이 이 안에 또 끊기면 그 곡은 그만둠
CANT_OPEN = "이 곡은 내 앱에서 열 수 없어요. 다음 곡부터 다시 같이 들어요."
AGAIN_S = 8.0                   # 다시 맞춰 트는 건 이만큼에 한 번
PACED = {"song", "video", "sync", "next", "state", "list", "sing"}      # 마지막 모습만 전해지면 되는 말
FREE = {"list", "sing"}         # 칼리가 따로 세는 것(스스로 천천히 보냄). 앞의 말이 밀려 있을 때만 그 뒤에 섬
PACE_S, PACE_FREE, PACE_MAX, PACE_GAP_S = 11.0, 36, 54, 0.45      # 이 시간에 이만큼까지는 바로, 그 뒤로는 이 간격으로, 아무리 많아도 이만큼
STOP_S = 1.5                    # 내 소리가 이만큼 멈춰 있으면 상대도 멈춤(곡과 곡 사이는 빼고)
OFFLINE_S = 60                  # 칼리와 이만큼 끊겨 있으면 끝난 것으로 봄
SILENCE = b"\xf8\xff\xfe"
NOT_INVITED = {"off": "지금 앱이 꺼져 있어요", "busy": "지금은 초대를 받을 수 없어요", "again": "조금 뒤에 다시 부를 수 있어요",
               "old": "새 버전이 있어야 같이 볼 수 있어요", "rate": "너무 많이 불렀어요. 1분 뒤에 다시 해 주세요", "gone": "요청이 이미 끝났어요", "full": "8명까지 같이 들을 수 있어요", "already": "이미 불렀어요"}
NOT_ASKED = {"off": "지금은 입장 요청을 받지 않아요.", "again": "조금 뒤에 다시 요청할 수 있어요.", "rate": "너무 많이 요청했어요. 1분 뒤에 다시 해 주세요.",
             "full": "자리가 다 찼어요. 8명까지 같이 들을 수 있어요.", "many": "요청이 많이 쌓여 있어요. 조금 뒤에 다시 해 주세요.", "in": "이미 같이 듣는 중이에요.",
             "offline": "칼리에 연결되어 있지 않아요.", "timeout": "칼리가 대답하지 않아요."}
ASK_ENDED = {"declined": "{name}님이 입장 요청을 받지 않았어요.", "timeout": "{name}님이 대답하지 않아요.", "ended": "{name}님이 같이 듣기를 끝냈어요.", "off": "{name}님이 이제 입장 요청을 받지 않아요.",
             "full": "{name}님과 같이 듣는 자리가 다 찼어요.", "left_server": "{name}님과 같은 서버에 있지 않아서 요청이 취소됐어요."}
ENDED = {"host_left": "{host}님이 같이 듣기를 끝냈어요.", "host_lost": "{host}님과 연결이 끊겨서 같이 듣기가 끝났어요.",
         "removed": "{host}님이 같이 듣기에서 뺐어요.", "left_server": "같은 서버에 있지 않아서 같이 듣기가 끝났어요.",
         "empty": "같이 듣는 사람이 없어서 끝났어요.", "gone": "칼리와 다시 이어졌지만 같이 듣기는 끝나 있었어요."}


def link_of(t: Track) -> str:
    """받는 앱이 직접 열 수 있는 링크. 아니면 빈 글(내 앱이 소리를 보냄)."""
    return link_in(t.page_url, SITES) if t.kind == "web" and len(t.page_url) <= 1000 else ""


class Feed:
    """받은 Opus 조각을 순서대로 ffmpeg에 넣어 줌. 빠진 조각은 무음으로 채워 시각이 안 밀리게."""
    INPUT = ["-probesize", "4096", "-analyzeduration", "0", "-f", "ogg", "-i", "pipe:0"]
    KEEP = 1500                                              # 30초. 이만큼 쌓였으면 소리가 안 나가고 있는 것

    def __init__(self) -> None:
        self.first: Optional[int] = None
        self._next = 0
        self._q: deque = deque(maxlen=self.KEEP)
        self._more = threading.Condition()

    def push(self, seq: int, opus: bytes) -> None:
        with self._more:
            if self.first is None:
                self.first = self._next = seq
            if seq < self._next:
                return
            for _ in range(min(seq - self._next, self.KEEP)):
                self._q.append(SILENCE)
            self._q.append(opus)
            self._next = seq + 1
            self._more.notify()

    def pump(self, pipe, live) -> None:                      # 작업 스레드
        w = OggOpusWriter()
        try:
            pipe.write(w.head())
            while live():
                with self._more:
                    if not self._q:
                        self._more.wait(0.2)
                    got = [self._q.popleft() for _ in range(len(self._q))]
                if got:
                    pipe.write(b"".join(w.packet(p) for p in got))
                    pipe.flush()
        except (OSError, ValueError):
            pass
        finally:
            try:
                pipe.close()
            except (OSError, ValueError):
                pass


class Clock:
    """칼리 시계와 내 시계의 차이. 가장 빨리 다녀온 대답이 가장 정확함."""

    def __init__(self) -> None:
        self._got: deque = deque(maxlen=12)

    def take(self, sent_ms: float, gate_ms: float) -> None:
        now = time.monotonic() * 1000
        if 0 <= now - sent_ms < 5000:
            self._got.append((now - sent_ms, gate_ms - (sent_ms + now) / 2))

    def reset(self) -> None:
        self._got.clear()

    @property
    def ready(self) -> bool:
        return bool(self._got)

    @property
    def off_ms(self) -> float:
        return min(self._got)[1] if self._got else 0.0

    def to_gate(self, local_s: float) -> float:
        return local_s * 1000 + self.off_ms

    def to_local(self, gate_ms: float) -> float:
        return (gate_ms - self.off_ms) / 1000


def middle(xs) -> float:
    xs = sorted(xs)
    return xs[len(xs) // 2]


class Party:
    def __init__(self, core):
        self.core = core
        self.clock = Clock()
        self.role: Optional[str] = None                      # host | guest
        self.id = self.key = ""
        self.host: dict = {}
        self.members: list[dict] = []
        self._inside: Optional[dict] = None                  # 지금 안에 있는 사람(user_id -> 이름). None: 다음에 오는 명단이 처음이라 아무 말도 안 함
        self._leaving: dict[str, asyncio.TimerHandle] = {}   # 명단에서 막 사라진 사람. 금방 돌아오면 없던 일
        self.invites: dict[str, dict] = {}                   # 내가 받은 초대
        self.asks: dict[str, dict] = {}                      # 들어오고 싶다는 사람(user_id -> 얼굴). alone: 혼자 듣는 나와 같이 듣고 싶다는 사람
        self.asked: dict[str, str] = {}                      # 내가 넣어 둔 입장 요청(만든 사람 user_id -> 이름)
        self.note = ""
        self.gen = 0
        self._online = False
        self._lost_at = 0.0
        self._waits: dict[str, asyncio.Future] = {}
        self._starting, self._early = "", []                 # 막 시작돼서 내가 아직 만든 사람이 되기 전에 온 말들
        self._told: deque = deque()                          # 칼리에 알린 때들
        self._held: dict[str, tuple] = {}                    # 보낼 차례를 기다리는 말: 종류 -> (말, 다 보냈는지)
        self._pacer: Optional[asyncio.Task] = None
        self._tasks: set[asyncio.Task] = set()
        self._beat: Optional[asyncio.Task] = None
        self._loop_task: Optional[asyncio.Task] = None
        core.gate.on_bytes = self.on_bytes
        self._reset_host()
        self._reset_guest()

    # ---------------------------------------------------------------- 상태
    def _reset_host(self) -> None:
        self._voice: Optional[Voice] = None                  # 상대에게 알린 곡
        self._none_at: Optional[float] = None
        self._sent: Optional[tuple] = None                   # 마지막으로 알린 (재생 중, t0나 자리)
        self._sent_at = 0.0
        self._bases: deque = deque(maxlen=9)
        self._stale = False                                  # 끊긴 사이 알리지 못한 것이 있음
        self._warmed: Optional[Track] = None
        self._next: tuple = (None, 0.0, True)                # 다음에 나올 곡, 그렇게 된 때, 알렸는지
        self._sound: Optional[asyncio.Task] = None
        self._listed: Optional[dict] = None                  # 마지막으로 알린 대기열
        self._list_new, self._list_at = True, 0.0            # 그 뒤로 바뀌었을 수 있음, 마지막으로 알린 때
        self._sung: Optional[dict] = None                    # 마지막으로 알린 노래방 화면(가사와 맞춘 값)
        self.sing_new, self._sing_at = True, 0.0             # 그 뒤로 바뀌었을 수 있음, 마지막으로 알린 때

    def _reset_guest(self) -> None:
        self.out: Optional[LocalPlayer] = getattr(self, "out", None)
        self.song: Optional[Track] = None
        self._line: tuple = (0, 1.0, [])                     # 시작 자리, 배속, 건너뛸 구간
        self._sync: Optional[dict] = None
        self._full = False
        self._ready = False
        self._me_paused = False
        self._warm: dict[str, Track] = {}                    # 만든 사람이 알려 준 다음 곡
        self.theirs: Optional[dict] = None                   # 만든 사람의 대기열. 없음: 만든 사람의 앱이나 칼리가 옛것이라 다음 곡 하나만 앎
        self.sing: Optional[dict] = None                     # 만든 사람이 노래방에서 부르는 중: 보여 줄 가사와 맞춘 값
        self._wait = ""                                      # 마지막으로 화면에 알린 wait
        self._opening: Optional[asyncio.Task] = None
        self._diffs: deque = deque(maxlen=5)
        self._recued = 0.0
        self._reopened: tuple = (0, 0.0)                     # 끊겨서 다시 연 곡(gen)과 그때
        self._own: Optional[tuple] = None                    # 듣던 내 곡 (곡, 자리, 재생 중이었는지)

    @property
    def hosting(self) -> bool:
        return self.role == "host"

    @property
    def guest(self) -> bool:
        return self.role == "guest"

    @property
    def supported(self) -> bool:
        return "party" in self.core.features

    @property
    def wait(self) -> str:
        """받는 사람에게 소리가 안 나는 까닭: me(나만 멈춤) | host(만든 사람이 멈춤) | open(곡을 여는 중) | join(지금 자리로 맞추는 중) |
        over(다 나왔고 다음 곡을 기다림) | cant(못 엶). 소리가 나면 빈 글."""
        t, s = self.song, self._sync
        if not self.guest or not t or self.core.video.on:
            return ""
        if self._me_paused:
            return "me"
        if self._full or self.note == CANT_OPEN:
            return "cant"
        if s and not s.get("playing"):
            return "host"
        v = self.out.voice
        if v and v.stamp and not self.out.paused:
            return ""
        if not self._ready and t.kind == "web":
            return "open"
        base, (start, speed, skips) = self._base_local(), self._line
        if base is not None and t.duration_ms and (time.monotonic() - base) * 1000 > Timeline(start, speed, skips).length(t.duration_ms) - JOIN_S * 1000:
            return "over"
        return "join"

    @property
    def next(self) -> Optional[Track]:
        """만든 사람이 다음에 틀 곡. 지금 곡과 같은 링크면 '없음'이라는 뜻(tell_next)."""
        t = next(iter(self._warm.values()), None)
        return t if self.guest and t and not (self.song and self.song.page_url == t.page_url) else None

    def public(self) -> dict:
        song = None
        if self.guest and self.song:
            song = self.song.public()
        nxt = self.next
        return {"role": self.role, "id": self.id, "host": self._face(self.host) if self.host else {}, "song": song, "note": self.note,
                "members": [self._face(m) for m in self.members], "me_paused": self._me_paused, "wait": self.wait, "next": nxt.public() if nxt else None, "list": self.theirs, "sing": {k: v for k, v in self.sing.items() if k not in ("lines", "plain")} if self.guest and self.sing else None, "online": self._online,
                "invites": [{**i, "from": self._face(i["from"])} for i in self.invites.values()], "supported": self.supported,
                "asks": [self._face(p) for p in self.asks.values()], "asked": list(self.asked),
                "wish": self.core.wishes.can, "wishes": self.core.wishes.public()}

    def _face(self, p: dict) -> dict:
        return self.core._decorate_person(p)

    def changed(self) -> None:
        self._wait = self.wait
        self.core.wishes.look()
        self.core.emit("party", self.public())
        self.core.showing.tick()                             # 같이 듣기에 들어가면 내 곡은 바로 안 보이게

    def _spawn(self, coro) -> asyncio.Task:
        t = asyncio.ensure_future(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return t

    async def _send(self, kind: str, **d) -> bool:
        d = {"type": f"party_{kind}", "party_id": self.id, **d}
        if kind in PACED and self.role and (self._held or kind not in FREE and self._many() >= PACE_FREE):
            return await self._hold(kind, d)
        if kind in PACED and kind not in FREE:
            self._told.append(time.monotonic())
        return await self.core.gate.send(d)

    # ---- 칼리는 10초에 60번까지만 받고 넘친 것은 버림. 버튼을 마구 누르면 마지막에 누른 것이 버려져서 친구들이 옛 곡에 남으므로,
    # 많이 보냈으면 모아 두고 종류마다 가장 새것만 천천히 보냄
    def _many(self) -> int:
        while self._told and time.monotonic() - self._told[0] > PACE_S:
            self._told.popleft()
        return len(self._told)

    async def _hold(self, kind: str, d: dict) -> bool:
        """보낼 차례를 기다림. 그 사이 더 새것이 오면 이것은 안 보내고 끝남(보낸 셈)."""
        mine, held = asyncio.get_running_loop().create_future(), self._held
        first = kind in ("song", "video")                    # 곡이 바뀌면 앞 곡의 자리와 가사는 쓸모없고, 새 곡이 먼저 가야 함
        for k in ("song", "video", "sync", "sing", "state") if first else (kind,):
            if k in held:
                old = held.pop(k)[1]
                old.done() or old.set_result(True)
        self._held = {kind: (d, mine), **held} if first else {**held, kind: (d, mine)}
        if self._pacer is None or self._pacer.done():
            self._pacer = self._spawn(self._pace())
        return await mine

    async def _pace(self) -> None:
        while self._held:
            if self._many() >= PACE_MAX:
                await asyncio.sleep(0.1)
                continue
            kind = next(iter(self._held))
            d, fut = self._held.pop(kind)
            ok = self.role is not None and d["party_id"] == self.id and self._online
            if ok:
                if kind not in FREE:
                    self._told.append(time.monotonic())
                ok = await self.core.gate.send(d)
            fut.done() or fut.set_result(ok)
            if not ok:                                       # 끊겼거나 끝남: 돌아오면 어차피 다시 알림
                return self._let_go()
            await asyncio.sleep(PACE_GAP_S)

    def _let_go(self) -> None:
        held, self._held = self._held, {}
        for _, fut in held.values():
            fut.done() or fut.set_result(False)

    @property
    def singing(self) -> bool:
        """이 듣기에서 노래방을 부르는 중(내가 부르거나 듣거나)."""
        return self.core.sing.airing if self.hosting else self.guest and self.sing is not None

    async def react(self, e: int, n: int = 1) -> dict:
        if not (self.core.video.on and self.role or self.singing) or type(e) is not int or not 0 <= e < (5 if self.core.video.on else REACTS):
            return {"ok": False}
        return {"ok": await self._send("react", e=e, n=max(1, min(9, int(n))))}

    # ---------------------------------------------------------------- 연결
    def online(self) -> None:
        """칼리와 이어짐(로그인까지). 듣던 중이었으면 이어서."""
        self._online = self.supported
        self._told.clear()
        self.clock.reset()
        self.invites.clear()                                 # 살아 있는 초대와 나에게 온 요청은 칼리가 다시 보내 줌
        self.asks.clear()
        self.asked.clear()                                   # 내가 넣은 요청은 끊기면 없어짐
        if self._beat is None or self._beat.done():
            self._beat = self._spawn(self._beats())
        if self.role and self.supported:
            self._spawn(self._send("resume", key=self.key))
        elif self.role:
            self._finish("gone")
        self.changed()

    def offline(self) -> None:
        if self._online:
            self._online, self._lost_at = False, time.monotonic()
            self._let_go()
            self.invites.clear()
            self.asks.clear()
            self.asked.clear()
            self.changed()
        for f in self._waits.values():
            if not f.done():
                f.set_result({"type": "party_denied", "reason": "offline"})

    async def _beats(self) -> None:
        """시계를 물어봄. 칼리는 이걸로 앱이 켜져 있는지도 앎."""
        n = 0
        while True:
            if self._online:
                await self.core.gate.send({"type": "clock", "t": time.monotonic() * 1000})
                n += 1
            else:
                n = 0
                if self.role and self._lost_at and time.monotonic() - self._lost_at > OFFLINE_S:
                    self._finish("host_lost" if self.guest else "gone")
            await asyncio.sleep(0.15 if n < 6 else 3.0 if self.role else 10.0)

    async def shutdown(self) -> None:
        if self.role:
            await self._send("leave")
        self.role = None
        for t in list(self._tasks):
            t.cancel()
        if self.out:
            await asyncio.to_thread(self.out.quit)

    # ---------------------------------------------------------------- 칼리가 보낸 말
    def on_msg(self, d: dict) -> bool:
        kind = d.get("type")
        if kind == "clock":
            self.clock.take(float(d.get("t") or 0), float(d.get("g") or 0))
            return True
        if not isinstance(kind, str) or not (kind == "party" or kind.startswith("party_")):
            return False
        if kind == "party_invite":
            self.invites[d["party_id"]] = {"id": d["party_id"], "from": d.get("from") or {}, "song": str(d.get("song") or "")[:200],
                                           "video": d.get("video") is True, "sing": d.get("sing") is True, "others": int(d.get("others") or 0), "ttl_s": int(d.get("ttl_s") or 60)}
            self._spawn(self.core._cache_people([d.get("from") or {}]))
            self.changed()
        elif kind == "party_invite_gone":
            if self.invites.pop(d.get("party_id"), None):
                if d.get("reason") == "ended":
                    self.core.emit("toast", {"text": "초대한 사람이 같이 듣기를 끝냈어요."})
                self.changed()
        elif kind in ("party_ok", "party_denied", "party_invited"):
            if d.get("resumed"):
                self._back()
                self.core.rooms.sync("party")
            elif kind == "party_ok":
                self._starting, self._early = d["party_id"], []
            fut = self._waits.get("invite" if kind == "party_invited" else "start")
            if fut and not fut.done():
                fut.set_result(d)
        elif kind == "party_in":
            self._entered(d)
            self.core.rooms.sync("party")                    # 끊겼다 돌아온 것이면 그 사이 지워진 글을 맞춤
        elif kind == "party_asked":
            fut = self._waits.get(f"ask{d.get('host')}")
            if fut and not fut.done():
                fut.set_result(d)
        elif kind == "party_ask_end":
            name = self.asked.pop(str(d.get("host")), None)
            if name is not None:
                text = ASK_ENDED.get(str(d.get("reason")), "").format(name=name)
                if text:
                    self.core.emit("toast", {"text": text})
                self.changed()
        elif kind == "party_asking" and not d.get("party_id"):
            if not self.role:
                self._asking({**(d.get("from") or {}), "alone": True})
        elif kind == "party_asking_gone" and not d.get("party_id"):
            if self.asks.get(str(d.get("user_id")), {}).get("alone"):
                self.asks.pop(str(d.get("user_id")))
                self.changed()
        elif not self.role and d.get("party_id") and d["party_id"] == self._starting:
            self._early.append(d)
        elif not self.role or d.get("party_id") != self.id:
            return True                                      # 이미 끝난 것의 늦은 알림
        elif kind == "party":
            self.members, self.host = list(d.get("members") or []), d.get("host") or self.host
            self._spawn(self.core._cache_people(self.members + [self.host]))
            self._came_went()
            if self.hosting:
                self._mind_sound()
            self.changed()
        elif kind == "party_asking" and self.hosting:
            self._asking(d.get("from") or {})
        elif kind == "party_asking_gone":
            p = self.asks.pop(str(d.get("user_id")), None)
            if p:
                if d.get("reason") == "full":
                    self.core.emit("toast", {"text": f"자리가 다 차서 {p.get('name') or '그 사람'}님은 들어오지 못했어요."})
                self.changed()
        elif kind == "party_no":
            name = (d.get("who") or {}).get("name") or "그 사람"
            self.core.emit("toast", {"text": f"{name}님이 초대를 받지 않았어요." if d.get("reason") == "declined" else f"{name}님이 대답하지 않아요."})
        elif kind == "party_end":
            self._finish(str(d.get("reason")))
        elif kind == "party_react":
            who, e = d.get("who") or {}, d.get("e")
            if type(e) is int and 0 <= e < (5 if self.core.video.on else REACTS) and (self.core.video.on or self.singing):
                self.core.emit("react", {"e": e, "n": max(1, min(9, int(d.get("n") or 1))), "name": str(who.get("name") or "")[:40], "id": str(who.get("user_id") or "")})
        elif self.core.video.on_msg(kind, d):
            pass
        elif self.guest:
            if kind == "party_song":
                self._on_song(d)
            elif kind == "party_sync" and int(d.get("gen") or 0) == self.gen:
                self._sync = d
                self._on_sync()
            elif kind == "party_next":
                self._on_next(d.get("song") or {})
            elif kind == "party_list" and self.song:
                self._on_list(d)
            elif kind == "party_sing" and self.sing is not None and int(d.get("gen") or 0) == self.gen:
                self._on_sing(d.get("sing"))
        return True

    def _came_went(self) -> None:
        """앞의 명단과 견주어 들어온 사람과 나간 사람을 채팅에 한 줄로. 끊긴 사람(away)은 칼리가 아직 기다리는 중이라 그대로 안에 있는 것."""
        now = {str(m.get("user_id")): str(m.get("name") or "?") for m in self.members if m.get("state") != "invited" and str(m.get("user_id")) != str(self.core.me.get("user_id"))}
        was, self._inside = self._inside, now
        if was is None:
            return self._forget_leaving()
        for uid, name in now.items():
            if uid in self._leaving:
                self._leaving.pop(uid).cancel()
            elif uid not in was:
                self.core.rooms.line(f"{name}님이 들어왔어요")
        for uid, name in was.items():
            if uid not in now:
                self._leaving[uid] = asyncio.get_running_loop().call_later(BLINK_S, self._left, uid, name)

    def _left(self, uid: str, name: str) -> None:
        if self._leaving.pop(uid, None) and self.role:
            self.core.rooms.line(f"{name}님이 나갔어요")

    def _forget_leaving(self) -> None:
        for t in self._leaving.values():
            t.cancel()
        self._leaving.clear()

    def _asking(self, p: dict) -> None:
        self.asks[str(p.get("user_id"))] = p
        self._spawn(self.core._cache_people([p]))
        self.changed()

    def on_bytes(self, raw: bytes) -> None:
        if not self.guest or len(raw) <= HEADER.size or not self.song:
            return
        gen, seq = HEADER.unpack_from(raw)
        feed = getattr(self.song, "feed", None)
        if gen != self.gen or feed is None:
            return
        fresh = feed.first is None
        feed.push(seq, raw[HEADER.size:])
        if fresh:
            self._ready = True
            self._cue()

    # ---------------------------------------------------------------- 만든 사람: 시작, 부르기, 끝내기
    async def _ask(self, name: str, kind: str, **d) -> dict:
        fut = self._waits[name] = asyncio.get_running_loop().create_future()
        try:
            if not await self._send(kind, **d):
                return {"type": "party_denied", "reason": "offline"}
            return await asyncio.wait_for(fut, 10)
        except asyncio.TimeoutError:
            return {"type": "party_denied", "reason": "timeout"}
        finally:
            self._waits.pop(name, None)

    @staticmethod
    def _why(results: dict) -> str:
        bad = {NOT_INVITED.get(r, "부르지 못했어요") for r in results.values() if r not in ("ok", "joined")}     # joined: 그 사람도 요청해 둬서 바로 들어옴
        return ". ".join(sorted(bad)) + "." if bad else ""

    async def start(self, users: list, asked: bool = False, sing: bool = False) -> dict:
        """asked: 같이 듣고 싶다고 요청한 사람을 받아 줌. 그 사이 거둔 사람을 새로 부르지는 않음. sing: 내 노래방을 들려주려고."""
        if not sing:
            self.core.sing.leave()
        users = [str(u) for u in users or []][:16]
        t, video = self.core.now_track, self.core.video.on and self.core.video.video is not None
        if not self.supported:
            return {"ok": False, "message": "칼리 쪽을 새로 넣으면 쓸 수 있어요."}
        if self.role == "guest":
            return {"ok": False, "message": "다른 사람과 같이 듣는 중이에요. 먼저 나가 주세요."}
        if self.role == "host":
            return await self.invite(users)
        if self.core.together:
            return {"ok": False, "message": "서버에서 재생하는 중이에요. 먼저 서버 재생을 끝내 주세요."}
        if not t:
            return {"ok": False, "message": "먼저 곡을 골라 주세요."}
        if video and "party_video" not in self.core.features:
            return {"ok": False, "message": "칼리 쪽을 새로 넣으면 영상을 같이 볼 수 있어요."}
        if not users:
            return {"ok": False, "message": "같이 볼 사람을 골라 주세요." if video else "같이 들을 사람을 골라 주세요."}
        if "start" in self._waits:
            return {"ok": False, "message": "부르는 중이에요."}
        d = await self._ask("start", "start", users=users, **({"asked": True} if asked else {"title": t.title[:200]}), **({"video": True} if video else {}), **({"sing": True} if sing else {}))
        if d.get("type") != "party_ok":
            why = {"offline": "칼리에 연결되어 있지 않아요.", "timeout": "칼리가 대답하지 않아요.", "already": "이미 같이 듣는 중이에요."}
            return {"ok": False, "message": why.get(d.get("reason")) or self._why(d.get("results") or {}) or "부르지 못했어요."}
        if self.role or self.core.together:                   # 대답을 기다리는 사이 다른 것을 시작함
            await self.core.gate.send({"type": "party_leave", "party_id": d["party_id"]})
            self._starting, self._early = "", []
            return {"ok": False, "message": "그 사이 다른 듣기를 시작해서 그만뒀어요."}
        self._reset_host()
        self.role, self.id, self.key, self.gen, self.note = "host", d["party_id"], d["key"], int(time.time()), ""
        self.host, self.core.player.hold = dict(self.core.me), True
        self._inside = {}                                    # 막 만든 방이라 아직 아무도 없음
        self.core._plan_fade()                               # 겹치기는 쉬게
        self.core.video.begin_party()
        self._loop_task = self._spawn(self._host_loop())
        self.core.rooms.changed()                            # 같이 듣는 사람끼리의 방이 생김
        self.asks = {u: p for u, p in self.asks.items() if not p.get("alone")}       # 남은 요청은 칼리가 이 듣기로 옮겨서 다시 알림
        early, self._starting, self._early = self._early, "", []
        for m in early:
            self.on_msg(m)
        self.changed()
        return {"ok": True, "message": self._why(d.get("results") or {})}

    async def invite(self, users: list) -> dict:
        if not self.hosting:
            return {"ok": False, "message": "같이 듣는 중이 아니에요."}
        t = self.core.now_track
        d = await self._ask("invite", "invite", users=[str(u) for u in users or []][:16], title=t.title[:200] if t else "", **({"video": True} if self.core.video.on else {}), **({"sing": True} if self.core.sing.airing else {}))
        ok = bool({"ok", "joined"} & set((d.get("results") or {}).values()))
        return {"ok": ok, "message": self._why(d.get("results") or {}) or ("" if ok else "부르지 못했어요.")}

    async def kick(self, user_id: str) -> dict:
        return {"ok": self.hosting and await self._send("kick", user_id=str(user_id))}

    async def leave(self) -> dict:
        """만든 사람이면 모두 끝, 받은 사람이면 나만 나감. 내 곡은 그대로."""
        if self.role:
            await self._send("leave")
            self._finish("")
        return {"ok": True}

    def _finish(self, reason: str) -> None:
        role, host = self.role, self.host.get("name") or "만든 사람"
        if not role:
            return
        self._let_go()
        for t in (self._loop_task, self._sound, self._opening):
            if t:
                t.cancel()
        self.role = None
        sang = self.core.sing.party_over() if role == "host" else False
        text = ENDED.get(reason, "").format(host=host)
        if sang and reason:
            text = "듣는 친구가 없어서 이제 혼자 불러요." if reason == "empty" else "들려주기가 끝나서 이제 혼자 불러요."
        if self.core.video.on:
            text = text.replace("같이 듣기", "같이 보기").replace("같이 듣는", "같이 보는")
        self.core.video.party_over(role == "guest")
        if role == "host":
            p = self.core.player
            p.hold = False
            if p.voice and p.voice.holding:
                p.release(p.voice, None)
            self._reset_host()
        else:
            if self.out:
                self.out.stop()
            own = self._own
            self._reset_guest()
            self._spawn(self._go_home(own))
        self.id = self.key = self.note = ""
        self.host, self.members, self._inside = {}, [], None
        self._forget_leaving()
        self.asks.clear()
        self.core.rooms.party_ended()
        if text:
            self.core.emit("toast", {"text": text})
        self.core._want_lyrics()
        self.core._plan_fade()
        self.core._player_changed()
        self.changed()

    # ---------------------------------------------------------------- 만든 사람: 내 재생을 지켜보고 알림
    def _base(self, v: Voice) -> float:
        """이 곡의 소리가 시작된 시각(칼리 시계). 어디까지 들렸는지에서 거꾸로 셈."""
        return self.clock.to_gate(time.monotonic()) - v.heard_ms

    async def _host_loop(self) -> None:
        """곡, 자리, 배속, 멈춤을 어디서 어떻게 바꾸든 여기 하나로 알아챔."""
        while self.hosting:
            try:
                await self._host_step()
            except Exception as e:
                log.warning("party host: %s: %s", type(e).__name__, e)
            await asyncio.sleep(0.05)

    async def _host_step(self) -> None:
        if self.core.video.on:                               # 영상을 보는 동안에는 video.py가 알림. 음악으로 돌아오면 그 곡부터 새로
            self._voice = self._none_at = self._sent = None
            return
        sing, now = self.core.sing, time.monotonic()
        p, late = (sing.out, DELAY_MS) if sing.airing else (self.core.player, 0)      # 노래방은 목소리를 섞을 시간만큼 늦게 들려줌
        v = p.voice
        if sing.waiting and sing.airing and self._sung is None:      # 부른 친구들이 들어오는 동안: 무엇을 부를지만 먼저 보여 줌
            self._voice, self._none_at, self._sent, self.gen = None, None, None, self.gen + 1
            await self._send("song", gen=self.gen, start_ms=0, speed=pack_speed(1.0, True), skips=[], song=self._card(sing.song, ""), sing=True)
            await self._tell_sing()
            return await self._tell_sync(False, 0)
        if sing.airing and self.sing_new and now - self._sing_at > SING_GAP_S and self._voice is not None and self._voice.track is sing.back:
            await self._tell_sing()
        if v is None:
            if self._voice is not None and self._none_at is None:
                self._none_at = now
            if self._none_at and now - self._none_at > STOP_S + late / 1000 and self._sent and self._sent[0]:
                await self._tell_sync(False, self._voice.heard_ms if self._voice else 0)
            return
        self._none_at = None
        if v is not self._voice:
            await self._tell_song(v)
            return
        if self._list_new and now - self._list_at >= LIST_GAP_S:
            await self._tell_list()
        if v.holding:
            if p.paused:
                p.release(v, None)
            elif v.ready:
                when = time.monotonic() + LEAD_S
                p.release(v, when)
                await self._tell_sync(True, self.clock.to_gate(when))
            return
        if p.paused:
            if not self._sent or self._sent[0]:
                await self._tell_sync(False, v.heard_ms)
            return
        if not v.stamp:
            return
        if self._sent and not self._sent[0]:                 # 멈췄다가 다시 재생: 바로 알리고, 조금 뒤 고른 값으로 한 번 더
            self._bases.clear()
            at, frames = v.mark
            await self._tell_sync(True, self.clock.to_gate(at) - frames * 1000 / v.rate + late)
            return
        if now < v.mark[0] + 0.7:                            # 막 나오기 시작했을 때는 스피커가 채워지느라 셈이 흔들림
            return
        self._bases.append(self._base(v) + late)
        if len(self._bases) == self._bases.maxlen:
            t0 = middle(self._bases)
            if not self._sent or abs(t0 - self._sent[1]) > 40 or now - self._sent_at > 5:
                await self._tell_sync(True, t0)

    async def _tell_song(self, v: Voice) -> None:
        self._voice, self._sent = v, None
        self._next, self._warmed = (None, 0.0, True), None   # 새 곡을 알리면 받는 쪽의 다음 곡은 지워짐: 그 전에 알린 곡이어도 다시 알림
        self._bases.clear()
        self._listed, self._list_new = None, True            # 받는 쪽은 나온 곡을 스스로 지우니, 맞는지 한 번 더 알림
        t, self.gen, sing = v.track, self.gen + 1, self.core.sing
        air = sing.airing and v is sing.out.voice
        url = "" if air else link_of(t)
        self._stale = not await self._send("song", gen=self.gen, start_ms=v.line.start_ms, speed=pack_speed(v.line.speed, v.line.keep_pitch),
                                           skips=[list(s) for s in v.line.skips][:50], song={**self._card(sing.song, ""), "duration_ms": t.duration_ms} if air else self._card(t, url),
                                           **({"sing": True} if air else {}))
        self._sung, self.sing_new = None, True
        if air:
            await self._tell_sing()
        self._mind_sound(restart=True)
        self.core.wishes.look()

    @staticmethod
    def _card(t: Track, url: str) -> dict:
        return {"title": t.title[:200], "artist": t.artist[:200], "duration_ms": t.duration_ms, "url": url, "thumb": t.thumb if t.kind == "web" else ""}

    async def _tell_sing(self) -> None:
        """친구의 노래방 화면에 보일 것: 내 화면과 같은 가사, 반주에 맞춘 값, 목소리를 들려주는 중인지."""
        self.sing_new, self._sing_at, new = False, time.monotonic(), self.core.sing.for_friends()
        rows, size = [], 0
        for ms, text in new["lines"][:SING_LINES]:
            size += len(json.dumps(text)) + 14
            if size > SING_BYTES:
                break
            rows.append([int(ms), text[:200]])
        new["lines"], new["plain"] = rows, [] if rows else [x[:200] for x in new["plain"][:SING_LINES]] if len(json.dumps(new["plain"])) < SING_BYTES else []
        if new != self._sung:
            self._sung = new if await self._send("sing", gen=self.gen, sing=new) else None

    async def _tell_sync(self, playing: bool, at: float) -> None:
        self._sent, self._sent_at = (playing, at), time.monotonic()
        ok = await self._send("sync", gen=self.gen, playing=playing, **({"t0": at} if playing else {"out_ms": at}))
        self._stale = self._stale or not ok

    def warm(self, t: Optional[Track]) -> None:
        """곧 틀 곡을 미리 알려서 상대 앱도 같이 찾아 두게."""
        if self.hosting and t and t is not self._warmed and link_of(t):
            self._warmed = t
            self._spawn(self._send("next", song=self._card(t, link_of(t))))

    def tell_next(self, t: Optional[Track]) -> None:
        """1초마다. 다음에 나올 곡이 정해지고 NEXT_S 동안 그대로면 상대에게 보여 줌(대기열을 정리하는 동안 잇달아 보내지 않게).
        다음이 없어졌거나 내 PC 파일이면(이름을 알리지 않음), 지금 곡을 다시 보내 앞서 알린 것을 지움."""
        if self.core.sing.airing:                            # 노래방에서는 다음 곡을 미리 열 것이 없음
            return
        was, at, told = self._next
        if t is not was:
            self._next = (t, time.monotonic(), False)
        elif not told and time.monotonic() - at >= NEXT_S:
            self._next = (t, at, True)
            cur = self._voice.track if self._voice else None
            if t and link_of(t):
                self.warm(t)
            elif self._warmed and self._warmed is not cur and cur and link_of(cur):
                self._warmed = None
                self._spawn(self._send("next", song=self._card(cur, link_of(cur))))

    # ---- 내 대기열: 받는 사람들은 보기만 함
    def queue_moved(self) -> None:
        self._list_new = True

    async def _tell_list(self) -> None:
        """대기열이 바뀌었으면 알림. 다음 곡을 여는 동안에는 기다림(아직 앞 곡이 나오는데 다음 곡이 목록에서 먼저 사라지지 않게)."""
        if "party_list" not in self.core.features or self.core.preparing:
            return
        self._list_new, new = False, self._my_list()
        if new == self._listed:
            return
        self._list_at = time.monotonic()
        if await self._send("list", **new):
            self._listed = new
        else:
            self._list_new = True

    def _my_list(self) -> dict:
        """앞으로 나올 곡들. 내 PC 파일은 이름을 알리지 않고, 이어진 것끼리 몇 곡인지만."""
        o = self.core.order
        up = [o.queue[i] for i in dict.fromkeys(o.upcoming()) if i != o.index]
        rows, size, more = [], 0, 0
        for n, t in enumerate(up):
            if t.kind != "web":
                if rows and "own" in rows[-1]:
                    last = rows[-1]
                    last["own"], last["duration_ms"] = last["own"] + 1, last["duration_ms"] + t.duration_ms if last["duration_ms"] and t.duration_ms else 0
                    continue
                row = {"own": 1, "duration_ms": t.duration_ms}
            else:
                url = link_of(t)
                row = {"title": t.title[:120], "artist": t.artist[:80], "duration_ms": t.duration_ms, "url": url}
                if t.thumb and url and len(t.thumb) <= 500 and not media.video_id(url):     # 유튜브 커버는 링크만으로 앎
                    row["thumb"] = t.thumb
                if t.by_id:
                    row["by"] = t.by_id
            size += len(json.dumps(row)) + 2
            if len(rows) == LIST_MAX or size > LIST_BYTES:
                more = len(up) - n
                break
            rows.append(row)
        return {"songs": rows, "more": more, "repeat": o.repeat}

    def _back(self) -> None:
        """끊겼다가 만든 사람으로 돌아옴. 그 사이 바뀐 것이 있으면 다시 알림."""
        self.core.video.back()
        self._inside = None
        if self._stale:
            self._voice = None
        self._sent = None
        self._bases.clear()
        self._warmed, self._next = None, (None, 0.0, True)
        self._listed, self._list_new = None, True

    # ---- 링크로 못 여는 곡: 내 앱이 소리를 만들어 보냄
    def _mind_sound(self, restart: bool = False) -> None:
        """받는 사람이 있을 때만 소리를 만들어 보냄."""
        v = self._voice
        air = self.core.sing.airing
        want = v is not None and (air or not link_of(v.track)) and any(m.get("state") == "in" for m in self.members)
        if self._sound and (restart or not want):
            self._sound.cancel()
            self._sound = None
        if want and self._sound is None:
            self._sound = self._spawn(self._send_song(v, self.gen) if air else self._send_sound(v, self.gen))

    async def _send_song(self, v: Voice, gen: int) -> None:
        """노래방: 부르는 대로 섞은 소리."""
        try:
            async for seq, opus in self.core.sing.air.frames(v):
                if gen != self.gen:
                    return
                if len(opus) <= 1400:
                    await self.core.gate.send_bytes(HEADER.pack(gen, seq) + opus)
        except Exception as e:
            log.warning("sing sound: %s: %s", type(e).__name__, str(e)[:200])

    async def _send_sound(self, v: Voice, gen: int) -> None:
        first = math.ceil((v.heard_ms + 700) / FRAME_MS) if v.began else 0        # 도중에 시작하면 곧 나올 자리부터
        line = Timeline(v.line.at(first * FRAME_MS), v.line.speed, v.line.skips, v.line.keep_pitch)
        seq = first
        try:
            async for opus in opus_frames(v.track, line, BITRATE_K, None):
                while seq * FRAME_MS > v.heard_ms + AHEAD_MS:
                    await asyncio.sleep(0.04)
                if len(opus) <= 1400 and not await self.core.gate.send_bytes(HEADER.pack(gen, seq) + opus):
                    await asyncio.sleep(0.2)
                seq += 1
        except Exception as e:
            log.warning("party sound: %s: %s", type(e).__name__, str(e)[:200])

    # ---------------------------------------------------------------- 받는 사람: 초대, 들어가기, 돌아오기
    async def answer(self, party_id: str, ok: bool) -> dict:
        if party_id not in self.invites:
            return {"ok": False, "message": "초대가 이미 끝났어요."}
        if ok and self.core.together:
            return {"ok": False, "message": "서버에서 재생하는 중이에요. 먼저 서버 재생을 끝내고 받아 주세요."}
        if ok and self.role:
            return {"ok": False, "message": "이미 같이 듣는 중이에요. 먼저 끝내고 받아 주세요."}
        self.invites.pop(party_id)
        self.changed()
        sent = await self.core.gate.send({"type": "party_answer", "party_id": party_id, "ok": bool(ok)})
        return {"ok": sent, "message": "" if sent else "칼리에 연결되어 있지 않아요."}

    # ---------------------------------------------------------------- 입장 요청: 듣는 중인 사람에게 들어가고 싶다고 함
    async def ask(self, user_id: str) -> dict:
        name = next((p.get("name") for r in self.core.rooms.data.values() for p in r["people"] if str(p.get("user_id")) == user_id), None) or "그 사람"
        if "party_ask" not in self.core.features:
            return {"ok": False, "message": "칼리 쪽을 새로 넣으면 쓸 수 있어요."}
        if self.role:
            return {"ok": False, "message": "이미 같이 듣는 중이에요. 먼저 끝내고 요청해 주세요."}
        if self.core.together:
            return {"ok": False, "message": "서버에서 재생하는 중이에요. 먼저 서버 재생을 끝내 주세요."}
        wait = f"ask{user_id}"
        if user_id in self.asked or wait in self._waits:
            return {"ok": True}
        self.asked[user_id] = name                           # 대답보다 '들어감'이 먼저 올 수도 있어 미리 적어 둠
        r = await self._ask(wait, "ask", host=user_id)
        why = r.get("result") or r.get("reason")
        if why != "ok":
            self.asked.pop(user_id, None)
            if why == "timeout":                             # 늦게 닿았을 수도 있음
                await self._send("unask", host=user_id)
            self.changed()
            return {"ok": False, "message": NOT_ASKED.get(why, "요청하지 못했어요.")}
        self.changed()
        return {"ok": True, "message": "" if self.role else f"{name}님에게 입장을 요청했어요. 받아 주면 듣던 곡은 멈추고 바로 같이 들려요."}

    async def unask(self, user_id: str) -> dict:
        if self.asked.pop(user_id, None) is not None:
            await self._send("unask", host=user_id)
            self.changed()
        return {"ok": True}

    async def let(self, user_id: str, ok: bool) -> dict:
        """들어오고 싶다는 사람을 받아 주거나 거절. 혼자 듣던 중이면 받아 줄 때 같이 듣기를 시작함."""
        if self.asks.get(user_id, {}).get("alone") and not self.role:
            if ok:
                return await self.start([user_id], asked=True)       # 안 되면 까닭을 말하고 카드는 그대로 둠
            self.asks.pop(user_id)
            self.changed()
            sent = await self.core.gate.send({"type": "party_let", "user_id": user_id, "ok": False})
            return {"ok": sent, "message": "" if sent else "칼리에 연결되어 있지 않아요."}
        if not self.hosting or self.asks.pop(user_id, None) is None:
            self.changed()
            return {"ok": False, "message": "요청이 이미 끝났어요."}
        self.changed()
        sent = await self._send("let", user_id=user_id, ok=bool(ok))
        return {"ok": sent, "message": "" if sent else "칼리에 연결되어 있지 않아요."}

    async def unask_all(self) -> None:
        """서버 재생을 시작함: 넣어 둔 요청은 거둠(나중에 받아 줘도 못 들어가므로)."""
        for u in list(self.asked):
            await self.unask(u)

    def _entered(self, d: dict) -> None:
        if self.guest and d.get("party_id") == self.id:       # 끊겼다가 돌아옴: 듣던 것은 그대로 두고 이어서 맞춤
            self.key, self._inside = d.get("key") or self.key, None
            self.changed()
            return
        host = str((d.get("host") or {}).get("user_id"))
        if self.role or self.core.together or d.get("asked") and host not in self.asked:       # asked: 받아 주는 순간 내가 요청을 거둠
            self._spawn(self.core.gate.send({"type": "party_leave", "party_id": d.get("party_id")}))
            return
        self.asked.pop(host, None)
        core, p = self.core, self.core.player
        core.sing.leave()
        busy = p.playing and not p.paused or bool(core.preparing)
        core._prep_gen = getattr(core, "_prep_gen", 0) + 1     # 내 곡을 준비하던 중이었으면 그만둠
        core.preparing = ""
        core._busy("")
        self._reset_guest()
        pos = p.position_ms if p.track is core.current and not p.at_end else 0
        self._own = (core.current, pos, busy)
        p.stop()
        if core.current:
            p.park(core.current, pos)
        if self.out is None:
            self.out = LocalPlayer(lambda t: None, p.volume, lambda text: core.loop.call_soon_threadsafe(self._bad_speaker),
                                   on_broken=lambda t, pos, e, gen, held: core.loop.call_soon_threadsafe(self._bad_sound, t, gen))
        self.out.set_volume(p.volume)
        self.out.level = p.level                              # 소리 크기 맞추기도 내 설정대로
        self.role, self.id, self.key, self.host, self.members, self.gen = "guest", d["party_id"], d.get("key") or "", d.get("host") or {}, [], 0
        self.note, self._inside = "만든 사람이 튼 것을 기다리는 중이에요.", None
        self._loop_task = self._spawn(self._guest_loop())
        core._player_changed()
        core.rooms.changed()
        self.changed()

    async def _go_home(self, own: Optional[tuple]) -> None:
        """듣던 내 곡으로. 듣고 있었으면 이어서 틀고(설정), 멈춰 있었으면 멈춘 채로."""
        core = self.core
        if own and own[0] is not None and core.current is own[0] and own[2] and core.settings.get("resume_after_share") and not core.together:
            await core._play_local(own[0], own[1])

    # ---------------------------------------------------------------- 받는 사람: 곡 열기와 맞춰 틀기
    def _track(self, song: dict) -> Track:
        given = str(song.get("url") or "")
        url = link_in(given, SITES) if len(given) <= 1000 else ""           # 칼리도 거르지만 여기서도 정해 둔 사이트만 엶
        old = self._warm.get(url) or (self.song if self.song and self.song.page_url == url else None) if url else None
        if old:
            return old
        t = Track(title=joined(str(song.get("title") or "제목 없음"))[:200], artist=joined(str(song.get("artist") or ""))[:200],
                  duration_ms=max(0, int(song.get("duration_ms") or 0)), kind="web" if url else "stream", page_url=url, thumb=str(song.get("thumb") or ""))
        if t.kind == "stream":
            t.fmt = "Opus"
        if t.thumb:
            self._spawn(self._cover(t))
        return t

    async def _cover(self, t: Track) -> None:
        for url in media.cover_urls(t.thumb):
            name = await self.core.images.fetch(url)
            if name:
                t.cover = name
                self.changed()
                return

    def _on_next(self, song: dict) -> None:
        t = self._track(song)
        if t.kind == "web" and t.page_url not in self._warm:
            self._warm = {t.page_url: t}
            if t is not self.song:
                self._spawn(self._get_ready(t))
            self.changed()

    def _on_list(self, d: dict) -> None:
        me, rows = str(self.core.me.get("user_id") or ""), []
        for r in [r for r in d.get("songs") or [] if isinstance(r, dict)][:LIST_MAX]:
            ms = max(0, int(r.get("duration_ms") or 0))
            if r.get("own"):
                rows.append({"own": int(r["own"]), "duration_ms": ms})
                continue
            url, who = link_in(str(r.get("url") or ""), SITES), r.get("who") or {}      # 칼리도 거르지만 여기서도
            rows.append({"kind": "web", "title": joined(str(r.get("title") or "제목 없음"))[:200], "artist": joined(str(r.get("artist") or ""))[:200], "duration_ms": ms,
                         "page_url": url, "thumb": str(r.get("thumb") or ""), "by": str(who.get("name") or "")[:60], "mine": bool(me) and str(who.get("user_id") or "") == me})
        new = {"songs": rows, "more": max(0, int(d.get("more") or 0)), "repeat": str(d.get("repeat") or "off")}
        if new != self.theirs:
            self.theirs = new
            self.changed()

    def _drop_played(self, t: Track) -> None:
        """목록 맨 위의 곡이 나오기 시작함: 새 목록이 오기 전에 여기서 먼저 지움."""
        rows = (self.theirs or {}).get("songs")
        if not rows:
            return
        top = rows[0]
        if top.get("own", 0) > 1 and t.kind == "stream":
            rows = [{**top, "own": top["own"] - 1, "duration_ms": max(0, top["duration_ms"] - t.duration_ms)}, *rows[1:]]
        elif "own" in top and t.kind == "stream" or t.kind == "web" and top.get("page_url") == t.page_url:
            rows = rows[1:]
        self.theirs = {**self.theirs, "songs": rows}

    @staticmethod
    async def _get_ready(t: Track) -> bool:
        lock = t.__dict__.setdefault("_lock", asyncio.Lock())     # 미리 찾는 중이면 그 답을 기다림(두 번 묻지 않게)
        async with lock:
            title = (t.title, t.artist, t.duration_ms)
            try:
                await asyncio.to_thread(media.get_ready, t)
                return True
            except Exception as e:
                log.info("party song not opened: %s", type(e).__name__)
                return False
            finally:
                if title[2]:
                    t.title, t.artist, t.duration_ms = title      # 이름과 길이는 만든 사람 것과 같게

    def _on_song(self, d: dict) -> None:
        if int(d.get("gen") or 0) <= self.gen:                # 다시 붙었을 때 온 같은 곡
            return
        if self._opening:
            self._opening.cancel()
        self.gen, self._sync, self._full, self._ready = int(d["gen"]), None, bool(d.get("full")), False
        self.core.video.leave(tell=False)                     # 영상을 보다가 음악으로
        t = self._track(d.get("song") or {})
        self.sing = {**(self.sing or {"voice": True}), "state": "loading", "known": True, "shift": 0, "lines": [], "plain": []} if d.get("sing") else None
        t.skips = [(int(a), int(b)) for a, b in d.get("skips") or []]
        if t.kind == "stream":
            t.feed = Feed()
        speed, self.out.keep_pitch = unpack_speed(float(d.get("speed") or 1))
        self.song, self._line = t, (int(d.get("start_ms") or 0), speed, t.skips)
        self._drop_played(t)
        self._diffs.clear()
        if self.out.voice:
            self.out.stop()
        self.out.park(t, self._line[0])
        self.out.speed = self._line[1]
        self.note = "칼리가 바빠서 이 곡은 소리를 받지 못해요. 다음 곡부터 다시 들려요." if self._full else ""
        if t.kind == "web":
            self._opening = self._spawn(self._open(self.gen, t))
        self.core._want_lyrics()
        self.core._player_changed()
        self.changed()

    def _on_sing(self, d) -> None:
        """노래방 화면에 보일 것. 가사는 부르는 사람의 것을 그대로 씀(앱마다 다른 가사가 나오지 않게)."""
        if not isinstance(d, dict):
            return
        got = lambda k: d[k][:SING_LINES] if isinstance(d.get(k), list) else []
        num = lambda v: int(v) if isinstance(v, (int, float)) and abs(v) < 1e9 else 0
        self.sing = {"state": str(d.get("state") or "none")[:10], "known": d.get("known") is not False, "voice": d.get("voice") is not False, "instrumental": d.get("instrumental") is True,
                     "shift": num(d.get("shift")), "plain": [str(x)[:200] for x in got("plain")],
                     "lines": [[num(x[0]), str(x[1])[:200]] for x in got("lines") if isinstance(x, list) and len(x) == 2 and isinstance(x[0], (int, float))]}
        self.core._want_lyrics()
        self.changed()

    async def _open(self, gen: int, t: Track) -> None:
        self.core._busy("같은 곡을 여는 중…")
        await self._send("state", gen=gen, state="opening")
        ok = await self._get_ready(t)
        if gen != self.gen or not self.guest:
            return
        self.core._busy("")
        self._ready = ok
        self.note = "" if ok else CANT_OPEN
        await self._send("state", gen=gen, state="paused" if ok and self._me_paused else "ready" if ok else "cant")
        self.changed()
        if ok:
            self._cue()

    def no_song(self) -> None:
        """영상으로 바뀜: 받던 곡은 그만."""
        if self._opening:
            self._opening.cancel()
        self.out.stop()
        own, me = self._own, self._me_paused
        self._reset_guest()
        self._own, self._me_paused = own, False
        self.core._busy("")

    def _base_local(self) -> Optional[float]:
        """만든 사람의 소리가 시작된 시각(내 시계, 초). 멈춰 있으면 없음."""
        s = self._sync
        return self.clock.to_local(float(s.get("t0") or 0)) if s and s.get("playing") else None

    def _cue(self) -> None:
        """지금 시각에 맞는 자리에서 틀기 시작함(시작 시각을 아직 모르면 처음 자리를 풀어 놓고 기다림)."""
        t = self.song
        if not self.guest or not t or not self._ready or self._me_paused or self._full:
            return
        start, speed, skips = self._line
        base, now, feed = self._base_local(), time.monotonic(), getattr(t, "feed", None)
        if self._sync and base is None and not feed:
            return                                           # 만든 사람이 멈춰 둠: 다시 재생하면 틂
        if feed:
            origin = (feed.first or 0) * FRAME_MS
        else:
            origin = 0.0 if base is None or now < base else (now - base + JOIN_S) * 1000
            if base is not None and t.duration_ms and origin > Timeline(start, speed, skips).length(t.duration_ms):
                return                                       # 이미 다 나온 곡
        self._diffs.clear()
        self.out.speed = speed
        self.out.cue(t, Timeline(start, speed, skips).at(origin), origin, None if base is None else base + origin / 1000)
        self.core._player_changed()

    def _on_sync(self) -> None:
        if not self.song or self._me_paused:
            return
        v, base = self.out.voice, self._base_local()
        if base is None:
            if v and not v.holding:
                self.out.pause()
            elif v and not getattr(self.song, "feed", None):
                self.out.stop()                              # 풀어 놓고 기다리던 것: 다시 재생할 때 그 자리에서
        elif v is None:
            self._cue()
        elif v.holding:
            if getattr(self.song, "feed", None) or time.monotonic() < base + v.origin_ms / 1000 + 2:
                self.out.release(v, base + v.origin_ms / 1000)
            else:
                self._cue()
        elif self.out.paused:
            self._diffs.clear()
            self.out.resume(base + v.origin_ms / 1000)
        self.core._player_changed()

    async def _guest_loop(self) -> None:
        while self.guest:
            await asyncio.sleep(0.4)
            try:
                self.core.video.on or self._keep_step()
                if self.wait != self._wait:                  # 맞추던 소리가 나기 시작함, 곡이 다 나옴: 화면에도
                    self.core._player_changed()
                    self.changed()
            except Exception as e:
                log.warning("party guest: %s: %s", type(e).__name__, e)

    def _keep_step(self) -> None:
        """얼마나 어긋났는지 보고 맞춤. 다섯 번 잰 것의 가운데 값만 믿음."""
        v, base, now = self.out.voice, self._base_local(), time.monotonic()
        if not v or base is None or not v.stamp or self.out.paused or v.nudge or now < v.mark[0] + 0.7:
            return
        self._diffs.append(v.origin_ms + v.heard_ms - (now - base) * 1000)        # +면 내가 앞섬
        if len(self._diffs) < self._diffs.maxlen:
            return
        d = middle(self._diffs)
        if abs(d) >= BIG_MS:
            if now - self._recued > AGAIN_S:
                self._recued = now
                log.info("party: %d ms off, starting again", d)
                self._again()
        elif abs(d) >= SMALL_MS:
            v.nudge = int(-d * v.rate / 1000)
            self._diffs.clear()

    def _again(self) -> None:
        if getattr(self.song, "feed", None):                 # 소리를 받는 곡: 새로 오는 조각부터
            self.out.stop()
            self.song.feed, self._ready = Feed(), False
        else:
            self._cue()

    def _bad_speaker(self) -> None:
        """소리를 내다가 멈춤(스피커를 뽑음 등): 지금 자리부터 다시."""
        if self.guest and self.song and self._ready and not self._me_paused and time.monotonic() - self._recued > AGAIN_S:
            self._recued = time.monotonic()
            self._again()

    def _bad_sound(self, t: Track, gen: int) -> None:
        """링크 곡이 안 열리거나 끊김(음원 주소가 막힘 등): 주소를 새로 찾아 한 번 더. 그래도 안 되면 이 곡은 쉼."""
        if not self.guest or t is not self.song or gen != self.out.gen or self._me_paused:
            return
        old, at = self._reopened
        self._ready = False
        if old == self.gen and time.monotonic() - at < REOPEN_S:
            self.note = CANT_OPEN
            self._spawn(self._send("state", gen=self.gen, state="cant"))
            self.changed()
            return
        self._reopened = (self.gen, time.monotonic())
        media.forget_address(t)
        self._opening = self._spawn(self._open(self.gen, t))

    def toggle(self) -> None:
        """받는 사람의 재생 버튼: 나만 잠깐 멈추고, 다시 누르면 지금 자리에 맞춰 들어감."""
        self._me_paused = not self._me_paused
        if self._me_paused:
            self.out.stop()
        elif getattr(self.song, "feed", None):
            self._again()
        elif self.note == CANT_OPEN and self.song:           # 못 열었던 곡: 다시 누르면 한 번 더 엶
            self.note = ""
            self._opening = self._spawn(self._open(self.gen, self.song))
        else:
            self._cue()
        self._spawn(self._send("state", gen=self.gen, state="paused" if self._me_paused else "ready"))
        self.core._player_changed()
        self.changed()
