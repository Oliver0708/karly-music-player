#!/bin/bash
# Mac용 "Karly Music Player.app" 만들기 (Mac에서 실행). 결과: packaging/dist/Karly Music Player.app 과 .zip
#   ./packaging/build_mac.sh                     ffmpeg 없이 묶음(받는 사람 Mac에 brew ffmpeg 필요)
#   ./packaging/build_mac.sh --ffmpeg 폴더      그 폴더의 ffmpeg, ffprobe를 앱 안에 넣음(build_ffmpeg_mac.sh로 만든 것)
#   ./packaging/build_mac.sh --clean             빌드용 가상환경과 결과물 모두 지움 (이 스크립트가 만든 것만)
# 만드는 것: packaging/.buildenv, packaging/build, packaging/dist  (모두 이 폴더 안)
# 업데이트 주소와 디스코드 앱 ID는 karly_app/defaults.json 에. 칼리 접속 주소와 지문은 공개할 파일에 넣지 않아요.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(dirname "$HERE")"
if [ "${1:-}" = "--clean" ]; then rm -rf "$HERE/.buildenv" "$HERE/build" "$HERE/dist"; echo "빌드 파일을 지웠어요."; exit 0; fi
FF=""; [ "${1:-}" = "--ffmpeg" ] && FF="${2:?ffmpeg 폴더}"
python3 -m venv "$HERE/.buildenv"
"$HERE/.buildenv/bin/pip" install -q --no-cache-dir --upgrade pip
"$HERE/.buildenv/bin/pip" install -q --no-cache-dir -r "$ROOT/requirements.txt" pyinstaller
# pip는 이 Mac의 macOS에 맞는 numpy를 고르는데 그건 macOS 14부터만 열림. 옛 macOS에서도 되는 것으로 바꿈
case "$(uname -m)" in arm64) PLAT=macosx_11_0_arm64 ;; *) PLAT=macosx_10_13_x86_64 ;; esac
SITE="$("$HERE/.buildenv/bin/python" -c 'import sysconfig; print(sysconfig.get_paths()["platlib"])')"
NP="$("$HERE/.buildenv/bin/python" -c 'import importlib.metadata as m; print(m.version("numpy"))')"
"$HERE/.buildenv/bin/pip" uninstall -q -y numpy     # 이 빌드용 상자 안에서만
"$HERE/.buildenv/bin/pip" install -q --no-cache-dir --no-deps --only-binary=:all: --platform "$PLAT" --target "$SITE" "numpy==$NP"
ADD=(--add-data "$ROOT/karly_app/ui:karly_app/ui" --add-data "$ROOT/karly_app/defaults.json:karly_app" --add-data "$ROOT/karly_app/name.json:karly_app" --add-data "$ROOT/THIRD_PARTY.md:karly_app/ui")
if [ -n "$FF" ]; then
  mkdir -p "$HERE/build/bin"; cp "$FF/ffmpeg" "$FF/ffprobe" "$HERE/build/bin/"
  ADD+=(--add-binary "$HERE/build/bin/ffmpeg:karly_app/bin" --add-binary "$HERE/build/bin/ffprobe:karly_app/bin")
  [ ! -f "$FF/LICENSE-ffmpeg.txt" ] || ADD+=(--add-data "$FF/LICENSE-ffmpeg.txt:karly_app/bin")
  echo "ffmpeg 소스 안내(THIRD_PARTY.md)를 zip에 같이 넣어요."
fi
cd "$HERE"
export PYINSTALLER_CONFIG_DIR="$HERE/build/cache"      # 묶기 도구가 ~/Library에 캐시를 남기지 않게
export PYTHONHASHSEED=1                                # 같은 소스면 같은 순서로 묶이게: 업데이트가 덜 받음
VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"$/\1/p' "$ROOT/karly_app/__init__.py")"
"$HERE/.buildenv/bin/pyi-makespec" --windowed --name "Karly Music Player" --icon "$HERE/icon.icns" \
  --osx-bundle-identifier com.karly.player --specpath "$HERE/build" \
  --paths "$ROOT" --collect-submodules yt_dlp "${ADD[@]}" "$HERE/launch.py"
SPEC="$HERE/build/Karly Music Player.spec"
sed -i '' "s/bundle_identifier='com.karly.player',/bundle_identifier='com.karly.player', version='$VERSION',/" "$SPEC"; grep -q "version='$VERSION'" "$SPEC"      # 작은 설치 파일이 깔린 버전을 알 수 있게
"$HERE/.buildenv/bin/pyinstaller" --noconfirm --distpath "$HERE/dist" --workpath "$HERE/build/pyi" "$SPEC"
[ "$(plutil -extract CFBundleShortVersionString raw "$HERE/dist/Karly Music Player.app/Contents/Info.plist")" = "$VERSION" ]
"$HERE/.buildenv/bin/python" "$HERE/mac_name.py" "$HERE/dist/Karly Music Player.app"      # 독과 메뉴 막대에 보이는 이름
OUT="Karly-Music-Player-mac-$(uname -m | sed 's/x86_64/intel/;s/arm64/apple/')"      # apple = M1 이후, intel = 그 전
rm -rf "$HERE/dist/$OUT" "$HERE/dist/$OUT.zip"; mkdir "$HERE/dist/$OUT"
ditto "$HERE/dist/Karly Music Player.app" "$HERE/dist/$OUT/Karly Music Player.app"
cp "$ROOT/uninstall/uninstall_mac.sh" "$ROOT/THIRD_PARTY.md" "$HERE/dist/$OUT/"
(cd "$HERE/dist" && ditto -c -k --keepParent "$OUT" "$OUT.zip")
"$HERE/.buildenv/bin/python" "$HERE/parts_table.py" mac "$HERE/dist/$OUT.zip"      # 업데이트가 바뀐 부분만 받을 때 보는 부품표(.json)
echo "만들었어요: $HERE/dist/Karly Music Player.app 와 $OUT.zip"
echo "서명하지 않은 앱이라 처음 열 때 Mac이 막아요: 시스템 설정 → 개인정보 보호 및 보안 → 그래도 열기."
