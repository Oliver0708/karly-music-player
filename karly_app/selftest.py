"""묶은 앱 검사: 부품이 다 들어갔는지, 화면이 뜨는지, 같이 넣은 ffmpeg가 이 PC에 따로 설치 없이 도는지.
  "Karly Music Player" --selftest 결과.txt      끝나면 0(정상) 또는 1. 임시 폴더만 쓰고 지움.
창 앱은 글자를 화면에 못 찍으므로 결과를 파일에 적습니다.
"""
from __future__ import annotations

import asyncio
import importlib
import os
import subprocess
import sys
import tempfile
import threading
import traceback

from .names import NAME, fit


def run(out: str) -> int:
    lines, bad = [], 0

    def step(name, fn):
        nonlocal bad
        try:
            lines.append(f"OK   {name}: {fn() or ''}")
        except BaseException:
            bad += 1
            lines.append(f"FAIL {name}\n{traceback.format_exc()}")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["KARLY_HOME"] = tmp
        for m in ("aiohttp", "numpy", "sounddevice", "keyring", "yt_dlp", "webview", "pypresence"):
            step(f"import {m}", lambda m=m: getattr(importlib.import_module(m), "__version__", ""))
        step("webview window", _webview)
        step("beside", _beside)
        step("icon", _icon)
        step("keyring", lambda: type(importlib.import_module("keyring").get_keyring()).__module__)
        step("token store", _token_store)
        step("yt-dlp youtube", _ytdlp)
        step("https", lambda: asyncio.run(_https()))
        step("ffmpeg", lambda: _ffmpeg(tmp))
        step("tools", lambda: _tools(tmp))
        step("ui", lambda: asyncio.run(_ui()))
        step("voice", _voice)
    lines.append("RESULT " + ("FAIL" if bad else "OK"))
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 1 if bad else 0


def _voice() -> str:
    """노래방의 목소리 프로그램: 앱이 켜는 그대로 켜서 장치 목록만 물어봄. 마이크는 안 엶."""
    import json
    from .sing import Sing
    p = subprocess.Popen(Sing._command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        t = threading.Timer(60, p.kill)
        t.start()
        p.stdin.write(b'{"do": "look"}\n')
        p.stdin.flush()
        got = {}
        for line in p.stdout:
            d = json.loads(line)
            got[d["kind"]] = d
            if d["kind"] == "devices":
                break
        t.cancel()
        d = got["devices"]
        p.stdin.close()
        p.wait(10)
        return f"마이크 {len(d['mics'])}, 듣는 곳 {len(d['outs'])}, 끝남 {p.returncode}"
    finally:
        p.kill()


def _beside() -> str:
    """디스코드 옆에 붙이기에 쓰는 부품. 다른 창의 자리를 물어볼 수 있는지까지만 봄."""
    from .beside import Mac
    from .native import MAC
    if not MAC:
        return "윈도우는 묶은 뒤 진짜 창으로"
    m = Mac(None)
    return f"디스코드 {'있음' if m.discord() else '없음'}, 화면 {len(m.screens())}"


def quick(out: str) -> int:
    """업데이트가 앱을 바꾸기 전에 새 앱을 돌려 보는 짧은 검사. 인터넷과 키체인은 쓰지 않음. 결과는 JSON."""
    import json
    from . import APP_VERSION, media, swap
    bad = []

    def ffmpeg():
        for name in ("ffmpeg", "ffprobe"):
            subprocess.run([media.tool(name) or name, "-version"], check=True, timeout=60, capture_output=True, **media._no_window())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["KARLY_HOME"], os.environ["KARLY_TOKEN_FILE"] = tmp, os.path.join(tmp, "token")
        steps = {m: lambda m=m: importlib.import_module(m) for m in ("aiohttp", "numpy", "sounddevice", "keyring", "yt_dlp", "webview", "pypresence")}
        for name, fn in {**steps, "window": _webview, "ffmpeg": ffmpeg, "ui": lambda: asyncio.run(_ui())}.items():
            try:
                fn()
            except BaseException as e:
                bad.append(f"{name}: {type(e).__name__} {e}"[:300])
    with open(out, "w", encoding="utf-8") as f:
        json.dump({"app": swap.BUNDLE_ID, "version": APP_VERSION, "ok": not bad, "bad": bad}, f, ensure_ascii=False)
    return 1 if bad else 0


def sizes(w) -> bool:
    """앱 창을 작게, 보통, 크게 바꾸며 레코드와 재생 버튼이 창 안에 다 보이는지. 결과는 기록(karly.log)에.
    갓 묶은 앱은 로그인 전이라 잠겨 있으므로, 재는 순간에만 재생 화면을 엶(소리와 기능은 잠긴 그대로)."""
    import logging
    import time
    log = logging.getLogger("karly")
    look = """(function(){S.snap.access=null;renderLock();setView('now');var W=innerWidth,H=innerHeight,bad=[];['cover','play-btn','seek'].forEach(function(id){
      var e=document.getElementById(id),r=e&&e.getBoundingClientRect();
      if(!r||r.width<8||r.height<4||r.left<-1||r.top<-1||r.right>W+1||r.bottom>H+1)
        bad.push(id+(r?'['+[r.left,r.top,r.right,r.bottom].map(Math.round)+']':' missing'))});
      if(document.documentElement.scrollWidth>W+1)bad.push('wide '+document.documentElement.scrollWidth);
      return W+'x'+H+' '+(bad.length?'BAD '+bad.join(' '):'GOOD')})()"""
    # 로그인하지 않은 앱은 잠금 화면만 보임. 재는 동안만 이 창의 그림을 재생 화면으로 바꿈(앱이 부탁을 거절하는 것은 그대로라 아무것도 할 수 없음)
    page = "(function(){S.snap.access=null;renderLock();setView('now');return ''})()"
    time.sleep(2)
    good = True
    for size in ((480, 420), (900, 600), (1600, 1000)):
        w.resize(*size)
        time.sleep(0.5)
        w.run_js(page)
        time.sleep(1)
        got = str(w.run_js(look))
        good = good and "GOOD" in got
        log.info("창 크기 %sx%s: %s", *size, got)
    left = record(w, page)
    log.info("레코드 커버: %s", "GOOD" if not left else f"BAD {left}")
    return good and not left


def record(w, page: str) -> str:
    """통화방에 송출하는 동안 곡을 넘기고 다른 화면에 다녀와도 레코드에 앞 곡의 커버가 안 남는지. 화면에만 가짜 곡을 넣어 봄."""
    import time
    song = """window.QQ=['a','b','c','d','e','f'].map(function(k){return{id:'t'+k,title:'시험 '+k,artist:'',kind:'web',cover:'t'+k+'.jpg',duration_ms:200000,page_url:'https://example.com/'+k}});
      window.GO=function(i,p){var h=function(k,d){handle({kind:k,data:d})},g=function(x){h('together',{guild_id:'1',guild_name:'시험',phase:x,played_ms:1000,moving:true,track_id:QQ[i].id})};
      if(p)g('finished');h('queue',{queue:QQ,index:i,next:[i+1,i+2].filter(function(n){return n<6})});g(p?'starting':'live')};"""
    left = "document.querySelectorAll('#cover-label .was').length+' '+document.querySelectorAll('.flyx').length+' '+S.songId"
    run = lambda js: str(w.run_js(f"(function(){{S.snap.access=null;S.snap.settings.motion='normal';MO.SONG.light=false;{js};return ''}})()"))      # noqa: E731
    w.run_js(page)
    run(song + "GO(0,false);setView('now')"); time.sleep(1.5)
    bad = []
    for i, wait in ((1, 0.05), (2, 0.6)):
        run(f"setView('now');GO({i},true)"); time.sleep(wait)
        run("setView('queue')"); time.sleep(0.7)
        run("setView('now')"); time.sleep(1.4)
        if (got := str(w.run_js(left))) != f"0 0 t{'abcdef'[i]}":
            bad.append(f"넘긴 뒤 {wait}초: {got}")
    run("GO(3,true)"); time.sleep(0.05)
    run("setView('queue')"); time.sleep(0.4)
    run("GO(4,true)"); time.sleep(0.5)
    run("GO(5,true)"); time.sleep(0.5)
    run("setView('now')"); time.sleep(1.4)
    if (got := str(w.run_js(left))) != "0 0 tf":
        bad.append(f"대기열에서 튼 뒤: {got}")
    return ", ".join(bad)


def full(w, core, loop) -> bool:
    """영상의 전체 화면(full.py): 켜면 화면에 꽉 차고, 끄면 들어가기 전의 자리와 최대화 그대로인지 거듭 봄."""
    import logging
    import time
    log = logging.getLogger("karly")
    win, good = sys.platform == "win32", True

    def where() -> tuple:
        if win:
            import ctypes
            r, h = (ctypes.c_long * 4)(), ctypes.c_void_p(int(w.native.Handle.ToInt64()))
            ctypes.windll.user32.GetWindowRect(h, r)
            return (*r, bool(ctypes.windll.user32.IsZoomed(h)))
        f = w.native.frame()
        return tuple(round(v) for v in (f.origin.x, f.origin.y, f.size.width, f.size.height))

    def until(fn, sec: float) -> bool:
        end = time.time() + sec
        while time.time() < end:
            if fn():
                return True
            time.sleep(0.05)
        return False
    fills = "[innerWidth, innerHeight, screen.width, screen.height, devicePixelRatio].join()"

    def filled() -> bool:
        a, b, x, y, _ = (float(v) for v in str(w.run_js(fills)).split(","))
        return a >= x - 2 and b >= y * (0.998 if win else 0.93)
    turn = lambda on: asyncio.run_coroutine_threadsafe(core.video_full(on), loop).result(15)
    if not win:
        w.resize(900, 600)                                  # 화면이 좁은 맥에서는 처음 창이 잘려 있어 '전의 자리'가 흔들림
    time.sleep(2.0)
    for n in range(20 if win else 4):
        if win and n in (8, 14):                            # 최대화한 채로도, 다시 보통으로도
            w.maximize() if n == 8 else w.restore()
            time.sleep(1.0)
        before = where()
        got, t = turn(True), time.time()
        ok = bool(got["real"]) and until(filled, 6.0)
        took, size = time.time() - t, w.run_js(fills)
        time.sleep(0.15 if win else 1.5)
        turn(False)
        back = until(lambda: all(abs(a - b) <= 2 for a, b in zip(where(), before)), 6.0)
        if win and n % 5 == 4:                              # 바로 이어 누르기: 끝에는 늘 제자리
            for on in (True, False, True, True, False, False):
                turn(on)
            back = until(lambda: all(abs(a - b) <= 2 for a, b in zip(where(), before)), 6.0) and back
        if not win:
            time.sleep(1.5)
        good = good and ok and back
        log.info("전체 화면 %d: %s 꽉 참=%s(%.1f초, %s) 돌아옴=%s %s -> %s", n + 1, "GOOD" if ok and back else "BAD", ok, took, size, back, before, where())
    log.info("전체 화면 결과: %s", "GOOD" if good else "BAD")
    return good


def beside(w, near, name: str, core, loop) -> bool:
    """이름이 name인 프로그램의 창을 디스코드로 치고 옆에 붙었다가, 20초 뒤에 뗌. 그다음 두 번 더 붙어서, 밖에서 마우스로 떼는 것을 기다림. 움직이고 재는 것은 밖에서(packaging/check_beside.py). 화면이 좁은 모양인지는 여기서."""
    import asyncio
    import logging
    import time
    log, api = logging.getLogger("karly"), near().api
    ask = lambda on: asyncio.run_coroutine_threadsafe(core.beside(on), loop).result(10)
    setattr(api, "exes" if hasattr(api, "exes") else "names", {name.lower() if hasattr(api, "exes") else name})
    time.sleep(3)
    res = ask(True)
    log.info("옆에 붙이기: %s", res)
    time.sleep(3)
    got = str(w.run_js("(function(){S.snap.access=null;renderLock();setView('now');var n=document.getElementById('slim-nav');return innerWidth+'x'+innerHeight+' '+(innerWidth<480&&!n.hidden&&n.children.length===5&&!document.getElementById('chat-open').hidden&&document.documentElement.scrollWidth<=innerWidth?'GOOD':'BAD')})()"))
    log.info("디스코드 옆 좁은 화면 %s", got.replace(" ", "|").replace("|GOOD", "").replace("|BAD", "") + ": 좁은 화면 " + got.split()[-1])
    time.sleep(17)
    ask(False)
    time.sleep(3)
    for n in (1, 2):
        log.info("다시 붙이기 %s: %s", n, ask(True))
        end = time.time() + 40
        while time.time() < end and (core.beside_on or {}).get("on"):
            time.sleep(0.1)
        time.sleep(4)
        low = w.native.MinimumSize.Width if hasattr(w.native, "MinimumSize") else w.native.minSize().width
        log.info("떨어짐 %s: 붙어 있음 %s, 좁음 %s, 가장 작은 폭 %s", n, core.beside_on["on"], core.beside_on["narrow"], "보통" if low >= 480 else "작게")
        time.sleep(1)
        ask(False)
        time.sleep(3)
    return bool(res["ok"]) and "GOOD" in got


def drops(w, out: str, core, loop) -> bool:
    """도구 화면에 진짜로 끌어다 놓은 파일이 앱까지 오고 새 파일이 되는지, 우클릭 메뉴가 뜨는지. 마우스는 밖에서 움직임(packaging/check_drop.py). 잠금은 안 풀림: 화면만 보이게 하고, 파일은 여기서 직접 넣음."""
    import json
    import time
    from . import tools
    time.sleep(3)
    lines = []

    def say(text):
        lines.append(text)
        with open(out, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def js(code):
        return json.loads(w.run_js(f"(function(){{return JSON.stringify({code})}})()") or "null")
    if sys.platform == "darwin":                            # Mac의 웹 화면은 창의 자리를 틀리게 말함: 창에게 직접 물음
        import AppKit
        from PyObjCTools import AppHelper
        from webview.platforms.cocoa import BrowserView
        box, seen = [], threading.Event()

        def ask():
            v = BrowserView.instances[w.uid].webview
            r = v.window().convertRectToScreen_(v.convertRect_toView_(v.bounds(), None))
            box.extend((r.origin.x, AppKit.NSScreen.screens()[0].frame().size.height - r.origin.y - r.size.height))
            seen.set()
        AppHelper.callAfter(ask)
        seen.wait(10)
        base = f"X={box[0]},Y={box[1]}"
    else:
        base = "k=(outerWidth-innerWidth)/2,X=screenX+k,Y=screenY+outerHeight-innerHeight-k"
    spot = lambda sel: js(f"(function(){{var e=[].slice.call(document.querySelectorAll({json.dumps(sel)})).filter(function(x){{return x.offsetParent}})[0];if(!e)return null;var r=e.getBoundingClientRect(),{base};return [Math.round(X+r.left+Math.min(r.width/2,300)),Math.round(Y+r.top+Math.min(r.height/2,200)),devicePixelRatio]}})()")      # noqa: E731
    time.sleep(4 if sys.platform != "darwin" else 1)
    js("(S.snap.access=null,S.snap.settings.motion='off',renderLock(),setView('tools'),0)")
    time.sleep(1)
    say("DROP " + json.dumps(spot("#main")))
    got, end = [], time.time() + 60
    while time.time() < end and not got:
        time.sleep(0.1)
        got = tools.dropped()
    time.sleep(0.5)
    got += tools.dropped()
    say("GOT " + json.dumps([tools.joined(p) for p in got], ensure_ascii=False))
    say("STILL " + json.dumps(js("[S.view,!!document.getElementById('nav-tools-btn')]")))
    ask = lambda what, **a: asyncio.run_coroutine_threadsafe(core.tools_do(what, **a), loop).result(60)      # noqa: E731
    say("ADD " + json.dumps(ask("add", files=got), ensure_ascii=False))
    made = []
    for fmt in ("ogg", "m4a", "aiff", "mp3"):
        say("RUN " + json.dumps(ask("run", tool="convert", opts={"fmt": fmt}), ensure_ascii=False))
        while core.tools.busy:
            time.sleep(0.1)
        made += [f.get("state") for f in core.tools.public()["files"]]
        ask("again")
    say("MADE " + " ".join(map(str, made)))
    asyncio.run_coroutine_threadsafe(core.add_files(got[:1]), loop).result(20)
    for name, view, sel in (("FIELD", "find", "#find-input"), ("ROW", "queue", "#queue-now li, #queue-list li")):
        js(f"(setView('{view}'),document.getElementById('find-input').value='오른쪽',0)")
        time.sleep(1)
        say(f"{name} " + json.dumps(spot(sel)))
        time.sleep(7)
        say(f"MENU {name} " + json.dumps(js("[document.querySelectorAll('.ctx-menu').length,[].slice.call(document.querySelectorAll('.ctx-menu button')).map(function(b){return b.textContent})]"), ensure_ascii=False))
    # 우클릭의 붙여넣기: 복사해 둔 글이 그 칸에 들어가는지
    js("(MENU.close(),setView('find'),document.getElementById('find-input').value='',window.PL=[],"
       "['pointerdown','click','blur','input'].forEach(function(k){addEventListener(k,function(e){PL.push(k+' '+(e.target.tagName||'win')+' '+(e.target.id||'')+' '+(e.clientX||0)+','+(e.clientY||0))},true)}),0)")
    time.sleep(1)
    say("PASTE " + json.dumps(spot("#find-input")))
    time.sleep(6)
    b = js("(function(){var b=[].slice.call(document.querySelectorAll('.ctx-menu button')).filter(function(x){return x.textContent==='붙여넣기'})[0];if(b)b.id='paste-it';return !!b})()")
    say("CLICK " + json.dumps(spot("#paste-it") if b else None))
    end = time.time() + 12
    while time.time() < end and not js("document.getElementById('find-input').value"):
        time.sleep(0.3)
    say("PASTED " + json.dumps(js("document.getElementById('find-input').value"), ensure_ascii=False))
    say("CLICKS " + json.dumps(js("[PL,[].slice.call(document.querySelectorAll('.toast')).map(function(t){return t.textContent}),S.snap.app.paste]"), ensure_ascii=False))
    # 지우기 키: 최근에 넣어 둔 네 곡 가운데 펼친 한 곡, 그다음 고른 두 곡. 키는 밖에서 진짜로 누름
    # 잠겨 있으면 앱이 빼기를 받지 않으므로(맞는 일), 화면이 부탁한 것을 화면 안에서 대신 받아 줌
    js("(MENU.close(),window.KC=call,call=function(m,a){if(m!=='lib_bulk')return KC.apply(null,arguments);var l=S.snap.library;l.recent=l.recent.filter(function(s){return !a.songs.some(function(x){return x.url===s.url})});renderPick();return Promise.resolve({ok:true,n:a.songs.length,undo:1})},"
       "S.snap.library=Object.assign({},S.snap.library,{recent:[0,1,2,3].map(function(i){return {url:'https://www.youtube.com/watch?v=karlytest0'+i,title:'곡 '+i,artist:'가수',duration_ms:200000,thumb:'',at:1e9+i}})}),S.pickTab='recent',setView('pick'),0)")
    rows = "[].slice.call(document.querySelectorAll('#pick-body li.song')).map(function(x){return x.querySelector('.tl-title').textContent})"
    for name, first in (("OPEN", "0"), ("PICKED", "(document.querySelectorAll('#pick-body li.song')[2].querySelector('.tl-main').dispatchEvent(new MouseEvent('click',{bubbles:true,shiftKey:true})),0)")):
        time.sleep(2)
        js("(document.querySelectorAll('#pick-body li.song .tl-title').forEach(function(x,i){x.id='t'+i}),0)")
        if name == "OPEN":
            say("KEYROW " + json.dumps(spot("#t1")))
            time.sleep(5)
        else:
            js("(document.getElementById('t1').click(),0)")
            time.sleep(.5)
            js(first)
        time.sleep(1)
        say(f"KEY {name} " + json.dumps(js(f"[!!S.openRow,S.sel?S.sel.size:0,{rows}.length]")))
        time.sleep(5)
        say(f"LEFT {name} " + json.dumps(js(rows), ensure_ascii=False))
    js("(call=KC,0)")
    # 채팅을 꺼내고 넣기: 이 컴퓨터의 웹 화면에서도 오른쪽 밖에서 시작하고, 우다다 눌러도 끝이 깨끗한지
    js("(MENU.close(),setView('now'),document.documentElement.dataset.motion='normal',window.PG={level:MO.level()},0)")
    w.run_js("(function(){var a=document.querySelector('.aside'),s=document.getElementById('shell');function seen(){return S.peek==='aside'||S.panels.aside}if(seen()){togglePanel('aside')}"
             "setTimeout(function(){togglePanel('aside');PG.first=Math.round(a.getBoundingClientRect().left);PG.end=innerWidth;var i=1;var t=setInterval(function(){togglePanel('aside');if(++i===24)clearInterval(t)},40);"
             "setTimeout(function(){PG.shut=!seen();PG.cls=s.className;PG.css=a.style.cssText+document.getElementById('main-wrap').style.cssText;PG.ghost=document.querySelectorAll('.fold-ghost').length;PG.live=document.getAnimations().filter(function(x){return x.who==='fold'}).length},2600)},1500);return ''})()")
    time.sleep(6)
    say("PANE " + json.dumps(js("PG")))
    say("END")
    return bool(got)


def mac_bar(w, on: bool) -> bool:
    """Mac: 제목 줄이 앱의 색인지(on) 원래대로인지, 버튼 셋이 살아 있는지, 접었다 펴고 키웠다 돌려도 창이 그대로인지. 결과는 기록에."""
    import logging
    import threading
    import time
    import AppKit
    from PyObjCTools import AppHelper
    log, win, bad = logging.getLogger("karly"), w.native, []

    def ask(fn):
        """창과 같은 스레드에서 묻고 답을 기다림."""
        got, done = [], threading.Event()

        def go():
            try:
                got.append(fn())
            finally:
                done.set()
        AppHelper.callAfter(go)
        if not done.wait(10) or not got:
            raise RuntimeError("답이 없음")
        return got[0]

    def step(name, ok, more=""):
        log.info("창틀 %s: %s %s", name, "GOOD" if ok else "BAD", more)
        if not ok:
            bad.append(name)

    def color():
        c = win.backgroundColor().colorUsingColorSpace_(AppKit.NSColorSpace.sRGBColorSpace())
        return "#" + "".join(f"{round(x * 255):02x}" for x in (c.redComponent(), c.greenComponent(), c.blueComponent()))
    rect = lambda: tuple(round(v) for v in (win.frame().origin.x, win.frame().origin.y, win.frame().size.width, win.frame().size.height))
    try:
        time.sleep(3)
        step("켜짐", bool(ask(win.titlebarAppearsTransparent)) == on)
        page = str(w.run_js("getComputedStyle(document.documentElement).getPropertyValue('--side').trim().toLowerCase()+' '+document.documentElement.classList.contains('own-bar')"))
        step("화면", page == f"#0a0a0d {str(on).lower()}", page)
        if on:
            step("색", ask(color) == "#0a0a0d", ask(color))
            w.run_js("(function(){Object.assign(S.snap.settings,{bg_mode:'color',bg_color:'#f3efe4'});applyLook();return ''})()")
            time.sleep(1.5)
            light = str(w.run_js("getComputedStyle(document.documentElement).getPropertyValue('--side').trim().toLowerCase()"))
            step("밝은 색", ask(color) == light and "Dark" not in str(ask(lambda: win.appearance().name())), f"{ask(color)} {light}")
        for i, name in ((0, "닫기"), (1, "최소화"), (2, "확대")):
            b = ask(lambda i=i: (lambda b: (b is not None and not b.isHidden() and b.isEnabled()))(win.standardWindowButton_(i)))
            step(f"{name} 버튼", b)
        step("제목", str(ask(win.title)) == NAME and ask(win.titleVisibility) == 0)
        ask(lambda: win.setFrame_display_(AppKit.NSMakeRect(60, 100, 800, 540), True)); time.sleep(1)      # 작은 화면에서는 처음 창이 이미 화면을 다 채움
        first = ask(rect)
        ask(lambda: win.performZoom_(None)); time.sleep(1.5)
        big = ask(rect)
        ask(lambda: win.performZoom_(None)); time.sleep(1.5)
        step("키웠다 돌리기", ask(rect) == first and big != first, f"{first} {big} {ask(rect)}")
        ask(lambda: win.performMiniaturize_(None)); time.sleep(2)
        down = ask(win.isMiniaturized)
        ask(lambda: win.deminiaturize_(None)); time.sleep(2)
        step("접었다 펴기", bool(down) and ask(rect) == first, f"{down} {ask(rect)}")
        if on:                                    # 빨간 버튼: 물어보고, 켜 두면 창만 사라졌다가 다시 나옴
            up = lambda: ask(lambda: bool(win.isVisible()))
            asking = lambda: str(w.run_js("String(!document.getElementById('leave-modal').hidden)")) == "true"
            ask(lambda: win.performClose_(None)); time.sleep(1.5)
            step("빨간 버튼은 물어봄", up() and asking(), f"{up()} {asking()}")
            w.run_js("(function(){ACTIONS.close_modal();return ''})()"); time.sleep(1)
            ask(lambda: win.performClose_(None)); time.sleep(1.5); again = up() and asking()
            w.run_js("(function(){document.getElementById('leave-tray').click();return ''})()"); time.sleep(1.5)
            gone = not up(); w.show(); time.sleep(1.5)
            step("켜 두기를 고르면 창만 닫힘", again and gone and up() and not asking(), f"{again} {gone} {up()} {asking()}")
        # 안쪽(화면)은 제목 줄 아래에서 시작해야 함: 버튼이 화면을 가리지 않게
        step("화면 자리", ask(lambda: win.frame().size.height - win.contentView().frame().size.height) >= 20)
    except Exception as e:
        step("검사", False, f"{type(e).__name__} {e}")
    log.info("창틀 결과: %s", "BAD " + ", ".join(bad) if bad else "GOOD")
    return not bad


def tray(w, mini, icon, core) -> bool:
    """윈도우: 작업표시줄의 작은 플레이어와 오른쪽 버튼 메뉴를 진짜로 열고 닫아 봄. 마우스를 움직이므로 그동안 컴퓨터를 만지지 말 것. 결과는 기록에."""
    import ctypes
    import logging
    import threading
    import time
    import System.Windows.Forms as Forms
    from System import Action
    from System.Drawing import Point
    log, bad, u = logging.getLogger("karly"), [], ctypes.windll.user32

    def ui(fn):
        """창의 스레드에서 하고 답을 기다림."""
        got, done = [], threading.Event()

        def go():
            try:
                got.append(fn())
            except Exception as e:
                log.warning("작은 플레이어 검사: %s %s", type(e).__name__, e)
            finally:
                done.set()
        w.native.BeginInvoke(Action(go))
        done.wait(15)
        return got[0] if got else None

    def step(name, ok, more="", must=True):
        log.info("작은 플레이어 %s: %s %s", name, "GOOD" if ok else "BAD" if must else "INFO", more)
        if not ok and must:
            bad.append(name)

    def wait(fn, sec=10):
        end = time.monotonic() + sec
        while time.monotonic() < end:
            if fn():
                return True
            time.sleep(0.05)
        return False

    def shot(name):
        log.info("시험 사진: %s", name)          # check_frame.py가 이 줄을 보고 화면을 찍음
        time.sleep(7)

    def press(*flags):
        for f in flags:
            u.mouse_event(f, 0, 0, 0, 0)
            time.sleep(0.05)

    def js(code):
        return str(mini.win.run_js(f"(function(){{{code}}})()"))
    screen = Forms.Screen.PrimaryScreen
    side = screen.Bounds.Right - 160, screen.Bounds.Bottom - 12
    try:
        time.sleep(3)
        step("처음에는 안 만듦", mini.form is None and len(core.subscribers) == 1)
        shot("tray-0")
        u.SetCursorPos(*side)
        t = time.monotonic(); ui(mini.click); ok = wait(lambda: mini.up); took = time.monotonic() - t
        step("처음 열기", ok, f"{took:.1f}초")
        time.sleep(1)
        form, s = mini.form, ui(lambda: u.GetDpiForWindow(ctypes.c_void_p(int(mini.form.Handle.ToInt64())))) / 96
        box = lambda: ui(lambda: (form.Left, form.Top, form.Right, form.Bottom))
        a, b = screen.WorkingArea, box()
        step("자리", b[0] >= a.Left and b[1] >= a.Top and b[2] <= a.Right and a.Bottom - 12 * s <= b[3] <= a.Bottom and a.Right - 12 * s <= b[2] and b[2] - b[0] == round(290 * s), f"{b} {a.Right}x{a.Bottom} 배율 {s}")
        step("앞에 나옴", u.GetForegroundWindow() == ui(lambda: int(form.Handle.ToInt64())), must=False)
        step("작업표시줄과 Alt+Tab에는 없음", ui(lambda: u.GetWindowLongW(ctypes.c_void_p(int(form.Handle.ToInt64())), -20)) & 0x40080 == 0x80)
        step("화면", js("return innerWidth+' '+$('title').textContent+' '+!!M.ws") == "290 곡을 골라 주세요 true", js("return innerWidth+' '+$('title').textContent+' '+!!M.ws"))
        js("M.snap.access=null;handle({kind:'queue',data:{queue:Array.from({length:201},(_,i)=>({id:'t'+i,title:'시험 곡 '+i,artist:'가수',duration_ms:200000})),index:0,next:Array.from({length:200},(_,i)=>i+1),shuffle:false,repeat:'off'}});return ''")
        time.sleep(1); b = box()
        high = int(js("return document.body.offsetHeight"))
        step("긴 대기열", abs(b[3] - b[1] - high * s) <= 2 and 225 <= high <= 262 and js("return $('list').children.length") == "200" and b[3] <= a.Bottom, f"{b} {high}")
        u.SetCursorPos((b[0] + b[2]) // 2, b[3] - round(40 * s)); time.sleep(0.3); u.mouse_event(0x800, 0, 0, ctypes.c_uint32(-360).value, 0); time.sleep(1)
        step("휠로 내리기", float(js("return $('list').scrollTop")) > 50, js("return $('list').scrollTop"))
        shot("tray-small")
        js("handle({kind:'settings',data:{...M.snap.settings,mini_size:'big',bar_look:'#f6f3ea #1b1b1e'}});return ''"); time.sleep(1); b = box()
        step("크게", b[2] - b[0] == round(340 * s) and b[2] <= a.Right and b[1] >= a.Top and b[3] <= a.Bottom, str(b))
        shot("tray-big")
        u.SetCursorPos(a.Left + 6, a.Bottom - 6); press(2, 4)
        step("바깥을 누르면 닫힘", wait(lambda: not mini.up, 3) and wait(lambda: len(core.subscribers) == 1, 5), f"이어진 화면 {len(core.subscribers)}")
        time.sleep(1); u.SetCursorPos(*side)
        t = time.monotonic(); ui(mini.click); ok = wait(lambda: mini.up); took = time.monotonic() - t
        time.sleep(0.7); u.keybd_event(0x1B, 0, 0, 0); u.keybd_event(0x1B, 0, 2, 0)
        step("다시 열고 Esc로 닫기", ok and wait(lambda: not mini.up, 3), f"{took:.2f}초"); ui(mini.hide)
        time.sleep(1); w.hide(); time.sleep(0.5); ui(mini.click); ok = wait(lambda: mini.up); time.sleep(0.5)
        step("큰 창을 숨긴 채로", ok and not ui(lambda: w.native.Visible)); ui(mini.big); time.sleep(1)
        step("큰 창 열기", ui(lambda: w.native.Visible) and not mini.up)
        menu = icon.ContextMenuStrip
        for name in ("dark", "light"):
            core.settings.update({"bar_look": "#0a0a0d #eceaf2" if name == "dark" else "#f6f3ea #1b1b1e"})
            time.sleep(0.5); ui(lambda: menu.Show(Point(screen.Bounds.Right - 300, screen.Bounds.Bottom - 200))); time.sleep(0.5)
            u.SetCursorPos(screen.Bounds.Right - 270, screen.Bounds.Bottom - 185)
            step(f"메뉴 {name}", ui(lambda: menu.Visible) and [str(i.Text) for i in menu.Items] == [fit("{앱} 열기"), "끝내기"] and menu.BackColor.R == (10 if name == "dark" else 246), str(menu.BackColor))
            shot(f"tray-menu-{name}"); ui(menu.Close)
        # 숨은 아이콘 창이 안 닫히는 척: 오른쪽 아래에 있다고 하면 그 바로 왼쪽으로 비켜야 함
        from . import tray as here
        cover = lambda q, z: q[0] < z[2] and z[0] < q[2] and q[1] < z[3] and z[1] < q[3]
        lid, real = (a.Right - round(230 * s), a.Bottom - round(140 * s), a.Right - round(20 * s), a.Bottom - round(12 * s)), here.overflow
        here.overflow = lambda: lid; time.sleep(0.6); ui(mini.click); ok = wait(lambda: mini.up); b = box(); here.overflow = real
        step("숨은 아이콘 창 왼쪽으로 비킴", ok and not cover(b, lid) and b[0] >= a.Left and b[1] >= a.Top and lid[0] - 12 * s <= b[2] <= lid[0] and a.Bottom - 12 * s <= b[3] <= a.Bottom, f"{b} {lid}"); ui(mini.hide); time.sleep(0.6)
        # 진짜 아이콘을 마우스로. 아이콘이 ^ 안에 접혀 있거나 자리를 못 찾으면 적기만
        try:
            from System.Reflection import BindingFlags
            part = lambda n: next(f for f in (icon.GetType().GetField(k + n, BindingFlags.NonPublic | BindingFlags.Instance) for k in ("", "_")) if f).GetValue(icon)

            class ID(ctypes.Structure):
                _fields_ = [("size", ctypes.c_uint32), ("h", ctypes.c_void_p), ("id", ctypes.c_uint32), ("guid", ctypes.c_byte * 16)]
            r = (ctypes.c_long * 4)()
            d = ID(ctypes.sizeof(ID), int(part("window").Handle.ToInt64()), int(part("id")))
            got = ctypes.windll.shell32.Shell_NotifyIconGetRect(ctypes.byref(d), r)
            u.SetCursorPos((r[0] + r[2]) // 2, (r[1] + r[3]) // 2); time.sleep(0.5); press(2, 4); seen = [list(r)]
            if not wait(lambda: mini.up, 3):        # 접혀 있으면 받은 자리가 ^ 버튼이라, 그것이 펼쳐진 뒤에 다시 물음
                got = ctypes.windll.shell32.Shell_NotifyIconGetRect(ctypes.byref(d), r); seen.append(list(r))
                shot("tray-hidden"); lid = ui(here.overflow); step("숨은 아이콘 창을 알아봄", bool(lid), str(lid)); u.SetCursorPos((r[0] + r[2]) // 2, (r[1] + r[3]) // 2); time.sleep(0.5); press(2, 4)
            step("진짜 아이콘을 누름", got == 0 and wait(lambda: mini.up, 4), f"{got} {seen}", must=False)
            b, left = box(), ui(here.overflow)
            step("진짜 숨은 아이콘 창에 안 가림", not mini.up or not left or not cover(b, left), f"{b} 남은 창 {left} 비킴 {mini.lid} 앞 {mini.focused}")
            shot("tray-icon"); ui(mini.hide)
        except Exception as e:
            step("진짜 아이콘을 누름", False, f"{type(e).__name__} {e}", must=False)
        time.sleep(1); w.hide(); real, mini._js = mini._js, lambda code: None; ui(mini.click)          # 화면이 멈춘 척
        step("안 뜨면 큰 창이 열림", wait(lambda: ui(lambda: w.native.Visible), 6) and mini.form is None); mini._js = real
        time.sleep(1); u.SetCursorPos(*side); ui(mini.click)
        step("그다음에 새로 만듦", wait(lambda: mini.up) and mini.bad == 0)          # 열린 채로 앱을 끝냄: 같이 닫히는지는 check_frame.py가 봄
    except Exception as e:
        step("검사", False, f"{type(e).__name__} {e}")
    log.info("작은 플레이어 결과: %s", "BAD " + ", ".join(bad) if bad else "GOOD")
    return not bad


def _webview() -> str:
    from webview.guilib import initialize
    return initialize().__name__


def _icon() -> str:
    """앱 파일에 우리 아이콘이 들어갔는지(묶는 도구의 기본 그림이 아니라)."""
    import sys
    from . import paths
    if not getattr(sys, "frozen", False):
        return "소스로 켬"
    if sys.platform == "darwin":
        import plistlib
        from . import swap
        top = swap.app_root() / "Contents"
        name = plistlib.loads((top / "Info.plist").read_bytes())["CFBundleIconFile"]
        if (top / "Resources" / name).stat().st_size < 50_000:
            raise RuntimeError(f"기본 아이콘: {name}")
        import AppKit
        for other in ("pink", "bright"):
            if AppKit.NSImage.alloc().initWithContentsOfFile_(str(paths.resource("ui", f"dock-{other}.icns"))) is None:
                raise RuntimeError(f"못 읽는 그림: {other}")
        return f"{name}, 고를 그림 둘"
    import clr
    clr.AddReference("System.Drawing")
    from System.Drawing import Icon
    ours, has = Icon(str(paths.resource("ui", "icon-violet.ico")), 32, 32).ToBitmap(), Icon.ExtractAssociatedIcon(sys.executable).ToBitmap()
    for x, y in ((2, 8), (15, 12), (8, 13), (22, 20), (16, 29)):
        a, b = ours.GetPixel(x, y), has.GetPixel(x, y)
        if max(abs(int(a.R) - int(b.R)), abs(int(a.G) - int(b.G)), abs(int(a.B) - int(b.B))) > 40:
            raise RuntimeError(f"앱 파일의 아이콘이 다름: {x},{y} {a} {b}")
    for name in ("pink", "bright"):
        Icon(str(paths.resource("ui", f"icon-{name}.ico"))).Dispose()
    return "앱 파일과 창이 같은 그림, 고를 그림 둘"


def _token_store() -> str:
    """로그인 토큰을 넣는 곳(키체인, 자격 증명 관리자)에 시험 값 하나를 넣고, 읽고, 지움."""
    import keyring
    name = "Karly selftest"
    keyring.set_password(name, "test", "값 1")
    try:
        if keyring.get_password(name, "test") != "값 1":
            raise RuntimeError("넣은 값과 읽은 값이 다름")
    finally:
        keyring.delete_password(name, "test")
    if keyring.get_password(name, "test") is not None:
        raise RuntimeError("지워지지 않음")
    return "넣기, 읽기, 지우기"


def _ytdlp() -> str:
    import yt_dlp
    with yt_dlp.YoutubeDL({"quiet": True}) as y:
        return y.get_info_extractor("Youtube").IE_NAME


def _ffmpeg(tmp: str) -> str:
    from . import media, paths
    tone, cover = os.path.join(tmp, "a.flac"), os.path.join(tmp, "a.opus")
    ff = media.tool("ffmpeg")
    if not ff or not str(ff).startswith(str(paths.resource("bin"))):
        raise RuntimeError(f"앱 안의 ffmpeg가 아님: {ff}")
    kw = {"check": True, "timeout": 60, "capture_output": True, **media._no_window()}
    subprocess.run([ff, "-y", "-f", "lavfi", "-i", "sine=d=1:r=96000", "-sample_fmt", "s32", "-metadata", "title=한글 제목 ♪", tone], **kw)
    subprocess.run([ff, "-y", "-i", tone, "-af", "loudnorm", "-c:a", "libopus", cover], **kw)
    # 배속과 광고 건너뛰기에 쓰는 거르개, MP3로 저장
    from .timeline import Timeline
    subprocess.run([ff, "-y", "-i", tone, "-af", ",".join(Timeline(0, 1.5, [(200, 700)]).filters()), "-f", "null", "-"], **kw)
    _speed(ff, kw)
    try:
        from . import mp3
    except ImportError:
        mp3 = None
    if mp3 is not None:
        subprocess.run([ff, "-y", "-i", tone, *mp3.QUALITY, os.path.join(tmp, "a.mp3")], **kw)
    if b"https" not in subprocess.run([ff, "-protocols"], **kw).stdout:
        raise RuntimeError("https를 못 여는 ffmpeg")
    # 유튜브 음원을 여는 것과 같은 방식으로 https를 실제로 열어 봄(작은 그림 하나)
    web = media.Track(title="", src="https://github.githubassets.com/favicons/favicon.png", kind="web", headers={"User-Agent": "Karly"})
    p = subprocess.run([ff, "-loglevel", "error", "-nostdin", *media.ffmpeg_input_args(web, 0), "-f", "null", "-"],
                       timeout=60, capture_output=True, **media._no_window())
    if p.returncode:
        raise RuntimeError("ffmpeg가 https를 못 엶: " + p.stderr.decode("utf-8", "replace")[-300:])
    t = media.probe_file(tone)
    if t.sample_rate != 96000 or not t.hires:
        raise RuntimeError(f"ffprobe 결과가 이상함: {t.fmt}")
    if t.title != "한글 제목 ♪":
        raise RuntimeError(f"한글 제목이 깨짐: {t.title}")
    return t.fmt


def _tools(tmp: str) -> str:
    """음악 도구: 앱 안의 ffmpeg가 일곱 형식을 모두 만들고, 거기 적은 제목이 그대로 읽히는지. 자르기, 크기, 울림도 한 번씩."""
    from pathlib import Path
    from . import tools as t
    src, where, led, on = os.path.join(tmp, "a.flac"), Path(tmp) / "도구", t.Ledger(), t.encoders()
    if missing := set(t.FORMATS) - on:
        raise RuntimeError(f"못 만드는 형식: {sorted(missing)}")
    i = t.look(src)
    for fmt in t.FORMATS:
        got = t.look(str(t.write(src, where, "소리 ♪", fmt, i, led)[0]))
        if abs(got["dur"] - 1) > 0.1 or got["raw"] != fmt or fmt != "wav" and got["tags"].get("title") != "한글 제목 ♪":
            raise RuntimeError(f"{fmt}: {got}")
    t.level(src, where, "크기", i, led, t.loud(src), -14.0)
    t.respeed(src, where, "울림", i, led, (0.85, 0, True, 0.45))
    if left := [p.name for p in where.iterdir() if p.name.endswith("karly-part")]:
        raise RuntimeError(f"남은 것: {left}")
    return " ".join(sorted(on))


def _speed(ff: str, kw: dict) -> None:
    """배속: 고음질 방식이 들어 있고 정말 그 방식으로 도는지. 화음에 1.5배를 걸어 음 사이가 깨끗한지 잼(옛 방식이면 +5dB, atempo면 -20dB쯤)."""
    import numpy as np
    from .timeline import can_fine, speed_filters
    if not can_fine():
        raise RuntimeError("ffmpeg에 Rubber Band가 없음")
    notes = (110, 164.8, 220, 277.2, 329.6)
    for keep, up in ((True, 1.0), (False, 1.5)):
        chord = "+".join(f"0.1*sin(2*PI*{n}*t)" for n in notes)
        raw = subprocess.run([ff, "-loglevel", "error", "-f", "lavfi", "-i", f"aevalsrc={chord}|{chord}:s=48000:d=12", "-af", ",".join(speed_filters(1.5, keep, 48000)),
                              "-ac", "1", "-f", "f32le", "-"], **kw).stdout
        a = np.frombuffer(raw, dtype=np.float32)
        if abs(len(a) / 48000 - 8) > 0.2:
            raise RuntimeError(f"배속 길이가 이상함: {len(a) / 48000:.2f}초")
        a = a[48000:48000 + 2 ** 18]
        s, f = np.abs(np.fft.rfft(a * np.blackman(len(a)))) ** 2, np.fft.rfftfreq(len(a), 1 / 48000)
        near = np.any([np.abs(f - n * up) < 1.5 for n in notes], axis=0)
        dirt = 10 * np.log10(s[~near].sum() / s[near].sum())
        if dirt > -40:
            raise RuntimeError(f"배속 소리가 깨끗하지 않음(음정 {'그대로' if keep else '같이'}): {dirt:.0f}dB")


async def _https() -> str:
    """새 버전 확인, 앨범 그림, 링크 미리보기가 쓰는 두 길 모두 인증서를 제대로 확인하며 열리는지."""
    import ssl
    import sys
    import urllib.request
    import aiohttp
    url = "https://pypi.org/simple/pip/"
    where = ssl.get_default_verify_paths().cafile
    if getattr(sys, "frozen", False) and sys.platform == "darwin" and not str(where).startswith(sys._MEIPASS):
        raise RuntimeError(f"앱 밖의 인증서를 봄: {where}")
    if getattr(sys, "frozen", False) and sys.platform == "win32":
        import certifi
        ctx, ours = ssl.create_default_context(), ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with open(certifi.where(), encoding="utf-8") as f:
            ours.load_verify_locations(cadata="".join(x for x in f if x.isascii()))
        if ctx.verify_flags & ssl.VERIFY_X509_STRICT or {c["serialNumber"] for c in ours.get_ca_certs()} - {c["serialNumber"] for c in ctx.get_ca_certs()}:
            raise RuntimeError("윈도우의 인증서에 앱의 것을 안 더함")
        where = f"윈도우의 것과 앱의 것 {len(ctx.get_ca_certs())}개"
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as h:
        async with h.get(url) as r:
            a = r.status
    with urllib.request.urlopen(url, timeout=30) as r:
        b = r.status
    if (a, b) != (200, 200):
        raise RuntimeError(f"응답 {a}, {b}")
    return str(where or "윈도우 인증서")


async def _ui() -> str:
    import aiohttp
    from .core import Core
    from .server import UIServer
    core = Core(asyncio.get_running_loop())
    s = UIServer(core)
    await s.start()
    try:
        async with aiohttp.ClientSession() as h:
            async with h.get(s.url) as r:
                page = await r.text()
            async with h.get(f"http://127.0.0.1:{s.port}/ui/app.js") as r:
                js = r.status
        if "np-title" not in page or js != 200:
            raise RuntimeError("화면 파일이 빠짐")
        return f"{len(page)} bytes"
    finally:
        await s.stop()
