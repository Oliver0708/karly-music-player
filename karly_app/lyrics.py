"""가사(LRCLIB, https://lrclib.net): 곡 이름, 가수, 길이로 시간이 붙은 가사를 찾음. 로그인이나 키가 필요 없음.

찾은 가사는 캐시에 200곡까지만 두고, 곡마다 맞춘 싱크는 설정 폴더에 숫자만 둡니다. 둘 다 앱을 지울 때 같이 지워집니다.

LRCLIB의 시간은 음반에 실린 노래의 시간입니다. 뮤직비디오는 앞이나 가운데에 이야기가 끼어 있기도 해서, 음악이 아닌 구간(sponsor)을
알면 그만큼 뒤로 옮겨 '영상 안의 시간'으로 바꿉니다. 그래서 그 구간을 건너뛰든 안 건너뛰든 맞습니다.
모르면 글부터 시간 없이 보이고, 같은 노래의 음원을 유튜브에서 찾아 두 소리를 견줘(fit) 시간을 옮깁니다(by_sound). 확실하지 않으면 글만 둡니다.

같은 제목과 길이로 한국어판과 일본어판이 같이 올라와 있는 노래가 많아서, 어느 말로 부른 것인지도 봅니다(wanted, pick).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
from dataclasses import replace
from pathlib import Path
from typing import Optional

from . import fit, media, paths, search as songs
from .media import Track, video_id
from .net import get_json
from .timeline import Timeline, clean_skips
from .titles import channel_artist, clean, guesses, inside, joined, key, outside

log = logging.getLogger("karly.lyrics")
API = "https://lrclib.net/api/"
KEEP_SONGS = 200
MISS_S = 86400                      # 못 찾은 곡은 하루 뒤에 다시 물어봄
NEAR_MS, FAR_MS = 3000, 8000      # 길이 차이: 이 안이면 같은 녹음, 이 밖이면 다른 판(라이브, 편집본)
SYNC_KEEP, SYNC_MAX_MS = 500, 60_000
FOUND_BY = 4                        # 찾는 방법이 바뀔 때마다 올림. 말이 안 맞아 보이는 옛 캐시와 못 찾았던 곡만 다시 찾음
MORE_TRIES = 4                      # 아무것도 못 찾았을 때 더 물어보는 수
UNFIT_S = 30 * 86400                # 소리를 견줘 봤는데 모르겠던 곡은 한 달 뒤에 다시
FIT_REST_S = 1800                   # 유튜브나 인터넷 때문에 못 견준 곡은 이만큼 뒤에 다시
_TIME = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")


def song_key(t: Track) -> str:
    """곡을 알아보는 이름. 유튜브는 영상 ID, 내 PC 파일은 가수, 제목, 길이(파일을 옮겨도 같게)."""
    vid = video_id(t.page_url) if t.kind == "web" else ""
    return vid or hashlib.sha1(f"{t.page_url if t.kind == 'web' else ''}|{key(t.artist)}|{key(t.title)}|{t.duration_ms // 1000}".encode()).hexdigest()[:20]


def parse(text: str) -> list[list]:
    """LRC → [[ms, 글], …]. 한 줄에 시간이 여러 개면 그만큼 되풀이. 빈 줄은 간주라 그대로 둠."""
    out, shift = [], 0
    m = re.search(r"\[offset:\s*([+-]?\d+)\s*\]", text or "", re.I)
    if m:
        shift = -int(m[1])
    for line in joined(text or "").splitlines():
        stamps = list(_TIME.finditer(line))
        if not stamps:
            continue
        words = re.sub(r"<\d+:\d+(?:\.\d+)?>", "", _TIME.sub("", line)).strip()
        for s in stamps:
            frac = (s[3] or "0").ljust(3, "0")[:3]
            out.append([max(0, (int(s[1]) * 60 + int(s[2])) * 1000 + int(frac) + shift), words[:300]])
    out.sort(key=lambda x: x[0])
    return out[:2000]


def miss(row: dict, t: Track, cut_ms: int = 0) -> tuple[float, bool]:
    """이 가사의 길이가 곡과 얼마나 다른지(ms)와, 음악 아닌 구간(cut_ms)을 뺀 길이에 더 가까운지."""
    if not t.duration_ms or not row.get("duration"):
        return FAR_MS, False
    dur = float(row["duration"]) * 1000
    whole, music = abs(dur - t.duration_ms), abs(dur - (t.duration_ms - cut_ms))
    return (music, True) if cut_ms and music < whole else (whole, False)


# -------------------------------------------------------------------- 시간이 도중에 어긋난 가사
BEND_MS, COVER = 1500, 0.6          # 되풀이되는 두 줄의 사이가 이만큼 다르면 어긋난 것, 다른 가사가 같은 노래라고 볼 만큼 겹치는 글


def bent(lines: list) -> bool:
    """서비스에 올라온 가사 가운데 앞은 맞는데 뒤로 가며 시간이 어긋난 것. 후렴처럼 되풀이되는 두 줄의 사이는 늘 같아야 하는데 여러 곳에서 다르거나, 여러 줄을 ' / '로 욱여넣은 것.
    진짜 가사 516개 가운데 8개만 걸림. 확실한 것은 아니므로 더 나은 가사가 있을 때 바꾸고, 없으면 그대로 보이며 알려 주기만 함."""
    rows, gaps = [(ms, key(x)) for ms, x in lines if x], {}
    for (a, x), (b, y) in zip(rows, rows[1:]):
        if x and x != y:
            gaps.setdefault((x, y), []).append(b - a)
    twice = [g for g in gaps.values() if len(g) > 1]
    bad = sum(max(g) - min(g) > BEND_MS for g in twice)
    return bad >= 2 and bad >= len(twice) * 0.4 or sum(" / " in x for _, x in lines) >= 3


def shares(lines: list, other: list) -> float:
    """lines의 글이 other에도 얼마나 있는지(0~1). 줄을 나눈 자리가 달라도 됨."""
    text = "".join(key(x) for _, x in other)
    mine = [p for _, x in lines for p in map(key, x.split(" / ")) if p]
    return sum(len(p) for p in mine if p in text) / max(1, sum(map(len, mine)))


def straighter(r: dict, pool: list, t: Track, cut_ms: int) -> dict:
    """고른 가사가 도중에 어긋난 것이면 같은 노래의 멀쩡한 가사로. 먼저 찾아 둔 것에서, 없으면 같은 음반에서 한 번 더(제목이 영어로 올라와 있을 때가 많음). 없으면 그대로."""
    mine = parse(r["syncedLyrics"])
    if not bent(mine):
        return r

    def best(rows) -> Optional[dict]:
        ok = [x for x in rows if x is not r and miss(x, t, cut_ms)[0] <= NEAR_MS and not bent(other := parse(str(x.get("syncedLyrics") or ""))) and len(other) >= 8 and shares(mine, other) >= COVER]
        return min(ok, key=lambda x: miss(x, t, cut_ms)[0], default=None)
    found = best([c[2] for c in pool if c[4]])
    who, album = str(r.get("artistName") or ""), str(r.get("albumName") or "")
    if not found and who and album:
        try:
            rows = get_json(API + "search?" + urllib.parse.urlencode({"q": f"{who} {album}"}))
        except (OSError, ValueError):
            rows = []
        found = best([x for x in rows if isinstance(x, dict) and key(x.get("artistName") or "") == key(who)] if isinstance(rows, list) else [])
    return found or r


# -------------------------------------------------------------------- 어느 말로 부른 노래인지
_KANA, _HANGUL, _HAN = r"[\u3041-\u3096\u30a1-\u30fa]", r"[\uac00-\ud7a3\u3131-\u318e]", r"[\u3400-\u4dbf\u4e00-\u9fff]"
_CJK = "\u3041-\u30fa\u3400-\u4dbf\u4e00-\u9fff"
_WORDS = re.compile(r"[a-z']+")
_ENGLISH = set("the you and i i'm it it's my me to a in of on that your we be don't is for with all so no this like know what just".split())
_VER = r"(?:\W*(?:ver|version|edition|판|버전|バージョン)\b|\s*(?:版|버전))"
_MARK = {"ja": re.compile(rf"\b(?:japanese|japan|jpn?)\b{_VER}|일본(?:어)?{_VER}|日本語{_VER}", re.I), "ko": re.compile(rf"\b(?:korean|kor|kr)\b{_VER}|한국어{_VER}|韓国語{_VER}", re.I),
         "en": re.compile(rf"\b(?:english|eng)\b{_VER}|영어{_VER}|英語{_VER}", re.I), "zh": re.compile(rf"\b(?:chinese|chn|mandarin)\b{_VER}|중국어{_VER}|(?:中文|国语|國語|中国語){_VER}", re.I)}


def tongue(text: str) -> str:
    """가사가 어느 말인지: ko, ja, zh, en, 그 밖(la: 소리 나는 대로 로마자로 적은 것도 여기). 한국 노래에는 영어가 많이 섞이므로 한글이 조금만 있어도 ko."""
    n = {k: len(re.findall(p, text)) for k, p in (("ko", _HANGUL), ("ja", _KANA), ("zh", _HAN))}
    latin = len(re.findall(r"[^\W\d_]", text)) - sum(n.values())
    whole = max(1, latin + sum(n.values()))
    if max(n["ko"], n["ja"]) >= whole * 0.08:
        return "ko" if n["ko"] >= n["ja"] else "ja"
    if n["zh"] >= whole * 0.3:
        return "zh"
    words = _WORDS.findall(text.lower().replace("’", "'"))
    return "en" if sum(w in _ENGLISH for w in words) >= max(1, len(words) * 0.12) else "la"


def wanted(t: Track) -> tuple[str, int]:
    """이 곡에서 먼저 볼 말과 얼마나 확실한지(3: 어느 말 판인지 제목에 적힘, 2: 곡 이름이 그 말, 1: 가수나 채널이 그 말). 모르면 ("", 0)."""
    for lang, mark in _MARK.items():
        if mark.search(f"{t.title} {t.album}"):
            return lang, 3
    title = clean(t.title)
    name = guesses(t.title, t.artist)[0][1] if title else ""
    name = outside(name) or name
    has = lambda p, s: bool(re.search(p, s))
    if has(_HANGUL, name) and not has(_KANA, name):
        return "ko", 2
    if has(_KANA, title):
        return "ja", 2
    if has(_HAN, name) and not has(_HANGUL, name):
        return "han", 2                             # 한자만 있는 이름: 일본 노래일 수도, 중국 노래일 수도
    if re.search(r"\bjapan\b|日本", t.artist, re.I) or has(_KANA, t.artist):
        return "ja", 1                              # 'TWICE JAPAN OFFICIAL' 같은 채널
    return ("ko", 1) if has(_HANGUL, title + t.artist + t.album) else ("", 0)


def fits(lang: str, want: str) -> bool:
    return lang in ("ja", "zh") if want == "han" else lang == want


def pick(pool: list[tuple], t: Track) -> tuple[Optional[dict], bool]:
    """찾아 둔 것(rated의 답) 가운데 하나와, 더 찾아볼 것 없이 이것이면 되는지."""
    if not pool:
        return None, False
    pool = [c for c in pool if c[4]] or pool         # 가수까지 맞는 것이 있으면 그 안에서만: 제목이 같은 다른 노래가 말만 맞다고 뽑히지 않게
    want, sure = wanted(t)
    count = {lang: sum(c[3] == lang for c in pool) for lang in {c[3] for c in pool}}
    best = lambda ok: min((c for c in pool if ok(c[3])), key=lambda c: c[0], default=None)
    right = best(lambda lang: fits(lang, want)) if want else None
    if sure == 3:
        return (right[2], True) if right else (None, False)              # 일본어판이라고 적힌 곡에 한국어 가사는 확실히 틀린 것
    if right and count[right[3]] * (12 if sure == 2 else 4) >= max(count.values()):      # 영어 노래에 하나 끼어 있는 한국어 번역은 안 고름
        return right[2], True
    first = best(lambda lang: True)
    if want:                                        # 그 말의 가사가 없음: 가장 많이 올라온 말이 보통 원래 부른 말
        most = max(count, key=lambda lang: (count[lang], lang not in ("ja", "zh")))
        return best(lambda lang: lang == most)[2], False
    if first[3] in ("ja", "zh", "la") and "ko" in count:                 # 제목만으로는 모름: 길이가 비슷하면 한국어부터
        ko = best(lambda lang: lang == "ko")
        if count["ko"] * 2 >= count[first[3]] and ko[1] <= first[1] + 2500:
            return ko[2], True
    return first[2], first[3] in ("ko", "en")


def plain_lines(text) -> list[str]:
    """시간 없는 가사 → 줄. 빈 줄은 하나로."""
    out: list[str] = []
    for line in joined(str(text or "")).splitlines():
        line = _TIME.sub("", line).strip()[:300]
        if line or (out and out[-1]):
            out.append(line)
    while out and not out[-1]:
        out.pop()
    return out[:500]


def words_of(r: dict, kind: str) -> str:
    """이 답에서 kind(syncedLyrics, plainLyrics, instrumental)의 글. 시간 붙은 것이 있으면 plain으로는 안 셈."""
    if kind == "instrumental":
        return "" if r.get("syncedLyrics") or r.get("plainLyrics") or r.get("instrumental") is not True else "♪"
    return "" if kind == "plainLyrics" and r.get("syncedLyrics") else str(r.get(kind) or "")


def same_who(who: str, whole: str, artist: str, t: Track) -> bool:
    return bool(who) and (who in whole or any(w and (w in who or who in w) for w in (key(artist), key(channel_artist(t.artist)))))


# -------------------------------------------------------------------- 길이가 다른 영상 (뮤직비디오)
_OTHER = re.compile(r"메들리|medley|노래\s*모음|파트\s*모음|하이라이트|highlight|preview|미리\s*듣기|개사|parody|패러디|speed\s*up|배속|mashup|매시업|\bacoustic\b|어쿠스틱", re.I)
_KIND = re.compile(r"\bver\b|version|버전|버젼|\bedit\b", re.I)      # 영상 제목에 있으면 괜찮고(드라마 버전 뮤비), 가사 쪽에만 있으면 다른 판
SUNG = {"live", "라이브"}             # 글은 같지만 소리는 다름: 글만 보임


def odd_words(text: str) -> set[str]:
    """원곡 그대로가 아닐 때 붙는 말: 커버, 리믹스, 반주, 모음, 어떤 버전."""
    low = joined(text).casefold()
    return {w for w in songs.NOT_ORIGINAL if songs._has(low, w)} | {m[0].casefold() for m in _OTHER.finditer(low)}


def names_of(name: str) -> set[str]:
    """곡 이름 하나를 견줄 모양들: 'Hug Me (안아줘)' → 그대로, 괄호 밖, 괄호 안."""
    parts = (name, clean(name), outside(name), clean(outside(name)), inside(name), clean(inside(name)))
    return {k for k in map(key, parts) if len(k) >= 2 or k and k == key(name)}


def longer(rows: list, t: Track, tries: list) -> tuple[list[dict], bool]:
    """가수와 제목이 똑같은데 길이만 다른 가사. 제목이 조금 다른 것, 다른 판(라이브, 반주), 영상보다 한참 긴 것은 뺌.
    둘째는 소리를 견줘 볼 만한지: 가수가 다르게 적힌 것(바이브와 VIBE)까지 쳐서 시간 붙은 가사가 하나라도 있는지."""
    if not 60_000 <= t.duration_ms <= fit.MAX_MS or odd_words(t.title) - SUNG:
        return [], False
    whole, mine = key(t.title) + key(t.artist) + key(t.album), odd_words(t.title)
    names = set().union(*(names_of(n) for _, n in tries))
    kind, out, timed = bool(_KIND.search(t.title)), [], False
    for r in rows:
        name, sec = str(r.get("trackName") or r.get("name") or ""), r.get("duration")
        if (isinstance(sec, (int, float)) and 60 <= sec <= t.duration_ms / 1000 * 1.5 and names_of(name) & names and not odd_words(name) - mine
                and (kind or not _KIND.search(name))):
            timed = timed or bool(r.get("syncedLyrics"))
            if same_who(key(r.get("artistName") or ""), whole, tries[0][0], t):
                out.append(r)
    return out, timed and not mine


def rated(rows, t: Track, artist: str, title: str, cut_ms: int = 0, kind: str = "syncedLyrics") -> list[tuple]:
    """찾은 것 가운데 제목과 가수가 맞고 길이가 비슷한, 시간 붙은 가사만(엉뚱한 가사보다는 없는 게 나음). (점수, 길이 차이, 가사, 말, 가수도 맞는지)"""
    whole = key(t.title) + key(t.artist) + key(t.album)
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not words_of(r, kind):
            continue
        name, who = key(r.get("trackName") or r.get("name") or ""), key(r.get("artistName") or "")
        want = key(title)
        if not name or not (name in whole or (want and want in name)):
            continue
        near_who = same_who(who, whole, artist, t)
        diff = miss(r, t, cut_ms)[0]
        if diff > (FAR_MS if near_who else NEAR_MS):
            continue
        out.append((diff - (4000 if near_who else 0) - (1000 if name == want else 0), diff, r, tongue(_TIME.sub(" ", words_of(r, kind))), near_who))
    return out


def choose(rows, t: Track, artist: str, title: str, cut_ms: int = 0) -> Optional[dict]:
    """찾은 것 가운데 이 곡의 시간 붙은 가사."""
    return pick(rated(rows, t, artist, title, cut_ms), t)[0]


def find(t: Track, cuts: list = ()) -> tuple[list[list], int]:
    """시간 붙은 가사 줄(없으면 빈 목록)과, 영상 시간으로 옮길 때 끼운 길이(안 옮겼으면 0). 서비스가 안 되면 예외."""
    return search(t, cuts)[:2]


def search(t: Track, cuts: list = ()) -> tuple[list[list], int, bool]:
    """find와 같고, 셋째는 끝까지 물어봤는지(도중에 서비스가 끊겼으면 False: 하나 찾아 둔 것을 쓰되 다음에 다시 봄)."""
    return look(t, cuts)[:3]


def more_tries(title: str, t: Track, asked: list) -> list[tuple]:
    """아무것도 못 찾았을 때 다르게 물어볼 것: 'A / B', 한글이나 영어 쪽 이름만, 그림 글자 없이, 곡 이름만. 이미 물은 것은 뺌."""
    out, seen = [], {(a.casefold(), n.casefold()) for a, n, q in asked if "q" not in q}      # 그림 글자만 다른 이름도 다시 물어볼 값이 있음
    tidy = lambda s: re.sub(r"\s+", " ", re.sub(r"[^\w\s'.,!?&+\-:]", " ", s)).strip(" -.,:")
    def add(a: str, n: str) -> None:
        a, n = tidy(a), tidy(n)
        if key(n) and (a.casefold(), n.casefold()) not in seen:
            seen.add((a.casefold(), n.casefold()))
            out.append((a, n, {"track_name": n, **({"artist_name": a} if a else {})}))
    who, name = asked[0][0], asked[0][1]
    halves = [p.strip() for p in clean(title).split(" / ")]
    if len(halves) == 2 and " - " not in title:
        add(*halves)
    glued = [p.strip() for p in re.sub(rf"[{_CJK}]+", " ", clean(title)).split("-")]
    if len(glued) == 2 and " " in "".join(glued) and " - " not in title and re.search(r"[A-Za-z]", glued[0]):      # 'Taylor Swift-Blank Space 中文字幕'
        add(*glued)
    add(who, name)                                  # 그림 글자를 뺀 이름
    for part in (lambda s: " ".join(re.findall(rf"(?:{_HANGUL}[\d\s]*)+", s)), lambda s: " ".join(re.findall(r"[A-Za-z][\w'’.&-]*", s))):
        a, n = part(who), part(name)
        if key(n) and key(n) != key(name) and len(key(n)) >= 2:
            add(a or who, n)
        elif key(a) and key(a) != key(who):
            add(a, name)
    add("", name)
    return out[:MORE_TRIES]


def sure_of(rows: list[tuple], t: Track, title: str) -> list[tuple]:
    """더 물어본 답은 까다롭게: 가수가 맞거나, 가수가 다르게 적혀 있어도(이무진과 Lee Mujin) 흔하지 않은 긴 제목이 똑같고 길이가 1.5초 안이고 그런 가수가 하나뿐일 때만."""
    close = [c for c in rows if not c[4] and t.duration_ms and c[1] <= 1500 and len(key(title)) >= 6 and key(c[2].get("trackName") or c[2].get("name") or "") == key(title)]
    alone = len({key(c[2].get("artistName") or "") for c in close}) == 1
    return [c for c in rows if c[4]] or (close if alone else [])


def abroad(t: Track, artist: str, title: str, cut_ms: int = 0, far: Optional[list] = None) -> Optional[dict]:
    """far: 길이가 같은 곡이 없으면 첫 곡의 이름으로 물어, 한국어 가사가 있기만 하면 여기 넣음(그 곡이 맞는지는 소리로 봄).
    한국 노래가 영어 제목으로만 올라와 있을 때(벚꽃 엔딩 → Cherry Blossom Ending): 애플에서 길이가 같은 곡의 영어 이름을 알아내 한 번 더. 이름과 가수가 똑같고, 길이가 가깝고, 한국어 가사일 때만."""
    if not t.duration_ms or not re.search(_HANGUL, title):
        return None
    try:
        rows = get_json("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": f"{artist} {title}".strip()[:200], "country": "US", "media": "music", "entity": "song", "limit": 10})).get("results")
    except (OSError, ValueError, AttributeError):
        return None
    names = []
    for x in rows if isinstance(rows, list) else []:
        if isinstance(x, dict) and min(abs((x.get("trackTimeMillis") or 0) - ms) for ms in (t.duration_ms, t.duration_ms - cut_ms)) <= NEAR_MS:
            who, name = str(x.get("artistName") or ""), str(x.get("trackName") or "")
            if key(who) and key(name) and not re.search(_HANGUL, name) and (who, name) not in names:
                names.append((who, name))
    loose = not names and far is not None and next((x for x in rows if isinstance(x, dict) and key(str(x.get("artistName") or "")) and key(str(x.get("trackName") or ""))
                                                    and 60_000 <= (x.get("trackTimeMillis") or 0) <= t.duration_ms * 1.5), None) if isinstance(rows, list) else None
    if loose:
        names = [(str(loose["artistName"]), str(loose["trackName"]))]
    for who, name in names[:2]:
        try:
            rows = get_json(API + "search?" + urllib.parse.urlencode({"track_name": name, "artist_name": who}))
        except (OSError, ValueError):
            return None
        if loose:
            far += [x for x in rows if isinstance(x, dict) and key(x.get("trackName") or "") == key(name) and key(x.get("artistName") or "") == key(who)
                    and tongue(_TIME.sub(" ", str(x.get("syncedLyrics") or ""))) == "ko"] if isinstance(rows, list) else []
            return None
        ok = [x for x in rows if isinstance(x, dict) and key(x.get("trackName") or "") == key(name) and key(x.get("artistName") or "") == key(who) and miss(x, t, cut_ms)[0] <= NEAR_MS
              and parse(str(x.get("syncedLyrics") or "")) and tongue(_TIME.sub(" ", x["syncedLyrics"])) == "ko"] if isinstance(rows, list) else []
        if ok:
            return min(ok, key=lambda x: (bent(parse(x["syncedLyrics"])), miss(x, t, cut_ms)[0]))
    return None


def look(t: Track, cuts: list = (), heard: Optional[dict] = None) -> tuple[list[list], int, bool, list[str], bool, bool]:
    """search에 더해, 시간 붙은 가사가 없을 때만 볼 것 둘: 시간 없는 가사의 줄, 연주곡인지. 같은 답에 들어 있어 더 묻지 않음.
    마지막은 소리를 견줘 볼 만한지(by_sound): 길이만 다른 가사가 있거나, 찾은 가사의 길이가 조금 달라 시간이 의심스러울 때.
    heard: 물어본 답을 적어 두는 곳. 여기 있는 것은 다시 묻지 않음."""
    cut_ms = sum(b - a for a, b in cuts)
    plain = t.title
    for mark in _MARK.values():                     # '… 일본어 버전'은 떼고 물음: 가사 쪽 이름에는 없을 때가 많음. 어느 판인지는 pick이 가림
        plain = mark.sub(" ", plain).strip(" -~")
    ask = [(a, n, {"track_name": n, **({"artist_name": a} if a else {})}) for a, n in guesses(plain, t.artist)[:5]]
    if ask:
        ask.append((ask[0][0], ask[0][1], {"q": f"{ask[0][0]} {ask[0][1]}".strip()}))
    spare: dict = {"plainLyrics": {}, "instrumental": {}}    # 가수까지 맞는 것만: 시간으로 확인할 수 없으니 더 까다롭게
    pool: dict = {}                                 # 답을 모아 둠: 처음 답에 일본어판만 있어도 다음 답의 한국어판을 놓치지 않게
    ripe: dict = {}
    r, whole, every, first = None, True, {}, [(a, n) for a, n, q in ask if "q" not in q]
    more = len(ask)
    for i, (artist, title, q) in enumerate(ask):    # 뒤에 more_tries가 붙을 수 있음
        try:
            url = API + "search?" + urllib.parse.urlencode(q)
            rows = heard[url] if heard is not None and url in heard else get_json(url)
            if heard is not None:
                heard[url] = rows
        except OSError as e:
            if isinstance(e, urllib.error.HTTPError) and e.code == 404:
                continue
            if not r:
                raise
            whole = False
            break
        every.update({x.get("id") or (i, n): x for n, x in enumerate(rows) if isinstance(x, dict)} if isinstance(rows, list) else {})
        near = rated(rows, t, artist, title, cut_ms)
        for c in near if i < more else sure_of(near, t, title):
            if parse(c[2]["syncedLyrics"]):
                k = c[2].get("id") or (c[2].get("artistName"), c[2].get("albumName"), c[2].get("duration"), c[2]["syncedLyrics"])
                pool[k] = min(pool.get(k, c), c, key=lambda x: x[0])
        for kind, kept in spare.items():
            for c in rated(rows, t, artist, title, cut_ms, kind):
                if c[4]:
                    kept[c[2].get("id") or len(kept)] = c
        ripe = {k: c for k, c in pool.items() if not early(c[2], t, cuts)}
        r, done = pick(list((ripe or pool).values()), t)
        if done and ripe:
            break
        if i == more - 1 and not r and not any(spare.values()):
            ask += more_tries(plain, t, ask)
    far, unsure = ([], False) if r or not first else longer(list(every.values()), t, first)
    if not r and ask and whole:
        named: list = []
        r = abroad(t, ask[0][0], ask[0][1], cut_ms, named if not far and not odd_words(t.title) and 60_000 <= t.duration_ms <= fit.MAX_MS else None)
        unsure = unsure or bool(named)
    if not r:
        text = pick(list(spare["plainLyrics"].values()), t)[0]
        plain = plain_lines(text["plainLyrics"]) if text else []
        if not plain and far:                       # 길이가 다른 영상: 시간은 모르지만 글은 같은 노래의 것
            text = pick([(miss(x, t, cut_ms)[0], miss(x, t, cut_ms)[0], x, tongue(_TIME.sub(" ", words)), True) for x in far if (words := str(x.get("plainLyrics") or x.get("syncedLyrics") or ""))], t)[0]
            plain = plain_lines(text.get("plainLyrics") or text.get("syncedLyrics")) if text else []
        return [], 0, whole, plain, bool(spare["instrumental"]) and not plain, unsure
    r = straighter(r, list((ripe or pool).values()), t, cut_ms)
    lines, moved = placed(r, t, cuts)
    return lines, moved, whole, [], False, bool(t.duration_ms and miss(r, t, cut_ms)[0] > NEAR_MS) and not odd_words(t.title)


def early(r: dict, t: Track, cuts: list) -> bool:
    """길이는 영상과 같다고 적혔는데 시간은 음반의 것인 가사: 음악이 아닌 앞부분에 벌써 첫 줄이 나옴(진짜로 있음: 라일락 뮤비). 다른 것이 있으면 그것을 씀."""
    if not cuts or cuts[0][0] > 1000 or miss(r, t, sum(b - a for a, b in cuts))[1]:
        return False
    return next((ms < cuts[0][1] - 1000 for ms, words in parse(r.get("syncedLyrics") or "") if words), False)


def originals(t: Track) -> list[str]:
    """같은 노래의 음원으로 보이는 유튜브 주소 둘까지: 유튜브 뮤직의 '노래' 가운데 이름이 이 제목에 들어 있는 것."""
    who, name = (guesses(t.title, t.artist) or [("", "")])[0]
    whole, mine, out = key(t.title), odd_words(t.title), []
    if not key(name):
        return []
    for e in songs.flat("https://music.youtube.com/search?q=" + urllib.parse.quote(f"{who} {name}".strip()[:150]) + "#songs", 5, extractor_retries=1):
        title = str(e.get("title") or "")
        if e["id"] != video_id(t.page_url) and not odd_words(title) - mine and (not _KIND.search(title) or _KIND.search(t.title)) and any(k in whole for k in names_of(title)):
            out.append(f"https://www.youtube.com/watch?v={e['id']}")
    return out[:2]


def by_sound(t: Track, heard: Optional[dict] = None, stop: Optional[threading.Event] = None) -> Optional[list]:
    """음원의 가사를 이 영상의 시간으로. 음원 길이에 맞는 가사를 찾고, 두 소리를 견줘 옮김. 확실하지 않으면 None, 인터넷이 안 되면 예외."""
    off = lambda: stop is not None and stop.is_set()
    mine = None
    for url in originals(t):
        if off():
            return None
        song, lines = media.from_web(url, False), []
        for title, artist in ((t.title, t.artist), (song.title, song.artist)):      # 이 제목으로, 없으면 음원에 적힌 이름으로
            lines, _, _, _, _, loose = look(Track(title, artist, t.album, song.duration_ms, kind="web", page_url=url), (), heard)
            if lines and not loose or off():
                break
            lines = []
        if not lines or off():                      # 그 음원의 가사도 없음
            continue
        if mine is None:
            own = media.get_ready(replace(t))
            sound = fit.pcm(own, stop)
            if sound is None:
                raise OSError("영상의 소리를 다 못 읽음")
            mine = fit.marks(sound)
        sound = fit.pcm(media.get_ready(song), stop)
        if off():
            return None
        if sound is None:
            raise OSError("음원의 소리를 다 못 읽음")
        got = fit.fit(lines, fit.marks(sound), mine)
        log.info("가사 시간 맞추기: %s", f"{len(got)}줄, 첫 줄이 {(got[0][0] - lines[0][0]) / 1000:+.1f}초" if got else "두 소리가 달라서 모름")
        if got:
            return got
    return None


def placed(r: dict, t: Track, cuts: list = ()) -> tuple[list[list], int]:
    """고른 가사의 줄을 이 곡의 시간으로. 음악 아닌 구간을 뺀 길이에 맞는 가사면 그만큼 옮김."""
    lines, cut_ms = parse(r.get("syncedLyrics") or ""), sum(b - a for a, b in cuts)
    if lines and miss(r, t, cut_ms)[1]:
        video = Timeline(0, 1.0, cuts)              # 음반 시간 → 영상 시간
        return [[video.at(ms), words] for ms, words in lines], cut_ms
    return lines, 0


def by_hand(title: str, artist: str, t: Track) -> list[dict]:
    """직접 찾기: 적은 이름으로 찾은 것을 거르지 않고. 시간 있는 것부터, 길이가 가까운 것부터. 서비스가 안 되면 예외."""
    title, artist = " ".join(title.split())[:120], " ".join(artist.split())[:80]
    found: dict = {}
    for q in ({"track_name": title, **({"artist_name": artist} if artist else {})}, {"q": f"{artist} {title}".strip()}):
        rows = get_json(API + "search?" + urllib.parse.urlencode(q))
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and type(r.get("id")) is int and (parse(str(r.get("syncedLyrics") or "")) or r.get("plainLyrics")):
                found.setdefault(r["id"], r)
        if len(found) >= 8:
            break
    odd = next((r for r in found.values() if r.get("syncedLyrics") and miss(r, t)[0] <= FAR_MS and bent(parse(r["syncedLyrics"]))), None)
    if odd and odd.get("albumName"):                # 시간이 어긋난 가사: 같은 음반에 다른 이름으로 올라온 같은 노래도
        try:
            for r in get_json(API + "search?" + urllib.parse.urlencode({"q": f"{odd.get('artistName') or ''} {odd['albumName']}".strip()})) or []:
                if isinstance(r, dict) and type(r.get("id")) is int and shares(parse(odd["syncedLyrics"]), parse(str(r.get("syncedLyrics") or ""))) >= COVER:
                    found.setdefault(r["id"], r)
        except (OSError, ValueError):
            pass
    return sorted(found.values(), key=lambda r: (not r.get("syncedLyrics"), bool(r.get("syncedLyrics")) and bent(parse(r["syncedLyrics"])), miss(r, t)[0] if t.duration_ms else 0))[:30]


def doubtful(lines: list, t: Track) -> bool:
    """전에 저장해 둔 가사의 말이 이 곡과 안 맞아 보이는지. 맞아 보이면 다시 묻지 않음."""
    lang, (want, _) = tongue(" ".join(str(x[1]) for x in lines)), wanted(t)
    return not fits(lang, want) if want else lang in ("ja", "zh", "la")


class LyricStore:
    """찾은 가사(캐시)와 곡마다 맞춘 싱크."""

    def __init__(self) -> None:
        self.dir = paths.cache_dir() / "lyrics"
        self.sync_file: Path = paths.data_dir() / "lyric_sync.json"
        self.sync: dict[str, int] = {}
        self.picks_file: Path = paths.data_dir() / "lyric_picks.json"      # 직접 고른 가사의 번호. 가사의 글은 캐시에만
        self.picks: dict[str, int] = {}
        self._heard: tuple = ("", {})               # 마지막에 물어본 곡의 답: 소리를 견줄 때 또 묻지 않게
        self._rest: dict[str, float] = {}           # 인터넷 때문에 못 견준 곡 → 다시 해 볼 때
        try:
            self.picks = {str(k): int(v) for k, v in json.loads(self.picks_file.read_text(encoding="utf-8")).items()}
        except (OSError, ValueError, TypeError, AttributeError):
            pass
        try:
            saved = json.loads(self.sync_file.read_text(encoding="utf-8"))
            self.sync = {str(k): int(v) for k, v in saved.items()}
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def load(self, t: Track, cuts: Optional[list] = None) -> tuple[list[list], int]:
        """find와 같은 답."""
        return self.load_all(t, cuts)[:2]

    def load_all(self, t: Track, cuts: Optional[list] = None, again: bool = False) -> tuple[list[list], int, list[str], bool]:
        """캐시 먼저, 없으면 찾음. (줄, 끼운 길이, 시간 없는 가사, 연주곡인지). 작업 스레드에서 부름. again: 못 찾았던 곡도 지금 다시 물음.
        cuts: 음악이 아닌 구간. 모르면 None(그때는 저장해 둔 것이 있으면 그대로 씀). 구간이 달라졌으면 다시 찾음."""
        p = self.dir / f"{song_key(t)}.json"
        if song_key(t) in self.picks:
            return self._picked(t, cuts, p)
        want = None if cuts is None else [list(c) for c in clean_skips(cuts, t.duration_ms)]
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
            same = want is None or bool(old.get("fit")) or old.get("cuts", []) == want      # 0.1.6까지 저장한 것에는 cuts가 없음: 구간이 없는 곡이면 그대로 맞음
            kept = (old["lines"], int(old.get("cut_ms", 0)), [str(x)[:300] for x in old.get("plain") or []][:500], old.get("instrumental") is True)
            fresh = time.time() - old["at"] < MISS_S and "plain" in old and old.get("by", 1) >= FOUND_BY and not again      # 0.1.10까지 저장한 '없음'에는 plain이 없음: 한 번만 다시
            if same and (old["lines"] or fresh):
                if not old["lines"] or old.get("by", 1) >= FOUND_BY or not (doubtful(old["lines"], t) or bent(old["lines"])):
                    return kept
                if want is None:
                    want = old.get("cuts", [])
            else:
                kept = None
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            kept, old = None, {}
        unfit = old.get("unfit") if isinstance(old, dict) and isinstance(old.get("unfit"), int) and time.time() - old["unfit"] < UNFIT_S and not again else 0
        self._heard = (song_key(t), {})
        try:
            lines, cut_ms, whole, plain, instrumental, far = look(t, want or [], self._heard[1])
        except (OSError, ValueError):
            if kept is None or again:
                raise
            return kept                                              # 지금은 물어볼 수 없음: 있던 것을 보이고 다음에 다시
        if kept and kept[0] and bent(kept[0]) and lines != kept[0] and self.offset(t, kept[1]):
            self.set_offset(t, 0, kept[1])                           # 어긋난 가사에 손으로 맞춰 둔 값이 바른 가사에 더해지지 않게
        self._keep(p, {"at": int(time.time()), "lines": lines, "cuts": want or [], "cut_ms": cut_ms, "by": FOUND_BY if whole else 1, **({"unfit": unfit} if far and unfit else {"far": True} if far else {}),
                       **({} if lines else {"plain": plain, "instrumental": instrumental})})
        return lines, cut_ms, plain, instrumental

    # ---- 소리를 견줘 시간 맞추기
    def _saved(self, t: Track) -> dict:
        try:
            d = json.loads((self.dir / f"{song_key(t)}.json").read_text(encoding="utf-8"))
            return d if isinstance(d, dict) and song_key(t) not in self.picks else {}
        except (OSError, ValueError):
            return {}

    def fit_state(self, t: Track) -> str:
        """want: 소리를 견줘 볼 곡, unfit: 견줘 봤는데 모르겠던 곡, 그 밖은 빈 글."""
        d = self._saved(t)
        if t.kind != "web" or not video_id(t.page_url) or t.duration_ms > fit.MAX_MS:
            return ""
        return "want" if d.get("far") is True and time.monotonic() >= self._rest.get(song_key(t), 0) else "unfit" if d.get("unfit") else ""

    def fit(self, t: Track, stop: Optional[threading.Event] = None) -> bool:
        """시간을 맞춰 저장함. 화면에 보일 것이 달라졌으면 True. 몇 초 걸리므로 작업 스레드에서, 곡이 나오기 시작한 뒤에 부름."""
        name = song_key(t)
        if self.fit_state(t) != "want":
            return False
        try:
            lines = by_sound(t, self._heard[1] if self._heard[0] == name else {}, stop)
        except Exception as e:                      # 유튜브나 인터넷이 안 됨: 보이던 것 그대로 두고 나중에
            log.info("가사 시간을 못 맞춤: %s", type(e).__name__)
            self._rest[name] = time.monotonic() + FIT_REST_S
            return False
        d = self._saved(t)                          # 그사이 직접 고르거나 다시 찾았으면 그것이 먼저
        if stop is not None and stop.is_set() or d.pop("far", None) is not True:
            return False
        if lines:
            d.update({"cut_ms": lines[0][0] - (d["lines"][0][0] if d.get("lines") else 0) or 1, "lines": lines, "fit": 1})
            d.pop("plain", None), d.pop("instrumental", None)
        else:
            d["unfit"] = int(time.time())
        self._keep(self.dir / f"{name}.json", d)
        return True

    def _keep(self, p: Path, data: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
        files = sorted(self.dir.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files[KEEP_SONGS:]:
            f.unlink(missing_ok=True)

    # ---- 직접 고른 가사
    def _picked(self, t: Track, cuts: Optional[list], p: Path) -> tuple[list[list], int, list[str], bool]:
        """고른 가사. 캐시에 글이 없으면(캐시를 비웠을 때) 번호로 다시 받음. 그 가사가 없어졌으면 고른 것을 잊고 저절로 찾음."""
        n = self.picks[song_key(t)]
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
            row = old["pick"] if isinstance(old.get("pick"), dict) and old["pick"].get("id") == n else None
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            row = None
        if not row:
            try:
                row = get_json(f"{API}get/{n}")
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                row = None
            if not isinstance(row, dict) or not (row.get("syncedLyrics") or row.get("plainLyrics")):
                self.unpick(t)
                return self.load_all(t, cuts)
            self._keep(p, {"pick": self._slim(row, n), "lines": [], "at": 0})
        known = [list(c) for c in clean_skips(cuts or [], t.duration_ms)]
        lines, moved = placed(row, t, known)
        return lines, moved, [] if lines else plain_lines(row.get("plainLyrics")), False

    @staticmethod
    def _slim(r: dict, n: int) -> dict:
        return {"id": n, "duration": r.get("duration"), "syncedLyrics": str(r.get("syncedLyrics") or "")[:200_000], "plainLyrics": str(r.get("plainLyrics") or "")[:100_000]}

    def pick(self, t: Track, r: dict) -> None:
        self._keep(self.dir / f"{song_key(t)}.json", {"pick": self._slim(r, r["id"]), "lines": [], "at": 0})
        self.picks.pop(song_key(t), None)
        self.picks[song_key(t)] = r["id"]
        self._save_picks()

    def unpick(self, t: Track) -> bool:
        had = self.picks.pop(song_key(t), None) is not None
        if had:
            (self.dir / f"{song_key(t)}.json").unlink(missing_ok=True)
            self._save_picks()
        return had

    def _save_picks(self) -> None:
        self.picks = dict(list(self.picks.items())[-SYNC_KEEP:])
        self.picks_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.picks_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.picks), encoding="utf-8")
        os.replace(tmp, self.picks_file)

    @staticmethod
    def _sync_key(t: Track, cut_ms: int) -> str:
        """영상 시간으로 옮긴 가사의 싱크는 따로 둠: 옮기기 전의 틀린 시간에 손으로 맞춘 값이 또 더해지지 않게."""
        return song_key(t) + (f"+{round(cut_ms / 1000)}" if cut_ms else "")

    def offset(self, t: Track, cut_ms: int = 0) -> int:
        return self.sync.get(self._sync_key(t, cut_ms), 0)

    def set_offset(self, t: Track, ms: int, cut_ms: int = 0) -> int:
        k, ms = self._sync_key(t, cut_ms), max(-SYNC_MAX_MS, min(SYNC_MAX_MS, int(ms)))
        self.sync.pop(k, None)
        if ms:
            self.sync[k] = ms
        self.sync = dict(list(self.sync.items())[-SYNC_KEEP:])
        self.sync_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.sync_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.sync), encoding="utf-8")
        os.replace(tmp, self.sync_file)
        return ms
