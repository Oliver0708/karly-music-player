"""채팅 링크 미리보기: 받는 사람의 앱이 직접 그 페이지를 열어 제목·설명만 읽음(칼리는 관여 안 함).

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

URL_RE = re.compile(r"https://[^\s<>\"']{4,500}")
MAX_BYTES = 256 * 1024
_META = re.compile(r"<meta\s+[^>]*?(?:property|name)\s*=\s*[\"']([^\"']+)[\"'][^>]*?content\s*=\s*[\"']([^\"']*)[\"']",
                   re.I | re.S)
_META_REV = re.compile(r"<meta\s+[^>]*?content\s*=\s*[\"']([^\"']*)[\"'][^>]*?(?:property|name)\s*=\s*[\"']([^\"']+)[\"']",
                       re.I | re.S)
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.I | re.S)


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
                if u.scheme != "https" or not u.hostname or not await _public_host(u.hostname):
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
        meta = {k.lower(): v for k, v in _META.findall(text)}
        meta.update({k.lower(): v for v, k in _META_REV.findall(text) if k.lower() not in meta})
        title = meta.get("og:title") or meta.get("twitter:title")
        if not title:
            m = _TITLE.search(text)
            title = m.group(1) if m else ""
        desc = meta.get("og:description") or meta.get("description") or ""
        site = meta.get("og:site_name") or urllib.parse.urlparse(url).hostname or ""

        def clean(s: str, n: int) -> str:
            return re.sub(r"\s+", " ", html.unescape(s)).strip()[:n]
        if not title:
            return None
        return {"url": url, "title": clean(title, 120), "description": clean(desc, 200), "site": clean(site, 60)}
