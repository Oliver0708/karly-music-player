#!/bin/bash
# 안전장치. install_dev.sh / uninstall_dev.sh 가 같이 씀. 읽기만 하고 아무것도 바꾸지 않아요.
#  - snapshot: 칼리가 쓰는 파이썬(앱 상자 밖의 파이썬)의 부품 목록과 버전을 적음
#  - check_box: .venv가 정말 이 앱 폴더 안에 있는 앱 전용 상자인지 확인. 아니면 지우지도 설치하지도 않음

guard_pythons() {  # 지켜볼 파이썬들: 지금 python3, python.org 파이썬, brew 파이썬, KARLY_GUARD_PYTHON
  local p seen=":"
  for p in "${KARLY_GUARD_PYTHON:-}" "$(command -v python3 || true)" \
           /Library/Frameworks/Python.framework/Versions/3.*/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    [ -n "$p" ] && [ -x "$p" ] || continue
    case "$p" in "$PWD"/.venv/*) continue ;; esac
    case "$seen" in *":$p:"*) continue ;; esac
    seen="$seen$p:"; echo "$p"
  done
}

snapshot() {  # snapshot 파일
  local p out
  : > "$1"
  while IFS= read -r p; do
    if out="$("$p" -m pip --isolated --disable-pip-version-check list --format=freeze 2>/dev/null)"; then
      printf '%s\n' "$out" | sort | sed "s|^|$p  |" >> "$1"
    fi
  done < <(guard_pythons)
  if [ ! -s "$1" ]; then echo "안전장치: 칼리 쪽 부품 목록을 읽지 못했어요."; return 1; fi
}

compare() {  # compare 전 후
  if diff -q "$1" "$2" >/dev/null; then
    echo "안전장치: 칼리가 쓰는 파이썬 부품 $(wc -l < "$2" | tr -d ' ')개가 전과 똑같아요."
  else
    echo "!! 안전장치: 칼리가 쓰는 파이썬 부품이 달라졌어요. 칼리를 다시 켜지 말고 아래를 확인해 주세요. (< 전, > 후)"
    diff "$1" "$2" | grep '^[<>]' || true
    return 1
  fi
}

check_box() {  # .venv가 앱 전용 상자가 맞으면 0
  if [ -L .venv ]; then echo "안전장치: .venv가 다른 폴더로 이어진 링크예요. 건드리지 않았어요."; return 1; fi
  if [ ! -f .venv/pyvenv.cfg ]; then echo "안전장치: .venv가 앱 전용 상자가 아니에요. 건드리지 않았어요."; return 1; fi
  if ! grep -qi '^include-system-site-packages *= *false' .venv/pyvenv.cfg; then
    echo "안전장치: .venv가 바깥 파이썬 부품과 섞여 있어요. 건드리지 않았어요."; return 1; fi
}
