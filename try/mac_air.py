import sys, os, time, threading, tempfile, importlib
sys.path.insert(0, "."); H = tempfile.mkdtemp(); FAKE = open("tests/test_air.py", encoding="utf-8").read().split("FAKE = '''")[1].split("'''")[0].replace("\\\\n", "\\n")
open(H + "/sounddevice.py", "w", encoding="utf-8").write(FAKE); sys.path.insert(0, H)
import numpy as np, sounddevice as sd
from karly_app import voice
def show(name, x): x = np.sort(np.array(x) * 1000); print(f"{name}: 가운데 {x[len(x)//2]:.2f}ms 95% {x[int(len(x)*.95)]:.2f} 최대 {x[-1]:.2f}  ({len(x)}번)", flush=True)
a = []
for _ in range(300): t = time.monotonic(); time.sleep(.004); a.append(time.monotonic() - t)
show("4ms 자기", a)
v = voice.Voice(48000, 48000); x = np.zeros(256, np.float32) + .01; h, s = [], []
for air in (None, lambda *k: None):
    v.air = air; h.clear(); s.clear()
    for _ in range(1500): t = time.perf_counter(); v.hear(x); m = time.perf_counter(); v.say(256); s.append(time.perf_counter() - m); h.append(m - t)
    show(f"hear air={bool(air)}", h); show(f"say air={bool(air)}", s)
from collections import Counter
for switch in (.005, .0005):
    sys.setswitchinterval(switch)
    for air in (False, True):
        got = []; streams = []; init = sd.S.__init__
        def make(s, **k): init(s, **k); streams.append(s); s.at = time.monotonic()
        sd.S.__init__ = make; d = voice.Desk(lambda **k: got.append((time.monotonic(), k)), sd); d.look({}); print([k.get("kind") for _, k in got][:3], [k.get("why") for _, k in got if k.get("why")])
        d.want["air"] = air; d.open({"mic_id": 0, "out_id": 1}); threading.Thread(target=d.carry, daemon=True).start()
        at = lambda: [k["at"] - k["i"] / k["rate"] for _, k in got if k.get("kind") == "air"]; n0 = [(s.n, time.monotonic()) for s in streams]; time.sleep(6); n1 = [(s.n, time.monotonic()) for s in streams]
        print("바꾸는 틈", switch, "air", air, [(type(s).__name__, round((b[0] - a[0]) / 48000 / (b[1] - a[1]), 3)) for s, a, b in zip(streams, n0, n1)], Counter(k.get("kind") for _, k in got), "목소리 시각의 흔들림 ms", np.round((np.percentile(at(), [0, 5, 50, 95, 100]) - np.median(at())) * 1000, 1) if at() else "", "밀림 ms", [round((time.monotonic() - s.at - s.n / 48000) * 1000) for s in streams], flush=True)
        d.stop = True; d.close({}); sd.S.__init__ = init; time.sleep(.3)
os._exit(0)
