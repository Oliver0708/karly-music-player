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
        core.loop.call_soon_threadsafe(core.settings.update, {"close_to": "quit"})      # 끝날 때 묻지 않게
        w.move(0, 30)
        time.sleep(3)
        shot("0-setup")
        access("login")
        shot("0-login")
        access("denied", WHY["not_approved"], "not_approved")
        shot("0-denied")
        w.resize(520, 560)
        shot("0-denied-small")
        w.resize(1200, 780)
        access("ok")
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
        core.presence.show("봄비가 내리는 오후", "하늘정원", 0, 185000, False)        # 내 PC 파일은 안 묻고 안 보이므로, 링크 곡을 튼 것처럼
        time.sleep(3)
        shot("1-ask")
        ask("묻는 창", "({보임: !document.getElementById('presence-ask').hidden, 상태: S.snap.presence, 앞에: document.hasFocus()})")
        js("document.querySelector('#presence-ask button')?.click()")
        ask("레코드가 도는 동안", beat)
        w.move(60, 60), w.move(0, 30)
        js("document.querySelector('.nav-item[data-view=queue]').click()")
        shot("2-queue")
        ask("대기열", "({옆 숫자: document.querySelector('.nav-item[data-view=queue]').textContent.trim(), 접힌 줄: document.querySelector('.past-btn')?.textContent, 펴짐: document.querySelector('.past-btn')?.getAttribute('aria-expanded')})".replace("옆 숫자", "'옆 숫자'").replace("접힌 줄", "'접힌 줄'"))
        js("document.querySelector('.past-btn').click()")
        shot("2-queue-past")
        js("document.querySelector('.past-btn').click()")
        run(core.toggle())
        w.resize(520, 560)
        shot("3-queue-small-paused")
        ask("막대가 차지하는 폭", "[...document.querySelectorAll('*')].filter((e) => e.offsetParent && e.scrollHeight > e.clientHeight + 4 && /auto|scroll/.test(getComputedStyle(e).overflowY)).map((e) => [e.id || e.className, e.offsetWidth - e.clientWidth - parseFloat(getComputedStyle(e).borderLeftWidth) - parseFloat(getComputedStyle(e).borderRightWidth)])")
        w.resize(1200, 780)
        js("document.querySelector('.nav-item[data-view=pick]').click();document.querySelector('[data-pick=recent]').click()")
        shot("4-recent")
        js("document.querySelectorAll('#pick-body li.song')[1].click()")
        shot("4-recent-open")
        core.loop.call_soon_threadsafe(core.settings.update, {"bg_mode": "color", "bg_color": "#f3e9dc"}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        shot("5-recent-light")
        core.loop.call_soon_threadsafe(core.settings.update, {"bg_mode": "default"}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        js("document.querySelector('.nav-item[data-view=settings]').click();document.querySelector('[data-act=clear_cache]').scrollIntoView({block:'center'})")
        shot("6-settings")
        js("document.querySelector('[data-act=set_home]')?.click()")
        js("document.querySelector('.set-go[data-pane=sound]').click()")
        shot("6-settings-sound")
        # 서버별 창, 공유 창, 고른 사람하고만 같이 듣기
        soon = lambda fn: core.loop.call_soon_threadsafe(fn, core)
        soon(fake_friends.servers)
        js("document.querySelector('.nav-item[data-view=now]').click()")
        shot("7-rooms")
        js("document.querySelector('.room.open .msg [data-k=emo]').click()")               # 이모지 고르기와 글 위의 버튼
        shot("7-rooms-emoji")
        js("document.body.click();document.querySelector('.room.open .msg [data-k=reply]').click()")
        soon(fake_friends.talk)
        shot("7-rooms-long")                                 # 글이 많아도 입력 칸이 창 안에 있고 맨 아래를 따라감
        js("document.querySelector('.room.open .chat-log').scrollTop=0")
        time.sleep(1)
        core.loop.call_soon_threadsafe(lambda: fake_friends.chat(core, 90, "100000002", "새 글이 왔어요", guild_id=fake_friends.HOME))
        shot("7-rooms-reply-latest")
        js("document.querySelector('.btn.discord[data-act=open_share]').click()")
        time.sleep(1)
        js("document.querySelector('#way-pick-in').click()"); js("document.querySelectorAll('#party-pick .pick-row')[1]?.click()")
        shot("8-share")
        js("document.querySelectorAll('.modal:not([hidden]) [data-act=close_modal]').forEach((b) => b.click())")
        soon(fake_friends.host)
        shot("9-party-host")
        w.resize(900, 560)
        shot("10-party-small")
        # 플레이어와 다음 곡 사이의 선을 옮긴 모양: 같이 듣는 막대가 있을 때, 작은 창과 큰 창
        for part, name in ((0.6, "queue"), (0.01, "player")):
            core.loop.call_soon_threadsafe(core.settings.update, {"up_split": part}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
            shot(f"10-split-{name}-small")
            w.resize(1200, 780)
            shot(f"10-split-{name}")
            w.resize(900, 560)
        core.loop.call_soon_threadsafe(core.settings.update, {"up_split": 0}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        w.resize(1200, 780)
        soon(fake_friends.invited)
        shot("11-invite")
        soon(fake_friends.guest)
        shot("12-party-guest")
        # 0.2.0: 다음 곡 목록, 가사 화면, 음악 고르기의 인기차트, 진짜 유튜브 영상
        core.loop.call_soon_threadsafe(core.party._finish, "host_left") if core.party.role else None
        time.sleep(1)
        js("document.querySelectorAll('.modal:not([hidden]) [data-act=close_modal]').forEach((b) => b.click());document.querySelector('.nav-item[data-view=now]').click()")
        core.loop.call_soon_threadsafe(core.settings.update, {"up_look": "list"}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        shot("13-next-list")
        core.loop.call_soon_threadsafe(core.settings.update, {"up_look": "cards"}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        js("document.querySelector('#more-btn').click()")
        shot("16-menu")
        js("document.querySelector('.more-head[data-part=so]').click()")
        shot("16-menu-sound")
        js("document.querySelector('#more-btn').click()")
        core.loop.call_soon_threadsafe(core.settings.update, {"bg_mode": "sky", "sky": "dawn"}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        shot("17-sky")
        core.loop.call_soon_threadsafe(core.settings.update, {"bg_mode": "default"}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        # 노래방: 시작 화면은 이 컴퓨터의 진짜 장치 목록, 무대는 마이크를 안 열고 상태만 넣음
        run(core.sing.open())
        time.sleep(6)
        print("값 노래방 장치", core.sing.mics, core.sing.outs, core.sing.err, flush=True)
        shot("18-sing-start")

        def stage():
            t, g = core.current, core.sing
            state = {**core.player.state(), "playing": True, "paused": False, "position_ms": 42000, "duration_ms": 200000}
            g.out = type("Out", (), {"voice": None, "gen": 1, "speed": 1.0, "loud": 0, "meter": False, "error": "", "at_end": False, "playing": True, "paused": False, "position_ms": 42000, "track": t, "state": lambda s: state, "stop": lambda s: None, "quit": lambda s: None})()
            g.phase, g.back, g.song = "on", t, t
            core._lyric_track, core.lyrics = t, {"track_id": t.id, "state": "ok", "lines": [[41000, "창밖에 내리는 빗소리에"], [49000, "우리 아무 말도 하지 말고 걷자"]], "offset_ms": 0, "plain": [], "instrumental": False, "picked": False, "bent": False}
            core.emit("snapshot", core.snapshot())
        core.loop.call_soon_threadsafe(stage)
        shot("18-sing-stage")
        ask("노래방 글자 빛", beat)
        js("document.querySelector('.kd .op').click()")
        shot("18-sing-tune")

        def off():
            core.sing.out = None
            core.sing._reset()
            core.sing.phase = "off"
            core.emit("snapshot", core.snapshot())
        core.loop.call_soon_threadsafe(off)
        js("document.querySelector('.nav-item[data-view=pick]').click();document.querySelector('[data-pick=chart]')?.click()")
        time.sleep(5)
        shot("14-chart")
        core.loop.call_soon_threadsafe(core.settings.update, {"video_ok": True}), core.loop.call_soon_threadsafe(lambda: core.emit("settings", core.public_settings()))
        run(core.video.open({"id": "aqz-KE-bpKQ", "title": "Big Buck Bunny", "artist": "Blender", "ms": 635000}))
        for i in range(3):
            time.sleep(6)
            v = core.video.public()
            print("값 유튜브 영상", {k: v[k] for k in ("on", "playing", "begun", "pos_ms", "spot", "note")}, flush=True)
            shot(f"15-video-{i}")
        ask("화면 오류", "shotBad")
        ask("움직임 오류", "[...MO.bad]")
        run(core.video.close())
        t = time.monotonic()
        for i in range(200):                          # 화면에 말을 거는 일이 멈추지 않는지
            alive(30)
            js(f"window.n = {i}")
        print("값 화면에 200번 말하기", round(time.monotonic() - t, 1), "초", flush=True)
        ask("화면 오류 끝", "shotBad")
    except Exception as e:
        fail.append(f"{type(e).__name__}: {e}")
        print("실패", fail[-1], flush=True)
    print("닫음", flush=True)
    faulthandler.dump_traceback_later(40, exit=True)
    wins[0].destroy()


sys.argv = ["karly"]
main.main()
