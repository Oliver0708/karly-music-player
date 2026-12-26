"""새 버전 안내. 두 곳에서 알아냄:
1) 칼리 접속구가 hello_ok로 알려 주는 최신 버전과 받는 곳(칼리 관리자가 접속구 설정에 적음)
2) 설정의 update_url (예: GitHub Releases의 releases/latest API) — 비워 두면 안 봄
앱이 스스로 내려받아 설치하지는 않습니다(서명 안 한 앱이라). 받는 곳 페이지를 열어 줍니다.
"""
from __future__ import annotations

import re
from typing import Optional

import aiohttp

from . import APP_VERSION


def parse(v: str) -> tuple:
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def newer(latest: Optional[str], current: str = APP_VERSION) -> bool:
    if not latest or not re.search(r"\d", str(latest)):
        return False
    return parse(latest) > parse(current)


async def check_url(url: str) -> Optional[dict]:
    """GitHub Releases API 모양({tag_name, html_url}) 또는 {latest, download} JSON을 읽음."""
    if not url.startswith("https://"):
        return None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8),
                                         headers={"Accept": "application/json", "User-Agent": "KarlyPlayer"}) as http:
            async with http.get(url) as r:
                if r.status != 200:
                    return None
                data = await r.json(content_type=None)
    except Exception:
        return None
    latest = data.get("tag_name") or data.get("latest")
    download = data.get("html_url") or data.get("download")
    if latest:
        return {"latest": str(latest).lstrip("v"), "download": download if str(download or "").startswith("https://") else None}
    return None
