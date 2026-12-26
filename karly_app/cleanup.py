"""이 PC에서 Karly가 남긴 것 지우기: 칼리 쪽 로그인(이 기기), 키체인/자격 증명 관리자의 토큰, 설정·캐시·로그 폴더.

앱 파일 자체(Karly Music Player.app, 설치 폴더)는 uninstall 스크립트가 지웁니다.
  python -m karly_app --uninstall-data          목록을 보여 주고 y를 받으면 지움
  python -m karly_app --uninstall-data --yes    묻지 않고 지움(uninstall 스크립트가 씀)
"""
from __future__ import annotations

import asyncio
import shutil
import sys

from . import paths
from .vault import Vault


def targets() -> list[str]:
    items = ["키체인/자격 증명 관리자의 'Karly Music Player' 기기 토큰 (있으면 칼리 쪽 로그인도 끊음)"]
    items += [str(d) for d in paths.all_dirs() if d.exists()]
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


def wipe(remote_logout: bool = True) -> list[str]:
    removed = []
    if remote_logout:
        try:
            asyncio.run(_logout_remote())
        except RuntimeError:
            pass
    Vault().delete()
    removed.append("기기 토큰")
    for d in paths.all_dirs():
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
            removed.append(str(d))
    return removed


def _say(*a) -> None:
    if sys.stdout is not None:              # Windows 창 앱(콘솔 없음)에서는 stdout이 없음
        print(*a)


def cli(yes: bool = False) -> int:
    _say("Karly가 이 PC에 남긴 것:")
    for t in targets():
        _say("  -", t)
    if not yes:
        if input("모두 지울까요? (y/N) ").strip().lower() != "y":
            _say("지우지 않았어요.")
            return 1
    for r in wipe():
        _say("지움:", r)
    return 0
