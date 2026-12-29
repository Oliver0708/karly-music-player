"""도구 화면의 아래 줄과 그 옆의 색을 진짜 맥 화면에서 잼. 시험용 가지에서만."""
import asyncio, ctypes, faulthandler, json, math, os, struct, subprocess, sys, tempfile, threading, time, wave, base64
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path[:0] = [str(ROOT), str(ROOT / "packaging")]
H = tempfile.mkdtemp(); os.environ["KARLY_HOME"], os.environ["KARLY_TOKEN_FILE"] = H, os.path.join(H, "tok")
import webview
import fake_friends
from karly_app import core as kcore, main, media, presence
cores, wins = [], []; init, make = kcore.Core.__init__, webview.create_window
kcore.Core.__init__ = lambda s, *a, **k: (init(s, *a, **k), cores.append(s))[0]
def create(*a, **k):
    w = make(*a, **k); wins.append(w)
    w.events.loaded += lambda: threading.Thread(target=go, daemon=True).start() if not hasattr(w, "began") and not setattr(w, "began", 1) else None
    return w
webview.create_window = create; presence.near = lambda: False
F = os.path.join(H, "시험 노래.wav")
with wave.open(F, "wb") as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(22050); f.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(i / 20))) for i in range(22050 * 40)))
def art(p, a, b): subprocess.run([media.tool("ffmpeg"), "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"gradients=s=600x600:c0={a}:c1={b}:n=2:d=1", "-frames:v", "1", p], check=True)
def song(i, a, b):
    p = os.path.join(H, f"{i}.jpg"); o = os.path.join(H, f"{i}.mp3"); art(p, a, b)
    subprocess.run([media.tool("ffmpeg"), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=200", "-i", p, "-map", "0", "-map", "1", "-c:a", "libmp3lame", "-b:a", "64k", "-c:v", "copy", "-disposition:v", "attached_pic", "-metadata", f"title=곡 {i}", o], check=True); return o
def grab(name):
    png, bmp = os.path.join(H, name + ".png"), os.path.join(H, name + ".bmp"); subprocess.run(["screencapture", "-x", png], check=True); subprocess.run(["sips", "-s", "format", "bmp", png, "--out", bmp], check=True, capture_output=True)
    d = open(bmp, "rb").read(); off, = struct.unpack_from("<I", d, 10); w, h = struct.unpack_from("<ii", d, 18); bpp, = struct.unpack_from("<H", d, 28); row = (w * bpp // 8 + 3) // 4 * 4
    def at(x, y): y2 = y if h < 0 else h - 1 - y; k = off + y2 * row + x * bpp // 8; return (d[k + 2], d[k + 1], d[k])
    return at, w, abs(h), png
def small(png, name):
    j = png[:-4] + ".jpg"; subprocess.run(["sips", "-Z", "1200", "-s", "format", "jpeg", "-s", "formatOptions", "60", png, "--out", j], capture_output=True); print("@@", name + ".jpg"); b = base64.b64encode(open(j, "rb").read()).decode()
    for i in range(0, len(b), 4000): print(b[i:i + 4000])
    print("@@ end", flush=True)
def profile(path):
    CS = ctypes.CDLL("/System/Library/Frameworks/ColorSync.framework/ColorSync"); 
    import objc, Quartz; from Foundation import NSURL, NSDictionary
    g = {}; objc.loadBundleFunctions(objc.loadBundle("ColorSync", {}, bundle_path="/System/Library/Frameworks/ColorSync.framework"), g, [("ColorSyncDeviceSetCustomProfiles", b"B@@@"), ("CGDisplayCreateUUIDFromDisplayID", b"@I")])
    u = g["CGDisplayCreateUUIDFromDisplayID"](Quartz.CGMainDisplayID())
    return g["ColorSyncDeviceSetCustomProfiles"]("mntr", u, {"1": NSURL.fileURLWithPath_(path), "DeviceProfileUserScope": "kCFPreferencesCurrentUser"} if path else {"1": None})
def go():
    try:
        faulthandler.dump_traceback_later(400, exit=True); w, c = wins[0], cores[0]; js = w.run_js; run = lambda x: asyncio.run_coroutine_threadsafe(x, c.loop).result(60)
        c.loop.call_soon_threadsafe(c.settings.update, {"close_to": "quit"}); c.loop.call_soon_threadsafe(c.access._set, "ok"); time.sleep(3); w.resize(1200, 760); w.move(0, 30)
        run(c.add_files([song(1, "0x777777", "0xdddddd"), song(2, "0xe05780", "0x3a0ca3"), *[song(i, "0x5b8def", "0x1b2a4a") for i in range(3, 5)]] * 5, play=True)); time.sleep(2)
        def look(**k): c.loop.call_soon_threadsafe(c.settings.update, k); c.loop.call_soon_threadsafe(lambda: c.emit("settings", c.public_settings())); time.sleep(1.2)
        look(accent="cover"); js("setView('now')"); time.sleep(1.5); js("TOOLS.openWith([%s])" % json.dumps(F)); time.sleep(2); js("document.querySelectorAll('.tk-row')[1].click()"); time.sleep(2)
        import AppKit; print("화면", AppKit.NSScreen.mainScreen().colorSpace().localizedName(), AppKit.NSScreen.mainScreen().backingScaleFactor(), flush=True)
        said = {}; 
        def spots(tag, keep=False, Y=None):
            at, W, HH, png = grab("s"); z = W / AppKit.NSScreen.mainScreen().frame().size.width; top = 30 + 28      # 창 자리 + 제목 줄
            # 화면 자리: 1200x760 창. 아래 줄은 재생바(118) 위 28 안쪽
            n = AppKit.NSScreen.mainScreen().frame().size; print(tag, [(y, [at(int(x * z), int(y * z)) for x in range(235, int(min(n.width, 1200)), 60)]) for y in (Y or (530, 545, 560, 575, 590, 600))], flush=True)
            if keep: small(png, tag)
        spots("기본-0", True)
        w.resize(620, 700); time.sleep(1.5)
        for v, code in (("queue", ""), ("settings", ""), ("pick", ""), ("mine", ""), ("library", "")):
            js("setView('%s')" % v); time.sleep(1); js("document.getElementById('main').scrollTop=60"); time.sleep(1.2); spots(v, v in ("queue", "settings"), tuple(range(64, 124, 6)))
        w.resize(1200, 760); time.sleep(1.5); js("setView('settings')"); time.sleep(1); js("document.querySelector('.set-go[data-pane=sound]')?.click()"); time.sleep(1); js("document.getElementById('main').scrollTop=200"); time.sleep(1.5); spots("설정 안", True, tuple(range(64, 124, 6)))
    except Exception as e:
        import traceback; traceback.print_exc()
    print("닫음", flush=True); os._exit(0)
sys.argv = ["karly"]; main.main()
