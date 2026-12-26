import subprocess, sys, time, os, json, base64
from pathlib import Path
app = Path(sys.argv[1]).absolute(); modes = sys.argv[2:]; NAME = "Karly Music Player"; exe = app/"Contents/MacOS"/NAME
LIB = Path.home()/"Library"; D = LIB/"Application Support/Karly"; D.mkdir(parents=True, exist_ok=True); (D/"access.json").write_text(json.dumps({"at": int(time.time()), "who": ""}))
LOG = LIB/"Logs/Karly/karly.log"
sh = lambda *a: (lambda r: (r.stdout + r.stderr).strip())(subprocess.run(a, capture_output=True, text=True, timeout=60))
def se(pid, what): return sh("osascript", "-e", f'tell application "System Events" to tell (first process whose unix id is {pid}) to {what}')
def look(pid): return se(pid, 'get {frontmost, name of windows, value of attribute "AXMinimized" of windows}')
def until(pid, sec=30):
    t = time.time()
    while time.time() - t < sec:
        x = look(pid)
        if ", false" in x: return f"나옴 {time.time()-t:.1f}초 | {x}"
        time.sleep(1)
    return f"안 나옴 {sec}초 | {x}"
def text(): subprocess.run(["open", "-a", "TextEdit"]); time.sleep(3); return sh("pgrep", "-x", "TextEdit")
def dock(): return "독 " + sh("ps", "-o", "pid=,state=,time=,%cpu=", "-p", sh("pgrep", "-x", "Dock") or "1")
print(sh("sw_vers", "-productVersion"), dock(), flush=True)
te = text()
subprocess.run(["open", "-a", "Finder"]); time.sleep(1)
print("비교: TextEdit 최소화", se(te, 'set value of attribute "AXMinimized" of window 1 to true')); time.sleep(4); print("  ", look(te))
subprocess.run(["open", "-a", "Finder"]); time.sleep(2); sh("open", "-a", "TextEdit"); print("  TextEdit를 다시 열면:", until(te), dock(), flush=True)
def start(quiet):
    LOG.unlink(missing_ok=True); subprocess.run(["open", *(["-g"] if quiet else []), str(app), *(["--args", "--with-discord"] if quiet else [])])
    for _ in range(120):
        time.sleep(.5); p = sh("pgrep", "-f", str(exe)).split()
        if p and LOG.exists() and "화면이 떴어요" in LOG.read_text(): break
    time.sleep(4); return p[0]
def end(pid): subprocess.run(["kill", "-9", pid]); time.sleep(1)
for r in range(2):
    text(); p = start(True); a = look(p); front = se(te, "get frontmost"); sh("open", str(app)); print(f"{r} 조용히 켠 뒤({a} | TextEdit 앞 {front}) 열면:", until(p), flush=True)
    if r == 0: sh("screencapture", "-x", "-t", "jpg", "a.jpg"); sh("sips", "-Z", "900", "a.jpg"); print("@@ a.jpg"); print(base64.b64encode(open("a.jpg", "rb").read()).decode()); print("@@ end", flush=True)
    end(p); text(); p = start(False); a = look(p); se(p, 'set value of attribute "AXMinimized" of window 1 to true'); time.sleep(4); b = look(p); text(); sh("open", str(app)); print(f"{r} 보통 켬({a}), 최소화({b}) 뒤 열면:", until(p), flush=True); end(p)
print(dock())
