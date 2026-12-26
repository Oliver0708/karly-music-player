"""소리가 나갈 장치: 기본 장치가 바뀌거나, 뽑히거나, 직접 고르면 틀던 곡이 그 자리에서 옮겨 가는지. 가짜 장치와 가짜 PortAudio(인터넷 필요 없음)."""
import io, logging, os, subprocess, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np
said = io.StringIO(); logging.basicConfig(level=logging.INFO, handlers=[logging.StreamHandler(said)])
bad, outs = [], []


class Fake:
    """장치 목록. PortAudio(sd)는 켜질 때 본 것(seen)만 알고, 스피커가 열린 채 끄면 안 됨."""
    def __init__(s): s.devs, s.now, s.seen, s.starts, s.rates, s.slow = [], -1, [], 0, {}, 0
    def set(s, *names, now=None): s.devs = [(n, abs(hash(n)) % 99991) if isinstance(n, str) else n for n in names]; s.now = now or (s.devs[0][0] if s.devs else None)
    def devices(s): return [speaker.Device("id-" + n, n.partition("@")[0], num) for n, num in s.devs]
    def default(s): return next((num for n, num in s.devs if n == s.now), -1)
    def table(s): return tuple(num for _, num in s.devs)
    def index(s, sd, d, table): return None if table != s.table() else [n for _, n in s.seen].index(d.num)
    def init(s): s.seen, s.first = list(s.devs), s.now; s.starts += 1
    def term(s):
        if any(not o.closed for o in outs): bad.append("스피커가 열린 채 PortAudio를 끔")


class Out:
    def __init__(s, device=None, **k):
        if device is None: device = next((i for i, x in enumerate(F.seen) if x[0] == F.first), None)
        if device is None or F.seen[device] not in F.devs: raise RuntimeError("장치 없음")
        s.dev, s.rate = F.seen[device], k["samplerate"]
        if s.rate not in F.rates.get(s.dev[0], (44100, 48000)): raise RuntimeError("그 샘플레이트는 안 됨")
        time.sleep(F.slow)
        s.latency, s.closed, s.t, s.log, s.on, s.gap = .05, False, 0.0, [], False, 0.0; outs.append(s)
    def start(s): s.on = True
    def write(s, a):
        if s.closed or not s.on: bad.append("닫힌 스피커에 씀")
        if s.dev not in F.devs: raise RuntimeError("장치가 빠짐")
        now = time.monotonic(); s.gap += max(0, now - s.t) if s.t else 0; s.t = max(s.t, now); s.log.append((s.t, a[:, 0].copy())); s.t += len(a) / s.rate; time.sleep(max(0, s.t - time.monotonic() - .05))
    def stop(s): pass
    def abort(s): s.log = [x for x in s.log if x[0] <= time.monotonic()]
    def close(s): s.closed = True


from karly_app import speaker
F = Fake(); speaker.system = F
sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None, _initialize=F.init, _terminate=F.term)
from karly_app.media import probe_file
from karly_app.player import LocalPlayer


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok, d
def wait(f, t=4.0):
    e = time.monotonic() + t
    while time.monotonic() < e:
        if f(): return True
        time.sleep(.01)
    return False
def ramp(name, sec=30):
    """소리의 크기가 곧 곡의 자리: 무엇이 언제 나갔는지 셀 수 있음."""
    f = os.path.join(H, name); subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc=t/100|t/100:s=48000:d={sec}", "-c:a", "pcm_f32le", f], check=True); return probe_file(f)
live = lambda: [o for o in outs if not o.closed]
on = lambda name: len(live()) == 1 and live()[0].dev[0] == name and len(live()[0].log) > 3
def span(o): return o.log[0][1][0] * 100, o.log[-1][1][-1] * 100           # 이 스피커로 나간 첫 자리와 끝 자리(초)


F.set("헤드셋", "스피커"); F.init(); song, song2 = ramp("a.wav"), ramp("b.wav", 12)
moved = []; speaker.on_move = lambda: moved.append(1)
p = LocalPlayer(lambda t: None, volume=1.0)

p.play(song); assert wait(lambda: on("헤드셋")); time.sleep(.5); v = p.voice; n = F.starts
F.now = "스피커"; t0 = time.monotonic(); check("기본 장치를 바꾸면 틀던 곡이 옮겨 감", wait(lambda: on("스피커")), outs)
took = time.monotonic() - t0; a, b = outs[-2:]
check("1.5초 안에, 곡은 그대로 이어지고 자리도 안 바뀜", took < 1.7 and p.voice is v and p.playing and abs(span(b)[0] - span(a)[1]) < .12, (took, span(a), span(b)))
check("두 장치에서 같이 나오지 않음", b.log[0][0] >= a.log[-1][0] and a.closed); check("알던 장치면 PortAudio를 다시 켜지 않음", F.starts == n and moved == [1])

F.set("헤드셋", "스피커", "블루투스", now="블루투스"); check("새로 꽂은 장치로도 옮겨 감", wait(lambda: on("블루투스")) and F.starts == n + 1)
F.set("헤드셋", "스피커", now="헤드셋"); check("쓰던 장치를 뽑으면 남은 장치로", wait(lambda: on("헤드셋")) and p.playing and not p.error, p.error)
F.set(); assert wait(lambda: p.null_output); x = p.position_ms; time.sleep(.6); check("장치가 하나도 없으면 시간만 흐름", p.playing and not p.error and 400 < p.position_ms - x < 900 and not live(), p.position_ms - x)
F.set("스피커"); check("장치가 생기면 소리가 다시 나옴", wait(lambda: on("스피커"), 6) and not p.null_output); x = p.position_ms / 1000; check("그 자리부터", abs(span(live()[0])[1] - x) < .2, (span(live()[0]), x))

p.pause(); time.sleep(.2); F.set("스피커", "헤드셋", now="헤드셋"); time.sleep(1.4); x = p.position_ms; o = live(); check("멈춘 채로도 옮겨 두고 소리는 안 냄", len(o) == 1 and o[0].dev[0] == "헤드셋" and not o[0].log and p.position_ms == x)
p.resume(); check("다시 틀면 새 장치에서", wait(lambda: on("헤드셋")))

# 직접 고르기
F.set("헤드셋", "스피커", now="헤드셋"); speaker.choose({"id": "id-스피커", "name": "스피커"}); t0 = time.monotonic(); check("고르면 바로 옮겨 감", wait(lambda: on("스피커")) and time.monotonic() - t0 < .6, time.monotonic() - t0)
F.set("헤드셋", "스피커", "모니터", now="모니터"); time.sleep(1.4); check("고른 장치가 있으면 기본이 바뀌어도 그대로", on("스피커"))
F.set("헤드셋", "모니터", now="모니터"); check("고른 장치를 뽑으면 기본 장치로", wait(lambda: on("모니터"))); L = speaker.listing(); check("빠졌다고 알 수 있음", L["missing"] == "스피커" and L["chosen"] == "id-스피커" and L["now"] == "id-모니터", L)
F.set("헤드셋", "모니터", "스피커@2", now="모니터"); check("다른 구멍에 다시 꽂아도(이름표가 바뀌어도) 돌아옴", wait(lambda: on("스피커@2"))); L = speaker.listing(); check("고른 것으로 보임", L["chosen"] == "id-스피커@2" and not L["missing"], L)
speaker.choose({}); check("기본 설정으로 되돌림", wait(lambda: on("모니터"))); assert speaker.listing()["chosen"] == "" and speaker.listing()["default"] == "모니터"

# 샘플레이트를 안 받는 장치
F.rates["옛것"] = (44100,); F.set("모니터", "옛것", now="옛것"); assert wait(lambda: on("옛것")); time.sleep(1); o = live()[0]; a, b = span(o); k = sum(len(y) for _, y in o.log) / 44100
check("샘플레이트가 다른 장치에서도 빠르기가 그대로", o.rate == 44100 and abs((b - a) - k) < .03 and p.playing, (o.rate, b - a, k)); z = np.concatenate([y for _, y in o.log]); check("이어 붙인 자리가 매끈함", np.abs(np.diff(z)).max() < 1e-5, np.abs(np.diff(z)).max())
F.set("모니터"); assert wait(lambda: on("모니터"))

# 두 곡이 겹치는 중에 새 장치: 둘 다 비켜 준 다음에만 PortAudio를 다시 켬
p.play(song2, 5000); p.plan_fade(song2, song, 5000); assert wait(lambda: p.state()["fading"], 8); n = F.starts; F.set("모니터", "이어폰", now="이어폰")
check("겹치는 두 곡이 같이 옮겨 감", wait(lambda: len(live()) == 2 and all(o.dev[0] == "이어폰" and o.log for o in live())) and F.starts == n + 1, [(o.dev, o.closed) for o in outs[-5:]]); assert wait(lambda: not p.state()["fading"], 8) and p.playing and not p.error

# 미리 풀어 둔 다음 곡이 스피커를 잡고 있을 때
p.play(song2, 1000); p.plan_fade(song2, song, 1000); assert wait(lambda: p._held and p._held.ready); n = F.starts; F.set("모니터", "이어폰", "스피커", now="스피커")
check("기다리는 다음 곡도 비켜 줌", wait(lambda: len(live()) == 2 and all(o.dev[0] == "스피커" for o in live())) and F.starts == n + 1); p.stop(); assert wait(lambda: not live())

# 비켜 주지 않는 스피커가 있으면 하던 대로 두고, 나중에 다시
p.play(song); assert wait(lambda: on("스피커")); stuck = speaker.Speaker(48000, 2048, 2); n = F.starts; F.set("모니터", "이어폰", "스피커", "새것", now="새것"); time.sleep(3.2)
check("못 옮기면 소리는 하던 데서 이어짐", F.starts == n and p.playing and any(o.dev[0] == "새것" or o.log for o in live()) and not p.error); stuck.close(); check("비면 그때 옮김", wait(lambda: on("새것"), 7)); p.stop()

# 같이 듣기를 받는 쪽: 끊긴 만큼 건너뛰어 시각을 맞춤
for again in range(3):          # 느린 시험 컴퓨터가 막 옮긴 순간에 멈칫하면 그만큼 어긋남(앱에서는 party.py가 조금씩 맞춤). 진짜로 못 맞추면 세 번 다 어긋남
    F.now = "새것"; v = p.cue(song, 0, 0.0, time.monotonic() + .2); assert wait(lambda: on("새것")); F.slow, F.now = .4, "모니터"; assert wait(lambda: on("모니터")); F.slow = 0; time.sleep(.3)          # 블루투스처럼 여는 데 오래 걸리는 장치로
    off = (time.monotonic() - v.when) - v.frames / v.rate; gap = live()[0].gap; print(f"     어긋난 만큼 {off:.3f}초, 시험 컴퓨터가 멈칫한 만큼 {gap:.3f}초"); ok = p.voice is v and abs(off - gap) < .15; p.stop(); wait(lambda: not live())
    if ok: break
check("같이 듣기: 옮긴 뒤에도 시각이 맞음", ok, off)

# 장치를 물어보다 오류가 나면 예전처럼 PortAudio의 기본 장치
real, F.devices = F.devices, lambda: 1 / 0; speaker.choose({}); p.play(song); check("물어볼 수 없어도 소리는 남", wait(lambda: len(live()) == 1 and len(live()[0].log) > 3) and p.playing); F.devices = real; p.quit()
check("스피커를 다 닫음, 어긋남 없음", not live() and not bad, bad)

# 윈도우: PortAudio의 번호와 온전한 이름
rows = [("MME", 0), ("MME", 2), ("MME", 2), ("MME", 2), ("DirectSound", 2)]
sd = types.SimpleNamespace(query_devices=lambda: [{"hostapi": i, "max_output_channels": c} for i, (_, c) in enumerate(rows)], query_hostapis=lambda i: {"name": rows[i][0]})
D = lambda num: speaker.Device("x", "x", num); check("윈도우: 고르는 장치 하나 뒤로 0번부터, 넘치면 새 장치", [speaker.Windows.index(None, sd, D(k), None) for k in (0, 1, 2)] == [2, 3, None])
full = "헤드셋(Example Sound 2.4 Wireless Headset)"; check("윈도우: 잘린 이름을 온전하게", speaker.whole(full[:31], "헤드셋", full[4:-1]) == full and speaker.whole("Speakers (Realtek(R) Audio)", "Speakers", "Realtek(R) Audio") == "Speakers (Realtek(R) Audio)" and speaker.whole("딴 이름", "a", "b") == "딴 이름")
# 앱: 고른 것을 기억하고, 없는 것은 거절
import asyncio, json
from karly_app.core import Core
async def app():
    c = Core(asyncio.get_running_loop()); F.set("헤드셋", "스피커", now="스피커"); r = await c.outputs(); check("앱: 목록", r["ok"] and [d["name"] for d in r["devices"]] == ["헤드셋", "스피커"] and r["default"] == "스피커" and r["now"] == "id-스피커" and not r["chosen"], r)
    r = await c.set_output("id-헤드셋"); check("앱: 고르면 기억함", r["chosen"] == r["now"] == "id-헤드셋" and c.settings.get("output") == {"id": "id-헤드셋", "name": "헤드셋"}, r)
    speaker.choose({}); Core(asyncio.get_running_loop()); check("앱: 껐다 켜도 그대로", speaker.wanted() == "id-헤드셋"); check("앱: 없는 장치는 거절", not (await c.set_output("id-없음"))["ok"] and speaker.wanted() == "id-헤드셋")
    r = await c.set_output(""); check("앱: 기본 설정으로", r["chosen"] == "" and c.settings.get("output") == {} and speaker.wanted() == "id-스피커"); speaker.system = None; check("앱: 못 보는 컴퓨터", not (await c.outputs())["ok"])
asyncio.run(app())
words = said.getvalue(); check("기록에 장치 이름이 없음", not any(w in words for w in ("헤드셋", "모니터", "블루투스", "이어폰")), words)
print("모두 통과")
