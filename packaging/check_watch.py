"""감시가 왜 가끔 앱을 안 여는지. python check_watch.py 앱 방식(old/new) 횟수"""
import os, subprocess, sys, tempfile, time
from pathlib import Path
app = Path(sys.argv[1]).absolute(); mode = sys.argv[2]; N = int(sys.argv[3]); NAME = "Karly Music Player"; exe = app / "Contents/MacOS" / NAME
LIB = Path.home() / "Library"; SCRIPT = LIB / "Application Support/Karly" / NAME; LOG = LIB / "Logs/Karly/karly.log"; ME = f"gui/{os.getuid()}/com.karly.player.discord"
tmp = Path(tempfile.mkdtemp()); D = tmp / "Discord"; (tmp / "d.c").write_text("#include <unistd.h>\nint main(void){for(;;)pause();}\n"); subprocess.run(["cc", str(tmp / "d.c"), "-o", str(D)], check=True)
W = Path("/tmp/w.log")
def sh(*a): return subprocess.run(a, capture_output=True, text=True, timeout=60).stdout.strip()
def karly(): return sh("pgrep", "-f", str(exe) if mode == "old" else f"{exe.parent}/[K]arly Music Player").split()
def kill():
    for p in karly(): subprocess.run(["kill", "-9", p], capture_output=True)
def log(): return LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() else ""
DATA = SCRIPT.parent; DATA.mkdir(parents=True, exist_ok=True); (DATA / "settings.json").write_text('{"volume": 0.33, "close_to": "quit"}'); (DATA / "access.json").write_text('{"at": %d, "who": ""}' % time.time())
subprocess.run(["open", str(app)]); end = time.time() + 60
while time.time() < end and "디스코드와 함께 열기" not in log(): time.sleep(.5)
time.sleep(3); kill(); s = SCRIPT.read_text()
new = s.replace('karly || open -g "$app"', '{ date +%T; pgrep -U "$uid" -lf "/Contents/MacOS/Karly Music Player" && echo "이미 떠 있다고 봄"; } >>/tmp/w.log 2>&1\n      karly || open -g "$app"')
i = new.index('karly || open -g "$app"'); j = new.index("\n", i); new = new[:j] + ' >>/tmp/w.log 2>&1; echo "open 끝 $?" >>/tmp/w.log' + new[j:]
while not SCRIPT.exists(): time.sleep(.2)
print(new[new.index("if discord"):new.index("elif [")], flush=True); bad = 0
for k in range(N):
    SCRIPT.write_text(new); W.unlink(missing_ok=True); subprocess.run(["launchctl", "kickstart", "-k", ME]); time.sleep(6 + k % 5); d = subprocess.Popen([str(D)]); t0 = time.time(); up = False
    while time.time() - t0 < 25:
        if karly(): up = True; break
        time.sleep(.5)
    print(k + 1, "열림" if up else "안 열림", f"{time.time() - t0:.1f}초", flush=True)
    if not up:
        bad += 1; print(W.read_text() if W.exists() else "감시가 디스코드를 못 봄", sh("ps", "-axo", "pid,etime,args", "-ww").count("Karly"), sh("sh", "-c", "ps -axww -o pid,etime,stat,args | grep -i 'karly\\|discord\\|open ' | grep -v grep"), sep="\n", flush=True)
        r = subprocess.run(["log", "show", "--last", "40s", "--style", "compact", "--predicate", 'process == "open" or process == "lsd" or (process == "launchservicesd" and eventMessage contains "arly")'], capture_output=True, text=True); print("\n".join(x[:230] for x in r.stdout.splitlines()[-25:]), flush=True)
    time.sleep(3); kill(); d.kill(); d.wait(); time.sleep(1)
print("안 열린 횟수", bad, "/", N, mode)
