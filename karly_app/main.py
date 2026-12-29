"""Karly Music Player 시작점.

  python -m karly_app                 앱 창으로 켜기 (pywebview)
  python -m karly_app --browser       앱 창 대신 기본 브라우저로 화면 열기 (개발용)
  python -m karly_app --uninstall-data [--yes]   이 PC에 남긴 토큰·설정·캐시 지우기
  python -m karly_app --version
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import logging.handlers
import os
import sys
import threading
import webbrowser
from pathlib import Path

from . import APP_VERSION, agree, autostart, beside, cleanup, frame, full, leave as leaving, native, paths, swap, tray, winapp
from .names import NAME, fit


def _logging() -> None:
    d = paths.log_dir()
    d.mkdir(parents=True, exist_ok=True)
    h = logging.handlers.RotatingFileHandler(d / "karly.log", maxBytes=512 * 1024, backupCount=2, encoding="utf-8")
    handlers: list[logging.Handler] = [h] + ([logging.StreamHandler()] if sys.stderr is not None else [])
    logging.basicConfig(level=logging.INFO, handlers=handlers,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    # 묶은 앱에는 글자 창이 없어서, 앱을 끝내는 오류가 아무 데도 안 남음. 기록에 남겨 둠
    log = logging.getLogger("karly")
    sys.excepthook = lambda t, e, tb: log.critical("앱이 멈춘 오류", exc_info=(t, e, tb))
    threading.excepthook = lambda a: log.error("스레드 오류", exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    log.info("%s %s 시작 (%s)", NAME, APP_VERSION, sys.platform)


def hung_up(loop, ctx: dict) -> None:
    """윈도우: 창이 닫히면서 화면이 먼저 연결을 끊으면 파이썬이 뒷정리하다 내는 오류. 잘못된 것이 아니라 끊긴 것뿐이므로 조용히 넘기고, 나머지는 그대로 오류로 적음."""
    if isinstance(ctx.get("exception"), ConnectionError) and "_call_connection_lost" in str(ctx.get("message")):
        logging.getLogger("karly").info("화면이 연결을 끊음")
    else:
        loop.default_exception_handler(ctx)


def main() -> None:
    paths.use_bundled_certs()
    ap = argparse.ArgumentParser(prog="karly")
    ap.add_argument("--browser", action="store_true")
    ap.add_argument("--uninstall-data", action="store_true")
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--version", action="store_true")
    ap.add_argument("--selftest", metavar="결과파일", help="묶은 앱이 제대로 도는지 스스로 확인(배포 전 검사용)")
    ap.add_argument("--wipe-test", action="store_true", help=argparse.SUPPRESS)   # 배포 전 검사: 창이 뜨면 "모두 지우고 닫기"를 함
    ap.add_argument("--play-test", metavar="파일", help=argparse.SUPPRESS)       # 배포 전 검사: 창이 뜨면 이 소리를 틂
    ap.add_argument("--fade-test", metavar="파일", help=argparse.SUPPRESS)       # 배포 전 검사: 이 소리를 두 번 이어, 겹치는 자리로 감
    ap.add_argument("--size-test", action="store_true", help=argparse.SUPPRESS)   # 배포 전 검사: 창을 작게, 크게 해 보고 끔
    ap.add_argument("--bar-fail", action="store_true", help=argparse.SUPPRESS)     # 배포 전 검사: 맨 위 줄을 못 그리는 척(원래 제목 줄이 나와야 함)
    ap.add_argument("--bar-test", choices=("on", "off"), help=argparse.SUPPRESS)   # 배포 전 검사(Mac): 맨 위 줄이 앱의 색인지(on), 원래대로인지(off). 윈도우는 packaging/check_frame.py가 밖에서 봄
    ap.add_argument("--tray-test", action="store_true", help=argparse.SUPPRESS)    # 배포 전 검사(윈도우): 작업표시줄의 작은 플레이어와 메뉴를 열고 닫아 봄(packaging/check_frame.py가 켬)
    ap.add_argument("--drop-test", metavar="결과.txt", help=argparse.SUPPRESS)      # 배포 전 검사: 도구 화면에 파일을 끌어다 놓음(packaging/check_drop.py가 켬)
    ap.add_argument("--full-test", action="store_true", help=argparse.SUPPRESS)      # 배포 전 검사: 창의 전체 화면을 거듭 켜고 꺼 봄
    ap.add_argument("--beside-test", metavar="이름", help=argparse.SUPPRESS)       # 배포 전 검사: 디스코드 대신 이 이름의 창 옆에 붙어 봄(packaging/check_beside.py가 켬)
    ap.add_argument("--ready-check", metavar="결과파일", help=argparse.SUPPRESS)   # 업데이트: 바꾸기 전에 새 앱이 도는지 봄(selftest보다 짧음)
    ap.add_argument("--swap", metavar="계획", help=argparse.SUPPRESS)              # 업데이트: 앱이 꺼지면 바꾸는 도우미(swap.py)
    ap.add_argument("--swap-test", metavar="zip", help=argparse.SUPPRESS)          # 배포 전 검사: 받기만 빼고 이 zip으로 업데이트를 해 봄
    ap.add_argument("--swap-fail", action="store_true", help=argparse.SUPPRESS)    # 배포 전 검사: 바꾼 앱이 안 켜지는 척(되돌리기 시험)
    ap.add_argument("--swap-quiet", action="store_true", help=argparse.SUPPRESS)   # 배포 전 검사: 알아서 받아 둔 것처럼, 앱을 끈 뒤에 바꿈
    ap.add_argument("--fail-start", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument(swap.SETTLE, dest="settle", action="store_true", help=argparse.SUPPRESS)      # 앱을 끈 뒤 바꾼 새 버전: 숨은 채로 창이 뜨는지만 보고 끝냄
    ap.add_argument(autostart.QUIET, dest="quiet", action="store_true", help=argparse.SUPPRESS)       # 디스코드가 켜져서 열림(autostart.py): 최소화한 채로
    ap.add_argument("--first-test", choices=("yes", "no", "close"), help=argparse.SUPPRESS)   # 배포 전 검사: 처음 켤 때의 물음에 답함
    ap.add_argument("--logout-test", action="store_true", help=argparse.SUPPRESS)  # 배포 전 검사: 창이 뜨면 로그아웃할 때처럼 닫힘
    a = ap.parse_args()
    if a.swap:
        sys.exit(swap.run(a.swap))
    if a.fail_start:
        sys.exit(1)
    if a.ready_check:
        from .selftest import quick
        sys.exit(quick(a.ready_check))
    if a.selftest:
        from .selftest import run
        sys.exit(run(a.selftest))
    if a.version:
        print(NAME, APP_VERSION)
        return
    if a.uninstall_data:
        sys.exit(cleanup.cli(a.yes))
    if not a.settle and (swap.hold([autostart.QUIET] if a.quiet else []) or not native.only_one(a.quiet)):
        sys.exit(0)
    testing = a.wipe_test or a.play_test or a.fade_test or a.size_test or a.bar_test or a.tray_test or a.swap_test or a.logout_test or a.drop_test
    consent = agree.First(not (a.settle or a.quiet or a.browser or testing) and agree.ask_now())      # 폴더를 만들기 전에 봄
    _logging()
    if consent.on:
        logging.getLogger("karly").info("처음 켬: 안에 든 것을 보여 주고 동의를 물음")
    swap.report("begin")
    if sys.platform == "win32" and getattr(sys, "frozen", False) and not a.browser:     # 묶은 앱만: 코드로 돌릴 때는 오류를 그대로 보는 편이 나음
        from . import winready
        if not winready.ready(a.quiet or a.settle):
            sys.exit(1)

    from .core import Core
    from .server import UIServer

    loop = asyncio.new_event_loop()
    loop.set_exception_handler(hung_up)
    ready = threading.Event()
    holder: dict = {}
    window_box: dict = {}

    def pick(what: str) -> list[str]:
        w = window_box.get("w")
        if w is None:
            return []
        import webview
        if what == "folder":
            res = w.create_file_dialog(webview.FOLDER_DIALOG)
        elif what == "picture":
            res = w.create_file_dialog(webview.OPEN_DIALOG, file_types=("그림 (*.jpg;*.jpeg;*.png;*.webp;*.bmp;*.heic)", "모든 파일 (*.*)"))
        elif what == "tools":                # 음악 도구: 읽기만 되는 형식과 영상도
            res = w.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True,
                                       file_types=("음악과 영상 (*.mp3;*.wav;*.flac;*.m4a;*.ogg;*.opus;*.aac;*.aiff;*.aif;*.wma;*.ape;*.wv;*.alac;*.m4b;*.m4r;*.mka;*.webm;*.mp4;*.mkv;*.mov)", "모든 파일 (*.*)"))
        else:
            res = w.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True,
                                       file_types=("음악 파일 (*.flac;*.wav;*.mp3;*.m4a;*.aac;*.ogg;*.opus;*.aiff;*.alac)",
                                                   "모든 파일 (*.*)"))
        return list(res or [])

    def save_as(name: str) -> str:
        w = window_box.get("w")
        if w is None:
            return ""
        import webview
        res = w.create_file_dialog(webview.FileDialog.SAVE, save_filename=name, file_types=("테마 파일 (*.marutheme)",) if name.endswith(".marutheme") else ("PNG 그림 (*.png)",))
        return str(res if isinstance(res, str) else (res or [""])[0])

    def quit_all() -> None:
        w = window_box.get("w")
        if w is not None:
            window_box["leaving"] = True
            w.destroy()

    def on_wipe() -> None:
        holder["wiped"] = True
        loop.call_later(1.5, quit_all)

    def run_loop() -> None:
        try:
            asyncio.set_event_loop(loop)
            core = Core(loop)
            core.first = consent
            core.resume.quiet = a.quiet
            if not a.settle and not consent.on:             # 숨은 채로 켜 볼 때는 묻는 창이 뜨지 않게 키체인도, 인터넷도 안 씀
                swap.report("keychain")
                core.vault.get()         # Mac이 키체인 사용을 물으면 답할 때까지 여기서 기다림(창은 그다음에 뜸)
            swap.report("ready")
            server = UIServer(core, pick=pick, on_wipe=on_wipe, save_as=save_as)
            loop.run_until_complete(server.start())
            if not a.settle and not consent.on:
                loop.run_until_complete(core.start())
            holder.update(core=core, server=server)
        finally:
            ready.set()
        loop.run_forever()

    threading.Thread(target=run_loop, daemon=True).start()
    ready.wait()
    if "core" not in holder:
        sys.exit(1)                      # 이유는 위 스레드가 기록(karly.log)에 남김
    core, server = holder["core"], holder["server"]

    log = logging.getLogger("karly")

    def shutdown() -> None:
        """소리, 칼리 연결, 상태 표시를 차례로 닫음. 두 번 불려도 한 번만."""
        if holder.get("closed"):
            return
        holder["closed"] = True
        fut = asyncio.run_coroutine_threadsafe(core.shutdown(), loop)
        try:
            fut.result(5)
        except Exception as e:
            log.warning("닫는 중 오류: %s", type(e).__name__)

    def leave() -> None:
        """정리를 다 한 뒤 바로 끝냄. 남은 스레드를 둔 채 보통 방법으로 끝내면
        Mac에서 '예기치 않게 종료되었습니다'가 뜰 수 있음."""
        if consent.on:
            pass                             # 동의하기 전: 감시를 넣은 적이 없음
        elif native.ending() or core.update.get("state") == "swapping":
            autostart.keep()                 # 컴퓨터를 끄거나 새 버전으로 바꾸는 중: 다음에도 디스코드와 함께 열림
            log.info("디스코드 감시는 그대로 둠")
        elif core._autostart_public():
            drop_watch()
        core.updater.keep_plan = bool(holder.get("wiped") or native.ending())      # 컴퓨터를 끄는 중이면 받아 둔 새 버전으로 바꾸지 않고 다음으로 미룸
        native.let_go()
        shutdown()
        if consent.on:                         # 동의하지 않고 닫음: 이번에 생긴 것만 지움
            cleanup.close_logs()
            cleanup.finish(dirs=consent.mine)
            if consent.no:
                agree.trash()
        elif holder.get("wiped"):
            logging.shutdown()
            cleanup.finish()
            agree.trash() or winapp.remove_self()
        else:
            log.info("%s 끝", NAME)
            logging.shutdown()
        os._exit(holder.get("code", 0))

    def drop_watch() -> None:
        try:
            autostart.remove(last=True)
        except Exception as e:
            log.warning("디스코드 감시를 빼지 못함: %s %s", type(e).__name__, e)

    def watch_discord() -> None:
        """설정대로 감시 기능을 넣거나 뺌. 창이 뜬 뒤에 부름: 켜지지 않는 앱을 감시 기능이 열지 않게."""
        core.window_up = True
        winapp.register()
        res = core.apply_discord_start()
        log.info("디스코드와 함께 열기: %s", res)

    use_window = not a.browser
    if use_window:
        try:
            import webview
        except ImportError:
            print("pywebview가 없어서 브라우저로 열어요.")
            use_window = False
    if not use_window:
        if a.settle:
            os._exit(1)
        webbrowser.open(server.url)
        if sys.stdout is not None:
            print(fit("{앱} 화면:"), server.url, "(Ctrl+C로 끄기)")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        shutdown()
        return

    w = webview.create_window(NAME, server.url, width=1200, height=780, min_size=(480, 420),
                              background_color="#0E0E12", **native.window_args(a.quiet or a.settle))
    if a.settle:
        native.settle(w, swap.want)
        w.events.loaded += lambda: (log.info("바꾼 앱의 창이 떴어요"), swap.report("window"), threading.Timer(0.3, os._exit, (0,)).start()) and None
        webview.start(private_mode=True, storage_path=str(paths.cache_dir() / "webview"))
        os._exit(1)
    window_box["w"] = w
    picture = lambda: core.settings.get("app_icon")

    def tools_busy() -> bool:
        if not (core.tools and core.tools.busy) or native.ending():
            return False
        show()
        core.emit("confirm_tools", {})
        return True

    def quit_app() -> None:
        """끝내기: 묻지 않고 닫음. 송출 중이면 그 물음은 그대로. 도구가 파일을 만드는 중이면 한 번 물음."""
        if tools_busy():
            return
        window_box["leaving"] = True
        w.destroy()

    def small(show):
        window_box["mini"] = m = tray.Mini(w, server.url.replace("/?", "/mini?"), show, lambda: core.settings.get("bar_look"))
        return m
    show = native.attach(w, a.quiet, quit_app, picture, small)
    x = leaving.Leave(lambda: core.settings.get("close_to"), lambda: core.window_up and native.can_stay(), lambda: (show(), core.emit("ask_close", {})),
                      lambda: native.stay(w), quit_app)
    core.stay, core.mini_on = native.STAY, native.WIN and tray.PLAYER
    asks = lambda: core.settings.get("close_to") == "tray" or not core._sharing_now()      # 송출 중이면 넘길지 묻는 창이 먼저(숨기기도 거기 있음)
    native.on_red(lambda: not consent.on and not window_box.get("confirmed") and asks() and not x.press())
    bar = frame.Frame(w, lambda: bool(core.settings.get("own_bar")), lambda: core.settings.get("bar_look"), picture, lambda on: loop.call_soon_threadsafe(core.bar_is, on), a.bar_fail)
    core.autostart = autostart
    near = beside.make(w, lambda state: loop.call_soon_threadsafe(core.beside_is, state), lambda n: loop.call_soon_threadsafe(core.beside_wide, n))
    core.beside_on = {"on": False, "narrow": False} if near else None
    core.full = full.Full(w, bar, lambda: bool((core.beside_on or {}).get("on")))
    w.events.loaded += lambda: (logging.getLogger("karly").info("앱 창에 화면이 떴어요"), swap.report("window")) and None
    w.events.loaded += lambda: None if consent.on else watch_discord()     # 창이 떴다고 알린 다음에(업데이트가 되돌려지면 새 앱은 감시를 넣지 않은 채 끝남)
    if a.swap_test:
        async def swap_test() -> None:
            core.updater.start_args = ["--fail-start"] if a.swap_fail else []
            if a.swap_quiet:
                core.updater.hidden = True
                await core.updater.install_zip(Path(a.swap_test), APP_VERSION)
                await asyncio.to_thread(swap.hand_over, core.updater.plan, True)
                core.updater.keep_plan, core.updater.s["state"] = True, "swapping"
                window_box["leaving"] = True
                return w.destroy()
            core.updater.job = asyncio.create_task(core.updater._guarded(core.updater.install_zip(Path(a.swap_test), APP_VERSION)))
        first_swap = threading.Event()
        w.events.loaded += lambda: None if first_swap.is_set() else (first_swap.set(), asyncio.run_coroutine_threadsafe(swap_test(), loop)) and None
    if a.logout_test:
        w.events.loaded += lambda: threading.Timer(2, native.fake_logout, (w,)).start()
    if a.wipe_test:
        w.events.loaded += lambda: asyncio.run_coroutine_threadsafe(server.wipe(), loop) and None

    if a.play_test:
        def play_test() -> None:
            from . import media
            core.player.play(media.probe_file(a.play_test))
            threading.Timer(1.5, lambda: logging.getLogger("karly").info(
                "시험 소리 재생=%s 스피커=%s %s", core.player.playing, not core.player.null_output, core.player.error)).start()
        w.events.loaded += play_test
    if a.fade_test:
        async def fade_test() -> None:
            core.access.on = False           # 로그인 없이 소리만 봄(화면은 그대로 잠겨 있음)
            await core.add_files([a.fade_test, a.fade_test], play=True)
            await core.seek(core.current.duration_ms - 10000)
            while not core.player.state()["fading"]:
                await asyncio.sleep(0.05)
            logging.getLogger("karly").info("시험 소리 겹치는 중 스피커=%s %s", not core.player.null_output, core.player.error)
        w.events.loaded += lambda: asyncio.run_coroutine_threadsafe(fade_test(), loop) and None
    if a.size_test:
        def size_test() -> None:
            from .selftest import sizes
            holder["code"] = 0 if sizes(w) else 1
            quit_app()
        first = threading.Event()        # 화면이 두 번 불려도 한 번만
        w.events.loaded += lambda: None if first.is_set() else (first.set(), threading.Thread(target=size_test, daemon=True).start()) and None

    if a.bar_test:
        def bar_test() -> None:
            from .selftest import mac_bar
            holder["code"] = 0 if mac_bar(w, a.bar_test == "on") else 1
            quit_app()
        once = threading.Event()
        w.events.loaded += lambda: None if once.is_set() else (once.set(), threading.Thread(target=bar_test, daemon=True).start()) and None

    if a.tray_test:
        def tray_test() -> None:
            from .selftest import tray as look
            mini = window_box.get("mini")                  # 창이 만들어질 때 생겨서 여기서 봄(위에서는 아직 없음)
            holder["code"] = 0 if mini and look(w, mini, native._icon, core) else 1
            quit_app()
        begun = threading.Event()
        w.events.loaded += lambda: None if begun.is_set() else (begun.set(), threading.Thread(target=tray_test, daemon=True).start()) and None

    if a.beside_test:
        def beside_test() -> None:
            from .selftest import beside as look
            holder["code"] = 0 if look(w, near, a.beside_test, core, loop) else 1
            quit_app()
        near_once = threading.Event()
        w.events.loaded += lambda: None if near_once.is_set() else (near_once.set(), threading.Thread(target=beside_test, daemon=True).start()) and None

    if a.full_test:
        def full_test() -> None:
            from .selftest import full as look
            try:
                holder["code"] = 0 if look(w, core, loop) else 1
            finally:
                quit_app()
        full_once = threading.Event()
        w.events.loaded += lambda: None if full_once.is_set() else (full_once.set(), threading.Thread(target=full_test, daemon=True).start()) and None

    if a.drop_test:
        def drop_test() -> None:
            from .selftest import drops
            try:
                holder["code"] = 0 if drops(w, a.drop_test, core, loop) else 1
            finally:
                quit_app()
        drop_once = threading.Event()
        w.events.loaded += lambda: None if drop_once.is_set() else (drop_once.set(), threading.Thread(target=drop_test, daemon=True).start()) and None

    def on_closing():
        # 윈도우: 창의 X와 Alt+F4도 여기로 옴. 앱이 스스로 닫는 것(끝내기, 업데이트, 지우기)과 컴퓨터를 끄는 것은 안 물음
        going = window_box.get("confirmed") or window_box.get("leaving") or holder.get("wiped") or consent.on or native.ending()
        window_box["leaving"] = False
        if native.WIN and not going and asks() and not x.press():
            return False
        # 다 같이 듣는 중이면 닫기 전에 물어봄(화면이 '넘기고 닫기 / 숨겨 두기'를 보여 줌)
        if core._sharing_now() \
                and not window_box.get("confirmed") and not native.ending():
            show()                       # 최소화했거나 숨겨 둔 창이면 묻는 것이 안 보임
            core.emit("confirm_close", {})
            return False
        if not going and tools_busy():
            return False
        if sys.platform == "darwin" and not holder.get("wiped"):
            leave()                      # Cmd+Q와 독의 '종료'는 아래 webview.start 뒤로 돌아오지 않아서 여기서 정리함
        return True
    w.events.closing += on_closing
    def seen(on: bool) -> None:
        """창이 안 보이면 유튜브 영상을 멈추고, 다시 보이면 이어서(video.show). 창 쪽 스레드에서 불려서 앱의 차례로 넘김."""
        if not loop.is_closed():
            loop.call_soon_threadsafe(core.video.show, on)
    native.seen = seen
    w.events.minimized += lambda: (core.looking(""), seen(False)) and None       # 내려간 창의 화면은 쉴 수 있어서 여기서도
    w.events.restored += lambda: seen(True)
    w.events.maximized += lambda: seen(True)

    def confirm_close() -> None:
        window_box["confirmed"] = True
        w.destroy()
    async def agreed() -> None:
        """처음의 물음에 동의함: 이제부터 보통 때처럼."""
        consent.on = False
        core.settings.save()                 # 다음부터는 묻지 않음
        await asyncio.to_thread(core.vault.get)
        await core.start()
        loop.run_in_executor(None, watch_discord)
    if a.first_test:
        async def first_test() -> None:
            log.info("처음 묻기: %s %s", consent.on, consent.parts)
            if a.first_test != "close":
                await (core.agree() if a.first_test == "yes" else core.refuse())
            await asyncio.sleep(3)
            quit_app()
        w.events.loaded += lambda: asyncio.run_coroutine_threadsafe(first_test(), loop) and None
    core.window_ops = {"agreed": agreed, "quit": quit_app, "close": confirm_close, "hide": lambda: (core.looking(""), native.hide(w)),
                       "icon": lambda: (threading.Thread(target=native.set_picture, args=(w, picture), daemon=True).start(), bar.picture()),
                       **({"beside": near} if near else {}), "bar": bar.apply, "bar_look": bar.look, "leave": x.answer, "mini": lambda **k: window_box["mini"].tell(**k) if "mini" in window_box else None}
    if core.tools:
        from . import tools
        try:
            tools.take_drops()               # 끌어다 놓은 파일의 자리를 창이 받아 두게
        except Exception as e:
            log.warning("끌어다 놓기를 켜지 못함: %s", type(e).__name__)
    webview.start(private_mode=True, storage_path=str(paths.cache_dir() / "webview"))
    leave()
