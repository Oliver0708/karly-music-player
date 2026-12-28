"""소리 크기 맞추기: 잰 크기가 비슷해지는지, 넘치지 않는지, 곡 안의 크기 차이가 그대로인지, 켜고 끌 때 뚝 소리가 없는지. 진짜 ffmpeg와 가짜 스피커를 씀."""
import asyncio, os, re, subprocess, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np
outs, FAST = [], {"x": 40.0}


class Out:
    def __init__(s, **k): s.rate, s.got = k["samplerate"], []; outs.append(s)
    def start(s): s.t = time.monotonic()
    def write(s, a): s.got.append(a.copy()); s.t += len(a) / s.rate / FAST["x"]; time.sleep(max(0, s.t - time.monotonic()))
    def stop(s): pass
    abort = close = stop
    @property
    def all(s): return np.concatenate(s.got) if s.got else np.zeros((0, 2))


sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
from karly_app import speaker; speaker.system = None
from karly_app import loudness
from karly_app.core import Core
from karly_app.loudness import GUESS, ROOM, TARGET, Loudness, command, db_for, name_of
from karly_app.media import Track, probe_file
from karly_app.player import LocalPlayer


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
def make(name, sec, expr):
    f = os.path.join(H, name); subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc={expr}|{expr}:s=48000:d={sec}", "-c:a", "pcm_f32le", "-metadata", f"title=[error] {name}", f], check=True)
    return probe_file(f)
def wait(f, t=15.0):
    e = time.monotonic() + t
    while time.monotonic() < e:
        if f(): return True
        time.sleep(.01)
    return False
def measured(a, rate=48000):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ac", "2", "-ar", str(rate), "-i", "-", "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-"], input=a.astype(np.float32).tobytes(), capture_output=True).stderr.decode()
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r)[-1])


TONE = "(sin(2*PI*440*t)*(0.6+0.4*sin(2*PI*0.5*t)))"
LOUD, SOFT = make("loud.wav", 20, f"0.95*{TONE}"), make("soft.wav", 20, f"0.06*{TONE}")
TIGHT = make("tight.wav", 20, f"0.03*{TONE}+0.5*exp(-400*mod(t\\,4))")              # 작지만 가끔 크게 튀는 곡: 튀는 소리가 넘치지 않는 데까지만


def sums():
    check("큰 곡은 줄고 작은 곡은 커짐", db_for(-8, 0) == -8 and db_for(-20, -10) == 4)
    check("작은 곡은 가장 큰 소리가 -1dB를 안 넘는 데까지만", db_for(-24, -3) == 2 and db_for(-24, -0.2) == 0 and db_for(-24, 1.2) == 0)
    check("이미 넘친 큰 곡도 그냥 줄이기만, 너무 많이는 안 줄임", db_for(-6, 2) == -10 and db_for(5, 3) == loudness.LOWEST)
    check("소리가 없는 곡은 그대로", db_for(-70, -100) == 0)
    w = Track("가", kind="web", page_url="https://www.youtube.com/watch?v=abcdefghijk"); f = Track("나", src="/없는/곡.mp3")
    check("같은 영상은 같은 이름, 보내 주는 소리와 없는 파일은 이름 없음", name_of(w) == name_of(Track("다", kind="web", page_url="https://youtu.be/abcdefghijk")) and len(name_of(w)) == 20 and not name_of(Track("라", kind="stream", page_url=w.page_url)) and not name_of(f))


def player(l):
    outs.clear(); ends = []; p = LocalPlayer(ends.append, 1.0); p.level = l.db; return p, ends


def heard(l, t):
    p, ends = player(l); p.play(t); assert wait(lambda: ends); p.quit(); return outs[0].all


def real():
    seen = []; l = Loudness(lambda: seen.append(1)); l.on = True
    for i, t in enumerate((LOUD, SOFT, TIGHT)):
        l.look(t); assert wait(lambda: len(seen) > i), t.title
    was = {t.title: measured(heard(types.SimpleNamespace(db=lambda t: 0.0), t)) for t in (LOUD, SOFT, TIGHT)}; now = {t.title: measured(heard(l, t)) for t in (LOUD, SOFT, TIGHT)}
    print("  재 본 크기(전 → 후, LUFS와 가장 큰 소리):", {k: (was[k], now[k]) for k in was})
    check("큰 곡과 작은 곡이 같은 크기가 됨", abs(now[LOUD.title][0] - TARGET) < .3 and abs(now[SOFT.title][0] - TARGET) < .3 and was[LOUD.title][0] - was[SOFT.title][0] > 20)
    check("튀는 곡은 넘치지 않는 데까지만 커짐", now[TIGHT.title][1] < ROOM + .3 and now[TIGHT.title][0] > was[TIGHT.title][0] + .4, now)
    a, b = heard(types.SimpleNamespace(db=lambda t: 0.0), LOUD), heard(l, LOUD); g = 10 ** (l.db(LOUD) / 20)
    check("곡 내내 똑같은 크기 하나만 걸림(안의 차이는 그대로)", len(a) == len(b) and np.abs(a * g - b).max() < 1e-5)
    raw = l.path.read_text(encoding="utf-8"); m = Loudness(); m.on = True
    check("적어 둔 값은 다음에 그대로 쓰고, 곡 이름은 안 남음", m.db(SOFT) == l.db(SOFT) > 5 and "soft" not in raw and "wav" not in raw)
    m.on = False; check("꺼 두면 원음 그대로", m.db(LOUD) == 0 and np.abs(heard(m, LOUD) - a).max() == 0)
    l.path.write_text('{"songs": {"a": [1]}}'); check("깨진 파일이면 새로 시작", not Loudness().songs); l.path.unlink()
    return l


def live(l):
    FAST["x"] = 4.0; x = Loudness(); p, ends = player(x)
    def cut(f):
        n = len(outs[0].got); f(); assert wait(lambda: len(outs[0].got) > n + 200); return np.concatenate(outs[0].got[n - 1:n + 200])
    p.play(LOUD); assert wait(lambda: outs and len(outs[0].got) > 20)
    a = heard_raw(LOUD); steepest = np.abs(np.diff(a[:, 0])).max()
    def turn(on): x.on = on; p.level_changed()
    x.songs = dict(l.songs); b = cut(lambda: turn(True))
    check("듣는 중에 켜면 뚝 소리 없이 금방 맞음", np.abs(np.diff(b[:, 0])).max() < steepest * 1.02 and p.state()["even_db"] == round(x.db(LOUD), 1) != 0, (np.abs(np.diff(b[:, 0])).max(), steepest))
    b = cut(lambda: turn(False)); check("끄면 뚝 소리 없이 원음으로", np.abs(np.diff(b[:, 0])).max() < steepest * 1.02 and p.state()["even_db"] == 0)
    x.songs = {}; LOUD.__dict__.pop("_loud_guess", None); p.play(LOUD); x.on = True; p.seek(0); assert wait(lambda: p.voice.frames)
    check("모르는 곡은 짐작한 크기로 시작", p.state()["even_db"] == GUESS)
    n = len(outs[-1].got); x.songs = dict(l.songs); assert wait(lambda: p.state()["even_db"] == round(x.db(LOUD), 1))
    took = (len(outs[-1].got) - n) * 2048 / 48000; far = abs(x.db(LOUD) - GUESS)
    check("재고 나면 1초에 1.5dB씩 천천히", abs(took - far / 1.5) < .4, (took, far))
    p.pause(); time.sleep(.1); x.on = False; time.sleep(.1); k = len(outs[-1].got); p.resume(); assert wait(lambda: len(outs[-1].got) > k + 2)
    check("멈춘 동안 바뀐 것은 다시 나올 때 바로", p.state()["even_db"] == 0)
    x.on = True; p.play(LOUD, 14_000); p.plan_fade(LOUD, SOFT, 1000); assert wait(lambda: p.track is SOFT) and wait(lambda: p.voice.frames > 60_000)
    check("겹칠 때 두 곡이 저마다의 크기", p.state()["even_db"] == round(x.db(SOFT), 1)); p.quit(); FAST["x"] = 40.0


def heard_raw(t): return np.frombuffer(subprocess.run(["ffmpeg", "-loglevel", "error", "-i", t.src, "-f", "f32le", "-"], capture_output=True).stdout, np.float32).reshape(-1, 2)


def jobs():
    runs = []; seen = []; l = Loudness(lambda: seen.append(1)); l.on, l.songs = True, {}
    real_run = l._run; l._run = lambda c, n, job: (runs.append(job[0]), real_run(c, n, job))[1]
    slow = [sys.executable, "-c", "import time; time.sleep(30)"]; was = loudness.command
    loudness.command = lambda t: slow if t is LOUD else was(t)
    l.look(LOUD, SOFT); assert wait(lambda: l._proc); one = l._proc; l.look(LOUD, SOFT); l.look(LOUD, SOFT)
    check("지금 곡부터 하나씩만 잼", runs == [name_of(LOUD)] and one.poll() is None)
    l.look(SOFT, TIGHT); assert wait(lambda: len(seen) == 1)
    check("넘긴 곡은 그만 재고 새 곡을 잼", one.poll() is not None and list(l.songs) == [name_of(SOFT)])
    loudness.command = lambda t: ["ffmpeg", "-hide_banner", "-i", os.path.join(H, "없음.wav")] if t is TIGHT else was(t)
    l.look(TIGHT); assert wait(lambda: name_of(TIGHT) in l._rest); n = len(runs); l.look(TIGHT); time.sleep(.2)
    check("못 잰 곡은 한동안 다시 안 잼", len(runs) == n and l.db(TIGHT) == GUESS)
    loudness.command = was; short = probe_file(SOFT.src); short.duration_ms = 60_000; l.songs.clear(); l.look(short); assert wait(lambda: name_of(short) in l._rest)
    check("도중에 끊겨 덜 읽은 값은 안 씀", not l.songs)
    long = Track("긴 모음", kind="web", page_url="https://www.youtube.com/watch?v=abcdefghijk", src="http://127.0.0.1:1/x", duration_ms=3600_000); n = len(runs); l.look(long); time.sleep(.2)
    check("한 시간짜리 링크는 안 받음", len(runs) == n)
    loudness.command = lambda t: slow; l._rest.clear(); l.look(TIGHT); assert wait(lambda: l._proc); p = l._proc; l.close(); assert wait(lambda: p.poll() is not None, 3)
    l.look(TIGHT); check("앱을 끄면 재던 것도 멈춤", l._job is None); loudness.command = was


async def app():
    core = Core(asyncio.get_running_loop()); core.access._ok = True
    check("처음에는 꺼져 있음", core.settings.get("even") is False and not core.loudness.on and core.player.state()["even_db"] == 0)
    core.settings.update({"volume": 1.0}); outs.clear()
    r = await core.save_settings({"even": True}); core.player.play(SOFT); core.order.queue[:] = [SOFT, LOUD]; core.order.index = 0
    FAST["x"] = 1.0
    type(core.access).shut = property(lambda s: False)
    for _ in range(80):
        core._look_loudness(); await asyncio.sleep(.1)
        if len(core.loudness.songs) == 2: break
    check("켜면 지금 곡과 다음 곡을 잼", r["ok"] and {name_of(SOFT), name_of(LOUD)} == set(core.loudness.songs))
    await core.save_settings({"even": False}); await asyncio.sleep(1.2)
    check("끄면 듣던 곡이 원음으로", core.player.state()["even_db"] == 0 and core.player.playing)
    await core.shutdown()


sums(); l = real(); live(l); jobs(); asyncio.run(app())
print("모두 통과")
os._exit(0)
