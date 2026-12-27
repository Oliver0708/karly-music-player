"""디스코드의 '앱 연결하기'에서 칼리 주소를 받아 옴.

연결 창이 기다리는 동안만 이 PC 안(127.0.0.1)에 작은 문을 열고, 주소 한 줄과 숫자 두 자리만 받습니다. 하나를 받거나, 10분이 지나거나, 창을 닫으면 문도 닫힘.
받은 주소를 묻지 않고 쓰는 일은 없음: 디스코드에 나온 숫자를 고르고, 그 주소에 정말 닿고, 전에 쓰던 칼리와 다르면 한 번 더 물은 뒤에만 바꿈.
앱의 큰 서버(server.py)와 섞지 않음. 여기로는 주소 말고 아무것도 못 시킴.
"""
from __future__ import annotations

import asyncio
import errno
import logging
import re
import secrets
import urllib.parse
from typing import Callable, Optional

from aiohttp import web

from . import login_page
from .net import same_gate

log = logging.getLogger("karly.connect")
PORT = 53683                 # 로그인 창이 쓰는 53682와 따로
WAIT_S = 600
_NAME = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
LINE = re.compile(rf"wss://{_NAME}(?:\.{_NAME})+:([0-9]{{1,5}})/karly#([0-9a-f]{{64}})")


def parse(text) -> Optional[tuple[str, str, str]]:
    """딱 한 모양만: a=(주소 한 줄)&n=(숫자 두 자리) → (주소, 지문, 숫자). 조금이라도 다르면 None."""
    if not isinstance(text, str) or len(text) > 512 or not text.isascii():
        return None
    q = urllib.parse.parse_qs(text, keep_blank_values=True)
    if set(q) != {"a", "n"} or any(len(v) != 1 for v in q.values()) or not re.fullmatch(r"[1-9][0-9]", q["n"][0]):
        return None
    m = LINE.fullmatch(q["a"][0])
    if not m or not 1 <= int(m[1]) <= 65535:
        return None
    return q["a"][0].partition("#")[0], m[2], q["n"][0]


class Door:
    """기다리는 동안만 열리는 문. 받은 것을 got(주소, 지문, 숫자)로 한 번만 넘김."""

    def __init__(self, got: Callable[[str, str, str], None], port: int = 0):
        self.got, self.port = got, port or PORT
        self.used = False
        self.runner: Optional[web.AppRunner] = None

    async def open(self) -> None:
        app = web.Application(client_max_size=2048)
        app.router.add_get("/connect", self._page)
        app.router.add_post("/connect", self._take)
        self.runner = web.AppRunner(app, access_log=None, tcp_keepalive=False)
        await self.runner.setup()
        try:
            await web.TCPSite(self.runner, "127.0.0.1", self.port, shutdown_timeout=2).start()
        except OSError:
            await self.close()
            raise

    async def close(self) -> None:
        runner, self.runner = self.runner, None
        if runner:
            await runner.cleanup()

    def _mine(self, request: web.Request) -> bool:
        """이름만 바꿔 내 PC로 돌린 요청을 거절."""
        return request.headers.get("Host") == f"127.0.0.1:{self.port}"

    async def _page(self, request: web.Request) -> web.Response:
        return login_page.connect_page() if self._mine(request) else web.Response(status=403)

    async def _take(self, request: web.Request) -> web.Response:
        # 우리 화면이 보낸 것만: 다른 사이트의 페이지나 숨은 창은 Origin이 다르고, 양식으로는 이 종류를 못 보냄
        if not self._mine(request) or request.headers.get("Origin") != f"http://127.0.0.1:{self.port}" or request.content_type != "application/json":
            return web.Response(status=403)
        try:
            found = parse((await request.json()).get("link"))
        except (ValueError, AttributeError, web.HTTPException):
            found = None
        if not found:
            return web.Response(status=400)
        if self.used:
            return web.Response(status=409)
        self.used = True
        self.got(*found)
        return web.Response(status=204)


class Connector:
    """연결 창의 차례. step: off | wait | pick | check | ask | done | bad, kind는 그 안의 갈래.
    check(주소, 지문) → (됐는지, 말), save(주소, 지문) → {"ok"}, now() → 지금 쓰는 (주소, 지문)."""

    def __init__(self, now: Callable[[], tuple], check: Callable, save: Callable, emit: Callable[[dict], None]):
        self.now, self.check, self.save, self.emit = now, check, save, emit
        self.step, self.kind, self.nums, self.text = "off", "", [], ""
        self.door: Optional[Door] = None
        self._found: Optional[tuple] = None
        self._late: Optional[asyncio.TimerHandle] = None
        self._closing: set = set()
        self._lock = asyncio.Lock()          # 문은 언제나 하나: 여닫기를 차례로
        self._run = 0                        # 창을 닫았다 다시 열면, 앞의 것이 늦게 끝나도 지금 것을 안 건드림

    def public(self) -> dict:
        return {"step": self.step, "kind": self.kind, "nums": self.nums, "text": self.text}      # 받은 주소와 맞는 숫자는 화면에도 안 줌

    def _set(self, step: str, kind: str = "", nums: Optional[list] = None, text: str = "") -> dict:
        self.step, self.kind, self.nums, self.text = step, kind, nums or [], text
        self.emit(self.public())
        return {"ok": True, **self.public()}

    async def _shut(self) -> None:
        """문을 닫음(자물쇠를 쥔 채로 부름)."""
        if self._late:
            self._late.cancel()
            self._late = None
        door, self.door = self.door, None
        if door:
            await door.close()

    def _shut_soon(self) -> None:
        """문이 답을 보낸 뒤에 닫히게 따로 함. 그 사이에 새로 연 문은 안 닫음."""
        run = self._run

        async def later() -> None:
            async with self._lock:
                if run == self._run:
                    await self._shut()
        t = asyncio.get_running_loop().create_task(later())
        self._closing.add(t)
        t.add_done_callback(self._closing.discard)

    async def open(self) -> dict:
        self._run = run = self._run + 1
        self._found = None
        async with self._lock:
            await self._shut()
            if run != self._run:                         # 여는 사이에 닫거나 다시 엶
                return {"ok": True, **self.public()}
            door = Door(lambda *x: self._got(run, *x))
            try:
                await door.open()
            except OSError as e:
                log.warning("연결을 기다리는 문을 열지 못함: %s", errno.errorcode.get(e.errno or 0, type(e).__name__))
                return self._set("bad", "port") if run == self._run else {"ok": True, **self.public()}
            self.door = door                             # 여는 사이에 닫았어도, 자물쇠를 기다리는 쪽이 이것을 닫음
            if run != self._run:
                return {"ok": True, **self.public()}
            self._late = asyncio.get_running_loop().call_later(WAIT_S, self._time_up, run)
            return self._set("wait")

    async def close(self) -> dict:
        self._run = run = self._run + 1
        self._found = None
        async with self._lock:
            await self._shut()
        return self._set("off") if run == self._run else {"ok": True, **self.public()}

    def _time_up(self, run: int) -> None:
        if run == self._run and self.step == "wait":
            self._shut_soon()
            self._set("bad", "late")

    def _got(self, run: int, url: str, pin: str, num: str) -> None:
        if run != self._run or self.step != "wait":
            return
        self._shut_soon()
        if (url, pin) == self.now():
            self._set("done", "same")
            return
        self._found = (url, pin, num)
        nums = {num}
        while len(nums) < 3:
            nums.add(str(10 + secrets.randbelow(90)))
        self._set("pick", nums=sorted(nums))             # 크기 순서라 어느 것이 맞는지 자리로 알 수 없음

    async def pick(self, num: str) -> dict:
        if self.step != "pick" or not self._found:
            return {"ok": False, **self.public()}
        url, pin, right = self._found
        if num != right:                                 # 하나만 물음: 틀리면 처음부터
            self._found = None
            return self._set("bad", "wrong")
        run = self._run
        self._set("check")
        ok, why = await self.check(url, pin)
        if run != self._run:
            return {"ok": True, **self.public()}
        if not ok:
            self._found = None
            return self._set("bad", "reach", text=why)
        old = self.now()
        if old[0]:
            return self._set("ask", "moved" if same_gate(*old, url, pin) else "other")
        return await self._use("new")

    async def go(self) -> dict:
        if self.step != "ask" or not self._found:
            return {"ok": False, **self.public()}
        return await self._use(self.kind)

    async def _use(self, kind: str) -> dict:
        (url, pin, _), self._found = self._found, None
        run = self._run
        self._set("check")                               # 두 번 눌러도 한 번만
        res = await self.save(url, pin)
        if run != self._run:
            return {"ok": True, **self.public()}
        return self._set("done", kind) if res.get("ok") else self._set("bad", "save", text=str(res.get("message") or ""))
