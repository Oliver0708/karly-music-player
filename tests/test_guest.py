"""고른 사람과 같이 듣기의 받는 쪽: 소리가 안 나는 까닭을 늘 말하는지(party.wait), 멈췄다 다시 틀면 정말 돌아오는지, 다음 곡이 보이는지.
만든 쪽은 다음 곡을 언제 알리는지. 가짜 스피커, 칼리는 없음. (인터넷 필요 없음)   python tests/test_guest.py"""
import asyncio, os, subprocess, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")


class Out:
    def __init__(s, **k): s.rate, s.latency = k["samplerate"], .02
    def start(s): s.t = time.monotonic()
    def write(s, a):
        s.t = max(s.t, time.monotonic() - .1) + len(a) / s.rate
        while (left := s.t - time.monotonic()) > 0: time.sleep(min(left, .004))      # 조금씩 잠: test_along과 같음
    def stop(s): pass
    abort = close = stop


sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
from aiohttp import web
from karly_app import media, party, speaker; speaker.system = None
from karly_app.core import Core
from karly_app.media import Track


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


async def main():
    wav = []
    for i, s in enumerate((30, 30, 4)):
        wav.append(os.path.join(H, f"{i}.wav")); subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f={300 + 100 * i}:d={s}", "-ar", "48000", wav[-1]], check=True)
    a = web.Application(); a.router.add_static("/", H); srv = web.AppRunner(a); await srv.setup(); site = web.TCPSite(srv, "127.0.0.1", 0); await site.start(); W = site._server.sockets[0].getsockname()[1]
    U = [f"https://www.youtube.com/watch?v=v000000000{i}" for i in range(3)]; asked, broken = [], set()
    def ready(t):
        asked.append(t.page_url); time.sleep(.3)
        if t.page_url in broken: raise RuntimeError("막힘")
        t.src = f"http://127.0.0.1:{W}/{U.index(t.page_url)}.wav"
    media.get_ready = ready
    core = Core(asyncio.get_running_loop()); core.features = ["party"]; core.settings.update({"lyrics": False, "presence": False, "even": False}); p, sent, seen = core.party, [], []
    async def send(d): sent.append(d); return True
    core.gate.send = send; emit = core.emit
    def hear(kind, data=None, *a):
        if kind == "party" and (not seen or seen[-1] != data["wait"]): seen.append(data["wait"])
        return emit(kind, data, *a)
    core.emit = hear
    p.clock.take(time.monotonic() * 1000, time.monotonic() * 1000)
    song = lambda i, ms: {"title": f"곡{i}", "artist": "가수", "url": U[i], "duration_ms": ms, "thumb": ""}
    msg = lambda t, **d: p.on_msg({"type": t, "party_id": "P", **d})
    gate = lambda: p.clock.to_gate(time.monotonic())
    async def until(f, t=6):
        e = time.monotonic() + t
        while time.monotonic() < e and not f(): await asyncio.sleep(.02)
        return bool(f())
    def off():
        v = p.out.voice; return round(v.origin_ms + v.heard_ms - (time.monotonic() - p._base_local()) * 1000)

    msg("party_in", host={"user_id": "2", "name": "하늘"}); check("들어감", p.guest and p.wait == "" and p.public()["next"] is None)
    msg("party_song", gen=1, song=song(0, 30_000), start_ms=0, speed=1, skips=[]); check("여는 중이라고 말함", p.wait == "open" and core._player_state()["preparing"])
    t0 = gate() - 3000; msg("party_sync", gen=1, playing=True, t0=t0); check("소리가 나면 까닭이 없어짐", await until(lambda: not p.wait), p.wait); check("화면에도 알림", await until(lambda: seen[-1] == "", 1), seen); check("단추도 멈춤 모양으로", not core._player_state()["preparing"])

    p.toggle(); await asyncio.sleep(.05); check("나만 멈춤", p.wait == "me" == seen[-1] and p.out.voice is None and sent[-1]["state"] == "paused", (p.wait, seen)); await asyncio.sleep(.8)
    p.toggle(); check("다시 누르면 맞추는 중이라고 말함", p.wait == "join" == seen[-1] and core._player_state()["preparing"], (p.wait, seen)); check("소리가 돌아옴", await until(lambda: not p.wait) and await until(lambda: seen[-1] == "", 1), (p.wait, seen)); await asyncio.sleep(1); check(f"만든 사람과 같은 자리 ({off()}ms)", abs(off()) < 200, off())

    p.toggle(); msg("party_sync", gen=1, playing=False, out_ms=8000); check("나도 만든 사람도 멈춤: 내가 멈춘 것부터", p.wait == "me"); p.toggle(); check("다시 눌러도 만든 사람이 멈춰 있으면 그렇게 말함", p.wait == "host" == seen[-1] and not core._player_state()["preparing"])
    msg("party_sync", gen=1, playing=True, t0=gate() - 8000); check("만든 사람이 다시 틀면 나옴", await until(lambda: not p.wait), p.wait); msg("party_sync", gen=1, playing=False, out_ms=9000); check("듣는 중에 만든 사람이 멈춤", p.wait == "host" and p.out.paused); msg("party_sync", gen=1, playing=True, t0=gate() - 9000); check("이어짐", await until(lambda: not p.wait))

    check("아직 다음 곡을 모름", p.public()["next"] is None); msg("party_next", song=song(1, 30_000)); n = p.public()["next"]; check("다음 곡이 보임", n and n["title"] == "곡1", n); check("미리 찾아 둠", await until(lambda: U[1] in asked, 1))
    msg("party_next", song=song(0, 30_000)); check("지금 곡이 다시 오면 다음 곡이 없어진 것", p.public()["next"] is None and asked.count(U[0]) == 1, asked); msg("party_next", song=song(2, 4_000)); check("바뀐 다음 곡", p.public()["next"]["title"] == "곡2"); await until(lambda: U[2] in asked)
    p.toggle(); msg("party_song", gen=2, song=song(2, 4_000), start_ms=0, speed=1, skips=[]); check("새 곡이 오면 다음 칸은 빔", p.public()["next"] is None and p.public()["song"]["title"] == "곡2"); msg("party_sync", gen=2, playing=True, t0=gate()); await asyncio.sleep(1); check("곡이 바뀌어도 나만 멈춘 채", p.wait == "me" and p.out.voice is None and sent[-1]["state"] == "paused", (p.wait, sent[-1]))
    await asyncio.sleep(3.2); p.toggle(); check("그사이 곡이 다 나왔으면 다음 곡을 기다린다고 말함", p.wait == "over" == seen[-1], (p.wait, seen))

    broken.add(U[1]); p._warm.clear(); p.song = None; msg("party_song", gen=3, song=song(1, 30_000), start_ms=0, speed=1, skips=[]); msg("party_sync", gen=3, playing=True, t0=gate()); check("못 여는 곡", await until(lambda: p.wait == "cant") and p.note == party.CANT_OPEN, p.wait)
    broken.clear(); p.toggle(); p.toggle(); check("다시 누르면 한 번 더 엶", p.wait == "open", p.wait); check("이번에는 나옴", await until(lambda: not p.wait), p.wait)
    # 누가 들어오고 나갔는지
    party.BLINK_S = .3; M = lambda *r: msg("party", host={"user_id": "2", "name": "하늘", "state": "in"}, members=[{"user_id": u, "name": n, "state": st} for u, n, st in r]); lines = lambda: [m["text"] for m in core.rooms.data.get("party", {}).get("messages", ()) if m.get("line")]
    me, ga, na = ("1", "나", "in"), ("3", "다온", "in"), ("4", "나래", "in"); core.me = {"user_id": "1", "name": "나"}; M(me, ga); check("처음 명단에는 아무 말도 없음", lines() == [], lines()); M(me, ga, na); check("새로 온 사람만 한 줄", lines() == ["나래님이 들어왔어요"], lines())
    M(me, (*ga[:2], "away"), na); M(me, ga, na); M(me, na); await asyncio.sleep(.1); M(me, ga, na); await asyncio.sleep(.4); check("끊겼다 이어지거나 금방 돌아오면 아무 말도 없음", len(lines()) == 1, lines())
    M(me, na); await asyncio.sleep(.4); check("나간 사람", lines()[1:] == ["다온님이 나갔어요"], lines()); msg("party_in", host={"user_id": "2", "name": "하늘"}); M(me, ga); check("내가 끊겼다 돌아온 뒤의 첫 명단에도 아무 말 없음", len(lines()) == 2, lines())
    core.rooms.on = core.rooms.marks = True; sent.clear(); core.rooms.sync("party"); await asyncio.sleep(0); check("칼리에게는 그 줄을 안 물어봄", not [d for d in sent if d["type"] == "chat_sync"], sent); check("안 읽은 글이나 소리로 안 침", all("user_id" not in m and not m["mine"] for m in core.rooms.data["party"]["messages"]))
    p._finish("host_left"); check("끝나면 아무 말도 없음", p.wait == "" and p.public()["next"] is None and not core._player_state()["preparing"])

    p.role, p.id, p._inside = "host", "P", {}; M((*ga[:2], "invited")); check("초대만 한 사람은 아직", lines() == [], lines()); M(ga); check("만든 사람에게도 들어온 것이 보임", lines() == ["다온님이 들어왔어요"], lines()); M(); p._finish("me"); await asyncio.sleep(.4); check("방이 끝나면 나갔다는 말도 없음", "party" not in core.rooms.data)
    # 만든 쪽
    party.NEXT_S = .3; T = [Track(title=f"곡{i}", kind="web", page_url=u, duration_ms=9000) for i, u in enumerate(U)]; mine = Track(title="비밀 녹음", src=wav[0], kind="file", duration_ms=9000); p.role, p.id = "host", "P"; p._voice = types.SimpleNamespace(track=T[0]); sent.clear(); out = lambda: [d["song"]["title"] for d in sent if d["type"] == "party_next"]
    for t in (T[1], T[2], T[1]): p.tell_next(t); await asyncio.sleep(.1); p.tell_next(t)
    check("정리하는 동안에는 안 보냄", out() == [], out())
    for _ in range(5): await asyncio.sleep(.1); p.tell_next(T[1])
    check("그대로 있으면 한 번만", out() == ["곡1"], out())
    for _ in range(5): p.tell_next(mine); await asyncio.sleep(.1)
    check("내 PC 파일은 이름을 알리지 않고, 앞서 알린 것만 지움", out() == ["곡1", "곡0"], out())
    for _ in range(5): p.tell_next(None); await asyncio.sleep(.1)
    check("없어진 채면 더 안 보냄", len(out()) == 2, out())
    for _ in range(5): p.tell_next(T[1]); await asyncio.sleep(.1)
    check("다시 넣으면 다시 알림", out()[2:] == ["곡1"], out()); print("끝"); os._exit(0)


asyncio.run(main())
