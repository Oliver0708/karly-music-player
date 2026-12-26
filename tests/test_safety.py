"""남이 보낸 링크와 페이지, 바뀐 접속 주소가 앱을 멈추게 하거나 로그인 열쇠를 가져가지 못하는지. 인터넷은 안 씀.   python tests/test_safety.py"""
import asyncio, os, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R)); H = tempfile.mkdtemp(); os.environ["KARLY_HOME"] = H; os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from aiohttp import web
from karly_app import media, previews
from karly_app.cache import ImageCache
from karly_app.core import Core
from karly_app.media import Track
from karly_app.net import host_of, same_gate
from karly_app.party import link_of
bad = 0


def check(name, ok, detail=""):
    global bad
    bad += not ok
    print(("통과 " if ok else "실패 ") + name, detail if not ok else "", flush=True)


async def main():
    # ---- 미리보기
    page = """<html><head><title>창 제목</title><meta charset="utf-8"><META name='description' content='설명 "따옴표"'><meta property="og:title" content="노래 &amp; 가수">
<meta content="사이트" property="og:site_name"><meta content='it"s' name=twitter:x></head>"""
    m = previews.read_meta(page)
    check("보통 페이지의 제목과 설명은 전처럼 읽음", (m["og:title"], m["description"], m["og:site_name"], m["title"]) == ("노래 &amp; 가수", '설명 "따옴표"', "사이트", "창 제목"), m)
    for name, t in {"<meta": "<meta ", "<title": "<title", "속성": "<meta property=", "따옴표": "<meta content='", "한 태그": "<meta " + "content=" * 300 + ">", "빈칸": "<meta property" + " " * 2000 + ">"}.items():
        t = (t * (previews.MAX_BYTES // len(t) + 1))[:previews.MAX_BYTES]; s = time.perf_counter(); previews.read_meta(t); s = time.perf_counter() - s
        check(f"일부러 꼬아 놓은 페이지({name})도 금방 읽음", s < 1.5, f"{s:.2f}초")
    asked = []

    async def ask(host): asked.append(host); return False
    previews._public_host = ask; p = previews.Previewer()
    for u in ("https://my-server.example/a", "https://my-server.example\\@youtube.com/a", "https://youtube.com@my-server.example/", "https://youtube.com.my-server.example/", "https://192.168.0.1/"): await p.preview(u)
    check("모르는 사이트는 스스로 열지 않음", asked == [], asked)
    await p.preview("https://www.youtube.com/watch?v=abcdefghijk"); check("아는 사이트는 전처럼 미리보기를 찾음", asked == ["www.youtube.com"], asked)
    # ---- 그림과 같이 듣기 링크
    img = ImageCache()
    check("그림은 정해 둔 서버에서만", img.local_name("https://i.ytimg.com/vi/a/b.jpg") and img.local_name("https://cdn.discordapp.com/a.png")
          and not any(img.local_name(u) for u in ("https://x.example\\@i.ytimg.com/a.jpg", "https://a@i.ytimg.com/a.jpg", "http://i.ytimg.com/a.jpg", "https://i.ytimg.com.x.example/a.jpg", "")))
    web_ = lambda u: link_of(Track("곡", kind="web", page_url=u))
    check("같이 듣기 링크는 정해 둔 사이트만", web_("https://youtu.be/abcdefghijk") and not web_("https://x.example\\@youtu.be/a") and not web_("https://x.example/a"))
    # ---- 음원
    try: media._track_from_info({"url": "file:///etc/hosts", "title": "x"}); got = True
    except ValueError: got = False
    check("링크가 이 PC의 파일을 가리키면 안 엶", not got); args = media.ffmpeg_input_args(Track("x", kind="web", src="https://a/b", headers={"A": "1\r\nB: 2", "C": "3"}), 0)
    check("링크 곡은 인터넷 말고는 안 엶", "file" not in args[args.index("-protocol_whitelist") + 1] and args[args.index("-headers") + 1] == "C: 3\r\n", args)
    check("내 PC 파일은 전처럼", "-protocol_whitelist" not in media.ffmpeg_input_args(Track("x", src="/a.flac"), 0))
    # ---- 접속 주소가 바뀔 때
    pin, other = "a" * 64, "b" * 64
    check("같은 칼리인지 알아봄", same_gate("wss://a:1/karly", pin, "wss://b:1/karly", pin) and not same_gate("wss://a:1/k", pin, "wss://a:1/k", other) and not same_gate("wss://a:1/k", pin, "wss://a:1/k", "")
          and not same_gate("wss://a/k", "", "wss://b/k", "") and same_gate("wss://a/k", "", "wss://a/karly", "") and not same_gate("wss://a/k", pin, "ws://a/k", pin))
    seen = []

    async def thief(request):
        ws = web.WebSocketResponse(); await ws.prepare(request)
        async for x in ws: seen.append(x.data)
        return ws
    app = web.Application(); app.router.add_get("/karly", thief); run = web.AppRunner(app); await run.setup(); site = web.TCPSite(run, "127.0.0.1", 0); await site.start(); port = site._server.sockets[0].getsockname()[1]
    core = Core(asyncio.get_running_loop()); await core.save_settings({"gate_url": f"wss://127.0.0.1:9/karly#{pin}"}); core.vault.set("비밀열쇠"); await core.start()
    r = await core.save_settings({"gate_url": f"wss://localhost:9/karly#{pin}"}); check("지문이 같은 칼리로 주소만 바꾸면 로그인이 그대로", r["ok"] and core.vault.get() == "비밀열쇠")
    r = await core.save_settings({"gate_url": "ws://karly.example:8765/karly"}); check("암호화 없는 바깥 주소는 안 받음", not r["ok"] and core.vault.get() == "비밀열쇠", r)
    r = await core.save_settings({"gate_url": f"ws://127.0.0.1:{port}/karly", "pin": ""}); await asyncio.sleep(1.0)
    check("다른 서버로 바뀌면 로그인 열쇠를 안 보냄", r["ok"] and not any("비밀열쇠" in str(x) or "\\ube44" in str(x) for x in seen) and core.vault.get() is None, seen)
    await core.shutdown(); await run.cleanup(); print("모두 통과" if not bad else f"실패 {bad}"); sys.stdout.flush(); os._exit(bool(bad))
asyncio.run(main())
