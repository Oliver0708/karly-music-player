"""칼리 접속구 주소와 암호화(지문 고정) 설정."""
from __future__ import annotations

import aiohttp


def ssl_for(url: str, pin: str = ""):
    """wss + 지문이면 그 인증서만 믿음(포트 방식 자체 서명). 지문이 없으면 보통 인증서 검사. ws는 None."""
    if not url.startswith("wss://"):
        return None
    if pin:
        return aiohttp.Fingerprint(bytes.fromhex(pin.replace(":", "").strip().lower()))
    return True


def http_base(url: str) -> str:
    return url.replace("wss://", "https://", 1).replace("ws://", "http://", 1).rstrip("/")
