"""인기차트: 애플이 공개하는 '많이 듣는 곡' 50곡(한국, 미국, 일본). 열쇠나 로그인이 필요 없고 하루에 한 번 바뀜.

탭을 열 때만 묻고, 나라마다 6시간에 한 번까지입니다. 나가는 것은 나라 이름뿐입니다. 안 되면 마지막에 받은 목록을 날짜와 함께 보여 줍니다.
목록에는 유튜브 주소가 없어서, 고른 한 곡만 그때 유튜브에서 찾습니다(찾은 것은 앱을 끄면 잊음). 저장은 캐시 폴더의 charts.json 하나.
"""
from __future__ import annotations

import email.utils
import json
import logging
import os
import time
from typing import Optional

from . import paths, search
from .net import get_json, host_of
from .titles import joined

log = logging.getLogger("karly.charts")
COUNTRIES = ("kr", "us", "jp")
URL = "https://rss.marketingtools.apple.com/api/v2/{}/music/most-played/50/songs.json"
FRESH_S, REST_S, AGAIN_S = 6 * 3600, 300, 5     # 새로 받는 간격, 안 된 뒤 저절로는 쉬는 시간, 다시 받기를 눌렀을 때
SONGS = 50


def read(d) -> dict:
    """애플의 답 → {day, songs}. 곡이 하나도 없으면 ValueError(빈 목록으로 저장한 것을 덮지 않게)."""
    feed = d.get("feed") if isinstance(d, dict) else None
    songs = []
    for r in (feed.get("results") if isinstance(feed, dict) else None) or []:
        s = song(r.get("id"), r.get("name"), r.get("artistName"), r.get("artworkUrl100")) if isinstance(r, dict) else None
        if s and all(s["id"] != x["id"] for x in songs):
            songs.append(s)
    if not songs:
        raise ValueError("empty chart")
    try:
        day = email.utils.parsedate_to_datetime(str(feed.get("updated"))).astimezone().strftime("%Y-%m-%d")
    except (TypeError, ValueError, OverflowError, OSError):
        day = time.strftime("%Y-%m-%d")
    return {"day": day, "songs": songs[:SONGS]}


def song(cid, title, artist, cover) -> Optional[dict]:
    cid, title = str(cid or ""), " ".join(joined(str(title or "")).split())[:200]
    if not (cid.isascii() and cid.isdigit() and len(cid) <= 20 and title):
        return None
    return {"id": cid, "title": title, "artist": " ".join(joined(str(artist or "")).split())[:200], "cover": str(cover) if host_of(str(cover or ""), ("mzstatic.com",)) and len(str(cover)) <= 500 else ""}


class Charts:
    def __init__(self) -> None:
        self.path = paths.cache_dir() / "charts.json"
        self.lists: dict[str, dict] = {}
        self.tried: dict[str, float] = {}
        self.found: dict[str, dict] = {}
        try:
            saved = json.loads(self.path.read_text(encoding="utf-8"))
            for cc in COUNTRIES:
                x = saved.get(cc) or {}
                songs = [s for s in (song(r.get("id"), r.get("title"), r.get("artist"), r.get("cover")) for r in x.get("songs") or []) if s][:SONGS]
                time.strptime(x["day"], "%Y-%m-%d") if songs else None
                if songs:
                    self.lists[cc] = {"at": float(x["at"]), "day": x["day"], "songs": songs}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    def get(self, cc: str, again: bool = False) -> dict:
        """그 나라의 목록. 작업 스레드에서 부름. old: 새로 못 받아서 전에 받은 것."""
        if cc not in COUNTRIES:
            return {"ok": False, "message": "없는 목록이에요."}
        have, now = self.lists.get(cc), time.time()
        fresh = bool(have) and 0 <= now - have["at"] < FRESH_S
        if not fresh and not 0 <= now - self.tried.get(cc, 0) < (AGAIN_S if again else REST_S):
            self.tried[cc] = now
            try:
                have = self.lists[cc] = {"at": now, **read(get_json(URL.format(cc)))}
                fresh = True
                self._save()
            except (OSError, ValueError, AttributeError, TypeError) as e:
                log.info("chart %s failed: %s %s", cc, type(e).__name__, getattr(e, "code", ""))
        if not have:
            return {"ok": False, "message": "지금은 인기차트를 받지 못했어요."}
        return {"ok": True, "day": have["day"], "old": not fresh, "songs": have["songs"]}

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".part")
            tmp.write_text(json.dumps(self.lists, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            log.info("chart not saved: %s", type(e).__name__)

    def one(self, cid: str) -> Optional[dict]:
        return next((s for x in list(self.lists.values()) for s in x["songs"] if s["id"] == cid), None)

    def cover(self, cid: str) -> str:
        return (self.one(cid) or {}).get("cover", "")

    def look(self, cid: str) -> Optional[dict]:
        """차트의 한 곡 → 유튜브의 곡. 작업 스레드에서 부름. 없으면 None, 유튜브가 안 되면 예외."""
        s = self.one(cid)
        if not s:
            return None
        if cid not in self.found:
            rows = search.find_many(f"{s['artist']} {s['title']}".strip(), 8)
            if not rows:
                return None
            self.found[cid] = {"url": rows[0]["url"], "title": s["title"], "artist": s["artist"], "duration_ms": rows[0]["duration_ms"]}
        return self.found[cid]
