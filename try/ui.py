"""지어낸 곡으로 앱 화면을 찍음(대기열, 음악 고르기의 최근, 설정, 서버별 창, 같이 듣기). 새 화면을 눈으로 볼 때만 씀. Mac과 윈도우에서 소스로 돌림(윈도우는 pillow가 있어야 함).
  python packaging/shot_ui.py 결과폴더      진짜 설정과 로그인은 안 건드림(KARLY_HOME을 따로 둠)"""
import asyncio
import faulthandler
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if sys.platform == "win32":
    import ctypes
    print("움직임 켬", ctypes.windll.user32.SystemParametersInfoW(0x1043, 0, ctypes.c_void_p(1), 3), flush=True)
sys.path.insert(0, str(ROOT / "packaging"))
sys.path.insert(0, str(ROOT))
out = Path(sys.argv[1]).absolute()
out.mkdir(parents=True, exist_ok=True)
H = tempfile.mkdtemp()
os.environ["KARLY_HOME"], os.environ["KARLY_TOKEN_FILE"] = H, os.path.join(H, "tok")
import webview                                                         # noqa: E402
import fake_friends                                                    # noqa: E402
from karly_app import core as kcore, main, media, presence, server     # noqa: E402
from karly_app.access import WHY                                        # noqa: E402

SONGS = [("봄비가 내리는 오후", "하늘정원", "0x5b8def", "0x1b2a4a"), ("새벽 세 시의 라디오", "문라이트", "0xf2a65a", "0x772f1a"), ("Long Way Home", "Paper Planes", "0x3ddc97", "0x0b3d2e"),
         ("아주아주 길어서 한 줄에 다 들어가지 않는 노래 제목은 이렇게 잘려서 보여야 해요 (Extended Night Drive Version)", "이름이 꽤 긴 밴드와 친구들", "0xe05780", "0x3a0ca3"),
         ("커피 두 잔", "윤슬", "0xffd166", "0x6f4518"), ("Neon River", "Kilo", "0x00c2d1", "0x240046")]


def ff(*a):
    subprocess.run([media.tool("ffmpeg"), "-loglevel", "error", "-y", *a], check=True)


def picture(f, a, b, size):
    ff("-f", "lavfi", "-i", f"gradients=s={size}:c0={a}:c1={b}:n=2:d=1", "-frames:v", "1", str(f))


def song(i, title, artist, a, b):
    art, f = Path(H) / f"{i}.jpg", Path(H) / f"{i}.mp3"
    picture(art, a, b, "600x600")
    ff("-f", "lavfi", "-i", "sine=f=220:d=200", "-i", str(art), "-map", "0", "-map", "1", "-c:a", "libmp3lame", "-b:a", "64k", "-c:v", "copy", "-disposition:v", "attached_pic",
       "-metadata", f"title={title}", "-metadata", f"artist={artist}", str(f))
    return str(f)


cores, wins, fail = [], [], []
init, make = kcore.Core.__init__, webview.create_window
kcore.Core.__init__ = lambda s, *a, **k: (init(s, *a, **k), cores.append(s))[0]


def create(*a, **k):
    w = make(*a, **k)
    wins.append(w)
    w.events.loaded += lambda: threading.Thread(target=go, daemon=True).start() if not hasattr(w, "began") and not setattr(w, "began", 1) else None
    return w


webview.create_window = create
presence.near = lambda: True                                           # 디스코드가 켜진 것처럼: 처음에 한 번 묻는 창을 보려고
said = {}


async def shot_say(self, name, value=None):
    said[name] = value
    return {}


kcore.Core.shot_say = shot_say
server.METHODS.add("shot_say")


import base64
from aiohttp import web
CLIP = ROOT / "try/clip.mp4"
STUB = """<script>(()=>{const h=HTMLHeadElement.prototype,was=h.append;h.append=function(...n){if(n[0]?.src?.includes('iframe_api'))return setTimeout(()=>onYouTubeIframeAPIReady(),30);return was.apply(this,n)};
window.YT={Player:function(id,a){const v=document.createElement('video');v.src='data:video/mp4;base64,%s';v.muted=true;v.loop=true;v.playsInline=true;v.style.cssText='width:100%%;height:100%%;display:block';document.getElementById(id).replaceWith(v);
const Y=window.__Y={s:-1,p:0,r:1,at:performance.now(),len:268,ad:0};const flow=()=>{const t=performance.now();if(Y.s===1&&!Y.ad)Y.p+=(t-Y.at)/1000*Y.r;Y.at=t},set=s=>{flow();if(Y.s===s)return;Y.s=s;s===1?v.play():v.pause();a.events.onStateChange({data:s})};let k=0;const go=ms=>{const n=++k;set(3);setTimeout(()=>n===k&&set(1),ms)};
Object.assign(this,{loadVideoById:o=>{flow();Y.p=o.startSeconds||0;Y.s=-1;v.currentTime=Y.p%%12;window.__err?setTimeout(()=>a.events.onError({data:150}),50):go(200)},cueVideoById:o=>{flow();Y.p=o.startSeconds||0;set(5)},playVideo:()=>Y.s!==1&&go(100),pauseVideo:()=>{k++;set(2)},stopVideo:()=>{k++;set(5)},seekTo:x=>{flow();Y.p=x;if(Y.s===1||Y.s===3)go(200)},setPlaybackRate:r=>{flow();Y.r=r},getPlaybackRate:()=>Y.r,getAvailablePlaybackRates:()=>[.75,1,1.25],setVolume(){},unMute(){},getPlayerState:()=>Y.s,getCurrentTime:()=>(flow(),Y.p),getDuration:()=>Y.len});setTimeout(()=>a.events.onReady({}),30)}}})()</script>""" % base64.b64encode(CLIP.read_bytes()).decode()


async def fake_watch(self, request):
    return web.Response(text=server.paths.resource("ui", "watch.html").read_text("utf8").replace("<script src", STUB + "<script src"), content_type="text/html")
server.UIServer.watch = fake_watch
import karly_app.search as sr
import karly_app.video as vd
sr.flat = lambda q, n, **k: []
vd.look = lambda i: {"id": i, "title": "", "artist": "", "ms": 0, "embed": True, "live": False, "topic": True}


def go():
    try:
        w, core = wins[0], cores[0]
        run = lambda c: asyncio.run_coroutine_threadsafe(c, core.loop).result(60)
        access = lambda *a: core.loop.call_soon_threadsafe(core.access._set, *a)      # 칼리 없이 찍으므로 그 답을 흉내 냄
        js = lambda code: w.run_js(code)             # evaluate_js는 화면의 보안 규칙(eval 금지)에 막힘

        alive = lambda s=60: faulthandler.dump_traceback_later(s, exit=True)      # 어디서 멈췄는지 적고 끝냄
        alive()

        def shot(name):
            alive()
            time.sleep(1.5)
            png = out / f"{name}.png"
            if sys.platform == "win32":
                from PIL import ImageGrab
                im = ImageGrab.grab().convert("RGB")
                im.save(out / f"{name}.jpg", quality=80)
            else:
                subprocess.run(["screencapture", "-x", str(png)], check=True)
                subprocess.run(["sips", "-Z", "1920", "-s", "format", "jpeg", "-s", "formatOptions", "75", str(png), "--out", str(out / f"{name}.jpg")], check=True, capture_output=True)
                png.unlink()
            print("찍음", name, flush=True)

        def ask(name, code, wait=8):                 # 화면에서 셈한 값을 받아 적음
            alive()
            said.pop(name, None)
            js(f"(async()=>{{let v; try {{ v = await ({code}); }} catch (e) {{ v = '오류 ' + e; }} call('shot_say', {{name: '{name}', value: v}}); }})()")
            for _ in range(wait * 10):
                if name in said:
                    break
                time.sleep(0.1)
            print("값", name, said.get(name, "답 없음"), flush=True)
            return said.get(name)
        js("window.shotBad = []; addEventListener('error', (e) => shotBad.push(String(e.message))); addEventListener('unhandledrejection', (e) => shotBad.push(String(e.reason)))")
        beat = "new Promise((ok) => {let n = 0, late = 0, last = 0, t0 = performance.now(); const f = (t) => {if (last && t - last > 50) late++; last = t; n++; t - t0 < 3000 ? requestAnimationFrame(f) : ok({그림: n, '50ms 넘게 늦음': late});}; requestAnimationFrame(f);})"
        core.loop.call_soon_threadsafe(core.settings.update, {"close_to": "quit", "video_ok": True})
        w.move(0, 30)
        time.sleep(3)
        access("ok")
        run(core.video_watch({"id": "aaaaaaaaaa1", "title": "골목 끝 작은 공연", "artist": "달빛세탁소", "ms": 268000}))
        time.sleep(6)
        shot("v1")
        ask("빛", "[document.body.className, getComputedStyle(document.getElementById('vd-amb')||document.body).backdropFilter, navigator.userAgent, S.snap.video.spot, S.snap.video.begun]")
        ask("빛 켬", beat)
        ask("가림", "(() => {const c = getComputedStyle($('vd-amb')); return [c.maskImage, c.maskComposite, c.clipPath.slice(0, 90)]})()")
        js("window.K = setInterval(() => {}, 9e9); window.A = $('vd-amb').style; window.CP = A.clipPath; window.MI = A.maskImage; A.clipPath = 'none'")
        shot("a-noclip")
        js("A.clipPath = CP; A.maskImage = MI.split('),linear')[0].split('), linear')[0].replace(/\\)*$/, ')')")
        ask("한 겹", "A.maskImage")
        shot("b-one")
        js("(() => {const b = $('vd-box').getBoundingClientRect(), a = $('vd-amb').getBoundingClientRect(); A.clipPath = 'none'; A.maskImage = 'linear-gradient(#000,#000),' + MI; A.maskSize = `${b.width}px ${b.height}px,auto,auto`; A.maskPosition = `${b.left - a.left}px ${b.top - a.top}px,0 0,0 0`; A.maskRepeat = 'no-repeat'; A.maskComposite = 'exclude,intersect,add'})()")
        ask("셋", "[A.maskComposite, A.maskImage]")
        shot("d-hole")
        ask("오류", "shotBad")
    except Exception as e:
        fail.append(f"{type(e).__name__}: {e}")
        print("실패", fail[-1], flush=True)
    print("닫음", flush=True)
    faulthandler.dump_traceback_later(40, exit=True)
    wins[0].destroy()


sys.argv = ["karly"]
main.main()
