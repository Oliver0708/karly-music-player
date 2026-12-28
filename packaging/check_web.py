"""앱과 같은 창(WebView2, WKWebView)에서: 유튜브 칸이 가둔 채로도 준비되고 틀어지는지(안 가둔 것과 견줌), 창 자체를 넘기지 못하는지, 배경 바꾸기 움직임이 오류 없이 도는지."""
import asyncio, json, os, re, subprocess, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, "."); sys.stdout.reconfigure(encoding="utf-8")
import webview
from aiohttp import web
UI = Path("karly_app/ui"); BOX = re.search(r'VD_BOX = "([^"]+)"', (UI / "video.js").read_text(encoding="utf-8"))[1]
HOST = """<!doctype html><body style="margin:0;background:#222"><script>
const L=[];const f=document.createElement("iframe");f.style="width:640px;height:360px;border:0";f.allow="autoplay; encrypted-media; picture-in-picture; fullscreen";if(%s)f.setAttribute("sandbox","%s");f.src="http://localhost:"+location.port+"/%s";
addEventListener("message",(e)=>{const m=e.data;if(!m||!m.t)return;L.push(m.t+(m.what?":"+m.what:"")+(m.dur?"/"+m.dur:"")+(m.code?"/"+m.code:""));if(m.t==="ready"||m.t==="here"||m.t==="api")f.contentWindow.postMessage({c:"line",id:"jNQXAC9IVRw",load:1,jump:1,playing:true,begun:true,pos_ms:0,follow:false,shown:true,vol:0,wait:false,mine:false,ms:0},"http://localhost:"+location.port)});document.body.append(f)</script>"""
box = {}
WIN = sys.platform == "win32"
if WIN:
    import ctypes
    ctypes.windll.user32.SystemParametersInfoW(0x1043, 0, ctypes.c_void_p(1), 3)       # 시험 컴퓨터는 창의 움직임이 꺼져 있음
    G = ctypes.windll.gdi32; U = ctypes.windll.user32; U.GetDC.restype = ctypes.c_void_p; G.GetPixel.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_int); G.GetPixel.restype = ctypes.c_uint


def flash(sec):
    """창 안의 여러 자리에서 가장 밝았던 값(하얗게 비면 255 가까이). 글씨가 없는 자리만 고르려고 처음에 어두웠던 자리만."""
    if not WIN: return None
    dc, end, top, n = U.GetDC(None), time.time() + sec, 0, 0; lum = lambda p: max(p & 255, p >> 8 & 255, p >> 16 & 255)
    spots = [(w.x + 60 + 110 * i, w.y + 80 + 90 * j) for i in range(9) for j in range(7)]; spots = [s for s in spots if lum(G.GetPixel(dc, *s)) < 90]
    while time.time() < end: top = max(top, *(lum(G.GetPixel(dc, *s)) for s in spots)); n += 1
    return {"가장 밝은 값": top, "본 자리": len(spots), "본 횟수": n}


async def serve():
    async def page(r):
        k = r.match_info["k"]
        return web.Response(text=HOST % (("true" if k != "open" else "false"), BOX, "escape" if k == "escape" else "watch"), content_type="text/html")
    csp = "default-src 'none'; script-src 'self' https://www.youtube.com; frame-src https://www.youtube.com; style-src 'unsafe-inline'"
    a = web.Application(); a.router.add_get("/host/{k}", page); a.router.add_static("/ui", UI)
    a.router.add_get("/watch", lambda r: asyncio.sleep(0, web.Response(text=(UI / "watch.html").read_text(encoding="utf-8"), content_type="text/html", headers={"Content-Security-Policy": csp})))
    a.router.add_get("/escape", lambda r: asyncio.sleep(0, web.Response(text="<script>try{top.location='http://localhost:'+location.port+'/gone'}catch(e){parent.postMessage({t:'막힘'},'*')}</script>", content_type="text/html")))
    a.router.add_get("/gone", lambda r: asyncio.sleep(0, web.Response(text="넘어감")))
    r = web.AppRunner(a); await r.setup(); s = web.TCPSite(r, "127.0.0.1", 0); await s.start(); box["port"] = s._server.sockets[0].getsockname()[1]; box["ok"].set(); await asyncio.Event().wait()


box["ok"] = threading.Event(); threading.Thread(target=lambda: asyncio.run(serve()), daemon=True).start(); box["ok"].wait(10)
app = subprocess.Popen([sys.executable, "-u", "-m", "karly_app", "--browser"], stdout=subprocess.PIPE, text=True, encoding="utf-8", env={**os.environ, "KARLY_HOME": tempfile.mkdtemp(), "PYTHONUTF8": "1"}); url = ""
for line in app.stdout:
    if m := re.search(r"http://\S+", line): url = m[0]; break
w = webview.create_window("check", f"http://127.0.0.1:{box['port']}/host/open", width=1200, height=800)


def go():
    code = 1
    try:
        time.sleep(3); got = {}
        for k in ("open", "box"):
            w.load_url(f"http://127.0.0.1:{box['port']}/host/{k}"); time.sleep(17); got[k] = w.run_js("JSON.stringify(L)"); print("유튜브 칸", "가둔 것" if k == "box" else "안 가둔 것", got[k][:600], flush=True)
        w.load_url(f"http://127.0.0.1:{box['port']}/host/escape"); time.sleep(3); there = w.run_js("location.pathname"); print("창을 넘기려 함 →", there, w.run_js("JSON.stringify(typeof L==='undefined'?[]:L)"), flush=True)
        w.load_url(url); time.sleep(5)
        w.run_js("window.E=[];addEventListener('error',e=>E.push(e.message));addEventListener('unhandledrejection',e=>E.push(String(e.reason)));S.snap.access=null;S.snap.first=null;renderLock();document.querySelector('.first')&&(document.querySelector('.first').hidden=true);setView('settings');1")
        w.run_js("(async()=>{window.R=[];await look({bg_mode:'color'});await new Promise(r=>setTimeout(r,600));let V=0;const o=document.startViewTransition?.bind(document);if(o)document.startViewTransition=(f)=>{V++;return o(f)};for(const k of [1,2,0]){let n=0,on=1,t=performance.now(),w=0;const f=(x)=>{w=Math.max(w,x-t);t=x;n++;on&&requestAnimationFrame(f)};requestAnimationFrame(f);$('bg-color-row').querySelectorAll('button')[k].click();await new Promise(r=>setTimeout(r,1100));on=0;R.push([k,n,Math.round(w),getComputedStyle(document.body).backgroundColor])}R.push([...MO.bad].join('|'),V);window.done=1})();1"); time.sleep(.6); seen = flash(3.5); time.sleep(1.5); print("하얗게 비는지", seen, w.run_js("matchMedia('(prefers-reduced-motion:reduce)').matches+' '+MO.level()"), flush=True)
        print("배경 바꾸기", w.run_js("JSON.stringify([window.done,R,E])"), flush=True)
        code = 0 if there == "/host/escape" else 1
    except Exception as e: print("오류", type(e).__name__, e, flush=True)
    app.kill(); os._exit(code)


webview.start(go)
