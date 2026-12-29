"""칼리 접속구 주소와 암호화(지문 고정), 바깥 서비스에 짧게 묻기."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import socket
import ssl
import sys
import urllib.parse
import urllib.request

import aiohttp

from . import APP_VERSION, FILE_NAME
from .names import fit


# yt-dlp는 그냥 두면 같이 넣은 인증서 목록만 믿음: 윈도우에서는 앱처럼 윈도우가 믿는 것(백신의 것)도 같이 보게 함(paths.use_bundled_certs)
YTDLP = {"compat_opts": ["no-certifi"]} if sys.platform == "win32" else {}


def ssl_for(url: str, pin: str = ""):
    """wss + 지문이면 그 인증서만 믿음(포트 방식 자체 서명). 지문이 없으면 보통 인증서 검사. ws는 None."""
    if not url.startswith("wss://"):
        return None
    if pin:
        return aiohttp.Fingerprint(bytes.fromhex(pin.replace(":", "").strip().lower()))
    return True


# 여기 있는 사이트는 적힌 서버만 그 사이트로 봄. 나머지(다른 주소를 담는 재생기 등)는 아님
FRONTS = {"youtube.com": ("", "www", "m", "music"), "youtu.be": ("", "www"), "soundcloud.com": ("", "www", "m", "on", "api")}
_HOST = re.compile(r"(?=.{1,253}\Z)[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63})*")
_LINK = re.compile(r"(https?)://([^/?#]+)([^#]*)(?:#.*)?", re.I | re.S)


def _in_site(host: str, site: str) -> bool:
    if site in FRONTS:
        return any(host == (f"{front}.{site}" if front else site) for front in FRONTS[site])
    return host == site or host.endswith("." + site)


def read_link(url, sites: tuple = ()) -> tuple[str, str]:
    """링크를 읽는 단 한 곳: (다시 만든 https 주소, 서버 이름). 조금이라도 이상하거나 sites 밖이면 빈 글 둘.
    서버 이름은 소문자와 숫자와 줄표와 점만. 괄호와 1000자 넘는 것은 칼리의 접속구와 똑같이 거절. 프로그램마다 다르게 읽을 수 있는 모양은 받지 않음.
    """
    url = url.strip(" ") if isinstance(url, str) else ""
    if not url or len(url) > 1000 or any(c in "\\<>\"()[]" or c.isspace() or not c.isprintable() for c in url):
        return "", ""
    m = _LINK.fullmatch(url)
    if not m or m[1].lower() != "https":
        return "", ""
    host, _, port = m[2].lower().partition(":")
    host = host[:-1] if host.endswith(".") else host
    if not _HOST.fullmatch(host) or port not in ("", "443") or (sites and not any(_in_site(host, s) for s in sites)):
        return "", ""
    rest = m[3] if m[3].startswith("/") else "/" + m[3] if m[3] else ""
    return f"https://{host}{rest}", host


def host_of(url: str, sites: tuple = ()) -> str:
    return read_link(url, sites)[1]


def link_in(url: str, sites: tuple) -> str:
    return read_link(url, sites)[0]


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
    req = urllib.request.Request(url, headers={"User-Agent": f"{FILE_NAME}/{APP_VERSION}", "Accept-Language": "ko,en;q=0.8"})
    with urllib.request.build_opener(_HttpsOnly()).open(req, timeout=timeout) as r:
        return r.read(limit).decode("utf-8", "replace")


def get_json(url: str, timeout: float = 6.0):
    return json.loads(get_text(url, timeout))


def trouble(e: BaseException) -> tuple[str, str]:
    """https가 안 된 까닭: (종류, 기록에 남길 한 줄). 한 줄에는 종류와 번호와 인증서가 안 맞는 까닭만, 주소는 안 넣음.
    clock 컴퓨터의 시각이 틀림, cert 인증서를 못 믿음, blocked 이 컴퓨터의 무언가가 막음, offline 인터넷이 없음, slow 답이 없음, other 그 밖."""
    why = next((x for x in (getattr(e, "certificate_error", None), getattr(e, "os_error", None), getattr(e, "reason", None)) if isinstance(x, BaseException)), e)
    no = getattr(why, "winerror", None) or getattr(why, "errno", None)
    if isinstance(why, ssl.SSLCertVerificationError):
        no = why.verify_code
        kind = "clock" if no in (9, 10) else "cert"           # 아직 시작 안 함, 이미 끝남: 큰 사이트의 인증서가 그럴 일은 없음
    elif isinstance(why, socket.gaierror):
        kind = "offline"
    elif no in (13, 10013):                                    # 윈도우: 방화벽이나 백신이 연결을 막으면 '접근 거부'
        kind = "blocked"
    elif no in (50, 51, 65, 101, 113, 1231, 1232, 10050, 10051, 10065):       # 네트워크에 닿지 않음(Mac, Linux, Windows)
        kind = "offline"
    elif isinstance(why, (asyncio.TimeoutError, TimeoutError)) or no in (60, 110, 121, 10060):
        kind = "slow"
    else:
        kind = "other"
    return kind, " ".join(str(x) for x in (kind, type(e).__name__, no, str(getattr(why, "verify_message", "")).split("'")[0].strip()) if x not in (None, ""))


def mend(kind: str) -> str:
    """사람이 해 볼 것 한 줄. 까닭을 모르면 빈 글."""
    return fit({"clock": "이 컴퓨터의 날짜와 시각이 맞지 않는 것 같아요.", "cert": "백신이나 VPN이 {앱}의 연결을 가로채는지 확인해 주세요.",
                "blocked": "방화벽이나 백신이 {앱}를 막고 있는 것 같아요.", "offline": "인터넷이 안 되는 것 같아요."}.get(kind, ""))
