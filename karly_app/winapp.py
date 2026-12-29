"""윈도우에 설치된 앱: '설치된 앱' 목록에 적어 두기, 앱 폴더까지 스스로 지우기.

깔고 지우는 일은 packaging/setup의 작은 프로그램이 함. 그 가운데 지우기만 하는 것이 앱 안(_internal/remove.exe)에 들어 있음.
목록의 글은 설치 파일이 처음 적고, 업데이트 버튼으로 바뀐 앱(0.2.1까지의 것도)은 켜질 때 여기서 고쳐 적음.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from . import APP_VERSION, FILE_NAME, swap
from .names import BEFORE, NAME

WIN = sys.platform == "win32"
KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\KarlyMusicPlayer"       # packaging/setup/Work.cs의 Where.List와 같음
log = logging.getLogger("karly.winapp")


def place() -> Path:
    return Path(os.getenv("LOCALAPPDATA") or Path.home() / "AppData/Local") / "Programs" / FILE_NAME


def remover() -> Optional[Path]:
    """설치된 자리에서 켜졌으면 지우기 프로그램. 압축만 푼 폴더 등 다른 자리면 None(그 폴더는 우리가 안 지움)."""
    root = swap.app_root() if WIN and not os.getenv("KARLY_HOME") else None
    if root is None or os.path.normcase(root) != os.path.normcase(place()):
        return None
    p = root / "_internal" / "remove.exe"
    return p if p.is_file() else None


def agreed() -> bool:
    """설치 파일에서 이미 동의했는지."""
    if not WIN or remover() is None:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            return bool(winreg.QueryValueEx(k, "Agreed")[0])
    except OSError:
        return False


def rename_links() -> None:
    """앱 이름이 바뀌면 시작 메뉴의 바로 가기도 새 이름으로. 사람이 지운 것은 다시 만들지 않음."""
    menu = Path(os.getenv("APPDATA") or Path.home() / "AppData/Roaming") / "Microsoft/Windows/Start Menu/Programs"
    for old in (menu / f"{n}.lnk" for n in BEFORE):
        try:
            if old.is_file():
                os.replace(old, menu / f"{NAME}.lnk")
        except OSError as e:
            log.warning("바로 가기의 이름을 바꾸지 못함: %s", e)


def register() -> None:
    p = remover()
    if p is None:
        return
    rename_links()
    import winreg
    root = p.parents[1]
    want = {"DisplayName": NAME, "DisplayVersion": APP_VERSION, "Publisher": NAME, "DisplayIcon": str(root / f"{FILE_NAME}.exe"), "InstallLocation": str(root),
            "UninstallString": f'"{p}" --remove', "QuietUninstallString": f'"{p}" --remove --quiet', "Agreed": APP_VERSION, "NoModify": 1, "NoRepair": 1}
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as k:
            for name, v in want.items():
                try:
                    same = winreg.QueryValueEx(k, name)[0] == v
                except OSError:
                    same = False
                if not same:
                    winreg.SetValueEx(k, name, 0, winreg.REG_DWORD if isinstance(v, int) else winreg.REG_SZ, v)
    except OSError as e:
        log.warning("앱 목록에 적지 못함: %s", e)


def remove_self() -> bool:
    """'모두 지우고 닫기'의 끝: 이 앱이 꺼지면 앱 폴더, 시작 메뉴, 앱 목록까지 지우게 하고 끝냄."""
    p = remover()
    if p is None:
        return False
    try:
        subprocess.Popen([str(p), "--remove", "--quiet", "--from-app", "--wait", str(os.getpid())], cwd=os.environ.get("SystemRoot") or None, env=swap.child_env(), **swap._quiet())
        return True
    except OSError:
        return False
