"""노래방(베타): 혼자 부르기. 반주를 틀고, 마이크 소리에 울림을 넣어 내 귀에만 들려줌.

반주는 노래방 버전(유튜브에서 찾은 것)이나 원곡에서 목소리를 줄인 것이고, 앱의 재생과 떨어진 플레이어(out)로 나감. 듣던 곡과 대기열은 그대로 쉬고 있다가 끝나면 이어짐.
목소리는 따로 뗀 프로그램(voice.py)이 맡음. 그 프로그램은 노래방을 여는 동안에만 있고, 마이크는 부르는 동안(phase가 on)에만 열림. 목소리는 저장하지 않음.
친구에게 들려주기: 처음에는 늘 꺼져 있고, 켜고 고른 친구에게만 반주와 섞어 보냄(air.py가 섞고 party.py가 보냄). 끄면 목소리가 voice.py 밖으로 안 나옴. 노래방을 끝내면 꺼짐.
통화방에서 재생하거나, 남의 방에서 같이 듣거나, 영상을 보는 동안에는 못 함. 그런 것을 시작하면 먼저 끝내고 마이크를 닫음(core가 end를 부름).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from . import media, search, speaker
from .air import DELAY_MS, Air
from .media import Track
from .player import LocalPlayer
from .timeline import key_filters, less_voice
from .titles import guesses, key

log = logging.getLogger("karly.sing")
KEY_MAX = 6                         # 키: 반음 여섯 개까지
KEY_WAIT_S = 0.35                   # 잇달아 누르는 동안은 기다렸다가 한 번에(반주를 그 자리에서 다시 여는 일이라)
FIND_S = 9.0                        # 노래방 버전 찾기
NEXT_FIND_S = 2.5                   # 다음 곡으로 넘어갈 때 그 답을 기다리는 만큼. 늦으면 목소리 줄이기로
HELLO_S = 12.0
WAIT_FRIENDS_S = 70                 # 부른 친구를 기다리는 가장 긴 시간(초대는 1분 뒤에 사라짐)
LATE_MS = 80                        # 이보다 늦게 들리면 에코만 듣는 게 편함
SETS = {"mic": 72, "echo": 48, "room": "noraebang", "dry": True, "guard": True}
ROOMS, KINDS = ("short", "noraebang", "hall"), ("head", "bt", "speaker")
VERSION = re.compile(r"노래방|karaoke|カラオケ|\binst(?:rumental)?\b|반주|\bmr\b|off ?vocal", re.I)
NOT_ONE = re.compile(r"\bcover|커버|불러|부르기|\blive\b|라이브|가이드|guide|reaction|리액션|모음|medley|메들리|1시간|1 hour|drum|드럼|piano|피아노|guitar|기타|bass|베이스|멜로디언|오르골|강좌|tutorial|순위|top ?\d|연속", re.I)
MAKERS = re.compile(r"\btj\b|tj ?media|티제이|금영|\bky\b|ky ?karaoke|질러|musisis|노래방|karaoke", re.I)
SETTINGS_URL = {"win32": "ms-settings:privacy-microphone", "darwin": "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone"}
WHY = {
    "nomic": "마이크를 못 찾았어요. 마이크를 꽂고 다시 골라 주세요.",
    "blocked": {"win32": "윈도우가 마이크를 막아 두었어요. 설정에서 '데스크톱 앱이 마이크에 액세스하도록 허용'을 켜 주세요.",
                "darwin": "Mac이 마이크를 막아 두었어요. 시스템 설정의 마이크 목록에서 마루를 켜 주세요. 이미 켜져 있으면 껐다가 다시 켜 주세요."},
    "failed": "소리 장치를 못 열었어요. 다른 마이크나 듣는 곳을 골라 주세요.",
    "lost": "마이크나 듣는 곳이 빠져서 멈췄어요. 다시 꽂고 시작해 주세요.",
    "gone": "노래방 소리를 맡은 부분이 멈췄어요. 다시 시작해 주세요.",
}


def norm(name: str) -> str:
    return re.sub(r"\s", "", str(name)).casefold()


def same_name(a: str, b: str) -> bool:
    """같은 장치인지: 윈도우의 옛 창구는 이름을 31자에서 자르고, 괄호 앞을 띄우는 것도 다름."""
    a, b = norm(a), norm(b)
    return bool(a and b) and (a == b or min(len(a), len(b)) >= 20 and (a.startswith(b) or b.startswith(a)))


def pick_version(rows: list[dict], t: Track) -> Optional[dict]:
    """유튜브 검색에서 이 곡의 노래방 버전 하나. 제목이 맞고, 길이가 비슷하고, 노래방이나 반주라는 말이 있어야 함. 없으면 None."""
    names = [(key(a), key(n)) for a, n in guesses(t.title, t.artist) if key(n)] or [("", key(t.title))]
    best = None
    for rank, e in enumerate(rows):
        title, who, sec = str(e.get("title") or ""), str(e.get("channel") or e.get("uploader") or ""), float(e.get("duration") or 0)
        have = key(title)
        fit = [a for a, n in names if n in have]
        if not fit or not VERSION.search(title) or NOT_ONE.search(title) and not NOT_ONE.search(t.title) or e.get("live_status") in ("is_live", "is_upcoming"):
            continue
        if not sec or t.duration_ms and abs(sec - t.duration_ms / 1000) > 60:
            continue
        s = -0.4 * rank + (2 if MAKERS.search(who) or MAKERS.search(title) else 0) + (1.5 if any(a and a in have for a in fit) else 0) - (abs(sec - t.duration_ms / 1000) / 30 if t.duration_ms else 0)
        s -= 1.5 if re.search(r"[남여]자? ?키|\(?[-+]\d ?키|key", title, re.I) else 0            # 키를 옮긴 것보다 원래 키
        if best is None or s > best[0]:
            best = (s, e)
    e = best and best[1]
    return {"url": f"https://www.youtube.com/watch?v={e['id']}", "title": str(e["title"])[:200], "ms": int(float(e["duration"]) * 1000), "id": e["id"]} if e else None


def find_version(t: Track) -> Optional[dict]:
    a, n = (guesses(t.title, t.artist) or [("", t.title)])[0]
    return pick_version(search.flat(f"ytsearch10:{a} {n} 노래방".replace("  ", " "), 10, extractor_retries=1), t)


class Sing:
    def __init__(self, core):
        self.core = core
        self.phase = "off"                                   # off | ready(시작 화면) | opening(마이크를 여는 중) | on(부르는 중)
        self.out: Optional[LocalPlayer] = None
        self.found: dict[str, Optional[dict]] = {}           # 곡마다 찾은 노래방 버전(앱을 켠 동안)
        self._finding: dict[str, asyncio.Task] = {}
        self._gen = 0                                        # 열고 닫을 때마다 늘어남(늦게 온 답을 버리려고)
        self._reset()

    def _reset(self) -> None:
        self.song: Optional[Track] = None                    # 부르는 곡(화면과 가사)
        self.back: Optional[Track] = None                    # 실제로 트는 반주
        self.way, self.key, self.err, self.guard = "less", 0, "", 0
        self.mics: list[dict] = []
        self.outs: list[dict] = []
        self.mic = self.at = None                            # 고른 마이크, 듣는 곳의 번호
        self.looked = self.measuring = self.silent = False
        self._own: Optional[tuple] = None
        self._proc: Optional[subprocess.Popen] = None
        self._wait: Optional[asyncio.Future] = None
        self._keying: Optional[asyncio.TimerHandle] = None
        self._tries = 0
        self.friends, self.picks = False, []                 # 친구에게 들려주기를 켰는지, 고른 사람(user_id)
        self.voiced = True                                   # 목소리도 들려줌(끄면 반주만)
        self.made = False                                    # 들려주려고 내가 만든 방: 노래방을 끝내면 같이 끝냄
        self.waiting: Optional[asyncio.Event] = None         # 부른 친구가 들어오기를 기다리는 중
        self.air: Optional[Air] = None
        self._says_ms = 0.0

    # ---------------------------------------------------------------- 상태
    @property
    def on(self) -> bool:
        """부르는 중: 재생 단추, 자리, 화면의 곡이 모두 노래방의 것."""
        return self.phase in ("opening", "on") and self.out is not None

    @property
    def airing(self) -> bool:
        """친구에게 들려주는 중."""
        return self.on and self.air is not None and self.core.party.hosting

    @property
    def can_air(self) -> bool:
        c = self.core
        return c.party.supported and "party_sing" in c.features and c.party._online

    @property
    def memo(self) -> dict:
        d = self.core.settings.get("sing")
        return d if isinstance(d, dict) else {}

    def _keep(self, **d) -> None:
        self.core.settings.update({"sing": {**self.memo, **d}})

    @property
    def sets(self) -> dict:
        m = self.memo.get("sets")
        s = {**SETS, **{k: v for k, v in (m if isinstance(m, dict) else {}).items() if k in SETS and type(v) is type(SETS[k])}}
        if (self.memo.get("dry_at") or {}).get(self._out_name()) is not None:         # 바로 듣기는 듣는 곳마다 따로 기억
            s["dry"] = bool(self.memo["dry_at"][self._out_name()])
        elif self.kind == "bt" or (self.ms or 0) >= LATE_MS and self.kind != "speaker":
            s["dry"] = False
        return s

    def _row(self, rows: list, i) -> Optional[dict]:
        return next((x for x in rows if x["id"] == i), None)

    def _out_name(self) -> str:
        return (self._row(self.outs, self.at) or {}).get("name", "")

    def _pair(self) -> str:
        return f"{(self._row(self.mics, self.mic) or {}).get('name', '')}|{self._out_name()}"

    @property
    def kind(self) -> str:
        """듣는 곳의 종류. 사람이 바꿨으면 그것."""
        said = (self.memo.get("kinds") or {}).get(self._out_name())
        return said if said in KINDS else (self._row(self.outs, self.at) or {}).get("kind", "head")

    @property
    def ms(self) -> Optional[int]:
        v = (self.memo.get("ms") or {}).get(self._pair())
        return v if isinstance(v, (int, float)) else None

    @staticmethod
    def blind() -> bool:
        """이 컴퓨터가 지금 어느 스피커로 소리를 내는지 알 수 없음."""
        return speaker.system is None and sys.platform in ("win32", "darwin")

    def why_not(self) -> str:
        c = self.core
        if c.together:
            return "통화방에서 재생하는 동안에는 부를 수 없어요. 먼저 서버 재생을 끝내 주세요."
        if c.party.guest:
            return "다른 사람과 같이 듣는 동안에는 부를 수 없어요. 먼저 나가 주세요."
        if c.party.role and not self.can_air:
            return "칼리 쪽을 새로 넣으면 같이 듣는 친구에게 불러 줄 수 있어요. 지금은 같이 듣기를 끝내고 불러 주세요."
        if c.video.on:
            return "영상을 보는 동안에는 부를 수 없어요. 먼저 음악으로 돌아가 주세요."
        if self.blind():
            return "소리 장치를 볼 수 없어요."
        return "" if c.current else "먼저 부를 곡을 골라 주세요."

    def public(self) -> dict:
        if self.phase == "off":
            return {"phase": "off", "why": self.why_not()}
        t, v = self.song, self.version(self.song)
        k = song_id(t) if t else ""
        return {"phase": self.phase, "why": "", "song": t.public() if t else None, "way": self.way, "key": self.key,
                "ver": {"state": "ok", "title": v["title"], "ms": v["ms"], "id": v["id"]} if v else {"state": "none" if k in self.found else "busy"},
                "mics": self.mics, "mic": self.mic, "outs": self.outs, "out": self.at, "looked": self.looked, "kind": self.kind,
                "err": self.err, "text": self._text(), "sets": self.sets, "ms": self.ms, "measuring": self.measuring, "silent": self.silent,
                "shift": self.shift, "known": self.known, "guard": self.guard, "win": sys.platform == "win32",
                "friends": {"can": self.can_air, "on": self.friends, "picks": self.picks, "voice": self.voiced, "airing": self.airing, "waiting": self.waiting is not None, "hosting": self.core.party.hosting}}

    def _text(self) -> str:
        w = WHY.get(self.err, "")
        return w if isinstance(w, str) else w.get(sys.platform, "마이크가 막혀 있어요.")

    @property
    def shift(self) -> int:
        """원곡의 가사를 반주에 맞추려고 늦추는 만큼. 노래방 버전은 시작하는 때가 달라서 곡마다 한 번 맞춤."""
        return self.core.lyric_store.offset(self.back) if self.back is not None and self.back is not self.song else 0

    @property
    def known(self) -> bool:
        """가사 시간을 아는지. 원곡을 그대로 쓰면 이미 맞음."""
        return self.back is None or self.back is self.song or bool(self.shift) or self.back.page_url in (self.memo.get("aligned") or [])

    def changed(self) -> None:
        self.core.party.sing_new = True
        self.core.emit("sing", self.public())

    def for_friends(self) -> dict:
        """친구의 화면에 보일 것. 가사는 지금 내 화면의 것을 싱크까지 맞춰서."""
        ly, t = self.core.lyrics, self.song
        mine = bool(t) and ly.get("track_id") == t.id and self.core.settings.get("lyrics")
        off = (ly.get("offset_ms") or 0) + self.shift
        return {"state": "wait" if self.waiting else ly["state"] if mine else "none", "known": self.known, "voice": self.voiced, "instrumental": bool(mine and ly.get("instrumental")), "shift": 0,
                "lines": [[ms + off, text] for ms, text in ly["lines"]] if mine else [], "plain": list(ly.get("plain") or []) if mine else []}

    # ---------------------------------------------------------------- 노래방 버전
    def version(self, t: Optional[Track]) -> Optional[dict]:
        return self.found.get(song_id(t)) if t else None

    def find(self, t: Optional[Track]) -> Optional[asyncio.Task]:
        k = song_id(t) if t else ""
        if not k or k in self.found:
            return None
        if k not in self._finding:
            async def go():
                got = None
                try:
                    got = await asyncio.wait_for(asyncio.to_thread(find_version, t), FIND_S)
                    self.found[k] = got
                except Exception as e:
                    log.info("노래방 버전을 못 찾음: %s", type(e).__name__)
                    self.found[k] = None
                finally:
                    self._finding.pop(k, None)
                if self.phase == "ready" and self.song is t:
                    self.way = "inst" if got and self.memo.get("way") != "less" else "less"
                    self.changed()
            self._finding[k] = asyncio.ensure_future(go())
        return self._finding[k]

    # ---------------------------------------------------------------- 시작 화면
    async def open(self) -> dict:
        """시작 화면. 장치 목록만 보고 마이크는 안 엶."""
        why = self.why_not()
        if why:
            return {"ok": False, "message": why}
        if self.phase != "off":
            return {"ok": True}
        self._reset()
        self._gen += 1
        self.phase, self.song = "ready", self.core.current
        if self.core.party.hosting:                          # 같이 듣던 중: 들려주기를 켜야 부를 수 있음. 켜는 것은 사람이
            self.picks = [str(m.get("user_id")) for m in self.core.party.members]
        self.found = {k: v for k, v in self.found.items() if v}          # 못 찾았던 것은 다시 물어봄
        self.find(self.song)
        self.way = "inst" if self.version(self.song) and self.memo.get("way") != "less" else "less"
        self.changed()
        await self._look()
        return {"ok": True}

    async def _look(self) -> None:
        if self._proc is None and not await self._launch():
            return
        self._say(do="look")

    def _got_devices(self, d: dict) -> None:
        self.mics, self.outs, m = d["mics"], d["outs"], self.memo
        now = speaker.wanted_name()
        self.at = next((x["id"] for x in self.outs if now and same_name(x["name"], now)), None)
        if self.at is None:
            self.at = d["out"] if self._row(self.outs, d["out"]) else self.outs[0]["id"] if self.outs else None
        mine = next((x["id"] for x in self.mics if x["name"] == m.get("mic")), None)
        base = d["mic"] if self._row(self.mics, d["mic"]) else self.mics[0]["id"] if self.mics else None
        if mine is None and self.kind == "bt" and (self._row(self.mics, base) or {}).get("kind") == "bt":       # 블루투스의 마이크를 켜면 반주가 통화 음질로 떨어짐
            base = next((x["id"] for x in self.mics if x["kind"] != "bt"), base)
        self.mic = mine if mine is not None else base
        self.err = "nomic" if not self.mics else self.err if self.err in ("lost", "gone") else ""       # 막 뽑힌 까닭은 새 목록이 와도 남겨 둠
        self.looked = True
        self.changed()

    async def choose(self, what: str = "", value=None) -> dict:
        """시작 화면과 소리 조절: 반주(way), 마이크(mic), 듣는 곳(out), 듣는 곳의 종류(kind)."""
        if self.phase == "off":
            return {"ok": False}
        if what == "way" and value in ("inst", "less") and self.phase == "ready":
            if value == "inst" and not self.version(self.song):
                return {"ok": False}
            self.way = value
            self._keep(way=value)
        elif what == "mic" and self.phase == "ready" and self._row(self.mics, value):
            self.mic, self.err = value, ""
            self._keep(mic=self._row(self.mics, value)["name"])
        elif what == "out" and self.phase == "ready" and self._row(self.outs, value):
            self.at, self.err = value, ""
            got = await self.core.outputs()                    # 반주도 같은 곳으로
            d = next((x for x in got.get("devices", []) if same_name(x["name"], self._out_name())), None)
            if d:
                await self.core.set_output(d["id"])
        elif what == "kind" and value in KINDS and self._out_name():
            self._keep(kinds={**(self.memo.get("kinds") or {}), self._out_name(): value})
            self._tell_sets()
        elif what == "friends" and self.phase == "ready" and isinstance(value, bool) and (self.can_air or not value):
            self.friends = value
        elif what == "friend" and self.phase == "ready" and isinstance(value, str) and value.isdigit() and self.friends:
            if value in self.picks:
                self.picks.remove(value)
            elif len(self.picks) < 8:
                self.picks.append(value)
            else:
                return {"ok": False, "message": "8명까지 들려줄 수 있어요."}
        elif what == "voice" and self.airing and isinstance(value, bool):
            self.voiced = value
            self.air.mute(not value)
            self._tell_sets()
        elif what == "look" and self.phase == "ready":
            await self._look()
        else:
            return {"ok": False}
        self.changed()
        return {"ok": True}

    # ---------------------------------------------------------------- 부르기
    async def start(self) -> dict:
        """마이크를 켜고 반주를 처음부터."""
        if self.phase != "ready":
            return {"ok": False}
        why = self.why_not()
        if why or self.mic is None or self.at is None:
            return {"ok": False, "message": why or self._text() or "마이크와 듣는 곳을 골라 주세요."}
        party = self.core.party
        if party.hosting and not self.friends:
            return {"ok": False, "message": "지금 같이 듣는 중이에요. 친구에게 들려주기를 켜거나, 같이 듣기를 끝내고 불러 주세요."}
        if self.friends and not party.hosting and not self.picks:
            return {"ok": False, "message": "들려줄 친구를 골라 주세요."}
        gen = self._gen
        self.phase, self.err, self.silent = "opening", "", False
        core, p = self.core, self.core.player
        core._prep_gen = getattr(core, "_prep_gen", 0) + 1         # 듣던 곡을 준비하던 중이었으면 그만둠
        busy = p.playing and not p.paused or bool(core.preparing)
        core.preparing = ""
        core._busy("")
        if self._own is None:
            pos = p.position_ms if p.track is core.current and not p.at_end else 0
            self._own = (core.current, pos, busy)
            p.stop()
            if core.current:
                p.park(core.current, pos)
        if self.out is None:
            on = core.loop.call_soon_threadsafe
            self.out = LocalPlayer(lambda t: on(self._ended, t), p.volume, lambda text: on(self._bad, text),
                                   on_broken=lambda t, pos, e, g, held: on(self._broken, t, pos, g))
        self.out.set_volume(p.volume)
        self.out.level, self.out.speed, self.out.keep_pitch = p.level, 1.0, True
        self.out.park(self.song, 0)
        self.changed()
        core._player_changed()
        ok = await self._open_mic()
        if gen != self._gen:
            return {"ok": True}
        if not ok:
            self.phase = "ready"
            await self._home()
            self.changed()
            return {"ok": False, "message": self._text()}
        self.phase = "on"
        if self.friends:
            r = await self._call_friends()
            if gen != self._gen:
                return {"ok": True}
            if not r["ok"]:                                    # 아무도 못 부름: 마이크를 닫고 시작 화면으로
                self.phase = "ready"
                self._drop_air()
                self._say(do="close")
                await self._home()
                self.changed()
                return r
            await self._wait_friends()
            if gen != self._gen or self.phase != "on":
                return {"ok": True}
        await self._begin(self.song, self.way)
        return {"ok": True}

    # ---------------------------------------------------------------- 친구에게 들려주기
    async def _call_friends(self) -> dict:
        party = self.core.party
        inside = {str(m.get("user_id")) for m in party.members} if party.hosting else set()
        new, self.made = [u for u in self.picks if u not in inside], not party.hosting
        self.air, self.voiced = Air(lambda: self.out.volume if self.out else 1.0, self._early), True
        self.out.tap = self.air.tap
        r = await (party.invite(new) if party.hosting and new else party.start(new, sing=True) if new else asyncio.sleep(0, {"ok": True}))
        if not self.made:
            r = {"ok": True, "message": r.get("message", "")}
        if r["ok"]:
            self._tell_sets()                                  # 여기서부터 목소리가 앱으로 옴
            if r.get("message"):
                self.core.emit("toast", {"text": r["message"]})
        return r

    def _early(self) -> float:
        """잰 늦음이 장치가 말한 것보다 큰 만큼(초): 무선 헤드셋처럼 말없이 늦는 곳에서 목소리가 반주보다 늦게 섞이지 않게."""
        return min(0.3, max(0.0, (self.ms - self._says_ms - 8) / 1000)) if self.ms and self._says_ms else 0.0

    async def _wait_friends(self) -> None:
        """부른 친구가 모두 대답하거나, '지금 시작'을 누르거나, 초대가 사라질 때까지. 그동안 목소리는 아무에게도 안 감."""
        party, ev = self.core.party, asyncio.Event()
        self.waiting, gen, until = ev, self._gen, time.monotonic() + WAIT_FRIENDS_S
        self.core._want_lyrics()
        self.changed()
        try:
            while gen == self._gen and self.airing and not ev.is_set() and time.monotonic() < until and (not party.members or any(m.get("state") == "invited" for m in party.members)):
                try:
                    await asyncio.wait_for(ev.wait(), 0.2)
                except asyncio.TimeoutError:
                    pass
        finally:
            if self.waiting is ev:
                self.waiting = None
                self.changed()

    def go(self) -> dict:
        """'지금 시작'."""
        if self.waiting:
            self.waiting.set()
        return {"ok": self.waiting is not None}

    async def call_more(self, users: list) -> dict:
        """부르는 중에 친구를 더 부름."""
        return await self.core.party.invite(users) if self.airing else {"ok": False, "message": "지금은 부를 수 없어요."}

    def _drop_air(self) -> None:
        air, self.air = self.air, None
        if self.out:
            self.out.tap = None
        if air:
            air.mute(True)
            self._say(do="set", air=False)

    def party_over(self) -> bool:
        """들려주던 방이 끝남: 목소리는 그 자리에서 앱으로 안 오게 하고, 노래는 혼자 이어서 부름."""
        if self.air is None:
            return False
        self._drop_air()
        self.friends = self.made = False
        self._tell_sets()
        if self.waiting:
            self.waiting.set()
        self.changed()
        return True

    async def _open_mic(self) -> bool:
        if self._proc is None and not await self._launch():
            self.err = "gone"
            return False
        got = await self._ask({"do": "open", "mic_id": self.mic, "out_id": self.at, "speaker": self.kind == "speaker", "air": False, **self.sets}, 12)
        if got.get("kind") == "open":
            self._says_ms = float(got.get("says_ms") or 0)
            return True
        log.info("마이크를 못 엶: %s", got.get("why") or got.get("kind"))
        said = str(got.get("why") or "")
        self.err = "blocked" if re.search(r"-9999|-9996|unanticipated|access|denied|-2147024891|0x80070005", said, re.I) else "gone" if got.get("kind") in ("bye", "late") else "failed"
        return False

    async def _begin(self, t: Track, way: str) -> None:
        """곡 하나를 부르기 시작함."""
        gen = self._gen
        self.song, self.key, self._tries = t, 0, 0
        v = self.version(t) if way == "inst" else None
        self.back = Track(title=v["title"], artist=t.artist, kind="web", page_url=v["url"], duration_ms=v["ms"], cover=t.cover, skips_known=True) if v else t
        self.way = "inst" if v else "less"
        self.out.stop()
        self.out.park(self.back, 0)
        self.core._want_lyrics()
        self.changed()
        await self._play(0)
        if gen == self._gen and self.on:
            nxt = self.core.order.peek()
            if nxt is not t:
                self.find(nxt)                                 # 넘어갈 때 기다리지 않게

    async def _play(self, pos: int, paused: bool = False) -> None:
        b, gen, core = self.back, self._gen, self.core
        self.out.tone = (less_voice() if b is self.song else []) + key_filters(self.key)
        if b.kind == "web" and not media.is_fresh(b):
            core._busy("반주를 준비하는 중…")
            core._player_changed()
            self.busy = True
            try:
                await asyncio.to_thread(media.get_ready, b)
            except Exception as e:
                if gen == self._gen and self.back is b:
                    self._cannot(media.why(e))
                return
            finally:
                self.busy = False
                if gen == self._gen:
                    core._busy("")
        if gen != self._gen or self.back is not b or not self.on:
            return
        self.out.play(b, pos, paused)
        core._player_changed()
        self.changed()

    busy = False                                               # 반주의 주소를 찾는 중

    def _cannot(self, why: str) -> None:
        """반주가 안 열림. 노래방 버전이면 원곡에서 목소리를 줄여서, 원곡도 안 되면 그 자리에 멈춤."""
        if self.back is not self.song:
            self.found[song_id(self.song)] = None
            self.core.emit("toast", {"text": "노래방 버전이 안 열려서 원곡에서 목소리를 줄였어요."})
            self.back, self.way = self.song, "less"
            asyncio.ensure_future(self._play(0))
            return self.changed()
        self.out.stop()
        self.out.error = media.WHY_TEXT.get(why, "이 곡을 열지 못했어요.")
        self.core.emit("toast", {"text": self.out.error})
        self.core._player_changed()

    def _broken(self, t: Track, pos: int, gen: int) -> None:
        """반주가 도중에 끊김: 새 주소로 그 자리부터, 한 번만."""
        if not self.on or self.out.gen != gen:
            return
        media.forget_address(t)
        self._tries += 1
        if self._tries > 2:
            return self._cannot("gone")
        asyncio.ensure_future(self._play(pos))

    def _bad(self, text: str) -> None:
        if self.on:
            self.core.emit("toast", {"text": text})
            self.core._player_changed()

    def _ended(self, t: Track) -> None:
        if self.on and t is self.back and not self.out.playing:
            asyncio.ensure_future(self._after())

    async def _after(self) -> None:
        """한 곡을 다 부름: 마이크를 켠 채 다음 곡으로. 다음 곡이 없으면 끝냄."""
        gen, was = self._gen, self.back
        await asyncio.sleep(1.5 if not self.airing else DELAY_MS / 1000 + 0.5)       # 늦게 듣는 친구에게도 끝까지 들리게
        if gen == self._gen and self.on and self.back is was and not self.out.playing and not await self.step(1, auto=True):
            await self.end()

    async def step(self, way: int, auto: bool = False) -> bool:
        """다음(1), 이전(-1) 곡을 이어서 부름. 넘어갈 곡이 없으면 거짓."""
        if self.waiting:
            return False
        o, gen = self.core.order, self._gen
        if way < 0 and self.out.position_ms > 4000:
            self.out.seek(0)
            self.core._player_changed()
            return True
        i = o.after(auto=auto) if way > 0 else o.before()
        if i is None:
            if way < 0:
                self.out.seek(0)
            return way < 0
        o.go(i, way < 0)
        t = self.core.current
        self._own = (t, 0, self._own[2] if self._own else False)          # 끝내면 이 곡부터
        self.core.player.park(t, 0)
        self.core._queue_changed()
        self.out.stop()
        self.song = self.back = t
        self.out.park(t, 0)
        self.changed()
        want = "less" if self.memo.get("way") == "less" else "inst"
        job = self.find(t) if want == "inst" else None
        if job:
            await asyncio.wait({job}, timeout=NEXT_FIND_S)
        if gen == self._gen and self.on and self.song is t:
            await self._begin(t, want)
        return True

    # ---- 재생 단추들
    async def toggle(self) -> None:
        if self.waiting:
            self.go()
            return
        if self.busy or self.phase != "on":
            return
        if self.out.playing:
            self.out.resume() if self.out.paused else self.out.pause()
        else:
            await self._play(0 if self.out.at_end else self.out.position_ms)
        self.core._player_changed()

    def seek(self, ms: int) -> None:
        if self.phase == "on" and not self.busy and not self.waiting:
            self.out.seek(ms)
            self.core._player_changed()

    def set_key(self, n: int) -> dict:
        if self.phase != "on" or type(n) is not int or not -KEY_MAX <= n <= KEY_MAX:
            return {"ok": False}
        self.key = n
        if self._keying:
            self._keying.cancel()

        def go():
            self._keying = None
            if self.phase == "on" and not self.busy:
                self.out.tone = (less_voice() if self.back is self.song else []) + key_filters(self.key)
                if self.out.playing:
                    self.out.seek(self.out.position_ms)
                self.core._player_changed()
        self._keying = self.core.loop.call_later(KEY_WAIT_S, go)
        self.changed()
        return {"ok": True}

    def tune(self, changes: dict) -> dict:
        """마이크와 에코의 크기, 울림의 넓이, 내 목소리 바로 듣기, 삐 소리 막기."""
        s = {}
        for k, v in (changes or {}).items():
            if k in ("mic", "echo") and isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 100:
                s[k] = int(v)
            elif k == "room" and v in ROOMS or k in ("dry", "guard") and isinstance(v, bool):
                s[k] = v
            else:
                return {"ok": False, "message": "고를 수 없는 값이에요."}
        if "dry" in s:
            at = {**(self.memo.get("dry_at") or {}), self._out_name(): s.pop("dry")}
            self._keep(dry_at=dict(list(at.items())[-20:]))
        self._keep(sets={**{k: v for k, v in self.sets.items() if k != "dry"}, **s})
        self._tell_sets()
        self.changed()
        return {"ok": True}

    def _tell_sets(self) -> None:
        if self.on:
            self._say(do="set", speaker=self.kind == "speaker", air=self.airing and self.voiced, **self.sets)

    def align(self, ms: int) -> dict:
        """첫 줄을 부르기 시작한 때에 한 번 누름. ms: 그 줄의 시간을 늦출 만큼. 이 노래방 버전에는 다음부터 저절로 맞음."""
        if self.phase != "on" or self.back is self.song or type(ms) is not int:
            return {"ok": False}
        try:
            self.core.lyric_store.set_offset(self.back, ms)
        except OSError:
            return {"ok": False, "message": "맞춘 값을 저장하지 못했어요."}
        self._keep(aligned=[*[u for u in self.memo.get("aligned") or [] if u != self.back.page_url], self.back.page_url][-300:])
        self.changed()
        return {"ok": True}

    def unalign(self) -> dict:
        """가사 다시 맞추기."""
        if self.phase != "on" or self.back is self.song:
            return {"ok": False}
        self.core.lyric_store.set_offset(self.back, 0)
        self._keep(aligned=[u for u in self.memo.get("aligned") or [] if u != self.back.page_url])
        self.changed()
        return {"ok": True}

    async def measure(self) -> dict:
        """목소리가 늦는 정도: 딱 소리를 몇 번 내서 잼. 재는 동안 반주는 멈춤."""
        if self.phase != "on" or self.measuring:
            return {"ok": False}
        going = self.out.playing and not self.out.paused
        if going:
            self.out.pause()
        self.measuring = True
        self.changed()
        self.core._player_changed()
        got = await self._ask({"do": "measure"}, 10)
        self.measuring = False
        if self.phase != "on":
            return {"ok": False}
        if going:
            self.out.resume()
        ms = got.get("ms")
        if ms is not None:
            self._keep(ms=dict(list({**(self.memo.get("ms") or {}), self._pair(): round(ms)}.items())[-20:]))
            self._tell_sets()
        self.changed()
        self.core._player_changed()
        return {"ok": ms is not None, "message": "" if ms is not None else "딱 소리가 마이크에 안 들렸어요. 마이크를 듣는 곳에 바짝 대고 다시 재 주세요."}

    # ---------------------------------------------------------------- 끝내기
    async def end(self, home: bool = True) -> dict:
        """마이크를 바로 닫고 듣던 곡으로. home이 거짓이면 다른 것(공유, 같이 듣기, 영상)을 시작하는 참이라 곡은 안 틂."""
        if self.phase == "off":
            return {"ok": True}
        was = self.phase
        self._gen += 1
        self._stop_proc()                                      # 마이크부터
        self._hang_up()
        self.phase = "off"
        if self._keying:
            self._keying.cancel()
        self.core._busy("")
        self.busy = False
        if was != "ready":
            await self._home(home)
        elif self.out:
            self.out.stop()
        self._reset()
        self.core._want_lyrics()
        self.core._player_changed()
        self.changed()
        return {"ok": True}

    def _hang_up(self) -> None:
        """들려주기를 끝냄. 들려주려고 만든 방이면 방도 끝내고, 같이 듣던 방이면 음악 같이 듣기로 돌아감."""
        party, made = self.core.party, self.made
        if self.air is None:
            return
        self._drop_air()
        self.made = self.friends = False
        if self.waiting:
            self.waiting.set()
        if made and party.hosting:
            asyncio.ensure_future(self.core.gate.send({"type": "party_leave", "party_id": party.id}))
            party._finish("")

    async def _home(self, play: bool = True) -> None:
        own, self._own, core = self._own, None, self.core
        out, self.out = self.out, None
        if out:
            await asyncio.to_thread(out.quit)
        if own and own[0] is not None and core.current is own[0]:
            core.player.park(own[0], own[1])
            if play and own[2] and core.settings.get("resume_after_share") and not core.together:
                await core._play_local(own[0], own[1])
        core._player_changed()

    def leave(self) -> None:
        """다른 것을 시작하는 참: 마이크부터 그 자리에서 닫고, 나머지는 이어서 치움."""
        if self.phase != "off":
            self._stop_proc()
            self._hang_up()
            asyncio.ensure_future(self.end(home=False))

    async def shutdown(self) -> None:
        self._gen += 1
        self.phase = "off"
        self._stop_proc()
        self._drop_air()
        for j in list(self._finding.values()):
            j.cancel()
        if self.out:
            await asyncio.to_thread(self.out.quit)

    # ---------------------------------------------------------------- 목소리를 맡은 프로그램
    @staticmethod
    def _command() -> list[str]:
        return [sys.executable, "--voice"] if getattr(sys, "frozen", False) else [sys.executable, "-m", "karly_app.voice"]

    async def _launch(self) -> bool:
        kw: dict = {"creationflags": 0x08000000 | 0x00008000} if sys.platform == "win32" else {}         # 글자 창 없이, 조금 먼저
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        try:
            p = await asyncio.to_thread(lambda: subprocess.Popen(self._command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                                                                 cwd=None if getattr(sys, "frozen", False) else str(Path(__file__).resolve().parent.parent), **kw))
        except OSError as e:
            log.warning("목소리 프로그램을 못 켬: %s", e)
            self.err, self.looked = "gone", True
            self.changed()
            return False
        if self.phase == "off":                                # 켜지는 사이에 닫음
            self._kill(p)
            return False
        self._proc, loop = p, self.core.loop

        def listen() -> None:
            for line in p.stdout:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                try:
                    loop.call_soon_threadsafe(self._on_line, p, d)
                except RuntimeError:
                    return
            try:
                loop.call_soon_threadsafe(self._on_line, p, {"kind": "bye"})
            except RuntimeError:
                pass                                           # 앱이 이미 끝남
        threading.Thread(target=listen, daemon=True).start()
        return True

    def _say(self, **d) -> None:
        p = self._proc
        if p is None:
            return
        try:
            p.stdin.write((json.dumps(d) + "\n").encode())
            p.stdin.flush()
        except (OSError, ValueError):
            pass

    async def _ask(self, d: dict, wait: float) -> dict:
        self._wait = asyncio.get_running_loop().create_future()
        self._say(**d)
        try:
            return await asyncio.wait_for(self._wait, wait)
        except asyncio.TimeoutError:
            return {"kind": "late"}
        finally:
            self._wait = None

    def _on_line(self, p, d: dict) -> None:
        if p is not self._proc:
            return
        kind = d.get("kind")
        if kind == "devices":
            self._got_devices(d)
        elif kind == "air":
            if self.air:
                self.air.voice(d)
        elif kind == "level":
            if d["guard"] != self.guard:
                self.guard = d["guard"]
            self.core.emit("sing_level", {"level": d["level"]})
        elif kind == "error":
            log.warning("목소리 프로그램의 오류: %s", d.get("why"))
            if not self.looked:
                self.err, self.looked = "failed", True
                self.changed()
        elif kind == "silent":
            self.silent = True
            self.changed()
        elif kind in ("open", "failed", "measured", "bye", "lost") and self._wait and not self._wait.done():
            self._wait.set_result(d)
            if kind == "bye":
                self._proc = None
        elif kind in ("bye", "lost"):
            self._proc = None if kind == "bye" else self._proc
            if self.on:
                asyncio.ensure_future(self._fell("lost" if kind == "lost" else "gone"))
            elif not self.looked:
                self.err, self.looked = "gone", True
                self.changed()

    async def _fell(self, why: str) -> None:
        """부르다가 장치가 빠졌거나 프로그램이 멈춤: 반주를 멈추고 시작 화면으로."""
        self._gen += 1
        self._hang_up()
        self.phase = "ready"
        await self._home(False)
        self.err = why
        self.changed()
        if self.phase == "ready":
            await self._look()

    def _stop_proc(self) -> None:
        p, self._proc = self._proc, None
        if self._wait and not self._wait.done():
            self._wait.set_result({"kind": "bye"})
        if p:
            self._kill(p)

    @staticmethod
    def _kill(p: subprocess.Popen) -> None:
        """받는 줄을 닫으면 스스로 장치를 닫고 끝남. 1초 안에 안 끝나면 끊음."""
        def go() -> None:
            try:
                p.stdin.close()
            except (OSError, ValueError):
                pass
            try:
                p.wait(1.0)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        threading.Thread(target=go).start()

    def open_settings(self) -> dict:
        """컴퓨터의 마이크 설정 화면을 엶."""
        url = SETTINGS_URL.get(sys.platform)
        try:
            if sys.platform == "win32":
                os.startfile(url)
            elif url:
                subprocess.Popen(["/usr/bin/open", url])
            return {"ok": bool(url)}
        except OSError:
            return {"ok": False, "message": "설정을 못 열었어요. 컴퓨터 설정에서 마이크를 찾아 켜 주세요."}


def song_id(t: Optional[Track]) -> str:
    return (t.page_url or t.src) if t else ""
