"""이상한 것이 와도 버티는지: 설정 파일, 칼리의 말, 앱의 창구. 디스코드 프로필에 나가는 곡의 규칙. 모두 이 PC 안의 가짜."""
import asyncio, json, logging, os, sys, tempfile, types
from pathlib import Path
os.environ["KARLY_HOME"] = tempfile.mkdtemp(); sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import aiohttp
from aiohttp import web
from karly_app.core import Core
from karly_app.media import Track
from karly_app.server import UIServer
from karly_app.settings import DEFAULTS, Settings

logs, bad = [], []


class Keep(logging.Handler):
    def emit(self, r): logs.append(r.getMessage()); r.name.startswith("aiohttp") and r.levelno >= logging.ERROR and bad.append(r.getMessage())


logging.getLogger().addHandler(Keep()); logging.getLogger().setLevel(logging.INFO)
def check(name, ok, d=""): print("통과" if ok else "실패", name, "" if ok else d); assert ok, d


def files():
    f = Settings().path; f.parent.mkdir(parents=True, exist_ok=True); loop = asyncio.new_event_loop(); asyncio.set_event_loop(loop); none = types.SimpleNamespace(configure=lambda *a: None, status="off")
    for name, raw in {"빈 파일": b"", "0으로 찬 파일": b"\0" * 300, "목록": b"[]", "null": b"null", "숫자": b"3", "글": b'"a"', "잘린 것": b'{"volume": 0.3, "fa', "깊은 것": b"[" * 100000,
                      "값이 모두 null": json.dumps(dict.fromkeys(DEFAULTS)).encode(), "값이 모두 숫자": json.dumps(dict.fromkeys(DEFAULTS, 7)).encode(), "값이 모두 글": json.dumps(dict.fromkeys(DEFAULTS, "x")).encode(), "값이 모두 목록": json.dumps(dict.fromkeys(DEFAULTS, [1])).encode()}.items():
        f.write_bytes(raw); s = Settings(); json.dumps(Core(loop, presence=none).snapshot(), default=str)
        check(f"설정이 {name}이어도 켜지고, 종류가 다른 값은 안 씀", all(isinstance(s.get(k), type(v)) or type(v) is float and isinstance(s.get(k), int) for k, v in DEFAULTS.items()))
    f.write_text(json.dumps({"volume": .33, "discord_client_id": 123, "accent": "#ff0000", "fade_s": 3}), encoding="utf-8"); s = Settings(); check("나머지 값은 그대로 남음", s.get("volume") == .33 and s.get("accent") == "#ff0000" and s.get("fade_s") == 3 and isinstance(s.get("discord_client_id"), str)); f.unlink(); loop.close()


async def until(f, t=5):
    for _ in range(int(t / .02)):
        if f(): return True
        await asyncio.sleep(.02)
    return False


async def main():
    # ---- 앱의 창구
    core = Core(asyncio.get_running_loop()); srv = UIServer(core); await srv.start(); base = f"http://127.0.0.1:{srv.port}"; http = aiohttp.ClientSession(); H = {"X-Karly-Key": srv.key}
    st = [(await http.get(f"{base}/?k=%C3%A9")).status, (await http.get(f"{base}/", headers={"X-Karly-Key": "é"})).status]
    for raw in (b"[]", b"3", b'{"args": [1]}', b'{"args": "x"}', b"\xff\xfe", b"[" * 100000): st.append((await http.post(f"{base}/api/toggle", data=raw, headers=H)).status)
    check("앱의 창구: 이상한 열쇠와 내용에도 오류 없음", st[:2] == [403, 403] and all(x < 500 for x in st) and not bad, (st, bad))
    core.me = {"name": "깨진 \ud800 이름"}; e = await http.ws_connect(f"{base}/events?k={srv.key}"); m = await asyncio.wait_for(e.receive(), 5); check("깨진 글자가 섞여도 화면은 뜸", m.type == aiohttp.WSMsgType.TEXT and m.json()["kind"] == "snapshot"); await e.close()
    # ---- 칼리의 말
    seen, how = [], {"hello": {"type": "hello_ok", "user_id": "1", "name": "나", "guilds": [], "features": []}, "close": 0}
    async def ws(r):
        w = web.WebSocketResponse(); await w.prepare(r); seen.append(w)
        if how["close"]: await w.close(code=how["close"]); return w
        await w.receive(); await w.send_str(json.dumps(how["hello"])); [await w.send_str(x) for x in how.get("then", ())]
        async for m in w: pass
        return w
    a = web.Application(); a.router.add_get("/karly", ws); run = web.AppRunner(a); await run.setup(); site = web.TCPSite(run, "127.0.0.1", 0); await site.start(); port = site._server.sockets[0].getsockname()[1]
    g = core.gate; g.get_url = lambda: f"ws://127.0.0.1:{port}/karly"; g.get_pin = lambda: ""; g.get_token = lambda: "t"; kinds = ("rooms", "party_state", "chat", "listeners", "lib", "room_info", "share_rest", "chat_muted", "people", "party_next", "party_video", "hello", "now", "chat_joined")
    how["then"] = ["[]", "3", "null", "{", "[" * 50000, *(json.dumps({"type": k, **x}) for k in kinds for x in ({}, {"people": 3, "rooms": 3, "guild_id": [1], "items": {"a": 1}, "party_id": 1, "until": "x", "members": 5, "emojis": 1, "messages": 2}, {"rooms": [3], "items": [3], "people": [None], "members": [1], "guild_id": None}))]
    g.start(); check("이상한 말을 잔뜩 받아도 이어진 채로", await until(lambda: core.conn.get("state") == "online") and not await until(lambda: core.conn.get("state") != "online" or len(seen) > 1, 1), (core.conn, logs[-3:])); check("같은 까닭은 한 번만 적음", len(set(x for x in logs if "읽지 못함" in x)) == len([x for x in logs if "읽지 못함" in x]))
    how["then"] = []; how["hello"] = {"type": "hello_ok", "guilds": 5, "features": 3, "name": [], "user_id": {}}; n = len(seen); await seen[-1].close(); check("인사말이 이상해도 연결 일은 살아 있음", await until(lambda: len(seen) > n) and not g._task.done()); n = len(seen); g.reconnect(); check("다시 붙음", await until(lambda: len(seen) > n)); how["hello"] = [1]; g.reconnect(); await asyncio.sleep(.3); check("인사말이 목록이어도", not g._task.done())
    how["close"] = 4003; g.reconnect(); check("칼리가 잠시 막았을 때는 그렇다고 말함", await until(lambda: "여러 번 틀려서" in str(core.conn.get("message"))), core.conn); core.browser = lambda u: None; core.settings.values["gate_url"] = g.get_url(); r = await core.login(); check("로그인을 눌러도", not r["ok"] and "여러 번 틀려서" in r["message"], r)
    await run.cleanup(); g.get_url = lambda: "ws://karly-home.invalid:1/karly"; g.reconnect(); await until(lambda: any("connect failed" in x for x in logs), 6); core.settings.values.update(gate_url=g.get_url(), front="", front_pin=""); await core.login(); check("칼리의 주소는 기록에 안 남음", any("connect failed" in x for x in logs) and any("login failed" in x for x in logs) and not any("karly-home" in x or "127.0.0.1:" in x for x in logs), [x for x in logs if "connect" in x]); await g.stop()
    # ---- 디스코드 프로필에 나가는 것
    out = []; core.presence.shutdown(); core.presence = types.SimpleNamespace(show=lambda t, *a: out.append(t), clear=lambda: out.append(None), status="on", shutdown=lambda: None); core._tick = asyncio.create_task(core._ticker()); core.player.playing = True
    def put(t): core.queue[:] = [t]; core.index = 0
    put(Track("링크 곡", kind="web", page_url="https://www.youtube.com/watch?v=aaaaaaaaaaa", duration_ms=200000)); check("링크 곡은 보임", await until(lambda: out == ["링크 곡"])); put(Track("비밀 녹음", src="/a.mp3", duration_ms=200000)); check("내 PC 파일은 이름이 안 나가고, 앞의 것도 지움", await until(lambda: len(out) > 1) and out == ["링크 곡", None], out)
    try:
        core.party.role = "host"; put(Track("둘이 듣는 곡", kind="web", page_url="https://www.youtube.com/watch?v=bbbbbbbbbbb", duration_ms=200000)); await asyncio.sleep(1.3); check("고른 사람끼리 듣는 곡은 안 나감", out == ["링크 곡", None], out)
    finally: core.party.role = ""
    check("끝나면 다시 보임", await until(lambda: out[-1] == "둘이 듣는 곡")); core._tick.cancel(); await http.close(); await srv.stop(); print("모두 통과"); os._exit(0)


files(); asyncio.run(main())
