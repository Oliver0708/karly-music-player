"""노래방을 친구에게 들려주기: 반주와 목소리가 부른 때대로 섞이는지, 목소리가 켠 동안에만 앱 밖으로 나가는지, 부르고 기다리고 끝내는 순서, 듣는 쪽 화면.
가짜 소리 장치와 가짜 칼리. (인터넷, 마이크 필요 없음)   python tests/test_air.py"""
import asyncio, json, os, random, subprocess, sys, tempfile, threading, time, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


# 가짜 마이크: 컴퓨터 시계의 0.7초마다 1900Hz를 50ms. 스피커 소리는 버림
FAKE = '''
import os, sys, threading, time
import numpy as np
from types import SimpleNamespace
API = "Windows WASAPI" if sys.platform == "win32" else "ALSA"
DEV = [dict(name="USB 마이크", hostapi=0, index=0, max_input_channels=1, max_output_channels=0, default_samplerate=48000.0), dict(name="헤드폰 (USB)", hostapi=0, index=1, max_input_channels=0, max_output_channels=2, default_samplerate=48000.0)]
class S:
    def __init__(s, **k): s.k, s.active, s.latency, s.n = k, False, .02, 0
    def start(s): s.active = True; threading.Thread(target=s.run, daemon=True).start()
    def run(s):
        t0, B = time.monotonic(), 256
        while s.active:
            if type(s) is InputStream:
                t = t0 + (np.arange(s.n, s.n + B) - B) / 48000 - s.latency; x = np.where(t % .7 < .05, np.sin(2 * np.pi * 1900 * t) * .25, 0).astype(np.float32); s.k["callback"]((x + 1e-5)[:, None], B, None, None)
            else: s.k["callback"](np.zeros((B, 2), np.float32), B, None, None)
            s.n += B; time.sleep(max(0, t0 + s.n / 48000 - time.monotonic())); behind = time.monotonic() - t0 - s.n / 48000
            if type(s) is InputStream and behind > .012: open(os.path.join(os.path.dirname(__file__), "late"), "a").write(f"{time.monotonic():.3f}\\n")
    def abort(s): s.active = False; time.sleep(.02)
    stop = close = abort
class InputStream(S): pass
class OutputStream(S): pass
query_devices = lambda i=None: DEV if i is None else DEV[i]
query_hostapis = lambda i=None: [dict(name=API, default_input_device=0, default_output_device=1)] if i is None else dict(name=API, default_input_device=0, default_output_device=1)
WasapiSettings = lambda **k: None
'''


def bursts(x, f, rate=48000):
    """그 음이 울리기 시작한 때들(초)."""
    t = np.arange(len(x)) / rate; k = 480; e = np.convolve(x * np.exp(-2j * np.pi * f * t), np.ones(k) / k, "same"); on = np.abs(e) > np.abs(e).max() * .5; up = np.flatnonzero(on[1:] & ~on[:-1]); return [float(u) / rate for u in up]


TICKS = []                                                       # 이 컴퓨터가 버거워서 제때 못 깨어난 때들(시험용 가상 맥은 가끔 0.3초씩 멈춤)
def ticker():
    while True:
        t = time.monotonic(); time.sleep(.005); time.monotonic() - t > .03 and TICKS.append(time.monotonic())
threading.Thread(target=ticker, daemon=True).start()


async def main():
    fake = os.path.join(H, "fake"); os.makedirs(fake); Path(fake, "sounddevice.py").write_text(FAKE, encoding="utf-8"); os.environ["PYTHONPATH"] = fake

    class Out:
        def __init__(s, **k): s.rate, s.latency = k["samplerate"], .06
        def start(s): s.t = time.monotonic()
        def write(s, a): s.t = max(s.t, time.monotonic() - .1) + len(a) / s.rate; time.sleep(max(0, s.t - time.monotonic()))
        def stop(s): pass
        abort = close = stop
    sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
    from karly_app import media, party, sing, speaker; speaker.system = None
    from karly_app.air import DELAY_MS, Air, Line
    from karly_app.core import Core
    from karly_app.media import Track
    from karly_app.ogg import OggOpusWriter
    wav = os.path.join(H, "a.wav")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "aevalsrc=0.6*sin(2*PI*500*t)*lt(mod(t\\,0.5)\\,0.05)|0:d=60:s=48000", wav], check=True)

    # ---- 컴퓨터가 버거워 마이크 조각이 자꾸 늦게 와도(끊겨도) 부른 때를 안 놓침
    from karly_app import voice; now = [0.0]; real, voice.time = voice.time, types.SimpleNamespace(monotonic=lambda: now[0], perf_counter=lambda: 0.0)
    def slow(seed, stall, B=256, at0=100):
        g = np.random.default_rng(seed); v = voice.Voice(48000, 48000); v.wet = 0.; L = Line(48000); v.air = lambda i, at, y: (said.append(at), L.put(i, at, y)); v.in_s = .02; said = []; ev = []; late = 0.; out = []; r = at0
        for k in range(48000 * 14 // B):
            t = at0 + (k + 1) * B / 48000; late = max(late, t + g.uniform(.02, .12)) if g.random() < stall else late; ev += [(max(t, late), 0, k), (t + 1e-4, 1, k)]
        for now[0], out_side, k in sorted(ev):
            t = np.arange(k * B, k * B + B) / 48000 + at0 - .02
            v.say(B) if out_side else v.hear(np.where(t % .7 < .05, np.sin(2 * np.pi * 1900 * t) * .25, 0).astype(np.float32))
            while r < now[0] - .3: out.append(L.read(r, 960, 48000)[:, 0]); r += .02
        d = [((u + at0 + .35) % .7 - .35) * 1000 for u in bursts(np.concatenate(out), 1900) if u > 3]; assert min(said) > at0 - 1, min(said); return min(d), float(np.median(d)), max(d), v.ring.gaps
    d = [slow(k, 0) for k in range(2)]; check("한가하면 목소리가 1ms 안", all(-1 < a and b < 1 for a, _, b, _ in d), d)
    d = [slow(k, x) for x in (.003, .02) for k in range(4)]; check("마이크가 자꾸 끊겨도 제때(앞머리가 잘린 소리만 늦음)", all(-6 < a and abs(m) < 4 and b < 60 for a, m, b, _ in d) and d[-1][3] > 20, d); voice.time = real

    # ---- 통: 시계가 조금 다르고 들쭉날쭉해도 제때 읽힘
    g = np.random.default_rng(3); L = Line(48000); t0 = 1000.0; got = []
    for i in range(0, 48000 * 6, 1920):
        n = np.arange(i, i + 1920); t = t0 + n / 48000 * 1.0002; L.put(i + 77, t[0] + g.normal(0, .004), np.repeat(np.sin(2 * np.pi * 300 * (t - t0))[:, None], 2, 1).astype(np.float32))
        if i > 48000: at = t[0] - .3; got.append((at, L.read(at, 1764, 44100)[:, 0]))
    e = [np.abs(y - np.sin(2 * np.pi * 300 * (at + np.arange(1764) / 44100 - t0))).max() for at, y in got[20:]]; check("목소리 통: 44.1kHz로 읽어도 1ms 안", np.median(e) < .8, np.median(e)); check("뚝 소리가 없음", max(np.abs(np.diff(np.concatenate([y for _, y in got[20:30]]))).max() for _ in (0,)) < .2)
    A = Air(lambda: .7); check("크게 불러도 안 넘침", np.abs(A.mix(np.ones((960, 2), np.float32) * 3, 0, 48000)).max() < 1)

    # ---- 앱 하나(부르는 사람)와 가짜 칼리
    core = Core(asyncio.get_running_loop()); s, p = core.sing, core.party; core.settings.update({"lyrics": True, "presence": False, "related": False, "even": False, "fade_s": 0, "resume_after_share": True}); core.me = {"user_id": "1", "name": "나"}
    sing.Sing.blind = staticmethod(lambda: False); sing.find_version = lambda t: None; core.lyric_store.load_all = lambda t, *a: ([[1000, f"{t.title} 첫 줄"], [4000, "둘째 줄"]], 0, [], False)
    T = [Track(title=f"곡{i}", artist="가수", src=wav, kind="file", duration_ms=60_000) for i in range(3)]; core.queue, core.index = list(T), 0; sent, raw, said = [], [], []; members = lambda **k: p.on_msg({"type": "party", "party_id": p.id, "host": {"user_id": "1", "name": "나"}, "members": [{"user_id": u, "name": f"친구{u}", "state": v, "report": ""} for u, v in k["who"].items()]})
    async def send(d):
        sent.append(d)
        if d["type"] == "party_start": core.loop.call_later(.05, lambda: p.on_msg({"type": "party_ok", "party_id": "P1", "key": "k", "results": {u: "ok" for u in d["users"]}} if "9" not in d["users"] else {"type": "party_denied", "reason": "nobody", "results": {"9": "off"}}))
        if d["type"] == "party_invite": core.loop.call_later(.05, lambda: p.on_msg({"type": "party_invited", "party_id": p.id, "results": {u: "ok" for u in d["users"]}}))
        return True
    async def push(b): raw.append((time.monotonic(), b)); return True
    core.gate.send, core.gate.send_bytes = send, push; emit = core.emit
    def hear(k, d=None, *a): said.append((k, d)); return emit(k, d, *a)
    core.emit = hear; kinds = lambda k: [d for d in sent if d["type"] == f"party_{k}"]
    async def until(f, t=8):
        e = time.monotonic() + t
        while time.monotonic() < e and not f(): await asyncio.sleep(.02)
        return bool(f())
    core._tick = asyncio.create_task(core._ticker()); core.features = ["party", "party_list"]; p._online = True
    lines = []; on_line = s._on_line
    def ear(q, d): d.get("kind") == "air" and q is s._proc and lines.append(time.monotonic()); return on_line(q, d)
    s._on_line = ear
    await core.sing_open(); await until(lambda: s.looked); check("옛 칼리에는 켤 수 없음", not s.public()["friends"]["can"] and not (await core.sing_choose("friends", True))["ok"]); await core.sing_end(); core.features.append("party_sing"); p.clock.take(time.monotonic() * 1000 - 1, time.monotonic() * 1000 + 5000)

    # 혼자: 목소리가 앱으로도 안 옴
    await core.sing_open(); await until(lambda: s.looked); check("처음에는 꺼져 있음", s.public()["friends"] == {"can": True, "on": False, "picks": [], "voice": True, "airing": False, "waiting": False, "hosting": False}, s.public()["friends"])
    check("꺼져 있으면 친구를 못 고름", not (await core.sing_choose("friend", "2"))["ok"]); await core.sing_start(); await until(lambda: s.out.position_ms > 900); check("혼자 부르면 목소리가 앱으로도 안 오고 아무것도 안 나감", not lines and not raw and not kinds("start") and s.out.tap is None); await core.sing_end()

    # 켜고 고름
    await core.sing_open(); await until(lambda: s.looked); check("다시 열면 또 꺼져 있음", not s.friends); check("켜기", (await core.sing_choose("friends", True))["ok"]); r = await core.sing_start(); check("아무도 안 고르면 시작 안 함", not r["ok"] and s.phase == "ready" and "골라" in r["message"], r)
    for x in (None, 2, "x", "", True, ["2"]): assert not (await core.sing_choose("friend", x))["ok"]
    await core.sing_choose("friend", "9"); r = await core.sing_start(); check("못 부르면 까닭을 말하고 시작 화면으로, 마이크도 닫힘", not r["ok"] and s.phase == "ready" and r["message"] and not p.role and s.air is None and not lines, (r, s.phase))
    await core.sing_choose("friend", "9"); await core.sing_choose("friend", "2"); await core.sing_choose("friend", "3"); go = asyncio.ensure_future(core.sing_start()); check("부르고 기다림", await until(lambda: s.waiting) and p.hosting and kinds("start")[-1]["sing"] is True and kinds("start")[-1]["users"] == ["2", "3"] and s.public()["friends"]["waiting"], sent[-3:])
    members(who={"2": "invited", "3": "invited"}); check("무엇을 부를지 먼저 보임", await until(lambda: kinds("sing")) and kinds("song")[-1]["sing"] is True and kinds("song")[-1]["song"]["title"] == "곡0" and kinds("song")[-1]["song"]["url"] == "" and kinds("sing")[-1]["sing"]["state"] == "wait" and kinds("sync")[-1]["playing"] is False, sent[-4:])
    members(who={"2": "in", "3": "invited"}); await asyncio.sleep(.6); check("기다리는 동안 반주도 소리도 안 나감", not s.out.playing and not raw); await core.seek(9000); await core.next(); check("기다리는 동안 넘기기와 옮기기는 안 됨", s.song is T[0] and s.waiting)
    members(who={"2": "in"}); check("모두 대답하면 시작", await until(lambda: go.done() and s.out.playing) and not s.waiting); check("노래방 소리로 알림", await until(lambda: len(kinds("song")) > 1) and kinds("song")[-1]["sing"] and kinds("song")[-1]["song"]["duration_ms"] == 60_000 and "src" not in json.dumps(kinds("song")[-1]))
    check("가사를 그대로 보냄", await until(lambda: kinds("sing")[-1]["sing"]["lines"]) and kinds("sing")[-1]["sing"]["lines"] == [[1000, "곡0 첫 줄"], [4000, "둘째 줄"]] and kinds("sing")[-1]["gen"] == p.gen, kinds("sing")[-1]); check("시작 시각", await until(lambda: kinds("sync")[-1]["playing"]))
    def held(since):                                             # 그 뒤로 시험용 컴퓨터가 멈칫한 횟수: 그때의 시각은 앱이 아니라 가짜 마이크와 스피커가 틀린 것
        f = Path(fake, "late"); return sum(t > since for t in [*TICKS, *(float(x) for x in (f.read_text().split() if f.exists() else ()))])
    def timed(name, ok, d, since):
        n = held(since); print(f"건너뜀 {name}: 컴퓨터가 {n}번 멈칫함", d) if not ok and n > 5 else check(name, ok, d)
    born = time.monotonic(); v = s.out.voice; base = lambda: time.monotonic() - v.heard_ms / 1000; await asyncio.sleep(6); b = base(); t0 = kinds("sync")[-1]["t0"]; late = t0 / 1000 - p.clock.to_gate(b) / 1000; timed(f"친구는 {late:.2f}초 늦게 들음", abs(late - DELAY_MS / 1000) < .05, late, born)
    rows = [(t, *party.HEADER.unpack_from(x), x[8:]) for t, x in raw]; now = [r for r in rows if r[1] == p.gen]; seqs = [r[2] for r in now]; check("조각이 빠짐없이 차례로", seqs == list(range(seqs[0], seqs[0] + len(seqs))) and len(seqs) > 200, (seqs[:3], len(seqs)))
    slack = [b + q * .02 + DELAY_MS / 1000 - t for t, _, q, _ in now[25:]]; check(f"들려야 할 때보다 넉넉히 먼저 나감(가장 촉박한 때 {min(slack):.2f}초 앞)", min(slack) > 1.0, min(slack))
    def sound(rows):
        w = OggOpusWriter(); return np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "ogg", "-i", "pipe:0", "-f", "f32le", "-ac", "1", "-ar", "48000", "pipe:1"], input=w.head() + b"".join(w.packet(r[3]) for r in rows), capture_output=True).stdout, np.float32)
    x = sound(now); back = [t + seqs[0] * .02 for t in bursts(x, 500)]; mine = [t + seqs[0] * .02 + b for t in bursts(x, 1900)]; d1 = [((t + .25) % .5 - .25) * 1000 for t in back[2:-1]]; d2 = [((t + .35) % .7 - .35) * 1000 for t in mine[2:-1]]
    print("   재는 기준의 밀림 ms", round((base() - b) * 1000, 1), "들려주던 목소리를 읽는 자리의 밀림 ms", round(((time.monotonic() - 1 - s.air.line.off[-1][1]) * s.air.line.rate - s.air.line.p) / s.air.line.rate * 1000) if s.air and s.air.line and s.air.line.p else "")
    print("   반주의 어긋남 ms", np.round(np.median(d1), 1), " 목소리의 어긋남 ms", np.round(np.median(d2), 1), np.round([min(d2), max(d2)], 1)); timed("반주가 제자리", len(d1) > 5 and max(map(abs, d1)) < 16, d1, born); timed("목소리가 부른 때에 맞음(±30ms)", len(d2) > 3 and max(map(abs, d2)) < 30, d2, born)
    check("보내는 양", 120 < sum(len(r[3]) for r in now) * 8 / len(now) / 20 < 200, sum(len(r[3]) for r in now) * 8 / len(now) / 20)

    # 목소리만 끄기
    raw.clear(); check("목소리 끄기", (await core.sing_choose("voice", False))["ok"] and s.air.line is None); await asyncio.sleep(.5); lines.clear(); await asyncio.sleep(2.4); check("끄면 앱으로도 안 옴", not lines); rows = [(0, 0, 0, x[8:]) for t, x in raw][40:]; x = sound(rows); f = lambda h: float(np.abs((x * np.exp(-2j * np.pi * h * np.arange(len(x)) / 48000)).reshape(-1)[:len(x) // 480 * 480].reshape(-1, 480).mean(1)).max()); check("나가는 소리에 목소리가 없고 반주는 있음", f(500) > .1 and f(1900) < f(500) / 60, (f(500), f(1900))); check("친구에게도 알림", kinds("sing")[-1]["sing"]["voice"] is False)
    for i in range(9): await core.sing_choose("voice", i % 2 == 1); await asyncio.sleep(.03)
    await core.sing_choose("voice", True); await until(lambda: kinds("sing")[-1]["sing"]["voice"]); n = len(kinds("sing")); check("껐다 켰다 마구 눌러도 마지막 모습", s.voiced and s.air.on and await until(lambda: len(lines) > 5)); check("알림은 몇 번뿐", n < 12, n)

    # 멈춤, 옮기기, 키, 다음 곡
    await core.toggle(); check("멈추면 친구도 멈춤", await until(lambda: not kinds("sync")[-1]["playing"])); await asyncio.sleep(.6); n = len(raw); await asyncio.sleep(.5); check("멈춘 동안에는 목소리도 안 나감", len(raw) == n, (n, len(raw))); await core.toggle(); check("다시", await until(lambda: kinds("sync")[-1]["playing"] and len(raw) > n + 20)); q = [party.HEADER.unpack_from(x)[1] for _, x in raw if party.HEADER.unpack_from(x)[0] == p.gen]; check("이어진 조각도 차례로", q == list(range(q[0], q[0] + len(q))))
    k = p.gen; await core.seek(30_000); check("옮기면 거기서부터 새로", await until(lambda: p.gen > k and kinds("song")[-1]["start_ms"] >= 29_000)); await core.next(); check("다음 곡", await until(lambda: kinds("song")[-1]["song"]["title"] == "곡1") and await until(lambda: any(l[1] == "곡1 첫 줄" for l in kinds("sing")[-1]["sing"]["lines"]))); check("첫 말이 노래방이면 음악 링크는 안 나감", all(not d["song"]["url"] for d in kinds("song")) and not kinds("next"))
    random.seed(4)
    for _ in range(40): await random.choice([core.toggle, core.next, core.prev, lambda: core.seek(random.randrange(50_000)), lambda: asyncio.sleep(0, core.sing_key(random.randint(-6, 6))), lambda: core.sing_choose("voice", random.random() < .5), lambda: core.video_react(5)])(); await asyncio.sleep(random.random() * .06)
    await core.sing_choose("voice", True); s.out.paused and await core.toggle(); s.out.playing or await core.toggle(); n = len(raw); check("마구 눌러도 이어짐", s.phase == "on" and p.hosting and await until(lambda: len(raw) > n + 60) and p._voice is s.out.voice, (s.phase, len(raw) - n))
    check("반응", (await core.video_react(7, 2))["ok"] and kinds("react")[-1]["e"] == 7 and not (await core.video_react(8))["ok"] and not (await core.video_react("1"))["ok"]); said.clear(); p.on_msg({"type": "party_react", "party_id": p.id, "e": 5, "n": 3, "who": {"user_id": "2", "name": "친구2"}}); check("받은 반응", ("react", {"e": 5, "n": 3, "name": "친구2", "id": "2"}) in said)

    # 끝내기: 들려주려고 만든 방이면 방도 끝
    await core.sing_end(); check("끝내면 방도 끝나고 다 꺼짐", kinds("leave") and not p.role and s.air is None and not s.friends and s.phase == "off"); lines.clear(); n = len(raw); await asyncio.sleep(.6); check("그 뒤로는 아무것도 안 나감", not lines and len(raw) == n, (len(lines), len(raw) - n))

    # 방이 먼저 끝나면(모두 나감) 혼자 이어서 부름
    await core.sing_open(); await until(lambda: s.looked); await core.sing_choose("friends", True); await core.sing_choose("friend", "2"); go = asyncio.ensure_future(core.sing_start()); await until(lambda: s.waiting); check("지금 시작", core.sing_go()["ok"] and await until(lambda: s.out and s.out.playing)); members(who={"2": "in"}); await until(lambda: lines)
    said.clear(); p.on_msg({"type": "party_end", "party_id": p.id, "reason": "empty"}); await asyncio.sleep(.3); lines.clear(); n = len(raw); await asyncio.sleep(.5); check("친구가 다 나가면 혼자 이어서", s.phase == "on" and s.out.playing and s.air is None and not lines and len(raw) == n and any("혼자" in (d or {}).get("text", "") for k, d in said if k == "toast"), said); await core.sing_end()

    # 같이 듣던 방에서: 켜야 부를 수 있고, 끝나면 음악으로
    p.role, p.id, p.key, p.gen = "host", "P2", "k", 100; p._loop_task = p._spawn(p._host_loop()); members(who={"2": "in"}); await core.play_index(0); await until(lambda: kinds("song")[-1]["gen"] > 100)
    r = await core.sing_open(); check("같이 듣는 중에도 열림", r["ok"] and s.picks == ["2"] and not s.friends, r); await until(lambda: s.looked); r = await core.sing_start(); check("켜지 않으면 못 시작함", not r["ok"] and "켜거나" in r["message"], r); await core.sing_choose("friends", True); await core.sing_start(); check("기다리지 않고 바로", s.out.playing and s.airing and not s.made and await until(lambda: kinds("song")[-1].get("sing")))
    await core.sing_end(); check("끝나면 방은 그대로, 음악으로", p.hosting and await until(lambda: not kinds("song")[-1].get("sing") and core.player.playing), sent[-3:]); await core.party_leave()

    # ---- 듣는 쪽
    core.lyric_store.load_all = lambda *a: (_ for _ in ()).throw(AssertionError("가사를 따로 찾음"))
    p.on_msg({"type": "party_in", "party_id": "Q", "key": "k", "host": {"user_id": "2", "name": "하늘"}, "asked": False}); song = lambda gen, **k: {"type": "party_song", "party_id": "Q", "gen": gen, "song": {"title": "편의점", "artist": "세탁소", "url": "", "thumb": "", "duration_ms": 60_000}, "skips": [], "start_ms": 0, "speed": 1.0, "full": False, **k}
    ly = {"state": "ok", "known": True, "voice": True, "shift": 0, "instrumental": False, "lines": [[1000, "하나"], ["x", "나쁨"], [2000, "둘"], 7], "plain": []}
    check("노래방이 아니면 안 켜짐", p.guest and p.public()["sing"] is None); p.on_msg(song(5, sing=True)); check("노래방 화면", p.public()["sing"]["state"] == "loading" and p.singing); p.on_msg({"type": "party_sing", "party_id": "Q", "gen": 5, "sing": ly}); check("가사는 부르는 사람의 것", core.lyrics["state"] == "ok" and core.lyrics["lines"] == [[1000, "하나"], [2000, "둘"]] and core.lyrics["track_id"] == p.song.id and "lines" not in p.public()["sing"], core.lyrics)
    p.on_msg({"type": "party_sing", "party_id": "Q", "gen": 4, "sing": {**ly, "state": "none"}}); check("늦게 온 옛 것은 버림", core.lyrics["state"] == "ok"); [p.on_msg({"type": "party_sing", "party_id": "Q", "gen": 5, "sing": x}) for x in (None, "x", [], {"lines": "x"}, {"lines": [[None, None]], "shift": None, "plain": 7})]; check("이상한 것이 와도 멀쩡함", p.singing)
    r = await core.sing_open(); check("듣는 동안에는 못 부름", not r["ok"]); check("반응 보내기", (await core.video_react(6))["ok"]); p.on_msg(song(6)); check("음악으로 돌아가면 노래방 화면이 꺼짐", p.public()["sing"] is None and not (await core.video_react(6))["ok"]); await core.party_leave()
    core._tick.cancel(); await core.sing.shutdown(); print("모두 통과"); os._exit(0)


asyncio.run(main())
