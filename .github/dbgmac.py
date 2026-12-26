# 진짜 Mac처럼: 인터넷에서 받은 표시(quarantine)를 붙이고 풀어서 켜 봄
import subprocess, sys, time, uuid, shutil
from pathlib import Path
Z = Path(sys.argv[1]).absolute(); NAME = "Karly Music Player"; LIB = Path.home()/"Library"; LOG = LIB/"Logs/Karly/karly.log"
sh = lambda *a: (lambda r: f"{r.returncode} {(r.stdout + r.stderr).strip()}")(subprocess.run(a, capture_output=True, text=True, timeout=90))
W = Path.home()/"Downloads/시험 폴더"; W.mkdir(parents=True, exist_ok=True); z = W/Z.name; shutil.copy(Z, z)
Q = lambda f: f"{f};{int(time.time()):x};Safari;{uuid.uuid4()}"
print(sh("sw_vers", "-productVersion"), sh("spctl", "--status")); print(sh("xattr", "-w", "com.apple.quarantine", Q("0083"), str(z)))
print("푸는 중", sh("open", "-W", "-a", "Archive Utility", str(z))); time.sleep(5); apps = list(W.rglob(f"{NAME}.app")); print(apps)
if not apps: print(sh("ditto", "-x", "-k", str(z), str(W))); apps = list(W.rglob(f"{NAME}.app"))
app = apps[0]; print("앱의 표시:", sh("xattr", "-p", "com.apple.quarantine", str(app)), "안의 파일:", sh("xattr", "-p", "com.apple.quarantine", str(app/"Contents/MacOS"/NAME)))
def shot(): sh("screencapture", "-x", "-t", "jpg", "g.jpg"); sh("sips", "-Z", "900", "g.jpg"); import base64; print("@@ g.jpg"); print(base64.b64encode(open("g.jpg","rb").read()).decode()); print("@@ end")
def go(name, app):
    LOG.unlink(missing_ok=True); op = subprocess.Popen(["open", str(app)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); t = time.time(); p = ""
    while time.time() - t < 25:
        time.sleep(1); txt = LOG.read_text() if LOG.exists() else ""
        if "화면이 떴어요" in txt: break
    time.sleep(3); txt = LOG.read_text() if LOG.exists() else "(기록 없음)"; p = sh("pgrep", "-fl", "MacOS/" + NAME)
    r = "끝남 " + op.communicate()[0][:200] if op.poll() is not None else "묻는 창에서 기다림"
    print("===", name, "| open", r, "| 켜짐", p[:260], "| 떴음", "화면이 떴어요" in txt); print("\n".join(x for x in txt.splitlines() if "ERROR" in x or "디스코드와" in x or "WARN" in x)[-800:], flush=True)
    name == "받은 그대로" and shot(); sh("pkill", "CoreServicesUIAgent"); sh("pkill", "-9", "-f", "MacOS/" + NAME); op.kill(); time.sleep(2)
go("받은 그대로", app)
sh("pkill", "CoreServicesUIAgent")
for f in ("00c3", "01c3", "00e3"):
    print(f, sh("xattr", "-w", "com.apple.quarantine", Q(f), str(app))[:80]); go(f"'그래도 열기'를 누른 것처럼 {f}, 다운로드 폴더에서", app)
a = Path.home()/"Applications"; a.mkdir(exist_ok=True); sh("osascript", "-e", f'tell application "Finder" to move (POSIX file "{app}" as alias) to (POSIX file "{a}" as alias)'); b = a/f"{NAME}.app"; print("옮김", b.exists(), sh("xattr", "-p", "com.apple.quarantine", str(b)))
if not b.exists(): shutil.move(str(app), str(b))
go("응용 프로그램 폴더로 옮긴 뒤", b)
print(sh("/usr/bin/python3", "packaging/check_update.py", str(b), str(Z)))
