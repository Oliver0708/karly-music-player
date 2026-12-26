import subprocess, sys, time, os, json
from pathlib import Path
app = Path(sys.argv[1]).absolute(); q = sys.argv[2]; NAME = "Karly Music Player"; exe = app/"Contents/MacOS"/NAME
LIB = Path.home()/"Library"; D = LIB/"Application Support/Karly"; D.mkdir(parents=True, exist_ok=True); (D/"access.json").write_text(json.dumps({"at": int(time.time()), "who": ""}))
sh = lambda *a: (lambda r: (r.stdout + r.stderr).strip())(subprocess.run(a, capture_output=True, text=True, timeout=60))
def look(pid):
    return sh("osascript", "-e", f'tell application "System Events" to tell (first process whose unix id is {pid}) to get {{frontmost, visible, name of windows, value of attribute "AXMinimized" of windows, subrole of windows, position of windows}}')
for i in range(6):
    subprocess.run(["open", "-g", str(app), "--args", q])
    for _ in range(60):
        time.sleep(.5); p = sh("pgrep", "-f", str(exe)).split()
        if p and "화면이 떴어요" in (LIB/"Logs/Karly/karly.log").read_text() if (LIB/"Logs/Karly/karly.log").exists() else 0: break
    wait = [4, 4, 1, 0.2, 8, 4][i]; time.sleep(wait); pid = p[0]
    print(f"--- {i} 기다림 {wait}초 앱 {p}"); print("전 :", look(pid), flush=True)
    t = time.time(); print("open:", sh("open", str(app)))
    for w in (0.5, 1, 2, 4, 8):
        time.sleep(w); print(f"뒤 {time.time()-t:.1f}:", look(pid), flush=True)
    if i == 5: sh("screencapture", "-x", "dbg.png")
    print("다시 open:", sh("open", str(app))); time.sleep(3); print("뒤:", look(pid), flush=True)
    subprocess.run(["kill", "-9", *p]); time.sleep(1); (LIB/"Logs/Karly/karly.log").rename(LIB/f"Logs/Karly/k{i}.log")
print((LIB/"Logs/Karly/k5.log").read_text()[-3000:])
