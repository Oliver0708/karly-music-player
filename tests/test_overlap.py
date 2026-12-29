"""겹치기가 정말 되는지: 다음 곡의 주소가 거절되거나 늦게 열릴 때, 도중에 대기열, 자리, 배속이 바뀔 때. 안 되면 까닭이 기록에 남는지.
가짜 스피커와 가짜 유튜브. (인터넷 필요 없음)   python tests/test_overlap.py [refuse|slow|change]"""
import asyncio, logging, os, subprocess, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np
from aiohttp import web


class Out:
    """가짜 스피커: 실제 빠르기로 받음."""
    def __init__(s, **k): s.rate, s.latency = k["samplerate"], .02
    def start(s): s.t = time.monotonic()
    def write(s, a): s.t = max(s.t, time.monotonic() - .1) + len(a) / s.rate; time.sleep(max(0, s.t - time.monotonic()))
    def stop(s): pass
    abort = close = stop


sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
from karly_app import speaker; speaker.system = None                 # 이 컴퓨터의 진짜 장치 목록은 안 봄(가짜 스피커에는 없는 것이라 소리 없이 지나감)
from karly_app import media, related
from karly_app.core import Core
from karly_app.media import Track
logs = []


class Keep(logging.Handler):
    def emit(self, r): logs.append(r.getMessage()) if r.name.startswith("karly") else None


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


async def main(part):
    logging.getLogger().addHandler(Keep()); logging.getLogger().setLevel(logging.INFO)
    ogg = os.path.join(H, "a.ogg"); subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=60", "-c:a", "libopus", "-b:a", "64k", ogg], check=True)
    plan, seen = {}, set()                                        # plan[영상] = 주소를 찾을 때마다: ok | 1mb(늘 403) | slowN(N초 뒤에야 첫 소리)
    async def audio(r):
        vid, how, py = r.match_info["vid"], r.match_info["how"], "Icy-MetaData" not in r.headers
        if how == "1mb": return web.Response(status=403)
        if how.startswith("slow") and not py and vid not in seen: seen.add(vid); await asyncio.sleep(float(how[4:]))      # 첫 대답만 늦음
        return web.FileResponse(ogg)
    a = web.Application(); a.router.add_get("/{vid}/{how}", audio); srv = web.AppRunner(a); await srv.setup(); site = web.TCPSite(srv, "127.0.0.1", 0); await site.start(); W = site._server.sockets[0].getsockname()[1]
    class YDL:
        def __init__(s, o): pass
        def __enter__(s): return s
        def __exit__(s, *x): pass
        def extract_info(s, u, download=False):
            time.sleep(.3); steps = plan[u[-11:]]; how = steps.pop(0) if len(steps) > 1 else steps[0]
            return {"title": u[-11:], "duration": 60, "webpage_url": u, "acodec": "opus", "abr": 130, "url": f"http://127.0.0.1:{W}/{u[-11:]}/{how}?c=VISIONOS&itag=251"}
    sys.modules["yt_dlp"] = types.SimpleNamespace(YoutubeDL=YDL)
    media.at_home = lambda u: False          # 가짜 유튜브가 127.0.0.1이라서
    core = Core(asyncio.get_running_loop()); s = core.settings; s.update({"lyrics": False, "skip_sponsors": False, "fade_s": 5, "related": False}); core.images.fetch = lambda *a, **k: asyncio.sleep(0)
    p = core.player; core._tick = asyncio.create_task(core._ticker()); n = [0]; ends = []
    end = p.on_end; p.on_end = lambda t: (ends.append(t), end(t))
    async def until(f, t=20):
        e = time.monotonic() + t
        while time.monotonic() < e and not f(): await asyncio.sleep(.02)
        return f()
    def song(*how):
        n[0] += 1; vid = f"v{n[0]:010}"; plan[vid] = list(how) or ["ok"]; return Track(vid, kind="web", page_url=f"https://www.youtube.com/watch?v={vid}", duration_ms=60_000)
    async def start(*songs, at=0):
        p.stop(); core.queue = []; core.index = -1; ends.clear(); await core._add(list(songs), True); await until(lambda: p.position_ms > 100); logs.clear()
        if at: await core.seek(at)
    fades = lambda: [l for l in logs if l.startswith("겹치기")]
    async def crossed(b, t=25): return await until(lambda: core.current is b and p.track is b, t) and not ends and p.state()["fading"]

    if part == "refuse":
        A, B = song(), song("1mb", "ok"); await start(A, B, at=46_000)
        check("다음 곡의 첫 주소가 거절돼도 5초 다 겹침", await crossed(B) and 4800 <= p.crossed_ms <= 5000 and "겹치기: 다음 곡과" in fades()[0], (p.crossed_ms, logs))
        A, B = song(), song("1mb", "1mb", "ok"); await start(A, B, at=52_500)
        check(f"끝 쪽으로 옮겨서 늦게 찾아도 남은 만큼 겹침({p.crossed_ms})", await crossed(B) and 2500 < p.crossed_ms < 5000 and len(fades()) == 1, (p.crossed_ms, logs))
        A, B = song(), song("1mb"); C = song(); await start(A, B, C, at=50_000); await until(lambda: ends)
        await until(lambda: fades()); check("끝내 못 찾으면 끝까지 틀고 까닭을 남김", fades() == ["겹치기 안 됨: 다음 곡의 주소를 못 찾음"] and await until(lambda: core.current is C and p.position_ms > 200), logs)
        A, B = song(), Track("없는 파일", src=os.path.join(H, "none.wav"), duration_ms=60_000); await start(A, B, at=53_000); await until(lambda: fades())
        check("파일이 없으면 끝까지 틀고 까닭을 남김", len(fades()) == 1 and "안 열림" in fades()[0] and ends == [A], (logs, ends))
        A, B = song(), song(); A2 = A; await start(A, B, at=49_000); A2.duration_ms = 66_000; await until(lambda: fades(), 15)
        check("곡이 알려진 길이보다 일찍 끝나면 그렇게 남김", "일찍 끝남" in fades()[0], logs)
        core.set_mode(); s.update({"fade_s": 0}); A, B = song(), song(); await start(A, B, at=57_000); await until(lambda: core.current is B, 10); check("0초면 겹치지 않고 기록도 없음", ends == [A] and not fades(), logs)
    elif part == "slow":
        for sec, at in ((4, 44_000), (8, 44_000)):
            A, B = song(), song(f"slow{sec}"); await start(A, B, at=at); check(f"다음 곡이 {sec}초 걸려 열려도 5초 다 겹침", await crossed(B) and p.crossed_ms >= 4800, (p.crossed_ms, logs))
        A, B = song(), song("slow4"); await start(A, B, at=52_500); check("7초 남았는데 4초 걸려 열리면 남은 만큼 겹침", await crossed(B) and 1500 < p.crossed_ms < 4500, (p.crossed_ms, logs))
        A, B = song(), song("slow30"); await start(A, B, at=51_000); await until(lambda: fades(), 15); check("끝날 때까지 안 열리면 앞 곡은 끝까지, 까닭을 남김", fades()[0].startswith("겹치기 안 됨: 다음 곡") and ends == [A], (logs, ends))
    else:
        A, B, C = song(), song(), song(); await start(A, B, at=49_000); await until(lambda: p._held); core.order.insert(core.index + 1, [C]) if hasattr(core.order, "insert") else core.queue.insert(core.index + 1, C); core._queue_changed()
        check("풀어 둔 뒤에 다음 곡이 바뀌어도 바뀐 곡과 겹침", await crossed(C) and p.crossed_ms >= 4500, (core.current.title, p.crossed_ms, logs))
        s.update({"related": True}); A, B = song(), song(); real = core._related_by_taste
        async def found(last): await asyncio.sleep(.5); return [B]
        core._related_by_taste = found
        import karly_app.core as c; c.RELATED_DELAY_S, c.RELATED_GAP_S = 4.0, 0; await start(A, at=49_500); core._rel_tried = (None, None); core._queue_changed()
        check("비슷한 곡이 끝 가까이에서 붙어도 겹침", await crossed(B) and p.crossed_ms > 3000, (p.crossed_ms, logs)); s.update({"related": False}); core._related_by_taste = real
        A, B = song(), song(); await start(A, B, at=51_000); await until(lambda: p._held); await core.toggle(); await asyncio.sleep(3); assert p.paused; await core.toggle()
        check("풀어 둔 채 멈췄다 다시 틀어도 겹침", await crossed(B) and p.crossed_ms >= 4800, (p.crossed_ms, logs))
        A, B = song(), song(); await start(A, B, at=50_000); await until(lambda: p._held); await core.seek(20_000); assert p._held is None; await asyncio.sleep(.5); await core.seek(54_000)
        check("앞으로 갔다가 다시 끝 쪽으로 옮겨도 겹침", await crossed(B) and p.crossed_ms >= 4500, (p.crossed_ms, logs))
        A, B = song(), song(); await start(A, B, at=57_000); check("겹칠 자리 안으로 옮기면 남은 만큼 겹침", await crossed(B) and 1500 <= p.crossed_ms <= 3000, (p.crossed_ms, logs))
        A, B = song(), song(); await start(A, B, at=46_000); await until(lambda: p._held); core.set_speed(2.0); check("배속을 바꿔도 겹침", await crossed(B) and p.crossed_ms >= 4000, (p.crossed_ms, logs)); core.set_speed(1.0)
        A, B = song(), song(); await start(A, B, at=52_000); await until(lambda: p._held); core.set_mode(repeat="one"); t0 = core._started
        check("한 곡 반복으로 바꾸면 그 곡의 처음과 겹침", await until(lambda: core._started != t0 and p.state()["fading"]) and core.current is A and p.position_ms < 1500 and not ends, logs); core.set_mode(repeat="off")
    p.stop(); core._tick.cancel(); await core.shutdown(); await srv.cleanup()


if __name__ == "__main__":
    parts = sys.argv[1:] or ["refuse", "slow", "change"]
    if len(parts) > 1:
        rs = [subprocess.Popen([sys.executable, __file__, x]) for x in parts]; assert not any([r.wait(110) for r in rs]); print("모두 통과")
    else:
        asyncio.run(main(parts[0]))
