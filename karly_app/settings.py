"""설정 파일(settings.json). 토큰은 여기 두지 않고 키체인/자격 증명 관리자에 둡니다."""
from __future__ import annotations

import json
import os
from typing import Any

from . import paths

DEFAULTS: dict[str, Any] = {
    "gate_url": "",            # 칼리 접속구 주소. 예) wss://주소:8765/karly#지문
    "pin": "",                 # 포트 방식 자체 인증서 지문(SHA-256 hex). 터널 방식은 비움
    "update_url": "",          # 새 버전 확인 주소. 예) https://api.github.com/repos/<계정>/<저장소>/releases/latest
    "download_url": "",        # 새 버전 받는 곳(사람이 여는 페이지). 칼리가 알려 주는 값이 있으면 그걸 먼저 씀
    "discord_client_id": "",   # 디스코드 상태 표시(Rich Presence)에 쓰는 디스코드 앱 ID. 비우면 상태 표시 꺼짐
    "share_link_template": "", # 링크 복사 모양(정하면). {url} {title} {artist}. 비우면 곡의 원래 링크
    "guild_id": "",            # 마지막으로 고른 서버
    "music_dir": "",           # 내 음악 폴더
    "volume": 0.7,
    "presence": True,          # 디스코드 상태 표시
    "link_previews": True,     # 채팅 링크 미리보기(받는 내 앱이 그 페이지를 직접 열어 봄)
    "fallback_search": False,  # 내 PC에만 있는 곡: 올리기 대신 유튜브에서 같은 곡을 찾아 대체 링크로 쓰기
    "upload_local": True,      # 내 PC에만 있는 곡: 칼리에 미리 올려 두기(100MB까지, 다 틀면 칼리가 지움)
    "hear_while_sharing": False,  # 다 같이 듣는 동안 내 PC에서도 원음으로 듣기(통화방 소리와 겹침)
    "device_name": "",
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
