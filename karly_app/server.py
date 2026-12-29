"""화면과 중심부 사이의 작은 연결 창구. 이 PC 안(127.0.0.1)에서만 열고, 앱이 켤 때마다 만드는 비밀 키가 있어야 씀.

다른 웹사이트가 이 창구를 부르지 못하게: Host 머리글이 127.0.0.1:포트인지 보고, 모든 요청에 키를 요구합니다.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import time
import urllib.parse
from typing import Callable, Optional

from aiohttp import WSMsgType, web

from . import cleanup, native, paths, themes
from .core import Core
from .moods import home_ok
from .names import NAME, SLOGAN, fit

log = logging.getLogger("karly.server")

FIRST_OK = {"snapshot", "agree", "refuse", "agree_back", "first_close"}       # 처음 켤 때, 동의하기 전에 되는 것 전부(agree.py)
METHODS = {
    *FIRST_OK,
    "snapshot", "add_files", "add_web", "play_index", "toggle", "next", "prev", "seek", "set_volume", "outputs", "set_output", "set_mode", "remove", "queue_many", "reorder",
    "find_songs", "chart", "chart_song", "listened", "card", "play_next", "clear_queue", "set_speed", "set_lyric_sync", "find_lyrics_again", "lyric_search", "lyric_pick", "lyric_auto",
    "lib_refresh", "lib_act", "lib_bulk", "lib_undo", "lib_play", "lib_genre", "today", "taste_act", "save_mp3", "stop_mp3", "tools_do",
    "library", "covers", "cache_info", "clear_cache", "share_link", "check_share", "start_together", "resend", "handoff", "rest_take", "rest_end", "rest_keep", "stop_together",
    "looking", "motion_broke", "chime_test", "room_open", "room_send", "room_react", "room_edit", "room_delete", "party_start", "party_answer", "party_kick", "party_leave", "party_ask", "party_unask", "party_let", "wish", "wish_answer", "paste_text",
    "sing_open", "sing_choose", "sing_start", "sing_end", "sing_key", "sing_tune", "sing_align", "sing_unalign", "sing_measure", "sing_settings",
    "video_open", "video_watch", "video_alts", "video_pick", "video_full", "video_close", "video_said", "video_skip", "video_hold", "video_free", "video_look", "video_add", "video_drop", "video_move", "video_react", "sing_go", "sing_more", "video_shown",
    "send_chat", "report", "login", "pair", "logout", "recheck", "connect_undo", "save_settings", "set_look", "theme_save", "theme_use", "theme_undo", "theme_edit", "theme_drop", "theme_undrop", "theme_code", "theme_read", "theme_add", "mood_set", "mood_drop", "window_bar", "mini", "beside", "clear_background", "open_download", "update_now", "close_app",
}

# 칼리가 확인하기 전이나 쓸 수 없는 사람에게도 되는 것: 로그인, 설정, 새 버전, 지우기. 나머지는 모두 거절
LOCKED_OK = {
    "snapshot", "login", "pair", "logout", "recheck", "check_gate", "connect_undo", "save_settings", "set_look", "theme_save", "theme_use", "theme_undo", "theme_edit", "theme_drop", "theme_undrop", "theme_code", "theme_read", "theme_add", "theme_file", "theme_file_show", "window_bar", "mini", "beside", "clear_background", "image_name",
    "cache_info", "clear_cache", "open_download", "update_now", "close_app", "wipe", "paste_text", *FIRST_OK,
}


class UIServer:
    def __init__(self, core: Core, pick: Optional[Callable[[str], list[str]]] = None,
                 on_wipe: Optional[Callable[[], None]] = None, save_as: Optional[Callable[[str], str]] = None):
        self.core = core
        self.pick = pick                    # 파일·폴더 고르기 창 (앱 창이 있을 때)
        self._picking = False
        self.save_as = save_as              # 저장할 자리 고르기 창: 파일 이름 → 고른 경로(그만두면 빈 글)
        self.on_wipe = on_wipe
        self.saved = ("", 0.0)              # 마지막에 저장한 테마 파일과 그 폴더를 연 때
        self.key = secrets.token_urlsafe(24)
        self.port = 0
        self.runner: Optional[web.AppRunner] = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?k={self.key}"

    def app(self) -> web.Application:
        app = web.Application(middlewares=[self._guard], client_max_size=2 * 1024 * 1024)
        app.router.add_get("/", self.index)
        app.router.add_get("/mini", self.index)      # 작업표시줄의 작은 플레이어
        app.router.add_get("/watch", self.watch)     # 유튜브 플레이어가 들어가는 칸. 앱 화면과 다른 주소(localhost)로만
        for name in ("app.js", "mini.js", "video.js"):            # 이름을 끼워서 내보내는 것(names.py). 나머지는 파일 그대로
            app.router.add_get(f"/ui/{name}", self.script)
        app.router.add_static("/ui/", paths.resource("ui"), show_index=False)
        app.router.add_post("/api/{method}", self.api)
        app.router.add_get("/events", self.events)
        app.router.add_get("/img/{name}", self.image)
        app.router.add_get("/background", self.background)
        app.router.add_post("/background", self.set_background)
        app.router.add_get("/theme/{id}", self.theme_pic)
        app.router.add_post("/theme-read", self.theme_open)
        app.router.add_post("/theme-add", self.theme_take)
        app.router.add_get("/mood", self.mood_pic)
        app.router.add_post("/mood", self.set_mood)
        app.router.add_post("/card", self.save_card)
        return app

    async def start(self, port: int = 0) -> None:
        # keepalive는 PC 안 연결에는 필요 없고, Mac에서 창이 연결을 바로 끊으면 기록에 오류를 남김
        self.runner = web.AppRunner(self.app(), access_log=None, tcp_keepalive=False)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", port)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]

    async def wipe(self) -> list[str]:
        """설정 → 모두 지우고 닫기."""
        await self.core.shutdown()
        removed = await asyncio.to_thread(cleanup.wipe)
        if self.on_wipe:
            self.on_wipe()
        return removed

    async def stop(self) -> None:
        if self.runner:
            await self.runner.cleanup()

    @web.middleware
    async def _guard(self, request: web.Request, handler):
        if request.host not in (f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            return web.Response(status=403, text="forbidden")
        if not request.path.startswith("/ui/") and request.path != "/watch":
            key = request.query.get("k") or request.headers.get("X-Karly-Key", "")
            if not secrets.compare_digest(key.encode("utf-8", "replace"), self.key.encode()):
                return web.Response(status=403, text="forbidden")
        resp = await handler(request)
        resp.headers["Cache-Control"] = "private, max-age=3600" if request.path.startswith("/img/") and resp.status == 200 else "no-store"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    @staticmethod
    def _page(name: str) -> str:
        return fit(paths.resource("ui", name).read_text(encoding="utf-8").replace("{온전한 이름}", NAME).replace("{슬로건}", SLOGAN))

    async def script(self, request: web.Request) -> web.Response:
        return web.Response(text=self._page(request.path.rpartition("/")[2]), content_type="text/javascript", charset="utf-8")

    async def index(self, request: web.Request) -> web.Response:
        html = self._page("mini.html" if request.path == "/mini" else "index.html")
        resp = web.Response(text=html, content_type="text/html", charset="utf-8")
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
            f"connect-src 'self' ws://127.0.0.1:* ws://localhost:*; frame-src http://localhost:{self.port}; frame-ancestors 'none'")
        return resp

    async def watch(self, request: web.Request) -> web.Response:
        """유튜브의 스크립트가 도는 쪽. 열쇠가 없고, 브라우저가 앱 화면(127.0.0.1)과 다른 곳으로 보아 서로 못 들여다봄."""
        if request.host != f"localhost:{self.port}" or not self.core.access.open:
            raise web.HTTPNotFound()
        resp = web.Response(text=self._page("watch.html"), content_type="text/html", charset="utf-8")
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"      # 유튜브는 어디서 보는지 모르면 안 틀어 줌
        resp.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self' https://www.youtube.com; frame-src https://www.youtube.com; style-src 'unsafe-inline'; "
            f"frame-ancestors http://127.0.0.1:{self.port}; base-uri 'none'; form-action 'none'")
        return resp

    async def image(self, request: web.Request) -> web.StreamResponse:
        p = self.core.images.path_of(request.match_info["name"])
        if not p:
            raise web.HTTPNotFound()
        return web.FileResponse(p)

    async def background(self, request: web.Request) -> web.StreamResponse:
        p = self.core.background_path()
        if not p:
            raise web.HTTPNotFound()
        return web.FileResponse(p)

    async def theme_pic(self, request: web.Request) -> web.StreamResponse:
        row = self.core.themes.get(request.match_info["id"])
        p = self.core.themes.pic(row["id"]) if row else None
        if not p or not p.exists():
            raise web.HTTPNotFound()
        return web.FileResponse(p)

    async def theme_open(self, request: web.Request) -> web.Response:
        """테마 파일을 읽어 미리 보임. 파일은 화면에 놓거나 고른 것이 그대로 옴(자리는 모름)."""
        data = bytearray()
        async for part in request.content.iter_chunked(64 * 1024):       # 사진 2MB에 머리글이 더 붙어서 위의 한도를 조금 넘을 수 있음
            data += part
            if len(data) > themes.FILE_MAX:
                return web.json_response({"ok": False, "message": themes.NOT_ONE})
        return web.json_response(await asyncio.to_thread(self.core.theme_open, bytes(data)))

    async def theme_take(self, request: web.Request) -> web.Response:
        """미리 본 테마를 저장. 사진은 화면이 다시 그린 것."""
        data, q = await request.read(), request.query
        try:
            shade = float(q.get("shade", 0.7))
        except ValueError:
            shade = 0.7
        return web.json_response(self.core.theme_take(q.get("t", ""), data, shade if shade == shade else 0.7, q.get("use") == "1"))

    async def theme_file(self, id: str = "", name: str = "") -> dict:
        """사진까지 담은 테마 파일을 쓰는 사람이 고른 자리에 저장. 보내거나 올리는 길은 없음."""
        if not self.save_as:
            return {"ok": False, "message": "이 창에서는 저장할 자리를 고를 수 없어요."}
        if self._picking:
            return {"ok": False, "stopped": True}
        self._picking = True                                  # 사진을 읽는 동안에도: 연달아 눌러도 창은 하나
        try:
            name, data = await asyncio.to_thread(self.core.theme_pack, str(id), str(name))
            path = await asyncio.get_running_loop().run_in_executor(None, self.save_as, name)
        except themes.Bad as e:
            return {"ok": False, "message": str(e)}
        except OSError:
            return {"ok": False, "message": "배경 사진을 읽지 못했어요. 사진을 다시 골라 주세요."}
        finally:
            self._picking = False
        if not path:
            return {"ok": False, "stopped": True}
        path = path if path.lower().endswith(themes.EXT) else path + themes.EXT
        try:
            await asyncio.to_thread(self._write, path, data)
        except OSError as e:
            log.info("theme file not saved: %s", type(e).__name__)
            return {"ok": False, "message": "저장하지 못했어요. 디스크 공간과 고른 폴더를 확인해 주세요."}
        self.saved = (path, 0.0)
        return {"ok": True}

    async def theme_file_show(self) -> dict:
        """방금 저장한 파일을 골라서 폴더를 엶. 우다다 눌러도 창은 하나만."""
        path, at = self.saved
        if not path or time.monotonic() < at:
            return {"ok": bool(path)}
        self.saved = (path, time.monotonic() + 1.5)
        return {"ok": native.reveal(path)}

    async def mood_pic(self, request: web.Request) -> web.StreamResponse:
        home = home_ok(request.query.get("home"))
        p = self.core.moods.pic(home) if home in self.core.moods.rows else None
        if not p or not p.exists():
            raise web.HTTPNotFound()
        return web.FileResponse(p)

    async def set_mood(self, request: web.Request) -> web.Response:
        """플레이리스트의 사진 받기. 화면이 600px로 줄인 JPG만."""
        if not self.core.access.open:
            return web.json_response({"ok": False, "locked": True, "message": "칼리가 확인한 뒤에 쓸 수 있어요."})
        data, q = await request.read(), request.query
        try:
            shade = float(q.get("shade", 0.7))
        except ValueError:
            shade = 0.7
        return web.json_response(self.core.mood_picture(q.get("home", ""), data, shade if shade == shade else 0.7, q.get("own") == "1"))

    async def set_background(self, request: web.Request) -> web.Response:
        """배경 사진 받기. 화면이 줄여서 JPG로 바꾼 것만(2MB까지)."""
        data = await request.read()
        try:
            shade = float(request.query.get("shade", 0.7))
        except ValueError:
            shade = 0.7
        return web.json_response(self.core.set_background(data, shade if shade == shade else 0.7))

    async def save_card(self, request: web.Request) -> web.Response:
        """'이번 달 내 음악' 그림을 쓰는 사람이 고른 자리에 저장. 화면이 그린 PNG만(2MB까지). 보내거나 올리는 길은 없음."""
        if not self.core.access.open:
            return web.json_response({"ok": False, "locked": True, "message": "칼리가 확인한 뒤에 쓸 수 있어요."})
        data = await request.read()
        if data[:8] != b"\x89PNG\r\n\x1a\n" or data[-8:-4] != b"IEND":
            return web.json_response({"ok": False, "message": "그림을 만들지 못했어요. 다시 해 주세요."})
        if not self.save_as:
            return web.json_response({"ok": False, "message": "이 창에서는 저장할 자리를 고를 수 없어요."})
        month = request.query.get("month", "")
        name = f"{int(month) if month.isdigit() and len(month) < 3 else ''}월 내 음악.png"
        path = await asyncio.get_running_loop().run_in_executor(None, self.save_as, name)
        if not path:
            return web.json_response({"ok": False, "stopped": True})
        path = path if path.lower().endswith(".png") else path + ".png"
        try:
            await asyncio.to_thread(self._write, path, data)
        except OSError as e:
            log.info("card not saved: %s", type(e).__name__)
            return web.json_response({"ok": False, "message": "저장하지 못했어요. 디스크 공간과 고른 폴더를 확인해 주세요."})
        return web.json_response({"ok": True, "message": f"저장했어요: {os.path.basename(path)}"})

    @staticmethod
    def _write(path: str, data: bytes) -> None:
        """다 쓴 다음에 그 이름으로 바꿈: 도중에 안 되면 있던 그림이 그대로이고, 쓰다 만 것은 안 남김."""
        tmp = f"{path}.{secrets.token_hex(4)}.part"
        try:
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
        except OSError:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    async def api(self, request: web.Request) -> web.Response:
        method = request.match_info["method"]
        try:
            body = await request.json() if request.can_read_body else {}
        except (ValueError, RecursionError):
            body = {}
        args = body.get("args") if isinstance(body, dict) else None
        args = args if isinstance(args, dict) else {}
        if self.core.first and self.core.first.on and method not in FIRST_OK:
            return web.json_response({"ok": False, "locked": True, "message": "먼저 동의해 주세요."})
        if method not in LOCKED_OK and not self.core.access.open:
            return web.json_response({"ok": False, "locked": True, "message": "칼리가 확인한 뒤에 쓸 수 있어요."})
        try:
            if method == "pick":
                if not self.pick:
                    return web.json_response({"ok": False, "unsupported": True})
                if self._picking:                             # 고르는 창은 한 번에 하나만
                    return web.json_response({"ok": True, "paths": []})
                self._picking = True
                try:
                    res = await asyncio.get_running_loop().run_in_executor(None, self.pick, str(args.get("what", "files")))
                finally:
                    self._picking = False
                return web.json_response({"ok": True, "paths": res or []})
            if method == "image_name":
                return web.json_response({"name": self.core.image_name(str(args.get("url", "")))})
            if method == "open_url":
                url = str(args.get("url", ""))
                if urllib.parse.urlparse(url).scheme == "https":
                    self.core.browser(url)
                    return web.json_response({"ok": True})
                return web.json_response({"ok": False})
            if method == "check_gate":
                ok, msg = await self.core.gate.check_health()
                return web.json_response({"ok": ok, "message": msg})
            if method == "wipe":
                return web.json_response({"ok": True, "removed": await self.wipe()})
            if method in ("theme_file", "theme_file_show"):
                return web.json_response(await getattr(self, method)(**args))
            if method not in METHODS:
                raise web.HTTPNotFound()
            fn = getattr(self.core, method)
            res = fn(**args)
            if asyncio.iscoroutine(res):
                res = await res
            return web.json_response(res if isinstance(res, dict) else {"ok": True, "value": res})
        except TypeError as e:
            return web.json_response({"ok": False, "message": f"잘못된 요청: {e}"}, status=400)

    async def events(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=30)
        await ws.prepare(request)

        async def push(msg: dict) -> None:
            if not ws.closed:
                try:
                    await ws.send_json(msg, dumps=lambda o: json.dumps(o, ensure_ascii=False, default=str).encode("utf-8", "replace").decode())      # 깨진 글자 하나 때문에 화면이 비지 않게
                except Exception:
                    pass
        await push({"kind": "snapshot", "data": self.core.snapshot()})
        self.core.subscribers.add(push)
        try:
            async for m in ws:
                if m.type == WSMsgType.ERROR:
                    break
        finally:
            self.core.subscribers.discard(push)
        return ws
