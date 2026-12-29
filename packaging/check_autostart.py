"""묶은 앱이 디스코드와 함께 열리는지 끝까지. 배포 전 검사로만 씀(Mac과 윈도우). 이 컴퓨터의 Karly 설정과 감시 기능을 지우므로 쓰던 컴퓨터에서 돌리지 말 것.
  python packaging/check_autostart.py "설치된 앱"      앱: Mac은 .app, 윈도우는 설치 폴더
가짜 디스코드(이름만 같고 아무것도 안 하는 프로그램)를 켜고 끄며 봄:
1) 직접 열면 감시가 생김  2) 켜져 있으면 또 안 열림  3) 죽어도 감시가 남고, 디스코드가 켜지면 창 없이 열림(하던 창이 그대로 앞에 있음)
4) 또 열면 그 창이 나옴  5) 로그아웃이면 감시가 남고, 다음에 켤 때 디스코드가 이미 떠 있어도 열림  6) 직접 끄면 바로 멈추고(윈도우는 지움, Mac은 쉬는 채로 둠) 다시 안 열림
7) 설정에서 꺼 두면 안 생김  8) Mac: 앱이 없어지면 감시만 스스로 사라짐. 감시가 쓰는 메모리와 CPU도 적음
9) Mac: 0.2.6까지의 옛 이름으로 넣은 것이 새 이름 하나로 바뀌고, 앱을 껐다 켜도 Mac이 새 항목으로 보지 않음"""
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MAC = sys.platform == "darwin"
sys.stdout.reconfigure(encoding="utf-8")                  # 윈도우의 기본 글자표로는 한글을 못 적음
app = Path(sys.argv[1]).absolute()
NAME, LABEL = "Karly Music Player", "com.karly.player.discord"
exe = app / "Contents/MacOS" / NAME if MAC else app / f"{NAME}.exe"
tmp = Path(tempfile.mkdtemp())
if MAC:
    LIB = Path.home() / "Library"
    DATA, LOG = LIB / "Application Support/Karly", LIB / "Logs/Karly/karly.log"
    SHOWN = json.loads((Path(__file__).resolve().parent.parent / "karly_app/name.json").read_text(encoding="utf-8"))["latin"]      # Mac의 알림과 로그인 항목에 보이는 이름
    PLIST, SCRIPT, OLD, ME = LIB / f"LaunchAgents/{LABEL}.plist", DATA / SHOWN, DATA / NAME, f"gui/{os.getuid()}/{LABEL}"
    DISCORD = tmp / "Discord"
    (tmp / "d.c").write_text("#include <unistd.h>\nint main(void){for(;;)pause();}\n")
    subprocess.run(["cc", str(tmp / "d.c"), "-o", str(DISCORD)], check=True)
else:
    import ctypes
    import winreg
    DATA, LOG = Path(os.environ["APPDATA"]) / "Karly", Path(os.environ["LOCALAPPDATA"]) / "Karly/Logs/karly.log"
    RUN, DISCORD = r"Software\Microsoft\Windows\CurrentVersion\Run", tmp / "Discord.exe"
    (tmp / "d.cs").write_text("class D{static void Main(){System.Threading.Thread.Sleep(-1);}}")
    subprocess.run([os.environ["SystemRoot"] + r"\Microsoft.NET\Framework64\v4.0.30319\csc.exe", "/nologo", "/target:winexe", f"/out:{DISCORD}", str(tmp / "d.cs")], check=True)
bad, discord = [], None


def sh(*a):
    return subprocess.run(a, capture_output=True, text=True, errors="replace", timeout=60).stdout.strip()


def ps(code):
    return sh("powershell", "-NoProfile", "-Command", code)


def log():
    try:
        return LOG.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def karly():
    if MAC:
        return sh("pgrep", "-f", f"{exe.parent}/[{exe.name[0]}]{exe.name[1:]}").split()      # 괄호: 이 pgrep의 명령줄이 감시의 pgrep에 앱으로 보여서, 때가 겹치면 감시가 앱을 안 열었음
    return ps(f"Get-CimInstance Win32_Process -Filter \"Name='{NAME}.exe'\" | Where-Object {{ $_.CommandLine -notlike '*--watch-discord*' }} | ForEach-Object {{ $_.ProcessId }}").split()


def watcher():
    if MAC:
        return sh("pgrep", "-f", str(SCRIPT)).split()
    return ps(f"Get-CimInstance Win32_Process -Filter \"Name='{NAME}.exe'\" | Where-Object {{ $_.CommandLine -like '*--watch-discord*' }} | ForEach-Object {{ $_.ProcessId }}").split()


def entry():
    if MAC:
        return PLIST.exists() and SCRIPT.exists()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            return "--watch-discord" in winreg.QueryValueEx(k, NAME)[0]
    except OSError:
        return False


def loaded():
    return subprocess.run(["launchctl", "print", ME], capture_output=True).returncode == 0


def btm(when, settle=0):
    """Mac이 적어 둔 이 항목들: [(이름, 번호, 켜고 끔과 알림)]. 번호(UUID)가 바뀌면 새 항목으로 본 것이라 또 알림. settle: Mac이 바뀐 것을 알아챌 때까지 기다림."""
    if not MAC:
        return []
    time.sleep(settle)
    got = []
    for block in sh("sudo", "-n", "sfltool", "dumpbtm").split("\n #"):
        if LABEL in block:
            row = dict(x.strip().split(": ", 1) for x in block.splitlines() if ": " in x)
            got.append((row.get("Name"), row.get("UUID"), row.get("Disposition")))
    print(f"  Mac의 백그라운드 항목({when}):", *(got or ["없음"]), flush=True)
    return got


def front():
    """맨 앞에 있는 프로그램."""
    if MAC:
        return sh("osascript", "-e", 'tell application "System Events" to get unix id of first process whose frontmost is true')
    pid = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.c_void_p(ctypes.windll.user32.GetForegroundWindow()), ctypes.byref(pid))
    return str(pid.value)


def shown(pid):
    """그 앱의 창이 화면에 보이는지(최소화했거나 숨었으면 아님)."""
    if MAC:
        return sh("osascript", "-e", f'tell application "System Events" to tell (first process whose unix id is {pid}) to get value of attribute "AXMinimized" of windows') == "false"
    return ps(f"(Get-Process -Id {pid}).MainWindowHandle") not in ("0", "")


def wait(what, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        if what():
            return True
        time.sleep(0.5)
    return False


def check(name, ok, detail=""):
    print("통과" if ok else "실패", name, detail if not ok else "", flush=True)
    if not ok:
        bad.append(name)


def disc(on):
    global discord
    if on:
        discord = subprocess.Popen([str(DISCORD)])
    elif discord:
        discord.kill()
        discord.wait()
        discord = None


def by_hand(*args):
    """사람이 여는 것처럼."""
    n = log().count("디스코드와 함께 열기:")
    subprocess.Popen(["open", str(app), *(["--args", *args] if args else [])] if MAC else [str(exe), *args])
    return wait(lambda: log().count("디스코드와 함께 열기:") > n, 60)


def kill():
    for p in karly():
        subprocess.run(["kill", "-9", p] if MAC else ["taskkill", "/F", "/PID", p], capture_output=True)
    wait(lambda: not karly())


def off():
    disc(False)
    time.sleep(22)                     # 감시가 꺼진 것으로 세는 데 15초


def cost(pid):
    """(메모리 MB, 30초 동안 쓴 CPU 초). Mac은 셸이 5초마다 부르는 작은 프로그램들까지."""
    if MAC:
        def cpu():
            total = 0.0
            for t in sh("ps", "-o", "time=", "-p", pid, "-S").split():
                for part in t.split(":"):
                    total = total * 60 + float(part)
            return total
        mb = float(sh("ps", "-o", "rss=", "-p", pid) or 0) / 1024
    else:
        def cpu():
            return float(ps(f"(Get-Process -Id {pid}).TotalProcessorTime.TotalSeconds").replace(",", ".") or 0)
        got = ps(f"$p = Get-Process -Id {pid}; \"$($p.WorkingSet64) $($p.PrivateMemorySize64)\"").split()
        print("  윈도우 감시: 지금 쓰는 메모리, 혼자 잡은 메모리(MB)", [round(int(x) / 1048576, 1) for x in got])
        mb = int(got[1]) / 1048576
    a = cpu()
    time.sleep(30)
    return round(mb, 1), round(cpu() - a, 3)


kill()
DATA.mkdir(parents=True, exist_ok=True)
(DATA / "settings.json").write_text(json.dumps({"volume": 0.33, "close_to": "quit"}), encoding="utf-8")     # 0.1.7이 저장한 것처럼 새 설정이 없음
(DATA / "access.json").write_text(json.dumps({"at": int(time.time()), "who": ""}), encoding="utf-8")     # 칼리가 한 번 확인한 사람처럼(확인된 적 없으면 감시를 안 넣음)
LOG.unlink(missing_ok=True)
check("1 직접 열면 감시가 생김", by_hand() and entry() and wait(lambda: len(watcher()) == 1), log()[-800:])
one = karly()
btm("넣은 뒤")
disc(True)
time.sleep(8)
check("2 켜져 있으면 또 안 열림", karly() == one and len(one) == 1, f"{one} {karly()}")
kill()
time.sleep(1)
check("3 앱이 죽어도 감시는 남음", entry() and len(watcher()) == 1)
off()
print("  감시가 쓰는 메모리(MB)와 30초 동안의 CPU(초):", *(cost(watcher()[0]) if watcher() else ["없음"]), flush=True)
if MAC:
    subprocess.run(["open", "-a", "TextEdit"])
    time.sleep(3)
was = front()
disc(True)
check("3 디스코드가 켜지면 열림", wait(lambda: len(karly()) == 1) and wait(lambda: log().count("디스코드와 함께 열기: 켬") == 2, 60), log()[-1500:])
time.sleep(4)
me = (karly() or ["0"])[0]
check("3 창이 화면에 없고 하던 창이 앞에 있음", not shown(me) and front() == was, f"보임 {shown(me)} 앞 {was} → {front()}")
subprocess.run(["open", str(app)] if MAC else [str(exe)], timeout=30)
asked = time.time()                    # macOS 26 인텔 빌드 컴퓨터는 처음 한 번 창이 나오는 데 10초를 넘기기도 함(다시 해 본 여섯 번 다 나옴). 걸린 시간을 적어 둠
check("4 또 열면 그 창이 나오고 앱은 하나", wait(lambda: shown(me), 40) and karly() == [me], f"{me} {karly()}")
print(f"  창이 나오기까지 {time.time() - asked:.1f}초", flush=True)
kill()
check("5 로그아웃하면 앱은 닫히고 감시는 남음", by_hand("--logout-test") and wait(lambda: not karly(), 30) and entry() and "그대로 둠" in log(), log()[-1500:])
# 다음에 컴퓨터를 켠 것처럼: 디스코드가 먼저 떠 있고 감시가 뒤에 켜짐
if MAC:
    subprocess.run(["launchctl", "kickstart", "-k", ME])
else:
    for p in watcher():
        subprocess.run(["taskkill", "/F", "/PID", p], capture_output=True)
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        subprocess.Popen(winreg.QueryValueEx(key, NAME)[0])
check("5 켤 때 디스코드가 이미 떠 있어도 열림", wait(lambda: len(karly()) == 1) and wait(lambda: log().count("디스코드와 함께 열기: 켬") == 4, 60), log()[-1500:])
time.sleep(3)
me = (karly() or ["0"])[0]
if MAC:
    subprocess.run(["osascript", "-e", f'tell application "System Events" to tell (first process whose unix id is {me})\nset frontmost to true\ndelay 1\nkeystroke "q" using command down\nend tell'], capture_output=True)
else:
    subprocess.run([str(exe)], timeout=30)
    wait(lambda: shown(me), 15)
    ps(f"$null = (Get-Process -Id {me}).CloseMainWindow()")
check("6 직접 끄면 감시도 바로 멈춤", wait(lambda: not karly(), 25) and wait(lambda: not watcher(), 5) and (entry() and not loaded() if MAC else not entry()), f"{karly()} {entry()} {watcher()} {log()[-800:]}")
if MAC:                                # 앱을 끈 채로 Mac을 다시 켠 것처럼: 한 번 돌고 바로 끝나야 함
    disc(True)
    subprocess.run(["launchctl", "bootstrap", ME.rsplit("/", 1)[0], str(PLIST)])
    time.sleep(8)
    check("6 앱을 끈 채로 Mac을 다시 켜도 감시가 안 돌고 앱도 안 열림", not watcher() and not karly() and entry())
    subprocess.run(["launchctl", "bootout", ME])
btm("끈 뒤")
off()
disc(True)
time.sleep(15)
check("6 그 뒤에는 디스코드를 켜도 안 열림", not karly())
kept = json.loads((DATA / "settings.json").read_text(encoding="utf-8"))
kept["discord_start"] = False
(DATA / "settings.json").write_text(json.dumps(kept), encoding="utf-8")
check("7 설정에서 꺼 두면 안 생김", kept.get("volume") == 0.33 and by_hand() and not entry() and not watcher())
kill()
if MAC:
    # 0.2.6이 넣어 두고 새 버전으로 바뀌는 중인 것처럼: 옛 이름의 감시가 돌고 있음
    (DATA / "settings.json").write_text('{"close_to": "quit"}', encoding="utf-8")
    OLD.write_text("#!/bin/sh\nwhile :; do sleep 5; done\n")
    OLD.chmod(0o755)
    PLIST.write_bytes(plistlib.dumps({"Label": LABEL, "ProgramArguments": [str(OLD)], "RunAtLoad": True, "ProcessType": "Background", "LimitLoadToSessionType": "Aqua"}))
    subprocess.run(["launchctl", "bootstrap", ME.rsplit("/", 1)[0], str(PLIST)])
    was = btm("옛 이름", 12)
    ok = by_hand() and entry()
    now = btm("새 이름", 12)
    check("9 옛 이름이 새 이름 하나로 바뀌고 옛 스크립트는 없음", ok and [x[0] for x in was] == [NAME] and [x[0] for x in now] == [SHOWN] and not OLD.exists() and not sh("pgrep", "-f", str(OLD)) and len(watcher()) == 1, f"{was} {now} {OLD.exists()}")
    for i in range(2):
        me = (karly() or ["0"])[0]
        subprocess.run(["osascript", "-e", f'tell application "System Events" to tell (first process whose unix id is {me})\nset frontmost to true\ndelay 1\nkeystroke "q" using command down\nend tell'], capture_output=True)
        shut = wait(lambda: not karly(), 25) and not loaded()
        time.sleep(6)
        check(f"9 껐다 켜면({i + 1}) 다시 돎", shut and by_hand() and wait(lambda: len(watcher()) == 1))
        again = btm(f"껐다 켠 뒤 {i + 1}", 12)
        check(f"9 껐다 켜도({i + 1}) Mac에는 같은 항목이라 또 알리지 않음", again and [x[:2] for x in again] == [x[:2] for x in now] and "not notified" not in again[0][2], f"{now} {again}")
    kill()
    away = app.with_name("치운 앱.app")
    app.rename(away)
    SCRIPT.write_text(SCRIPT.read_text(encoding="utf-8").replace("-ge 60 ]", "-ge 2 ]"), encoding="utf-8")       # 5분 대신 10초
    subprocess.run(["launchctl", "kickstart", "-k", ME])
    check("8 앱이 없어지면 감시만 스스로 사라짐", ok and wait(lambda: not PLIST.exists() and not SCRIPT.exists() and not watcher(), 25)
          and "Could not find" in subprocess.run(["launchctl", "print", ME], capture_output=True, text=True).stderr and (DATA / "settings.json").exists())
    away.rename(app)
disc(False)
text = log()
check("기록에 오류나 경고가 없음", not any(w in text for w in (" ERROR ", " CRITICAL ", "Traceback", "karly.native WARNING", "디스코드 감시:")), text[-3000:])
if MAC:                                # 쉬는 것과 옛 이름의 것이 함께 있어도 지우기 스크립트가 다 지우는지. 기록까지 지우므로 맨 끝에
    ok = by_hand() and entry()
    me = (karly() or ["0"])[0]
    subprocess.run(["osascript", "-e", f'tell application "System Events" to tell (first process whose unix id is {me})\nset frontmost to true\ndelay 1\nkeystroke "q" using command down\nend tell'], capture_output=True)
    ok = ok and wait(lambda: not karly(), 25) and entry()
    OLD.write_text("#!/bin/sh\n")
    subprocess.run(["bash", str(Path(__file__).resolve().parent.parent / "uninstall/uninstall_mac.sh"), "--yes"], capture_output=True)
    check("10 쉬는 채로 지우기 스크립트를 돌리면 남는 것이 없음", ok and not PLIST.exists() and not DATA.exists() and not loaded(), f"{PLIST.exists()} {DATA.exists()}")
print("RESULT", "FAIL" if bad else "OK")
sys.exit(1 if bad else 0)
