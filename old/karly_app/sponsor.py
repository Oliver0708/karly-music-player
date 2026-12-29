"""유튜브 영상에서 음악이 아닌 구간 건너뛰기(SponsorBlock, https://sponsor.ajay.app, 자료는 CC BY-NC-SA 4.0).

어떤 영상을 듣는지 그대로 보내지 않고, 영상 ID를 해시한 값의 앞 4글자만 보냅니다(그 글자로 시작하는 여러 영상의 답이 같이 옴).
서비스가 먹통이면 조용히 그냥 틉니다.
"""
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse

from .net import get_json
from .timeline import clean_skips

# 묻는 종류는 여기 한 곳에서 바꿈. music_offtopic: 뮤직비디오의 음악 아닌 부분, sponsor: 광고, selfpromo: 자기 홍보
CATEGORIES = ("music_offtopic", "sponsor", "selfpromo", "interaction")
API = "https://sponsor.ajay.app/api/skipSegments/"


def lookup(video_id: str, duration_ms: int = 0, timeout: float = 3.0) -> list[tuple[int, int]]:
    """건너뛸 구간(ms). 없으면 빈 목록, 서비스가 안 되면 예외."""
    q = urllib.parse.urlencode({"categories": json.dumps(list(CATEGORIES)), "actionTypes": '["skip"]'})
    try:
        rows = get_json(API + hashlib.sha256(video_id.encode()).hexdigest()[:4] + "?" + q, timeout)
    except urllib.error.HTTPError as e:
        if e.code == 404:                       # 이 글자로 시작하는 영상에 등록된 구간이 없음
            return []
        raise
    found = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or row.get("videoID") != video_id:
            continue
        for s in row.get("segments") or []:
            try:
                a, b = s["segment"]
                length = float(s.get("videoDuration") or 0) * 1000
                if s.get("category") not in CATEGORIES or s.get("actionType", "skip") != "skip":
                    continue
                if length and duration_ms and abs(length - duration_ms) > 3000:
                    continue                    # 영상이 바뀐 뒤 남은 옛 구간
                found.append((float(a) * 1000, float(b) * 1000))
            except (KeyError, TypeError, ValueError):
                continue
    return clean_skips(found, duration_ms)
