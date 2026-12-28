"""노래방 확인: 장치, 늦음, 다른 일이 바쁠 때 끊기는지"""
import json, subprocess, sys, threading, time, re, os
sys.stdout.reconfigure(encoding="utf-8")
import sounddevice as sd, voice
def busy(stop, k):
    def go():
        s = json.dumps([{"a": i, "b": str(i) * 9} for i in range(3000)])
        while not stop.is_set(): x = json.loads(s); sum(len(y["b"]) for y in x); json.dumps(x)
    for _ in range(k): threading.Thread(target=go, daemon=True).start()
def run(tag, load=0, sec=6, **kw):
    i, o = sd.default.device
    stop = threading.Event()
    try:
        with voice.Live(sd, i, o, **kw) as L:
            m = L.measure(4); busy(stop, load); g0 = L.v.ring.gaps; s0 = dict(L.status); L.v.worst = 0; time.sleep(sec)
            r = L.v.ring
            print("RUN", tag, json.dumps({**m, "gaps_then": r.gaps - g0, "margin_end": round(r.margin, 1), "in_flags": L.status["in"] - s0["in"], "out_flags": L.status["out"] - s0["out"], "worst_ms": round(L.v.worst * 1000, 1), "calls": L.v.calls, "frames_per_call": round(r.out / max(1, L.v.calls)), "mic_peak": round(L.v.mic, 4)}, ensure_ascii=False), flush=True)
    except Exception as e: print("RUN", tag, "안 됨:", type(e).__name__, e, flush=True)
    stop.set(); time.sleep(.3)
if len(sys.argv) > 1 and sys.argv[1] == "child": run("따로 뗀 프로그램에서(앱이 바쁨)", 0); sys.exit()
print(sd.get_portaudio_version()[1]); [print(" host", h["name"], h["default_input_device"], h["default_output_device"]) for h in sd.query_hostapis()]
for d in sd.query_devices(): print("  ", d["index"], d["name"], d["max_input_channels"], d["max_output_channels"], d["default_samplerate"], "lowlat", round(d["default_low_input_latency"] * 1000, 1), round(d["default_low_output_latency"] * 1000, 1))
print("ways", voice.ways(sd))
if any(d["max_input_channels"] for d in sd.query_devices()):
    run("한가할 때"); run("같은 프로그램이 바쁨 1", 1); run("같은 프로그램이 바쁨 3", 3)
    stop = threading.Event(); busy(stop, 3); subprocess.run([sys.executable, __file__, "child"]); stop.set()
