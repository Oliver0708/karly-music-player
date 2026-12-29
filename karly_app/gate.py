"""칼리 접속구와의 연결.

GateLink    늘 켜 두는 연결 하나: 로그인 확인, 서버 목록, 채팅, 같이 듣는 사람, 새 버전 알림.
ShareRun    다 같이 듣기 한 곡마다 여는 연결: 공유 시작, Opus 조각 송출, 일시정지/스킵/정지, 칼리 이어받기.

접속구는 연결 하나에 공유 한 번만 받으므로 곡마다 새로 엽니다. 공유 연결은 처음부터 1초마다 ping을 보내서
인코딩이나 음원 찾기가 오래 걸려도 칼리가 앱이 끊긴 줄 알지 않게 합니다(12월 26일 실제 시험에서 찾은 문제).
"""
from __future__ import annotations

import asyncio
import json
import logging
import platform
import secrets
import struct
import time
import urllib.parse
import webbrowser
from collections import deque
from typing import Awaitable, Callable, Optional

import aiohttp
from aiohttp import web

from . import APP_VERSION, PROTO, front, login_page
from .encoder import opus_frames
from .media import WHY_TEXT, AudioError, Track, clean_error, forget_address
from .names import SHORT, fit
from .net import gate_id, http_base, login_proof, ssl_for
from .timeline import Timeline

log = logging.getLogger("karly.gate")
VER = {"proto": PROTO, "app_version": APP_VERSION}
HEADER = struct.Struct(">II")
FRAME_MS = 20
START_FRAMES = 30              # 칼리는 0.6초 분량이 모이면 틀기 시작함
PREBUFFER_FRAMES = 50          # 처음 1초 분량은 한꺼번에 보내 칼리 버퍼를 채움
BLOCKED = 4003                 # 접속구가 여러 번 틀린 곳을 잠시 막을 때의 닫는 번호
DENIED_S = 60.0                # 쓸 수 없다는 답을 받은 뒤 다시 물어보는 간격(허가되면 저절로 열리게)
NOW_MAX_S = 1.5                     # 칼리의 답이 늦으면 이만큼까지만 흐른 것으로 봄
AUTHORIZE_URL = "https://discord.com/oauth2/authorize"
Emit = Callable[[str, dict], None]

REFUSALS = {
    "update_required": fit("{앱}가 옛 버전이에요. 새 버전을 받아 주세요."),
    "gate_outdated": "칼리 쪽 접속구가 이 앱보다 옛 버전이에요. 칼리 관리자에게 알려 주세요.",
    "login_expired": "로그인이 풀렸어요. 다시 로그인해 주세요.",
}
NOT_KARLY = fit("칼리가 맞는지 확인되지 않아서 연결하지 않았어요. 백신이나 VPN이 {앱}의 연결을 가로채는지 확인해 주세요.")
MANY_FAILS = "로그인이 여러 번 틀려서 칼리가 잠시 막아 뒀어요. 몇 분 뒤에 다시 해 주세요."
SHARE_REASONS = {
    "no_karly": "칼리가 없는 서버예요. 이 서버에선 링크 복사만 할 수 있어요.",
    "not_member": "이 서버의 멤버가 아니에요.",
    "not_in_voice": "통화방에 먼저 들어가 주세요.",
    "karly_elsewhere": "칼리가 이 서버의 다른 통화방에 있어요.",
    "karly_busy": "칼리가 다른 음악을 틀고 있어요.",
    "queue_full": "이 서버의 대기열에 내 곡이 너무 많아요. 앞의 곡이 끝난 뒤에 다시 해 주세요.",
}


STOP_CAUSES = {
    "room_deleted": "통화방이 없어져서 서버 재생이 끝났어요.",
    "empty": "통화방에 듣는 사람이 없어서 서버 재생이 끝났어요.",
    "bot_left": "칼리가 통화방에서 나가서 서버 재생이 끝났어요.",
    "not_approved": "칼리가 이 서버를 더는 허가하지 않아서 서버 재생이 끝났어요.",
    "bot_moved": "칼리가 다른 통화방으로 옮겨져서 서버 재생이 끝났어요.",
    "unknown": "칼리가 재생을 멈춰서 서버 재생이 끝났어요.",
}


def stop_text(d: dict, me: str = "") -> str:
    """통화방 쪽에서 멈춘 까닭. 확실할 때만 누가 눌렀는지 말하고, 옛 접속구라 까닭을 모르면 사람 탓을 하지 않음."""
    if d.get("cause") == "person" and (d.get("by") or d.get("by_id")):
        who = "" if me and str(d.get("by_id")) == me else f"{d.get('by') or '누군가'}님이 "
        return who + ("칼리를 통화방에서 내보내서 서버 재생이 끝났어요." if d.get("act") == "leave" else "정지를 눌러서 서버 재생이 끝났어요.")
    return STOP_CAUSES.get(d.get("cause"), "통화방에서 재생이 멈춰서 서버 재생이 끝났어요.")


def device_name(custom: str = "") -> str:
    return (custom or f"{SHORT} ({platform.node() or platform.system()})")[:60]


class GateLink:
    """늘 켜 두는 연결. 끊기면 1, 2, 5, 10, 30초 간격으로 다시 붙습니다."""

    def __init__(self, get_url: Callable[[], str], get_pin: Callable[[], str], get_token: Callable[[], Optional[str]],
                 emit: Emit, get_front: Callable[[], tuple] = lambda: ("", "")):
        self.get_front = get_front                       # 안내소의 (주소, 칼리의 신분 지문)
        self.get_url, self.get_pin, self.get_token, self.emit = get_url, get_pin, get_token, emit
        self.ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self.hello: dict = {}
        self.state = "off"           # off | connecting | online | offline | login | denied | update_required | gate_outdated
        self._task: Optional[asyncio.Task] = None
        self._wake = asyncio.Event()
        self._session: Optional[aiohttp.ClientSession] = None
        self.chat_guild: Optional[str] = None
        self._odd: set = set()
        self.on_bytes: Callable[[bytes], None] = lambda raw: None      # 같이 듣기에서 받는 소리 조각

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())
        self._wake.set()

    def reconnect(self) -> None:
        self._wake.set()
        if self.ws is not None and not self.ws.closed:
            asyncio.create_task(self.ws.close())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        if self._session:
            await self._session.close()

    def _set(self, state: str, **extra) -> None:
        self.state = state
        self.emit("conn", {"state": state, **extra})

    async def _run(self) -> None:
        self._session = aiohttp.ClientSession()
        delays = [1, 2, 5, 10, 30]
        fails = 0
        while True:
            url, token = self.get_url(), self.get_token()
            if not url:
                self._set("off", message="디스코드로 로그인해 주세요.")
            elif not token:
                self._set("login")
            else:
                result = await self._session_once(url, token)
                if result == "ok":
                    fails = 0
                elif result in ("login", "update_required", "gate_outdated"):
                    pass                         # 사람이 무언가 해야 하니 다시 붙지 않고 기다림
                elif result == "denied":
                    try:
                        await asyncio.wait_for(self._wake.wait(), DENIED_S)
                    except asyncio.TimeoutError:
                        pass
                    self._wake.clear()
                    continue
                else:
                    fails = 1 if result == "closed" else fails + 1       # 잘 이어져 있다가 끊긴 것이면(칼리를 다시 켤 때) 바로 다시 붙음
                    self._set("offline", message="칼리가 아직 확인해 줄 수 없대요. 잠시 뒤 저절로 다시 물어봐요." if result == "wait" else MANY_FAILS if result == "blocked" else NOT_KARLY if result == "fingerprint" else "칼리에 연결할 수 없어요. 칼리가 켜져 있는지 확인해 주세요.",
                              retry_s=delays[min(fails - 1, len(delays) - 1)])
                    try:
                        await asyncio.wait_for(self._wake.wait(), delays[min(fails - 1, len(delays) - 1)])
                    except asyncio.TimeoutError:
                        pass
                    self._wake.clear()
                    continue
            self._wake.clear()
            await self._wake.wait()
            self._wake.clear()

    async def _session_once(self, url: str, token: str) -> str:
        self._set("connecting")
        try:
            ws = await self._session.ws_connect(url, ssl=ssl_for(url, self.get_pin()), heartbeat=20,
                                                timeout=aiohttp.ClientWSTimeout(ws_close=5))
        except aiohttp.ServerFingerprintMismatch:
            log.info("connect failed: 지문이 다름")
            return "fingerprint"
        except Exception as e:
            log.info("connect failed: %s: %s", type(e).__name__, "" if isinstance(e, aiohttp.ClientConnectorError) else clean_error(e))      # 주소는 안 남김
            return "down"
        self.ws = ws
        try:
            await ws.send_json({"type": "hello", "token": token, **VER})
            first = await asyncio.wait_for(ws.receive(), 10)
            hello = json.loads(first.data) if first.type == aiohttp.WSMsgType.TEXT else {}
            if not isinstance(hello, dict):
                hello = {}
            if ws.close_code == BLOCKED:
                return "blocked"
            kind = hello.get("type")
            if kind != "hello_ok":
                if hello.get("why"):             # 칼리가 허가한 서버에 없는 사람. 로그인은 남겨 두고, 다시 허가되면 이어짐
                    self._set("denied", why=hello["why"])
                    return "denied"
                if kind == "access_wait":        # 칼리가 막 켜졌거나 디스코드가 대답하지 않음
                    return "wait"
                if kind == "login_expired":
                    self.emit("login_expired", hello)
                    self._set("login", message=REFUSALS["login_expired"])
                    return "login"
                if kind in ("update_required", "gate_outdated"):
                    self._set(kind, message=REFUSALS[kind], download=hello.get("download"),
                              latest=hello.get("latest_app"))
                    return kind
                return "down"
            self.hello = hello
            self._set("online")
            self._pass("hello", hello)
            if self.chat_guild:
                await ws.send_json({"type": "chat_join", "guild_id": self.chat_guild})
            async for m in ws:
                if m.type == aiohttp.WSMsgType.TEXT:
                    try:
                        data = json.loads(m.data)
                    except (ValueError, RecursionError):
                        continue
                    if not isinstance(data, dict):
                        continue
                    if data.get("type") == "logged_out":
                        if data.get("why"):
                            self._set("denied", why=data["why"])
                            return "denied"
                        self.emit("login_expired", data)
                        self._set("login", message="이 기기의 로그인이 끊겼어요.")
                        return "login"
                    self._pass("gate", data)
                elif m.type == aiohttp.WSMsgType.BINARY:
                    self._pass("", m.data)
            return "closed"
        except (asyncio.TimeoutError, aiohttp.ClientError, ValueError) as e:
            log.info("gate session error: %s: %s", type(e).__name__, clean_error(e))
            return "down"
        except Exception as e:                           # 뜻밖의 모양: 연결 일이 죽지 않게, 잠시 뒤 다시 붙음
            log.warning("gate session: %s: %s", type(e).__name__, clean_error(e))
            return "down"
        finally:
            self.ws = None
            if not ws.closed:
                await ws.close()

    def _pass(self, kind: str, data) -> None:
        """받은 말 하나를 앱에 넘김. 그 말 하나가 잘못돼도 연결은 그대로. 같은 까닭은 한 번만 기록."""
        try:
            self.emit(kind, data) if kind else self.on_bytes(data)
        except Exception as e:
            what = (kind and str(data.get("type"))[:40], type(e).__name__)
            if what not in self._odd and len(self._odd) < 50:
                self._odd.add(what)
                log.warning("칼리의 말을 읽지 못함: %s: %s", what[0] or "소리", f"{what[1]} {clean_error(e, 80)}")

    async def send(self, payload: dict) -> bool:
        if self.ws is None or self.ws.closed:
            return False
        try:
            await self.ws.send_json(payload)
            return True
        except Exception:
            return False

    async def send_bytes(self, raw: bytes) -> bool:
        if self.ws is None or self.ws.closed:
            return False
        try:
            await self.ws.send_bytes(raw)
            return True
        except Exception:
            return False

    async def join_chat(self, guild_id: str) -> None:
        self.chat_guild = guild_id
        await self.send({"type": "chat_join", "guild_id": guild_id})

    # ---- 한 번만 여는 짧은 연결들 (로그인)
    async def _one_shot(self, payload: dict) -> dict:
        url = self.get_url()
        async with aiohttp.ClientSession() as http:
            async with http.ws_connect(url, ssl=ssl_for(url, self.get_pin())) as ws:
                await ws.send_json({**payload, **VER})
                msg = await asyncio.wait_for(ws.receive(), 15)
                if ws.close_code == BLOCKED:
                    return {"type": "blocked"}
                got = json.loads(msg.data) if msg.type == aiohttp.WSMsgType.TEXT else {}
                return got if isinstance(got, dict) else {}

    async def check_health(self, url: str = "", pin: str = "") -> tuple[bool, str]:
        """주소를 주면 그곳에, 안 주면 지금 쓰는 칼리에 닿아 봄. 로그인 열쇠는 안 보냄."""
        url, pin = (url, pin) if url else (self.get_url(), self.get_pin())
        try:
            async with aiohttp.ClientSession() as http, http.get(
                    http_base(url) + "/health", ssl=ssl_for(url, pin),
                    allow_redirects=False, timeout=aiohttp.ClientTimeout(total=8)) as r:
                ok = r.status == 200 and (await r.content.read(64)).strip() == b"karly ok"
                return ok, "칼리 접속구까지 닿았어요." if ok else "응답이 이상해요."
        except aiohttp.ServerFingerprintMismatch:
            return False, "인증서 지문이 달라요. 접속하지 않았어요."
        except Exception as e:
            return False, f"닿지 않았어요 ({type(e).__name__})"

    async def pair(self, code: str, device: str) -> dict:
        return await self._one_shot({"type": "pair", "code": code.strip(), "device": device})

    async def oauth_info(self) -> dict:
        return await self._one_shot({"type": "oauth_info"})

    async def ask_front(self, payload: dict) -> dict:
        """안내소를 거쳐 칼리에게. 안 되면 front.FrontError."""
        return await front.ask(*self.get_front(), {**payload, **VER})

    async def where(self, token: str) -> dict:
        """알던 주소로 안 닿을 때: 칼리가 지금 쓰는 주소. 허가된 서버에 없으면 그 까닭."""
        return await self.ask_front({"type": "where", "token": token})

    async def login(self, device: str, browser=webbrowser.open, timeout_s: float = 180) -> dict:
        """디스코드 로그인 창: 브라우저에서 승인 → PC 안 주소(127.0.0.1)로 code가 돌아옴 → 칼리에게 넘김.
        Client Secret은 칼리 쪽에만 있어서 앱은 모름."""
        prev = getattr(self, "_login_wait", None)
        if prev is not None and not prev.done():        # 로그인 버튼을 또 누름: 앞의 기다림을 접고 새로 엶(포트가 겹쳐 OSError 나던 것)
            prev.set_result({"replaced": "1"})
            closed = self._login_closed
            await asyncio.wait_for(closed.wait(), 10)
        self._login_closed = asyncio.Event()
        got: asyncio.Future = asyncio.get_running_loop().create_future()
        self._login_wait = got
        try:
            return await self._login(got, device, browser, timeout_s)
        finally:
            if not got.done():
                got.cancel()

    async def _login(self, got: asyncio.Future, device: str, browser, timeout_s: float) -> dict:
        closed = self._login_closed
        try:
            return await self._login_window(got, device, browser, timeout_s, closed)
        finally:
            closed.set()

    async def _login_window(self, got, device, browser, timeout_s, closed) -> dict:
        where = self.get_url(), self.get_pin()           # 로그인을 시작한 접속구. 도중에 주소를 바꾸면 그만둠
        # 칼리의 주소를 알면 바로, 모르거나 안 닿으면 안내소를 거쳐서. 이미 쓰던 사람은 안내소가 꺼져 있어도 다시 로그인할 수 있음
        info, near = None, bool(where[0])
        if near:
            try:
                info = await self.oauth_info()
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError):
                if not front.ready(*self.get_front()):
                    raise
                near = False
        if info is None:
            info = await self.ask_front({"type": "oauth_info"})
        if got.done():
            return {"type": "login_failed", "reason": "replaced"}
        if info.get("type") in ("gate_outdated", "update_required", "blocked"):
            return {"type": "login_failed", "reason": info["type"]}
        redirect = urllib.parse.urlparse(str(info.get("redirect_uri") or ""))
        if info.get("type") != "oauth_info" or redirect.scheme != "http" or redirect.hostname not in ("127.0.0.1", "localhost"):
            return {"type": "login_failed", "reason": "oauth_off"}
        if not info.get("check"):                        # 0.1.8까지의 접속구: 로그인 방식이 다름. 이미 한 로그인은 그대로 씀
            return {"type": "login_failed", "reason": "gate_login_old"}
        kind, name = gate_id(*where) if near else ("front", self.get_front()[1])
        seed = secrets.token_urlsafe(32)
        state = secrets.token_urlsafe(16)

        async def callback(request: web.Request) -> web.Response:
            if request.query.get("state") != state:      # 먼저 열렸던 옛 승인 창이나 남의 요청: 무시하고 계속 기다림
                return login_page.page("old", 400)
            if not got.done():
                got.set_result(dict(request.query))
            return login_page.page("ok" if request.query.get("code") else "cancel")
        app = web.Application()
        app.router.add_get(redirect.path or "/", callback)
        runner = web.AppRunner(app, access_log=None, tcp_keepalive=False)          # 로그인 코드가 기록 파일에 남지 않게
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", redirect.port or 80).start()   # 내 PC 안에서만 받음
        try:
            q = urllib.parse.urlencode({"response_type": "code", "client_id": info["client_id"],
                                        "scope": "identify", "state": state,
                                        "redirect_uri": info["redirect_uri"],
                                        "code_challenge": login_proof(seed, kind, name)[1], "code_challenge_method": "S256"})
            browser(f"{AUTHORIZE_URL}?{q}")
            res = await asyncio.wait_for(got, timeout_s)
        except asyncio.TimeoutError:
            return {"type": "login_failed", "reason": "timeout"}
        finally:
            await runner.cleanup()
            closed.set()                                 # 포트를 비웠으니 새 로그인이 열 수 있음
        if res.get("replaced"):
            return {"type": "login_failed", "reason": "replaced"}
        if res.get("state") != state or not res.get("code"):
            return {"type": "login_failed", "reason": "cancelled"}
        if where != (self.get_url(), self.get_pin()):
            return {"type": "login_failed", "reason": "moved"}
        ask = {"type": "login", "code": res["code"], "device": device, "check": seed, "to": kind}
        done = await (self._one_shot(ask) if near else self.ask_front(ask))
        return done if where == (self.get_url(), self.get_pin()) else {"type": "login_failed", "reason": "moved"}

    async def logout(self) -> bool:
        """이 기기만 로그아웃(칼리 쪽 토큰 지움)."""
        url, token = self.get_url(), self.get_token()
        if not url or not token:
            return False
        try:
            async with aiohttp.ClientSession() as http:
                async with http.ws_connect(url, ssl=ssl_for(url, self.get_pin())) as ws:
                    await ws.send_json({"type": "hello", "token": token, "bye": True, **VER})      # bye: 막힌 사람도 로그아웃되게(옛 접속구는 모르고 지나감)
                    first = await asyncio.wait_for(ws.receive_json(), 10)
                    if first.get("type") == "logged_out":
                        return True
                    if first.get("type") == "hello_ok":
                        await ws.send_json({"type": "logout"})
                        await asyncio.wait_for(ws.receive(), 5)
                        return True
        except Exception as e:
            log.info("logout failed: %s", type(e).__name__)
        return False

    async def upload(self, path: str, token: str) -> tuple[Optional[str], str]:
        """대체 링크 없는 개인 파일을 칼리에 미리 올림(100MB까지). 다 틀면 칼리가 지움."""
        url = self.get_url()
        try:
            async with aiohttp.ClientSession() as http:
                with open(path, "rb") as f:
                    async with http.post(http_base(url) + "/upload", data=f, ssl=ssl_for(url, self.get_pin()),
                                         headers={"Authorization": f"Bearer {token}", "X-Karly-Proto": str(PROTO)},
                                         timeout=aiohttp.ClientTimeout(total=600)) as r:
                        if r.status == 200:
                            return "upload:" + (await r.json())["upload_id"], ""
                        err = (await r.json(content_type=None) or {}).get("error", str(r.status))
                        return None, {"too_big": "파일이 너무 커요(100MB까지).",
                                      "too_many": "올려 둔 파일이 너무 많아요.",
                                      "full": "칼리에 지금은 파일을 더 둘 자리가 없어요.", "too_slow": "올리는 데 너무 오래 걸렸어요.",
                                      "auth": "로그인이 풀렸어요."}.get(err, f"올리기 실패({err})")
        except Exception as e:
            return None, f"올리기 실패({type(e).__name__})"


class ShareRun:
    """다 같이 듣기 한 곡. 상태는 emit('share', {...})로 화면에 알립니다."""

    def __init__(self, url: str, pin: str, token: str, track: Track, guild_id: str, start_ms: int,
                 fallback: Optional[str], emit: Emit,
                 prepare: Optional[Callable[[Track], Awaitable[Track]]] = None, fade_ms: int = 0, fade_in: bool = False,
                 speed: float = 1.0, keep_pitch: bool = True):
        self.url, self.pin, self.token = url, pin, token
        self.track, self.guild_id, self.start_ms, self.fallback = track, guild_id, int(start_ms), fallback
        self.emit = emit
        self.prepare = prepare
        # 칼리는 한 번에 한 곡만 받아서 두 곡을 겹쳐 보낼 수 없음. 대신 끝을 줄이고 다음 곡의 처음을 키움.
        # 합쳐서 정한 길이가 되게 반씩. 보내는 조각 수와 위치는 그대로라 이어받기에는 영향이 없음
        self.half_s = fade_ms / 2000
        self.fade_in = fade_in
        self.speed, self.keep_pitch = speed, keep_pitch
        self.ws: Optional[aiohttp.ClientWebSocketResponse] = None
        self.phase = "starting"      # starting | queued | live | paused | karly | finished | denied | error
        self.reason = ""
        self.end_reason = ""         # finished | skipped | stopped | ... (칼리가 알려 준 끝난 이유)
        self.ended: dict = {}        # 칼리가 알려 준 끝난 까닭 (cause, by, act)
        self.code = ""               # 공유를 거절한 까닭
        self.played_ms = int(start_ms)
        self.sent_ms = int(start_ms)
        self.now_moving = False      # 통화방 소리가 정말 나가는 중인지(칼리는 시작할 때와 끊긴 뒤에 조금 모았다가 틂)
        self._now = (int(start_ms), time.monotonic())        # 마지막으로 안 자리와 그때
        self._skips: list = []       # 지금 보내는 소리에 정말 걸린 건너뛸 구간
        self._pings = self._pongs = self._old_pongs = 0
        self.bitrate_k = 96
        self.lufs: Optional[float] = None
        self.queue_pos = 0
        self._paused = False
        self._stop = False
        self.unopened = ""           # 새 주소로도 못 연 곡: 사람에게 할 말
        self.handed = False          # 칼리에게 넘겼음
        self.taking_back = False     # 칼리가 틀던 내 곡을 되가져오는 연결
        self.lead_ms = 0             # 칼리가 틀던 곡을 되가져올 때: 이만큼 뒤에 나갈 자리부터 보냄. 그때까지는 칼리가 계속 틂
        self.broke_at = 0.0          # 끊겼거나 칼리가 이어받은 때
        self.replaced = False        # 앱이 다른 곡으로 바꾸거나 끝내려고 멈춘 곡
        self._seek_to: Optional[int] = None
        # 내 PC에서도 듣기(along.py)에 알려 줌: 곧 이 자리부터 나감, 이 자리의 소리가 이때 통화방에서 남
        self.on_load: Callable[[int], None] = lambda pos: None
        self.on_begin: Callable[[int, float], None] = lambda pos, when: None
        self.on_tell: Callable[[int, float], None] = lambda pos, when: None      # 칼리가 이 자리를 이때 내보내고 있었음(1초에 한 번)
        self._asked: deque[float] = deque()          # 답을 기다리는 ping을 보낸 때
        self._trips: deque[float] = deque(maxlen=20)      # 오가는 데 걸린 시간(초)
        self._begun, self._from = False, int(start_ms)
        self._ok = asyncio.Event()
        self._done = asyncio.Event()
        self.task: Optional[asyncio.Task] = None

    @property
    def now_ms(self) -> int:
        """지금 통화방에 나가는 자리. 칼리는 1초에 한 번만 알려 주므로(played_ms) 그 뒤 흐른 시간을 더함: 가사가 밀리지 않게.
        짐작이라 보여 주는 데만 씀. 보낸 데보다 앞서가지 않음."""
        if self.phase not in ("live", "paused"):
            return self.played_ms
        pos, at = self._now
        if self.phase == "paused" or not self.now_moving:
            return pos
        gone = min(time.monotonic() - at, NOW_MAX_S) * 1000
        return max(pos, min(self.sent_ms, Timeline(pos, self.speed, self._skips).at(gone)))

    def _mark(self, pos_ms: int, moving: bool) -> None:
        self._now, self.now_moving = (int(pos_ms), time.monotonic()), moving

    def _hold(self, on: bool) -> None:
        """일시정지와 다시 틀기."""
        pos = self.now_ms
        self._paused, self.phase = on, "paused" if on else "live"
        self._mark(pos, not on)

    def _push(self, **extra) -> None:
        self.emit("share", {"phase": self.phase, "guild_id": self.guild_id, "track_id": self.track.id,
                            "played_ms": self.played_ms, "bitrate_k": self.bitrate_k, "queue_pos": self.queue_pos,
                            "reason": self.reason, "end_reason": self.end_reason, **extra})

    def start(self) -> asyncio.Task:
        self.task = asyncio.create_task(self._run())
        return self.task

    async def _send(self, payload: dict) -> None:
        if self.ws is not None and not self.ws.closed:
            try:
                await self.ws.send_json(payload)
            except Exception:
                pass

    # ---- 앱에서 누른 버튼
    async def pause(self) -> None:
        if self.phase == "live":
            self._hold(True)
            await self._send({"type": "pause"})
            self._push()

    async def resume(self) -> None:
        if self.phase == "paused":
            self._hold(False)
            await self._send({"type": "resume"})
            self._push()

    async def seek(self, pos_ms: int) -> None:
        if self.phase in ("live", "paused"):
            self._seek_to = max(0, int(pos_ms))

    def set_speed(self, v: float, keep_pitch: bool = True) -> None:
        """배속과 음정: 지금 들리는 자리부터 새 빠르기로 다시 보냄. 위치는 늘 곡 안의 자리라 칼리가 이어받아도 맞음."""
        if (v, v == 1.0 or keep_pitch) != (self.speed, self.speed == 1.0 or self.keep_pitch):
            self.speed, self.keep_pitch = v, keep_pitch
            if self.phase in ("live", "paused") and self._seek_to is None:
                self._seek_to = self.played_ms

    async def stop(self) -> None:
        """서버 재생 끝내기: 칼리도 멈춤."""
        self._stop = True
        await self._send({"type": "stop"})

    async def handoff(self, rest: bool = False) -> None:
        """칼리에게 넘기기(앱을 닫거나 PC가 잠들기 전): 칼리가 지금 자리부터 이어서 틂. rest: 남은 대기열까지."""
        self._stop = True
        if not self.handed:                      # 닫으며 한 번 더 불려도 처음 고른 대로
            self.handed = True
            await self._send({"type": "handoff", "rest": rest})

    async def leave(self) -> None:
        """연결만 닫음: 칼리가 이어서 틀고 있는 소리는 그대로."""
        self._stop = True
        if self.ws is not None and not self.ws.closed:
            await self.ws.close()

    @property
    def over(self) -> bool:
        """끊긴 뒤로 칼리가 이 곡을 끝까지 틀었을 시간이 지났는지."""
        return bool(self.broke_at and self.fallback and self.track.duration_ms) and \
            self.played_ms + (time.monotonic() - self.broke_at) * 1000 > self.track.duration_ms - 2000

    @property
    def cut_off(self) -> bool:
        """칼리와 이어져 있지 않아서, 이 곡이 끝나도 앱이 다음 곡을 이어 보내지 않음."""
        return self.phase in ("error", "denied") or (self.phase == "karly" and self._done.is_set())

    # ---- 본체
    async def _run(self) -> None:
        try:
            async with aiohttp.ClientSession() as http:
                self.ws = await http.ws_connect(self.url, ssl=ssl_for(self.url, self.pin), heartbeat=20)
                await self.ws.send_json({"type": "hello", "token": self.token, **VER})
                first = await asyncio.wait_for(self.ws.receive_json(), 10)
                if first.get("type") != "hello_ok":
                    self.phase, self.reason = "error", REFUSALS.get(first.get("type"), "칼리가 접속을 거절했어요.")
                    self._push(refusal=first.get("type"), download=first.get("download"))
                    return
                pinger = asyncio.create_task(self._pinger())     # 맨 먼저 ping: 무엇이 오래 걸려도 끊긴 걸로 안 보이게
                reader = asyncio.create_task(self._reader())
                try:
                    await self.ws.send_json({"type": "share_start", "guild_id": str(self.guild_id),
                                             "title": self._title(), "start_ms": self.start_ms,
                                             "fallback": self.fallback, "duration_ms": self.track.duration_ms,
                                             # 칼리 음악 채널 패널에 보여 줄 것
                                             "track": self.track.title[:200], "artist": self.track.artist[:200],
                                             "page_url": self.track.page_url if self.track.kind == "web" else "",
                                             "thumb": self.track.thumb if self.track.kind == "web" else "",
                                             "n": self.track.id,
                                             "back": True})     # 끊긴 뒤 칼리가 틀던 내 곡이면 줄을 서지 않고 그 자리부터 이어받음
                    waiter = asyncio.create_task(self._ok.wait())
                    await asyncio.wait({waiter, reader}, return_when=asyncio.FIRST_COMPLETED)
                    waiter.cancel()
                    if self._ok.is_set() and not self._stop:
                        await self._stream()
                    await asyncio.wait({reader}, timeout=None if not reader.done() else 0)
                finally:
                    pinger.cancel()
                    reader.cancel()
        except Exception as e:
            log.warning("share error: %s: %s, 위치 %d초", type(e).__name__, clean_error(e), self.played_ms // 1000)
            self.broke_at = self.broke_at or time.monotonic()
            if isinstance(e, AudioError):
                await self._send({"type": "broken", "why": e.why})      # 칼리의 기록에 끊긴 까닭이 남게(글은 안 보내고 종류만)
            if self.phase not in ("finished", "karly", "denied"):
                self.phase, self.reason = "error", (WHY_TEXT[e.why] if self.track.kind == "web" else "이 파일을 열지 못했어요.") if isinstance(e, AudioError) else f"칼리와 연결이 끊겼어요 ({type(e).__name__})"
                self._push()
        finally:
            if self.ws is not None and not self.ws.closed:
                await self.ws.close()
            self._done.set()

    def _title(self) -> str:
        return (f"{self.track.artist} - {self.track.title}" if self.track.artist else self.track.title)[:200]

    async def _pinger(self) -> None:
        while self.ws is not None and not self.ws.closed:
            self._pings += 1
            self._asked.append(time.monotonic())
            await self._send({"type": "ping"})
            await asyncio.sleep(1.0)

    async def _reader(self) -> None:
        async for m in self.ws:
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            d = json.loads(m.data)
            kind = d.get("type")
            if kind == "pong":
                self._pongs += 1
                trip = time.monotonic() - self._asked.popleft() if self._asked else 0.0
                self._trips.append(trip)
                if self.phase in ("live", "paused"):
                    self.played_ms = int(d.get("played_ms") or self.played_ms)
                    if self._pongs > self._old_pongs:            # 자리를 옮기기 전에 물어본 것의 답은 옛 자리
                        moved = self.played_ms > self._now[0]
                        self._mark(self.played_ms, moved)
                        if moved and self.phase == "live" and trip < min(self._trips) + 0.08:      # 길이 막혀 늦게 온 답은 시각을 못 믿음
                            self.on_tell(self.played_ms, time.monotonic() - trip / 2)
                    self._push()
            elif kind == "share_ok":
                self.bitrate_k = int(d.get("bitrate_k") or 96)
                self.lufs = d.get("loudness_lufs")
                if isinstance(d.get("start_ms"), int):       # 칼리가 틀던 곡을 되가져옴: 칼리가 알려 준 자리부터
                    self.taking_back = True
                    self.start_ms = self.sent_ms = d["start_ms"]
                    self.lead_ms = max(0, min(int(d.get("lead_ms") or 0), 10_000))
                    self.played_ms = self.start_ms - self.lead_ms
                    self._mark(self.played_ms, True)
                self.phase = "live"
                self._ok.set()
                self._push(channel_id=d.get("channel_id"))
            elif kind == "share_queued":
                self.phase, self.queue_pos = "queued", int(d.get("position") or 0)
                self._push()
            elif kind == "share_denied":
                self.phase, self.code = "denied", str(d.get("reason") or "")
                self.reason = SHARE_REASONS.get(d.get("reason"), "칼리가 공유를 받지 않았어요.")
                self._push(code=d.get("reason"))
                return
            elif kind == "control":               # 통화방에서 누군가 누른 칼리 버튼
                act = d.get("action")
                if act in ("pause", "resume"):
                    self._hold(act == "pause")
                else:
                    self._stop = True
                self._push(control=act)
            elif kind == "now":
                if d.get("by") == "karly":            # 칼리가 이어받음: 더 보내지 않음
                    self._stop = True
                    self.phase = "karly"
                    self.broke_at = time.monotonic()
                    log.info("칼리가 이어받음: %s, 위치 %d초", str(d.get("reason"))[:20], int(d.get("resume_ms") or 0) // 1000)
                    self.played_ms = int(d.get("resume_ms") or self.played_ms)
                self._push(now=d)
            elif kind == "finished":
                self._stop = True
                self.end_reason, self.ended = d.get("reason", "finished"), d
                self.played_ms = int(d.get("played_ms") or self.played_ms)
                self.phase = "finished"
                self._push()
                return

    async def _find(self) -> None:
        """음원 주소 찾기(ping은 계속 나감). 안 되면 AudioError."""
        if self.prepare:
            try:
                self.track = await self.prepare(self.track)
            except AudioError:
                raise
            except Exception as e:
                raise AudioError(str(e) or type(e).__name__)

    async def _stream(self) -> None:
        """곡을 끝까지 보냄. 링크 곡을 못 열거나 도중에 끊기면 새 주소를 찾아, 보낸 데부터 한 번 더 이어 보냄."""
        self._seq, self._t0, pos, again = 0, time.monotonic() + self.lead_ms / 1000, self.start_ms, None
        fade_in_s = self.half_s if self.fade_in else 0.0
        while not self._stop:
            try:
                await self._find()
                if self._stop:
                    return
                if not self._begun:
                    self.on_load(pos)
                await self._send_from(pos, fade_in_s)
                return
            except AudioError as e:
                pos = self.sent_ms
                log.warning("송출할 음원을 열지 못함: %s (%s), 위치 %d초", e, e.why, pos // 1000)
                if self.track.kind != "web" or self._stop:
                    raise
                forget_address(self.track)
                if not e.tried and (again is None or pos > again + 30_000):
                    again, fade_in_s = pos, fade_in_s if pos == self.start_ms else 0.0
                    continue
                if e.why == "net":                       # 이 PC의 인터넷이 문제: 연결을 끊으면 칼리가 같은 곡을 이어받음
                    raise
                self.unopened = WHY_TEXT[e.why]
                if self.taking_back and not self._seq:   # 되가져오려던 곡이 이 PC에서만 안 열림: 칼리가 잘 틀고 있는 소리는 두고, 다음 곡이 그 뒤에 줄을 섬
                    self.phase = "finished"
                    await self.leave()
                    return
                await self.stop()
                return

    def _tell_begin(self) -> None:
        if not self._begun:
            self._begun = True
            self.on_begin(self._from, max(self._t0, time.monotonic()) + (min(self._trips) / 2 if self._trips else 0.0))

    async def _move(self) -> int:
        pos_ms, self._seek_to = self._seek_to, None
        self.played_ms = self.sent_ms = pos_ms
        self._mark(pos_ms, False)
        self._old_pongs = self._pings
        self._seq, self._t0, self._begun = 0, time.monotonic(), False
        await self._send({"type": "seek", "pos_ms": pos_ms})
        self.on_load(pos_ms)
        return pos_ms

    async def _send_from(self, pos_ms: int, fade_in_s: float) -> None:
        """pos_ms부터 끝까지. 조각 번호와 보내는 때는 앞에 보낸 것에 이어짐(다시 이어 보낼 때 칼리 버퍼를 비우지 않게)."""
        while not self._stop:
            if self._seek_to is not None:                # 음원을 찾는 동안 자리를 옮김
                pos_ms = await self._move()
            first = self._seq
            if not first:
                self._from = pos_ms
            restarted = False
            fades = (fade_in_s, self.half_s) if self.half_s else ()
            fade_in_s = 0.0                              # 자리를 옮긴 뒤에는 바로 제 크기로
            line = Timeline(pos_ms, self.speed, self.track.skips, self.keep_pitch)
            self._skips = line.skips
            async for opus in opus_frames(self.track, line, self.bitrate_k, self.lufs, *fades):
                if self._stop:
                    break
                if self._seek_to is not None:            # 위치 이동: 칼리 버퍼를 비우고 그 자리부터 다시 인코딩
                    pos_ms = await self._move()
                    restarted = True
                    break
                if self._paused:
                    p0 = time.monotonic()
                    while self._paused and not self._stop and self._seek_to is None:
                        await asyncio.sleep(0.05)
                    self._t0 += time.monotonic() - p0
                    if self._stop:
                        break
                    if self._seek_to is not None:
                        continue
                # 늦은 만큼 전부 몰아 보내면 칼리 버퍼(2초)가 넘쳐 곡이 건너뜀. 늦었으면 1초 분량만 채우고 다시 제 속도로
                due = self._t0 + (self._seq - PREBUFFER_FRAMES) * FRAME_MS / 1000
                late = time.monotonic() - due
                if late > PREBUFFER_FRAMES * FRAME_MS / 1000:
                    self._t0 += late - PREBUFFER_FRAMES * FRAME_MS / 1000
                elif late < 0:
                    while late < 0 and not self._stop and self._seek_to is None:      # 되가져올 때는 몇 초를 기다리기도 해서, 그 사이 누른 것을 바로 알게
                        p0 = time.monotonic()
                        await asyncio.sleep(min(-late, 0.1))
                        if self._paused:
                            self._t0 += time.monotonic() - p0
                        late = time.monotonic() - self._t0 - (self._seq - PREBUFFER_FRAMES) * FRAME_MS / 1000
                    if self._stop:
                        break
                    if self._seek_to is not None:
                        continue
                n = self._seq - first
                await self.ws.send_bytes(HEADER.pack(self._seq, line.at(n * FRAME_MS)) + opus)
                self.sent_ms = line.at((n + 1) * FRAME_MS)
                self._seq += 1
                if self._seq == START_FRAMES:
                    self._tell_begin()
            if restarted:
                continue
            if not self._stop:
                self._tell_begin()                           # 모을 만큼도 안 되는 짧은 곡
                await self._send({"type": "eof"})            # 끝까지 보냄. 칼리가 다 틀면 finished가 옴
            break

    async def wait(self) -> None:
        await self._done.wait()
