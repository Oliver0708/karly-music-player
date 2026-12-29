"""채팅에 올린 곡 링크를 커버 카드로. 유튜브와 사운드클라우드의 '한 곡' 링크만이고, 나머지(재생목록, 채널, 다른 사이트)는 그대로 링크.

제목과 올린 사람은 받는 사람의 앱이 그 사이트의 공개 안내 창구(oEmbed)에 직접 물어봄. 묻는 곳은 정해 둔 두 곳뿐이고,
보내는 것은 그 곡의 주소뿐. 보낸 사람이 글에 적은 제목은 믿지 않음(다른 곡 이름으로 속이지 못하게). 칼리는 글만 전하고 관여하지 않음.
설정의 '채팅 링크 미리보기'를 끄면 아무것도 묻지 않고, 카드도 없음(신청곡만 글에 적힌 이름으로, 커버 없이).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import urllib.parse
from typing import Callable, Optional

from . import media
from .net import get_text, read_link
from .previews import URL_RE
from .titles import joined

log = logging.getLogger("karly.cards")
MAX = 3                             # 글 하나에 카드로 보일 곡
KEEP = 300
MISS_S = 60.0                       # 못 물어본 곡은 이만큼 뒤에 다시
ASK = {"yt": "https://www.youtube.com/oembed?format=json&url=", "sc": "https://soundcloud.com/oembed?format=json&url="}
SC_SONG = re.compile(r"/([\w-]{1,100})/([\w-]{1,200})/?")
SC_NOT = {"you", "discover", "stream", "search", "charts", "upload", "settings", "messages", "notifications", "pages", "tags", "people", "feed", "terms-of-use", "jobs", "popular", "player"}
SC_TAB = {"sets", "tracks", "albums", "reposts", "likes", "followers", "following", "popular-tracks", "comments", "spotlight"}


def song_url(url: str) -> str:
    """곡 하나의 링크면 군더더기(list, start_radio, si 같은 것)를 뗀 주소. 곡이 아니면 빈 글."""
    clean, host = read_link(url, media.MUSIC_SITES)
    if not clean:
        return ""
    vid = media.video_id(clean) if host.endswith(("youtube.com", "youtu.be")) else ""
    if vid:
        return f"https://www.youtube.com/watch?v={vid}"
    m = SC_SONG.fullmatch(urllib.parse.urlsplit(clean).path) if host in ("soundcloud.com", "www.soundcloud.com", "m.soundcloud.com") else None
    return f"https://soundcloud.com/{m[1]}/{m[2]}" if m and m[1].lower() not in SC_NOT and m[2].lower() not in SC_TAB else ""


def find(text: str) -> list[tuple[str, str]]:
    """글 속의 곡 링크: (글에 적힌 그대로, 정리한 주소). 같은 곡은 한 번, 앞에서부터 MAX개."""
    out: list[tuple[str, str]] = []
    for m in URL_RE.finditer(text or ""):
        raw = m.group(0).rstrip(").,!?")
        url = song_url(raw)
        if url and all(url != u for _, u in out):
            out.append((raw, url))
    return out[:MAX]


def _flat(s: str) -> str:
    return " ".join(str(s or "").split())


def rest(text: str, songs: list[dict]) -> str:
    """카드로 보인 링크를 뺀 나머지 글. 남은 것이 '링크 복사'가 붙인 곡 이름 줄뿐이면 빈 글(카드가 이미 말함)."""
    for s in songs:
        text = text.replace(s["raw"], " ")
    left = "\n".join(filter(None, (_flat(x) for x in text.split("\n"))))
    for s in songs:
        name, one = _flat(s.get("title")), _flat(left)
        if name and (one == name or one.startswith(name + " · ") and "\n" not in left and len(one) <= len(name) + 200):
            return ""
    return left


def named(text: str) -> dict:
    """신청 글에 적힌 곡 이름. 곡의 진짜 이름을 못 물어봤을 때만 씀."""
    line = _flat(URL_RE.sub(" ", text)).removeprefix("신청곡").lstrip(": ")
    title, _, artist = line.partition(" · ")
    return {"title": title[:200] or "신청곡", "artist": artist[:200], "thumb": "", "duration_ms": 0}


def _ask(url: str) -> Optional[dict]:
    """작업 스레드에서. 없거나 못 보는 곡이면 None(그대로 링크), 인터넷이 안 되면 예외."""
    kind = "sc" if "soundcloud.com" in url else "yt"
    d = json.loads(get_text(ASK[kind] + urllib.parse.quote(url, safe=""), 6.0, 64 * 1024))
    title, who = _flat(joined(str(d.get("title") or "")))[:200], _flat(joined(str(d.get("author_name") or "")))[:200]
    if kind == "sc" and who and title.endswith(f" by {who}"):
        title = title[:-len(who) - 4]
    if not title:
        return None
    who = who[:-8] if who.endswith(" - Topic") else who                     # 유튜브가 저절로 만든 가수 채널
    thumb = str(d.get("thumbnail_url") or "") if kind == "sc" else ""       # 유튜브는 영상 번호로 앱이 스스로 앎
    return {"title": title, "artist": who, "thumb": thumb if thumb.startswith("https://") else ""}


class Cards:
    def __init__(self, known: Callable[[str], int], ask: Callable[[str], Optional[dict]] = _ask) -> None:
        self.known, self.ask = known, ask                   # known: 주소 → 이 앱이 이미 아는 길이(ms), 모르면 0
        self._memo: dict[str, Optional[dict]] = {}
        self._miss: dict[str, float] = {}
        self._jobs: dict[str, asyncio.Task] = {}

    async def look(self, url: str) -> Optional[dict]:
        """곡 하나의 카드. 여럿이 같이 물어도 한 번만 물음."""
        if url not in self._memo:
            if self._miss.get(url, 0) > time.monotonic():
                return None
            job = self._jobs.get(url)
            if job is None:
                job = self._jobs[url] = asyncio.ensure_future(self._get(url))
                job.add_done_callback(lambda _: self._jobs.pop(url, None))
            await asyncio.shield(job)
        got = self._memo.get(url)
        return {**got, "url": url, "duration_ms": self.known(url)} if got else None

    async def _get(self, url: str) -> None:
        try:
            got = await asyncio.to_thread(self.ask, url)
        except Exception as e:                              # 지워졌거나 비공개인 곡, 인터넷이 끊김
            log.info("card not found: %s", type(e).__name__)
            if len(self._miss) > KEEP:
                self._miss.clear()
            self._miss[url] = time.monotonic() + MISS_S
            return
        while len(self._memo) >= KEEP:
            self._memo.pop(next(iter(self._memo)))
        self._memo[url] = got
