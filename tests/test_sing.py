"""노래방: 목소리의 셈(울림, 늦음 재기, 삐 소리 막기), 노래방 버전 고르기, 부르기의 처음부터 끝까지(가짜 장치와 진짜로 뗀 프로그램),
끝내거나 공유를 시작하거나 앱이 죽으면 마이크가 닫히는지. (인터넷, 마이크 필요 없음)   python tests/test_sing.py [sound|pick|flow]"""
import asyncio, json, os, subprocess, sys, tempfile, threading, time, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


# ---- 가짜 소리 장치: 마이크에는 스피커에서 난 소리가 30ms 뒤에 들어옴(늦음을 잴 수 있게). 켜진 동안 mic.on 파일이 있음
FAKE = '''
import os, sys, threading, time, types
import numpy as np
AIR, MARK = np.zeros(48000 * 4, np.float32), os.environ.get("FAKE_MARK", "")
API = "Windows WASAPI" if sys.platform == "win32" else "ALSA"
DEV = [dict(name="USB 마이크", hostapi=0, index=0, max_input_channels=1, max_output_channels=0, default_samplerate=48000.0), dict(name="헤드폰 (USB)", hostapi=0, index=1, max_input_channels=0, max_output_channels=2, default_samplerate=48000.0), dict(name="AirPods Pro", hostapi=0, index=2, max_input_channels=1, max_output_channels=2, default_samplerate=48000.0)]
class S:
    def __init__(s, **k):
        if os.environ.get("FAKE_FAIL"): raise OSError("Unanticipated host error [PaErrorCode -9999]")
        s.k, s.on, s.latency = k, False, .005; s.n = 0
    active = property(lambda s: s.on and not (MARK and os.path.exists(MARK + ".pull")))
    def start(s):
        s.on = True; threading.Thread(target=s.run, daemon=True).start()
    def run(s):
        t0, B, inp = time.perf_counter(), 256, type(s) is InputStream
        if inp and MARK: open(MARK, "w").close()
        while s.on:
            at = np.arange(s.n, s.n + B) % len(AIR)
            if inp:
                x = AIR[(at - 1440) % len(AIR)].copy() * .5; AIR[(at - 1440) % len(AIR)] = 0; s.k["callback"]((x + 1e-5)[:, None], B, None, None)
            else:
                y = np.zeros((B, 2), np.float32); s.k["callback"](y, B, None, None); AIR[at] = y[:, 0]
            s.n += B; time.sleep(max(0, t0 + s.n / 48000 - time.perf_counter()))
        if inp and MARK and os.path.exists(MARK): os.remove(MARK)
    def abort(s): s.on = False; time.sleep(.02)
    stop = close = abort
class InputStream(S): pass
class OutputStream(S): pass
sd = types.SimpleNamespace(InputStream=InputStream, OutputStream=OutputStream, query_devices=lambda i=None: DEV if i is None else DEV[i], query_hostapis=lambda i=None: [dict(name=API, default_input_device=0, default_output_device=1)] if i is None else dict(name=API, default_input_device=0, default_output_device=1), _terminate=lambda: None, _initialize=lambda: None)
sys.modules["sounddevice"] = sd
'''


def sound():
    from karly_app import voice as V
    R = 48000; v = V.Voice(R, R, False); g = np.random.default_rng(1); t = np.arange(R) / R
    room = V.Room(R); x = np.zeros(R * 4, np.float32); x[:480] = g.normal(0, .3, 480); y = np.concatenate([room.run(x[i:i + 256])[0] for i in range(0, len(x), 256)]); e = lambda a, b: float((y[int(a * R):int(b * R)] ** 2).mean())
    check("울림이 남았다가 사라짐", e(.3, .5) > 1e-8 and e(3.2, 3.6) < e(.3, .5) / 300, (e(.3, .5), e(3.2, 3.6))); check("넘치지 않음", abs(y).max() < 1)
    out = []; s = (np.sin(2 * np.pi * 220 * t) * .3).astype(np.float32); v.wet = 0; v.dry = 1.0
    for i in range(0, R - 256, 256): v.hear(s[i:i + 256]); out.append(v.say(256))
    o = np.concatenate(out)[R // 2:, 0]; p = np.abs(np.fft.rfft(o * np.hanning(len(o)))); check("목소리가 그대로 나옴", abs(p.argmax() * R / len(o) - 220) < 3 and .2 < abs(o).max() < .4, abs(o).max()); check("늦음이 작음", (v.ring.w - v.ring.pos) / 48 < 12, (v.ring.w - v.ring.pos) / 48)
    v.dry = 0.0; v.hear(s[:256]); check("바로 듣기를 끄면 울림만", abs(v.say(256)).max() < 1e-6)
    d = V.Desk(lambda **k: None); check("이름으로 종류를 짐작", [V.kind_of(n) for n in ("AirPods Pro", "헤드폰 (Realtek)", "스피커 (Realtek)", "LG TV", "WH-1000XM4", "Razer Barracuda X 2.4")] == ["bt", "head", "speaker", "speaker", "bt", "head"])


def pick():
    from karly_app.sing import pick_version, same_name
    from karly_app.media import Track
    t = Track(title="눈이 오잖아", artist="이무진", kind="web", duration_ms=230_000); row = lambda id, title, sec, who="누군가": {"id": id, "title": title, "duration": sec, "channel": who}
    rows = [row("a", "이무진 - 눈이 오잖아 [가사]", 230), row("b", "이무진 눈이 오잖아 cover 노래방에서 불러봄", 228), row("c", "[TJ노래방] 눈이오잖아 - 이무진 / TJ Karaoke", 241, "TJ KARAOKE"), row("d", "눈이 오잖아 (Inst.)", 231), row("e", "[TJ노래방 / 남자키] 눈이 오잖아 - 이무진", 240, "TJ KARAOKE"), row("f", "이무진 노래방 메들리 눈이 오잖아", 235), row("g", "[TJ노래방] 신호등 - 이무진", 230, "TJ KARAOKE")]
    got = pick_version(rows, t); check("제목이 맞는 노래방 버전", got and got["id"] == "c" and got["ms"] == 241_000, got); check("남의 커버와 원곡은 안 고름", pick_version(rows[:2], t) is None); check("반주도 됨", pick_version(rows[3:4], t)["id"] == "d"); check("길이가 너무 다르면 안 고름", pick_version([row("x", "눈이 오잖아 노래방", 400)], t) is None); check("다른 곡은 안 고름", pick_version(rows[6:], t) is None)
    check("같은 장치 이름", same_name("스피커(Realtek(R) Audio)", "스피커 (Realtek(R) Audio)") and same_name("헤드폰(Razer Barracuda X 2.4 GHz ", "헤드폰 (Razer Barracuda X 2.4 GHz Headset)") and not same_name("스피커", "스피커 (Realtek)") and not same_name("", ""))


async def flow():
    fake = os.path.join(H, "fake"); os.makedirs(fake); Path(fake, "sounddevice.py").write_text(FAKE.replace('sys.modules["sounddevice"] = sd', "globals().update(vars(sd))"), encoding="utf-8")
    mark = os.environ["FAKE_MARK"] = os.path.join(H, "mic.on"); os.environ["PYTHONPATH"] = fake; opened = lambda: os.path.exists(mark)

    class Out:
        def __init__(s, **k): s.rate, s.latency = k["samplerate"], .02
        def start(s): s.t = time.monotonic()
        def write(s, a): s.t = max(s.t, time.monotonic() - .1) + len(a) / s.rate; time.sleep(max(0, s.t - time.monotonic()))
        def stop(s): pass
        abort = close = stop
    sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
    from karly_app import media, sing, speaker; speaker.system = None
    from karly_app.core import Core
    from karly_app.media import Track
    wav = []
    for i, s in enumerate((20, 20, 20)):
        wav.append(os.path.join(H, f"{i}.wav")); subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f={300 + 100 * i}:d={s}", "-ar", "48000", "-ac", "2", wav[-1]], check=True)
    T = [Track(title=f"곡{i}", artist="가수", src=wav[i], kind="file", duration_ms=20_000) for i in range(3)]; asked = []
    def version(t): asked.append(t.title); time.sleep(.2); return {"url": "https://www.youtube.com/watch?v=v0000000001", "title": "곡1 노래방", "ms": 20_000, "id": "v0000000001"} if t.title == "곡1" else None
    sing.find_version = version
    def ready(t): t.src, t.found_at, t.kind = wav[2], time.time(), "file"
    media.get_ready = ready
    sing.Sing.blind = staticmethod(lambda: False); core = Core(asyncio.get_running_loop()); s, p = core.sing, core.player; core.settings.update({"lyrics": False, "presence": False, "related": False, "even": False, "fade_s": 0}); core.queue = list(T); core.index = 0
    core._tick = asyncio.create_task(core._ticker())
    async def until(f, t=6):
        e = time.monotonic() + t
        while time.monotonic() < e and not f(): await asyncio.sleep(.02)
        return bool(f())
    await core.play_index(0, 5000); await until(lambda: p.position_ms > 5300)
    r = await core.sing_open(); check("시작 화면이 열림", r["ok"] and s.phase == "ready" and core.snapshot()["sing"]["phase"] == "ready"); check("장치 목록", await until(lambda: s.looked) and [m["name"] for m in s.mics] == ["USB 마이크", "AirPods Pro"] and s.mic == 0 and s.at == 1, (s.mics, s.err))
    await asyncio.sleep(.4); check("시작 화면에서는 마이크가 안 켜짐", not opened()); check("듣던 곡은 그대로 나옴", p.playing and not p.paused); check("노래방 버전이 없으면 목소리 줄이기", s.public()["ver"]["state"] == "none" and s.way == "less"); check("없는 노래방 버전은 못 고름", not (await core.sing_choose("way", "inst"))["ok"])
    r = await core.sing_start(); check("시작", r["ok"] and s.phase == "on", (r, s.err)); check("이제 마이크가 켜짐", await until(opened)); check("듣던 곡은 쉬고 반주가 처음부터", await until(lambda: s.out.position_ms > 200) and not p.playing and s.out.position_ms < 5000 and core.now_track is T[0]); check("반주에 목소리 줄이기가 걸림", any("afftfilt" in f for f in s.out.tone))
    check("가사는 이미 맞음", s.known and s.shift == 0); at = s.out.position_ms; check("키", core.sing_key(2)["ok"] and not core.sing_key(9)["ok"] and not core.sing_key("1")["ok"]); check("키가 걸리고 자리가 이어짐", await until(lambda: any("asetrate" in f for f in s.out.tone), 2) and await until(lambda: s.out.playing and s.out.position_ms > at + 600, 4) and s.out.position_ms < at + 4000, (at, s.out.position_ms))
    check("소리 조절", core.sing_tune({"echo": 80, "room": "hall", "dry": False})["ok"] and s.sets["echo"] == 80 and not s.sets["dry"]); check("이상한 값은 거절", not core.sing_tune({"echo": 800})["ok"] and not core.sing_tune({"room": "x"})["ok"] and not core.sing_tune({"없는것": 1})["ok"])
    r = await core.sing_measure(); check(f"늦는 정도를 잼 ({s.ms}ms)", r["ok"] and 28 < s.ms < 75, (r, s.ms)); check("재고 나면 반주가 이어짐", not s.out.paused); await core.toggle(); check("멈춤", s.out.paused and opened()); await core.toggle(); check("다시", not s.out.paused)
    await core.next(); check("다음 곡은 노래방 버전으로 이어서 부름", s.song is T[1] and await until(lambda: s.way == "inst" and s.out.playing) and s.back.title == "곡1 노래방" and not s.out.tone and s.key == 0, (s.way, s.back and s.back.title)); check("마이크는 켜진 채", opened()); check("노래방 버전은 가사를 맞춰야 함", not s.known)
    check("첫 줄에서 누름", core.sing_align(3200)["ok"] and s.known and s.shift == 3200); check("다시 맞추기", core.sing_unalign()["ok"] and not s.known); core.sing_align(0); check("0초여도 맞춘 것으로 기억", s.known and s.shift == 0)
    await core.prev(); await until(lambda: s.song is T[0] and s.out.playing); check("이전 곡", s.song is T[0] and s.way == "less"); s.out.seek(19_000); check("끝까지 부르면 다음 곡으로", await until(lambda: s.song is T[1] and s.out.playing, 9)); r = await core.sing_end(); check("끝내면 마이크가 바로 닫힘", r["ok"] and await until(lambda: not opened(), 1.5)); check("듣던 데로 돌아가 이어짐", s.phase == "off" and core.current is T[1] and await until(lambda: p.playing and p.track is T[1], 4) and core.now_player is p); check("목소리 프로그램도 끝남", s._proc is None)

    core.vault.get = lambda: "t"; await core.sing_open(); await until(lambda: s.looked); await core.sing_start(); await until(opened); await core.start_together("1"); check("공유를 시작하면 마이크부터 닫힘", await until(lambda: not opened(), 1.5) and s.phase == "off" and core.together); r = await core.sing_open(); check("공유하는 동안에는 못 엶", not r["ok"] and "통화방" in r["message"] and "통화방" in s.public()["why"]); await core.stop_together(); await asyncio.sleep(.2)
    os.environ["FAKE_FAIL"] = "1"; await core.sing_open(); await until(lambda: s.looked); r = await core.sing_start(); check("마이크가 막혀 있으면 까닭을 말하고 시작 화면에 남음", not r["ok"] and s.phase == "ready" and s.err == "blocked" and r["message"], (r, s.err)); del os.environ["FAKE_FAIL"]; await core.sing_end(); check("아무 일도 없었던 듯", core.current is T[1] and s.out is None)
    await core.sing_open(); await until(lambda: s.looked); await core.sing_start(); await until(opened); Path(mark + ".pull").touch(); check("장치를 뽑으면 멈추고 말함", await until(lambda: s.phase == "ready" and s.err == "lost", 3), (s.phase, s.err)); os.remove(mark + ".pull"); await until(lambda: s.looked); r = await core.sing_start(); check("다시 꽂으면 됨", r["ok"] and await until(opened), r)
    s._proc.kill(); check("그 프로그램이 죽어도 앱은 멀쩡함", await until(lambda: s.phase == "ready" and s.err == "gone", 3), (s.phase, s.err)); os.path.exists(mark) and os.remove(mark); await core.sing_end()
    q = subprocess.Popen([sys.executable, "-c", f"import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-m','karly_app.voice'],stdin=subprocess.PIPE,cwd={str(ROOT)!r}); p.stdin.write(b'{{\"do\":\"open\",\"mic_id\":0,\"out_id\":1}}\\n'); p.stdin.flush(); time.sleep(60)"], stdout=subprocess.PIPE); check("(앱 흉내) 마이크가 켜짐", await until(opened)); q.kill(); check("앱이 갑자기 죽으면 마이크도 닫힘", await until(lambda: not opened(), 4))
    core._tick.cancel(); await core.sing.shutdown(); print("끝"); os._exit(0)


if len(sys.argv) > 1: (asyncio.run(flow()) if sys.argv[1] == "flow" else globals()[sys.argv[1]]())
else:
    ps = [(x, subprocess.Popen([sys.executable, __file__, x], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")) for x in ("sound", "pick", "flow")]; bad = 0
    for x, q in ps: out = q.communicate(timeout=120)[0]; print(f"== {x}\n{out}", end=""); bad += q.returncode != 0
    sys.exit(bad)
