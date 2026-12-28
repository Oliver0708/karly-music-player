"""곡의 장르 찾기(애플의 iTunes Search API, https://performance-partners.apple.com/search-api). 로그인이나 키가 필요 없음.

보내는 것은 곡 이름과 가수뿐입니다. 답은 plays.json에 적어 두어 같은 곡은 다시 묻지 않습니다.
1분에 20번까지만 받아 주는 곳이라 core가 한참씩 쉬며 하나씩 묻고, 안 되면 오래 쉽니다. 음악 재생과는 따로 돕니다.
"""
from __future__ import annotations

import logging
import re
import unicodedata
import urllib.error
import urllib.parse
from collections import Counter
from functools import lru_cache
from typing import Optional

from .net import get_json
from .titles import _BRACKET, channel_artist, guesses, key, outside

log = logging.getLogger("karly.genres")
API = "https://itunes.apple.com/search?"
STORE = "US"                        # 미국 스토어: 한국, 일본, 해외 곡이 다 나옴. 한국 스토어(KR)는 곡을 하나도 안 돌려줌(2026년 12월에 재 봄).
                                    # 바꾸면 그 전에 못 찾은 곡을 plays.py가 한 번 다시 물어봄
LONG_MS = 15 * 60_000               # 이보다 길면 여러 곡 모음이라 묻지 않음
NEAR_MS, FAR_MS = 3000, 20_000
# 애플이 쓰는 이름 → 화면에 보이는 목록 이름. 앞에서부터 먼저 맞는 것. 여기 없는 이름은 그대로 보임
GROUPS = (
    ("케이팝", ("k-pop", "korean pop", "가요", "케이팝")),
    ("힙합", ("hip-hop", "hip hop", "rap", "힙합", "랩")),
    ("알앤비·소울", ("r&b", "soul", "funk", "disco", "motown", "알앤비", "소울")),
    ("인디", ("indie", "alternative", "new wave", "인디", "얼터너티브")),
    ("포크·어쿠스틱", ("folk", "singer/", "acoustic", "포크", "싱어송라이터")),
    ("제이팝", ("j-pop", "japanese pop", "kayokyoku", "enka", "제이팝", "일본")),
    ("애니", ("anime", "애니")),
    ("OST", ("soundtrack", "original score", "musicals", "disney", "사운드트랙")),
    ("캐럴", ("holiday", "christmas", "캐럴", "크리스마스")),
    ("코미디", ("comedy", "novelty", "코미디")),
    ("트로트", ("trot", "트로트")),
    ("발라드", ("ballad", "발라드")),
    ("댄스·전자음악", ("dance", "electronic", "house", "techno", "trance", "dubstep", "ambient", "댄스", "일렉트로")),
    ("록", ("rock", "metal", "punk", "grunge", "록", "메탈")),
    ("재즈", ("jazz", "blues", "bossa nova", "재즈", "블루스")),
    ("클래식", ("classical", "orchestral", "opera", "piano", "클래식")),
    ("연주곡", ("instrumental", "new age", "easy listening", "뉴에이지")),
    ("팝", ("pop", "vocal", "adult contemporary", "팝")),
)


COVER = "커버"
NAMES = (*(name for name, _ in GROUPS), COVER)      # 직접 옮길 수 있는 목록

# 제목에 또렷하게 적힌 것. 애플은 한국 곡을 거의 다 K-Pop으로 돌려줘서 이것이 먼저임.
# 보통 제목에 든 낱말(Run for Cover, Cover Girl, Lost)과 헷갈리지 않게, 괄호 안이거나 "Cover by"처럼 뜻이 하나인 모양만 봄
_COVER_IN = re.compile(r"^(?:.*[\s\-/|:·])?cover(?:ed)?(?:\s+by\b.*|\s+ver(?:sion)?\.?|\s*곡)?$|커버\s*(?:곡|송|버전|ver(?:sion)?\.?|by\b.*)?$|불러\s?(?:보았|봤)다", re.I)
_COVER_ANY = re.compile(r"\bcover\s+by\s|[|/]\s*covered\s+by\s|(?<=\S)\s커버(?:곡|송)?\s*$|歌ってみた", re.I)
_NOT_COVER = re.compile(r"\b(?:album|book|magazine|single|front|back|under|no|for|and|take|the|a|dance|choreo\w*)\s+cover|(?:앨범|북|책|표지|이불|댄스|안무)\s*커버|커버\s*댄스", re.I)      # 춤 커버는 소리가 원곡임
_OST = re.compile(r"(?<![A-Za-z])(?:OST|O\.S\.T\.?)(?![A-Za-z])|(?i:\boriginal\s+sound\s?track\b|\bost\s*(?:part|pt|vol)\b|오리지널\s*사운드\s?트랙)")


@lru_cache(2000)
def marked(title: str) -> str:
    """제목만 보고 아는 목록: 커버, OST. 아니면 빈 글. 둘 다 적혀 있으면 부른 사람이 다른 것이라 커버."""
    t = unicodedata.normalize("NFKC", title or "")
    if not _NOT_COVER.search(t) and (any(_COVER_IN.search(b[1:-1].strip()) for b in _BRACKET.findall(t)) or _COVER_ANY.search(_BRACKET.sub(" ", t))):
        return COVER
    return "OST" if _OST.search(t) else ""


def group(genre: str) -> str:
    g = genre.casefold().strip()
    return next((name for name, words in GROUPS if any(w in g for w in words)), genre.strip()) if g else ""


def terms(song: dict) -> list[tuple[str, str]]:
    """물어볼 (가수, 곡 이름), 그럴듯한 것부터. 모음 영상처럼 물을 것이 없으면 빈 목록."""
    if song.get("duration_ms", 0) > LONG_MS:
        return []
    return [(a, t) for a, t in guesses(song.get("title", ""), song.get("artist", "")) if key(t)][:3]


def choose(rows, song: dict, artist: str, title: str) -> str:
    """답 가운데 이 곡의 장르. 곡이 없으면 같은 가수의 다른 곡이 둘 이상이고 절반 넘게 같은 장르일 때 그것. 아니면 빈 글(엉뚱한 장르보다 나음)."""
    whole, want = key(song.get("title", "") + song.get("artist", "")), key(title)
    who_all = [w for w in (key(artist), key(channel_artist(song.get("artist", "")))) if w]
    best, others = None, Counter()
    for i, r in enumerate(rows if isinstance(rows, list) else []):
        if not isinstance(r, dict) or not isinstance(r.get("primaryGenreName"), str) or not r["primaryGenreName"].strip():
            continue
        genre, who = r["primaryGenreName"].strip(), key(str(r.get("artistName") or ""))
        full = str(r.get("trackName") or "")
        names = {key(full), key(outside(full))} - {""}
        mine = who in who_all or (len(who) > 1 and (who in whole or any(len(w) > 1 and (w in who or who in w) for w in who_all)))      # 한 글자 이름(비, U)은 똑같을 때만
        if who in who_all:
            others[genre] += 1
        same = want in names
        if not names or not (same or any((len(n) > 1 and n in whole) or (len(want) > 1 and want in n) for n in names)):
            continue
        ms, dur = r.get("trackTimeMillis"), song.get("duration_ms", 0)
        diff = abs(ms - dur) if isinstance(ms, (int, float)) and dur else FAR_MS
        # 가수 이름이 다르게 적혀 있어도(IU, 아이유) 가수까지 넣어 찾은 답이면, 곡 이름이 같거나 길이가 비슷할 때 믿음
        if not mine and not (diff <= NEAR_MS or (artist and same and diff <= FAR_MS)):
            continue
        rank = (mine, same, -min(diff, FAR_MS), -i)
        if best is None or rank > best[0]:
            best = (rank, genre)
    if best:
        return best[1]
    genre, n = others.most_common(1)[0] if others else ("", 0)
    return genre if n >= 2 and n * 2 > sum(others.values()) else ""


def ask(song: dict, artist: str, title: str) -> str:
    """한 번 물어봄. 작업 스레드에서 부름. 모르면 빈 글, 서비스가 안 되면 예외."""
    q = {"term": f"{artist} {title}".strip()[:200], "country": STORE, "media": "music", "entity": "song", "limit": 10}
    try:
        d = get_json(API + urllib.parse.urlencode(q))
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            return ""
        raise
    rows = d.get("results") if isinstance(d, dict) else None
    found = choose(rows, song, artist, title)
    log.info("genre: %s results, %s", len(rows) if isinstance(rows, list) else "no", "matched" if found else "not matched")     # 곡 이름은 안 적음
    return found
