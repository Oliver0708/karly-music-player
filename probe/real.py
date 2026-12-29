"""묶은 앱으로: 옛 앱에서 새 앱으로 바꿀 때 Mac이 띄우는 알림, 로그인 항목, 꺼 둔 것, 되돌아가기. 빌드 컴퓨터에서만."""
import base64, json, os, plistlib, re, subprocess, sys, time
from pathlib import Path
AX, NEWAPP, OLDAPP = sys.argv[1:4]; NAME, L, U = "Karly Music Player", "com.karly.player.discord", os.getuid()
LIB = Path.home() / "Library"; DATA, LOG, PLIST = LIB / "Application Support/Karly", LIB / "Logs/Karly/karly.log", LIB / f"LaunchAgents/{L}.plist"; bad = []
def sh(*a, t=40):
    try: r = subprocess.run(a, capture_output=True, text=True, errors="replace", timeout=t)
    except subprocess.TimeoutExpired: return "(멈춤)"
    return (r.stdout + r.stderr).strip()
def check(n, ok, d=""):
    print("통과" if ok else "실패", n, "" if ok else d, flush=True); ok or bad.append(n)
def wait(f, s=40):
    end = time.time() + s
    while time.time() < end:
        if f(): return True
        time.sleep(.5)
    return False
log = lambda: LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() else ""
apps = lambda: sh("pgrep", "-f", "MacOS/[K]arly Music Player").split()
watch = lambda: sh("pgrep", "-f", "Application Support/[K]arly/").split()
def start(app):
    n = log().count("디스코드와 함께 열기:"); subprocess.Popen(["open", app]); ok = wait(lambda: log().count("디스코드와 함께 열기:") > n, 70); time.sleep(1); return ok
def quit_():
    sh("osascript", "-e", f'tell application "System Events" to tell (first process whose unix id is {(apps() or ["0"])[0]})\nset frontmost to true\ndelay 1\nkeystroke "q" using command down\nend tell'); return wait(lambda: not apps(), 25)
def state(when):
    b = [x for x in sh("sudo", "-n", "sfltool", "dumpbtm").split("\n #") if L in x]
    print(f"  {when}: 스크립트", sorted(p.name for p in DATA.iterdir() if p.name in (NAME, "Maru")) if DATA.exists() else "폴더 없음", "| plist", PLIST.exists(), "| 도는 감시", len(watch()), "|", *[" ".join(x.strip() for x in y.splitlines() if "  Name:" in x or "Disposition" in x) for y in b], sh(AX, "legacy", str(PLIST)), flush=True)
def notices():
    time.sleep(9); pid = (sh("pgrep", "-x", "NotificationCenter").split() or ["0"])[0]
    got = [x.split("|")[2].strip() for x in sh(AX, "dump", pid).splitlines() if x.strip().startswith("AXStaticText") and "background" in x]
    print("  떠 있는 알림:", got, flush=True); return got
def clear(): sh("killall", "NotificationCenter"); time.sleep(3)
def settings(name, press=False):
    sh("killall", "System Settings"); time.sleep(1); t = pid = ""
    for i in range(16):
        if i % 8 == 0: sh("open", "x-apple.systempreferences:com.apple.LoginItems-Settings.extension")
        time.sleep(2); pid = (sh("pgrep", "-x", "System Settings").split() or ["0"])[0]; t = sh(AX, "dump", pid)
        if name in t: break
    rows = [x.split("|")[2].strip() for x in t.splitlines() if "AXStaticText" in x and any(n in x for n in ("Maru", NAME))]
    print("  로그인 항목 줄:", rows, "" if rows else t[:600], flush=True)
    if press: print(sh(AX, "switch", pid, name)); time.sleep(4)
    return rows
def pic(name):
    sh("screencapture", "-x", "-t", "jpg", name + ".jpg"); sh("sips", "-Z", "1100", "-s", "formatOptions", "50", name + ".jpg")
    print("@@", name); print(base64.b64encode(Path(name + ".jpg").read_bytes()).decode()); print("@@ end", flush=True)

nc = "com.apple.notificationcenterui.agent"
sh("sh", "-c", f"launchctl enable gui/{U}/{nc}; launchctl bootstrap gui/{U} /System/Library/LaunchAgents/com.apple.notificationcenterui.plist; launchctl kickstart gui/{U}/{nc}")
DATA.mkdir(parents=True, exist_ok=True); (DATA / "settings.json").write_text('{"close_to": "quit", "auto_update": false}'); (DATA / "access.json").write_text(json.dumps({"at": int(time.time()), "who": ""}))
time.sleep(4); clear()
check("옛 앱(0.2.5)이 켜짐", start(OLDAPP)); state("옛 앱"); n = notices(); check("옛 앱: 옛 이름으로 알림", any(NAME in x for x in n), n)
[sh("kill", "-9", p) for p in apps()]; wait(lambda: not apps()); clear()
check("새 앱이 켜짐", start(NEWAPP)); state("새 앱"); n = notices(); pic("notice"); check("새 앱: Maru로 한 번 알림", len([x for x in n if "Maru" in x]) == 1 and not any(NAME in x for x in n), n)
for i in range(3):
    ok = quit_(); time.sleep(5); ok = ok and not watch() and start(NEWAPP) and len(watch()) == 1; check(f"껐다 켬 {i + 1}", ok)
n = notices(); check("세 번 껐다 켜도 알림이 더 안 뜸", len([x for x in n if "Maru" in x]) <= 1 and not any(NAME in x for x in n), n)
clear(); quit_(); start(NEWAPP); n = notices(); check("알림을 치운 뒤 껐다 켜도 새로 안 뜸", not [x for x in n if "Maru" in x], n)
r = settings("Maru", True); check("로그인 항목에 Maru 하나, 옛 이름은 없음", r == ["Maru"], r); state("Mac에서 끔"); pic("off")
check("Mac에서 끄면 감시가 멈춤", not watch() and "2" in sh(AX, "legacy", str(PLIST)))
quit_(); start(NEWAPP); time.sleep(3); state("끈 채로 다시 켬"); check("Mac에서 꺼 두면 앱을 다시 켜도 안 돎", not watch() and "Mac의 시스템 설정에서 꺼져" in log(), log()[-600:])
settings("Maru", True); state("Mac에서 다시 켬"); check("Mac에서 다시 켜면 돎", wait(lambda: len(watch()) == 1, 10)); quit_()
check("옛 버전으로 돌아가도 됨", start(OLDAPP) and len(watch()) == 1); state("돌아간 옛 앱"); quit_(); state("옛 앱을 끔")
check("다시 새 앱", start(NEWAPP) and len(watch()) == 1 and not (DATA / NAME).exists()); state("다시 새 앱"); quit_()
check("기록에 오류가 없음", not any(w in log() for w in (" ERROR ", "Traceback", "디스코드 감시:")), log()[-1500:])
sh("bash", "uninstall/uninstall_mac.sh", "--yes"); left = [str(p) for d in ("LaunchAgents", "Application Support", "Logs", "Caches") for p in (LIB / d).glob("*arly*")]
check("지우기 뒤에 남는 것이 없음", not left and not watch(), left); r = settings("Help"); check("로그인 항목에서도 사라짐", not r, r)
sh("killall", "System Settings"); print("RESULT", "FAIL" if bad else "OK", bad); sys.exit(1 if bad else 0)
