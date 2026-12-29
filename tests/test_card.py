"""'이번 달 내 음악' 저장: 화면이 그린 PNG만, 고른 자리에만, 안 될 때 있던 그림이 그대로인지, 나가는 요청이 없는지. 저장 창 자리에는 가짜를 씀."""
import asyncio, os, struct, sys, tempfile, zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import aiohttp
from karly_app import cleanup
from karly_app.core import Core
from karly_app.media import Track
from karly_app.server import UIServer


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
PNG = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(b"\0\0\0\0")) + chunk(b"IEND", b"")
OUT = Path(tempfile.mkdtemp()); asked, answer = [], [str(OUT / "그림")]


async def main():
    core = Core(asyncio.get_running_loop()); core.access.state = "ok"; server = UIServer(core, save_as=lambda name: (asked.append(name), answer[0])[1]); await server.start()
    async with aiohttp.ClientSession() as http:
        async def post(data, month="12", k=None):
            async with http.post(f"http://127.0.0.1:{server.port}/card?month={month}&k={server.key if k is None else k}", data=data) as r: return r.status, (await r.json() if r.status == 200 else {})
        st, r = await post(PNG)
        if r.get("locked"): core.access = type("A", (), {"open": True, "public": lambda s: {}})(); check("잠겨 있으면 저장 안 함", not asked); st, r = await post(PNG)
        check("고른 자리에 저장하고 .png를 붙임", r == {"ok": True, "message": "저장했어요: 그림.png"} and (OUT / "그림.png").read_bytes() == PNG and asked == ["12월 내 음악.png"], r)
        for bad in (b"", b"GIF89a", PNG[:-9], b"<html>", PNG + b"<script>"): check("PNG가 아니면 안 받음", not (await post(bad))[1]["ok"] and len(asked) == 1, bad[:9])
        check("너무 크면 거절", (await post(PNG[:-12] + b"\0" * (2 * 1024 * 1024) + PNG[-12:]))[0] == 413 and len(asked) == 1); check("열쇠가 없으면 거절", (await post(PNG, k="x"))[0] == 403 and len(asked) == 1)
        for m, want in (("1", "1월 내 음악.png"), ("../../x", "월 내 음악.png"), ("999", "월 내 음악.png")): await post(PNG, m); check("파일 이름에는 숫자만", asked[-1] == want, asked[-1])
        answer[0] = ""; check("저장을 그만둠", (await post(PNG))[1] == {"ok": False, "stopped": True}); answer[0] = str(OUT / "없는 폴더" / "a.png"); check("없는 폴더면 한 줄로", "저장하지 못했어요" in (await post(PNG))[1]["message"])
        real, os.replace = os.replace, lambda *a: (_ for _ in ()).throw(OSError(28, "가득")); (OUT / "있던 것.png").write_bytes(b"old"); answer[0] = str(OUT / "있던 것.png"); r = (await post(PNG))[1]; os.replace = real
        check("디스크가 가득 차면 있던 그림이 그대로, 쓰다 만 것도 안 남음", not r["ok"] and (OUT / "있던 것.png").read_bytes() == b"old" and sorted(p.name for p in OUT.iterdir()) == ["그림.png", "있던 것.png"], list(OUT.iterdir()))
        server.save_as = None; check("창이 없으면 못 한다고", not (await post(PNG))[1]["ok"])
    check("곡이 적으면 카드가 없음", core.card() == {"ok": False, "months": [], "pick": 0})
    calls = []; core.images.small = core.images.fetch = lambda *a, **k: calls.append(a)
    for i in range(3): core.days.add(Track(f"곡 {i}", "가수", kind="web", duration_ms=1000, page_url=f"https://www.youtube.com/watch?v=v{i:010d}", thumb=f"https://i.ytimg.com/vi/v{i:010d}/hqdefault.jpg"))
    name = core.images._small_name("https://i.ytimg.com/vi/v0000000002/mqdefault.jpg"); core.images.small_dir.mkdir(parents=True, exist_ok=True); (core.images.small_dir / name).write_bytes(b"x")
    big = core.images.local_name("https://i.ytimg.com/vi/v0000000001/hqdefault.jpg"); core.images.dir.mkdir(parents=True, exist_ok=True); (core.images.dir / big).write_bytes(b"x")
    r = core.card(); check("커버는 받아 둔 것만: 큰 것이 있으면 큰 것", [s["cover"] for s in r["months"][0]["songs"]] in ([name, big, ""], ["", big, name]) and not calls, r)
    await server.stop(); core.presence.shutdown(); cleanup.wipe(remote_logout=False); check("모두 지워도 저장한 그림은 남음", (OUT / "그림.png").exists())
asyncio.run(main())
