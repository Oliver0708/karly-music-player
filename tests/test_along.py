"""다 같이 듣는 동안 내 PC에서도 듣기(along.py): 곡이 넘어가도 이어지는지, 통화방과 같은 자리인지, 멈춤과 옮기기, 끊김, 켜고 끄기.
가짜 스피커와 가짜 칼리(0.6초를 모은 뒤 틂). (인터넷 필요 없음)   python tests/test_along.py [part]"""
import asyncio, json, logging, os, subprocess, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from aiohttp import web, WSMsgType


class Out:
    """가짜 스피커: 실제 빠르기로 받음."""
    def __init__(s, **k): s.rate, s.latency = k["samplerate"], .02
    def start(s): s.t = time.monotonic()
    def write(s, a):
        s.t = max(s.t, time.monotonic() - .1) + len(a) / s.rate
        while (left := s.t - time.monotonic()) > 0: time.sleep(min(left, .004))      # 조금씩 잠: 한가한 시험 맥은 한 번에 자면 0.15초까지 늦게 깨움(진짜 스피커에는 없는 일)
    def stop(s): pass
    abort = close = stop


sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
from karly_app import speaker; speaker.system = None
from karly_app import gate, media
from karly_app.core import Core
from karly_app.media import Track


SLOW = sys.platform == "darwin"        # GitHub의 시험 맥은 한참씩 멈칫함
def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


class Room:
    """가짜 칼리: 앱이 보낸 조각을 0.6초 모은 뒤 20ms에 하나씩 틂."""
    def __init__(s): s.starts, s.pos, s.moving, s.ws, s.title, s.takes, s.slow, s.at = [], 0, False, None, "", False, 0, 0.0
    async def talk(s, req):
        ws = web.WebSocketResponse(); await ws.prepare(req); buf, st = [], {"eof": False, "on": False, "paused": False, "end": None}; job = None
        async def play():
            t = time.monotonic()
            while st["end"] is None:
                t += .02; await asyncio.sleep(max(0, t - time.monotonic()))
                if s.ws is not ws: return
                if not st["on"]:
                    if len(buf) < 30 and not st["eof"]: s.moving = False; continue
                    st["on"] = True
                s.moving = bool(buf) and not st["paused"]
                if st["paused"]: continue
                if buf: s.pos, s.at = buf.pop(0) + 20, time.monotonic()
                elif st["eof"]: st["end"] = "finished"
                else: st["on"] = False
            s.moving = False
            if not ws.closed: await ws.send_json({"type": "finished", "reason": st["end"], "played_ms": s.pos})
        s.end = lambda why: st.update(end=why); s.say = ws.send_json
        async for m in ws:
            if m.type == WSMsgType.BINARY: buf.append(gate.HEADER.unpack(m.data[:gate.HEADER.size])[1]); continue
            if m.type != WSMsgType.TEXT: break
            d = json.loads(m.data); k = d["type"]
            if k == "hello": await ws.send_json({"type": "hello_ok"})
            elif k == "ping":
                if s.slow: await asyncio.sleep(s.slow)
                await ws.send_json({"type": "pong", "played_ms": s.pos})
            elif k == "share_start":
                s.ws, s.title, s.pos = ws, d["track"], d["start_ms"]; s.starts.append(d["track"]); s.moving = False
                if s.takes: await ws.send_json({"type": "share_queued", "position": 1}); await asyncio.sleep(.6)
                await ws.send_json({"type": "share_ok", "bitrate_k": 64}); job = asyncio.create_task(play())
            elif k == "pause": st["paused"] = True
            elif k == "resume": st["paused"] = False
            elif k == "seek": buf.clear(); st["on"] = st["eof"] = False; s.pos = d["pos_ms"]
            elif k == "eof": st["eof"] = True
            elif k == "stop": st["end"] = "stopped_by_app"
        if s.ws is ws: s.moving = False
        return ws


async def main(part):
    if part == "log": logging.basicConfig(level=logging.INFO)
    room = Room(); a = web.Application(); a.router.add_get("/karly", room.talk); srv = web.AppRunner(a); await srv.setup(); site = web.TCPSite(srv, "127.0.0.1", 0); await site.start(); W = site._server.sockets[0].getsockname()[1]
    files = []
    for i, s in enumerate((60, 60, 4, 60, 60)):
        f = os.path.join(H, f"{i}.wav"); subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f={300 + 100 * i}:d={s}", "-ar", "48000", f], check=True); files.append((f, s))
    core = Core(asyncio.get_running_loop()); st = core.settings; p = core.player
    st.update({"gate_url": f"ws://127.0.0.1:{W}/karly", "lyrics": False, "skip_sponsors": False, "related": False, "fade_s": 0, "upload_local": False, "fallback_search": False, "hear_while_sharing": True, "presence": False, "hear_delay_ms": 0})
    core.vault.set("t" * 40) if hasattr(core.vault, "set") else Path(H, "tok").write_text("t" * 40); core.rooms.on = True if not isinstance(getattr(type(core.rooms), "on", None), property) else None
    core.guilds = [{"id": "1", "name": "방"}]; core._tick = asyncio.create_task(core._ticker()); ends = []; end = p.on_end; p.on_end = lambda t: (ends.append(t.title), end(t))
    begun = []; b0 = core.plays.begin; core.plays.begin = lambda t, *a: (begun.append(t.title), b0(t, *a))[1]
    T = [Track(f"{i}", src=f, kind="file", duration_ms=s * 1000, title=f"곡{i}") if False else Track(title=f"곡{i}", src=f, kind="file", duration_ms=s * 1000) for i, (f, s) in enumerate(files)]
    async def until(f, t=8):
        e = time.monotonic() + t
        while time.monotonic() < e and not f(): await asyncio.sleep(.02)
        return bool(f())
    def gap():
        """내 PC의 자리 - 통화방의 자리."""
        return round(p.position_ms - room.pos)
    def ear():
        """귀에 들리는 자리로 견줌: 내 PC - 통화방(방금 내보낸 조각의 가운데)."""
        v = core.along.voice; return v.line.at(v.heard_ms) - (room.pos - 10 + (time.monotonic() - room.at) * 1000 - 0)
    async def ears():
        """어긋남의 가운데 값."""
        got = []
        for _ in range(25): got.append(ear()); await asyncio.sleep(.04)
        return round(sorted(got)[12])
    async def heard(name, want, far):
        """시작하자마자 귀에 맞는지. 느린 시험 맥에서는 첫 소리가 늦을 수 있어서, 앱이 저절로 맞춘 뒤도 봄."""
        g = first = await ears(); end = time.monotonic() + 9
        while SLOW and abs(g - want) >= far and time.monotonic() < end: await asyncio.sleep(.5); g = await ears()
        check(f"{name} ({first}ms{'' if g == first else f', 맞춘 뒤 {g}ms'})", abs(g - want) < far, g)
    here = lambda i: room.moving and room.title == f"곡{i}" and p.playing and not p.paused and p.track is T[i] and core.along.voice.began
    async def same(name, i, far=500):
        ok = await until(lambda: here(i)); await asyncio.sleep(.5); g = gap()
        if SLOW and abs(g) >= far: await until(lambda: abs(gap()) < far, 8); g = gap()
        check(f"{name} ({g}ms)", ok and abs(g) < far and core.current is T[i], (ok, g, room.title, p.track and p.track.title, p.playing, core.together and core.together.get("message")))
    async def start(i=0, at=0):
        p.stop(); core.queue = list(T); core.index = i; await core.play_index(i, at); await until(lambda: p.position_ms > at + 200); r = await core.start_together("1"); assert r["ok"], r
    off = lambda: not p.playing

    if part in ("next", "log"):
        await start(0, 20_000); await same("공유를 시작한 곡", 0); check("듣던 자리부터", 20_000 < room.pos < 23_000, room.pos)
        await core.next(); await same("다음을 누르면 다음 곡도 내 PC에서 나옴", 1); await core.prev(); await same("이전", 0)
        await core.play_index(3); await same("대기열에서 고른 곡", 3); room.end("skipped"); await same("통화방에서 넘긴 곡", 4)
        await core.play_index(2); await same("짧은 곡", 2); await until(lambda: room.title == "곡3", 8); await same("저절로 끝나고 이어진 곡", 3)
        check("대기열을 앞서 넘기지 않음", room.starts == ["곡0", "곡1", "곡0", "곡3", "곡4", "곡2", "곡3"], room.starts); check("들은 것으로 한 번씩만 셈", begun[1:] == room.starts, begun)
        await core.stop_together(); await until(lambda: p.playing and p.track is T[3]); check("끝내면 듣던 자리부터 혼자 듣기", core.together is None and p.playing and p.track is T[3] and p.position_ms > 300, (p.playing, p.position_ms))
    elif part == "move":
        await start(0); await same("시작", 0); await core.seek(40_000); await same("자리를 옮김", 0); check("옮긴 자리", 40_000 <= room.pos < 43_000, room.pos)
        await core.toggle(); await asyncio.sleep(.6); a1 = p.position_ms; await asyncio.sleep(.5); check("멈춤", p.paused and p.position_ms == a1 and not room.moving, (p.paused, p.position_ms, a1))
        await core.toggle(); await same("다시 틂", 0); check("멈췄던 자리에서", abs(p.position_ms - a1) < 1500, (p.position_ms, a1))
        await room.say({"type": "control", "action": "pause"}); check("통화방에서 멈춰도 같이", await until(lambda: p.paused, 2)); await core.seek(10_000); await asyncio.sleep(.5); check("멈춘 채 옮기면 아직 조용함", p.paused or p.voice.holding, p.state())
        await room.say({"type": "control", "action": "resume"}); await asyncio.sleep(.1); await same("옮긴 자리에서 다시", 0); check("10초쯤", 10_000 <= room.pos < 14_000, room.pos)
        core.set_speed(1.5); await asyncio.sleep(.3); await same("배속", 0); check("내 PC도 같은 배속", p.speed == 1.5 and core.along.on); core.set_speed(1.0); await asyncio.sleep(.3); await same("보통으로", 0)
        room.takes = True; await core.next(); await until(lambda: core.together["run"].phase == "queued", 3); check("줄을 서는 동안은 조용함", off() or p.voice.holding, p.state()); await same("차례가 오면 같이", 1)
    elif part == "switch":
        st.update({"hear_while_sharing": False}); await start(0); await until(lambda: room.moving); await asyncio.sleep(.5); check("꺼 두면 통화방에서만", off())
        await core.next(); await until(lambda: room.moving and room.title == "곡1"); check("다음 곡도 통화방에서만", off()); await core.save_settings({"hear_while_sharing": True}); await same("공유하는 중에 켬", 1)
        await core.save_settings({"hear_while_sharing": False}); check("공유하는 중에 끔", off() and room.moving); await core.save_settings({"hear_while_sharing": True}); await same("다시 켬", 1)
        await core.next(); await until(lambda: room.title == "곡2"); await same("켠 뒤의 다음 곡", 2); st.update({"resume_after_share": False}); await core.stop_together(); await asyncio.sleep(.3); check("이어 듣기를 꺼 두면 끝낼 때 조용함", off() and core.together is None)
    elif part == "cut":
        await start(0); await same("시작", 0); await room.ws.close(); await until(lambda: core.together["run"].phase == "error", 5); await asyncio.sleep(.4); check("끊기면 내 PC도 조용함(칼리가 이어 틀 수 없는 곡)", off(), p.state()); check("다음 곡으로 저절로 안 넘어감", core.current is T[0])
        await core.resend(); await same("다시 송출하기", 0)
        run = core.together["run"]; run.fallback = "https://youtu.be/x"; await room.say({"type": "now", "by": "karly", "resume_ms": room.pos, "reason": "timeout"}); await asyncio.sleep(1.2); check("칼리가 이어받아도 내 PC 소리는 이어짐", p.playing and not p.paused and p.track is T[0], p.state())
        await core.next(); await same("그다음 곡", 1); p.voice.proc.kill(); core.along.broke(); await asyncio.sleep(.2); await same("내 PC의 소리만 끊기면 다시 이음", 1)
        bad = Track(title="없는 곡", src=os.path.join(H, "none.wav"), kind="file", duration_ms=9000); core.queue = [T[0], bad, T[1]]; core.index = 0; await core.play_index(0); await same("앞 곡", 0); await core.next(); await asyncio.sleep(1.5); check("못 여는 곡이면 내 PC도 조용함", off(), p.state()); await core.next(); await same("그다음은 다시 나옴", 1)
    elif part == "far":
        await start(0); await same("시작", 0); v = core.along.voice; v.frames += v.rate * 5; check("일부러 5초 어긋나게", gap() > 4000, gap()); await until(lambda: abs(gap()) < 400 and core.along.voice is not v, 9); await same("저절로 다시 맞춤", 0)
        r = core.together["run"]; await core.handoff(); r.fallback = "x"; await core.stop_together(); await asyncio.sleep(.3)
    elif part == "sync":
        await start(0); await same("시작", 0); await heard("시작부터 귀에 맞음", 0, 60)
        await core.next(); await same("다음 곡", 1); await heard("다음 곡도 맞음", 0, 60); v = core.along.voice
        for far in (100, 600, -500):
            v.frames += int(v.rate * far / 1000); g = await ears(); check(f"일부러 {far}ms 어긋나게", abs(g - far) < 90, g)
            await asyncio.sleep(6 + abs(far) / 10 * (abs(far) < 150)); g = await ears(); check(f"저절로 맞음 ({g}ms)", abs(g) < 45 and core.along.voice is v, (g, core.along.off_ms))
        r = await core.save_settings({"hear_delay_ms": 400}); await asyncio.sleep(.9); g = await ears(); check(f"막대를 옮기면 바로 그만큼 늦음 ({g}ms)", r["ok"] and abs(g + 400) < 60 and core.along.voice is v, (r, g)); await asyncio.sleep(4); g = await ears(); check(f"그대로 이어짐 ({g}ms)", abs(g + 400) < 45, g)
        await core.save_settings({"hear_delay_ms": 0}); await asyncio.sleep(.6); g = await ears(); check(f"되돌리면 다시 맞음 ({g}ms)", abs(g) < 60, g)
        for bad in (-1, 1501, "9", True, None): check(f"못 쓰는 값은 거절: {bad}", not (await core.save_settings({"hear_delay_ms": bad}))["ok"] and st.get("hear_delay_ms") == 0)
        await core.save_settings({"hear_delay_ms": 300}); await core.next(); await core.next(); await same("늦춘 채 다음 곡", 3); await heard("다음 곡도 그만큼 늦음", -300, 60)
        core.set_speed(1.5); await asyncio.sleep(.3); await same("배속", 3, 700); check("배속에서도 이어짐", core.along.on)
        core.set_speed(1.0); await core.save_settings({"hear_delay_ms": 0}); await same("보통으로", 3); room.slow = .3; await asyncio.sleep(5); await heard("길이 멀어도 맞음", 0, 170)
    core._tick.cancel(); p.stop(); await srv.cleanup(); print(f"{part} 끝"); os._exit(0)


if len(sys.argv) > 1: asyncio.run(main(sys.argv[1]))
else:
    ps = [(x, subprocess.Popen([sys.executable, __file__, x], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")) for x in ("next", "move", "switch", "cut", "far", "sync")]; bad = 0
    for x, q in ps: out = q.communicate(timeout=120)[0]; print(f"== {x}\n{out}", end=""); bad += q.returncode != 0
    sys.exit(bad)
