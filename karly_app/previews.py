"""채팅 링크 미리보기: 받는 사람의 앱이 직접 그 페이지를 열어 제목·설명만 읽음(칼리는 관여 안 함).

스스로 여는 것은 널리 알려진 사이트(SITES)뿐입니다. 아무 링크나 열면 링크를 올린 사람이 자기 서버를 적어 놓고
방에 있는 모두의 인터넷 주소(IP)를 모을 수 있기 때문입니다. 다른 링크는 미리보기 없이 링크만 보이고, 누르면 열립니다.

안전장치: https만, 내 PC나 집 안 네트워크 주소(127.x, 192.168.x 등)는 안 엶, 256KB까지만 읽음, 5초 제한,
리다이렉트는 3번까지 다시 검사. 그림은 받지 않습니다. 설정에서 끌 수 있습니다.
"""
from __future__ import annotations

import asyncio
import html
import ipaddress
import re
import socket
import urllib.parse
from typing import Optional

import aiohttp

from .net import host_of

URL_RE = re.compile(r"https://[^\s<>\"']{4,500}")
MAX_BYTES = 256 * 1024
SITES = ("youtube.com", "youtu.be", "soundcloud.com", "spotify.com", "music.apple.com", "melon.com", "genie.co.kr", "bugs.co.kr", "vibe.naver.com",
         "bandcamp.com", "vimeo.com", "twitch.tv", "chzzk.naver.com", "sooplive.co.kr", "tiktok.com", "instagram.com", "x.com", "twitter.com", "threads.net", "reddit.com",
         "discord.com", "discord.gg", "github.com", "naver.com", "naver.me", "daum.net", "kakao.com", "namu.wiki", "wikipedia.org", "steampowered.com", "netflix.com")
# 태그 하나를 먼저 잘라 내고(길이 상한), 그 안에서만 찾음: 일부러 꼬아 놓은 페이지가 앱을 오래 붙잡지 못하게
_TAG = re.compile(r"<meta\s([^<>]{1,3000})>", re.I)
_PAIR = re.compile(r"""\b(property|name|content)\s{0,9}=\s{0,9}(?:"([^"]{0,2000})"|'([^']{0,2000})')""", re.I)
_TITLE = re.compile(r"<title[^<>]{0,300}>([^<]{0,1000})", re.I)
KEEP = ("og:title", "twitter:title", "og:description", "description", "og:site_name")


def read_meta(text: str) -> dict:
    """페이지의 제목과 설명. 같은 이름이 여러 번이면 마지막 것."""
    meta = {}
    for tag in _TAG.findall(text):
        got = {k.lower(): a or b for k, a, b in _PAIR.findall(tag)}
        key = (got.get("property") or got.get("name") or "").lower()
        if key in KEEP and "content" in got:
            meta[key] = got["content"]
    m = _TITLE.search(text)
    meta["title"] = m[1] if m else ""
    return meta


def first_link(text: str) -> Optional[str]:
    m = URL_RE.search(text or "")
    return m.group(0).rstrip(").,!?") if m else None


async def _public_host(host: str) -> bool:
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            return False
    return bool(infos)


class Previewer:
    def __init__(self) -> None:
        self._memo: dict[str, Optional[dict]] = {}

    async def preview(self, url: str) -> Optional[dict]:
        if url in self._memo:
            return self._memo[url]
        result = None
        try:
            result = await self._fetch(url)
        except Exception:
            result = None
        if len(self._memo) > 300:
            self._memo.clear()
        self._memo[url] = result
        return result

    async def _fetch(self, url: str) -> Optional[dict]:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5),
                                         headers={"User-Agent": "KarlyPlayer/0.1 (link preview)"}) as http:
            for _ in range(4):
                u = urllib.parse.urlparse(url)
                if not host_of(url, SITES) or not await _public_host(u.hostname):       # 넘어간 곳도 다시 봄
                    return None
                async with http.get(url, allow_redirects=False) as r:
                    if r.status in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                        url = urllib.parse.urljoin(url, r.headers["Location"])
                        continue
                    if r.status != 200 or "html" not in r.headers.get("Content-Type", ""):
                        return None
                    raw = b""                            # read(n)은 먼저 온 만큼만 주므로 나눠서 끝까지
                    async for part in r.content.iter_chunked(65536):
                        raw += part
                        if len(raw) >= MAX_BYTES:
                            break
                    raw = raw[:MAX_BYTES]
                    text = raw.decode(r.charset or "utf-8", "replace")
                    break
            else:
                return None
        meta = await asyncio.to_thread(read_meta, text)
        title = meta.get("og:title") or meta.get("twitter:title") or meta["title"]
        desc = meta.get("og:description") or meta.get("description") or ""
        site = meta.get("og:site_name") or urllib.parse.urlparse(url).hostname or ""

        def clean(s: str, n: int) -> str:
            return re.sub(r"\s+", " ", html.unescape(s)).strip()[:n]
        if not title:
            return None
        return {"url": url, "title": clean(title, 120), "description": clean(desc, 200), "site": clean(site, 60)}
