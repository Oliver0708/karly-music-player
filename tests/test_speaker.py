"""곡을 멈추고 옮길 때 스피커를 쓰는 스레드와 닫는 스레드가 같은지. (가짜 스피커, 인터넷 필요 없음)"""
import subprocess, sys, tempfile, threading, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
bad, streams = [], []

class Out:
    def __init__(self, **k): self.busy = False; self.closed = False; self.rate = k["samplerate"]; streams.append(self)
    def start(self): pass
    def write(self, a):
        if self.closed: bad.append("write after close"); raise RuntimeError("PaErrorCode -9986")
        self.busy = True; time.sleep(len(a) / self.rate); self.busy = False
        if self.closed: bad.append("closed while writing"); raise RuntimeError("PaErrorCode -9986")
    def stop(self): self._end()
    def abort(self): self._end()
    def _end(self):
        if self.busy: bad.append("stop while writing")
    def close(self): self._end(); self.closed = True
sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
from karly_app import speaker; speaker.system = None                 # 이 컴퓨터의 진짜 장치 목록은 안 봄(가짜 스피커에는 없는 것이라 소리 없이 지나감)
from karly_app.media import Track
from karly_app.player import LocalPlayer

f = tempfile.mkdtemp() + "/a.wav"
subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=4", f], check=True)
ends, errs = [], []
p = LocalPlayer(ends.append, on_error=errs.append)
t = Track(title="a", src=f, kind="file", duration_ms=4000)
p.play(t)
for i in range(25):
    time.sleep(.12); p.seek(i * 50) if i % 3 else (p.stop(), p.play(t))
p.seek(3300); t0 = time.time()
while (not ends or not all(s.closed for s in streams)) and time.time() - t0 < 15: time.sleep(.05)      # 느린 컴퓨터에서는 ffmpeg가 늦게 켜짐
took = time.time() - t0; time.sleep(.5)                     # 끝 알림이 두 번 오지 않는지 조금 더 봄
print("스피커", len(streams), "개, 어긋남", bad, "오류", errs, p.error, "끝", len(ends), f"{took:.1f}초")
assert streams and not bad and not errs and not p.error and len(ends) == 1 and all(s.closed for s in streams)
print("모두 통과")
