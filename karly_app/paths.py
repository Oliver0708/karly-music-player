"""앱이 PC에 남기는 파일의 위치. 지울 때(uninstall) 이 목록을 그대로 씁니다.

Mac     설정·기록: ~/Library/Application Support/Karly   캐시: ~/Library/Caches/Karly   로그: ~/Library/Logs/Karly
Windows 설정·기록: %APPDATA%\\Karly                       캐시와 로그: %LOCALAPPDATA%\\Karly
Linux   ~/.config/karly, ~/.cache/karly (개발용)
KARLY_HOME 환경 변수를 주면 그 폴더 하나에 모두 둡니다(시험용).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path


def _home() -> Path:
    return Path(os.path.expanduser("~"))


def data_dir() -> Path:
    if os.getenv("KARLY_HOME"):
        return Path(os.environ["KARLY_HOME"]) / "data"
    if sys.platform == "darwin":
        return _home() / "Library" / "Application Support" / "Karly"
    if sys.platform == "win32":
        return Path(os.getenv("APPDATA") or _home() / "AppData" / "Roaming") / "Karly"
    return Path(os.getenv("XDG_CONFIG_HOME") or _home() / ".config") / "karly"


def cache_dir() -> Path:
    if os.getenv("KARLY_HOME"):
        return Path(os.environ["KARLY_HOME"]) / "cache"
    if sys.platform == "darwin":
        return _home() / "Library" / "Caches" / "Karly"
    if sys.platform == "win32":
        return Path(os.getenv("LOCALAPPDATA") or _home() / "AppData" / "Local") / "Karly" / "Cache"
    return Path(os.getenv("XDG_CACHE_HOME") or _home() / ".cache") / "karly"


def log_dir() -> Path:
    if os.getenv("KARLY_HOME"):
        return Path(os.environ["KARLY_HOME"]) / "logs"
    if sys.platform == "darwin":
        return _home() / "Library" / "Logs" / "Karly"
    if sys.platform == "win32":
        return Path(os.getenv("LOCALAPPDATA") or _home() / "AppData" / "Local") / "Karly" / "Logs"
    return cache_dir() / "logs"


def all_dirs() -> list[Path]:
    """앱이 만드는 폴더 전부. 지우기는 이 목록만 지웁니다."""
    dirs = [data_dir(), cache_dir(), log_dir()]
    if sys.platform == "win32" and not os.getenv("KARLY_HOME"):
        dirs.append(Path(os.getenv("LOCALAPPDATA") or _home() / "AppData" / "Local") / "Karly")
    if sys.platform == "darwin" and not os.getenv("KARLY_HOME"):      # 앱 창(WebKit)이 앱 이름으로 만드는 것
        lib, app = _home() / "Library", "com.karly.player"
        dirs += [lib / "WebKit" / app, lib / "Caches" / app, lib / "HTTPStorages" / app,
                 lib / "Saved Application State" / f"{app}.savedState", lib / "Preferences" / f"{app}.plist"]
    return dirs


def use_bundled_certs() -> None:
    """묶은 Mac 앱에는 파이썬이 쓰던 인증서 폴더가 없어서 https가 다 막힘. 같이 넣은 인증서 목록(certifi)을 쓰게 함.
    aiohttp가 불러와질 때 인증서를 읽으므로 그 전에 불러야 함. Windows는 윈도우의 인증서를 써서 필요 없음."""
    if getattr(sys, "frozen", False) and sys.platform != "win32":
        import certifi
        os.environ["SSL_CERT_FILE"] = certifi.where()


def resource(*parts: str) -> Path:
    """앱 안에 들어 있는 파일(화면, 기본 설정). PyInstaller로 묶었을 때도 찾음."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    p = base / "karly_app" / Path(*parts)
    return p if p.exists() else Path(__file__).resolve().parent / Path(*parts)
