"""맥에서 알림 소리가 음악을 끊는지, 아니면 컴퓨터가 느린 것인지: 알림 있음/없음 × 보내는 소리 만들기 있음/없음. 가짜 스피커로 3초 동안 나온 소리(초)와 가장 긴 틈(초)."""
import os, subprocess, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); sys.stdout.reconfigure(line_buffering=True)
src = (Path(__file__).resolve().parent.parent / "tests/test_chime.py").read_text(encoding="utf-8")
head = src[:src.index("a = tone();")].replace("Path(__file__).resolve().parent.parent", repr(Path(__file__).resolve().parent.parent)[len("PosixPath("):-1])
head = head.replace("self.got.append(np.array(a));", "self.got.append(np.array(a)); self.at = getattr(self, 'at', []); self.at.append(now);")
exec(head)
core = types.SimpleNamespace(settings={"chat_sound": "mine", "chat_sound_vol": .4, "chat_sound_off": ""}, me={"user_id": "1"}); c = Chimer(core)
wav = tempfile.mkdtemp() + "/a.wav"; subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=220:r=48000:d=8", "-ac", "2", wav], check=True)
async def frames(): return [x async for x in encoder.opus_frames(Track(title="a", src=wav, kind="file", duration_ms=8000), 0.0, 96, -16)]
print("코어", os.cpu_count(), "짐", os.getloadavg())
for turn in range(3):
    for bell, enc in ((0, 0), (1, 0), (0, 1), (1, 1)):
        n0 = len(streams); p = LocalPlayer(lambda *a: None, on_error=print); p.play(Track(title="a", src=wav, kind="file", duration_ms=8000)); until(lambda: len(streams) > n0 and streams[n0].got); m = streams[n0]; m0 = sum(map(len, m.got)); t0 = time.monotonic(); rang = 0
        th = threading.Thread(target=lambda: asyncio.run(frames())) if enc else None; th and th.start(); steps = []; late = t0
        while time.monotonic() - t0 < 3:
            rang += bool(bell and c.ring()); time.sleep(.05); now = time.monotonic(); steps.append(now - late); late = now
        at = [t for t in m.at if t >= t0]; print(f"@ 알림 {bell} 만들기 {enc}: 나온 소리 {(sum(map(len, m.got)) - m0) / 48000:.2f} 가장 긴 틈 {max(b - a for a, b in zip(at, at[1:])):.2f} 울림 {rang} 0.05초 쉬기가 가장 늦은 것 {max(steps):.2f} 스피커 {len(streams) - n0}")
        th and th.join(); p.stop(); until(lambda: not c._busy.locked()); until(lambda: m.closed)
os._exit(0)
