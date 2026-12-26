#!/bin/bash
# 앱에 넣을 작은 ffmpeg, ffprobe를 소스에서 만듦 (Mac에서 실행).  bash packaging/build_ffmpeg_mac.sh 결과폴더
# 왜 직접 만드나: Homebrew의 ffmpeg는 인텔 Mac용이 더는 없고, 묶은 Mac보다 옛 macOS에서 안 열릴 수 있음.
# 소리에 필요한 것만 켜고, macOS 11부터 돌게 만듦. https와 인증서는 macOS 것을 씀. GPL 부품을 안 켜서 LGPL.
# 만드는 것: 임시 폴더(끝나면 지움)와 결과폴더의 ffmpeg, ffprobe 두 개뿐. 필요한 것: Xcode 도구, pkg-config, (인텔) nasm
set -euo pipefail
mkdir -p "${1:?결과폴더}"; OUT="$(cd "$1" && pwd)"
FF=9.1;    FF_SHA=1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
OPUS=1.6.1; OPUS_SHA=6ffcb593207be92584df15b32466ed64bbec99109f007c82205f0194572411a1
LAME=3.100;  LAME_SHA=ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e     # MP3로 저장(karly_app/mp3.py)에만 씀
export MACOSX_DEPLOYMENT_TARGET=11.0
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT; cd "$W"
get() { curl -fsSL --retry 4 -o "$1" "$2"; echo "$3  $1" | shasum -a 256 -c -; tar xf "$1"; }
get opus.tar.gz "https://downloads.xiph.org/releases/opus/opus-$OPUS.tar.gz" "$OPUS_SHA"
get lame.tar.gz "https://downloads.sourceforge.net/project/lame/lame/$LAME/lame-$LAME.tar.gz" "$LAME_SHA"
get ffmpeg.tar.xz "https://ffmpeg.org/releases/ffmpeg-$FF.tar.xz" "$FF_SHA"
J="$(sysctl -n hw.ncpu)"
(cd "opus-$OPUS" && ./configure -q --prefix="$W/p" --disable-shared --enable-static --disable-doc --disable-extra-programs && make -s -j"$J" install >/dev/null)
(cd "lame-$LAME" && CFLAGS="-O2 -std=gnu89" ./configure -q --prefix="$W/p" --disable-shared --enable-static --disable-frontend --disable-decoder --disable-gtktest --disable-dependency-tracking && make -s -j"$J" install >/dev/null)
cd "ffmpeg-$FF"
# 푸는 쪽(디코더)은 다 두고, 만드는 쪽은 앱이 쓰는 것만
PKG_CONFIG_LIBDIR="$W/p/lib/pkgconfig" ./configure --prefix="$W/p" --cc=clang --pkg-config=pkg-config --pkg-config-flags=--static \
  --disable-autodetect --enable-securetransport --enable-zlib --enable-libopus --enable-libmp3lame --extra-cflags="-I$W/p/include" --extra-ldflags="-L$W/p/lib" \
  --disable-shared --enable-static --disable-doc --disable-debug --disable-ffplay \
  --disable-indevs --enable-indev=lavfi --disable-outdevs \
  --disable-encoders --enable-encoder=libopus,libmp3lame,flac,mjpeg,pcm_f32le,pcm_s16le,pcm_s24le,pcm_s32le,wrapped_avframe \
  || { tail -30 ffbuild/config.log; exit 1; }
make -s -j"$J" ffmpeg ffprobe
strip ffmpeg ffprobe; codesign -f -s - ffmpeg ffprobe
cp ffmpeg ffprobe "$OUT/"
"$OUT/ffmpeg" -version | head -3; otool -L "$OUT/ffmpeg"; ls -lh "$OUT"
