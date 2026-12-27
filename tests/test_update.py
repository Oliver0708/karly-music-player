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

    def prepare(z, v, stop, args, key=None): prepared.append((Path(z).read_bytes() == DATA, v)); p = swap.home() / "plan.json"; p.write_text("{}"); return p
    swap.prepare = prepare; swap.hand_over = lambda p, quiet=False: handed.append(p)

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
    u.told("9.9.9", "https://github.com/some/k"); r = await u.press(); check("칼리만 아는 새 버전은 받는 곳을 엶", u.s["state"] == "new" and not u.s["auto"] and r.get("open") and u.s["download"] == "https://github.com/some/k")
    u.told("9.9.9", "https://example.com/k"); check("모르는 받는 곳은 안 씀", u.s["download"] is None); sets["download_url"] = "https://github.com/me/k"; u.told("9.9.9", "https://github.com/some/k"); check("앱에 적힌 받는 곳이 먼저", u.s["download"] == "https://github.com/me/k"); sets.pop("download_url")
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
    for _ in range(200):          # 바꾸는 중이 된 다음에 앱을 닫으므로, 느린 컴퓨터에서는 조금 뒤에 옴
        if closed: break
        await asyncio.sleep(.02)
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
    await auto(gh, new, finish, sets, share, why, closed); await run.cleanup(); print("모두 통과")


async def auto(gh, new, finish, sets, share, why, closed):
    """알아서 받아 두기: 말없이 받고, 다 되면 한 줄, 끌 때 바꿈."""
    U, S = updater, swap; U.FIRST_S = .05; U.AGAIN_S, U.WRONG_S = .2, .2; gh.reset(); share[0] = False; root = Path(tempfile.mkdtemp()) / "Karly"; root.mkdir(); S.app_root = lambda exe=None: root
    hand, bad = [], [None]; mark = Path(os.environ["KARLY_HOME"]) / "data/update.json"
    def prepare(z, v, stop, args, key=None):
        if bad[0]: raise S.Problem(bad[0])
        n = S.beside(root, S.NEW); h = S.home() / "run"
        for d in (n, h): e = S.exe_of(d); e.parent.mkdir(parents=True, exist_ok=True); e.write_text("새")
        S._write(S.home() / "plan.json", {"pid": 1, "root": str(root), "new": str(n), "old": str(S.beside(root, S.OLD)), "helper": str(S.exe_of(h)), "from": APP_VERSION, "to": v, "key": key}); return S.home() / "plan.json"
    S.prepare = prepare; S.hand_over = lambda p, quiet=False: hand.append(quiet); sets["auto_update"] = True; closed.clear()
    async def on(want, tries=400):
        u = new(); u.start()
        for _ in range(tries):
            if want(u): return u
            await asyncio.sleep(.02)
        raise AssertionError((u.s, u.seen[-6:]))
    async def off(u): u.keep_plan = True; await u.stop(); S._drop(S.beside(root, S.NEW)); S._drop(S.home()); mark.unlink(missing_ok=True); hand.clear(); gh.reset(); bad[0] = None
    gh.slow = .01; share[0] = True; u = await on(lambda u: u.s["state"] == "ready"); seen = [x for x, _ in u.seen]
    check("알아서: 말없이 받고 준비됐다고만 함, 앱을 안 닫음(송출 중에도)", "getting" not in seen and "testing" not in seen and u.s["later"] and not u.s["quiet"] and not hand and not closed, seen)
    n = len(Web.asked); await u.stop(); check("알아서: 끄면 그때 바꾸고 다시 열지 않음", hand == [True] and S.waiting()); share[0] = False
    u = await on(lambda u: u.s["state"] == "ready"); await asyncio.sleep(.2); check("알아서: 못 바꾸고 다시 켜져도 이어서 기다림, 또 받지 않음", not any("download" in x for x in Web.asked[n:]) and u.plan and S.beside(root, S.NEW).exists())
    u.keep_plan = True; hand.clear(); await u.stop(); check("알아서: 컴퓨터를 끄는 중이면 안 바꾸고 남겨 둠", not hand and S.waiting())
    why[0] = "다른 파일이 있어요"; u = await on(lambda u: u.s["state"] == "ready"); await u.stop(); check("알아서: 그 사이 앱 폴더에 다른 파일이 생기면 안 바꿈", not hand); why[0] = ""
    # 다시 켜기
    u = await on(lambda u: u.s["state"] == "ready"); await u.press(); await finish(u, "swapping"); await asyncio.sleep(.1); check("다시 켜기: 바꾸고 다시 엶", hand == [False] and closed == [1]); await off(u); closed.clear()
    share[0] = True; u = await on(lambda u: u.s["state"] == "ready"); await u.press(); await asyncio.sleep(.2); check("다시 켜기: 송출 중이면 물어봄", not hand and not closed and u.s["state"] == "ready"); share[0] = False; await off(u)
    u = await on(lambda u: u.s["state"] == "ready"); gh.status = 500; await u.press(); await asyncio.sleep(.2); check("다시 켜기: 확인이 안 되면 받아 둔 것은 그대로", not hand and u.s["state"] == "ready" and u.plan); gh.status = 200
    gh.asset = {"digest": "sha256:" + "0" * 64}; await u.press(); await finish(u, "failed"); check("다시 켜기: 릴리스의 파일이 바뀌었으면 받아 둔 것은 안 씀", not hand and not u.plan); await off(u)
    # 받아 둔 뒤 릴리스가 바뀜
    u = await on(lambda u: u.s["state"] == "ready"); n = len(Web.asked); gh.tag = "v10.0.0"; u._wake.set(); await until(lambda: u.s["latest"] == "10.0.0" and u.s["state"] == "ready" and u.key); check("더 새 버전이 나오면 그것으로 다시", u.key["tag"] == "v10.0.0" and sum("download" in x for x in Web.asked[n:]) == 1)
    gh.status = 404; u._wake.set(); await until(lambda: not u.plan); check("릴리스를 거둬들이면 받아 둔 것을 치움", not S.beside(root, S.NEW).exists()); await off(u)
    # 잘못된 파일
    n = len(Web.asked); gh.data = DATA[:-1] + b"?" if DATA[-1:] != b"?" else DATA[:-1] + b"!"; u = await on(lambda u: u.s["state"] == "failed"); seen = [x for x, _ in u.seen]
    check("파일이 다르면 두 번 만에 멈추고 한 번만 말함", sum(x.endswith(NAME) for x in Web.asked[n:]) == 2 and seen.count("failed") == 1 and not hand and "쓰던 앱은 그대로" in u.s["reason"], seen); n = len(Web.asked); await asyncio.sleep(.6); check("멈춘 뒤에는 또 받지 않음", not any(x.endswith(NAME) for x in Web.asked[n:])); u.keep_plan = True; await u.stop()
    u = await on(lambda u: u.s["state"] == "new"); await asyncio.sleep(.5); check("앱을 껐다 켜도 같은 파일은 다시 안 받고 버튼만", not any(x.endswith(NAME) for x in Web.asked[n:]) and u.s["state"] == "new" and not u.s["quiet"], u.s)
    fixed = DATA + b"1"; gh.data = fixed; gh.asset = {"size": len(fixed), "digest": "sha256:" + hashlib.sha256(fixed).hexdigest()}; u._wake.set(); await until(lambda: u.s["state"] == "ready"); check("릴리스의 파일이 고쳐지면 다시 받음", True); await off(u)
    bad[0] = "받은 앱의 버전이 릴리스와 달라서 바꾸지 않았어요."; n = len(Web.asked); u = await on(lambda u: u.s["state"] == "failed"); check("옛 버전이 든 릴리스도 두 번 만에 멈춤", sum(x.endswith(NAME) for x in Web.asked[n:]) == 2 and not hand)
    bad[0] = None; gh.data = fixed; gh.asset = {"size": len(fixed), "digest": "sha256:" + hashlib.sha256(fixed).hexdigest()}; u._wake.set(); await until(lambda: u.s["state"] == "ready"); check("멈춘 채로도 파일이 고쳐지면 다시", True); await off(u)
    old = DATA[:-1] + bytes([DATA[-1] ^ 1]); gh.data = old; u = await on(lambda u: u._bad(u.key) == 1 if u.key else False); gh.data = DATA; await until(lambda: u.s["state"] == "ready"); check("GitHub의 답이 잠깐 옛것이면 말없이 다시 해서 됨", "failed" not in [x for x, _ in u.seen]); await off(u)
    # 안 될 때
    gh.data = DATA[:1000]; gh.slow = 0; real = U.fetch
    async def cut(*a, **k): cuts.append(1); raise U.Net("끊김")
    cuts = []; U.fetch = cut; u = await on(lambda u: len(cuts) >= 2); check("받다가 인터넷이 끊기면 말없이, 갈수록 뜸하게", "failed" not in [x for x, _ in u.seen] and u.s["state"] == "new" or u.hidden); U.fetch = real; gh.reset(); await until(lambda: u.s["state"] == "ready", 8); await off(u)
    room = S.need_space; S.need_space = lambda *a: (_ for _ in ()).throw(S.NoRoom("모자람")); u = await on(lambda u: "new" in [x for x, _ in u.seen]); await asyncio.sleep(.6); check("자리가 모자라면 말없이 버튼만", u.s["state"] == "new" and not mark.exists() and not hand, u.s); S.need_space = room; await off(u)
    why[0] = "권한이 없어요"; n = len(Web.asked); u = await on(lambda u: u.s["state"] == "new"); await asyncio.sleep(.4); check("바꿀 수 없는 자리면 안 받고 지금의 버튼", u.s["state"] == "new" and not any(x.endswith(NAME) for x in Web.asked[n:]) and not u.s["quiet"]); why[0] = ""; await off(u)
    gh.asset = {"state": "new"}; u = await on(lambda u: u.s["state"] == "new"); await asyncio.sleep(.2); check("파일을 올리는 중인 릴리스면 말없이 기다림", "failed" not in [x for x, _ in u.seen]); gh.asset = {}; await until(lambda: u.s["state"] == "ready"); await off(u)
    # 뒤에서 받는 중에
    gh.slow = .05; u = await on(lambda u: u.hidden and u._behind.get("percent")); check("뒤에서 받는 중에는 버튼이 그대로", u.s["state"] == "new" and u.s["quiet"]); await u.press(); check("그때 버튼을 누르면 이어서 보여 줌", u.s["state"] == "getting" and u.s["percent"] > 0); await finish(u, "swapping"); check("그러면 다 받고 바로 바꿈", hand == [False]); await off(u)
    gh.slow = .05; u = await on(lambda u: u.hidden and u._behind.get("percent")); await u.stop(); check("뒤에서 받는 중에 끄면 받던 것을 남기지 않음", not S.home().exists() and not hand); await off(u)
    gh.slow = .05; u = await on(lambda u: u.hidden and u._behind.get("percent")); sets["auto_update"] = False; await u.auto_changed(); check("받는 중에 끄기로 하면 멈추고 버튼만", u.s["state"] == "new" and not S.home().exists() and not u.s["quiet"]); await asyncio.sleep(.3); assert not u.working; sets["auto_update"] = True; gh.slow = 0; await u.auto_changed(); await until(lambda: u.s["state"] == "ready")
    sets["auto_update"] = False; await u.auto_changed(); check("받아 둔 뒤에 끄기로 하면 치움", u.s["state"] == "new" and not S.beside(root, S.NEW).exists() and not u.s["later"]); await u.stop(); check("꺼 두면 끌 때 안 바꿈", not hand)
    u = await on(lambda u: u.s["state"] == "new"); await asyncio.sleep(.3); check("꺼 두면 0.1.8처럼 알려 주기만", u.s["state"] == "new" and not u.s["quiet"] and not u.working); await off(u); sets["auto_update"] = True
    gh.tag = f"v{APP_VERSION}"; u = await on(lambda u: u.s["state"] == "newest"); gh.tag = "v9.9.9"; u.told("9.9.9", None); await until(lambda: u.s["state"] == "ready"); check("칼리가 새 버전을 알려 주면 바로 확인하고 받음", True); await off(u)


async def until(f, t=6):
    for _ in range(int(t / .02)):
        if f(): return
        await asyncio.sleep(.02)
    raise AssertionError("제때 안 됨")
asyncio.run(main())
