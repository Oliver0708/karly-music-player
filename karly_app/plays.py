"""많이 들은 곡 세기와, 들은 곡을 장르별로 나누기.

내가 튼 링크 곡을 30초(짧은 곡은 절반) 넘게 들으면 한 번으로 셉니다. 앞에서 넘긴 곡은 안 셉니다.
내 PC 파일은 경로가 남으므로 적지 않습니다(recent.json과 같은 생각). 모두 plays.json 하나에 있고, 앱을 지울 때 같이 지워집니다.
처음 켤 때는 그 전까지 들은 최근 곡(50곡까지)을 횟수 없이 넣어 두어, 장르는 바로 채워지기 시작합니다.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Optional

from . import genres, paths
from .library import is_url
from .media import Track, video_id
from .titles import channel_artist, credits, joined, key

log = logging.getLogger("karly.plays")
HEARD_MS = 30_000
KEEP, FRESH = 1000, 200             # 곡이 이보다 많아지면 적게 들은 것부터 버림. 방금 들은 FRESH곡은 안 버림
TOP, PER_GENRE = 50, 60             # 화면에 보이는 수
FEW = 3                             # 낯선 장르는 이만큼 모이기 전에는 '그 밖'으로
_SHEET = re.compile(r"가사|자막|번역|해석|lyrics?\b|歌詞", re.I)      # 가사 영상을 모아 올리는 채널의 제목
RETRY_S = 30 * 86400                # 장르를 못 찾은 곡은 한 달 뒤에 다시 물어봄


def song_id(url: str) -> str:
    return video_id(url) or url


def _count(v) -> int:
    return max(0, v) if isinstance(v, int) else 0


class Plays:
    def __init__(self, before: list[dict] = ()) -> None:
        """before: 세기 전에 들은 곡(최근 것이 뒤). plays.json이 아직 없을 때만 씀."""
        self.path: Path = paths.data_dir() / "plays.json"
        self.rows: dict[str, dict] = {}
        self._now: Optional[Track] = None    # 지금 세는 곡
        self._heard = 0.0
        self._done = False
        self.singers: dict[str, dict] = {}   # 가수(key) → {"name", "genre"}: 이 가수의 노래는 모두 이 목록으로(앞으로 듣는 곡도)
        self._book: Optional[tuple] = None   # 가수마다 따라갈 장르 같은 것(_look). 무엇이 바뀌면 다시 셈
        self.along = 0                       # 방금 한 곡을 옮겼을 때 같이 따라간 곡 수
        self._moved: Optional[tuple] = None  # 방금 가수째로 옮긴 것(되돌리기 한 번)
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            for r in saved["songs"]:
                if isinstance(r, dict) and is_url(r.get("url")):
                    self._put(r)
            for x in (saved.get("singers") or []) if isinstance(saved.get("singers"), list) else []:
                if isinstance(x, dict) and all(isinstance(x.get(k), str) and x[k].strip() for k in ("name", "genre")) and key(x["name"]):
                    self.singers[key(x["name"])] = {"name": x["name"][:200], "genre": x["genre"][:40]}
            if saved.get("store") != genres.WAY:         # 옛 방법으로 못 찾은 곡과 노래방 반주의 장르를 받은 곡은 한 달을 기다리지 않고 한 번 다시 물어봄
                for r in self.rows.values():
                    if r["g"] == "" or (r["g"] or "").casefold() in genres.KARAOKE:
                        r.update(g=None, g_at=0)
                self.save()
        except FileNotFoundError:
            for r in before:
                if is_url(r.get("url")):
                    self._put({**r, "last": r.get("at")})
            if self.rows:
                self.save()
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            log.warning("plays.json not readable: %s", type(e).__name__)
            try:                              # 깨진 파일은 덮어쓰지 않고 옆에 남겨 둠
                os.replace(self.path, self.path.with_suffix(".broken"))
            except OSError:
                pass

    def _put(self, r: dict) -> None:
        self._book = None
        g = r.get("g")
        self.rows[song_id(r["url"])] = {
            "url": r["url"], "title": joined(str(r.get("title") or "제목 없음"))[:200], "artist": joined(str(r.get("artist") or ""))[:200],
            "duration_ms": _count(r.get("duration_ms")), "thumb": r["thumb"] if is_url(r.get("thumb")) else "",
            "n": _count(r.get("n")), "last": _count(r.get("last")),
            "g": g[:40] if isinstance(g, str) else None, "g_at": _count(r.get("g_at")), "out": bool(r.get("out"))}
        if isinstance(r.get("own"), str) and r["own"]:       # 직접 옮긴 목록. 0.1.9까지는 이 칸을 모르고, 읽을 때 버림
            self.rows[song_id(r["url"])]["own"] = r["own"][:40]

    def save(self) -> bool:
        self._book = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"store": genres.WAY, "songs": list(self.rows.values()), **({"singers": list(self.singers.values())} if self.singers else {})}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
            return True
        except OSError as e:
            log.warning("plays not saved: %s", e)
            return False

    # ---- 세기
    def begin(self, t: Track, start_ms: int = 0) -> None:
        """곡이 나오기 시작함. 같은 곡을 듣던 자리에서 이어 트는 것(다시 연결, 공유로 옮김)은 새로 세지 않음."""
        if t is self._now and start_ms > 0:
            return
        self._now, self._heard, self._done = t, 0.0, False

    def hear(self, t: Track, ms: float) -> bool:
        """t를 ms만큼 더 들음. 이번에 한 번으로 셌으면 참."""
        if t is not self._now or self._done:
            return False
        self._heard += ms
        if self._heard < min(HEARD_MS, t.duration_ms / 2 or HEARD_MS):
            return False
        self._done = True
        if t.kind != "web" or not is_url(t.page_url):
            return False
        old = self.rows.get(song_id(t.page_url)) or {}
        self._put({**old, "url": t.page_url, "title": t.title, "artist": t.artist, "duration_ms": t.duration_ms, "thumb": t.thumb,
                   "n": old.get("n", 0) + 1, "last": int(time.time())})
        if len(self.rows) > KEEP:
            olds = sorted(self.rows, key=lambda k: self.rows[k]["last"], reverse=True)[FRESH:]
            del self.rows[min(olds, key=lambda k: ("own" in self.rows[k], self.rows[k]["n"], self.rows[k]["last"]))]      # 직접 옮긴 곡은 나중에
        self.save()
        return True

    def recalled(self, t: Optional[Track]) -> list:
        """껐다 켜도 이어 셀 것: 지금 곡을 들은 만큼, 이미 셌는지(resume.py)."""
        return [int(self._heard), self._done] if t is not None and t is self._now else []

    def recall(self, t: Track, was) -> None:
        if isinstance(was, list) and len(was) == 2 and type(was[0]) is int:
            self._now, self._heard, self._done = t, float(max(0, was[0])), was[1] is True

    # ---- 화면
    @staticmethod
    def _song(r: dict) -> dict:
        return {k: r[k] for k in ("url", "title", "artist", "duration_ms", "thumb", "n")}

    def _look(self) -> tuple[dict, dict, set, set]:
        """(곡마다 가수, 가수마다 아는 장르, 밈·재미로 옮긴 가수와 채널, 가사 영상처럼 여러 가수를 올리는 채널)."""
        if self._book is None:
            who = credits(self.rows)
            chan = {i: self._channel(r) for i, r in self.rows.items()}
            seen: dict[str, list] = {}                       # 채널마다 [곡, 가사 영상, 아는 가수들]
            for i, r in self.rows.items():
                x = seen.setdefault(chan[i], [0, 0, set()])
                x[0] += 1
                x[1] += bool(_SHEET.search(r["title"]))
                if r["g"] and key(who[i]) != chan[i]:
                    x[2].add(key(who[i]))
            mixed = {c for c, (n, sheets, names) in seen.items() if not c or sheets * 2 >= n or len(names) >= 3}
            count: dict[str, Counter] = {}
            fun: set = set()
            for i, r in self.rows.items():
                k, own = key(who[i]), r.get("own")
                alone = k != chan[i] or k not in mixed      # 가수를 모르고 채널 이름만 있는 곡인데 여러 가수의 채널이면 따라갈 수 없음
                if own == genres.FUN:
                    fun |= ({k} if alone else set()) | ({chan[i]} if chan[i] not in mixed else set())
                g = own or ("" if genres.marked(r["title"]) else genres.group(r["g"] or ""))
                if k and alone and g in genres.NAMES and g not in (genres.FUN, genres.COVER, genres.OTHER, "OST", "캐럴"):      # 드라마 노래 하나로 그 가수를 다 OST로 보지 않음
                    count.setdefault(k, Counter())[g] += 1
            self._book = who, {k: c.most_common(1)[0][0] for k, c in count.items()}, fun - {""}, mixed
        return self._book

    @staticmethod
    def _channel(r: dict) -> str:
        return key(channel_artist(r["artist"]) or r["artist"])

    def _who(self) -> dict[str, str]:
        """곡마다 가수. 내 기록과 같은 방법으로 가려냄."""
        return self._look()[0]

    def _fun(self, r: dict, who: str) -> bool:
        """밈·재미로 옮긴 곡과 같은 가수거나, 같은 채널의 곡(그 채널이 아닌 다른 가수로 장르를 찾은 곡은 말고)."""
        fun, ch = self._look()[2], self._channel(r)
        return bool(fun) and (key(who) in fun or ch in fun and (not r["g"] or key(who) == ch))

    def _list(self, r: dict, who: str = "") -> str:
        """이 곡이 들어갈 목록: 직접 옮긴 곳, 가수째로 옮긴 곳, 밈·재미를 따라간 것, 제목에 적힌 것, 애플의 답, 같은 가수의 다른 곡 차례. 보일 때마다 정하므로 전에 나눈 곡도 다시 묻지 않고 바로잡힘."""
        return (r.get("own") or (self.singers.get(key(who)) or {}).get("genre") or self._fun(r, who) and genres.FUN or genres.marked(r["title"])
                or genres.group(r["g"] or "") or key(who) and (key(who) != self._channel(r) or key(who) not in self._look()[3]) and self._look()[1].get(key(who)) or "")

    def _asks(self, r: dict, who: str = "") -> bool:
        return not r["out"] and not r.get("own") and key(who) not in self.singers and not genres.marked(r["title"]) and not self._fun(r, who)

    def public(self) -> dict:
        rows = sorted(self.rows.values(), key=lambda r: (r["n"], r["last"]), reverse=True)
        lists: dict[str, list] = {}
        who = self._who()
        name = lambda r: who[song_id(r["url"])]
        many = Counter(key(name(r)) for r in rows if not r["out"])
        for r in rows:
            if not r["out"]:
                lists.setdefault(self._list(r, name(r)), []).append(r)
        for g in [g for g, rs in lists.items() if g and g not in genres.NAMES and len(rs) < FEW and not any(r.get("own") for r in rs)]:
            lists[genres.OTHER] = sorted(lists.get(genres.OTHER, []) + lists.pop(g), key=lambda r: (r["n"], r["last"]), reverse=True)
        song = lambda r: {**self._song(r), "who": name(r), "who_n": many[key(name(r))], **({"own": True} if r.get("own") else {"by_who": True} if key(name(r)) in self.singers else {})}
        order = sorted(lists, key=lambda g: (g == "", g == genres.OTHER, -len(lists[g]), g))          # 모르는 곡은 맨 아래, 그 위에 그 밖
        return {"top": [self._song(r) for r in rows[:TOP] if r["n"]],
                "genres": [{"name": g, "count": len(lists[g]), "songs": [song(r) for r in lists[g][:PER_GENRE]]} for g in order],
                "names": list(genres.NAMES), "finding": sum(1 for r in rows if r["g"] is None and self._asks(r, name(r)))}

    def _places(self) -> dict[str, str]:
        who = self._who()
        return {i: self._list(r, who[i]) for i, r in self.rows.items() if not r["out"]}

    def move(self, url: str, name: str) -> bool:
        """장르를 직접 옮김. 빈 글이면 옮기기 전대로. 저장이 안 되면 그대로 두고 거짓. along: 밈·재미를 따라 같이 움직인 다른 곡 수."""
        i, was = song_id(url), self._places()
        r, self.along = self.rows[i], 0
        old = dict(r)
        r.pop("own", None)
        if name:
            r["own"] = name[:40]
        if self.save():
            if genres.FUN in (name, old.get("own")):
                self.along = sum(k != i and was.get(k) != g for k, g in self._places().items())
            return True
        r.clear()
        r.update(old)
        self._book = None
        return False

    def move_singer(self, url: str, genre: str) -> tuple[bool, str, int]:
        """이 곡의 가수 노래를 모두 한 목록으로. 앞으로 듣는 곡도 따라감. 따로 옮겨 둔 곡도 같이 가고, 빈 글이면 알아서 나누기로. (됐는지, 가수, 곡 수)"""
        who = self._who()
        name = who[song_id(url)]
        k = key(name)
        if not k:
            return False, "", 0
        mine = [r for i, r in self.rows.items() if key(who[i]) == k]
        was = (k, self.singers.get(k), [(r, r.get("own")) for r in mine])
        self.singers.pop(k, None)
        if genre:
            self.singers[k] = {"name": name, "genre": genre[:40]}
        for r in mine:
            r.pop("own", None)
        self._moved = was
        if self.save():
            return True, name, sum(not r["out"] for r in mine)
        self.undo_singer(False)
        return False, name, 0

    def undo_singer(self, save: bool = True) -> bool:
        if not self._moved:
            return False
        (k, rule, owns), self._moved = self._moved, None
        self.singers.pop(k, None)
        if rule:
            self.singers[k] = rule
        self._book = None
        for r, own in owns:
            r.pop("own", None)
            if own:
                r["own"] = own
        return self.save() if save else True

    def remove(self, op: str, url: str) -> bool:
        """top_remove: 횟수를 지움(또 들으면 1번부터). genre_remove: 장르 목록에서만 뺌. 저장이 안 되면 그대로 두고 거짓."""
        r = self.rows.get(song_id(url))
        if r is None:
            return True
        old = dict(r)
        r.update({"n": 0} if op == "top_remove" else {"out": True})
        if self.save():
            return True
        r.update(old)
        self._book = None
        return False

    def take_out(self, op: str, urls: list[str]) -> Optional[dict[str, int]]:
        """여러 곡을 remove처럼 뺌. 저장은 한 번. 되돌릴 때 쓸 {곡: 그때까지의 횟수}. 저장이 안 되면 그대로 두고 None."""
        gone = {}
        for i in map(song_id, urls):
            r = self.rows.get(i)
            if r and i not in gone and (r["n"] if op == "top_remove" else not r["out"]):
                gone[i] = r["n"]
                r.update({"n": 0} if op == "top_remove" else {"out": True})
        if not gone or self.save():
            return gone
        self._give_back(op, gone)
        return None

    def _give_back(self, op: str, gone: dict[str, int]) -> None:
        for i, n in gone.items():
            if i in self.rows:                              # 그사이 또 들었으면 그 횟수에 더함
                self.rows[i].update({"n": self.rows[i]["n"] + n} if op == "top_remove" else {"out": False})
        self._book = None

    def put_back(self, op: str, gone: dict[str, int]) -> bool:
        """take_out으로 뺀 곡을 되돌림."""
        old = {i: dict(self.rows[i]) for i in gone if i in self.rows}
        self._give_back(op, gone)
        if self.save():
            return True
        for i, r in old.items():
            self.rows[i].update(r)
        self._book = None
        return False

    # ---- 장르
    def unknown(self) -> Optional[dict]:
        """장르를 물어볼 곡 하나: 많이 들은 것부터."""
        old = time.time() - RETRY_S
        who = self._who()
        rows = [r for i, r in self.rows.items() if (r["g"] is None or (r["g"] == "" and r["g_at"] < old)) and self._asks(r, who.get(i, ""))]
        return max(rows, key=lambda r: (r["g"] is None, r["n"], r["last"])) if rows else None

    def learned(self, url: str, genre: str) -> None:
        r = self.rows.get(song_id(url))
        if r:
            r.update(g=genre[:40], g_at=int(time.time()))
            self.save()
