"""묶은 Mac 앱을 끌 때 '예기치 않게 종료'가 뜨지 않는지. 소리를 트는 중, 두 곡이 겹치는 중, 가만히 있을 때, Cmd+Q와 창 닫기로 꺼 봄.
  /usr/bin/python3 packaging/check_quit_mac.py "Karly Music Player.app"
끝난 값이 0이 아니거나 새 오류 기록(DiagnosticReports)이 생기면 멈춘 자리를 적고 실패."""
import glob
import json
import os
import subprocess
import sys
import tempfile
import time

app = os.path.abspath(sys.argv[1])
exe = os.path.join(app, "Contents/MacOS/Karly Music Player")
REPORTS = os.path.expanduser("~/Library/Logs/DiagnosticReports")
LOG = os.path.expanduser("~/Library/Logs/Karly/karly.log")
SE = 'tell application "System Events" to tell (first process whose unix id is {pid})\nset frontmost to true\ndelay 0.5\n{do}\nend tell'
HOW = {"cmdq": 'keystroke "q" using command down',
       "close": 'click (first button of window 1 whose subrole is "AXCloseButton")'}


def reports():
    return {f for f in glob.glob(REPORTS + "/**/*.ips", recursive=True) if "Karly" in os.path.basename(f)}


def explain(path):
    """멈춘 스레드가 어디서 멈췄는지."""
    text = open(path, encoding="utf-8", errors="replace").read()
    try:
        d = json.loads(text.split("\n", 1)[1])
    except ValueError:
        return text[:3000]
    images = d.get("usedImages", [])
    out = [f"exception {d.get('exception')}", f"termination {d.get('termination')}", f"asi {d.get('asi')}"]
    for i, t in enumerate(d.get("threads", [])):
        if t.get("triggered") or i == 0:
            out.append(f"--- thread {i} {t.get('name') or ''} {t.get('queue') or ''} {'(crashed)' if t.get('triggered') else ''}")
            for f in t.get("frames", [])[:22]:
                img = images[f["imageIndex"]].get("name", "?") if f.get("imageIndex", -1) < len(images) else "?"
                out.append(f"    {img}  {f.get('symbol', hex(f.get('imageOffset', 0)))}")
    return "\n".join(out)


SET = os.path.expanduser("~/Library/Application Support/Karly/settings.json")


def one(play, how):
    os.makedirs(os.path.dirname(SET), exist_ok=True)
    json.dump({"discord_start": False, "close_to": "quit" if how == "close" else ""}, open(SET, "w"))      # Cmd+Q는 물어보기로 두어도 안 물어야 함
    before = reports()
    if os.path.exists(LOG):
        os.remove(LOG)
    p = subprocess.Popen([exe] + ([f"--{play}-test", tone] if play else []), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    for _ in range(80):
        time.sleep(0.5)
        log = open(LOG, encoding="utf-8").read() if os.path.exists(LOG) else ""
        if "떴어요" in log and (not play or "시험 소리" in log):
            break
    time.sleep(0.5 if play == "fade" else 2)      # 겹치는 5초 안에 꺼야 함
    if p.poll() is not None:
        print("끄기 전에 이미 꺼짐", p.returncode, p.stdout.read().decode("utf-8", "replace")[-1500:])
        return False
    r = subprocess.run(["osascript", "-e", SE.format(pid=p.pid, do=HOW[how])], capture_output=True, text=True, timeout=30)
    try:
        code = p.wait(20)
    except subprocess.TimeoutExpired:
        p.kill()
        print("20초 안에 안 꺼짐:", r.stderr.strip())
        return False
    for i in range(5 if code == 0 else 60):            # 오류 기록은 한참 뒤에 써질 때가 있음
        time.sleep(1)
        if reports() - before:
            time.sleep(2)
            break
    new = reports() - before
    log = open(LOG, encoding="utf-8").read() if os.path.exists(LOG) else ""
    sound = next((x.split("시험 소리")[1].strip() for x in log.splitlines() if "시험 소리" in x), "")
    left = subprocess.run(["pgrep", "-f", app + "/.*ffmpeg"], capture_output=True, text=True).stdout.split()
    ok = code == 0 and not new and not left and "ERROR" not in log and "WARNING" not in log
    print("통과" if ok else "실패", f"{ {'play': '소리 트는 중', 'fade': '두 곡이 겹치는 중'}.get(play, '가만히') } {how}: 끝난 값 {code}, 오류 기록 {len(new)}, 남은 ffmpeg {len(left)} {sound}", flush=True)
    if not ok:
        print(p.stdout.read().decode("utf-8", "replace")[-1500:], log[-1500:])
        for f in new:
            print(os.path.basename(f) + "\n" + explain(f), flush=True)
    return ok


ff = next(f for f in glob.glob(app + "/Contents/**/bin/ffmpeg", recursive=True))
tone = os.path.join(tempfile.mkdtemp(), "tone.wav")
subprocess.run([ff, "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=120:r=48000", tone], check=True)
res = [one(play, how) for play, how in [("play", "cmdq"), ("play", "close"), ("", "cmdq"), ("", "close"), ("fade", "cmdq"), ("fade", "close"), ("play", "close")]]
print("RESULT", "OK" if all(res) else "FAIL")
sys.exit(0 if all(res) else 1)
