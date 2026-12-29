"""연관 재생: 대기열의 마지막 곡이 나오는 동안 비슷한 곡 5곡을 미리 골라 뒤에 붙임.

칼리 음악봇과 같은 방식(마지막 유튜브 곡의 믹스 앞쪽)이지만, 최근에 들은 곡은 뺍니다.
남는 곡이 없으면 그 전에 들은 다른 곡의 믹스에서 고릅니다. 최근 곡은 앱을 껐다 켜도 기억합니다(50곡, recent.json).
"""
from __future__ import annotations

import json
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from . import paths, search
from .media import Track, video_id
from .titles import clean, joined, key

log = logging.getLogger("karly.related")
KEEP = 50                           # 이만큼의 최근 곡은 다시 고르지 않음
PICK = 5
MIN_S, MAX_S = 30, 15 * 60          # 짧은 영상과 한 시간짜리 모음은 뺌
SEEDS = 4                           # 남는 곡이 없을 때 믹스를 찾아볼 곡 수


class Recent:
    """내가 들은 곡(최근 것이 뒤)."""

    def __init__(self) -> None:
        self.path = paths.data_dir() / "recent.json"
        self.rows: list[dict] = []
        self._undo: Optional[tuple[list, list]] = None      # 마지막으로 빼기 전과 뺀 뒤의 목록
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            self.rows = [{**r, "title": joined(r["title"]), "artist": joined(r.get("artist") or "")} for r in rows if isinstance(r, dict) and r.get("title")][-KEEP:]
        except (OSError, ValueError, TypeError):
            pass

    def add(self, t: Track) -> None:
        """유튜브 같은 링크 곡만. 내 PC 파일은 경로가 남으므로 적지 않음."""
        if t.kind != "web" or not t.page_url or (self.rows and self.rows[-1]["url"] == t.page_url):
            return
        self.rows = [r for r in self.rows if r["url"] != t.page_url]
        self.rows.append({"url": t.page_url, "title": t.title, "artist": t.artist, "duration_ms": t.duration_ms, "thumb": t.thumb,
                          "at": int(time.time())})
        self.rows = self.rows[-KEEP:]
        self._save()

    def remove(self, *urls: str) -> bool:
        """최근 목록에서 뺌(여러 곡은 한 번에 저장). 저장이 안 되면 그대로 두고 거짓."""
        old, gone = self.rows, set(urls) | {v for v in map(video_id, urls) if v}
        self.rows = [r for r in old if r["url"] not in gone and video_id(r["url"]) not in gone]
        if len(self.rows) == len(old):
            return True
        if self._save():
            self._undo = (old, self.rows)
            return True
        self.rows = old
        return False

    def undo(self) -> bool:
        """마지막에 뺀 곡을 제자리에. 그 사이 들은 곡은 맨 위에 그대로."""
        if not self._undo:
            return False
        (old, left), now = self._undo, self.rows
        new = [r for r in now if not any(r is x for x in left)]
        fresh = {r["url"] for r in new}
        self.rows = ([r for r in old if r["url"] not in fresh] + new)[-KEEP:]
        if self._save():
            self._undo = None
            return True
        self.rows = now
        return False

    def _save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.rows, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
            return True
        except OSError as e:
            log.info("recent not saved: %s", e)
            return False

    def ids(self) -> list[str]:
        return [v for v in (video_id(r["url"]) for r in self.rows) if v]


def _name(title: str) -> str:
    return key(clean(title))


def track_of(e: dict) -> Track:
    """목록에서 읽은 곡. 음원 주소는 틀기 직전에 찾음(media.get_ready)."""
    thumbs = e.get("thumbnails") or []
    return Track(title=joined(str(e.get("title") or "제목 없음"))[:300], artist=joined(str(e.get("channel") or e.get("uploader") or ""))[:200],
                 duration_ms=int((e.get("duration") or 0) * 1000), kind="web", page_url=f"https://www.youtube.com/watch?v={e['id']}",
                 thumb=str((thumbs[-1] or {}).get("url") or "") if thumbs else f"https://i.ytimg.com/vi/{e['id']}/hqdefault.jpg")


def _fits(e: dict) -> bool:
    dur = e.get("duration")
    return not (dur and not MIN_S <= dur <= MAX_S) and e.get("live_status") != "is_live" and str(e.get("title")) not in ("[Private video]", "[Deleted video]")


def choose(rows: list[dict], skip_ids: set[str], skip_names: set[str], n: int = PICK, no=None) -> list[Track]:
    out: list[Track] = []
    ids, names = set(skip_ids), set(skip_names)
    for e in rows:
        name = _name(str(e.get("title") or ""))
        if e["id"] in ids or (name and name in names) or not _fits(e) or (no and no(track_of(e))):
            continue
        ids.add(e["id"])
        names.add(name)
        out.append(track_of(e))
        if len(out) >= n:
            break
    return out


def gather(seeds: list[tuple[str, str]]) -> list[dict]:
    """취향으로 고를 후보(taste.py): 씨마다 믹스를 받아 앞쪽부터 번갈아 섞음. seeds: (영상 ID, 어디서 온 씨인지). 작업 스레드에서 부름. 모두 안 되면 예외."""
    failed = []

    def ask(s):
        try:
            return search.mix(s[0])
        except Exception as e:
            failed.append(e)
            return []
    with ThreadPoolExecutor(3) as pool:
        got = list(pool.map(ask, seeds))
    if failed and len(failed) == len(seeds):
        raise failed[0]
    out, ids, names = [], {v for v, _ in seeds}, set()
    for i in range(max(map(len, got), default=0)):
        for rows, (_, where) in zip(got, seeds):
            e = rows[i] if i < len(rows) else None
            name = _name(str(e.get("title") or "")) if e else ""
            if e and e["id"] not in ids and not (name and name in names) and _fits(e):
                ids.add(e["id"])
                names.add(name)
                out.append({**e, "from": where})
    return out


def find(seeds: list[str], recent: Recent, queue: list[Track], no=None) -> list[Track]:
    """seeds: 믹스를 찾아볼 영상 ID, 앞의 것부터. no(곡): 그만 듣기로 한 곡인지. 작업 스레드에서 부름. 유튜브가 안 되면 예외."""
    skip = set(recent.ids()) | {v for v in (video_id(t.page_url) for t in queue) if v}
    names = {_name(r["title"]) for r in recent.rows} | {_name(t.title) for t in queue}
    names.discard("")
    failed = None
    for vid in list(dict.fromkeys(seeds))[:SEEDS]:
        try:
            rows = search.mix(vid)
        except Exception as e:
            failed = e
            continue
        got = choose(rows, skip | {vid}, names, no=no)
        if got:
            return got
    if failed is not None:
        raise failed
    return []
