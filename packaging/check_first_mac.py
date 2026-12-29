"""Mac: 처음 켤 때의 물음(agree.py)과 '모두 지우고 닫기'. 빌드 컴퓨터에서만(진짜 설정 폴더와 휴지통을 씀).
  python3 packaging/check_first_mac.py "Karly Music Player.app"
가장 중요한 것: 전에 쓰던 사람은 무엇을 눌러도 앱, 설정, 플레이리스트가 그대로여야 함."""
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

if os.environ.get("GITHUB_ACTIONS") != "true":
    sys.exit("빌드 컴퓨터에서만 돌려요")
sys.stdout.reconfigure(encoding="utf-8")
src, NAME = Path(sys.argv[1]).absolute(), "Karly Music Player"
HOME, LIB = Path.home(), Path.home() / "Library"
APP, DATA, LOG = HOME / "Applications" / f"{NAME}.app", LIB / "Application Support/Karly", LIB / "Logs/Karly/karly.log"
bad = []


def check(name, ok, detail=""):
    print("통과" if ok else "실패", name, "" if ok else str(detail)[-3000:], flush=True)
    if not ok:
        bad.append(name)


def left():
    return subprocess.run(["find", str(LIB), "-iname", "*karly*", "-prune"], capture_output=True, text=True).stdout.split("\n")[:-1]


def trashed():
    return list((HOME / ".Trash").glob(f"{NAME}*"))


def fresh():
    for p in [*left(), APP, *trashed()]:
        subprocess.run(["rm", "-rf", str(p)])
    APP.parent.mkdir(exist_ok=True)
    subprocess.run(["ditto", str(src), str(APP)], check=True)


def run(*args, seconds=70):
    p = subprocess.Popen([str(APP / "Contents/MacOS" / NAME), *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        code = p.wait(seconds)
    except subprocess.TimeoutExpired:
        p.kill()
        code = "안 끝남"
    time.sleep(2)
    return code


def log():
    return LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() else ""


t = time.time()
fresh()
code = run("--first-test", "close")
check("답하지 않고 닫으면: 앱은 그대로, 켜면서 생긴 것은 없음", code == 0 and APP.exists() and not left() and not trashed(), f"{code} {left()} {log()}")
code = run("--first-test", "no")
check("동의 안 함: 앱은 휴지통으로, 남는 것이 없음", code == 0 and not APP.exists() and len(trashed()) == 1 and not left(), f"{code} {APP.exists()} {trashed()} {left()} {log()}")
fresh()
code = run("--first-test", "yes")
check("동의함: 앱은 그대로, 설정이 생김, 오류 없음", code == 0 and APP.exists() and (DATA / "settings.json").exists() and "처음 묻기: True" in log() and " ERROR " not in log() and "Traceback" not in log(), f"{code} {log()}")
code = run("--first-test", "no")
check("한 번 동의했으면 다시 묻지 않음", code == 0 and "처음 묻기: False" in log() and APP.exists() and (DATA / "settings.json").exists() and not trashed(), log())
fresh()
DATA.mkdir(parents=True)
mine = {"settings.json": '{"volume": 0.33, "bg_color": "#123456"}', "playlists.json": '{"내 것": 1}'}
for n, x in mine.items():
    (DATA / n).write_text(x, encoding="utf-8")
code = run("--first-test", "no")
check("0.2.1까지 쓰던 사람: 묻지 않고, 앱과 설정과 목록이 그대로", code == 0 and "처음 묻기: False" in log() and APP.exists() and not trashed() and '0.33' in (DATA / "settings.json").read_text() and (DATA / "playlists.json").read_text(encoding="utf-8") == mine["playlists.json"], log())
# 디스코드 감시가 옛 이름(0.2.6까지)으로 돌고 있을 때도 다 지워야 함
LABEL, PLIST = "com.karly.player.discord", LIB / "LaunchAgents/com.karly.player.discord.plist"
(DATA / "access.json").write_text("{}")
(DATA / NAME).write_text("#!/bin/sh\nwhile :; do sleep 5; done\n")
(DATA / NAME).chmod(0o755)
PLIST.parent.mkdir(exist_ok=True)
PLIST.write_bytes(plistlib.dumps({"Label": LABEL, "ProgramArguments": [str(DATA / NAME)], "RunAtLoad": True}))
subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(PLIST)])
code = run("--wipe-test")
check("모두 지우고 닫기: 앱은 휴지통으로, 남는 것이 없음", code == 0 and not APP.exists() and len(trashed()) == 1 and not left(), f"{code} {APP.exists()} {trashed()} {left()} {log()}")
check("모두 지우고 닫기: 디스코드 감시도 멈춤", subprocess.run(["launchctl", "print", f"gui/{os.getuid()}/{LABEL}"], capture_output=True).returncode != 0 and not subprocess.run(["pgrep", "-f", str(DATA)], capture_output=True).stdout)
for p in trashed():
    subprocess.run(["rm", "-rf", str(p)])
print(f"{time.time() - t:.0f}초\nRESULT", "FAIL" if bad else "OK")
sys.exit(1 if bad else 0)
