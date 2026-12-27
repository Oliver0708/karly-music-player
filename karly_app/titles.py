"""유튜브 제목에서 가수와 곡 이름 가려내기. 가사 찾기와 검색에서 원곡 고르기에 씀."""
from __future__ import annotations

import re
import unicodedata

# 괄호 안에 이런 말이 있으면 곡 이름이 아니라 설명
_NOTE = r"official|video|audio|lyrics?|m\s*/?\s*v|visuali[sz]er|performance|teaser|hd|hq|4k|1080p|full|ver(?:sion)?\.?|remaster(?:ed)?|color coded|eng|kor|jpn|sub|가사|자막|뮤비|뮤직비디오|공식|음원|고음질|해석|번역|발음|公式|歌詞"
_BRACKET = re.compile(r"[\(\[【『「<（][^\)\]】』」>）]*[\)\]】』」>）]")
_FEAT = re.compile(r"[\(\[]?\b(?:feat|ft|featuring|prod)\b\.?[^\)\]]*[\)\]]?", re.I)
_TAIL = re.compile(r"(?:\s*[-|/]?\s*(?:official\s*)?(?:music\s*video|lyrics?\s*video|audio|m\s*/?\s*v|lyrics?|가사|뮤직비디오|뮤비))+\s*$", re.I)
# 가수 '제목', 가수「제목」: 케이팝과 일본 뮤직비디오에 흔한 모양
_QUOTED = re.compile(r"^\s*(?:[\[【][^\]】]*[\]】]\s*)*([^'‘\"“「『]{1,80}?)\s*(?:'([^']+)'|‘([^’]+)’|\"([^\"]+)\"|“([^”]+)”|「([^」]+)」|『([^』]+)』)")
_SPLIT = re.compile(r"\s+[-–—|]\s+|\s*[|｜]\s*| _ ")


def joined(text):
    """낱자로 풀린 글(NFD, 맥의 파일 이름에 흔함)을 모은 글로. 글이 아니면 그대로. 자르기 전에 부름."""
    return unicodedata.normalize("NFC", text) if isinstance(text, str) else text


def key(text: str) -> str:
    """견줄 때 쓰는 모양: 대소문자, 띄어쓰기, 기호를 뺌."""
    return "".join(c for c in unicodedata.normalize("NFKC", text or "").casefold() if c.isalnum())


def clean(title: str) -> str:
    t = unicodedata.normalize("NFKC", title or "")
    t = _FEAT.sub(" ", t)
    t = _BRACKET.sub(lambda m: " " if re.search(rf"(?:^|\W)(?:{_NOTE})(?:$|\W)", m[0], re.I) else m[0], t)
    t = _TAIL.sub("", t)
    return re.sub(r"\s+", " ", t).strip(" -|·_'\"")


def channel_artist(name: str) -> str:
    """채널 이름에서 가수: 'IU - Topic', '이지금 [IU Official]', 'AdeleVEVO'."""
    n = re.sub(r"\s*-\s*topic$", "", name or "", flags=re.I)
    n = re.sub(r"vevo$|\bofficial\b.*$|공식.*$|[\[\(].*$", "", n, flags=re.I)
    return n.strip(" -|")


def singer(title: str, artist: str) -> str:
    """기록에 보일 가수. 음반사 채널에 올라온 곡은 제목에서 가수를 가려냄: "BTS 'Dynamite' MV"(HYBE LABELS) → 'BTS'."""
    who = channel_artist(artist) or (artist or "").strip()
    if re.search(r"-\s*topic\s*$|vevo\s*$|\bofficial\b|공식", artist or "", re.I) or (key(who) and key(who) in key(title)):
        return who
    name, _ = guesses(title, artist)[0] if key(title) else ("", "")
    return name.strip() or who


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
    if q and not _SPLIT.search(q[1]):
        name = clean(next(g for g in q.groups()[1:] if g))
        out += [(who, name) for who in (outside(q[1]) or q[1].strip(), inside(q[1])) if who]      # '에스파 (aespa)'는 두 이름 다
    parts = [p.strip(" '\"") for p in _SPLIT.split(t) if p.strip(" '\"")]
    if len(parts) >= 2:
        who, name = (outside(p) or p for p in parts[:2])
        out += [(who, name)] + ([(who, inside(parts[1]))] if inside(parts[1]) else []) + ([(inside(parts[0]), name)] if inside(parts[0]) else []) + [(name, who)]
    out.append((a, outside(t) or t))
    return list(dict.fromkeys(g for g in out if g[1]))
