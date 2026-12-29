"""곡의 뮤직비디오 찾기, 그리고 사람이 고른 영상 기억하기. 목록만 가볍게 읽고, 자신이 없으면 원래 영상을 그대로 둡니다.

지금 곡의 영상이 커버 그림만 나오는 음원(가수 - Topic)일 때만 씁니다. 고른 것은 이 PC에만 남고, 캐시 초기화와 모두 지우기에서 사라집니다.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from . import paths, search
from .search import _has
from .titles import joined, key

SURE, MAYBE = 5.0, 1.5              # 이만큼이면 바로 틂, 이만큼이면 "뮤비일 수 있는 걸 찾았어요"
ROWS, SHOWN, KEEP = 8, 4, 500
MV, LIVE, LYRIC, OTHER, SOUND, PLAIN = "뮤직비디오", "라이브", "가사 영상", "다른 판", "음원", "영상"
IS_MV = re.compile(r"m\s*/?\s*v\b|music\s*video|official\s*video|뮤직\s*비디오|뮤비|オフィシャル", re.I)
STILL = re.compile(r"lyric|가사|audio|음원|visuali[sz]er|歌詞", re.I)
SHORT = re.compile(r"teaser|티저|예고|shorts?\b|behind|비하인드|making|메이킹|performance|안무|dance\s*practice|reaction|리액션|cover|커버|choreograph|studio\s*choom|be\s*original|엠카운트다운|m\s*countdown|뮤직뱅크|음악중심|인기가요|inkigayo|노래방|karaoke|직캠|fancam", re.I)


def kind(e: dict) -> str:
    t, w = str(e.get("title") or ""), str(e.get("channel") or e.get("uploader") or "")
    if w.casefold().endswith("- topic"):
        return SOUND
    if SHORT.search(t):
        return OTHER
    if STILL.search(t):
        return LYRIC
    if _has(t.casefold(), "live") or "라이브" in t:
        return LIVE
    return MV if IS_MV.search(t) else PLAIN


def score(e: dict, song: dict, rank: int) -> float:
    t, w = str(e.get("title") or ""), str(e.get("channel") or e.get("uploader") or "")
    every, name, who = key(t + " " + w), key(song.get("title") or ""), key(song.get("artist") or "")
    if not name or name not in every:
        return -9.0                                         # 제목이 없으면 다른 노래
    names = {who, key(re.sub(r"\([^)]*\)", " ", song.get("artist") or ""))} - {""}      # "(여자)아이들"은 "아이들"로도
    s = -0.3 * rank + (2.0 if any(n in every for n in names if n == who or len(n) > 1) else -1.5)
    s += {MV: 3.0, PLAIN: 0.0, LIVE: -1.5, LYRIC: -2.5, OTHER: -4.0, SOUND: -6.0}[kind(e)]
    if e.get("channel_is_verified") or re.search("official|vevo", w, re.I):
        s += 3.0 if any(len(n) > 1 and n in key(w) for n in names) and kind(e) == PLAIN else 1.5      # 가수가 직접 올린 것은 MV라고 안 적기도 함
    long, own = float(e.get("duration") or 0), (song.get("ms") or 0) / 1000
    if long and own and not 0.75 <= long / own <= 1.8:      # 뮤비는 앞뒤 이야기로 조금 길 수 있음
        s -= 3.0
    if e.get("live_status") in ("is_live", "is_upcoming"):
        s -= 9.0
    return s


def row(e: dict) -> dict:
    return {"id": e["id"], "title": joined(str(e.get("title") or ""))[:200], "artist": re.sub(r"\s+-\s+Topic$", "", joined(str(e.get("channel") or e.get("uploader") or "")))[:200],
            "ms": int(float(e.get("duration") or 0) * 1000), "kind": kind(e)}


def pick(rows: list[dict], song: dict) -> tuple[float, list[dict]]:
    """(맨 위의 점수, 보여 줄 영상들). 좋은 차례이고, 다른 노래로 보이는 것은 뺌."""
    good = sorted(((score(e, song, i), -i, e) for i, e in enumerate(rows)), key=lambda x: x[:2], reverse=True)
    good = [(s, row(e)) for s, _, e in good if s > -7]
    return (good[0][0] if good else -9.0), [r for _, r in good]


def find(song: dict) -> tuple[float, list[dict]]:
    """작업 스레드에서 부름. 유튜브가 대답하지 않으면 예외."""
    words = " ".join(x for x in (song.get("artist"), song.get("title")) if x)
    return pick(search.flat(f"ytsearch{ROWS}:{words} MV", ROWS, extractor_retries=1), song)


def song_key(song: dict) -> str:
    return key(song.get("artist") or "")[:80] + "|" + key(song.get("title") or "")[:120]


class Picks:
    """곡마다 사람이 고른 영상."""

    def __init__(self) -> None:
        self.file: Path = paths.data_dir() / "video_picks.json"
        self.rows: dict[str, dict] = {}
        try:
            for k, v in json.loads(self.file.read_text(encoding="utf-8")).items():
                if re.fullmatch(r"[\w-]{11}", str(v["id"]), re.A):
                    self.rows[str(k)] = {"id": v["id"], "title": str(v.get("title") or "")[:200], "artist": str(v.get("artist") or "")[:200], "ms": max(0, int(v.get("ms") or 0)), "kind": str(v.get("kind") or "")[:10]}
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            pass

    def get(self, song: dict):
        return self.rows.get(song_key(song))

    def put(self, song: dict, v: dict) -> None:
        k = song_key(song)
        self.rows.pop(k, None)
        self.rows[k] = {x: v.get(x) or (0 if x == "ms" else "") for x in ("id", "title", "artist", "ms", "kind")}
        self.rows = dict(list(self.rows.items())[-KEEP:])
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.rows, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.file)
        except OSError:
            pass

    def clear(self) -> None:
        self.rows = {}
        try:
            self.file.unlink()
        except OSError:
            pass
