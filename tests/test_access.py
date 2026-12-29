"""앱 잠금: 칼리가 확인한 사람만 쓸 수 있는지. 흉내 낸 접속구에 붙어 상태마다 봄. (칼리, 디스코드, 인터넷 필요 없음)   python tests/test_access.py"""
import asyncio, json, os, sys, tempfile, time
from pathlib import Path
H = tempfile.mkdtemp(); os.environ["KARLY_HOME"], os.environ["KARLY_TOKEN_FILE"] = H, os.path.join(H, "tok")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aiohttp
from aiohttp import web
import karly_app.access as ac, karly_app.gate as kg
from karly_app.core import Core
from karly_app.server import LOCKED_OK, METHODS, UIServer
from karly_app.media import Track
P, HOUR = 53991, 3600


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok, d


class Gate:
    """접속구 흉내: 토큰마다 정해 둔 답을 함."""
    def __init__(s): s.say, s.open, s.seen, s.byes, s.app = {"type": "hello_ok"}, set(), [], [], web.Application(); s.app.router.add_get("/karly", s.ws); s.run = None
    async def ws(s, req):
        ws = web.WebSocketResponse(); await ws.prepare(req); d = (await ws.receive()).json(); s.seen.append(d)
        if d["type"] == "pair": await ws.send_json(s.pair); await ws.close(); return ws
        if d.get("bye"): s.byes.append(d["token"]); await ws.send_json({"type": "logged_out"}); await ws.close(); return ws
        await ws.send_json({**s.say, **({"user_id": "1", "name": "지우", "guilds": [{"id": "5", "name": "서버", "icon": None}], "features": []} if s.say["type"] == "hello_ok" else {})})
        if s.say["type"] != "hello_ok": await ws.close(); return ws
        s.open.add(ws)
        async for _ in ws: pass
        s.open.discard(ws); return ws
    async def up(s): s.run = web.AppRunner(s.app); await s.run.setup(); await web.TCPSite(s.run, "127.0.0.1", P).start()
    async def down(s):
        for w in list(s.open): await w.close()
        await s.run.cleanup()
    async def kick(s, **d):
        for w in list(s.open): await w.send_json({"type": "logged_out", **d}); await w.close()


class Watch:
    """디스코드 감시 흉내."""
    on = False
    def place(s): return "/앱", ""
    def put(s): s.on = True; return True
    def remove(s, **k): s.on = False


async def until(f, wait=6):
    end = time.monotonic() + wait
    while time.monotonic() < end and not f(): await asyncio.sleep(.02)
    return bool(f())


async def main():
    kg.DENIED_S, g = .3, Gate(); await g.up(); loop = asyncio.get_running_loop(); URL = f"ws://127.0.0.1:{P}/karly"; stamp = Path(H, "data", "access.json")

    async def app():
        c = Core(loop, browser=lambda u: None); c.autostart, c.window_up = Watch(), True; c.player.play = lambda t, ms=0, **k: played.append(t) or setattr(c.player, "playing", True) or setattr(c.player, "track", t)
        c.ui = UIServer(c); await c.ui.start(); await c.start(); return c
    async def ask(c, m, **a):
        async with http.post(f"http://127.0.0.1:{c.ui.port}/api/{m}", json={"args": a}, headers={"X-Karly-Key": c.ui.key}) as r: return await r.json()
    async def off(c): await c.shutdown(); await c.ui.stop()
    st = lambda c: c.access.state; played, http = [], aiohttp.ClientSession(); song = lambda: Track(id="1", title="곡", artist="", duration_ms=100000, src=os.path.join(H, "없는 파일"), kind="file")

    # ---- 처음 켠 사람: 주소, 로그인 차례. 그동안 로그인, 설정, 업데이트, 지우기 말고는 모두 거절
    c = await app(); check("처음에는 접속 주소부터", await until(lambda: st(c) == "setup") and not c.snapshot()["access"]["open"])
    check("설정, 새 버전, 지우기는 잠겨 있어도 됨", {"save_settings", "update_now", "open_download", "wipe", "login", "logout", "paste_text"} <= LOCKED_OK); no = [m for m in sorted(METHODS - LOCKED_OK) + ["pick", "open_url"] if not (await ask(c, m)).get("locked")]; check("나머지 부탁은 하나도 안 받음", not no, no)
    c.order.add([song()], None); await c.play_index(0); check("앱 안에서 불러도 소리가 안 남", not played); c.apply_discord_start(); check("확인된 적 없으면 디스코드 감시를 안 넣음", not c.autostart.on)
    r = await ask(c, "save_settings", changes={"gate_url": URL}); check("주소를 넣으면 로그인 화면", r["ok"] and await until(lambda: st(c) == "login"), st(c))
    g.pair = {"type": "pair_failed", "reason": "no_karly_server", "why": "not_approved"}; r = await ask(c, "pair", code="111111"); check("허가 안 된 서버면 로그인할 때 까닭을 말함", not r["ok"] and "허가된 서버가 아니" in r["message"], r); g.pair = {"type": "pair_failed", "reason": "cant_check", "why": "wait"}; check("지금 확인할 수 없으면 그렇게 말함", "확인해 줄 수 없" in (await ask(c, "pair", code="1"))["message"])
    g.pair = {"type": "paired", "token": "T1"}; r = await ask(c, "pair", code="111111"); check("확인되면 열림", r["ok"] and await until(lambda: st(c) == "ok") and stamp.exists()); check("이제 디스코드와 함께 열림", await until(lambda: c.autostart.on)); await ask(c, "play_index", i=0); check("이제 틀 수 있음", len(played) == 1)

    # ---- 칼리가 꺼짐: 3일까지 혼자 듣기
    await g.down(); check("칼리가 꺼져도 계속 들음", await until(lambda: st(c) == "grace") and c.player.playing and c.access.public()["left_h"] == 71, c.access.public()); left = c.access.left_s(); check("끊긴 때부터 3일", 3 * 86400 - 5 < left <= 3 * 86400, left)
    old = json.loads(stamp.read_text()); put = lambda **k: stamp.write_text(json.dumps({**old, **k})); put(at=time.time() - 3 * 86400 + 2 * HOUR + 60); check("남은 시간을 알려 줌", await until(lambda: c.access.public()["left_h"] == 2)); await off(c)
    c = await app(); check("껐다 켜도 남은 시간만큼", await until(lambda: st(c) == "grace") and (await ask(c, "play_index", i=0)).get("locked") is None); put(at=time.time() - 3 * 86400 - 1); c.order.add([song()], None); left = len(c.queue); c.player.playing = True; check("3일이 지나면 멈추고 잠김", await until(lambda: st(c) == "offline") and not c.player.playing and "3일" in c.access.message, st(c)); check("대기열은 남아 있음", len(c.queue) == left > 0); await off(c)
    for name, bad in (("시계를 되돌린 것", {"at": time.time() + HOUR}), ("다른 로그인의 것", {"who": "x"}), ("망가진 것", {"at": "x"})):
        put(**bad); c = await app(); check(f"남은 시간이 {name}이면 안 열림", await until(lambda: st(c) == "offline"), st(c)); await off(c)
    put(at=time.time() - HOUR); ac.GRACE_S = 0; c = await app(); check("0으로 두면 칼리가 켜져 있을 때만", await until(lambda: st(c) == "offline")); await off(c); ac.GRACE_S = 3 * 86400

    # ---- 칼리가 다시 켜짐
    stamp.unlink(); c = await app(); await until(lambda: st(c) == "offline"); g.app = web.Application(); g.app.router.add_get("/karly", g.ws); g.say = {"type": "access_wait"}; await g.up(); await asyncio.sleep(1.5); check("막 켜진 칼리가 기다리라면 잠긴 채 다시 물어봄", st(c) == "offline" and c.vault.get() == "T1" and any(d["type"] == "hello" for d in g.seen[-3:]), st(c))
    g.say = {"type": "hello_ok"}; r = await ask(c, "recheck"); check("다시 확인을 누르면 바로 열림", r["ok"] and st(c) == "ok", r); left = c.access.left_s(); check("그때부터 다시 3일", left > 3 * 86400 - 5)

    # ---- 쓰는 중에 막힘
    c.order.add([song()], None); c.player.playing = True; c.remote.data["favorites"] = [1]; g.say = {"type": "login_expired", "reason": "not_member", "why": "not_approved"}; await g.kick(why="not_approved")
    check("쓰는 중에 허가가 빠지면 멈추고 까닭을 말함", await until(lambda: st(c) == "denied") and not c.player.playing and "허가된 서버가 아니" in c.access.message, c.access.public()); check("받아 둔 서버 목록과 이름을 치움", c.guilds == [] and c.me == {} and not c.remote.data["favorites"]); check("3일도 없음", c.access.left_s() == 0 and not stamp.exists()); check("디스코드 감시도 쉼", await until(lambda: not c.autostart.on)); check("로그인은 남김", c.vault.get() == "T1")
    check("막힌 동안에도 새 버전과 지우기는 됨", not (await ask(c, "open_download")).get("locked") and (await ask(c, "add_web", query="x"))["locked"]); r = await ask(c, "recheck"); check("다시 확인해도 그대로면 그렇게 말함", not r["ok"] and r["message"])
    await g.down(); await asyncio.sleep(1); check("막힌 뒤에는 칼리가 꺼져도 안 열림", not c.access.open, st(c)); g.app = web.Application(); g.app.router.add_get("/karly", g.ws); await g.up()
    g.say = {"type": "hello_ok"}; check("다시 허가되면 저절로 열림", await until(lambda: st(c) == "ok", 12) and await until(lambda: c.autostart.on)); check("저절로 틀지는 않음", not c.player.playing)
    g.say = {"type": "login_expired", "reason": "not_member", "why": "not_member"}; await g.kick(why="not_member"); await until(lambda: st(c) == "setup"); check("서버를 모두 떠나면 주소, 지문, 로그인이 모두 지워지고 까닭이 보임", st(c) == "setup" and not any(c.settings.get(k) for k in ("gate_url", "pin", "gate_before")) and c.vault.get() is None and "허가된 서버" in c.access.message and URL not in Path(H, "data", "settings.json").read_text(encoding="utf-8"), (st(c), c.access.message)); c.settings.update({"gate_url": URL}); c.vault.set("T1"); g.say = {"type": "login_expired", "reason": "not_member", "why": "not_approved"}; c.gate.reconnect(); await until(lambda: st(c) == "denied"); check("허가만 빠졌으면 주소와 로그인은 남음", c.settings.get("gate_url") == URL and c.vault.get() == "T1")
    r = await ask(c, "logout"); check("다른 계정으로 바꿀 수 있음. 칼리 쪽 로그인도 지움", r["ok"] and g.byes == ["T1"] and c.vault.get() is None and await until(lambda: st(c) == "login"), (r, g.byes, st(c)))

    # ---- 보통 로그아웃, 14일 지난 로그인, 버전이 안 맞음
    g.say = {"type": "hello_ok"}; g.pair = {"type": "paired", "token": "T2"}; await ask(c, "pair", code="1"); assert await until(lambda: st(c) == "ok"); g.say = {"type": "login_expired"}; await g.kick(); check("로그인이 풀리면 로그인 화면", await until(lambda: st(c) == "login") and c.vault.get() is None and c.access.left_s() == 0, st(c))
    g.say = {"type": "hello_ok"}; g.pair = {"type": "paired", "token": "T3"}; await ask(c, "pair", code="1"); assert await until(lambda: st(c) == "ok"); g.say = {"type": "update_required"}
    for w in list(g.open): await w.close()
    check("버전이 안 맞아도 확인된 지 얼마 안 됐으면 혼자 들음", await until(lambda: c.conn["state"] == "update_required") and st(c) == "grace", (c.conn, st(c))); await off(c); stamp.unlink(); c = await app(); check("확인된 적 없으면 새 버전부터", await until(lambda: st(c) == "update_required"), st(c)); await off(c)
    # ---- 답이 늦음
    ac.ASK_S = .5; c = await app(); c.access.forget(); c.vault.set("T3"); c.access._stamp(); c.gate._session_once = lambda *a: asyncio.sleep(9, "down"); c.access.state = "checking"; check("답이 늦으면 확인된 사람부터 열어 줌", await until(lambda: st(c) == "grace", 4), st(c)); await off(c)
    await http.close(); await g.down(); print("모두 통과")
asyncio.run(main())
