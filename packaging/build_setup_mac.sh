#!/bin/bash
# 맥의 작은 설치 파일(애플칩과 인텔 한 파일) 만들기. 맥에서 실행. 결과: packaging/dist/Karly-Music-Player-mac.zip
# set_release.py를 먼저 돌려서 defaults.json에 받을 저장소가 적혀 있어야 함. 버전이 안 들어 있어서, 소스가 그대로면 버전이 바뀌어도 하는 일이 같음
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(dirname "$HERE")"; T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
get() { /usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8")).get(sys.argv[2], ""))' "$ROOT/karly_app/$1" "$2"; }
NAME="$(get name.json name)"; SHORT="$(get name.json short)"; SLOGAN="$(get name.json slogan)"
REPO="$(get defaults.json update_url | sed -nE 's#^https://api\.github\.com/repos/([A-Za-z0-9._-]+/[A-Za-z0-9._-]+)/releases/latest$#\1#p')"
[ -n "$REPO" ] || { echo "받을 저장소가 안 적혀 있어요(set_release.py를 먼저)"; exit 1; }
A="$T/$NAME 설치.app"; R="$A/Contents/Resources"; mkdir -p "$A/Contents/MacOS" "$R"
for a in arm64 x86_64; do xcrun swiftc -swift-version 5 -Osize -whole-module-optimization -target "$a-apple-macos11" "$HERE"/setup_mac/*.swift -o "$T/$a"; done
lipo -create "$T/arm64" "$T/x86_64" -output "$A/Contents/MacOS/Setup"; strip -x "$A/Contents/MacOS/Setup"
cp "$HERE/icon.icns" "$R/icon.icns"; cp "$HERE/setup/slides.txt" "$ROOT/karly_app/ui/parts.txt" "$ROOT/THIRD_PARTY.md" "$R/"
printf 'name=%s\nshort=%s\nslogan=%s\nrepo=%s\n' "$NAME" "$SHORT" "$SLOGAN" "$REPO" > "$R/info.txt"
cat > "$A/Contents/Info.plist" <<X
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>com.karly.setup</string><key>CFBundleExecutable</key><string>Setup</string><key>CFBundleName</key><string>$NAME 설치</string>
<key>CFBundlePackageType</key><string>APPL</string><key>CFBundleShortVersionString</key><string>1.0</string><key>CFBundleVersion</key><string>1</string><key>CFBundleIconFile</key><string>icon</string>
<key>CFBundleDevelopmentRegion</key><string>ko</string><key>LSMinimumSystemVersion</key><string>11.0</string><key>NSHighResolutionCapable</key><true/><key>NSPrincipalClass</key><string>NSApplication</string>
<key>LSArchitecturePriority</key><array><string>arm64</string><string>x86_64</string></array><key>NSQuitAlwaysKeepsWindows</key><false/>
</dict></plist>
X
plutil -lint -s "$A/Contents/Info.plist"
codesign --force -s - "$A"; codesign --verify --strict "$A"
find "$A" -exec touch -h -t 202601010000 {} +
mkdir -p "$HERE/dist"; OUT="$HERE/dist/Karly-Music-Player-mac.zip"; rm -f "$OUT"; ditto -c -k --norsrc --noextattr --keepParent "$A" "$OUT"
stat -f '%N %z' "$OUT" "$A/Contents/MacOS/Setup"; shasum -a 256 "$OUT"
