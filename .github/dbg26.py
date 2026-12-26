import subprocess, sys, time, os, json, base64
from pathlib import Path
app = Path(sys.argv[1]).absolute(); q = sys.argv[2]; NAME = "Karly Music Player"; exe = app/"Contents/MacOS"/NAME
LIB = Path.home()/"Library"; D = LIB/"Application Support/Karly"; D.mkdir(parents=True, exist_ok=True); (D/"access.json").write_text(json.dumps({"at": int(time.time()), "who": ""}))
LOG = LIB/"Logs/Karly/karly.log"
sh = lambda *a: (lambda r: (r.stdout + r.stderr).strip())(subprocess.run(a, capture_output=True, text=True, timeout=60))
t0 = 0
def look(pid):
    a = time.time(); r = sh("osascript", "-e", f'tell application "System Events" to tell (first process whose unix id is {pid}) to get {{frontmost, name of windows, value of attribute "AXMinimized" of windows, subrole of windows}}')
    return f"{a-t0:5.1f}~{time.time()-t0:.1f}초 {r}"
def shot(n):
    sh("screencapture", "-x", "-t", "jpg", n); sh("sips", "-Z", "900", n); print("@@", n); print(base64.b64encode(open(n, "rb").read()).decode()); print("@@ end", flush=True)
for i in range(4):
    subprocess.run(["open", "-a", "TextEdit"]); time.sleep(3)
    subprocess.run(["open", "-g", str(app), "--args", q])
    for _ in range(120):
        time.sleep(.5); p = sh("pgrep", "-f", str(exe)).split()
        if p and LOG.exists() and "화면이 떴어요" in LOG.read_text(): break
    time.sleep(4); pid = p[0]; t0 = time.time()
    print(f"--- {i} 앱 {p}"); print("전 :", look(pid), flush=True)
    t0 = time.time(); r = sh("open", str(app)); print(f"open {time.time()-t0:.1f}초", r)
    n = 0
    while time.time() - t0 < 45:
        x = look(pid); print("뒤 :", x, flush=True); n += 1
        if n == 3 and i == 0: shot("a.jpg")
        if ", false, " in x and time.time() - t0 > 4: break
        time.sleep(1.5)
    if i == 0: shot("b.jpg")
    subprocess.run(["kill", "-9", *p]); time.sleep(1); LOG.unlink()
