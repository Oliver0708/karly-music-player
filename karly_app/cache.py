"""프로필 그림, 서버 이모지, 앨범 커버를 PC에 작게 저장(디스코드가 먹통이어도 보이게). 하루 한 번 새로 받음.

디스코드 그림 서버와 음악 사이트 그림 서버(COVER_HOSTS)의 https 주소만 받습니다. 최근 것 500개만 남깁니다.
"""
from __future__ import annotations

import hashlib
import os
import time
import urllib.parse
from typing import Optional

import aiohttp

from . import paths

ALLOWED_HOSTS = {"cdn.discordapp.com", "media.discordapp.net"}
COVER_HOSTS = ("ytimg.com", "ggpht.com", "googleusercontent.com", "sndcdn.com")   # 유튜브, 유튜브 뮤직, 사운드클라우드
MAX_BYTES = 4 * 1024 * 1024         # 움직이는 프로필 그림(GIF)은 수백 KB를 넘기도 함
KEEP_FILES = 500
MAX_AGE_S = 86400


def emoji_url(emoji_id: str, animated: bool = False) -> str:
    return f"https://cdn.discordapp.com/emojis/{int(emoji_id)}.{'gif' if animated else 'webp'}?size=48"


def _name(url: str) -> str:
    ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower()
    ext = ext if ext in (".png", ".webp", ".gif", ".jpg", ".jpeg") else ".img"
    return hashlib.sha1(url.encode()).hexdigest()[:20] + ext


def whole(data: bytes) -> bool:
    """받다가 잘린 그림인지(PNG, WebP, JPG, GIF의 끝 표시로 확인). 모르는 종류는 통과."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return b"IEND" in data[-16:]
    if data[:4] == b"RIFF":
        return len(data) >= int.from_bytes(data[4:8], "little") + 8
    if data[:2] == b"\xff\xd8":
        return b"\xff\xd9" in data[-64:]
    if data[:4] == b"GIF8":
        return b";" in data[-4:]
    return bool(data)


class ImageCache:
    def __init__(self) -> None:
        self.dir = paths.cache_dir() / "images"

    def local_name(self, url: str) -> Optional[str]:
        if not url:
            return None
        u = urllib.parse.urlparse(url)
        host = u.hostname or ""
        if u.scheme != "https" or not (host in ALLOWED_HOSTS or any(host == h or host.endswith("." + h) for h in COVER_HOSTS)):
            return None
        return _name(url)

    def path_of(self, name: str) -> Optional[str]:
        if not name or "/" in name or "\\" in name or name.startswith("."):
            return None
        p = self.dir / name
        return str(p) if p.exists() else None

    def _prune(self) -> None:
        files = sorted((f for f in self.dir.iterdir() if f.is_file()), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files[KEEP_FILES:]:
            f.unlink(missing_ok=True)

    def save_file_cover(self, path: str, extract) -> Optional[str]:
        """내 PC 음악 파일 속 앨범 커버를 꺼내 저장. extract(음악 파일, 저장할 곳) → 성공 여부."""
        try:
            name = hashlib.sha1(f"{path}|{os.path.getmtime(path)}".encode()).hexdigest()[:20] + ".jpg"
            if (self.dir / name).exists():
                return name
            self.dir.mkdir(parents=True, exist_ok=True)
            if extract(path, str(self.dir / name)):
                self._prune()
                return name
        except OSError:
            pass
        return None

    async def fetch(self, url: str, session: Optional[aiohttp.ClientSession] = None) -> Optional[str]:
        name = self.local_name(url)
        if not name:
            return None
        p = self.dir / name
        if p.exists() and time.time() - p.stat().st_mtime < MAX_AGE_S and whole(p.read_bytes()):
            return name
        own = session is None
        session = session or aiohttp.ClientSession()
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False) as r:
                if r.status != 200:
                    return name if p.exists() else None
                data = b""
                async for part in r.content.iter_chunked(65536):
                    data += part
                    if len(data) > MAX_BYTES:
                        return None
            size = r.headers.get("Content-Length")
            if not whole(data) or (size and not r.headers.get("Content-Encoding") and int(size) != len(data)):
                return None                             # 잘린 그림은 저장하지 않음
            self.dir.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".part")
            tmp.write_bytes(data)
            os.replace(tmp, p)
            self._prune()
            return name
        except Exception:
            return name if p.exists() else None          # 먹통이면 저장해 둔 그림
        finally:
            if own:
                await session.close()
