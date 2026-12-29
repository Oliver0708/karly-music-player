"""묶은 앱이 스스로 바꾸는지(받기만 빼고 끝까지). 배포 전 검사로만 씀. Mac과 윈도우 둘 다.
  python packaging/check_update.py "설치된 앱" "새 zip"      앱: Mac은 .app, 윈도우는 설치 폴더
1) 바꾼 앱이 켜지지 않는 척: 쓰던 앱으로 되돌아가야 함   2) 제대로: 새 앱이 켜져야 함
둘 다 설정이 그대로이고 옆이나 캐시에 남는 것이 없어야 함. 끝나면 켜 둔 앱을 끔."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

MAC = sys.platform == "darwin"
sys.stdout.reconfigure(encoding="utf-8")                  # 윈도우의 기본 글자표로는 한글을 못 적음
app, zip_ = Path(sys.argv[1]).absolute(), Path(sys.argv[2]).absolute()
NAME = "Karly Music Player"
exe = app / "Contents/MacOS" / NAME if MAC else app / f"{NAME}.exe"
if MAC:
    LIB = Path.home() / "Library"
    DATA, CACHE, LOG = LIB / "Application Support/Karly", LIB / "Caches/Karly", LIB / "Logs/Karly/karly.log"
else:
    LOCAL = Path(os.environ["LOCALAPPDATA"])
    DATA, CACHE, LOG = Path(os.environ["APPDATA"]) / "Karly", LOCAL / "Karly/Cache", LOCAL / "Karly/Logs/karly.log"


def text(p):
    try:
        return p.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def pids():
    if MAC:
        return set(subprocess.run(["pgrep", "-f", str(exe)], capture_output=True, text=True).stdout.split())
    out = subprocess.run(["powershell", "-NoProfile", "-Command", f"Get-Process | Where-Object {{ $_.Path -eq '{exe}' }} | ForEach-Object {{ $_.Id }}"], capture_output=True, text=True).stdout
    return set(out.split())


def close():
    for p in pids():
        subprocess.run(["kill", "-9", p] if MAC else ["taskkill", "/F", "/T", "/PID", p], capture_output=True)
    for _ in range(50):
        if not pids():
            return
        time.sleep(0.2)


def left():
    side = app.parent.glob(f"{NAME}.karly-*")
    return [str(p) for p in [*side, CACHE / "update"] if p.exists()]


def one(title, args, want, changed):
    close()
    LOG.unlink(missing_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "settings.json").write_text(json.dumps({"volume": 0.33, "bg_color": "#123456", "bg_mode": "color"}), encoding="utf-8")
    (DATA / "queue.json").write_text(json.dumps({"songs": [{"id": "0123456789ab", "title": "a", "path": str(zip_)}, {"id": "0123456789ac", "title": "b", "path": str(zip_)}], "index": 0}), encoding="utf-8")
    (DATA / "place.json").write_text(json.dumps({"id": "0123456789ac", "pos": 4321}), encoding="utf-8")
    before, start = exe.stat().st_ino, time.time()
    p = subprocess.Popen([str(exe), "--swap-test", str(zip_), *args], cwd=str(app.parent))
    code, done = None, False
    while time.time() - start < 240:
        code = p.poll()                                  # 끝난 앱을 거둬야 도우미가 꺼진 줄 앎
        if code is not None and want in text(LOG) and not left():
            done = True
            break
        time.sleep(0.5)
    took = round(time.time() - start)
    time.sleep(2)
    running, now = pids(), exe.stat().st_ino if exe.exists() else None
    kept, songs, place = (json.loads(text(DATA / f"{n}.json") or "{}") for n in ("settings", "queue", "place"))
    log = text(LOG)
    bad = [w for w, ok in (("결과가 안 나옴", done), (f"앱 파일이 {'그대로' if changed else '바뀜'}", (now != before) == changed), ("앱이 안 켜져 있음", len(running) >= 1),
                           (f"처음 앱의 끝난 값 {code}", code == 0), ("설정이 달라짐", kept.get("volume") == 0.33 and kept.get("bg_color") == "#123456"),
                           ("대기열이나 듣던 자리가 달라짐", len(songs.get("songs", [])) == 2 and songs.get("index") == 1 and place.get("id") == "0123456789ac" and place.get("pos") == 4321),
                           (f"남은 것 {left()}", not left()), ("기록에 오류", " ERROR " not in log and "Traceback" not in log and " CRITICAL " not in log)) if not ok]
    print("실패" if bad else "통과", title, f"{took}초", *bad, flush=True)
    if bad:
        print(log[-6000:], "\n--- swap.log\n", text(CACHE / "update/swap.log")[-4000:], flush=True)
    return not bad


def quiet():
    """알아서 받아 둔 새 버전: 앱을 끄면 바뀌고, 숨은 채로 창이 뜨는지만 보고 끝나고, 다시 켜면 새 앱."""
    close()
    LOG.unlink(missing_ok=True)
    before, start = exe.stat().st_ino, time.time()
    p = subprocess.Popen([str(exe), "--swap-test", str(zip_), "--swap-quiet"], cwd=str(app.parent))
    code, res = None, {}
    while time.time() - start < 240 and not (code is not None and res and not app.with_name(f"{app.stem}.karly-old{app.suffix}" if MAC else f"{app.name}.karly-old").exists()):
        code = p.poll()
        try:
            res = json.loads(text(CACHE / "update/result.json") or "{}")
        except ValueError:
            pass
        time.sleep(0.5)
    time.sleep(2)
    shut, now, log = not pids(), exe.stat().st_ino if exe.exists() else None, text(LOG)
    again = subprocess.Popen([str(exe)], cwd=str(app.parent))
    end = time.time() + 90
    while time.time() < end and ("업데이트를 마쳤어요" not in text(LOG) or left()):
        time.sleep(0.5)
    bad = [w for w, good in ((f"끝난 값 {code}", code == 0), (f"결과 {res}", res.get("ok")), ("앱 파일이 그대로", now != before), ("끈 뒤에 앱이 떠 있음", shut),
                             ("숨은 채로 켜 보지 않음", "바꾼 앱의 창이 떴어요" in log), ("다시 켠 앱이 바뀐 것을 모름", "업데이트를 마쳤어요" in text(LOG)), (f"남은 것 {left()}", not left()),
                             ("기록에 오류", " ERROR " not in text(LOG) and "Traceback" not in text(LOG))) if not good]
    print("실패" if bad else "통과", "끈 뒤에 바꾸기", f"{round(time.time() - start)}초", *bad, flush=True)
    if bad:
        print(text(LOG)[-6000:], "\n--- swap.log\n", text(CACHE / "update/swap.log")[-4000:], flush=True)
    close()
    again.poll()
    return not bad


ok = [one("안 켜지는 새 앱이면 되돌리기", ["--swap-fail"], "되돌렸어요", False), one("새 앱으로 바꾸기", [], "업데이트를 마쳤어요", True), quiet()]
close()
print("RESULT", "OK" if all(ok) else "FAIL")
sys.exit(0 if all(ok) else 1)
