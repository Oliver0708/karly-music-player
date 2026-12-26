#!/bin/bash
# install_dev.sh 의 짝. 지우는 것: 앱이 이 PC에 남긴 토큰·설정·캐시·기록(앱 기능으로), 이 폴더의 .venv
# 지우지 않는 것: 칼리와 칼리가 쓰는 파이썬 부품, ffmpeg, Python, 이 소스 폴더 자체
# pip uninstall은 쓰지 않아요. 지우기 전후로 칼리 쪽 부품 목록을 비교해서 확인해요(safety.sh).
set -euo pipefail
cd "$(dirname "$0")"
. ./safety.sh
BOX=0
if [ -e .venv ] || [ -L .venv ]; then check_box || exit 1; BOX=1; fi
echo "지울 것:"
echo "  - Karly가 이 PC에 남긴 것(키체인 토큰, 설정, 캐시, 기록). 칼리 쪽 로그인도 이 기기만 끊어요."
[ "$BOX" = 1 ] && echo "  - $(pwd)/.venv (앱 전용 부품 상자)"
echo "그대로 두는 것: 칼리, 칼리가 쓰는 파이썬 부품, ffmpeg"
read -r -p "지울까요? (y/N) " ans
[ "$ans" = "y" ] || { echo "지우지 않았어요."; exit 1; }
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
snapshot "$T/before" || { echo "비교할 수 없어서 지우지 않았어요."; exit 1; }
if [ -x .venv/bin/python ]; then
  .venv/bin/python -m karly_app --uninstall-data --yes || true
elif [ "$(uname)" = "Darwin" ]; then
  security delete-generic-password -s "Karly Music Player" -a device-token >/dev/null 2>&1 || true
  rm -rf "$HOME/Library/Application Support/Karly" "$HOME/Library/Caches/Karly" "$HOME/Library/Logs/Karly"
else
  rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/karly" "${XDG_CACHE_HOME:-$HOME/.cache}/karly"
fi
[ "$BOX" = 1 ] && rm -rf .venv
rm -f .karly_dev_installed
snapshot "$T/after" && compare "$T/before" "$T/after" || exit 1
echo "다 지웠어요."
