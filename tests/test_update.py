"""새 버전 찾기와 받기. GitHub 대신 이 PC 안에 연 가짜 서버를 씀. 앱을 실제로 바꾸는 것은 test_swap.py. (인터넷 필요 없음)"""
import asyncio, hashlib, os, sys, tempfile
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(os.environ["KARLY_HOME"], "tok")
import aiohttp
from aiohttp import web
from karly_app import APP_VERSION, swap, updater

REPO, URL = "someone/karly", "https://api.github.com/repos/someone/karly/releases/latest"
NAME, DATA = "Karly-Music-Player-windows.zip", os.urandom(3_000_000)


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d); assert ok


class Web:
    """https://주소/길 을 가짜 서버의 /주소/길 로 바꿔 부르는 접속."""
    port, asked = 0, []

    def __init__(self, **kw): self.http = aiohttp.ClientSession(**kw)
    async def __aenter__(self): return self
    async def __aexit__(self, *a): await self.http.close()

    def get(self, url, **kw):
        u = urlsplit(url); Web.asked.append(url)
        return self.http.get(f"http://127.0.0.1:{Web.port}/{u.hostname}{u.path}", **kw)


class Fake:
    """답을 바꿔 가며 쓰는 가짜 GitHub."""
    def __init__(self): self.reset()

    def reset(self):
        self.status, self.tag, self.asset, self.data, self.go, self.slow = 200, "v9.9.9", {}, DATA, "https://release-assets.githubusercontent.com/file", 0

    async def api(self, r):
        a = {"name": NAME, "state": "uploaded", "size": len(DATA), "digest": "sha256:" + hashlib.sha256(DATA).hexdigest(),
             "browser_download_url": f"https://github.com/{REPO}/releases/download/{self.tag}/{NAME}", **self.asset}
        body = {"tag_name": self.tag, "html_url": f"https://github.com/{REPO}/releases/tag/{self.tag}", "assets": [{"name": "other.zip"}, {k: v for k, v in a.items() if v is not None}]}
        return web.json_response(body if self.status == 200 else {}, status=self.status)

    async def move(self, r): return web.Response(status=302, headers={"Location": self.go})

    async def file(self, r):
        res = web.StreamResponse(); await res.prepare(r)
        for i in range(0, len(self.data), 200_000):
            try: await res.write(self.data[i:i + 200_000])
            except ConnectionError: break
            await asyncio.sleep(self.slow)
        return res


async def main():
    gh = Fake(); app = web.Application()
    app.router.add_get("/api.github.com/repos/someone/karly/releases/latest", gh.api)
    app.router.add_get(f"/github.com/{REPO}/releases/download/{{tag}}/{NAME}", gh.move)
    app.router.add_get("/release-assets.githubusercontent.com/file", gh.file)
    app.router.add_get("/evil.example.com/file", gh.file)
    run = web.AppRunner(app, shutdown_timeout=0.1); await run.setup(); site = web.TCPSite(run, "127.0.0.1", 0); await site.start()
    Web.port = site._server.sockets[0].getsockname()[1]
    updater._session = lambda **kw: Web(**kw); updater.file_name = lambda: NAME
    updater._builtin = lambda: {"update_url": URL}; updater.PRESS_S = 0
    swap.blocked = lambda: why[0]
    why, sets, prepared, handed, closed, asked, share, saving = [""], {"update_url": URL}, [], [], [], [], [False], [False]

    def prepare(z, v, stop, args): prepared.append((Path(z).read_bytes() == DATA, v)); p = swap.home() / "plan.json"; p.write_text("{}"); return p
    swap.prepare = prepare; swap.hand_over = lambda p: handed.append(p)

    def new():
        s = {"available": False, "required": False, "latest": None, "download": None}; seen = []
        u = updater.Updater(s, lambda k: sets.get(k, ""), lambda: seen.append((s["state"], s["percent"])), lambda t: None, lambda: share[0], lambda: asked.append(1), lambda: saving[0],
                            lambda: closed.append(1) or True)
        u.seen = seen; return u

    async def finish(u, *states):
        for _ in range(400):
            if u.s["state"] in states: return
            await asyncio.sleep(.02)
        raise AssertionError((states, u.s))

    # ---- 확인
    u = new(); check("처음에는 확인 중", u.s["state"] == "checking")
    await u.check(); check("새 릴리스가 있으면 켜짐", u.s["state"] == "new" and u.s["available"] and u.s["auto"] and u.s["latest"] == "9.9.9", u.s)
    gh.tag = f"v{APP_VERSION}"; u = new(); await u.check(); check("같은 버전이면 최신, 꺼짐", u.s["state"] == "newest" and not u.s["available"])
    gh.tag = "v0.0.1"; u = new(); await u.check(); check("옛 릴리스여도 최신", u.s["state"] == "newest")
    for code, word in ((404, "공개된"), (403, "GitHub"), (429, "GitHub"), (500, "안 돼요")):
        gh.status = code; u = new(); await u.check(); check(f"{code}이면 최신이라고 하지 않고 까닭을 말함", u.s["state"] == "unknown" and word in u.s["reason"] and not u.s["available"], u.s)
    gh.reset(); await u.press(); check("눌러서 다시 확인", u.s["state"] == "new")
    port, Web.port = Web.port, 1; u = new(); await u.check(); check("인터넷이 안 되면 그렇다고 함", u.s["state"] == "unknown" and "인터넷" in u.s["reason"]); Web.port = port
    sets["update_url"] = ""; u = new(); await u.check(); check("확인 주소가 없으면 버전만", u.s["state"] == "off")
    u.told("9.9.9", "https://example.com/k"); r = await u.press(); check("칼리만 아는 새 버전은 받는 곳을 엶", u.s["state"] == "new" and not u.s["auto"] and r.get("open") and u.s["download"] == "https://example.com/k")
    sets["update_url"] = "https://api.github.com/repos/other/karly/releases/latest"; u = new(); u.s.update(available=True, state="new"); u.found = {"latest": "9.9.9"}
    check("설정에서 바꾼 저장소에서는 스스로 받지 않음", u._repo() is None); sets["update_url"] = URL
    u = new(); await u.check(); gh.tag = f"v{APP_VERSION}"; await u.check(); check("릴리스를 거둬들이면 다시 꺼짐", u.s["state"] == "newest" and not u.s["available"]); gh.reset()

    # ---- 받을 파일 고르기
    async def refuse(what, word, **asset):
        gh.asset = asset; n = len(Web.asked); u = new(); await u.check(); await u.press(); await finish(u, "failed")
        check(what, word in u.s["reason"] and not prepared and not handed and not swap.home().exists() and not any("download" in a for a in Web.asked[n:]), (u.s, Web.asked[n:])); gh.reset(); return u
    await refuse("sha256이 없으면 받지 않음", "확인할 값", digest=None)
    await refuse("다른 곳의 주소면 받지 않음", "Karly의 것", browser_download_url=f"https://github.com/else/karly/releases/download/v9.9.9/{NAME}")
    await refuse("이 컴퓨터용 파일이 없으면 받지 않음", "아직 없어요", name="x.zip")
    await refuse("올리는 중인 파일은 받지 않음", "아직 없어요", state="new")
    await refuse("크기가 이상하면 받지 않음", "크기", size=10 ** 12)
    why[0] = "권한이 없어요."; await refuse("바꿀 수 없는 자리면 받기 전에 말함", "권한"); why[0] = ""

    # ---- 받기
    async def bad(name, word):
        u = new(); await u.check(); await u.press(); await finish(u, "failed"); check(name, word in u.s["reason"] and not prepared and not swap.home().exists(), u.s); gh.reset()
    gh.data = DATA[:-1] + bytes([DATA[-1] ^ 1]); await bad("한 글자라도 다르면 버림", "달라서")
    gh.data = DATA[:1_000_000]; await bad("덜 받아지면 버림", "달라서")
    gh.data = DATA + b"x" * 5_000_000; await bad("더 오면 버림", "달라서")
    gh.go = "https://evil.example.com/file"; await bad("GitHub 밖으로 넘기면 멈춤", "GitHub 밖")
    gh.go = "http://release-assets.githubusercontent.com/file"; await bad("https가 아니면 멈춤", "GitHub 밖")
    for x in ("https://github.com.evil.com/a", "https://githubusercontent.com.evil/a", "https://a@github.com/x", "https://github.com:8443/x", "ftp://github.com/x"): assert not updater.allowed(x), x
    u = new(); await u.check(); r = await u.press(); await finish(u, "swapping")
    n = [p for st, p in u.seen if st == "getting"]
    check("누르면 받고, 확인하고, 앱을 닫음", prepared == [(True, "9.9.9")] and len(handed) == 1 and closed == [1] and n[-1] == 100 and n == sorted(n) and len(set(n)) > 3, (prepared, handed, closed, n))
    await u.press(); check("바꾸는 중에 또 눌러도 한 번만", len(handed) == 1); await u.stop(); swap._drop(swap.home())

    # ---- 송출 중, MP3 저장 중
    share[0] = True; updater.SHARE_BPS = 10 ** 9; prepared.clear(); handed.clear(); closed.clear()
    u = new(); await u.check(); await u.press(); await finish(u, "ready"); check("송출 중이면 바꾸기 전에 물어봄", asked == [1] and not handed and not closed)
    await asyncio.sleep(.05); await u.press(); await finish(u, "ready"); await asyncio.sleep(.05); check("나중에 다시 눌러도 물어봄", asked == [1, 1] and not handed)
    await u.press(confirmed=True); await finish(u, "swapping"); await asyncio.sleep(.05); check("그러자고 하면 바꿈", len(handed) == 1 and closed == [1]); await u.stop(); swap._drop(swap.home())
    share[0] = False; saving[0] = True; handed.clear(); u = new(); await u.check(); await u.press(); await asyncio.sleep(.6)
    check("MP3로 저장하는 중이면 기다림", not handed); saving[0] = False; await finish(u, "swapping"); await u.stop(); swap._drop(swap.home())

    # ---- 받는 중에 앱을 끔
    gh.slow = .1; handed.clear(); u = new(); await u.check(); await u.press()
    for _ in range(100):
        if list(swap.home().glob("*.part")): break
        await asyncio.sleep(.02)
    check("받는 중에는 .part", list(swap.home().glob("*.part")) and not list(swap.home().glob("*.zip"))); await u.check(); check("받는 중에 다시 확인해도 그대로", u.s["state"] == "getting")
    await u.stop(); check("끄면 받던 것을 남기지 않음", not swap.home().exists() and not handed)
    await run.cleanup(); print("모두 통과")
asyncio.run(main())
