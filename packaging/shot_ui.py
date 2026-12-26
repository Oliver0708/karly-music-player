"""지어낸 곡으로 앱 화면을 찍음(대기열, 음악 고르기의 최근, 설정). 새 화면을 눈으로 볼 때만 씀. Mac에서 소스로 돌림.
  python packaging/shot_ui.py 결과폴더      진짜 설정과 로그인은 안 건드림(KARLY_HOME을 따로 둠)"""
import asyncio
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
out = Path(sys.argv[1]).absolute()
out.mkdir(parents=True, exist_ok=True)
H = tempfile.mkdtemp()
os.environ["KARLY_HOME"], os.environ["KARLY_TOKEN_FILE"] = H, os.path.join(H, "tok")
import webview                                                         # noqa: E402
from karly_app import core as kcore, main, media                       # noqa: E402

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


def go():
    try:
        w, core = wins[0], cores[0]
        run = lambda c: asyncio.run_coroutine_threadsafe(c, core.loop).result(60)
        js = lambda code: w.run_js(code)             # evaluate_js는 화면의 보안 규칙(eval 금지)에 막힘

        def shot(name):
            time.sleep(1.5)
            png = out / f"{name}.png"
            subprocess.run(["screencapture", "-x", str(png)], check=True)
            subprocess.run(["sips", "-Z", "1280", "-s", "format", "jpeg", "-s", "formatOptions", "55", str(png), "--out", str(out / f"{name}.jpg")], check=True, capture_output=True)
            png.unlink()
            print("찍음", name, flush=True)
        for i, (title, artist, a, b) in enumerate(SONGS):              # 최근에 들은 링크 곡: 커버는 받아 둔 것처럼 넣어 둠. 마지막 하나는 커버 없음
            url = f"https://www.youtube.com/watch?v=karlytest{i:02d}"
            core.recent.rows.append({"url": url, "title": title, "artist": artist, "duration_ms": 185000 + i * 9000, "thumb": "", "at": int(time.time())})
            if i:
                p = core.images.small_dir / core.images._small_name(core.images.small_url(url))
                p.parent.mkdir(parents=True, exist_ok=True)
                picture(p, a, b, "320x180")
        run(core.add_files([song(i, *s) for i, s in enumerate(SONGS)], play=True))
        run(core.next()), run(core.next())
        w.move(0, 30)
        time.sleep(3)
        shot("1-now")
        js("document.querySelector('.nav-item[data-view=queue]').click()")
        shot("2-queue")
        run(core.toggle())
        w.resize(520, 560)
        shot("3-queue-small-paused")
        w.resize(1200, 780)
        js("document.querySelector('.nav-item[data-view=pick]').click();document.querySelector('[data-pick=recent]').click()")
        shot("4-recent")
        core.loop.call_soon_threadsafe(core.settings.update, {"bg_mode": "color", "bg_color": "#f3e9dc"}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        shot("5-recent-light")
        core.loop.call_soon_threadsafe(core.settings.update, {"bg_mode": "default"}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        js("document.querySelector('.nav-item[data-view=settings]').click();document.querySelector('[data-act=clear_cache]').scrollIntoView({block:'center'})")
        shot("6-settings")
    except Exception as e:
        fail.append(f"{type(e).__name__}: {e}")
        print("실패", fail[-1], flush=True)
    wins[0].destroy()


sys.argv = ["karly"]
main.main()
