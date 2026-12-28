"""진짜 창을 최소화했다 꺼냈을 때 레코드가 이어서 도는지, 날아온 커버의 크기가 라벨과 같은지. python packaging/check_spin.py"""
import json, os, re, subprocess, sys, tempfile, threading, time
import webview
if sys.platform == "win32":
    import ctypes
    ctypes.windll.user32.SystemParametersInfoW(0x1043, 0, ctypes.c_void_p(1), 3)       # 시험 컴퓨터는 창의 움직임이 꺼져 있음
app = subprocess.Popen([sys.executable, "-u", "-m", "karly_app", "--browser"], stdout=subprocess.PIPE, text=True, encoding="utf-8", env={**os.environ, "KARLY_HOME": tempfile.mkdtemp(), "PYTHONUTF8": "1"}); url = ""
for line in app.stdout:
    if m := re.search(r"http://\S+", line): url = m[0]; break
w = webview.create_window("check", url, width=1100, height=640)
SONG = "{id:'t1',title:'시험',artist:'가수',album:'',duration_ms:200000,kind:'web',page_url:'https://www.youtube.com/watch?v=t0000000000',fmt:'OPUS',cover:''}"
ROT = "String(getComputedStyle($('cover-label')).rotate)+' '+document.visibilityState+' '+HID"
def rot(): x = w.run_js(ROT).split(); return (float(x[0].replace("deg", "")) if "deg" in x[0] else 0.0), x[1:]
def go():
    bad = 0
    def ok(name, v, more=""):
        nonlocal bad; bad += not v; print("OK  " if v else "FAIL", name, more, flush=True)
    try:
        time.sleep(6)
        w.run_js("window.E=[];window.HID=0;document.addEventListener('visibilitychange',()=>{if(document.hidden)HID++});addEventListener('error',e=>E.push(e.message));S.snap.access=null;S.snap.first=null;renderLock();document.documentElement.dataset.motion='normal';S.snap.queue=["+SONG+"];S.snap.index=0;setView('now');renderNow();MO.deck({on:true,id:'t1',speed:1});1"); time.sleep(1)
        print("움직임", w.run_js("matchMedia('(prefers-reduced-motion:reduce)').matches+' '+MO.level()+' '+!!cur()"))
        def spins(name):
            a, _ = rot(); time.sleep(.5); b, more = rot(); d = (b - a) % 360; ok(name, 8 < d < 60, f"{a:.0f}→{b:.0f} {more}")
        spins("처음")
        for i in range(3):
            w.minimize(); time.sleep(2.5); w.restore(); time.sleep(1.5); spins(f"최소화했다 꺼냄 {i + 1}")
        w.hide(); time.sleep(2.5); w.show(); time.sleep(1.5); spins("숨겼다 꺼냄")
        for v in ("queue", "pick", "find", "mine", "library"):
            w.run_js(f"setView('{v}');1"); time.sleep(1.1)
            w.run_js("window.FL=[];setView('now');(function f(){const c=document.querySelector('.fly');if(!c)return;const l=$('cover-label'),r=c.getBoundingClientRect(),q=l.getBoundingClientRect();FL.push([c.offsetWidth*(parseFloat(getComputedStyle(c).scale)||1),l.offsetWidth,r.left+r.width/2-q.left-q.width/2,r.top+r.height/2-q.top-q.height/2,parseFloat(getComputedStyle(l).rotate)||0]);requestAnimationFrame(f)})();1"); time.sleep(1.1)
            f = json.loads(w.run_js("JSON.stringify(FL.slice(-1)[0]||null)")); ok(f"{v}에서 지금 듣는 곡으로", bool(f) and abs(f[0] - f[1]) < 3 and abs(f[2]) < 4 and abs(f[3]) < 4, f and " ".join(f"{x:.1f}" for x in f))
        spins("끝에도"); ok("오류 없음", w.run_js("JSON.stringify([E,[...MO.bad]])") == "[[],[]]", w.run_js("JSON.stringify([E,[...MO.bad]])"))
    except Exception as e: bad += 1; print("오류", type(e).__name__, e, flush=True)
    app.kill(); os._exit(1 if bad else 0)
webview.start(go)
