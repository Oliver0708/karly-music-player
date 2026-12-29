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
    """https를 믿는 방법을 앱 전체에서 하나로. aiohttp가 불러와질 때 읽으므로 그 전에 불러야 함.
    Mac: 묶은 앱에는 파이썬이 쓰던 인증서 폴더가 없어서 https가 다 막힘. 같이 넣은 목록(certifi)을 씀."""
    if getattr(sys, "frozen", False):
        import certifi
        if sys.platform == "win32":
            windows_certs(certifi.where())
        else:
            os.environ["SSL_CERT_FILE"] = certifi.where()


def windows_certs(more: str) -> None:
    """윈도우: 두 가지만 바꿈. 누가 보증했는지, 이름, 날짜는 그대로 확인함.
    1) 윈도우가 믿는 것(백신이 넣어 둔 것도)에 같이 넣은 목록(more)을 더함. 새로 깐 윈도우의 목록은 덜 차 있고, 파이썬은 채우게 하지 못함.
       환경 변수(SSL_CERT_FILE)로 주면 한글이 든 폴더에서 못 읽으므로 여기서 읽어서 건넴.
    2) 인증서의 '적는 방법'까지 따지는 것(파이썬 3.13부터의 VERIFY_X509_STRICT)은 끔. https를 살펴보는 백신은 제 인증서로 다시 싸서 주는데,
       적는 방법이 조금 옛것이면 브라우저는 되고 앱만 막힘(어베스트를 쓰는 친구, 0.2.8)."""
    import re
    import ssl
    pem = re.findall(r"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", Path(more).read_text(encoding="utf-8"), re.S)
    ours, load, make = b"".join(map(ssl.PEM_cert_to_DER_cert, pem)), ssl.SSLContext.load_default_certs, ssl.create_default_context

    def both(self, purpose=ssl.Purpose.SERVER_AUTH):
        load(self, purpose)
        if purpose == ssl.Purpose.SERVER_AUTH:
            self.load_verify_locations(cadata=ours)

    def made(*a, **k):
        ctx = make(*a, **k)
        ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
        return ctx
    ssl.SSLContext.load_default_certs = both
    ssl.create_default_context = ssl._create_default_https_context = made      # 앞의 것은 aiohttp가, 뒤의 것은 urllib이 씀


def resource(*parts: str) -> Path:
    """앱 안에 들어 있는 파일(화면, 기본 설정). PyInstaller로 묶었을 때도 찾음."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    p = base / "karly_app" / Path(*parts)
    return p if p.exists() else Path(__file__).resolve().parent / Path(*parts)
