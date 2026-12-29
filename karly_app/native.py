"""앱 창을 최소화해서 켜기, 윈도우 작업표시줄 오른쪽 아이콘, 앱이 왜 닫히는지 알아보기, 두 번 켜지지 않게 하기.

창을 띄우는 pywebview에 없는 것만 Mac과 윈도우의 기능을 바로 씀. 안 되면 기록만 남기고 보통 때처럼 돎.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
from typing import Callable, Optional

from . import autostart, paths
from .names import NAME, fit

MAC, WIN = sys.platform == "darwin", sys.platform == "win32"
log = logging.getLogger("karly.native")
_ending = False                 # 윈도우: 지금 닫히는 것이 컴퓨터 끄기나 로그아웃 때문인지
_icon = None
_mutex = None


def soft(fn):
    """이 컴퓨터의 창 기능이 달라서 안 되더라도 앱은 계속 돌게."""
    def run(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:
            log.warning("%s: %s %s", fn.__name__, type(e).__name__, e)
            return None
    return run


# -------------------------------------------------------------------- 붙여넣기 (글 칸의 우클릭. 창(pywebview)이 컴퓨터의 메뉴를 비워 두어서 앱의 메뉴로 함)
@soft
def _clip() -> str:
    import ctypes
    from ctypes import wintypes as w
    u, k = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    u.OpenClipboard.argtypes, u.GetClipboardData.argtypes, u.GetClipboardData.restype = [w.HWND], [w.UINT], w.HANDLE
    k.GlobalLock.argtypes, k.GlobalLock.restype, k.GlobalUnlock.argtypes = [w.HGLOBAL], ctypes.c_void_p, [w.HGLOBAL]
    for _ in range(10):                          # 다른 앱이 잠깐 쥐고 있을 수 있음
        if u.OpenClipboard(None):
            break
        time.sleep(0.02)
    else:
        return ""
    try:
        h = u.GetClipboardData(13)               # CF_UNICODETEXT
        p = k.GlobalLock(h) if h else None
        if not p:
            return ""
        try:
            return ctypes.wstring_at(p)[:20000]
        finally:
            k.GlobalUnlock(h)
    finally:
        u.CloseClipboard()


def clip_text() -> str:
    """복사해 둔 글. 글이 아니거나 못 읽으면 빈 글."""
    return (_clip() or "") if WIN else ""


@soft
def mac_paste() -> bool:
    """Mac: '편집 > 붙여넣기'와 같은 일을 창에게 시킴. 글은 창이 바로 받고 앱은 읽지 않음. 붙여넣을 글이 없으면 False."""
    import AppKit
    from PyObjCTools import AppHelper
    if not AppKit.NSPasteboard.generalPasteboard().availableTypeFromArray_([AppKit.NSPasteboardTypeString]):
        return False
    AppHelper.callAfter(lambda: AppKit.NSApplication.sharedApplication().sendAction_to_from_("paste:", None, None))
    return True


def reveal(path: str) -> bool:
    """파일을 골라서 그 폴더를 열어 보임."""
    try:
        if WIN:
            subprocess.Popen(f'explorer /select,"{path}"')
        else:
            subprocess.Popen(["open", "-R", path] if sys.platform == "darwin" else ["xdg-open", os.path.dirname(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True


# -------------------------------------------------------------------- 두 번 켜지지 않게 (윈도우. Mac은 Mac이 막아 줌)
def only_one(quiet: bool) -> bool:
    """켜도 되면 True. 이미 켜져 있으면 그 창을 보여 주게 하고 False. 켜진 앱이 5초 동안 답이 없으면 그냥 켬."""
    global _mutex
    if not WIN:
        return True
    import ctypes
    k = autostart._k32()
    ctypes.set_last_error(0)
    h = k.CreateMutexW(None, False, autostart.MUTEX)
    if ctypes.get_last_error() != 183:            # ERROR_ALREADY_EXISTS
        _mutex = h
        return True
    heard = quiet
    if not quiet:
        ev = k.CreateEventW(None, False, False, autostart.SHOW)
        ctypes.windll.user32.AllowSetForegroundWindow(-1)            # 켜져 있던 앱이 창을 맨 앞으로 가져올 수 있게
        end = time.monotonic() + 5
        while not heard and time.monotonic() < end:
            k.SetEvent(ev)
            time.sleep(0.2)
            heard = k.WaitForSingleObject(ev, 0) == 0x102            # 켜진 앱이 신호를 가져갔음
        k.CloseHandle(ev)
    if heard:
        k.CloseHandle(h)
        return False
    _mutex = h
    return True


def let_go() -> None:
    """닫히기 시작함: 마저 정리하는 동안 앱을 다시 열 수 있게."""
    global _mutex
    if _mutex:
        autostart._k32().CloseHandle(_mutex)
        _mutex = None


def _listen(w, show: Callable[[], None]) -> None:
    k = autostart._k32()
    ev = k.CreateEventW(None, False, False, autostart.SHOW)
    while ev and k.WaitForSingleObject(ev, 0xFFFFFFFF) == 0:
        w.events.shown.wait(60)                   # 켜지는 중에 온 신호면 창이 생긴 뒤에
        show()


# -------------------------------------------------------------------- 왜 닫히는지
@soft
def ending() -> bool:
    """사람이 끈 것이 아니라 컴퓨터가 꺼지거나 로그아웃해서 닫히는 중인지. Mac은 닫히는 순간(closing)에만 알 수 있음."""
    if WIN:
        import ctypes
        return _ending or bool(ctypes.windll.user32.GetSystemMetrics(0x2000))        # SM_SHUTTINGDOWN
    if MAC:
        import Foundation
        ev = Foundation.NSAppleEventManager.sharedAppleEventManager().currentAppleEvent()
        why = ev.attributeDescriptorForKeyword_(_code("why?")) if ev is not None else None        # 로그아웃, 다시 시동, 시스템 종료 때만 까닭이 적혀 옴
        return why is not None and why.typeCodeValue() != _code("quia")
    return False


def _code(four: str) -> int:
    return int.from_bytes(four.encode(), "big")


# -------------------------------------------------------------------- 창
def window_args(quiet: bool) -> dict:
    """디스코드 때문에 켜졌으면 창을 띄우지 않고 시작."""
    return {"hidden": True} if quiet and (MAC or WIN) else {}


_asked: Optional[Callable[[], None]] = None      # Mac: 숨은 채로 켜 보는 중에 독의 아이콘을 누르면 창 대신 이것


def settle(w, asked: Callable[[], None]) -> None:
    """바꾼 앱을 숨은 채로 켜 볼 때: Mac에서 앞으로 나서지 않게 하고, 그 사이 앱을 여는 것은 적어 둠."""
    global _asked
    _asked = asked
    if MAC:
        _dock(True)


def attach(w, quiet: bool, quit_: Callable[[], None], which: Callable[[], str] = lambda: PICTURE, mini=None) -> Callable[[], None]:
    """창에 붙임. 창을 앞으로 가져오는 함수를 돌려줌. mini(show)는 윈도우 아이콘을 누르면 나올 작은 플레이어(tray.Mini)를 만듦."""
    def show() -> None:
        _show(w)
    if WIN:
        w.events.before_show += lambda: _tray(w, show, quit_, which, mini)
        threading.Thread(target=_listen, args=(w, show), daemon=True).start()
    if MAC:
        _dock(quiet)                              # 앱이 delegate를 정하기 전에. quiet면 창은 숨은 채로 두고(window_args), 독의 아이콘을 누르면 나옴
        if which() != PICTURE:
            w.events.loaded += lambda: set_picture(w, which)      # 숨은 채로 시작해도 불림
    return show


seen: Callable[[bool], None] = lambda on: None       # 창을 숨기거나 다시 보일 때 부름(영상은 안 보이는 채로 틀지 않음)


@soft
def _show(w) -> None:
    seen(True)
    if WIN:
        form = w.native
        import System.Windows.Forms as Forms
        from System import Func, Type

        def go():
            form.Show()
            if form.WindowState == Forms.FormWindowState.Minimized:
                form.WindowState = Forms.FormWindowState.Normal
            form.Activate()
        form.Invoke(Func[Type](go)) if form.InvokeRequired else go()
    else:
        if MAC:
            w.restore()
        w.show()


STAY = "tray" if WIN else "dock" if MAC else ""      # 창만 닫으면 앱이 남는 곳
_red = False                                          # Mac: 창의 빨간 버튼을 받아 왔는지


def can_stay() -> bool:
    """창을 닫아도 다시 열 길이 있는지: 윈도우는 작업표시줄 오른쪽 아이콘, Mac은 독."""
    return bool(_icon and _icon.Visible) if WIN else _red


def stay(w) -> None:
    """창만 닫고 앱은 켜 둠."""
    seen(False)
    w.hide()


@soft
def on_red(kept: Callable[[], bool]) -> None:
    """Mac: 창의 빨간 버튼과 Cmd+W. kept가 True면 창을 안 닫음(숨겼거나 묻는 중). Cmd+Q와 독의 종료는 여기로 안 옴."""
    global _red
    if not MAC:
        return
    import objc
    from webview.platforms import cocoa
    view = cocoa.BrowserView

    def windowShouldClose_(self, window):
        i = view.get_instance("window", window)
        return False if kept() else bool(view.should_close(i.pywebview_window))
    objc.classAddMethods(view.WindowDelegate, [objc.selector(windowShouldClose_, signature=b"Z@:@")])
    _red = True


def hide(w) -> None:
    """'숨겨 두기': 윈도우는 작업표시줄 오른쪽 아이콘으로, Mac은 독으로."""
    seen(False)
    w.minimize() if MAC else w.hide()


@soft
def _dock(quiet: bool) -> None:
    """Mac: 독의 아이콘을 누르면 숨은 창이 나오게. quiet면 켜지면서 하던 일의 앞으로 나서지 않게."""
    import objc
    from webview.platforms import cocoa
    view = cocoa.BrowserView

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):
        if _asked:
            _asked()
        elif not visible:
            for i in list(view.instances.values()):
                _show(i.pywebview_window)
        return True
    objc.classAddMethods(view.AppDelegate, [objc.selector(applicationShouldHandleReopen_hasVisibleWindows_, signature=b"Z@:@Z")])
    if quiet:
        real = view.app

        class Still:
            """처음 켤 때 pywebview가 앱을 맨 앞으로 가져오는 것만 건너뜀. 나머지는 진짜 앱에 그대로 넘김."""
            def __getattr__(self, name):
                return getattr(real, name)

            def activateIgnoringOtherApps_(self, _):
                view.app = real
        view.app = Still()


# -------------------------------------------------------------------- 앱 아이콘 (설정 app_icon)
PICTURE = "violet"                                    # 앱 파일에 박혀 있는 그림. 고른 그림을 못 읽으면 이것


@soft
def set_picture(w, which: Callable[[], str]) -> None:
    """켜져 있는 동안 보이는 그림을 고른 것으로. 앱 파일은 안 건드려서, 끄면 PICTURE로 돌아감. which는 그리는 순간에 물음(잇달아 눌러도 마지막 것)."""
    if WIN:
        from System import Func, Type
        form = w.native

        def go():
            small = _picture(form, which())
            if small and _icon:
                _icon.Icon = small
        form.Invoke(Func[Type](go)) if form.InvokeRequired else go()
    elif MAC:
        from PyObjCTools import AppHelper
        AppHelper.callAfter(_dock_picture, which)


@soft
def _dock_picture(which: Callable[[], str]) -> None:
    """Mac: 독의 그림. None을 주면 앱에 박혀 있는 그림으로 돌아감."""
    import AppKit
    name, img = which(), None
    if name != PICTURE:
        img = AppKit.NSImage.alloc().initWithContentsOfFile_(str(paths.resource("ui", f"dock-{name}.icns")))
        if img is None:
            log.warning("아이콘을 읽지 못해서 처음 그림을 씀: %s", name)
    AppKit.NSApplication.sharedApplication().setApplicationIconImage_(img)


def _picture(form, name: str):
    """윈도우: 창 제목 줄과 작업표시줄의 그림. 돌려주는 것은 작업표시줄 오른쪽에 쓸 작은 그림(크기에 맞는 것을 골라야 안 뭉개짐)."""
    for one in dict.fromkeys((name, PICTURE)):
        try:
            from System.Drawing import Icon
            from System.Windows.Forms import SystemInformation
            file = str(paths.resource("ui", f"icon-{one}.ico"))
            big, small = Icon(file), Icon(file, SystemInformation.SmallIconSize)
            form.Icon = big
            return small
        except Exception as e:
            log.warning("아이콘을 읽지 못함(%s): %s %s", one, type(e).__name__, e)
    return None


@soft
def redraw(root) -> None:
    """새 버전으로 바꾼 뒤 한 번: 컴퓨터가 기억해 둔 옛 아이콘 대신 새 그림을 다시 읽게."""
    if WIN:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x1000, None, None)      # SHCNE_ASSOCCHANGED, SHCNF_FLUSH
    elif MAC and root:
        os.utime(root)                            # 고친 때가 바뀌면 Finder와 독이 다시 읽음


@soft
def _tray(w, show: Callable[[], None], quit_: Callable[[], None], which: Callable[[], str], mini=None) -> None:
    """윈도우: 작업표시줄 오른쪽의 작은 아이콘. 누르면 작은 플레이어가(없으면 창이) 나오고, 오른쪽 버튼을 누르면 끝낼 수 있음. 창과 같은 스레드에서 불림."""
    global _icon
    import System.Windows.Forms as Forms
    form = w.native
    small = _picture(form, which())

    def closing(_, e):
        global _ending
        _ending = e.CloseReason == Forms.CloseReason.WindowsShutDown
        if _ending or e.CloseReason == Forms.CloseReason.TaskManagerClosing:
            e.Cancel = False                      # 묻느라 컴퓨터 끄기를 막지 않게(이 함수는 앱이 묻는 것보다 나중에 불림)
    form.FormClosing += closing
    menu = Forms.ContextMenuStrip()
    for text, fn in ((fit("{앱} 열기"), show), ("끝내기", quit_)):
        item = Forms.ToolStripMenuItem(text)
        item.Click += lambda _s, _e, fn=fn: fn()
        menu.Items.Add(item)
    try:
        small_one = mini(show) if mini else None
        if small_one:
            from . import tray
            tray.dress(menu, small_one.look)
    except Exception as e:                        # 꾸미기가 안 돼도 열기와 끝내기는 있어야 함
        log.warning("작업표시줄 메뉴 꾸미기: %s %s", type(e).__name__, e)
        small_one = None
    icon = Forms.NotifyIcon()
    icon.Icon, icon.Text, icon.ContextMenuStrip = small or form.Icon, NAME, menu
    icon.MouseClick += lambda _s, e: (small_one.click if small_one else show)() if e.Button == Forms.MouseButtons.Left else None
    if small_one:
        icon.MouseDoubleClick += lambda _s, e: small_one.big() if e.Button == Forms.MouseButtons.Left else None
    icon.Visible = True
    _icon = icon

    def closed(_s, _e):
        icon.Visible = False                      # 안 지우면 마우스를 올릴 때까지 빈 아이콘이 남음
        icon.Dispose()
        if small_one:
            small_one.end()
    form.FormClosed += closed


# -------------------------------------------------------------------- 배포 전 검사
@soft
def fake_logout(w) -> None:
    """컴퓨터를 끌 때 앱이 받는 것과 같은 신호를 스스로에게 보냄."""
    if WIN:
        import ctypes
        hwnd = ctypes.c_void_p(int(w.native.Handle.ToInt64()))
        for msg, yes in ((0x11, 0), (0x16, 1)):                      # WM_QUERYENDSESSION, WM_ENDSESSION
            ctypes.windll.user32.SendMessageW(hwnd, msg, ctypes.c_void_p(yes), ctypes.c_void_p(0x80000000))
    elif MAC:
        import Foundation
        from PyObjCTools import AppHelper
        D = Foundation.NSAppleEventDescriptor

        def go():
            ev = D.appleEventWithEventClass_eventID_targetDescriptor_returnID_transactionID_(_code("aevt"), _code("quit"), D.currentProcessDescriptor(), -1, 0)
            ev.setAttributeDescriptor_forKeyword_(D.descriptorWithTypeCode_(_code("rlgo")), _code("why?"))
            res, err = ev.sendEventWithOptions_timeout_error_(1, 5, None)
            log.info("시험 로그아웃 신호: %s", err)
        AppHelper.callAfter(go)
