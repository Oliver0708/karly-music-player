"""안내소로 로그인: 칼리가 준 주소의 모양, 신분이 다르면 아무것도 안 보냄, 안내소가 꺼졌을 때의 말, 주소가 바뀌었을 때, 화면. 흉내 안내소를 씀. (칼리, 디스코드, 인터넷 필요 없음)"""
import asyncio, hashlib, json, os, ssl, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from aiohttp import web
from karly_app import front
from karly_app.core import Core
from karly_app.server import LOCKED_OK, METHODS
P = 53995; F = f"http://127.0.0.1:{P}"; PIN = "ab" * 32; URL = "wss://karly.example.com:8765/karly"


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok, d


def cert(name):
    f = Path(H, name); subprocess.run([os.getenv("OPENSSL", "openssl"), "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=karly", "-keyout", f"{f}.key", "-out", f"{f}.pem"], check=True, capture_output=True)
    c = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH); c.load_cert_chain(f"{f}.pem", f"{f}.key"); return c, hashlib.sha256(ssl.PEM_cert_to_DER_cert(Path(f"{f}.pem").read_text())).hexdigest()


class Desk:
    """안내소와 그 너머의 칼리."""
    def __init__(s, ctx): s.ctx, s.say, s.heard, s.status = ctx, {"type": "where", "gate": f"{URL}#{PIN}"}, [], 0
    async def app(s, req):
        if s.status: return web.Response(status=s.status)
        ws = web.WebSocketResponse(); await ws.prepare(req); i, o = ssl.MemoryBIO(), ssl.MemoryBIO(); t = s.ctx.wrap_bio(i, o, server_side=True); up = False; line = b""
        async for m in ws:
            i.write(m.data)
            try:
                if not up: t.do_handshake(); up = True
                line += t.read()
                if b"\n" in line: s.heard.append(json.loads(line)); t.write(json.dumps(s.say).encode() + b"\n" if not isinstance(s.say, bytes) else s.say)
            except ssl.SSLWantReadError: pass
            except ssl.SSLError: break
            if (raw := o.read()): await ws.send_bytes(raw)
        await ws.close(); return ws


async def until(f, t=5):
    end = time.monotonic() + t
    while time.monotonic() < end and not f(): await asyncio.sleep(.02)
    return bool(f())


async def main():
    check("맞는 모양", front.place_of(f"{URL}#{PIN}") == (URL, PIN))
    for bad in (None, 5, "", URL, f"{URL}#{PIN[1:]}", f"{URL}#{PIN.upper()}", f"ws://karly.example.com:8765/karly#{PIN}", f"wss://karly.example.com@evil.example:1/karly#{PIN}", f"wss://karly.example.com:0/karly#{PIN}", f"wss://karly.example.com:99999/karly#{PIN}", f"{URL}?a#{PIN}", f"{URL}#{PIN}\n", f"wss://karly:8765/karly#{PIN}", f"wss://kаrly.example.com:8765/karly#{PIN}", "x" * 999): check(f"다른 모양은 안 받음 {str(bad)[:30]!r}", front.place_of(bad) == ("", ""))
    ctx, me = cert("me"); d = Desk(ctx); a = web.Application(); a.router.add_get("/app", d.app); run = web.AppRunner(a, shutdown_timeout=.1); await run.setup(); await web.TCPSite(run, "127.0.0.1", P).start()
    check("부탁하고 답을 받음", (await front.ask(F, me, {"type": "where", "token": "T"}))["gate"].startswith(URL) and d.heard == [{"type": "where", "token": "T"}]); d.heard.clear()
    async def why(url=F, pin=me):
        try: await front.ask(url, pin, {"type": "where", "token": "비밀"}); return ""
        except front.FrontError as e: return e.why
    check("신분이 다르면 아무것도 안 보냄", await why(pin="cd" * 32) == "fake" and d.heard == []); check("안 들어 있음", await why(pin="") == await why(url="") == "none"); check("안내소가 꺼짐", await why(url="http://127.0.0.1:9") == "down")
    for st, w in ((503, "off"), (429, "busy"), (500, "down"), (404, "down")): d.status = st; check(f"안내소의 답 {st}", await why() == w)
    d.status = 0; d.say = b"{\n"; check("깨진 답", await why() == "down"); d.say = b"[1]\n"; check("이상한 답", await front.ask(F, me, {}) == {}); d.say = b"x" * 9000; front.ASK_S = 1; check("끝나지 않는 답", await why() == "down"); front.ASK_S = 25; d.heard.clear()

    core = Core(asyncio.get_running_loop()); core.emit = lambda *x: None; core.gate.start = core.gate.reconnect = lambda: None; core.settings.values.update(front=F, front_pin=me); core.vault.set("T"); s = core.settings
    s.update({"gate_url": "wss://old.example.com:1/karly", "pin": PIN, "gate_before": {"url": "wss://older.example.com:1/karly", "pin": PIN}}); core.conn = {"state": "offline"}
    d.say = {"type": "where", "gate": f"{URL}#{'cd' * 32}"}; await core.find_karly(); check("주소와 지문이 바뀌어도 로그인은 그대로, 전 주소는 안 남김", s.get("gate_url") == URL and s.get("pin") == "cd" * 32 and s.get("gate_before") == {} and core.vault.get() == "T")
    for say in ({"type": "where", "gate": "wss://evil"}, {"type": "where"}, {"type": "access_wait"}, {"type": "blocked"}, {}): d.say = say; await core.find_karly(); check(f"그 밖의 답에는 아무것도 안 바꿈 {say}", s.get("gate_url") == URL and core.vault.get() == "T")
    core.conn = {"state": "online"}; d.say = {"type": "where", "gate": f"wss://other.example.com:1/karly#{PIN}"}; await core.find_karly(); check("그 사이에 이어졌으면 안 바꿈", s.get("gate_url") == URL)
    # 언제 물어보는지
    asked = []; core.find_karly = lambda: asked.append(1) or asyncio.sleep(0); core.conn = {"state": "offline"}; core._look_again(); check("끊기자마자는 안 물음", not asked and core._look_at > time.monotonic() + 50); gaps = []
    for _ in range(5): core._look_at = time.monotonic() - 1; core._look_again(); gaps.append(round(core._look_at - time.monotonic()))
    check("점점 드물게", len(asked) == 5 and gaps == [600, 1800, 3600, 3600, 3600], gaps); core.conn = {"state": "online"}; core._look_again(); check("이어지면 처음부터", core._looks == 0 and core._look_at == 0)
    del core.find_karly; core.conn = {"state": "offline"}; d.say = {"type": "login_expired", "why": "not_member"}; await core.find_karly(); check("서버를 떠난 사람: 지움", not s.get("gate_url") and not s.get("pin") and not core.vault.get())
    r = core._paired({"type": "paired", "token": "N", "gate": "wss://이상함"}); check("칼리가 준 주소가 이상하면 로그인 안 함", not r["ok"] and not core.vault.get() and not s.get("gate_url")); r = core._paired({"type": "paired", "token": "N", "gate": f"{URL}#{PIN}"}); check("로그인하면 주소가 저절로 들어옴", r["ok"] and core.vault.get() == "N" and (s.get("gate_url"), s.get("pin")) == (URL, PIN))
    r = core._paired({"type": "login_failed", "reason": "no_karly_server", "why": "not_member"}); check("다시 로그인했는데 서버에 없음: 지움", not r["ok"] and not s.get("gate_url") and not core.vault.get())
    core.settings.values.update(front="", front_pin=""); r = await core.login(); check("안내소가 안 들어 있으면 그렇다고 함", r["message"] == front.TEXT["none"]); check("옛 연결 버튼의 부탁은 없음", not any(m.startswith("connect_") and m != "connect_undo" for m in METHODS | LOCKED_OK)); await core.shutdown(); await run.cleanup()
    # 화면의 글: 친구에게 보이는 곳에 주소라는 말이 없음
    ui = Path(front.__file__).parent / "ui"; html = (ui / "index.html").read_text(encoding="utf-8"); js = (ui / "app.js").read_text(encoding="utf-8")
    check("화면에 '접속 주소', '칼리 주소', '지문'이 없음", not any(w in t for t in (html, js) for w in ("접속 주소", "칼리 주소", "지문")), [l[:90] for l in (html + js).splitlines() if any(w in l for w in ("접속 주소", "칼리 주소", "지문"))]); check("비상 칸은 숨어 있음", '<div class="card" id="emg" hidden>' in html)


def values():
    """앱에 든 값과 설정 파일."""
    import shutil, subprocess, sys
    from karly_app import paths
    from karly_app.settings import Settings
    top = Path(front.__file__).resolve().parent.parent; ours = json.loads((top / "karly_app/defaults.json").read_text(encoding="utf-8"))
    check("앱에 안내소가 들어 있고 칼리의 주소와 지문은 없음", front.ready(ours["front"], ours["front_pin"]) and not ours["gate_url"] and not ours["pin"])
    f = paths.data_dir() / "settings.json"; f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"gate_url": URL, "pin": PIN, "front": "https://old.example.workers.dev", "front_pin": "ab" * 32, "ticker": False}), encoding="utf-8"); s = Settings()
    check("쓰던 사람의 연결과 설정은 그대로, 안내소는 늘 새 앱의 것", (s.get("gate_url"), s.get("pin"), s.get("ticker"), s.get("front"), s.get("front_pin")) == (URL, PIN, False, ours["front"], ours["front_pin"]))
    s.save(); check("안내소는 설정 파일에 안 적음", not {"front", "front_pin"} & set(json.loads(f.read_text(encoding="utf-8")))); f.unlink()
    with tempfile.TemporaryDirectory() as t:                    # 묶기 직전의 검사: 공개하면 안 되는 값이 들어 있으면 멈춤
        t = Path(t); (t / "packaging").mkdir(); (t / "karly_app").mkdir(); shutil.copy(top / "packaging/set_release.py", t / "packaging")
        def put(**kw): (t / "karly_app/defaults.json").write_text(json.dumps({**ours, **kw}), encoding="utf-8"); return subprocess.run([sys.executable, str(t / "packaging/set_release.py"), "some/repo"], capture_output=True).returncode
        check("묶기 직전 검사: 지금 값은 됨", put() == 0)
        for kw in ({"gate_url": URL}, {"pin": PIN}, {"front": "https://home.example.com:8765"}, {"front": "https://203.0.113.5"}, {"front": URL}, {"front": ours["front"] + ":8765"}, {"front": ""}, {"front_pin": ""}, {"front_pin": "ab" * 31}, {"front": ours["front"] + "/x"}): check(f"막음 {list(kw)}", put(**kw) != 0, kw)


values(); asyncio.run(main()); print("안내소 시험 통과")
