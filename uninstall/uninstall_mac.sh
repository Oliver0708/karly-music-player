#!/bin/bash
# Karly Music Player 를 Mac에서 남김없이 지우기.
# 지우는 것: 앱(/Applications 또는 ~/Applications)과 업데이트하다 남은 앱(.karly-new, .karly-old), 키체인 토큰(칼리 쪽 로그인도 이 기기만 끊음),
#           디스코드가 켜지면 여는 감시 기능(~/Library/LaunchAgents/com.karly.player.discord.plist),
#           ~/Library 의 Karly 설정·캐시·기록, 앱 창(WebKit)이 만든 com.karly.player 폴더
# 지우지 않는 것: ffmpeg, 디스코드, 칼리 쪽 설정
set -uo pipefail
APPS=("/Applications/Karly Music Player.app" "$HOME/Applications/Karly Music Player.app")
LEFT=()      # 업데이트가 도중에 끊기면 앱 옆에 남을 수 있는 것
for a in "${APPS[@]}"; do LEFT+=("${a%.app}.karly-new.app" "${a%.app}.karly-old.app"); done
L="$HOME/Library"
WATCH="$L/LaunchAgents/com.karly.player.discord.plist"
DIRS=("$L/Application Support/Karly" "$L/Caches/Karly" "$L/Logs/Karly" "$L/WebKit/com.karly.player" "$L/Caches/com.karly.player"
      "$L/HTTPStorages/com.karly.player" "$L/Saved Application State/com.karly.player.savedState" "$L/Preferences/com.karly.player.plist")
echo "지울 것:"
for a in "${APPS[@]}" "${LEFT[@]}"; do [ -e "$a" ] && echo "  - $a"; done
[ -e "$WATCH" ] && echo "  - $WATCH (디스코드 감시)"
echo "  - 키체인의 'Karly Music Player' 기기 토큰 (있으면)"
for d in "${DIRS[@]}"; do [ -e "$d" ] && echo "  - $d"; done
if [ "${1:-}" != "--yes" ]; then
  read -r -p "지울까요? Karly가 켜져 있으면 먼저 꺼 주세요. (y/N) " ans
  [ "$ans" = "y" ] || { echo "지우지 않았어요."; exit 1; }
fi
rm -f "$WATCH"; launchctl bootout "gui/$(id -u)/com.karly.player.discord" >/dev/null 2>&1 || true      # 지우는 중에 앱을 다시 열지 않게 맨 먼저
pkill -f "$L/Caches/Karly/update/" 2>/dev/null || true      # 업데이트 도우미가 도는 중이면 같이 끔
for a in "${APPS[@]}"; do
  BIN="$a/Contents/MacOS/Karly Music Player"
  if [ -x "$BIN" ]; then "$BIN" --uninstall-data --yes >/dev/null 2>&1 || true; fi   # 칼리 쪽 로그아웃 + 토큰·폴더 지우기
done
security delete-generic-password -s "Karly Music Player" -a device-token >/dev/null 2>&1 || true
for d in "${DIRS[@]}"; do rm -rf "$d"; done
rm -f "$WATCH"
for a in "${APPS[@]}" "${LEFT[@]}"; do rm -rf "$a"; done
echo "다 지웠어요."
