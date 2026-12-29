#!/bin/bash
# 앱에 넣을 작은 ffmpeg, ffprobe를 소스에서 만듦 (Mac에서 실행).  bash packaging/build_ffmpeg_mac.sh 결과폴더
# 왜 직접 만드나: Homebrew의 ffmpeg는 인텔 Mac용이 더는 없고, 묶은 Mac보다 옛 macOS에서 안 열릴 수 있음.
# 소리에 필요한 것만 켜고, macOS 11부터 돌게 만듦. https와 인증서는 macOS 것을 씀. 배속(음정 그대로)에 쓰는 Rubber Band가 GPL이라
# 이렇게 만든 ffmpeg도 GPL. 앱은 이걸 따로 된 프로그램으로 실행만 함. 소스 주소와 만드는 법은 이 파일과 THIRD_PARTY.md에 있음.
# 만드는 것: 임시 폴더(끝나면 지움)와 결과폴더의 ffmpeg, ffprobe와 GPL 글(LICENSE-ffmpeg.txt)뿐. 필요한 것: Xcode 도구, pkg-config, (인텔) nasm
set -euo pipefail
mkdir -p "${1:?결과폴더}"; OUT="$(cd "$1" && pwd)"
FF=9.1;    FF_SHA=1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
OPUS=1.6.1; OPUS_SHA=6ffcb593207be92584df15b32466ed64bbec99109f007c82205f0194572411a1
LAME=3.100;  LAME_SHA=ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e     # MP3로 저장(karly_app/mp3.py)에만 씀
OGG=1.3.6;   OGG_SHA=83e6704730683d004d20e21b8f7f55dcb3383cdf84c0daedf30bde175f774638      # OGG로 바꾸기(karly_app/tools.py): 상자와 소리 만들기
VORBIS=1.3.7; VORBIS_SHA=0e982409a9c3fc82ee06e08205b1355e5c6aa4c36bca58146ef399621b0ce5ab
RB=4.0.0;    RB_SHA=af050313ee63bc18b35b2e064e5dce05b276aaf6d1aa2b8a82ced1fe2f8028e9       # 배속(karly_app/timeline.py)
export MACOSX_DEPLOYMENT_TARGET=11.0
W="$(mktemp -d)"; trap 'rm -rf "$W"' EXIT; cd "$W"
get() { curl -fsSL --retry 4 -o "$1" "$2"; echo "$3  $1" | shasum -a 256 -c -; tar xf "$1"; }
get opus.tar.gz "https://downloads.xiph.org/releases/opus/opus-$OPUS.tar.gz" "$OPUS_SHA"
get ogg.tar.gz "https://downloads.xiph.org/releases/ogg/libogg-$OGG.tar.gz" "$OGG_SHA"
get vorbis.tar.gz "https://downloads.xiph.org/releases/vorbis/libvorbis-$VORBIS.tar.gz" "$VORBIS_SHA"
get lame.tar.gz "https://downloads.sourceforge.net/project/lame/lame/$LAME/lame-$LAME.tar.gz" "$LAME_SHA"
get rubberband.tar.bz2 "https://breakfastquay.com/files/releases/rubberband-$RB.tar.bz2" "$RB_SHA"
get ffmpeg.tar.xz "https://ffmpeg.org/releases/ffmpeg-$FF.tar.xz" "$FF_SHA"
J="$(sysctl -n hw.ncpu)"
(cd "opus-$OPUS" && ./configure -q --prefix="$W/p" --disable-shared --enable-static --disable-doc --disable-extra-programs && make -s -j"$J" install >/dev/null)
(cd "lame-$LAME" && CFLAGS="-O2 -std=gnu89" ./configure -q --prefix="$W/p" --disable-shared --enable-static --disable-frontend --disable-decoder --disable-gtktest --disable-dependency-tracking && make -s -j"$J" install >/dev/null)
(cd "libogg-$OGG" && ./configure -q --prefix="$W/p" --disable-shared --enable-static --disable-dependency-tracking && make -s -j"$J" install >/dev/null)
(cd "libvorbis-$VORBIS" && sed -i '' 's/-force_cpusubtype_ALL//g' configure && PKG_CONFIG_LIBDIR="$W/p/lib/pkgconfig" ./configure -q --prefix="$W/p" --with-ogg="$W/p" --disable-shared --enable-static --disable-docs --disable-examples --disable-oggtest --disable-dependency-tracking && make -s -j"$J" install >/dev/null)
# Rubber Band는 파일 하나로 묶인 소스를 씀(다른 부품 없이 macOS의 Accelerate만). ffmpeg가 찾을 수 있게 안내 파일(.pc)을 만들어 줌
(cd "rubberband-$RB" && c++ -std=c++14 -O3 -DNDEBUG -c single/RubberBandSingle.cpp -o rb.o && ar rcs "$W/p/lib/librubberband.a" rb.o && cp -R rubberband "$W/p/include/")
printf 'Name: rubberband\nDescription: time stretching\nVersion: %s\nLibs: -L%s -lrubberband -framework Accelerate\nCflags: -I%s\n' "$RB" "$W/p/lib" "$W/p/include" > "$W/p/lib/pkgconfig/rubberband.pc"
cd "ffmpeg-$FF"
sed -i '' 's/-lstdc++/-lc++/g' configure          # macOS의 C++ 부품 이름은 libc++
# 푸는 쪽(디코더)은 다 두고, 만드는 쪽은 앱이 쓰는 것만
PKG_CONFIG_LIBDIR="$W/p/lib/pkgconfig" ./configure --prefix="$W/p" --cc=clang --pkg-config=pkg-config --pkg-config-flags=--static \
  --disable-autodetect --enable-securetransport --enable-zlib --enable-libopus --enable-libmp3lame --enable-libvorbis --enable-gpl --enable-librubberband --extra-cflags="-I$W/p/include" --extra-ldflags="-L$W/p/lib" \
  --disable-shared --enable-static --disable-doc --disable-debug --disable-ffplay \
  --disable-indevs --enable-indev=lavfi --disable-outdevs \
  --disable-encoders --enable-encoder=libopus,libmp3lame,libvorbis,aac,alac,flac,mjpeg,pcm_s16be,pcm_s24be,pcm_f32le,pcm_s16le,pcm_s24le,pcm_s32le,wrapped_avframe \
  || { tail -30 ffbuild/config.log; exit 1; }
make -s -j"$J" ffmpeg ffprobe
strip ffmpeg ffprobe; codesign -f -s - ffmpeg ffprobe
cp ffmpeg ffprobe "$OUT/"; cp COPYING.GPLv2 "$OUT/LICENSE-ffmpeg.txt"
for l in "opus-$OPUS" "libogg-$OGG" "libvorbis-$VORBIS"; do printf '\n\n==== %s ====\n\n' "$l"; cat "$W/$l/COPYING"; done >> "$OUT/LICENSE-ffmpeg.txt"      # 같이 넣은 소리 도구들의 글(BSD)
"$OUT/ffmpeg" -version | head -3; "$OUT/ffmpeg" -hide_banner -h filter=rubberband | head -2; otool -L "$OUT/ffmpeg"; ls -lh "$OUT"
