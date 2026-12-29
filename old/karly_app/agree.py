"""처음 켤 때: 앱 안에 무엇이 들어 있는지 보여 주고 동의를 받음. 그 전에는 인터넷도 키체인도 안 쓰고, 설정도 안 적음.

윈도우는 설치 파일이 먼저 물으므로(packaging/setup) 여기서는 묻지 않음. 그래서 보통은 Mac에서만 나오고, 윈도우에서는 업데이트용 zip을 풀어 바로 켠 사람에게만 나옴.
전에 쓰던 사람(설정 폴더가 있음)에게는 절대 묻지 않음: 동의 안 함을 눌러 로그인과 플레이리스트를 잃는 일이 없게.
동의하지 않거나 그냥 닫으면, 이번에 켜면서 생긴 것만 지움. 동의 안 함을 고르고 닫으면 Mac에서는 앱을 휴지통으로 옮김.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

from . import paths, swap, winapp

MAC = sys.platform == "darwin"
log = logging.getLogger("karly.agree")


class First:
    """on: 아직 묻는 중. no: 동의 안 함을 골랐음. 아무것도 적기 전에(로그보다 먼저) 만들어야 함."""

    def __init__(self, ask: bool) -> None:
        self.on = ask and not paths.data_dir().exists()
        self.no = False
        self.mine = [d for d in paths.all_dirs() if not d.exists()] if self.on else []      # 이번에 생기는 것: 지워도 되는 것은 이것뿐
        self.parts = sizes(swap.app_root()) if self.on else {}

    def public(self) -> Optional[dict]:
        return {**self.parts, "trash": can_trash(), "mac": MAC} if self.on else None


def ask_now() -> bool:
    return getattr(sys, "frozen", False) and not winapp.agreed()


def sizes(root: Optional[Path]) -> dict:
    """화면에 보일 크기(바이트). 앱 폴더에서 잼."""
    s = {"app": 0, "ffmpeg": 0, "rest": 0}
    for at, _, names in os.walk(root) if root else ():
        here = at.replace("\\", "/") + "/"
        kind = "ffmpeg" if "/karly_app/bin/" in here else "app" if "/karly_app/" in here or here.endswith("/Contents/MacOS/") or at == str(root) else "rest"
        for n in names:
            p = os.path.join(at, n)
            if not os.path.islink(p):
                s[kind] += os.path.getsize(p)
    return {**s, "all": sum(s.values())}


# -------------------------------------------------------------------- 앱 자신을 휴지통으로 (Mac)
def can_trash() -> bool:
    root = swap.app_root()
    return bool(MAC and root and not os.getenv("KARLY_HOME") and "/AppTranslocation/" not in str(root) and "/Volumes/" not in str(root) and os.access(root.parent, os.W_OK))


def trash() -> bool:
    """맨 마지막에 부름: 옮긴 뒤에는 앱이 제 파일을 더 못 읽음."""
    if not can_trash():
        return False
    try:
        import Foundation
        ok, _, err = Foundation.NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(Foundation.NSURL.fileURLWithPath_(str(swap.app_root())), None, None)
        return bool(ok)
    except Exception:
        return False
