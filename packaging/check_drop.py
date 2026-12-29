"""파일을 앱의 도구 화면에 진짜 마우스로 끌어다 놓고, 앱이 받아 새 파일을 만드는지. 우클릭 메뉴도 같이. 배포 전 검사로만 씀.
  python packaging/check_drop.py "앱 실행 파일"(또는 src) [화면 사진 앞글자]
앱 안쪽은 karly_app/selftest.py drops(). 앱 설정은 임시 폴더에 두고, FAIL이 하나라도 있으면 1. 진짜 마우스를 움직이므로 쓰는 컴퓨터에서는 돌리지 말 것."""
import base64, json, math, os, struct, subprocess, sys, tempfile, time, unicodedata, wave
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
WIN, bad, home, shots = sys.platform == "win32", [], Path(tempfile.mkdtemp()), sys.argv[2] if len(sys.argv) > 2 else ""
sounds = home / "소리"; sounds.mkdir(); (sounds / "폴더 하나").mkdir(); names = ["한글 이름 (1) 🌙.wav", "100%25 a+b #1 & 'x'.wav", "폴더 하나/안.wav"]
for n in names:
    with wave.open(str(sounds / n), "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"".join(struct.pack("<hh", *[int(9000 * math.sin(i * .06))] * 2) for i in range(48000)))
files = [sounds / names[0], sounds / names[1], sounds / "폴더 하나"]
(home / "data").mkdir(); (home / "data/settings.json").write_text(json.dumps({"discord_start": False, "auto_update": False, "close_to": "quit", "tools_dir": str(home / "나온 것")})); (home / "나온 것").mkdir()
out = home / "r.txt"; env = {**os.environ, "KARLY_HOME": str(home), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}


def step(name, ok, more=""):
    print("OK  " if ok else "FAIL", name, more if not ok else "", flush=True); bad.extend([] if ok else [name])


def shot(name):
    if not shots: return
    if WIN: subprocess.run(["powershell", "-Command", f"Add-Type -AssemblyName System.Windows.Forms,System.Drawing;$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds;$m=New-Object Drawing.Bitmap $b.Width,$b.Height;[Drawing.Graphics]::FromImage($m).CopyFromScreen(0,0,0,0,$m.Size);$m.Save('{shots}{name}.png')"], timeout=30)
    else: subprocess.run(["screencapture", "-x", f"{shots}{name}.png"], timeout=30)


CLIP = "가나 b1 🌙"


def right(x, y, left=False):
    if WIN:
        import ctypes
        u = ctypes.windll.user32; ctypes.windll.shcore.SetProcessDpiAwareness(2); u.SetCursorPos(x, y); u.mouse_event(1, 0, 0, 0, 0); time.sleep(.3); u.mouse_event(2 if left else 8, 0, 0, 0, 0); u.mouse_event(4 if left else 16, 0, 0, 0, 0)
    else:
        import Quartz as Q
        for kind in ((5, 1, 2) if left else (5, 3, 4)): e = Q.CGEventCreateMouseEvent(None, kind, (x, y), 0 if left else 1); Q.CGEventSetIntegerValueField(e, Q.kCGMouseEventClickState, kind != 5); Q.CGEventPost(Q.kCGHIDEventTap, e); time.sleep(.2)


def key(code):
    """진짜 키 하나를 눌렀다 뗌."""
    if WIN:
        import ctypes
        for up in (0, 2): ctypes.windll.user32.keybd_event(code, 0, up | (1 if code == 0x2E else 0), 0); time.sleep(.03)
    else:
        import Quartz as Q
        for down in (True, False): Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateKeyboardEvent(None, code, down)); time.sleep(.03)


if WIN:                                             # 시험용 윈도우는 움직임이 꺼져 있음(앱은 그 설정을 따름): 켜고 봄
    import ctypes
    ctypes.windll.user32.SystemParametersInfoW(0x1043, 0, ctypes.c_void_p(1), 2)
p = subprocess.Popen([*([sys.executable, "-m", "karly_app"] if sys.argv[1] == "src" else [sys.argv[1]]), "--drop-test", str(out)], env=env)
seen, end, said = 0, time.time() + 200, {}
while time.time() < end and (p.poll() is None or out.exists() and len(out.read_text("utf-8").splitlines()) > seen):
    time.sleep(.2)
    try: lines = out.read_text("utf-8").splitlines()
    except OSError: continue
    for l in lines[seen:]:
        seen += 1; print(l, flush=True); k, _, v = l.partition(" "); k = f"{k} {v.split()[0]}" if k in ("MENU", "LEFT") else k; v = v.split(" ", 1)[1] if k.startswith(("MENU", "LEFT")) else v; said[k] = v
        if k in ("DROP", "FIELD", "ROW", "PASTE", "CLICK", "KEYROW") and v == "null": step(f"{k}: 자리를 찾음", False); continue
        if k == "DROP":
            x, y, z = json.loads(v); x, y = (round(x * z), round(y * z)) if WIN else (x, y)
            r = subprocess.run([sys.executable, str(Path(__file__).with_name("drag_files.py")), str(x), str(y), *map(str, files)], capture_output=True, encoding="utf-8", errors="replace", timeout=60, env={**env, **({} if WIN or not shots else {"DRAG_SHOT": f"screencapture -x '{shots}drag.png'"})}); print("끌기:", r.returncode, r.stdout.strip(), r.stderr[-800:], flush=True)
        if k == "PASTE": subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" + base64.b64encode(CLIP.encode()).decode() + "')))"] if WIN else ["pbcopy"], input=None if WIN else CLIP.encode(), env={**env, "LANG": "en_US.UTF-8"}, timeout=60)
        if k == "KEY":                              # 지우기 키를 세 번 우다다. 윈도우의 Backspace는 아무 일도 없어야 함. 맥은 지우기 키(51)와 앞으로 지우기(117)
            what = v.split()[0]; shot("key-" + what.lower())
            for c in ([0x08] if WIN else []) + [0x2E if WIN else 51 if what == "OPEN" else 117] * 3: key(c); time.sleep(.12)
        if k in ("FIELD", "ROW", "PASTE", "CLICK", "KEYROW"):
            x, y, z = json.loads(v); right(*((round(x * z), round(y * z)) if WIN else (x, y)), left=k in ("CLICK", "KEYROW")); time.sleep(1.5 if k != "PASTE" else .5); shot(k.lower())
if p.poll() is None: p.wait(20) if "END" in said else p.kill()
nfc = lambda s: unicodedata.normalize("NFC", s)
got = [nfc(os.path.normpath(x)) for x in json.loads(said.get("GOT", "[]"))]; step("놓은 파일의 자리가 그대로 옴", got == [nfc(os.path.normpath(str(f))) for f in files], got)
step("화면이 파일로 넘어가지 않음", said.get("STILL") == '["tools", true]', said.get("STILL")); step("폴더 안의 것까지 세 개", len(json.loads(said.get("ADD", "{}")).get("ids", [])) == 3, said.get("ADD")); step("OGG, M4A, AIFF, MP3로 세 개씩", said.get("MADE") == " ".join(["ok"] * 12), said.get("MADE"))
made = sorted(nfc(x.name) for x in (home / "나온 것").iterdir()); step("새 파일 열둘, 반쪽 없음", len(made) == 12 and not any("karly-part" in x for x in made), made)
n, items = json.loads(said.get("MENU FIELD", "[-1,[]]")); step("글 칸의 우클릭: 앱의 메뉴에 붙여넣기", n == 1 and "붙여넣기" in items, (n, items)); step("붙여넣기를 누르면 복사해 둔 글이 들어감", json.loads(said.get("PASTED", "null")) == CLIP, said.get("PASTED"))
n, items = json.loads(said.get("MENU ROW", "[-1,[]]")); step("곡 줄의 우클릭: 앱의 메뉴 하나", n == 1 and len(items) >= 1, (n, items)); g = json.loads(said.get("PANE", "{}")); step("채팅은 오른쪽 끝에서 나오고(움직임을 줄인 컴퓨터면 바로), 24번 눌러도 깨끗함", "level" in g and g.get("first", 0) >= g.get("end", 9e9) - (60 if g["level"] else 320) and g.get("shut") and not g.get("css") and not g.get("ghost") and not g.get("live") and "out" not in g.get("cls", "out"), g); step("오류 없이 끝남", p.returncode == 0, p.returncode)
step("지우기 키: 펼친 한 곡만 빠짐", len(json.loads(said.get("LEFT OPEN", "[]"))) == 3, said.get("LEFT OPEN")); step("지우기 키: 고른 두 곡만 빠짐", len(json.loads(said.get("LEFT PICKED", "[]"))) == 1, said.get("LEFT PICKED"))
log = next(iter(home.rglob("karly.log")), None); text = log.read_text("utf-8", "replace") if log else ""; step("기록에 오류 없음", " ERROR " not in text and "Traceback" not in text, text[-2500:])
sys.exit(1 if bad else 0)
