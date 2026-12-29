"""배속 소리: 첫 박과 박자가 제자리인지, 음정이 맞는지, 1배속은 원음과 똑같은지. 가짜 스피커로 나온 소리를 잼. 인터넷은 안 씀."""
import asyncio, os, subprocess, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np
outs = []


class Out:
    latency = 0
    def __init__(s, **k): s.rate, s.got = k["samplerate"], []; outs.append(s)
    def start(s): pass
    def write(s, a): s.got.append(a[:, 0].copy()); time.sleep(len(a) / s.rate / 40)
    def stop(s): pass
    abort = close = stop


sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
from karly_app import speaker; speaker.system = None                 # 이 컴퓨터의 진짜 장치 목록은 안 봄(가짜 스피커에는 없는 것이라 소리 없이 지나감)
from karly_app import selftest, timeline
from karly_app.core import Core
from karly_app.media import Track, tool
from karly_app.player import LocalPlayer
from karly_app.timeline import Timeline, pack_speed, unpack_speed

AT, SEC = (0, 1.0, 3.3, 6.1), 8


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
def ff(*a, data=None): return subprocess.run([tool("ffmpeg"), "-loglevel", "error", "-y", *a], input=data, capture_output=True, check=True).stdout
def song(r):
    """440Hz 음에 짧은 북소리 넷(첫 박은 0초)."""
    t, x = np.arange(r * SEC) / r, np.zeros(r * SEC); x += .1 * np.sin(2 * np.pi * 440 * t); hit = np.interp(np.arange(r // 40) * 48000 / r, np.arange(1200), np.random.default_rng(3).standard_normal(1200)) * np.exp(-np.arange(r // 40) / r * 150) * .3
    for a in AT: x[int(a * r):int(a * r) + len(hit)] += hit
    f = os.path.join(H, f"{r}.wav"); ff("-f", "f32le", "-ar", str(r), "-ac", "1", "-i", "-", "-ac", "2", "-c:a", "pcm_f32le", f, data=x.astype(np.float32).tobytes()); return Track(str(r), src=f, sample_rate=r, duration_ms=SEC * 1000)


def heard(t, speed, keep):
    ends = []; p = LocalPlayer(ends.append, 1.0); p.speed, p.keep_pitch = speed, keep; p.play(t); e = time.monotonic() + 30
    while not ends and time.monotonic() < e: time.sleep(.02)
    assert ends; p.quit(); return np.concatenate(outs[-1].got), outs[-1].rate


def measure(y, r, speed):
    d, off = np.abs(np.diff(y, 2, prepend=[0, 0])), []
    for a in AT: i = max(0, int((a / speed - .1) * r)); w = d[i:i + r // 4]; off.append((i + int(np.argmax(w > w.max() * .3))) / r * 1000 - a / speed * 1000)
    z = y[int(1.4 / speed * r):int(3.0 / speed * r)]; hz = np.argmax(np.abs(np.fft.rfft(z * np.hanning(len(z)), 2 ** 20))) * r / 2 ** 20
    return max(map(abs, off)), hz, len(y) / r * 1000 - SEC * 1000 / speed


def main():
    selftest._speed(tool("ffmpeg"), {"check": True, "timeout": 60, "capture_output": True}); check("고음질 배속: 화음 사이가 깨끗함", True)
    A, B = song(48000), song(96000)
    for t, speeds in ((A, (.75, 1.35, 2.0)), (B, (.75, 2.0))):
        for v in speeds:
            for keep in (True, False):
                y, r = heard(t, v, keep); off, hz, more = measure(y, r, v)
                check(f"{r}Hz {v}배 {'음정 그대로' if keep else '음정도 같이'}: 첫 박, 박자, 음정, 길이", off < 4 and abs(hz - 440 * (1 if keep else v)) < 1.5 and -5 < more < 160, (off, hz, more))
    for keep in (True, False):
        y, r = heard(A, 1.0, keep); check("1배속은 원음과 한 점도 안 다름", np.array_equal(y, np.frombuffer(ff("-i", A.src, "-f", "f32le", "-"), np.float32).reshape(-1, 2)[:, 0]))
    can, timeline.can_fine = timeline.can_fine, lambda: False
    check("Rubber Band가 없는 ffmpeg이면 예전 방식으로", Timeline(0, 1.5).filters() == ["atempo=1.5"]); timeline.can_fine = can
    steps = [round(.75 + .05 * i, 2) for i in range(26)]
    check("같이 듣기로 보내는 배속: 모든 자리에서 음정 선택까지 그대로 전해짐", all(unpack_speed(pack_speed(v, k)) == (v, k or v == 1.0) and .5 <= pack_speed(v, k) <= 2 for v in steps for k in (True, False)))


async def app():
    core = Core(asyncio.get_running_loop()); await core.save_settings({"lyrics": False, "fade_s": 0}); await core.add_files([song(48000).src], True); p = core.player
    while not (p.voice and p.position_ms > 200): await asyncio.sleep(.02)
    v = p.voice; core.set_speed(1.0); await core.save_settings({"keep_pitch": False}); check("앱: 보통 빠르기에서 음정 선택을 바꿔도 소리가 안 끊김", p.voice is v)
    core.set_speed(1.25); v2 = p.voice; check("앱: 배속에 음정 선택이 걸림", v2 is not v and v2.line.speed == 1.25 and not v2.line.keep_pitch and not core.snapshot()["player"]["keep_pitch"])
    await core.save_settings({"keep_pitch": True}); check("앱: 배속 중에 음정 선택을 바꾸면 바로 걸림", p.voice is not v2 and p.voice.line.keep_pitch and p.voice.line.speed == 1.25); v3 = p.voice
    core.set_speed(1.25); check("앱: 같은 값이면 다시 틀지 않음", p.voice is v3); p.quit()


if __name__ == "__main__": main(); asyncio.run(app())
