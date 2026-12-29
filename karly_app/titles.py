"""유튜브 제목에서 가수와 곡 이름 가려내기. 가사 찾기와 검색에서 원곡 고르기에 씀."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

# 괄호 안에 이런 말이 있으면 곡 이름이 아니라 설명
_NOTE = r"official|video|audio|lyrics?|m\s*/?\s*v|visuali[sz]er|performance|teaser|hd|hq|4k|1080p|full|ver(?:sion)?\.?|remaster(?:ed)?|color coded|eng|kor|jpn|sub|가사|자막|뮤비|뮤직비디오|공식|음원|고음질|해석|번역|발음|公式|歌詞"
# 노래 이름이 아니라 올린 사람이 붙인 말. 구분선이나 괄호, #로 떨어진 칸이 온통 이런 말일 때만 뗌('A / B' 같은 제목은 그대로)
_TAG = re.compile(r"""(?<![^\W_])(?:k\W?pop|j\W?pop|케이팝|제이팝|팝송|가요|발라드|인디(?:음악)?|노래|신곡|최신곡|명곡|추천곡?|선곡|플레이리스트|플리|노래\s*모음|모음|playlist|play\s*list|playlists|bgm|music|song|songs|songtexte|letra|
    lyrics?|lyric|with|video|visuali[sz]er|audio|official|clip|m\s*/?\s*v|music\s*video|color|coded|full|ver(?:sion)?\.?|hd|hq|uhd|4k|8k|1080p|720p|hi\W?res|flac|sub(?:s|bed|title|titles|titulos)?|cc|eng(?:lish)?|kor(?:ean)?|jpn?|japanese|han|hangul|rom(?:anized|aji|anization)?|esp|indo|vietsub|thaisub|
    (?:한글|한국어|영어|영문|일본어|한영|원곡|전체|실시간)?\s*(?:가사|자막|해석|번역|발음)(?:\s*(?:해석|번역|자막|발음|영상|비디오|포함|첨부|있음|버전|ver\.?|o))*|한글|한영|영상|비디오|음원|고음질|무손실|고화질|공식|뮤비|뮤직\s*비디오|듣기|반복\s*재생|연속\s*재생|연속\s*듣기|무한\s*반복|반복|재생|광고\s*없는|광고\s*없음|(?:\d+\s*시간|\d+\s*(?:hours?|hrs?|h))(?:\s*(?:반복|연속|재생|loop))*|loop|repeat|
    歌詞(?:付き|動画)?|和訳|日本語|日本語字幕|字幕|公式|高音質|中字|中文字幕|(?:動態)?歌詞(?:字幕)?)(?![^\W_])""", re.I | re.X)
_CELL = re.compile(r"\s+[-–—ㅣᅵ]\s+|\s*[|｜│❘/／·・•,]\s*")     # 뒤에 붙은 칸을 가르는 선
_HASH = re.compile(r"\s+#[^\s#]+(?=\s*(?:#|$))")
_BRACKET = re.compile(r"[\(\[【『「<（][^\)\]】』」>）]*[\)\]】』」>）]")
_FEAT = re.compile(r"[\(\[]?\b(?:feat|ft|featuring|prod)\b\.?[^\)\]]*[\)\]]?", re.I)
_TAIL = re.compile(r"(?:\s*[-|/]?\s*(?:official\s*)?(?:music\s*video|lyrics?\s*video|audio|m\s*/?\s*v|lyrics?|가사|뮤직비디오|뮤비|(?:한글|한국어|영어)?\s*가사\s*(?:해석|번역|자막|영상)|한글\s*자막|color\s*coded(?:\s*lyrics?)?|歌詞(?:付き)?|和訳))+\s*$", re.I)
# 가수 '제목', 가수「제목」: 케이팝과 일본 뮤직비디오에 흔한 모양
_QUOTED = re.compile(r"^\s*(?:[\[【][^\]】]*[\]】]\s*)*([^'‘\"“「『]{1,80}?)\s*(?:'([^']+)'|‘([^’]+)’|\"([^\"]+)\"|“([^”]+)”|「([^」]+)」|『([^』]+)』)")
_DASH = re.compile(r"[\s\-–—|:~·]+$")             # 가수 - '제목'의 가운데 줄
_SPLIT = re.compile(r"\s+[-–—|ㅣᅵ]\s+|\s*[|｜]\s*|\s*_\s+|\s+_\s*|(?<=[)\]])_|\s+::\s+")      # '씨스타(SISTAR)_곡'처럼 붙여 쓴 밑줄도


def joined(text):
    """낱자로 풀린 글(NFD, 맥의 파일 이름에 흔함)을 모은 글로. 글이 아니면 그대로. 자르기 전에 부름."""
    return unicodedata.normalize("NFC", text) if isinstance(text, str) else text


def key(text: str) -> str:
    """견줄 때 쓰는 모양: 대소문자, 띄어쓰기, 기호를 뺌."""
    return "".join(c for c in unicodedata.normalize("NFKC", text or "").casefold() if c.isalnum())


def is_tag(text: str) -> bool:
    """올린 사람이 붙인 말뿐인 칸인지: 'Kpop', 'Lyrics', '가사해석', 'Han/Rom/Eng'. 숫자나 기호만 남는 칸은 아님('7', '#1'은 곡 이름일 수 있음)."""
    return bool(_TAG.search(text)) and not key(_TAG.sub(" ", text))


def _trim(t: str) -> str:
    """앞뒤에 붙은 칸을 하나씩 뗌. 떼고 나서 남는 것이 없으면 그대로: 이름이 'Lyrics'나 'K-Pop'인 노래."""
    for _ in range(12):
        was = t
        cells = list(_CELL.finditer(t))
        if cells and is_tag(t[cells[-1].end():]) and key(t[:cells[-1].start()]):
            t = t[:cells[-1].start()]
        elif cells and is_tag(t[:cells[0].start()]) and not re.search(r"[-–—]", cells[0][0]) and key(t[cells[0].end():]):
            t = t[cells[0].end():]
        cut = _TAIL.sub("", t)
        t = cut if key(cut) else t
        if t == was:
            break
        t = t.strip(" -–—|·/,")
    return t


def clean(title: str) -> str:
    t = unicodedata.normalize("NFKC", title or "")
    tags = _HASH.findall(t)
    bare = _HASH.sub(" ", t).rstrip()
    if tags and key(bare) and not re.search(r"[-–—|:]$", bare) and (len(tags) > 1 or is_tag(tags[0])):      # '가수 - #menow'처럼 #으로 시작하는 이름은 그대로
        t = bare
    t = _FEAT.sub(" ", t)
    t = _BRACKET.sub(lambda m: " " if re.search(rf"(?:^|\W)(?:{_NOTE})(?:$|\W)", m[0], re.I) or is_tag(m[0][1:-1]) else m[0], t)
    return re.sub(r"\s+", " ", _trim(t)).strip(" -|·_'\"/,")


def channel_artist(name: str) -> str:
    """채널 이름에서 가수: 'IU - Topic', '이지금 [IU Official]', 'AdeleVEVO'."""
    n = re.sub(r"\s*-\s*topic$", "", name or "", flags=re.I)
    n = re.sub(r"vevo$|\bofficial\b.*$|공식.*$|[\[\(].*$", "", n, flags=re.I)
    return n.strip(" -|")


@lru_cache(8000)
def singer(title: str, artist: str) -> str:
    """기록에 보일 가수. 음반사 채널에 올라온 곡은 제목에서 가수를 가려냄: "BTS 'Dynamite' MV"(HYBE LABELS) → 'BTS'."""
    who = channel_artist(artist) or (artist or "").strip()
    if re.search(r"-\s*topic\s*$|vevo\s*$|\bofficial\b|공식", artist or "", re.I) or (key(who) and key(who) in key(title)):
        return who
    name, _ = guesses(title, artist)[0] if key(title) else ("", "")
    name = name.strip()
    if name and unicodedata.category(name[0]) in ("So", "Sk", "Cs") and who:       # 그림 글자로 시작하면 가수가 아니라 제목의 앞부분
        return who
    return name or who


def credits(songs: dict[str, dict]) -> dict[str, str]:
    """기록의 곡마다 보일 가수. 제목에서 짐작한 이름은 같은 채널의 다른 곡과 견줌: 두 곡 넘게 채널 이름으로 된 채널이면
    거기서 혼자 튀는 짐작은 제목을 잘못 읽은 것. 음반사 채널은 곡마다 가수가 달라서 짐작이 더 많고, 그대로 둠. 적어 둔 이름(who)도 볼 때마다 이렇게 바로잡힘."""
    names, by = {}, {}
    for k, r in songs.items():
        who = r.get("who") or ""
        names[k] = who if not r["artist"] or who and key(who) == key(r["artist"]) else singer(r["title"], r["artist"])      # 적힌 가수 그대로면(앨범까지 아는 곡) 맞는 것
        by.setdefault(key(channel_artist(r["artist"]) or r["artist"]), []).append(k)
    for ch, ks in by.items():
        own = [k for k in ks if key(names[k]) == ch]
        odd = [k for k in ks if key(names[k]) != ch]
        if not ch or len(own) < 2 or len(own) <= len(odd):
            continue
        for k in odd:
            if sum(key(names[x]) == key(names[k]) for x in odd) == 1:
                names[k] = names[own[0]]
    return names


def outside(text: str) -> str:
    """괄호를 뺀 것: '밤편지(Through the Night)' → '밤편지'."""
    return re.sub(r"\s+", " ", _BRACKET.sub(" ", text)).strip(" '\"")


def inside(text: str) -> str:
    """괄호 안의 다른 이름: 'Through the Night(밤편지)' → '밤편지'."""
    m = _BRACKET.search(text)
    return m[0][1:-1].strip(" '\"") if m else ""


def guesses(title: str, artist: str) -> list[tuple[str, str]]:
    """(가수, 곡 이름) 짐작을 그럴듯한 것부터. 겹치는 것은 뺌."""
    t, a = clean(title), channel_artist(artist)
    out = []
    q = _QUOTED.match(unicodedata.normalize("NFKC", title or ""))
    if q and not _SPLIT.search(q[1]) and key(q[1]):
        name = clean(next(g for g in q.groups()[1:] if g))
        out += [(who, name) for who in (_DASH.sub("", outside(q[1]) or q[1].strip()), inside(q[1])) if who]      # '에스파 (aespa)'는 두 이름 다
    parts = [p.strip(" '\"") for p in _SPLIT.split(t) if p.strip(" '\"")]
    own = [p.strip(" '\"") for p in _SPLIT.split(unicodedata.normalize("NFKC", title or ""))]
    if len(own) == 2 and len(parts) < 2 and key(own[1]) and key(own[0]) and key(own[0]) in (key(a), key(outside(a))):      # '가수 - Lyrics': 채널이 그 가수면 정말 그런 이름의 노래
        out.append((own[0], clean(own[1]) or own[1]))
    if len(parts) == 1 and re.search(r"[가-힣]", t):                       # '가수-제목'처럼 붙여 쓴 줄
        glued = [p.strip() for p in t.split("-")]
        if len(glued) == 2 and all(len(key(p)) >= 2 for p in glued):
            parts = glued
    if len(parts) >= 3 and re.search(r"\bOST\b", parts[0], re.I):      # '드라마 OST Part.2 - 가수 - 곡'
        parts = parts[1:]
    if len(parts) >= 2:
        who, name = (outside(p) or p for p in parts[:2])
        name = _trim(name)                          # '곡 뮤직비디오 | 올린 곳'
        out += [(who, name)] + ([(who, inside(parts[1]))] if inside(parts[1]) else []) + ([(inside(parts[0]), name)] if inside(parts[0]) else []) + [(name, who)]
    out.append((a, outside(t) or t))
    return list(dict.fromkeys(g for g in out if g[1]))
