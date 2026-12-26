"""가사(LRCLIB, https://lrclib.net): 곡 이름, 가수, 길이로 시간이 붙은 가사를 찾음. 로그인이나 키가 필요 없음.

찾은 가사는 캐시에 200곡까지만 두고, 곡마다 맞춘 싱크는 설정 폴더에 숫자만 둡니다. 둘 다 앱을 지울 때 같이 지워집니다.

LRCLIB의 시간은 음반에 실린 노래의 시간입니다. 뮤직비디오는 앞이나 가운데에 이야기가 끼어 있기도 해서, 음악이 아닌 구간(sponsor)을
알면 그만큼 뒤로 옮겨 '영상 안의 시간'으로 바꿉니다. 그래서 그 구간을 건너뛰든 안 건너뛰든 맞습니다.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
from pathlib import Path
from typing import Optional

from . import paths
from .media import Track, video_id
from .net import get_json
from .timeline import Timeline, clean_skips
from .titles import channel_artist, guesses, key

API = "https://lrclib.net/api/"
KEEP_SONGS = 200
MISS_S = 86400                      # 못 찾은 곡은 하루 뒤에 다시 물어봄
NEAR_MS, FAR_MS = 3000, 8000      # 길이 차이: 이 안이면 같은 녹음, 이 밖이면 다른 판(라이브, 편집본)
SYNC_KEEP, SYNC_MAX_MS = 500, 60_000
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
    for line in (text or "").splitlines():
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


def choose(rows, t: Track, artist: str, title: str, cut_ms: int = 0) -> Optional[dict]:
    """찾은 것 가운데 이 곡의 시간 붙은 가사. 제목과 가수가 맞고 길이가 비슷한 것만(엉뚱한 가사보다는 없는 게 나음)."""
    whole = key(t.title) + key(t.artist) + key(t.album)
    best = None
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not r.get("syncedLyrics"):
            continue
        name, who = key(r.get("trackName") or r.get("name") or ""), key(r.get("artistName") or "")
        want = key(title)
        if not name or not (name in whole or (want and want in name)):
            continue
        near_who = bool(who) and (who in whole or any(w and (w in who or who in w) for w in (key(artist), key(channel_artist(t.artist)))))
        diff = miss(r, t, cut_ms)[0]
        if diff > (FAR_MS if near_who else NEAR_MS):
            continue
        score = diff - (4000 if near_who else 0) - (1000 if name == want else 0)
        if best is None or score < best[0]:
            best = (score, r)
    return best[1] if best else None


def find(t: Track, cuts: list = ()) -> tuple[list[list], int]:
    """시간 붙은 가사 줄(없으면 빈 목록)과, 영상 시간으로 옮길 때 끼운 길이(안 옮겼으면 0). 서비스가 안 되면 예외."""
    cut_ms = sum(b - a for a, b in cuts)
    ask = [(a, n, {"track_name": n, **({"artist_name": a} if a else {})}) for a, n in guesses(t.title, t.artist)[:4]]
    if ask:
        ask.append((ask[0][0], ask[0][1], {"q": f"{ask[0][0]} {ask[0][1]}".strip()}))
    for artist, title, q in ask:
        try:
            rows = get_json(API + "search?" + urllib.parse.urlencode(q))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            continue
        r = choose(rows, t, artist, title, cut_ms)
        lines = parse(r["syncedLyrics"]) if r else []
        if lines and miss(r, t, cut_ms)[1]:
            video = Timeline(0, 1.0, cuts)              # 음반 시간 → 영상 시간
            return [[video.at(ms), words] for ms, words in lines], cut_ms
        if lines:
            return lines, 0
    return [], 0


class LyricStore:
    """찾은 가사(캐시)와 곡마다 맞춘 싱크."""

    def __init__(self) -> None:
        self.dir = paths.cache_dir() / "lyrics"
        self.sync_file: Path = paths.data_dir() / "lyric_sync.json"
        self.sync: dict[str, int] = {}
        try:
            saved = json.loads(self.sync_file.read_text(encoding="utf-8"))
            self.sync = {str(k): int(v) for k, v in saved.items()}
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def load(self, t: Track, cuts: Optional[list] = None) -> tuple[list[list], int]:
        """캐시 먼저, 없으면 찾음(find와 같은 답). 작업 스레드에서 부름.
        cuts: 음악이 아닌 구간. 모르면 None(그때는 저장해 둔 것이 있으면 그대로 씀). 구간이 달라졌으면 다시 찾음."""
        p = self.dir / f"{song_key(t)}.json"
        want = None if cuts is None else [list(c) for c in clean_skips(cuts, t.duration_ms)]
        try:
            old = json.loads(p.read_text(encoding="utf-8"))
            same = want is None or old.get("cuts", []) == want      # 0.1.6까지 저장한 것에는 cuts가 없음: 구간이 없는 곡이면 그대로 맞음
            if same and (old["lines"] or time.time() - old["at"] < MISS_S):
                return old["lines"], int(old.get("cut_ms", 0))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        lines, cut_ms = find(t, want or [])
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        tmp.write_text(json.dumps({"at": int(time.time()), "lines": lines, "cuts": want or [], "cut_ms": cut_ms}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
        files = sorted(self.dir.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files[KEEP_SONGS:]:
            f.unlink(missing_ok=True)
        return lines, cut_ms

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
