"""칼리 접속구 주소와 암호화(지문 고정), 바깥 서비스에 짧게 묻기."""
from __future__ import annotations

import base64
import hashlib
import json
import urllib.parse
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


def host_of(url: str, sites: tuple = ()) -> str:
    """https 주소의 서버 이름. 프로그램마다 다른 서버로 읽는 모양(\\, @)이거나 sites 밖이면 빈 글."""
    try:
        u = urllib.parse.urlparse(url or "")
        host = (u.hostname or "").lower().rstrip(".")
    except ValueError:
        return ""
    if u.scheme != "https" or "\\" in url or "@" in u.netloc or (sites and not any(host == s or host.endswith("." + s) for s in sites)):
        return ""
    return host


def same_gate(old_url: str, old_pin: str, new_url: str, new_pin: str) -> bool:
    """주소를 바꿔도 같은 칼리인지. 지문이 있으면 지문이 같아야 하고, 없으면 서버와 포트가 그대로여야 함."""
    if old_pin or new_pin:
        return old_pin == new_pin and old_url.startswith("wss://") == new_url.startswith("wss://")
    a, b = urllib.parse.urlparse(old_url), urllib.parse.urlparse(new_url)
    return (a.scheme, a.netloc) == (b.scheme, b.netloc)


def gate_id(url: str, pin: str) -> tuple[str, str]:
    """지금 이어진 접속구의 표시: (종류, 값). 접속구도 자기 값을 스스로 만들므로 종류만 알려 줌."""
    u = urllib.parse.urlparse(url)
    host = (u.hostname or "").lower().rstrip(".")
    if u.scheme == "wss" and pin:
        return "pin", pin.replace(":", "").strip().lower()
    if u.scheme == "ws" and host in ("127.0.0.1", "localhost", "::1"):
        return "local", ""
    return "host", host


def login_proof(seed: str, kind: str, name: str) -> tuple[str, str]:
    """디스코드 로그인의 확인값과 그 요약(PKCE, RFC 7636 S256). 접속구의 표시를 넣어 만들어 그 접속구에서만 쓸 수 있음."""
    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    proof = b64(hashlib.sha256(f"karly-login-1\n{kind}\n{name}\n{seed}".encode()).digest())
    return proof, b64(hashlib.sha256(proof.encode()).digest())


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
