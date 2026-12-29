"""앱의 이름을 두는 한 곳(name.json)과, 글에 이름을 끼우는 함수.

보이는 이름만 여기서 바뀜(Mac의 백그라운드 알림에 보이는 스크립트 이름도: autostart.py). 컴퓨터가 찾는 이름(실행 파일, 폴더, 키체인, 윈도우의 자동 실행)은 __init__의 FILE_NAME 등이고 바꾸지 않음:
바꾸면 옛 앱의 업데이트가 새 앱을 못 찾거나, 로그인과 설정을 잃음.
"""
from __future__ import annotations

import json
import re

from . import paths

_D = json.loads(paths.resource("name.json").read_text(encoding="utf-8"))
NAME: str = _D["name"]                       # 창 제목, 왼쪽 위, 시작 메뉴처럼 앱을 가리키는 이름
SHORT: str = _D["short"]                     # 글 속에서 부르는 이름
LATIN: str = _D["latin"]                     # 영어 글자만 되는 곳(파일 이름 등)
SLOGAN: str = _D["slogan"]
BEFORE: tuple[str, ...] = tuple(_D["before"])    # 전에 쓰던 이름. 옛 이름의 시작 메뉴 바로 가기를 새 이름으로 바꿀 때 봄(winapp.py, packaging/setup/Work.cs)
_PAIRS = {"을": ("을", "를"), "를": ("을", "를"), "은": ("은", "는"), "는": ("은", "는"), "이": ("이", "가"), "가": ("이", "가"),
          "과": ("과", "와"), "와": ("과", "와"), "으로": ("으로", "로"), "로": ("으로", "로"), "이에요": ("이에요", "예요"), "예요": ("이에요", "예요")}
_SLOT = re.compile(r"\{앱\}(이에요|예요|으로|로|을|를|은|는|이|가|과|와)?")


def _tail(name: str) -> int:
    """마지막 글자의 받침. 0 없음, 8 ㄹ. 영어 이름은 받침이 없는 것으로 봄."""
    c = ord(name[-1])
    return (c - 0xAC00) % 28 if 0xAC00 <= c <= 0xD7A3 else 0


def fit(text: str, name: str = SHORT) -> str:
    """글 속의 {앱}에 이름을 끼우고, 바로 뒤의 를/을, 가/이, 로/으로를 이름에 맞춤. 글은 우리가 쓴 것만 넣음(남이 쓴 글에는 안 씀)."""
    end = _tail(name)

    def put(m: re.Match) -> str:
        p = m.group(1)
        if not p:
            return name
        with_end, without = _PAIRS[p]
        return name + (with_end if end and not (end == 8 and with_end == "으로") else without)
    return _SLOT.sub(put, text)
