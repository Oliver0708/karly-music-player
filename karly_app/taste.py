"""취향 배우기: 하트, 끝까지 들은 곡, 금방 넘긴 곡으로 연관 재생과 '오늘의 추천'이 고르는 차례를 정함.

후보는 지금처럼 유튜브 믹스에서 받고, 여기서는 차례만 셈합니다. 배운 것은 이 PC의 taste.json에만 있고 어디로도 보내지 않습니다.
하트는 여기 적지 않고 고를 때마다 즐겨찾기를 봅니다: 어디서 빼든 바로 빠짐. 내 PC 파일은 이름과 가수만 셈에 쓰고 경로는 적지 않습니다.
"""
from __future__ import annotations

import json
import logging
import math
import os
import random
import time
from collections import Counter
from typing import Callable, Iterable, Optional

from . import paths
from .library import is_url
from .media import video_id
from .titles import clean, joined, key

log = logging.getLogger("karly.taste")
HALF_S = 45 * 86400                 # 들은 것과 넘긴 것은 45일이 지나면 반만 침(하트는 안 줄어듦)
LOW, HIGH = -6.0, 12.0              # 한 가수의 점수: 옛 취향이 영영 남지도, 한 가수가 다 차지하지도 않게
GENRE = .3                          # 장르에는 이만큼만
FAV, FAV_MOST = 3.0, 6.0            # 하트 한 곡, 한 가수에 많아도
FULL = .8                           # 이만큼 들으면 끝까지 들은 것
SKIP_S = (3, 30)                    # '다음'을 이 사이에 누르면 금방 넘긴 것. 더 빠르면 찾는 중이라 안 셈
SINGERS, STOPS, USED = 500, 300, 150
NOT_S, NOTS = 180 * 86400, 300      # 연관 재생이 넣은 곡을 대기열에서 뺀 것(✕): 반년 동안 다시 안 고름
NEW_AT = 3                          # 다섯 곡에 하나(네 번째)는 처음 보는 가수


def _num(v, low=LOW, high=HIGH) -> float:
    return max(low, min(high, float(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else 0.0


def song_key(title: str) -> str:
    return key(clean(title))


class Taste:
    def __init__(self) -> None:
        self.path = paths.data_dir() / "taste.json"
        self.singers: dict[str, dict] = {}      # 가수(key) → {"name", "v", "at"}
        self.genres: dict[str, dict] = {}
        self.stops: list[dict] = []             # 그만 듣기로 한 것: {"singer": 이름} 이나 {"url", "title", "artist"}
        self.used: list[str] = []               # 최근 추천에 쓴 곡(영상 번호)
        self.nots: list[dict] = []              # ✕로 뺀 연관 곡 {"id", "name", "at"}
        self.today: dict = {}                   # 오늘의 추천 {"day", "songs"}
        self.new = True                         # 아직 한 번도 안 배움: 많이 들은 곡으로 한 번 채움
        self._track, self._heard, self._full = None, 0.0, False
        self.last = ""                          # 마지막으로 끝까지 들은 곡의 영상 번호
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.new = False
            now = time.time()
            rows = lambda k, name: {i: {"name": joined(str(r.get("name") or i))[:200], "v": _num(r.get("v")), "at": min(now, _num(r.get("at"), 0, now))}
                                    for i, r in (d.get(k) or {}).items() if isinstance(r, dict) and i} if isinstance(d.get(k), dict) else {}
            self.singers, self.genres = rows("singers", "name"), rows("genres", "name")
            self.stops = [s for s in map(self._stop, d.get("stops") if isinstance(d.get("stops"), list) else []) if s][-STOPS:]
            self.used = [v for v in (d.get("used") if isinstance(d.get("used"), list) else []) if isinstance(v, str) and len(v) == 11][-USED:]
            self.nots = [{"id": str(x.get("id") or ""), "name": str(x.get("name") or "")[:200], "at": _num(x.get("at"), 0, now)} for x in (d.get("nots") if isinstance(d.get("nots"), list) else []) if isinstance(x, dict)][-NOTS:]
            t = d.get("today")
            self.today = t if isinstance(t, dict) and isinstance(t.get("day"), str) and isinstance(t.get("songs"), list) and all(isinstance(s, dict) and is_url(s.get("url")) for s in t["songs"]) else {}
            self.last = d["last"] if isinstance(d.get("last"), str) and len(d["last"]) == 11 else ""
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError) as e:
            log.warning("taste.json not readable: %s", type(e).__name__)      # 빈 것으로 시작. 앱은 멈추지 않음

    @staticmethod
    def _stop(s) -> Optional[dict]:
        if not isinstance(s, dict):
            return None
        if isinstance(s.get("singer"), str) and key(s["singer"]):
            return {"singer": joined(s["singer"])[:200]}
        if is_url(s.get("url")):
            return {"url": s["url"], "title": joined(str(s.get("title") or "제목 없음"))[:200], "artist": joined(str(s.get("artist") or ""))[:200]}
        return None

    def save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".part")
            tmp.write_text(json.dumps({"singers": self.singers, "genres": self.genres, "stops": self.stops, "used": self.used, "nots": self.nots, "today": self.today, "last": self.last}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
            return True
        except OSError as e:
            log.info("taste not saved: %s", e)
            return False

    def public(self) -> dict:
        return {"stops": self.stops[::-1], "learned": len(self.singers)}

    # ---- 배우기
    def _add(self, rows: dict, name: str, v: float) -> None:
        k = key(name)
        if not k:
            return
        rows[k] = {"name": name[:200], "v": round(_num(self._now(rows, k) + v), 3), "at": int(time.time())}
        if len(rows) > SINGERS:
            del rows[min(rows, key=lambda i: abs(self._now(rows, i)))]      # 가장 옅은 것부터

    @staticmethod
    def _now(rows: dict, k: str) -> float:
        r = rows.get(k)
        return r["v"] * .5 ** (max(0.0, time.time() - r["at"]) / HALF_S) if r else 0.0

    def seed(self, songs: Iterable[tuple[str, str, int]]) -> None:
        """처음 한 번: 많이 들은 곡 (가수, 장르, 번)으로 채워서 빈 채로 시작하지 않게."""
        if not self.new:
            return
        songs = list(songs)
        if not songs:
            return
        self.new = False
        for who, genre, n in songs:
            self._add(self.singers, who, min(3.0, n * .5))
            self._add(self.genres, genre, min(3.0, n * .5) * GENRE)
        self.save()

    def begin(self, t, start_ms: int = 0) -> None:
        """곡이 나오기 시작함. 듣던 자리에서 이어 트는 것은 새로 세지 않음."""
        if t is not self._track or not start_ms:
            self._track, self._heard, self._full = t, 0.0, False

    def hear(self, t, ms: float) -> bool:
        """혼자 내 PC에서 t를 ms만큼 더 들음. 이번에 끝까지 들은 것이 됐으면 참."""
        if t is not self._track or self._full:
            return False
        self._heard += ms
        self._full = t.duration_ms > 0 and self._heard >= t.duration_ms * FULL
        return self._full

    def recalled(self, t) -> list:
        """plays.recalled와 같음."""
        return [int(self._heard), self._full] if t is not None and t is self._track else []

    def recall(self, t, was) -> None:
        if isinstance(was, list) and len(was) == 2 and type(was[0]) is int:
            self._track, self._heard, self._full = t, float(max(0, was[0])), was[1] is True

    def quick(self, t) -> bool:
        """지금 '다음'을 누르면 금방 넘긴 것인가."""
        return t is self._track and not self._full and SKIP_S[0] <= self._heard / 1000 <= SKIP_S[1]

    def not_now(self, title: str, who: str, genre: str, vid: str, back: bool = False) -> None:
        """대기열에서 ✕로 뺀 연관 곡: 그 곡은 오래 안 고르고, 가수는 금방 넘긴 것의 반만큼만. back: 되돌리기."""
        name, v = song_key(title), .5 if back else -.5
        self.nots = [x for x in self.nots if not (x["id"] == vid and x["name"] == name)] + ([] if back else [{"id": vid, "name": name, "at": int(time.time())}])
        self.nots = self.nots[-NOTS:]
        self._add(self.singers, who, v)
        self._add(self.genres, genre, v * GENRE)
        self.save()

    def refused(self) -> set[str]:
        """✕로 뺀 지 반년이 안 된 곡의 번호와 이름."""
        return {x[k] for x in self.nots if time.time() - x["at"] < NOT_S for k in ("id", "name")} - {""}

    def learn(self, who: str, genre: str, good: bool, vid: str = "") -> None:
        self._add(self.singers, who, 1.0 if good else -1.0)
        self._add(self.genres, genre, GENRE if good else -GENRE)
        if good and vid:
            self.last = vid
        self.save()

    # ---- 그만 듣기
    def stop(self, song: dict, singer: str = "") -> bool:
        s = self._stop({"singer": singer} if singer else song)
        if not s:
            return False
        old = self.stops
        self.stops = ([x for x in old if x != s] + [s])[-STOPS:]
        if self.save():
            return True
        self.stops = old
        return False

    def unstop(self, s: dict) -> bool:
        s, old = self._stop(s), self.stops
        self.stops = [x for x in old if x != s]
        if self.save():
            return True
        self.stops = old
        return False

    def stopped(self) -> Callable[[str, str, str], bool]:
        """(주소, 제목, 가수)를 막았는지 묻는 것. 같은 곡의 다른 영상도 같이 막음."""
        who = {key(s["singer"]) for s in self.stops if "singer" in s}
        ids = {video_id(s["url"]) or s["url"] for s in self.stops if "url" in s}
        names = {song_key(s["title"]) for s in self.stops if "url" in s} - {""}
        return lambda url, title, singer: (video_id(url) or url) in ids or song_key(title) in names or key(singer) in who

    def wipe(self, stops: bool = False) -> bool:
        """배운 점수와 최근 추천을 지움. 막은 것은 고르면. 많이 들은 곡으로 다시 채우지 않음."""
        old = (self.singers, self.genres, self.used, self.today, self.stops, self.last, self.nots)
        self.singers, self.genres, self.used, self.today, self.last, self.nots, self.stops = {}, {}, [], {}, "", [], [] if stops else self.stops
        self.new = False
        if self.save():
            return True
        self.singers, self.genres, self.used, self.today, self.stops, self.last, self.nots = old
        return False

    # ---- 고르기
    def score(self, who: str, genre: str, favs: dict[str, int]) -> float:
        k = key(who)
        return math.tanh((self._now(self.singers, k) + min(FAV_MOST, FAV * favs.get(k, 0))) / 4) * 1.4 + max(-.6, math.tanh(self._now(self.genres, key(genre)) / 6))

    def why(self, r: dict, favs: dict[str, int], new: bool) -> str:
        """고른 까닭 한마디. 정말 그 점수로 고른 까닭만."""
        k = key(r["who"])
        if favs.get(k):
            return f"하트 누른 {r['who']}의 다른 곡"
        if self._now(self.singers, k) > .5:
            return "요즘 끝까지 들은 가수"
        if new and k and k not in self.singers:
            return "처음 만나는 가수"
        return "하트 누른 곡과 비슷한 곡" if r.get("from") == "fav" else "요즘 들은 곡과 비슷한 곡"

    def choose(self, rows: list[dict], n: int, favs: dict[str, int], late: Iterable[str] = (), R=random) -> list[dict]:
        """rows: 후보 [{"id", "title", "who", "genre", "from"}], 믹스 차례대로. 막은 곡과 최근 곡은 이미 빠진 것.
        가수가 몰리지 않게, 높을수록 잘 뽑히게, 다섯에 하나는 처음 보는 가수. 고른 것에는 "why"가 붙음."""
        out, seq = [], [k for k in map(key, late) if k]            # seq: 앞서 나온 가수
        for slot in range(n):
            new = slot % 5 == NEW_AT
            left = [(i, r) for i, r in enumerate(rows) if not any(r is o for o in out)]
            near, used = set(seq[-2:]), Counter(seq[-8:])
            can = [(i, r) for i, r in left if not key(r["who"]) or used[key(r["who"])] < 2 and key(r["who"]) not in near] or left      # 후보가 모자라면 이 규칙부터 풀음
            if new:
                can = [(i, r) for i, r in can if key(r["who"]) and key(r["who"]) not in self.singers and not favs.get(key(r["who"]))] or can
            if not can:
                break
            w = [math.exp((0 if new else 1.6 * self.score(r["who"], r.get("genre", ""), favs)) - .03 * i) for i, r in can]
            r = R.choices([r for _, r in can], w)[0]
            r["why"] = self.why(r, favs, new)
            out.append(r)
            seq.append(key(r["who"]))
        return out

    def note(self, ids: Iterable[str]) -> None:
        ids = [i for i in ids if i]
        self.used = ([i for i in self.used if i not in ids] + ids)[-USED:]
        self.save()
