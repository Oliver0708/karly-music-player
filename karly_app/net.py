"""칼리 접속구 주소와 암호화(지문 고정), 바깥 서비스에 짧게 묻기."""
from __future__ import annotations

import json
import urllib.request

import aiohttp

from . import APP_NAME, APP_VERSION


def ssl_for(url: str, pin: str = ""):
    """wss + 지문이면 그 인증서만 믿음(포트 방식 자체 서명). 지문이 없으면 보통 인증서 검사. ws는 None."""
    if not url.startswith("wss://"):
        return None
    if pin:
        return aiohttp.Fingerprint(bytes.fromhex(pin.replace(":", "").strip().lower()))
    return True


def http_base(url: str) -> str:
    return url.replace("wss://", "https://", 1).replace("ws://", "http://", 1).rstrip("/")


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, newurl) if newurl.startswith("https://") else None


def get_text(url: str, timeout: float = 6.0, limit: int = 1024 * 1024) -> str:
    """https 주소 하나를 읽음(가사, 광고 구간). 작업 스레드에서 부름. 안 되면 예외."""
    if not url.startswith("https://"):
        raise ValueError("https만")
    req = urllib.request.Request(url, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}", "Accept-Language": "ko,en;q=0.8"})
    with urllib.request.build_opener(_HttpsOnly()).open(req, timeout=timeout) as r:
        return r.read(limit).decode("utf-8", "replace")


def get_json(url: str, timeout: float = 6.0):
    return json.loads(get_text(url, timeout))
