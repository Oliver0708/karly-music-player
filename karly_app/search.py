"""검색어로 원곡 찾기, 스포티파이 곡 링크 읽기, 유튜브의 비슷한 곡(믹스) 목록.

모두 목록만 가볍게 읽습니다(음원 주소는 틀기 직전에 따로 찾음). 유튜브가 안 되면 예외이고, 부르는 쪽이 조용히 넘깁니다.
"""
from __future__ import annotations

import html
import re
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Optional

from .net import YTDLP, get_json, get_text
from .titles import joined, key

FIND_WAIT_S, SONGS_WAIT_S = 12, 2      # 검색 화면이 유튜브를 기다리는 시간. 유튜브 뮤직은 곁들이는 것이라 조금만 더 기다림
VIDEO_ID = re.compile(r"^[\w-]{11}$")
SPOTIFY = re.compile(r"^https://open\.spotify\.com/(?:intl-[a-z-]+/)?(track|album|playlist|artist|episode|show)/([A-Za-z0-9]{10,40})")
# 원곡이 아닌 것에 흔한 말. 검색어에 그 말이 있으면 찾는 것이니 감점하지 않음
NOT_ORIGINAL = ("cover", "커버", "live", "라이브", "remix", "리믹스", "karaoke", "노래방", "inst", "instrumental", "mr", "반주", "reaction", "리액션",
                "반응", "sped up", "slowed", "nightcore", "8d", "1시간", "1 hour", "1hour", "10 hours", "loop", "반복", "모음", "playlist", "piano", "피아노",
                "guitar", "tutorial", "강좌", "직캠", "fancam", "teaser", "티저", "교차편집", "stage mix", "ai cover", "불러보았다", "歌ってみた")


def is_link(text: str) -> bool:
    return bool(re.match(r"^https?://\S+$", text.strip()))


def links_in(text: str) -> list[str]:
    """여러 링크를 한 번에 붙여넣은 글이면 그 목록(20개까지). 아니면 빈 목록."""
    parts = text.split()
    return list(dict.fromkeys(parts))[:20] if len(parts) > 1 and all(is_link(p) for p in parts) else []


def flat(what: str, limit: int, **more) -> list[dict]:
    import yt_dlp
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "skip_download": True, "playlistend": limit, "socket_timeout": 8,
            "ignoreerrors": False, **YTDLP, **more}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(what, download=False) or {}
    return [{**e, **{k: joined(e.get(k)) for k in ("title", "channel", "uploader")}} for e in list(info.get("entries") or [])[:limit] if e and VIDEO_ID.match(str(e.get("id") or ""))]


def _has(text: str, word: str) -> bool:
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text)) if word.isascii() else word in text


def score(e: dict, query: str, rank: int) -> float:
    """원곡일 만한 정도. 유튜브가 준 순서를 바탕으로, 다른 판이면 깎고 공식 음원이면 올림."""
    title, who = str(e.get("title") or "").casefold(), str(e.get("channel") or e.get("uploader") or "").casefold()
    q = joined(query).casefold()
    s = -0.5 * rank
    s -= 4.0 * min(2, sum(1 for w in NOT_ORIGINAL if _has(title, w) and not _has(q, w)))
    s += 2.5 if any(_has(title, w) and _has(q, w) for w in NOT_ORIGINAL) else 0      # 그 판을 찾는 것
    if who.endswith("- topic"):
        s += 2.5
    elif "official" in who or "vevo" in who or e.get("channel_is_verified"):
        s += 1.5
    if re.search(r"official|m\s*/?\s*v\b|공식|뮤직비디오", title):
        s += 1.0
    words = [w for w in (key(x) for x in q.split()) if w]
    if words:
        have = key(title + " " + who)
        s += 3.0 * sum(1 for w in words if w in have) / len(words)
    dur = e.get("duration")
    if dur and not 60 <= dur <= 600:
        s -= 3.0
    if e.get("live_status") in ("is_live", "is_upcoming"):
        s -= 10
    return s


def best(rows: list[dict], songs: list[dict], query: str) -> Optional[str]:
    """rows: 유튜브 검색, songs: 유튜브 뮤직의 '노래' 검색. 둘 다에 있으면 원곡일 가능성이 큼."""
    ids = [e["id"] for e in songs[:3]]
    ranked = sorted(((score(e, query, i) + (2.5 if e["id"] in ids else 0), -i, e["id"]) for i, e in enumerate(rows)), reverse=True)
    if ranked and ranked[0][0] > 0:
        return ranked[0][2]
    if ids:                                     # 유튜브에는 다른 판만 나옴: 유튜브 뮤직이 원곡으로 아는 것
        return ids[0]
    return ranked[0][2] if ranked else None


def find_song(query: str) -> Optional[str]:
    """검색어 → 원곡으로 보이는 영상 주소. 둘 다 못 찾으면 None."""
    with ThreadPoolExecutor(2) as pool:
        a = pool.submit(flat, f"ytsearch8:{query}", 8)
        b = pool.submit(flat, "https://music.youtube.com/search?q=" + urllib.parse.quote(query) + "#songs", 3)

        def got(job):
            try:
                return job.result()
            except Exception:
                return []
        vid = best(got(a), got(b), query)
    return f"https://www.youtube.com/watch?v={vid}" if vid else None


def in_order(rows: list[dict], songs: list[dict], query: str) -> list[dict]:
    """검색 화면에 보일 차례. 맨 위는 대기열 칸이 고르는 바로 그 곡(best). 못 트는 것(방송 중, 지운 영상)은 뺌."""
    ids, known = [e["id"] for e in songs[:3]], {e["id"] for e in rows}
    every = [(i, e) for i, e in enumerate(rows)] + [(0, e) for e in songs[:3] if e["id"] not in known]
    first = best(rows[:8], songs, query)
    every.sort(key=lambda x: (x[1]["id"] == first, score(x[1], query, x[0]) + (2.5 if x[1]["id"] in ids else 0)), reverse=True)
    return list({e["id"]: e for _, e in every if e.get("title") and e.get("live_status") not in ("is_live", "is_upcoming")
                 and e["title"] not in ("[Private video]", "[Deleted video]")}.values())


def find_many(query: str, limit: int = 20) -> list[dict]:
    """검색어 → 보여 줄 곡들. 작업 스레드에서 부름. 유튜브가 대답하지 않으면 예외."""
    pool, end = ThreadPoolExecutor(2), time.monotonic() + FIND_WAIT_S
    a = pool.submit(flat, f"ytsearch{limit}:{query}", limit, extractor_retries=1)
    b = pool.submit(flat, "https://music.youtube.com/search?q=" + urllib.parse.quote(query) + "#songs", 3, extractor_retries=1)
    pool.shutdown(wait=False)

    def got(job, seconds):
        wait([job], max(0.0, seconds))
        return job.result() if job.done() and not job.exception() else None
    rows = got(a, FIND_WAIT_S)
    songs = got(b, end - time.monotonic() if rows is None else SONGS_WAIT_S)
    if rows is None and not songs:
        raise (a.exception() if a.done() else None) or TimeoutError()
    return [{"url": f"https://www.youtube.com/watch?v={e['id']}", "title": str(e["title"])[:200], "duration_ms": int((e.get("duration") or 0) * 1000),
             "artist": re.sub(r"\s+-\s+Topic$", "", str(e.get("channel") or e.get("uploader") or ""))[:200]} for e in in_order(rows or [], songs or [], query)]


def spotify_query(url: str) -> Optional[str]:
    """스포티파이 곡 링크 → 검색어(가수와 제목). 소리는 스포티파이에서 받지 않고 유튜브에서 같은 곡을 찾음.
    스포티파이 링크가 아니면 None, 곡이 아닌 링크면 ValueError."""
    m = SPOTIFY.match(url.strip())
    if not m:
        return None
    if m[1] != "track":
        raise ValueError("스포티파이는 곡 하나 링크만 돼요.")
    page = f"https://open.spotify.com/track/{m[2]}"
    title = artist = ""
    try:
        text = get_text(page)
        tag = {k: html.unescape(v) for k, v in re.findall(r'<meta property="og:(title|description)" content="([^"]*)"', text)}
        title, parts = tag.get("title", ""), [p.strip() for p in tag.get("description", "").split("·")]
        artist = next((p for p in parts if p and p.casefold() not in ("song", "곡") and not p.startswith("Listen to")), "") if len(parts) > 1 else ""
    except Exception:
        pass
    if not title:
        title = str(get_json("https://open.spotify.com/oembed?url=" + urllib.parse.quote(page, safe="")).get("title") or "")
    if not title:
        raise ValueError("스포티파이에서 곡 이름을 읽지 못했어요.")
    return joined(f"{artist} {title}".strip())


def mix(video: str, limit: int = 25) -> list[dict]:
    """유튜브가 그 곡에서 이어지는 곡으로 만든 믹스의 앞쪽 곡."""
    if not VIDEO_ID.match(video):
        return []
    return flat(f"https://www.youtube.com/watch?v={video}&list=RD{video}", limit, noplaylist=False)
