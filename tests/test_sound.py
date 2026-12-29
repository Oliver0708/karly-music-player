"""배속과 건너뛰기: 위치가 곡 안의 자리로 맞는지, 음정이 그대로인지, 겹치기와 공유 이어받기 자리가 안 어긋나는지. 가짜 스피커를 씀."""
import asyncio, hashlib, json, os, subprocess, sys, tempfile, time, types, urllib.error
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np
outs = []


class Out:
    def __init__(s, **k): s.rate, s.closed, s.got = k["samplerate"], False, []; outs.append(s)
    def start(s): s.t = time.monotonic()
    def write(s, a): s.got.append(a[:, 0].copy()); s.t += len(a) / s.rate; time.sleep(max(0, s.t - time.monotonic()))
    def stop(s): pass
    abort = stop
    def close(s): s.closed = True
    @property
    def all(s): return np.concatenate(s.got) if s.got else np.zeros(0)


sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
from karly_app import speaker; speaker.system = None                 # 이 컴퓨터의 진짜 장치 목록은 안 봄(가짜 스피커에는 없는 것이라 소리 없이 지나감)
from karly_app import media, sponsor
from karly_app.core import Core
from karly_app.encoder import opus_frames, sound_filters
from karly_app.media import Track, probe_file
from karly_app.player import LocalPlayer
from karly_app.timeline import Timeline, clean_skips, speed_of


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
def make(name, expr, sec):
    f = os.path.join(H, name); subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc={expr}|{expr}:s=48000:d={sec}", "-c:a", "pcm_f32le", f], check=True)
    return probe_file(f)
def wait(f, t=8.0):
    e = time.monotonic() + t
    while time.monotonic() < e:
        if f(): return True
        time.sleep(.01)
    return False


def pure():
    l = Timeline(0, 2.0, [(10_000, 20_000), (30_000, 35_000)])
    check("위치: 배속과 건너뛸 구간을 셈", [l.at(x) for x in (0, 4999, 5000, 10_000, 15_000)] == [0, 9998, 20_000, 35_000, 45_000], [l.at(x) for x in (0, 4999, 5000, 10_000, 15_000)])
    check("남은 시간", l.length(60_000) == 22_500 and Timeline(40_000, 0.75, [(10_000, 20_000)]).length(43_000) == 4000)
    check("건너뛸 자리로 옮기면 그 끝부터", Timeline(12_000, 1, [(10_000, 20_000)]).start_ms == 20_000 and Timeline(0, 1, [(100, 5000)]).start_ms == 5000)
    check("보통 빠르기에 건너뛸 곳이 없으면 거르개 없음(원음 그대로)", Timeline(5000).filters() == [] and Timeline(25_000, 1, [(10_000, 20_000)]).filters() == [])
    check("구간 정리: 겹치면 하나로, 1초 미만과 곡 전체는 버림", clean_skips([(5000, 9000), (1000, 5300), (20_000, 20_500), (30_000, 99_000)], 60_000) == [(1000, 9000), (30_000, 60_000)]
          and clean_skips([(0, 55_000)], 60_000) == [], clean_skips([(5000, 9000), (1000, 5300), (20_000, 20_500), (30_000, 99_000)], 60_000))
    check("배속은 0.75~2배, 0.05 단위로", speed_of("1.25") == 1.25 and speed_of(1) == 1.0 and speed_of(1.1299) == 1.15 and speed_of(.75) == .75 and speed_of(2.1) is None and speed_of(.7) is None and speed_of(3) is None and speed_of("x") is None and speed_of(float("nan")) is None)
    t = Track("x", duration_ms=200_000)
    check("겹치는 길이는 실제 시간, 짧은 곡은 배속만큼 더 짧게", media.fade_ms(5, t, speed=2) == 5000 and media.fade_ms(15, Track("y", duration_ms=40_000), speed=2) == 5000)
    f = sound_filters(t, Timeline(0, 1.5, [(10_000, 20_000)]), -16, 0, 1).split(",")
    order = [n for n in ("aselect", "loudnorm", "rubberband", "afade")]; joined = ",".join(f)
    check("공유: 자르기, 크기 맞추기, 배속, 페이드 차례", sorted(order, key=joined.index) == order and "st=125.667" in joined, joined)


def service():
    vid, other = "abcdefghijk", "zzzzzzzzzzz"; asked = []
    row = lambda v, *segs: {"videoID": v, "segments": [{"category": c, "actionType": a, "segment": [x, y], "videoDuration": d} for c, a, x, y, d in segs]}
    data = [row(other, ("sponsor", "skip", 0, 90, 0)), row(vid, ("sponsor", "skip", 10.5, 20, 200), ("music_offtopic", "skip", 19, 30, 0), ("intro", "skip", 50, 60, 0), ("sponsor", "mute", 70, 80, 0), ("sponsor", "skip", 100, 110, 300)), {"엉뚱": 1}, 3]
    real = sponsor.get_json; sponsor.get_json = lambda u, t=0: (asked.append(u), data)[1]
    check("SponsorBlock: 이 영상의 음악 아닌 구간만", sponsor.lookup(vid, 200_000) == [(10_500, 30_000)], sponsor.lookup(vid, 200_000))
    check("SponsorBlock: 영상 번호는 안 보내고 해시 앞 4글자만", vid not in asked[0] and f"/{hashlib.sha256(vid.encode()).hexdigest()[:4]}?" in asked[0])
    def gone(u, t=0): raise urllib.error.HTTPError(u, 404, "", {}, None)
    sponsor.get_json = gone; check("SponsorBlock: 등록된 게 없으면 빈 목록", sponsor.lookup(vid) == []); sponsor.get_json = real


def local():
    ends, cross = [], []; p = LocalPlayer(ends.append, 1.0, lambda e: None, lambda o, n, g: cross.append((o, n)))
    A = make("tone.wav", "0.5*sin(2*PI*440*t)", 12); p.play(A); time.sleep(.5); p.set_speed(2.0); at = p.position_ms; time.sleep(1.0); d = p.position_ms - at
    check("배속 2: 1초에 2초만큼 나감", 1700 < d < 2400, d); x = outs[-1].all[9600:48000]; f = np.fft.rfft(x * np.hanning(len(x))); hz = np.argmax(abs(f)) * 48000 / len(x)
    check("음정은 그대로(440)", abs(hz - 440) < 4, hz)
    p.pause(); time.sleep(.1); p.set_speed(0.75); check("멈춘 채로 배속을 바꿔도 멈춰 있음", p.paused and p.playing); at = p.position_ms; time.sleep(.3); check("자리도 그대로", p.position_ms == at)
    p.resume(); p.seek(10_500); t0 = time.monotonic(); assert wait(lambda: ends); dt = time.monotonic() - t0; check("느리게: 남은 1.5초가 2초 걸림", 1.8 < dt < 2.6, dt); check("끝나면 위치도 끝, 끝난 걸 앎(다시 누르면 처음부터)", abs(p.position_ms - 12_000) < 150 and p.at_end, p.position_ms)
    # 건너뛰기: 3초까지 0.1, 3~8초(광고) 0.9, 그 뒤 0.4
    B = make("ad.wav", "if(lt(t\\,3)\\,0.1\\,if(lt(t\\,8)\\,0.9\\,0.4))", 12); B.skips = [(3000, 8000)]; p.set_speed(1.0); ends.clear(); n = len(outs); p.play(B, 1500); assert wait(lambda: p.position_ms > 8200); mid = p.position_ms; time.sleep(.5)
    check("건너뛴 뒤 위치가 이어짐", 400 < p.position_ms - mid < 650, p.position_ms - mid); assert wait(lambda: ends); a = outs[n].all
    check("광고 소리가 한 조각도 안 나옴, 앞뒤는 원음 그대로", a.max() < .5 and len(outs) == n + 1 and abs(np.count_nonzero(np.isclose(a, .1)) / 48000 - 1.5) < .03 and abs(np.count_nonzero(np.isclose(a, .4)) / 48000 - 4) < .03 and np.all(np.isclose(a, .1) | np.isclose(a, .4)), (a.max(), len(a) / 48000))
    # 겹치기: 2배속, 끝 2초가 광고인 곡 → 실제로 남은 시간으로 맞춤
    C = make("c.wav", "0.5", 12); C.skips = [(10_000, 12_000)]; D = make("d.wav", "0.5", 12); p.set_speed(2.0); n = len(outs); ends.clear(); p.play(C, 4000); p.plan_fade(C, D, 1000); t0 = time.monotonic(); assert wait(lambda: cross); dt = time.monotonic() - t0
    check("겹치기: 남은 3초에서 1초 전에 시작", 1.8 < dt < 2.5, dt); assert wait(lambda: outs[n].closed, 3); a = outs[n].all
    check("겹치기: 광고 앞에서 다 작아지고 끝남", abs(a[-1]) < .02 and 2.8 < len(a) / 48000 < 3.2 and p.track is D and 1700 < p.position_ms < 2700, (a[-1], len(a) / 48000, p.position_ms)); p.quit()


async def app():
    core = Core(asyncio.get_running_loop()); asked = []; s = core.settings; s.update({"lyrics": False, "fade_s": 0, "skip_sponsors": True})
    async def until(f, t=6):
        e = time.monotonic() + t
        while time.monotonic() < e and not f(): await asyncio.sleep(.02)
        return f()
    src = make("w.wav", "0.3", 40).src
    def web(i): return Track(title=f"w{i}", src=src, kind="web", page_url=f"https://www.youtube.com/watch?v=vid{i:08d}", duration_ms=40_000, found_at=time.time())
    import karly_app.player as pl; pl.ffmpeg_input_args = lambda t, st: ["-ss", str(st), "-i", t.src]; media.get_ready = lambda t, say=None: t
    sponsor.lookup = lambda v, d=0, t=3: (asked.append(v), [(1000, 21_000)])[1]
    await core._add([web(1)], True); assert await until(lambda: core.player.position_ms > 21_000)
    check("앱: 찾은 구간을 건너뜀, 화면에도 알림", asked == ["vid00000001"] and core.snapshot()["queue"][0]["skips"] == [(1000, 21_000)])
    await core.save_settings({"skip_sponsors": False}); await core.seek(5000); await asyncio.sleep(.3); check("앱: 끄면 그 자리에서 바로 그냥 틂", 5000 < core.player.position_ms < 7000)
    await core.save_settings({"skip_sponsors": True}); check("앱: 켜면 지금 곡에도 걸림", await until(lambda: core.player.position_ms >= 21_000, 2))
    def dead(v, d=0, t=3): asked.append(v); raise OSError("먹통")
    sponsor.lookup = dead; await core._add([web(2)], True); a = core.player.playing; await core._add([web(3)], True)
    check("앱: 서비스가 먹통이어도 틀고, 잠시 묻지 않음", a and core.player.playing and asked.count("vid00000002") == 1 and "vid00000003" not in asked and core.current.title == "w3")
    def slow(v, d=0, t=3): time.sleep(4); return []
    sponsor.lookup = slow; core._sponsor_rest = 0; t0 = time.monotonic(); await core._add([web(4)], True); check("앱: 답이 늦어도 1.5초까지만 기다림", time.monotonic() - t0 < 2.2 and core.player.playing)
    check("앱: 배속 바꾸기", core.set_speed(1.5)["ok"] and core.snapshot()["player"]["speed"] == 1.5 and not core.set_speed(9)["ok"]); core.player.quit()
    line = Timeline(0, 2.0, [(2000, 6000)]); T = make("t.wav", "0.5", 10); n = [x async for x in opus_frames(T, line, 96, None)]
    check("공유: 보내는 조각 수가 실제 길이와 맞음(2배속, 4초 건너뜀)", -2 <= len(n) - 150 <= 6, len(n))          # 음정을 지키는 배속은 끝에 0.1초쯤 조용한 꼬리가 붙음


if __name__ == "__main__":
    part = sys.argv[1:] or ["pure", "service", "local", "app"]
    if len(part) > 1:
        rs = [subprocess.Popen([sys.executable, __file__, x]) for x in part]; assert not any([r.wait(120) for r in rs]); print("모두 통과")
    else: asyncio.run(app()) if part[0] == "app" else {"pure": pure, "service": service, "local": local}[part[0]]()
