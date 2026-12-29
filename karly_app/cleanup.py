"""이 PC에서 Karly가 남긴 것 지우기: 칼리 쪽 로그인(이 기기), 키체인/자격 증명 관리자의 토큰, 설정·캐시·로그 폴더.

앱 파일 자체는 '모두 지우고 닫기'가 마지막에 치웁니다: 윈도우는 설치 폴더를 지우고(winapp.py), Mac은 휴지통으로 옮김(agree.py).
앱이 안 켜질 때는 윈도우의 '앱 제거'와 Mac의 uninstall_mac.sh가 이것을 불러 씁니다.
  python -m karly_app --uninstall-data          목록을 보여 주고 y를 받으면 지움
  python -m karly_app --uninstall-data --yes    묻지 않고 지움
"""
from __future__ import annotations

import asyncio
import logging
import shutil
import sys
import time

from . import autostart, paths, swap
from .names import fit
from .vault import Vault


def targets() -> list[str]:
    items = ["키체인/자격 증명 관리자의 'Karly Music Player' 기기 토큰 (있으면 칼리 쪽 로그인도 끊음)"]
    items += autostart.marks()
    items += [str(d) for d in paths.all_dirs() if d.exists()]
    items += [str(d) for d in swap.leftovers() if d != swap.home()]      # 새 버전으로 바꾸다 남은 앱
    return items


async def _logout_remote() -> None:
    from .gate import GateLink
    from .settings import Settings
    s, v = Settings(), Vault()
    if s.get("gate_url") and v.get():
        link = GateLink(lambda: s.get("gate_url"), lambda: s.get("pin"), v.get, lambda *_: None)
        try:
            await asyncio.wait_for(link.logout(), 8)
        except Exception:
            pass                                   # 칼리가 꺼져 있어도 이 PC의 것은 지움


def _remove(p) -> None:
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p, ignore_errors=True)
    else:
        p.unlink(missing_ok=True)


def close_logs() -> None:
    """열려 있는 기록 파일은 Windows에서 안 지워지고, 지운 뒤에 또 써질 수 있어서 먼저 닫음."""
    root = logging.getLogger()
    for h in list(root.handlers):
        if isinstance(h, logging.FileHandler):
            root.removeHandler(h)
            h.close()


def finish(seconds: float = 12, dirs=None) -> bool:
    """앱 창이 닫힌 뒤 마저 지움: 창이 떠 있는 동안에는 창이 쓰던 폴더가 안 지워지거나 다시 생김."""
    dirs = paths.all_dirs() if dirs is None else dirs
    end = time.time() + seconds
    while True:
        for d in dirs:
            try:
                _remove(d)
            except OSError:
                pass
        if not any(d.exists() for d in dirs):
            return True
        if time.time() > end:
            return False
        time.sleep(0.5)


def wipe(remote_logout: bool = True) -> list[str]:
    removed = autostart.marks()
    try:
        autostart.remove(last=True, everything=True)      # 디스코드 감시. 지우는 중에 다시 켜지지 않게 맨 먼저
    except Exception as e:
        logging.getLogger("karly").warning("디스코드 감시를 빼지 못함: %s %s", type(e).__name__, e)
    try:
        from . import tools
        tools.forget()                                  # 도구가 쓰다 만 파일과 빈 폴더. 저장한 파일은 그대로
    except ImportError:
        pass
    if remote_logout:
        try:
            asyncio.run(_logout_remote())
        except RuntimeError:
            pass
    Vault().delete()
    removed.append("기기 토큰")
    close_logs()
    for d in [*(p for p in swap.leftovers() if p != swap.home()), *paths.all_dirs()]:
        if d.exists():
            try:
                _remove(d)
            except OSError:
                pass
            removed.append(str(d))
    return removed


def _say(*a) -> None:
    if sys.stdout is not None:              # Windows 창 앱(콘솔 없음)에서는 stdout이 없음
        print(*a)


def cli(yes: bool = False) -> int:
    _say(fit("{앱}가 이 PC에 남긴 것:"))
    for t in targets():
        _say("  -", t)
    if not yes:
        if input("모두 지울까요? (y/N) ").strip().lower() != "y":
            _say("지우지 않았어요.")
            return 1
    for r in wipe():
        _say("지움:", r)
    return 0
