"""묶은 앱 검사: 부품이 다 들어갔는지, 화면이 뜨는지, 같이 넣은 ffmpeg가 이 PC에 따로 설치 없이 도는지.
  "Karly Music Player" --selftest 결과.txt      끝나면 0(정상) 또는 1. 임시 폴더만 쓰고 지움.
창 앱은 글자를 화면에 못 찍으므로 결과를 파일에 적습니다.
"""
from __future__ import annotations

import asyncio
import importlib
import os
import subprocess
import tempfile
import traceback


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
        step("icon", _icon)
        step("keyring", lambda: type(importlib.import_module("keyring").get_keyring()).__module__)
        step("token store", _token_store)
        step("yt-dlp youtube", _ytdlp)
        step("https", lambda: asyncio.run(_https()))
        step("ffmpeg", lambda: _ffmpeg(tmp))
        step("ui", lambda: asyncio.run(_ui()))
    lines.append("RESULT " + ("FAIL" if bad else "OK"))
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 1 if bad else 0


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
    return good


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
        step("제목", str(ask(win.title)) == "Karly Music Player" and ask(win.titleVisibility) == 0)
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
        # 안쪽(화면)은 제목 줄 아래에서 시작해야 함: 버튼이 화면을 가리지 않게
        step("화면 자리", ask(lambda: win.frame().size.height - win.contentView().frame().size.height) >= 20)
    except Exception as e:
        step("검사", False, f"{type(e).__name__} {e}")
    log.info("창틀 결과: %s", "BAD " + ", ".join(bad) if bad else "GOOD")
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
