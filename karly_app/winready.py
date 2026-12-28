"""윈도우: 앱 창을 띄우기 전에 필요한 것을 챙김. 안 되면 영어 오류 대신 무엇을 하면 되는지 말해 줌.

인터넷에서 받은 zip을 풀면 윈도우가 파일마다 '받은 파일' 표시(Zone.Identifier)를 붙이는데, .NET은 표시가 있는 부품을 안 엶.
그래서 켤 때 앱 폴더 안의 우리 파일에서만 그 표시를 뗌. 실행 파일(exe)의 표시는 그대로 둠: 처음 켤 때 윈도우가 묻는 것은 윈도우가 정할 일.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

from . import FILE_NAME
from .names import NAME, fit

log = logging.getLogger("karly.winready")
MARK = ":Zone.Identifier"
NET_PARTS = ("pythonnet", "clr_loader", "webview")       # 표시가 있으면 못 여는 부품이 든 곳(_internal 안)
NET_472 = 461808                                         # 창 부품이 바라는 .NET Framework 4.7.2. 윈도우 10(2018년 뒤)과 11에는 들어 있음
NET_PAGE = "https://dotnet.microsoft.com/download/dotnet-framework/net48"
VIEW_PAGE = "https://developer.microsoft.com/microsoft-edge/webview2/"


def _marked(p: str) -> bool:
    try:
        os.close(os.open(p + MARK, os.O_RDONLY))
        return True
    except OSError:
        return False


def _files(folder: Path):
    for at, dirs, names in os.walk(folder):              # 링크나 다른 폴더로 이어진 자리는 안 따라감
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(at, d)) and not getattr(os.path, "isjunction", os.path.islink)(os.path.join(at, d))]
        for n in names:
            yield os.path.join(at, n)


def unmark(root: Optional[Path] = None) -> bool:
    """우리 파일의 '받은 파일' 표시를 뗌. 창 부품에 표시가 안 남았으면 True. 표시가 없으면 부품 폴더 셋만 보고 끝나서 빠름."""
    root = root or Path(sys.executable).parent
    inside = root / "_internal"
    parts = [f for n in NET_PARTS for f in _files(inside / n)]
    if not any(_marked(f) for f in parts):
        return True
    from .swap import OURS
    ours = [str(root / n) for n in OURS if n != f"{FILE_NAME}.exe" and (root / n).is_file()]     # 받은 폴더에 바로 푼 경우 옆의 남의 파일은 안 건드림
    for f in [*_files(inside), *ours]:
        try:
            os.remove(f + MARK)
        except OSError:                                  # 표시가 없거나, 읽기만 되는 폴더
            pass
    return not any(_marked(f) for f in parts)


def _net() -> int:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full") as k:
            return int(winreg.QueryValueEx(k, "Release")[0])
    except (OSError, ValueError):
        return 0


def trouble(load=None) -> Optional[tuple[str, str]]:
    """창을 띄울 수 없는 까닭과 받는 곳 주소. 괜찮으면 None."""
    try:
        view = (load or _load)()
    except Exception as e:
        log.warning("창 부품을 못 엶: %s %s", type(e).__name__, str(e)[:300])
        if _net() < NET_472:
            return (fit("{앱}를 열려면 Microsoft .NET Framework 4.8이 있어야 해요.\n\n확인을 누르면 Microsoft의 받는 곳을 열어요. 설치하고 컴퓨터를 다시 켠 뒤 {앱}를 열어 주세요."), NET_PAGE)
        if not unmark():
            return (fit("윈도우가 인터넷에서 받은 파일을 막아서 {앱}를 열지 못했어요. 이 폴더에서는 풀 수가 없어요.\n\n"
                    "받는 곳에서 Karly-Music-Player.exe를 받아 설치한 다음, 시작 메뉴에서 {앱}를 열어 주세요."), "")
        from . import paths
        return (fit("{앱}의 창을 여는 부품을 불러오지 못했어요.\n\n") + f"받는 곳에서 Karly-Music-Player.exe를 받아 다시 설치해 주세요. 그래도 안 되면 이 기록을 보내 주세요.\n{paths.log_dir() / 'karly.log'}", "")
    if view == "mshtml":
        return (fit("{앱}를 열려면 Microsoft Edge WebView2가 있어야 해요. 윈도우 11에는 들어 있고, 윈도우 10에는 없을 때가 있어요.\n\n"
                "확인을 누르면 Microsoft의 받는 곳을 열어요. Evergreen Bootstrapper를 받아 설치한 뒤 {앱}를 다시 열어 주세요."), VIEW_PAGE)
    return None


def _load() -> str:
    from webview.platforms import winforms
    return winforms.renderer


def ready(quiet: bool = False) -> bool:
    """창을 띄울 수 있으면 True. 아니면 까닭을 창으로 말하고 False."""
    why = trouble()
    if why is None:
        return True
    text, page = why
    log.error("창을 띄울 수 없음: %s", " ".join(text.split()))
    from . import swap
    if quiet or (swap.home() / "opened.json").exists():      # 디스코드 때문에 켜졌거나 업데이트로 막 바뀐 앱: 묻지 않고 끝나서 쓰던 앱으로 되돌아가게
        return False
    import ctypes
    yes = ctypes.windll.user32.MessageBoxW(None, text, NAME, (0x1 if page else 0x0) | 0x40 | 0x10000 | 0x40000)
    if page and yes == 1:
        import webbrowser
        webbrowser.open(page)
    return False
