"""테마 파일을 진짜 앱 창에서: 진짜 저장 창에 저장하고, 진짜 마우스로 끌어다 놓고, 진짜 고르기 창에서 골라서 엶. 배포 전 검사로만 씀. 칼리와 진짜 설정은 안 건드림.
  python packaging/check_theme_file.py 사진폴더      FAIL이 하나라도 있으면 1.
마우스와 자판을 움직이고 복사해 둔 글을 바꾸므로 쓰는 컴퓨터에서는 돌리지 말 것."""
import base64, faulthandler, json, os, subprocess, sys, tempfile, threading, time, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
out = Path(sys.argv[1]).absolute(); out.mkdir(parents=True, exist_ok=True)
H, WIN = tempfile.mkdtemp(), sys.platform == "win32"
os.environ["KARLY_HOME"], os.environ["KARLY_TOKEN_FILE"] = H, os.path.join(H, "tok")
(Path(H) / "data").mkdir(); (Path(H) / "data/settings.json").write_text(json.dumps({"discord_start": False, "auto_update": False, "close_to": "quit", "chat_tip": False, "now_asked": True}))
import webview                                                         # noqa: E402
from karly_app import core as kcore, main, media, presence, server, themes, tools     # noqa: E402

presence.near = lambda: False
cores, wins, servers, bad, said = [], [], [], [], {}
init, make, sinit = kcore.Core.__init__, webview.create_window, server.UIServer.__init__
kcore.Core.__init__ = lambda s, *a, **k: (init(s, *a, **k), cores.append(s))[0]
server.UIServer.__init__ = lambda s, *a, **k: (sinit(s, *a, **k), servers.append(s))[0]


def create(*a, **k):
    w = make(*a, **k); wins.append(w)
    w.events.loaded += lambda: threading.Thread(target=go, daemon=True).start() if not hasattr(w, "began") and not setattr(w, "began", 1) else None
    return w


async def tab_say(self, name, value=None):
    said[name] = value
    return {}


webview.create_window, kcore.Core.tab_say = create, tab_say
server.METHODS.add("tab_say")


def step(name, ok, more=""):
    print("OK  " if ok else "FAIL", name, "" if ok else more, flush=True)
    if not ok: bad.append(name)


def mouse(kind, x, y):
    """0 옮기기, 1 누르기, 3 떼기."""
    if WIN:
        import ctypes
        ctypes.windll.user32.SetCursorPos(round(x), round(y)); ctypes.windll.user32.mouse_event((1, 2, 1, 4)[kind], 0, 0, 0, 0)
    else:
        import Quartz as Q
        Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateMouseEvent(None, (5, 1, 6, 2)[kind], (x, y), 0))


def key(win, mac, *hold):
    """진짜 키 하나. hold: ctrl(맥은 cmd), shift."""
    if WIN:
        import ctypes
        k = ctypes.windll.user32.keybd_event; mods = [{"ctrl": 0x11, "shift": 0x10}[h] for h in hold]
        for m in mods: k(m, 0, 0, 0)
        k(win, 0, 0, 0); time.sleep(.05); k(win, 0, 2, 0)
        for m in mods: k(m, 0, 2, 0)
    else:
        import Quartz as Q
        for down in (True, False):
            e = Q.CGEventCreateKeyboardEvent(None, mac, down); Q.CGEventSetFlags(e, sum({"ctrl": Q.kCGEventFlagMaskCommand, "shift": Q.kCGEventFlagMaskShift}[h] for h in hold)); Q.CGEventPost(Q.kCGHIDEventTap, e); time.sleep(.05)
    time.sleep(.2)


ENTER, PASTE = (0x0D, 36), (0x56, 9, "ctrl")


def go():
    try:
        look(wins[0], cores[0])
    except Exception as e:
        import traceback; traceback.print_exc(); bad.append(str(e))
    log = next(Path(H).rglob("karly.log"), None); lines = [l for l in log.read_text(encoding="utf-8", errors="replace").splitlines() if " ERROR " in l or "Traceback" in l] if log else ["기록 없음"]
    step("앱 기록에 오류 없음", not lines, lines[:5])
    print("모두 통과" if not bad else f"안 된 것: {bad}", flush=True); os._exit(1 if bad else 0)


def look(w, c):
    faulthandler.dump_traceback_later(400, exit=True)

    def js(code, wait=20):
        said.pop("v", None)
        w.run_js(f"(async()=>{{let v; try {{ v = await ({code}); }} catch (e) {{ v = '오류 ' + e; }} call('tab_say', {{name: 'v', value: v ?? null}}); }})()")
        end = time.time() + wait
        while "v" not in said and time.time() < end: time.sleep(.02)
        return said.get("v", "답 없음")

    def until(code, wait=12):
        end = time.time() + wait
        while time.time() < end:
            if js(code) is True: return True
            time.sleep(.2)
        return False

    def shot(name):
        time.sleep(.6); f = str(out / f"{name}.jpg")
        if WIN:
            from PIL import ImageGrab
            ImageGrab.grab().convert("RGB").save(f, quality=80)
        else:
            subprocess.run(["screencapture", "-x", "-t", "jpg", f], check=True)

    def front():
        if WIN: import ctypes; ctypes.windll.user32.SetForegroundWindow(w.native.Handle.ToInt64())
        else: subprocess.run(["osascript", "-e", f'tell application "System Events" to set frontmost of (first process whose unix id is {os.getpid()}) to true'], timeout=20, capture_output=True)
        time.sleep(.5)

    w.run_js("window.BAD=[];addEventListener('error',e=>BAD.push(e.message));addEventListener('unhandledrejection',e=>BAD.push(String(e.reason)));addEventListener('mousemove',e=>window.AT=[e.clientX,e.clientY])")
    w.move(200, 30); time.sleep(2); c.loop.call_soon_threadsafe(c.access._set, "ok"); w.resize(1000, 720); time.sleep(1); front()
    pic = Path(H) / "p.jpg"; subprocess.run([media.tool("ffmpeg"), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "mandelbrot=s=2560x1440", "-frames:v", "1", "-q:v", "6", str(pic)], check=True); b64 = base64.b64encode(pic.read_bytes()).decode()
    js(f"useImage(new File([Uint8Array.from(atob('{b64}'),c=>c.charCodeAt(0))],'p.jpg',{{type:'image/jpeg'}}))"); until("S.snap.settings.bg_mode==='image'"); js("(look({accent:'cover'}),0)"); js("call('theme_save',{name:'밤바다 (1)'})")
    until("S.snap.themes.length===1"); raw = c.themes.pic(c.themes.rows[0]["id"]).read_bytes(); print("  이 컴퓨터의 웹 화면이 만든 JPG:", len(raw), [hex(x) for x in sorted({raw[i + 1] for i in range(600) if raw[i] == 0xFF and raw[i + 1] not in (0, 0xFF)})], flush=True)
    js("(setView('settings'),THEMES.share(S.snap.themes[0].id),0)"); time.sleep(1); shot("1-share")
    # 진짜 저장 창
    js("($('ts-go').click(),$('ts-go').click(),0)"); time.sleep(4); shot("2-save"); key(*ENTER); end = time.time() + 15
    while not servers[0].saved[0] and time.time() < end: time.sleep(.3)
    f = Path(servers[0].saved[0]) if servers[0].saved[0] else None; print("  저장한 자리:", f, flush=True); step("진짜 저장 창에서 저장", bool(f) and f.is_file() and unicodedata.normalize("NFC", f.name).startswith("theme-밤바다") and f.suffix == themes.EXT and themes.open_file(f.read_bytes())[0] == "밤바다 (1)", f)
    time.sleep(2); step("저장 창은 하나만", js("$('ts-modal').hidden") is True); shot("3-saved")
    mine = Path(H) / "theme-.marutheme"                              # 디스코드가 한글을 뺀 이름
    data = f.read_bytes() if f else themes.make_file("밤바다 (1)", c.themes.rows[0]["look"], raw); mine.write_bytes(data)
    if f: f.unlink()
    js("(async()=>{await call('theme_use',{id:'start'});for(const t of S.snap.themes)await call('theme_drop',{id:t.id})})()"); js("(setView('now'),0)"); time.sleep(1); front()
    at = None
    for x, y in ((700, 420), (710, 400), (690, 430)):
        mouse(0, x, y); time.sleep(.4); got = js("window.AT||null")
        if got: at = x, y, got[0], got[1]
    step("창 안의 자리를 앎", bool(at), at)
    if not at: return
    k = js("devicePixelRatio") if WIN else 1; spot = lambda a, b: (round(at[0] + (a - at[2]) * k), round(at[1] + (b - at[3]) * k))
    drag = lambda p: subprocess.run([sys.executable, str(ROOT / "packaging/drag_files.py"), *map(str, spot(500, 300)), str(p)], timeout=40, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.strip()
    said_ = drag(mine); okd = until("!$('tg-modal').hidden&&!$('tg-use').disabled"); step("진짜 마우스로 듣는 곡 화면에 놓으면 받기 창", okd and js("$('tg-name').textContent") == "밤바다 (1)", (said_, js("[$('tg-modal').hidden,$('tg-put-h').textContent]"))); shot("4-got")
    step("도구가 받을 파일과 안 섞임", tools.dropped() == [])
    js("($('tg-use').click(),0)"); step("저장하고 바로 씀", until("S.snap.themes.length===1&&S.snap.settings.theme===S.snap.themes[0].id&&S.snap.settings.bg_mode==='image'"), js("S.snap.settings.theme")); got = c.themes.pic(c.themes.rows[0]["id"]).read_bytes() if c.themes.rows else b""
    step("저장된 것은 다시 그린 사진", got[:2] == b"\xff\xd8" and themes.clean_jpg(got)[-2:] == b"\xff\xd9" and got != raw, len(got)); time.sleep(1); shot("5-worn"); js("call('theme_undo')"); step("되돌리기", until("S.snap.settings.bg_mode==='default'"))
    cut = Path(H) / "cut.marutheme"; cut.write_bytes(data[:len(data) // 2]); front(); drag(cut); step("덜 받은 파일은 말로", until("/깨졌거나/.test($('tg-put-h').textContent)") and js("$('tg-use').disabled") is True, js("$('tg-put-h').textContent")); shot("6-broken")
    # 진짜 고르기 창: 단추를 진짜로 눌러야 열림
    (subprocess.run(["clip"], input=str(mine).encode("ascii")) if WIN else subprocess.run(["pbcopy"], input=str(mine).encode())); front(); b = js("(()=>{const r=document.querySelector('[data-act=theme_pick]').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()"); p = spot(*b)
    mouse(0, *p); time.sleep(.3); mouse(1, *p); time.sleep(.1); mouse(3, *p); time.sleep(4); shot("7-pick")
    if not WIN: key(0, 5, "ctrl", "shift"); time.sleep(1.5)            # 맥: 폴더로 이동
    key(*PASTE); time.sleep(.6); key(*ENTER); time.sleep(1.5)
    if not WIN: key(*ENTER)
    step("진짜 고르기 창에서 골라도 열림", until("!$('tg-use').disabled&&$('tg-name').textContent==='밤바다 (1)'"), js("[$('tg-modal').hidden,$('tg-put-h').textContent]")); shot("8-picked")
    step("화면 오류 없음", js("BAD") == [], js("BAD"))


sys.argv = [sys.argv[0]]
main.main()
