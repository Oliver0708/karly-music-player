"""앨범 커버: 파일 속 그림, 같은 폴더의 cover.jpg, 유튜브 그림(가짜 서버), 허용 안 된 주소, 큰 그림, 정리. (인터넷 필요 없음)"""
import asyncio, os, shutil, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp()
from karly_app import cache, media
from karly_app.core import Core

def ff(*a): subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *a], check=True)
def check(n, ok): print("통과" if ok else "실패", n); assert ok

class Resp:
    status = 200; headers = {}
    def __init__(s, n): s.n = n; s.content = s
    async def iter_chunked(s, k):
        for i in range(0, s.n, k): yield b"x" * min(k, s.n - i)
    async def __aenter__(s): return s
    async def __aexit__(s, *a): pass
class Sess:
    def __init__(s, n): s.n = n
    def get(s, *a, **k): return Resp(s.n)
    async def close(s): pass

async def main():
    m = Path(H) / "m"; m.mkdir(); (m / "b").mkdir(); (m / "c").mkdir()
    # mp3와 png는 미리 만들어 둔 것을 씀: 앱에 넣는 작은 ffmpeg는 푸는 것만 하고 mp3를 만들지는 못함
    for src, dst in (("red900.png", "p.png"), ("plain.mp3", "c/plain.mp3"), ("plain.mp3", "b/side.mp3"), ("withcover.mp3", "a.mp3")):
        shutil.copy(Path(__file__).resolve().parent / "data" / src, m / dst)
    ff("-i", str(m / "p.png"), str(m / "b/cover.jpg"))
    core = Core(asyncio.get_running_loop()) if Core.__init__.__code__.co_argcount == 2 else Core(loop=asyncio.get_running_loop())
    ts = [media.probe_file(str(m / x)) for x in ("a.mp3", "b/side.mp3", "c/plain.mp3")]
    await core._load_covers(ts)
    p = core.images.path_of(ts[0].cover)
    check("파일 속 커버를 꺼냄(600px 이하)", p and b"\xff\xd8" == open(p, "rb").read(2) and os.path.getsize(p) < 200_000)
    check("같은 폴더 cover.jpg", bool(ts[1].cover)); check("그림이 없으면 비워 둠", ts[2].cover == "")
    check("화면에 이름만 보냄", ts[0].public()["cover"] == ts[0].cover and "thumb" not in ts[0].public())
    im = core.images
    check("유튜브 그림 허용, 닮은 주소와 http는 막음", im.local_name("https://i.ytimg.com/vi/x/hq.jpg") and not any(
        im.local_name(u) for u in ("http://i.ytimg.com/a.jpg", "https://evilytimg.com/a.jpg", "https://ytimg.com.evil.io/a.jpg", "https://192.168.0.1/a.jpg")))
    u = "https://cdn.discordapp.com/avatars/1/a_b.gif?size=64"
    check("큰 GIF 프로필(900KB)도 받음", await im.fetch(u, Sess(900_000)) and os.path.getsize(im.path_of(im.local_name(u))) == 900_000)
    check("4MB 넘으면 안 받음", await im.fetch(u + "2", Sess(5_000_000)) is None)
    png = (m / "p.png").read_bytes(); v = "https://cdn.discordapp.com/avatars/2/c.png?size=64"
    from aiohttp import web
    async def slow(q):                       # 조각조각 늦게 오는 서버: 예전 코드는 첫 조각만 저장했음
        rs = web.StreamResponse(headers={"Content-Length": str(len(png))}); await rs.prepare(q)
        for i in range(0, len(png), 500): await rs.write(png[i:i + 500]); await asyncio.sleep(.02)
        return rs
    a = web.Application(); a.router.add_get("/x", slow); rn = web.AppRunner(a); await rn.setup(); await web.TCPSite(rn, "127.0.0.1", 53871).start()
    import aiohttp
    real = aiohttp.ClientSession()
    class Local:
        def get(s, u, **k): return real.get("http://127.0.0.1:53871/x", **k)
    f = im.dir / im.local_name(v); f.write_bytes(png[:300])
    await im.fetch(v, Local()); check("깨져 저장된 그림을 새로, 끝까지 받음", f.read_bytes() == png)
    await real.close(); await rn.cleanup()
    cache.KEEP_FILES = 2; im._prune(); check("오래된 그림 정리", len(list(im.dir.iterdir())) == 2)
    y = "https://i.ytimg.com/vi/abcdefghijk/"
    check("유튜브는 띠 없는 그림부터", media.cover_urls(y + "hqdefault.jpg")[:3] == [y + "maxresdefault.jpg", y + "hq720.jpg", y + "hqdefault.jpg"])
    check("이미 16:9면 그대로 먼저, 다른 사이트는 안 바꿈", media.cover_urls("https://i.ytimg.com/vi_webp/abcdefghijk/maxresdefault.webp")[0].endswith("webp")
          and media.cover_urls("https://i1.sndcdn.com/a.jpg") == ["https://i1.sndcdn.com/a.jpg"] and media.cover_urls("") == [])
    asked = []
    async def fake(u, session=None):
        asked.append(u); return "b.jpg" if "hq720" in u else None
    im.fetch, im.path_of = fake, lambda n: n
    w = media.Track("곡", kind="web", thumb=y + "hqdefault.jpg"); await core._load_covers([w])
    check("큰 그림이 없는 영상은 다음 그림으로, 패널에도 같은 그림", w.cover == "b.jpg" and w.thumb == y + "hq720.jpg" and len(asked) == 2)
    print("모두 통과")
asyncio.run(main())
