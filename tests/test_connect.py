"""디스코드에서 연결하기: 주소 모양, 문이 열려 있는 동안과 닫힌 뒤, 다른 사이트가 몰래 보내는 것, 숫자, 닿아 보기, 바꾸기 전에 묻기, 되돌리기. (인터넷 필요 없음)"""
import asyncio, json, os, sys, tempfile
from pathlib import Path
from urllib.parse import quote
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import aiohttp
from aiohttp import web
from karly_app import connect_link as cl
from karly_app.connect_link import Connector, Door, parse
from karly_app.core import Core
from karly_app.server import LOCKED_OK, METHODS
cl.PORT = P = 53993; PIN, PIN2 = "ab" * 32, "cd" * 32; URL, URL2 = "wss://karly.example.com:8765/karly", "wss://new.example.com:8765/karly"
link = lambda url=URL, pin=PIN, n="47": f"a={quote(f'{url}#{pin}', safe='')}&n={n}"


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok, d


def shapes():
    check("맞는 모양", parse(link()) == (URL, PIN, "47"))
    A = lambda a: f"a={quote(a, safe='')}&n=47"
    for name, bad in {"암호화 없음": A(f"ws://k.example.com:8765/karly#{PIN}"), "지문 없음": A(URL), "짧은 지문": A(f"{URL}#{PIN[:-1]}"), "긴 지문": A(f"{URL}#{PIN}a"), "큰 글자 지문": A(f"{URL}#{PIN.upper()}"), "골뱅이": A(f"wss://karly.example.com@evil.example:8765/karly#{PIN}"),
                      "다른 길": A(f"wss://k.example.com:8765/x#{PIN}"), "물음표": A(f"{URL}?x=1#{PIN}"), "file": A(f"file:///karly#{PIN}"), "javascript": A(f"javascript:alert(1)//#{PIN}"), "줄바꿈": A(f"{URL}#{PIN}\n"), "비슷한 글자": A(f"wss://kаrly.example.com:8765/karly#{PIN}"),
                      "포트 0": A(f"wss://k.example.com:0/karly#{PIN}"), "포트 99999": A(f"wss://k.example.com:99999/karly#{PIN}"), "포트 없음": A(f"wss://k.example.com/karly#{PIN}"), "태그": A(f"wss://<b>.example.com:8765/karly#{PIN}"), "점 없는 이름": A(f"wss://karly:8765/karly#{PIN}"),
                      "숫자 하나": link(n="7"), "숫자 셋": link(n="123"), "0으로 시작": link(n="07"), "숫자 아님": link(n="ab"), "숫자 없음": link().split("&")[0], "다른 명령을 더 붙임": link() + "&token=x", "주소 둘": link() + "&a=x", "아주 김": link() + "&" + "a" * 600, "없음": "", "글이 아님": None, "수": 7, "목록": [link()]}.items(): check("거절: " + name, parse(bad) is None, bad)


async def post(h, body=None, port=P, origin="mine", host=None, **k):
    head = {} if origin is None else {"Origin": f"http://127.0.0.1:{port}" if origin == "mine" else origin}
    if host: head["Host"] = host
    async with h.post(f"http://127.0.0.1:{port}/connect", headers={**head, **k.pop("headers", {})}, **({"json": body} if body is not None else k)) as r: return r.status
async def is_open(port=P):
    try: _, w = await asyncio.open_connection("127.0.0.1", port); w.close(); return True
    except OSError: return False


async def door(h):
    got = []; d = Door(lambda *x: got.append(x)); await d.open(); js = {"link": link()}
    check("다른 사이트", await post(h, js, origin="https://evil.example") == 403); check("어디서 왔는지 없음", await post(h, js, origin=None) == 403); check("Origin이 null(숨은 창)", await post(h, js, origin="null") == 403)
    check("localhost라는 이름", await post(h, js, origin=f"http://localhost:{P}") == 403); check("이름만 바꿔 내 PC로 돌림", await post(h, js, host=f"evil.example:{P}") == 403)
    check("양식으로 보냄", await post(h, data=json.dumps(js), headers={"Content-Type": "text/plain"}) == 403)
    async with h.get(f"http://127.0.0.1:{P}/connect", headers={"Host": f"evil.example:{P}"}) as r: check("다른 이름으로는 화면도 안 줌", r.status == 403)
    async with h.options(f"http://127.0.0.1:{P}/connect", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}) as r: check("다른 사이트의 물음(preflight)에 허락 안 함", r.status == 405 and not any(k.lower().startswith("access-control") for k in r.headers))
    for bad in ({"link": "x"}, {}, [], 5, {"link": link() + "&x=1"}): check(f"이상한 것 거절 {str(bad)[:20]}", await post(h, bad) == 400)
    check("깨진 글", await post(h, data="{", headers={"Content-Type": "application/json"}) == 400); check("아주 큰 것", await post(h, {"link": "a" * 9000}) == 400); check("여기까지 아무것도 안 받음", got == [])
    async with h.get(f"http://127.0.0.1:{P}/connect") as r:
        t, c = await r.text(), r.headers["Content-Security-Policy"]; check("화면", r.status == 200 and "돌아가 주세요" in t and "http" not in t and "{" + "앱}" not in t and "history.replaceState" in t and t.index("location.hash") < t.index("replaceState"), t[-900:])
        check("화면의 규칙", "default-src 'none'" in c and "connect-src 'self'" in c and "frame-ancestors 'none'" in c and r.headers["Cache-Control"] == "no-store" and r.headers["Referrer-Policy"] == "no-referrer")
    check("제대로 온 것", await post(h, js) == 204 and got == [(URL, PIN, "47")]); check("두 번째는 안 받음", await post(h, js) == 409 and len(got) == 1); await d.close(); check("닫으면 문이 없음", not await is_open())


async def steps(h):
    now, saved, seen, reach = ["", ""], [], [], [(True, "")]
    async def health(url, pin): seen.append((url, pin)); await asyncio.sleep(.02); return reach[0]
    async def save(url, pin): saved.append((url, pin)); now[:] = url, pin; return {"ok": True}
    out = []; c = Connector(lambda: tuple(now), health, save, out.append)
    async def receive(l=None): r = await post(h, {"link": l or link()}); await asyncio.sleep(.05); return r
    check("처음에는 문이 없음", not await is_open()); r = await c.open(); check("기다림", r["step"] == "wait" and await is_open()); check("받음", await receive() == 204)
    d = c.public(); check("숫자 셋을 물음", d["step"] == "pick" and len(set(d["nums"])) == 3 and "47" in d["nums"] and all(10 <= int(n) <= 99 for n in d["nums"]) and d["nums"] == sorted(d["nums"]), d)
    check("화면에는 주소도 맞는 숫자도 안 줌", "example.com" not in json.dumps(out) and set(d) == {"step", "kind", "nums", "text"}); check("받자마자 문이 닫힘", not await is_open()); check("묻기 전에는 닿지도 넣지도 않음", not seen and not saved)
    r = await c.pick("47"); check("처음 쓰는 사람: 닿아 보고 넣음", r["step"] == "done" and r["kind"] == "new" and seen == [(URL, PIN)] and saved == [(URL, PIN)])
    await c.open(); await receive(); check("똑같은 주소", c.public()["kind"] == "same" and len(saved) == 1)
    await c.open(); await receive(link(URL2)); wrong = next(n for n in c.public()["nums"] if n != "47"); r = await c.pick(wrong); check("틀린 숫자면 끝", (r["step"], r["kind"]) == ("bad", "wrong") and len(seen) == 1); check("한 번 더 골라 볼 수 없음", (await c.pick("47"))["ok"] is False and len(saved) == 1)
    await c.open(); await receive(link(URL2)); await c.pick(""); check("여기 없어요", c.public()["kind"] == "wrong")
    await c.open(); await receive(link(URL2)); reach[0] = (False, "닿지 않았어요"); r = await c.pick("47"); check("안 닿으면 묻지 않고 그대로", r["kind"] == "reach" and now == [URL, PIN] and len(saved) == 1); reach[0] = (True, "")
    await c.open(); await receive(link(URL2)); r = await c.pick("47"); check("같은 칼리의 새 주소는 물어봄", (r["step"], r["kind"]) == ("ask", "moved") and len(saved) == 1); await c.close(); check("그대로 두기", (await c.go())["ok"] is False and now == [URL, PIN])
    await c.open(); await receive(link(URL2, PIN2)); r = await c.pick("47"); check("다른 칼리는 따로 물어봄", (r["step"], r["kind"]) == ("ask", "other") and len(saved) == 1); two = await asyncio.gather(c.go(), c.go()); check("바꾸기를 두 번 눌러도 한 번", saved[1:] == [(URL2, PIN2)] and sum(x["ok"] for x in two) == 1)
    # 닫기, 다시 열기, 시간
    await c.open(); await c.close(); check("창을 닫으면 문도 닫힘", not await is_open() and c.public()["step"] == "off"); a, b = await asyncio.gather(c.open(), c.open()); check("두 번 눌러도 문은 하나", c.public()["step"] == "wait" and await is_open(), (a, b)); await c.close(); check("닫힘", not await is_open())
    await c.open(); t = asyncio.create_task(receive(link(URL2))); await asyncio.sleep(.03); await c.close(); await t; check("받는 사이에 닫음", c.public()["step"] == "off" and not await is_open())
    await c.open(); await receive(); t = asyncio.create_task(c.pick("47")); await asyncio.sleep(.005); await c.close(); await t; check("닿아 보는 사이에 닫으면 안 넣음", c.public()["step"] == "off" and len(saved) == 2)
    cl.WAIT_S = .1; await c.open(); await asyncio.sleep(.25); check("시간이 지나면 닫힘", c.public()["kind"] == "late" and not await is_open()); cl.WAIT_S = 600; await c.open(); check("다시 하기", c.public()["step"] == "wait"); await c.close()
    other = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", P); r = await c.open(); check("다른 프로그램이 그 자리를 쓰면 붙여넣기로", (r["step"], r["kind"]) == ("bad", "port")); other.close(); await other.wait_closed()


async def app(h):
    core = Core(asyncio.get_running_loop()); events = []; core.emit = lambda k, d=None: events.append((k, d)); core.gate.start = core.gate.reconnect = lambda: None; asked = []
    async def health(url="", pin=""): asked.append((url, pin)); return True, ""
    core.gate.check_health = health; names = {"connect_open", "connect_close", "connect_pick", "connect_go", "connect_undo"}; check("잠겨 있어도 됨(처음 연결이라)", names <= METHODS and names <= LOCKED_OK)
    core.settings.update({"gate_url": URL, "pin": PIN}); core.vault.set("열쇠"); await core.connect_open(); await post(h, {"link": link(URL2)}); await asyncio.sleep(.05); await core.connect_pick("47"); r = await core.connect_go()
    check("같은 칼리: 주소만 바뀌고 로그인은 그대로", r["kind"] == "moved" and core.settings.get("gate_url") == URL2 and core.vault.get() == "열쇠" and asked == [(URL2, PIN)], r)
    check("전 주소를 기억", core.settings.get("gate_before") == {"url": URL, "pin": PIN}); r = await core.connect_undo(); check("되돌리기", r["ok"] and core.settings.get("gate_url") == URL and core.settings.get("gate_before") == {} and core.vault.get() == "열쇠"); check("또 되돌릴 것은 없음", not (await core.connect_undo())["ok"])
    await core.connect_open(); await post(h, {"link": link(URL2, PIN2)}); await asyncio.sleep(.05); await core.connect_pick("47"); r = await core.connect_go(); check("다른 칼리: 로그인 열쇠를 지움", core.settings.get("pin") == PIN2 and not core.vault.get())
    await core.save_settings({"gate_before": {"url": "wss://evil.example:1/karly", "pin": ""}}); check("화면이 되돌릴 주소를 못 바꿈", core.settings.get("gate_before") == {"url": URL, "pin": PIN}); await core.connect_open(); await core.shutdown(); check("앱을 끄면 문도 닫힘", not await is_open())


async def health():
    from karly_app.gate import GateLink
    hits = []
    async def ok(r): hits.append(dict(r.headers)); return web.Response(text="karly ok")
    async def away(r): raise web.HTTPFound("http://127.0.0.1:%d/karly/health" % P)
    a = web.Application(); a.router.add_get("/karly/health", ok); a.router.add_get("/away/health", away); run = web.AppRunner(a); await run.setup(); await web.TCPSite(run, "127.0.0.1", P).start()
    g = GateLink(lambda: "ws://127.0.0.1:1/karly", lambda: "", lambda: "비밀열쇠", lambda *x: None); check("준 주소에 닿아 봄", (await g.check_health(f"ws://127.0.0.1:{P}/karly"))[0] and "비밀열쇠" not in json.dumps(hits)); check("안 주면 지금 주소", not (await g.check_health())[0]); check("다른 곳으로 돌리면 안 따라감", not (await g.check_health(f"ws://127.0.0.1:{P}/away"))[0]); await run.cleanup()


async def main():
    shapes()
    async with aiohttp.ClientSession() as h: await door(h); await steps(h); await health(); await app(h)
asyncio.run(main()); print("연결하기 시험 통과")
