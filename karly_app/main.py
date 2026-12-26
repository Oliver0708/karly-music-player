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

from . import APP_NAME, APP_VERSION, autostart, cleanup, native, paths, swap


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
    log.info("%s %s 시작 (%s)", APP_NAME, APP_VERSION, sys.platform)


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
    ap.add_argument("--ready-check", metavar="결과파일", help=argparse.SUPPRESS)   # 업데이트: 바꾸기 전에 새 앱이 도는지 봄(selftest보다 짧음)
    ap.add_argument("--swap", metavar="계획", help=argparse.SUPPRESS)              # 업데이트: 앱이 꺼지면 바꾸는 도우미(swap.py)
    ap.add_argument("--swap-test", metavar="zip", help=argparse.SUPPRESS)          # 배포 전 검사: 받기만 빼고 이 zip으로 업데이트를 해 봄
    ap.add_argument("--swap-fail", action="store_true", help=argparse.SUPPRESS)    # 배포 전 검사: 바꾼 앱이 안 켜지는 척(되돌리기 시험)
    ap.add_argument("--fail-start", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument(autostart.QUIET, dest="quiet", action="store_true", help=argparse.SUPPRESS)       # 디스코드가 켜져서 열림(autostart.py): 최소화한 채로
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
        print(APP_NAME, APP_VERSION)
        return
    if a.uninstall_data:
        sys.exit(cleanup.cli(a.yes))
    if swap.hold() or not native.only_one(a.quiet):
        sys.exit(0)
    _logging()
    swap.report("begin")
    if sys.platform == "win32" and getattr(sys, "frozen", False) and not a.browser:     # 묶은 앱만: 코드로 돌릴 때는 오류를 그대로 보는 편이 나음
        from . import winready
        if not winready.ready(a.quiet):
            sys.exit(1)

    from .core import Core
    from .server import UIServer

    loop = asyncio.new_event_loop()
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
        else:
            res = w.create_file_dialog(webview.OPEN_DIALOG, allow_multiple=True,
                                       file_types=("음악 파일 (*.flac;*.wav;*.mp3;*.m4a;*.aac;*.ogg;*.opus;*.aiff;*.alac)",
                                                   "모든 파일 (*.*)"))
        return list(res or [])

    def quit_all() -> None:
        w = window_box.get("w")
        if w is not None:
            w.destroy()

    def on_wipe() -> None:
        holder["wiped"] = True
        loop.call_later(1.5, quit_all)

    def run_loop() -> None:
        try:
            asyncio.set_event_loop(loop)
            core = Core(loop)
            swap.report("keychain")
            core.vault.get()             # Mac이 키체인 사용을 물으면 답할 때까지 여기서 기다림(창은 그다음에 뜸)
            swap.report("ready")
            server = UIServer(core, pick=pick, on_wipe=on_wipe)
            loop.run_until_complete(server.start())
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
        if native.ending() or core.update.get("state") == "swapping":
            autostart.keep()                 # 컴퓨터를 끄거나 새 버전으로 바꾸는 중: 다음에도 디스코드와 함께 열림
            log.info("디스코드 감시는 그대로 둠")
        elif core._autostart_public():
            drop_watch()
        native.let_go()
        shutdown()
        if holder.get("wiped"):
            logging.shutdown()
            cleanup.finish()
        else:
            log.info("%s 끝", APP_NAME)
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
        webbrowser.open(server.url)
        if sys.stdout is not None:
            print("Karly 화면:", server.url, "(Ctrl+C로 끄기)")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        shutdown()
        return

    w = webview.create_window(APP_NAME, server.url, width=1200, height=780, min_size=(480, 420),
                              background_color="#0E0E12", **native.window_args(a.quiet))
    window_box["w"] = w
    show = native.attach(w, a.quiet, w.destroy)
    core.autostart = autostart
    w.events.loaded += lambda: (logging.getLogger("karly").info("앱 창에 화면이 떴어요"), swap.report("window")) and None
    w.events.loaded += watch_discord     # 창이 떴다고 알린 다음에(업데이트가 되돌려지면 새 앱은 감시를 넣지 않은 채 끝남)
    if a.swap_test:
        async def swap_test() -> None:
            core.updater.start_args = ["--fail-start"] if a.swap_fail else []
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
            w.destroy()
        first = threading.Event()        # 화면이 두 번 불려도 한 번만
        w.events.loaded += lambda: None if first.is_set() else (first.set(), threading.Thread(target=size_test, daemon=True).start()) and None

    def on_closing():
        # 다 같이 듣는 중이면 닫기 전에 물어봄(화면이 '넘기고 닫기 / 숨겨 두기'를 보여 줌)
        if core.together and core.together.get("run") and core.together["run"].phase in ("live", "paused") \
                and not window_box.get("confirmed") and not native.ending():
            show()                       # 최소화했거나 숨겨 둔 창이면 묻는 것이 안 보임
            core.emit("confirm_close", {})
            return False
        if sys.platform == "darwin" and not holder.get("wiped"):
            leave()                      # Cmd+Q와 독의 '종료'는 아래 webview.start 뒤로 돌아오지 않아서 여기서 정리함
        return True
    w.events.closing += on_closing

    def confirm_close() -> None:
        window_box["confirmed"] = True
        w.destroy()
    core.window_ops = {"close": confirm_close, "hide": lambda: native.hide(w)}
    webview.start(private_mode=True, storage_path=str(paths.cache_dir() / "webview"))
    leave()
