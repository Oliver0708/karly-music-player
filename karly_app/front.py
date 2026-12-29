"""안내소를 거쳐 칼리에게 부탁 하나 하기. 칼리의 주소를 아직 모르거나(처음 로그인), 알던 주소로 안 닿을 때만 씀.

안내소는 인터넷에 있는 작은 전달자(front, defaults.json). 앱과 칼리는 그 안에서 TLS로 말해서 안내소는 내용을 읽거나 바꿀 수 없음.
칼리인지는 신분 지문(front_pin)으로 확인하고, 다르면 아무것도 보내지 않고 끊음. 이미 연결된 앱은 안내소와 상관없음.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import ssl

import aiohttp

from .net import mend, trouble

log = logging.getLogger("karly.front")
ASK_S = 25
MAX_BYTES = 64 * 1024
_NAME = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_LINE = re.compile(rf"(wss://{_NAME}(?:\.{_NAME})+:([0-9]{{1,5}})/karly)#([0-9a-f]{{64}})")
TEXT = {
    "none": "이 앱에는 칼리를 찾는 길이 아직 들어 있지 않아요. 새 버전을 받아 주세요.",
    "off": "칼리가 지금 꺼져 있어요. 칼리가 켜지면 다시 눌러 주세요.",
    "busy": "지금 로그인하는 사람이 많아요. 잠시 뒤 다시 눌러 주세요.",
    "fake": "진짜 칼리인지 확인되지 않아서 로그인하지 않았어요. 칼리 관리자에게 알려 주세요.",
    "down": "지금은 로그인할 수 없어요. 인터넷을 확인하고 잠시 뒤 다시 눌러 주세요.",
}


class FrontError(Exception):
    def __init__(self, why: str, tip: str = ""):
        super().__init__(why)
        self.why, self.text = why, f"지금은 로그인할 수 없어요. {tip}" if tip else TEXT[why]


def place_of(line) -> tuple[str, str]:
    """칼리가 준 한 줄 → (주소, 지문). 딱 한 모양만. 조금이라도 다르면 빈 글 둘."""
    m = _LINE.fullmatch(line) if isinstance(line, str) and len(line) <= 400 else None
    return (m[1], m[3]) if m and 1 <= int(m[2]) <= 65535 else ("", "")


def ready(url: str, pin: str) -> bool:
    return bool(url) and bool(re.fullmatch(r"[0-9a-f]{64}", pin or ""))


async def ask(url: str, pin: str, payload: dict) -> dict:
    """부탁 한 줄에 답 한 줄. 안 되면 FrontError."""
    if not ready(url, pin):
        raise FrontError("none")
    try:
        return await asyncio.wait_for(_ask(url.rstrip("/") + "/app", pin, payload), ASK_S)
    except FrontError:
        raise
    except aiohttp.WSServerHandshakeError as e:
        log.info("안내소의 답: %s", e.status)
        raise FrontError({503: "off", 429: "busy"}.get(e.status, "down")) from None
    except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError) as e:      # ssl.SSLError는 OSError
        kind, line = trouble(e)
        log.info("안내소에 부탁하지 못함: %s", line)
        raise FrontError("down", mend(kind)) from None


async def _ask(url: str, pin: str, payload: dict) -> dict:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE      # 이름 대신 아래에서 신분 지문을 봄
    into, out = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = ctx.wrap_bio(into, out)
    async with aiohttp.ClientSession() as http, http.ws_connect(url, max_msg_size=MAX_BYTES, timeout=aiohttp.ClientWSTimeout(ws_close=3)) as ws:
        got = 0

        async def more() -> None:
            nonlocal got
            if (raw := out.read()):
                await ws.send_bytes(raw)
            m = await ws.receive()
            if m.type != aiohttp.WSMsgType.BINARY:
                raise FrontError("busy" if ws.close_code == 1013 else "down")
            got += len(m.data)
            if got > MAX_BYTES:
                raise FrontError("down")
            into.write(m.data)
        while True:
            try:
                tls.do_handshake()
                break
            except ssl.SSLWantReadError:
                await more()
        if hashlib.sha256(tls.getpeercert(True) or b"").hexdigest() != pin:
            raise FrontError("fake")                     # 여기까지는 아무것도 안 보냈음
        tls.write(json.dumps(payload).encode() + b"\n")
        line = b""
        while b"\n" not in line:
            try:
                line += tls.read(16384)
            except ssl.SSLWantReadError:
                await more()
        d = json.loads(line.partition(b"\n")[0])
        return d if isinstance(d, dict) else {}
