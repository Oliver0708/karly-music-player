"""프로필 그림, 서버 이모지, 앨범 커버를 PC에 작게 저장(디스코드가 먹통이어도 보이게). 하루 한 번 새로 받음.

디스코드 그림 서버와 음악 사이트 그림 서버(COVER_HOSTS)의 https 주소만 받습니다. 최근 것 500개만 남깁니다.
서버 이모지는 emojis 폴더에 따로 둡니다(이모지가 많아도 앨범 커버가 밀려나지 않게). 같은 번호의 그림은 바뀌지 않아서 한 번만 받습니다.
목록에 보이는 작은 커버는 covers 폴더에 따로 둡니다. 하나가 10KB쯤이라 저절로 지우지 않고, 설정의 '캐시 초기화'나 앱을 지울 때 지웁니다.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import time
import urllib.parse
from typing import Optional

import aiohttp

from . import media, paths
from .net import host_of

SMALL_PX = 160                      # 목록 커버의 너비. 화면에는 40~46px로 보임(고해상도 화면은 그 두 배)
ALLOWED_HOSTS = {"cdn.discordapp.com", "media.discordapp.net"}
COVER_HOSTS = ("ytimg.com", "ggpht.com", "googleusercontent.com", "sndcdn.com", "mzstatic.com")   # 유튜브, 유튜브 뮤직, 사운드클라우드, 애플(인기차트)
MAX_BYTES = 4 * 1024 * 1024         # 움직이는 프로필 그림(GIF)은 수백 KB를 넘기도 함
KEEP_FILES = 500
KEEP_EMOJIS = 2500                  # 부스트한 서버 하나가 많으면 500개
EMOJI_PX = 96                       # 채팅에 이모지만 보내면 88px로 크게 보임
MAX_AGE_S = 86400


def emoji_url(emoji_id: str, animated: bool = False) -> str:
    return f"https://cdn.discordapp.com/emojis/{int(emoji_id)}.{'gif' if animated else 'webp'}?size={EMOJI_PX}"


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
        self.small_dir = paths.cache_dir() / "covers"
        self.emoji_dir = paths.cache_dir() / "emojis"

    def local_name(self, url: str) -> Optional[str]:
        if not url:
            return None
        host = host_of(url)
        if not (host in ALLOWED_HOSTS or host_of(url, COVER_HOSTS)):
            return None
        return _name(url)

    def path_of(self, name: str) -> Optional[str]:
        if not name or "/" in name or "\\" in name or name.startswith("."):
            return None
        return next((str(d / name) for d in (self.dir, self.small_dir, self.emoji_dir) if (d / name).exists()), None)

    def emoji_names(self, e: dict) -> dict:
        """화면으로 보낼 이모지의 그림 이름. still: 움직이는 이모지의 멈춘 그림."""
        out = {"img": self.local_name(emoji_url(e["id"], e.get("animated", False)))}
        if e.get("animated"):
            out["still"] = self.local_name(emoji_url(e["id"]))
        return out

    def _prune(self, folder=None) -> None:
        folder = folder or self.dir
        files = sorted((f for f in folder.iterdir() if f.is_file()), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files[KEEP_EMOJIS if folder == self.emoji_dir else KEEP_FILES:]:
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
        emoji = urllib.parse.urlparse(url).path.startswith("/emojis/")
        folder = self.emoji_dir if emoji else self.dir
        p = folder / name
        if p.exists() and (emoji or time.time() - p.stat().st_mtime < MAX_AGE_S) and whole(p.read_bytes()):
            return name
        own = session is None
        session = session or aiohttp.ClientSession()
        try:
            data = await self._read(url, session)
            if data is None:
                return name if p.exists() else None
            if not data:
                return None
            self._write(p, data)
            self._prune(folder)
            return name
        except Exception:
            return name if p.exists() else None          # 먹통이면 저장해 둔 그림
        finally:
            if own:
                await session.close()

    @staticmethod
    async def _read(url: str, session) -> Optional[bytes]:
        """그림 받기. 그 주소에 없으면 None, 너무 크거나 잘렸으면 빈 것."""
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=10), allow_redirects=False) as r:
            if r.status != 200:
                return None
            data = b""
            async for part in r.content.iter_chunked(65536):
                data += part
                if len(data) > MAX_BYTES:
                    return b""
        size = r.headers.get("Content-Length")
        cut = not whole(data) or (size and not r.headers.get("Content-Encoding") and int(size) != len(data))
        return b"" if cut else data

    @staticmethod
    def _write(p, data: bytes) -> None:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        tmp.write_bytes(data)
        os.replace(tmp, p)

    # ---- 목록의 작은 커버
    def small_url(self, page_url: str, thumb: str = "") -> str:
        """목록 곡의 작은 그림 주소. 유튜브는 영상 번호만 있으면 됨(320x180, 검은 띠 없음). 없으면 빈 글."""
        vid = media.video_id(page_url)
        url = f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg" if vid else str(thumb or "")
        return url if self.local_name(url) else ""

    @staticmethod
    def _small_name(what: str) -> str:
        return hashlib.sha1(f"small|{what}".encode()).hexdigest()[:20] + ".jpg"

    def small_ready(self, url: str) -> Optional[str]:
        """이미 받아 둔 작은 커버."""
        name = self._small_name(url) if url else ""
        return name if name and (self.small_dir / name).exists() else None

    async def small(self, url: str = "", path: str = "", session=None) -> Optional[str]:
        """작은 커버를 받거나(url) 음악 파일에서 꺼내(path) 저장. 없거나 안 되면 None."""
        try:
            if path:
                return await asyncio.to_thread(self._small_of_file, path)
            name = self._small_name(url)
            p = self.small_dir / name
            if not p.exists():
                data = await self._read(url, session)
                if not data:
                    return None
                if "/mqdefault." not in url:            # 유튜브 말고는 큰 그림일 수 있어 줄여서 둠
                    return name if await asyncio.to_thread(self._shrink, data, p) else None
                self._write(p, data)
            return name
        except Exception:
            return None

    def _small_of_file(self, path: str) -> Optional[str]:
        name = self._small_name(f"{path}|{os.path.getmtime(path)}")
        p = self.small_dir / name
        return name if p.exists() or self._extract(path, p) else None

    def _shrink(self, data: bytes, p) -> bool:
        raw = p.with_suffix(".raw")
        self._write(raw, data)
        try:
            return self._extract(str(raw), p)
        finally:
            raw.unlink(missing_ok=True)

    @staticmethod
    def _extract(src: str, p) -> bool:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        if not media.extract_cover(src, str(tmp), SMALL_PX):
            return False
        os.replace(tmp, p)
        return True

    # ---- 설정의 '캐시 초기화'
    @staticmethod
    def _files() -> list:
        """다시 받을 수 있는 것만: 그림, 작은 커버, 가사, 인기차트. 로그인, 설정, 목록, 맞춰 둔 가사 싱크, 받는 중인 새 버전은 여기에 없음."""
        out = []
        for name in ("images", "covers", "emojis", "lyrics"):
            d = paths.cache_dir() / name
            out += [f for f in d.iterdir() if f.is_file()] if d.is_dir() else []
        chart = paths.cache_dir() / "charts.json"
        return out + ([chart] if chart.is_file() else [])

    def used(self) -> int:
        total = 0
        for f in self._files():
            try:
                total += f.stat().st_size
            except OSError:
                pass
        return total

    def clear(self, keep: str = "") -> None:
        """keep: 지금 화면에 크게 보이는 커버. 쓰는 중인 파일(.part, 윈도우에서 열려 있는 것)은 남겨 둠."""
        for f in self._files():
            if f.name != keep and f.suffix not in (".part", ".raw"):
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass
