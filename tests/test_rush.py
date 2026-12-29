"""같이 듣기, 같이 보기에서 버튼을 마구 눌렀을 때: 칼리가 넘친 말을 버려도(10초에 60번까지) 마지막 곡과 자리는 꼭 전해지는지. 시계는 열 배 빠르게.   python tests/test_rush.py"""
import asyncio, os, random, sys, tempfile, time, types
from collections import deque
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=None, check_output_settings=lambda **k: None)
from karly_app import party as pt, speaker; speaker.system = None
from karly_app.core import Core
def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
check("칼리의 규칙보다 적게", pt.PACE_MAX < 60 and pt.PACE_S > 10 and pt.PACE_GAP_S * (pt.PACE_MAX - pt.PACE_FREE) > 7)
pt.PACE_S, pt.PACE_GAP_S = pt.PACE_S / 10, pt.PACE_GAP_S / 10


class Gate:
    """접속구가 하는 대로: 1초에 60번 넘게 온 것은 버리고, 곡 번호가 다른 말은 안 들음."""
    def __init__(s): s.times, s.lost, s.log, s.gen, s.sync, s.next, s.up = deque(), 0, [], 0, None, None, True
    async def send(s, d):
        await asyncio.sleep(0)
        if not s.up: return False
        k = d["type"][6:]; s.log.append(d); now = time.monotonic()
        if k in ("song", "video", "sync", "next", "state"):
            while s.times and now - s.times[0] > 1.0: s.times.popleft()
            if len(s.times) >= 60: s.lost += 1; return True
            s.times.append(now)
        if k in ("song", "video"): s.gen, s.sync, s.next = d["gen"], None, None
        elif k == "sync" and d["gen"] == s.gen: s.sync = d["n"]
        elif k == "next": s.next = d["n"]
        return True


async def main():
    core = Core(asyncio.get_running_loop()); core.features = ["party"]; p, g = core.party, Gate(); core.gate.send = g.send; p.role, p.id, p._online = "host", "p1", True; rnd = random.Random(4)
    t = time.monotonic(); await asyncio.gather(*(p._send("sync", gen=0, n=i) for i in range(20))); check("보통 때는 바로 감", len(g.log) == 20 and time.monotonic() - t < .1 and not p._held)
    for turn in range(3):
        jobs, gen, at, nx = [], g.gen + 1000, None, None
        for i in range(300):
            k = rnd.random()
            if k < .2: gen += 1; at = nx = None; jobs.append(asyncio.ensure_future(p._send(rnd.choice(("song", "video")), gen=gen, n=i)))
            elif k < .7: at = i; jobs.append(asyncio.ensure_future(p._send("sync", gen=gen, n=i)))
            elif k < .9: nx = i; jobs.append(asyncio.ensure_future(p._send("next", n=i)))
            else: jobs.append(asyncio.ensure_future(p._send(rnd.choice(("list", "sing", "react")), gen=gen, n=i)))
            await asyncio.sleep(rnd.choice((0, 0, .001, .004)))
        gen += 1; jobs += [asyncio.ensure_future(p._send("video", gen=gen, n=900)), asyncio.ensure_future(p._send("next", n=901)), asyncio.ensure_future(p._send("sync", gen=gen, n=902))]
        t = time.monotonic(); done = await asyncio.wait_for(asyncio.gather(*jobs), 5); check(f"300번을 쏟아도 마지막 곡, 다음 곡, 자리가 전해짐({(time.monotonic() - t) * 10:.1f}초 안)", (g.gen, g.next, g.sync) == (gen, 901, 902) and all(done), (g.gen, gen, g.next, g.sync)); check("칼리가 버린 말이 없음", not g.lost, g.lost)
    await asyncio.sleep(.1); check("남은 것 없음", not p._held and p._pacer.done())
    # 끊김, 끝남
    p._told.extend([time.monotonic()] * 60); a = [asyncio.ensure_future(p._send("song", gen=1, n=1)), asyncio.ensure_future(p._send("sync", gen=1, n=2))]; await asyncio.sleep(0); g.up = False; p.offline(); check("끊기면 못 보냈다고 알게 됨(돌아오면 다시 알림)", await asyncio.wait_for(asyncio.gather(*a), 1) == [False, False] and not p._held)
    g.up = True; p.online(); check("다시 붙으면 새로 셈", not p._told); await asyncio.sleep(.02); p._told.extend([time.monotonic()] * 60); n = len(g.log); a = asyncio.ensure_future(p._send("sync", gen=1, n=3)); await asyncio.sleep(0); p._finish(""); check("끝나면 기다리던 말은 안 보냄", await asyncio.wait_for(a, 1) is False and not [d for d in g.log[n:] if d["type"] == "party_sync"], (a, g.log[n:]))
    print("보내는 빠르기 시험 통과"); os._exit(0)


asyncio.run(main())
