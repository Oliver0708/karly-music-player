"""설정 파일(settings.json). 토큰은 여기 두지 않고 키체인/자격 증명 관리자에 둡니다."""
from __future__ import annotations

import json
import os
from typing import Any

from . import paths

DEFAULTS: dict[str, Any] = {
    "gate_url": "",            # 칼리 접속구 주소. 예) wss://주소:8765/karly#지문
    "pin": "",                 # 포트 방식 자체 인증서 지문(SHA-256 hex). 터널 방식은 비움
    "auto_update": True,      # 새 버전을 뒤에서 받아 두고 앱을 끌 때 바꿈(updater.py)
    "update_url": "",          # 새 버전 확인 주소. 예) https://api.github.com/repos/<계정>/<저장소>/releases/latest
    "download_url": "",        # 새 버전 받는 곳(사람이 여는 페이지). 칼리가 알려 주는 값이 있으면 그걸 먼저 씀
    "discord_client_id": "",   # 디스코드 상태 표시(Rich Presence)에 쓰는 디스코드 앱 ID. 비우면 상태 표시 꺼짐
    "share_link_template": "", # 링크 복사 모양(정하면). {url} {title} {artist}. 비우면 곡의 원래 링크
    "guild_id": "",            # 마지막으로 고른 서버
    "music_dir": "",           # 내 음악 폴더
    "volume": 0.7,
    "close_to": "",            # 창의 X: 비우면 물어봄, tray(앱은 켜 두고 창만 닫기), quit(완전히 종료). leave.py
    "mini_size": "small",       # 작업표시줄의 작은 플레이어: small, big
    "output": {},              # 직접 고른 출력 장치 {id, name}. 비우면 컴퓨터의 기본 장치(speaker.py)
    "presence": True,          # 디스코드 상태 표시
    "discord_start": True,     # 디스코드가 켜지면 Karly도 최소화해서 열기(autostart.py)
    "discord_start_told": False,  # 위 기능을 처음 한 번 알렸는지
    "link_previews": True,     # 채팅 링크 미리보기(받는 내 앱이 그 페이지를 직접 열어 봄)
    "fallback_search": False,  # 내 PC에만 있는 곡: 올리기 대신 유튜브에서 같은 곡을 찾아 대체 링크로 쓰기
    "upload_local": True,      # 내 PC에만 있는 곡: 칼리에 미리 올려 두기(100MB까지, 다 틀면 칼리가 지움)
    "hear_while_sharing": False,  # 다 같이 듣는 동안 내 PC에서도 원음으로 듣기(통화방 소리와 겹침)
    "resume_after_share": True,   # 서버 재생을 끝내면 듣던 자리부터 내 PC에서 이어 듣기. 끄면 그 자리에 멈춰 있음
    "repeat": "off",           # 반복: off | all(대기열 전체) | one(한 곡)
    "shuffle": False,          # 섞어서 재생
    "fade_s": 5,               # 곡이 저절로 넘어갈 때 겹치는 초(0~15, 0이면 끔). 칼리 음악봇과 같은 값
    "related": False,          # 연관 재생: 대기열이 끝나 가면 비슷한 곡을 이어 붙임
    "lyrics": True,            # 가사 보이기(LRCLIB에 곡 이름과 가수를 물어봄)
    "skip_sponsors": False,    # 유튜브 영상의 광고, 음악 아닌 부분 건너뛰기(SponsorBlock). 원하는 사람만 켬
    "skips_chosen": True,      # 위 값이 0.1.8부터의 것인지. 0.1.7까지는 처음부터 켜져 있어서, 저장된 켜짐이 고른 것인지 알 수 없음
    "yt_route": "1",           # 유튜브에서 곡을 받는 길: 1 | 2 | 3 (media.ROUTES). 모르는 값은 1
    "keep_pitch": True,        # 배속에도 음정 그대로. 끄면 빠를수록 높아짐(테이프처럼)
    "mp3": False,              # 지금 듣는 링크 곡을 MP3로 저장하는 버튼 보이기(mp3.py)
    "party_asks": True,        # 내가 같이 듣기를 열었을 때 같은 서버 사람에게 보이고 입장 요청을 받음
    "show_me": True,           # 같은 서버 사람의 '같이 듣기' 목록에 내가 보이고 초대를 받음
    "now_shown": False,        # 지금 듣는 곡의 제목과 가수를 같은 서버 사람에게 보여 주기(showing.py)
    "now_asked": False,        # 위의 것을 본인이 골랐는지. 고르기 전에는 아무것도 안 보내고, 오른쪽 창에서 한 번 물어봄
    "device_name": "",
    # 화면
    "bg_mode": "default",      # 배경: default | color | image
    "bg_color": "",            # "#RRGGBB"
    "bg_image": "",            # 고른 배경 사진의 번호(사진은 설정 폴더의 background.jpg). 비우면 사진 없음
    "bg_shade": 0.7,           # 사진 위에 덮는 어둠(글씨가 읽히게 화면이 사진 밝기를 보고 정함)
    "bg_blur": True,           # 배경 사진 흐리게
    "side_open": True,         # 왼쪽 메뉴 펼침
    "aside_open": True,        # 오른쪽 창(채팅, 같이 듣는 사람) 펼침
    "up_split": 0.0,           # 지금 듣는 곡에서 다음 곡 목록이 차지하는 높이(0~1). 0이면 창 크기에 맞춰 알아서
    "rooms_open": "",          # 오른쪽 창에서 펼쳐 둔 서버 번호들(쉼표로). 비우면 첫 서버, "-"면 모두 접음
    "ticker": True,            # 맨 아래 소식 줄
    "chat_tip": True,          # 채팅 위의 안내 한 줄(저장되지 않는 채팅). x를 누르면 꺼짐
    "accent": "",              # 포인트 색(버튼, 재생바): 비우면 처음의 보라 | "#RRGGBB" | cover(앨범커버의 색을 따라감)
    "now_shape": "record",     # 재생 화면 모양: record | square(네모 커버) | cover(커버만 크게)
    "motion": "normal",        # 움직임: off | normal | more
    "title_size": "m",         # 재생 화면의 제목 글자: s | m | l | xl
    "lyric_size": "m",         # 가사 글자: s | m | l | xl
    "recent_view": "list",     # 음악 고르기의 최근: list(날짜별 목록) | covers(앨범커버)
    "own_bar": True,           # 맨 위 줄(이름, 최소화·최대화·닫기)을 앱의 색으로 그리기(frame.py)
    "bar_look": "",            # 그 줄의 색 "#바탕 #글씨". 화면이 알려 준 마지막 것
    "app_icon": "violet",      # 앱 아이콘: violet(앱에 박혀 있는 것) | pink | bright. 켜져 있는 동안만 바뀜
}


def _builtin() -> dict:
    try:
        with open(paths.resource("defaults.json"), encoding="utf-8") as f:
            return {k: v for k, v in json.load(f).items() if not k.startswith("_") and v not in ("", None)}
    except (OSError, ValueError):
        return {}


class Settings:
    def __init__(self) -> None:
        self.path = paths.data_dir() / "settings.json"
        self.values = {**DEFAULTS, **_builtin()}
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
            # 비워 저장된 값은 앱에 같이 넣은 기본값(새 버전 확인 주소 등)을 덮지 않음
            self.values.update({k: v for k, v in saved.items() if k in DEFAULTS and not (v == "" and self.values.get(k))})
            if not saved.get("skips_chosen"):               # 0.1.7에서 올라옴: 한 번만 끔. 그 뒤에 고른 값은 이 표시와 같이 저장됨
                self.values["skip_sponsors"] = False
        except (OSError, ValueError):
            pass

    def get(self, key: str) -> Any:
        return self.values.get(key, DEFAULTS.get(key))

    def update(self, changes: dict) -> None:
        for k, v in changes.items():
            if k not in DEFAULTS:
                continue
            want = type(DEFAULTS[k])
            if want is bool:
                v = bool(v)
            elif want is float:
                v = max(0.0, min(1.0, float(v)))
            elif want is int:
                v = max(0, min(15, int(float(v))))
            elif want is dict:
                v = dict(v) if isinstance(v, dict) else {}
            else:
                v = str(v).strip()
            self.values[k] = v
        self.save()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.values, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)
