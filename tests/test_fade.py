"""겹치기(페이드): 두 곡의 크기 합이 그대로인지, 겹치지 않을 때는 원음 그대로인지, 멈춤과 넘기기가 안 어긋나는지. 가짜 스피커를 씀."""
import asyncio, faulthandler, os, subprocess, sys, tempfile, threading, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np
bad, outs, LIMIT = [], [], {"n": 99}


class Out:
    def __init__(s, **k):
        if sum(not o.closed for o in outs) >= LIMIT["n"]: raise RuntimeError("스피커가 이미 쓰이는 중")
        s.rate, s.closed, s.busy, s.got, s.on = k["samplerate"], False, False, [], False; outs.append(s)
    def start(s): s.on = True; s.t = time.monotonic()
    def write(s, a):
        if s.closed or not s.on: bad.append("닫힌 스피커에 씀")
        s.busy = True; s.got.append(a[:, 0].copy()); s.t += len(a) / s.rate; time.sleep(max(0, s.t - time.monotonic())); s.busy = False
    def stop(s):
        if s.busy: bad.append("쓰는 중에 닫음")
    abort = stop
    def close(s): s.stop(); s.closed = True
    @property
    def all(s): return np.concatenate(s.got) if s.got else np.zeros(0)


sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
from karly_app import speaker; speaker.system = None                 # 이 컴퓨터의 진짜 장치 목록은 안 봄(가짜 스피커에는 없는 것이라 소리 없이 지나감)
from karly_app import media
from karly_app.core import Core
from karly_app.encoder import opus_frames, sound_filters
from karly_app.media import Track, probe_file
from karly_app.player import LocalPlayer


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
def make(name, sec, rate, level=.5):
    f = os.path.join(H, name); subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc={level}|{level}:s={rate}:d={sec}", "-c:a", "pcm_f32le", "-metadata", f"title={name}", f], check=True)
    return probe_file(f)
def wait(f, t=8.0):
    e = time.monotonic() + t
    while time.monotonic() < e:
        if f(): return True
        time.sleep(.01)
    return False


A, B, C = make("a.wav", 8, 48000), make("b.wav", 8, 96000), make("c.wav", 8, 44100)


def player():
    outs.clear(); ends, cross, errs = [], [], []
    return LocalPlayer(ends.append, 1.0, errs.append, lambda o, n, g: cross.append((o, n))), ends, cross, errs


def local():
    p, ends, cross, errs = player(); p.play(A, 3500); p.plan_fade(A, B, 2000)
    assert wait(lambda: cross); at = p.position_ms
    check("겹치기 시작하면 다음 곡이 지금 곡", p.track is B and at < 300 and cross == [(A, B)] and p.state()["fading"], at)
    time.sleep(.8); p.pause(); time.sleep(.15); x = p.position_ms; y = len(outs[0].all); time.sleep(.4)
    check("겹치는 중에 멈추면 둘 다 멈춤", p.position_ms == x and len(outs[0].all) == y)
    p.resume(); assert wait(lambda: outs[0].closed, 4); time.sleep(.1)
    a, b = outs[0].all, outs[1].all; cut = int(2.5 * 48000)
    check("겹치기 전에는 원음과 한 톨도 안 다름", (a[:cut - 4096] == .5).all() and outs[1].rate == 96000)
    n = 90000; mix = a[-96000:][:n] + b[::2][:n]
    check("겹치는 동안 두 곡 크기의 합이 그대로(직선)", abs(mix - .5).max() < .01 and a[-1] < .012 and abs(a[-48000] - .25) < .01, (abs(mix - .5).max(), a[-1], a[-48000]))
    check("겹친 뒤 다음 곡은 원음 그대로", (b[2 * 96000:] == .5).all() and len(b) > 2 * 96000 and not p.state()["fading"] and not ends and p.playing)
    p.seek(4000); p.plan_fade(B, C, 2000); assert wait(lambda: len(cross) == 2); time.sleep(.3); t0 = time.monotonic(); p.stop()
    check("겹치는 중에 정지하면 둘 다 바로 끊김", wait(lambda: all(o.closed for o in outs), 1) and time.monotonic() - t0 < .5)
    p.play(A, 5000); p.plan_fade(A, A, 1000); assert wait(lambda: len(cross) == 3); p.play(C)
    check("겹치는 중에 다른 곡을 고르면 그 곡만 남음", wait(lambda: sum(not o.closed for o in outs) == 1 and p.position_ms > 100, 2) and p.track is C, (p.position_ms, len(outs)))
    p.seek(3500); p.plan_fade(C, A, 2000); assert wait(lambda: len(cross) == 4); time.sleep(.2)
    check("겹치는 중에 앱을 꺼도 스피커가 다 닫힘", p.quit() and all(o.closed for o in outs)); assert not errs and not ends, (errs, ends)
    # 겹칠 수 없을 때는 보통대로: 앞 곡은 끝까지 제 크기로
    gone = Track(title="없음", src=os.path.join(H, "none.wav"), duration_ms=8000)
    for name, nxt, limit, undo in (("다음 곡을 못 열면", gone, 99, False), ("스피커를 하나 더 못 열면", B, 1, False), ("계획을 거두면", B, 99, True)):
        p, ends, cross, errs = player(); LIMIT["n"] = limit; p.play(A, 5500); p.plan_fade(A, nxt, 1000)
        if undo: time.sleep(.8); p.plan_fade(A, None)
        assert wait(lambda: ends, 6); time.sleep(.1); LIMIT["n"] = 99
        check(f"{name} 겹치지 않고 끝까지 제 크기", not cross and ends == [A] and (outs[0].all == .5).all() and len(outs[0].all) > 119000 and not errs and all(o.closed for o in outs), (cross, ends, errs, len(outs[0].all)))
    assert not bad, bad


async def frames(*a): return [x async for x in opus_frames(*a)]


async def app():
    check("겹치는 길이: 0이면 끔, 짧은 곡은 4분의 1까지, 길이를 모르면 안 겹침", media.fade_ms(0, A, B) == 0 and media.fade_ms(15, A, B) == 2000 and media.fade_ms(1, A) == 1000
          and media.fade_ms(5, Track(title="x")) == 0 and media.fade_ms(5, Track(title="x", duration_ms=200000), Track(title="y")) == 5000)
    core = Core(asyncio.get_running_loop()); core.settings.update({"volume": 1.0}); core.player.set_volume(1); s = core.settings
    check("처음 값 5초, 0에서 15초까지만", s.get("fade_s") == 5 and (s.update({"fade_s": 99}), s.get("fade_s"))[1] == 15 and (s.update({"fade_s": 0}), s.get("fade_s"))[1] == 0); s.update({"fade_s": 5})
    outs.clear(); hard = []; real = core.player.play; core.player.play = lambda t, x=0: (hard.append(t.title), real(t, x))
    async def until(f, t=9):
        e = time.monotonic() + t
        while time.monotonic() < e and not f(): await asyncio.sleep(.02)
        if not (ok := f()):                              # 어디서 멈췄는지 남김
            p = core.player; print("안 됨:", p.state(), core.index, [x.title for x in core.queue], core._readying, core._not_ready, p._plan, p._held and vars(p._held), core.preparing, core.lib_state, flush=True); faulthandler.dump_traceback(all_threads=True)
        return ok
    core._tick = asyncio.create_task(core._ticker())
    await core.add_files([A.src]); await core.seek(3000)                                       # 한 곡만 있다가
    core.queue.append(B); core._queue_changed()                                                # 듣는 도중에 넣은 곡에도 걸림
    assert await until(lambda: core.current is B); await asyncio.sleep(.2)
    check("앱: 도중에 넣은 곡과도 겹쳐서 이어짐", core.index == 1 and hard == ["a.wav", "a.wav"] and core.player.track is B and core.player._tail is not None, (hard, core.index))
    core.set_mode(repeat="one"); await core.seek(3500); hard.clear(); began = core._started
    assert await until(lambda: core._started != began); await asyncio.sleep(.2)
    check("앱: 한 곡 반복은 끝과 처음이 겹침", core.current is B and not hard and core.player.position_ms < 1000 and core.player._tail is not None)
    await core.prev(); check("앱: 겹친 뒤에도 이전은 들었던 곡", core.current.title == "a.wav" and hard == ["a.wav"])
    core.set_mode(repeat="off"); await core.seek(4200); await asyncio.sleep(1.2); core.set_mode(repeat="one")         # 다음 곡을 풀어 둔 뒤에 바뀜
    a = core.current; began = core._started; assert await until(lambda: core._started != began); await asyncio.sleep(.2)
    check("앱: 끝나기 직전에 반복을 바꿔도 맞는 곡이 나옴", core.current is a and core.player.track is a)
    core.set_mode(repeat="off"); await core.save_settings({"fade_s": 0}); n = len(outs); await core.seek(5000); hard.clear()
    assert await until(lambda: core.current is B); check("앱: 0초면 겹치지 않고 끝까지 튼 뒤 다음 곡", hard == ["b.wav"] and (outs[n].all == .5).all(), hard)
    await core.save_settings({"fade_s": 5}); await asyncio.sleep(.3); n = len(outs); await core.seek(5000); assert await until(lambda: not core.player.playing, 6)
    check("앱: 마지막 곡은 끝까지 제 크기", (outs[n].all == .5).all() and core.index == 1)
    # 유튜브 곡: 미리 주소를 찾고, 못 찾으면 보통대로
    w = Track(title="w", src="", kind="web", page_url="https://example.com/x", duration_ms=8000); calls, ok = [], [True]
    def ready(t, say=None):
        calls.append(t)
        if t.kind == "web":
            if not ok[0]: raise RuntimeError("막힘")
            t.src, t.found_at = C.src, time.time(); t.checked_at = t.found_at
        return t
    media.get_ready = ready; old = media.ffmpeg_input_args
    import karly_app.player as pl; pl.ffmpeg_input_args = lambda t, st: ["-ss", str(st), "-i", t.src]
    core.queue.append(w); await core.play_index(1, 3000); assert await until(lambda: core.current is w); await asyncio.sleep(.2)
    check("앱: 링크 곡은 주소를 미리 찾아 겹침", len(calls) == 1 and core.player.track is w and core.player._tail is not None)
    ok[0] = False; w.src, w.found_at = "", 0; calls.clear(); await core.play_index(1, 4500); await asyncio.sleep(2)
    check("앱: 주소를 못 찾으면 겹치지 않고, 찾기도 한 번만", len(calls) == 1 and core.current is B and core.player._tail is None)
    core._tick.cancel(); core.player.quit(); assert not bad, bad


def share():
    def pcm(t, start, *f):
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", str(start), "-i", t.src, "-af", sound_filters(t, start, *f), "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], capture_output=True, check=True)
        return np.frombuffer(r.stdout, np.float32)
    x = pcm(A, 0, None, 1.0, 1.0); lv = lambda y, s: abs(float(y[int(s * 48000)]))
    top = lv(x, 4)
    check("공유: 처음은 커지고 끝은 작아지고 가운데는 그대로", lv(x, 0) < .01 and abs(lv(x, .5) / top - .5) < .03 and abs(lv(x, 7.5) / top - .5) < .03 and (abs(x[48000:7 * 48000 - 100] - top) < 1e-4).all() and lv(x, 7.99) < .02)
    y = pcm(A, 5, None, 0, 1.0); check("공유: 자리를 옮긴 뒤에도 끝 자리가 맞음", abs(lv(y, 0) / top - 1) < .01 and abs(lv(y, 2.5) / top - .5) < .03 and len(y) == 3 * 48000)
    check("공유: 끝나기 직전으로 옮기면 그냥 틂, 길이를 모르면 안 줄임", sound_filters(A, 7.5, None, 0, 1) == "" and sound_filters(Track(title="x"), 0, None, 0, 1) == "")
    f = sound_filters(A, 0, -16, 1, 1); check("공유: 크기 맞추기가 먼저", f.startswith("loudnorm") and f.count("afade") == 2)
    n0, n1 = asyncio.run(frames(A, 0, 96, -16)), asyncio.run(frames(A, 0, 96, -16, 1, 1)); check("공유: 보내는 조각 수가 그대로(위치, 이어받기 안 어긋남)", len(n0) == len(n1) and 399 <= len(n0) <= 402, (len(n0), len(n1)))


if __name__ == "__main__":
    part = sys.argv[1:] or ["local", "app", "share"]
    if len(part) > 1:                                    # 가짜 스피커를 같이 쓰지 않게 따로따로, 한꺼번에
        rs = [subprocess.Popen([sys.executable, __file__, x]) for x in part]; assert not any([r.wait(120) for r in rs]); print("모두 통과")
    else: asyncio.run(app()) if part[0] == "app" else {"local": local, "share": share}[part[0]]()
