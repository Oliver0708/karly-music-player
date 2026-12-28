"""진짜 장치로 4분: 앱의 재생 위치가 실제로 흐른 시간과 나란히 가는지, 스피커가 받아 간 샘플 수와도."""
import os, sys, subprocess, tempfile, time
os.environ["KARLY_HOME"] = D = tempfile.mkdtemp(); sys.path.insert(0, "old")
import numpy as np
from karly_app import media, player, speaker
print(sys.platform, [d.num for d in speaker.system.devices()], "기본", speaker.system.default())
for rate in (44100, 48000):
    f = os.path.join(D, f"{rate}.wav"); subprocess.run([media.tool("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f=440:r={rate}:d=130", "-ac", "2", f], check=True)
    pl = player.LocalPlayer(lambda t: None, 0.05); pl.play(media.probe_file(f)); t0 = time.monotonic()
    while pl.position_ms < 500 and time.monotonic() - t0 < 10: time.sleep(.01)
    rows = []; end = time.monotonic() + 118; pause = time.monotonic() + 40; paused = 0.0
    while time.monotonic() < end and pl.playing:
        v = pl.voice
        if pause and time.monotonic() > pause: a = time.monotonic(); pl.pause(); time.sleep(2); pl.resume(); time.sleep(.3); paused = 2.0; pause = 0; mark = len(rows)
        rows.append((time.monotonic(), v.heard_ms, v.latency_ms)); time.sleep(.05)
    r = np.array(rows); gap = r[:, 1] - (r[:, 0] - r[0, 0]) * 1000; a, b, c = gap[:200], gap[mark:mark + 200], gap[-200:]
    print(f"{rate}Hz 무음시계 {pl.null_output} 장치지연 {r[-1,2]:.0f}ms | 처음 {np.median(a):+.0f} 멈췄다튼뒤 {np.median(b):+.0f} 끝 {np.median(c):+.0f}ms → 뒤 80초 동안 밀린 것 {np.median(c)-np.median(b):+.1f}ms, 흔들림 {np.percentile(np.abs(gap[mark:]-np.median(gap[mark:])),99):.0f}ms", flush=True); pl.stop(); time.sleep(.5)
os._exit(0)
