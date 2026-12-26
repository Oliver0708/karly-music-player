#!/bin/bash
# Karly 앱을 소스 그대로 실행할 준비 (Mac/Linux, 개발·시험용). 짝: uninstall_dev.sh
# 만드는 것: 이 폴더 안 .venv (앱 전용 상자)와 .karly_dev_installed  ← 이것만. ffmpeg는 따로 필요
# 칼리가 쓰는 파이썬에는 설치하지 않아요. 설치 전후 목록을 비교해서 확인해요(safety.sh).
set -euo pipefail
cd "$(dirname "$0")"
. ./safety.sh
PY=${PYTHON:-python3}
"$PY" -c 'import sys; assert sys.version_info >= (3, 10), "Python 3.10 이상이 필요해요"'
command -v ffmpeg >/dev/null || echo "주의: ffmpeg가 없어요. Mac은 brew install ffmpeg (이 스크립트는 설치하지 않아요)"
if [ -e .venv ] || [ -L .venv ]; then check_box || exit 1; fi
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
snapshot "$T/before" || exit 1
"$PY" -m venv .venv
check_box || exit 1
echo ".venv" > .karly_dev_installed
# --isolated: 이 PC의 pip 설정이 설치 위치를 상자 밖으로 돌리지 못하게 함
RC=0
.venv/bin/python -m pip --isolated install -q --no-cache-dir --upgrade pip &&
  .venv/bin/python -m pip --isolated install -q --no-cache-dir -r requirements.txt || RC=$?
snapshot "$T/after" && compare "$T/before" "$T/after" || exit 1
[ "$RC" = 0 ] || { echo "부품을 다 받지 못했어요(위 오류 참고). 지우기: bash uninstall_dev.sh"; exit "$RC"; }
echo "준비됐어요. 켜기: .venv/bin/python -m karly_app   (지우기: bash uninstall_dev.sh)"
