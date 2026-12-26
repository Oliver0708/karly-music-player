"""소리를 고르게 보내는지: 노래가 늦게 열리거나 중간에 막혀도 칼리에서 곡이 건너뛰지 않아야 함. 진짜 접속구, 가짜 음원."""
import asyncio, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(R), str(R.parent / "karly-test")]
import karly_gate as kg
from aiohttp import web
from karly_app import gate
from karly_app.media import Track
G, FR = 5, 20

class Player:
    """디스코드처럼 20ms마다 하나씩 꺼냄."""
    def __init__(s): s.heard = []; s.t = None
    async def start(s, x): s.t = asyncio.create_task(s.run(x))
    async def run(s, x):
        src, t0, n = kg.KarlyStream(x), time.monotonic(), 0
        while not x.ended:
            b = src.read()
            if not b: break
            s.heard.append(x.played_ms if b != kg.OPUS_SILENCE else None); n += 1
            await asyncio.sleep(max(0, t0 + n * .02 - time.monotonic()))
    async def stop(s, x): pass
    pause = resume = stop
    async def takeover(s, x, ms): return False

def look(h):
    real = [v for v in h if v is not None]
    jumps = [(a, b) for a, b in zip(real, real[1:]) if b - a != FR]
    first = next(i for i, v in enumerate(h) if v is not None)
    holes, inside = 0, False
    for v in h[first:]:
        if v is None and not inside: holes += 1
        inside = v is None
    return jumps, holes

async def one(port, open_s, stall_at=None, stall_s=0.0, sec=7):
    async def frames(track, start, kbps, lufs):
        await asyncio.sleep(open_s)                            # 유튜브를 열고 소리 크기를 재는 시간
        for n in range(3000):
            if stall_at and n == stall_at: await asyncio.sleep(stall_s)
            if n % 25 == 0: await asyncio.sleep(0)
            yield b"\\xfc" + bytes(200)
    gate.opus_frames = frames
    tok = kg.TokenStore(tempfile.mkdtemp() + "/t"); pl = Player()
    async def allow(u, g): return True, "", {"channel_id": 1, "bitrate_k": 96}
    r = kg.KarlyRelay(tok, allow, pl); run = web.AppRunner(r.app()); await run.setup()
    await web.TCPSite(run, "127.0.0.1", port).start()
    s = gate.ShareRun(f"ws://127.0.0.1:{port}/karly", "", tok.redeem(tok.new_code(1)), Track(title="a", src="x", kind="file"), str(G), 0, None, lambda *a: None)
    s.start(); await asyncio.sleep(open_s + sec); await s.stop(); await asyncio.sleep(.3); await run.cleanup()
    return look(pl.heard)

async def main():
    a, b, c = await asyncio.gather(one(53931, .1), one(53932, 5), one(53933, .1, 150, 4, 9))
    print("바로 열림: 건너뜀", a[0], "끊김", a[1]); print("5초 뒤 열림: 건너뜀", b[0][:3], "끊김", b[1]); print("중간에 4초 막힘: 건너뜀", c[0][:3], "끊김", c[1])
    assert a == ([], 0) and b == ([], 0) and not c[0] and c[1] <= 1
    print("모두 통과")
asyncio.run(main())
