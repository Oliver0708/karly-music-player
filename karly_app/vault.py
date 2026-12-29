"""기기 토큰 보관: Mac 키체인, Windows 자격 증명 관리자 (keyring 라이브러리가 그 PC의 저장소를 씀).

토큰은 칼리 접속구만 아는 32바이트 무작위 값이고, 디스코드 비밀번호나 봇 토큰이 아닙니다.
KARLY_TOKEN_FILE 환경 변수를 주면(시험용) 권한 600 파일을 씁니다.
그 PC에 안전한 저장소가 없으면(일부 Linux) 설정 폴더의 600 파일로 대신하고, 지우기 때 같이 지웁니다.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from . import KEYCHAIN_ACCOUNT, KEYCHAIN_SERVICE, paths

log = logging.getLogger("karly.vault")


class Vault:
    def __init__(self) -> None:
        self.file = os.getenv("KARLY_TOKEN_FILE")
        self._kr = None
        self._read = False            # 키체인은 처음 한 번만 읽음: Mac이 허락을 물을 때 여러 번 묻지 않게
        self._token: Optional[str] = None
        if not self.file:
            try:
                import keyring
                from keyring.backends import fail
                if isinstance(keyring.get_keyring(), fail.Keyring):
                    raise RuntimeError("no keyring backend")
                self._kr = keyring
            except Exception as e:
                log.warning("안전한 저장소를 못 써서 파일로 보관해요: %s", e)
                self.file = str(paths.data_dir() / "device_token")

    @property
    def where(self) -> str:
        return "파일" if self._kr is None else "키체인/자격 증명 관리자"

    def get(self) -> Optional[str]:
        if self._kr is not None:
            if not self._read:
                try:
                    self._token = self._kr.get_password(KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT)
                except Exception as e:
                    log.warning("토큰 읽기 실패: %s", e)
                self._read = True
            return self._token
        try:
            with open(self.file, encoding="utf-8") as f:
                return f.read().strip() or None
        except OSError:
            return None

    def set(self, token: str) -> None:
        if self._kr is not None:
            self._kr.set_password(KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT, token)
            self._token, self._read = token, True
            return
        os.makedirs(os.path.dirname(self.file), exist_ok=True)
        fd = os.open(self.file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(token)
        os.chmod(self.file, 0o600)

    def delete(self) -> None:
        if self._kr is not None:
            try:
                self._kr.delete_password(KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT)
            except Exception:
                pass                          # 이미 없음
            self._token, self._read = None, True
        if self.file and os.path.exists(self.file):
            os.remove(self.file)
