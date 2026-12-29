# 같이 들어 있는 다른 프로그램

- **FFmpeg** (ffmpeg, ffprobe): 고치지 않고 따로 실행만 합니다. 소스: https://ffmpeg.org/download.html
  Mac용은 `packaging/build_ffmpeg_mac.sh`가 FFmpeg, Opus, LAME, Ogg, Vorbis, Rubber Band 소스로 만든 것, 윈도우용은 https://www.gyan.dev/ffmpeg/builds/ 에서 받은 것입니다. 둘 다 Rubber Band가 들어 있어 **GPL**이고, GPL 글은 앱 안 ffmpeg 옆에 같이 있습니다. Mac용에 쓴 소스의 버전과 주소, 만드는 법은 모두 그 스크립트에 적혀 있습니다.
- **Rubber Band** (GPL-2.0 이상, https://breakfastquay.com/rubberband/): 음정을 지키는 배속. ffmpeg 안에서만 쓰입니다.
- **Pretendard** 1.3.9 (SIL Open Font License 1.1, https://github.com/orioncactus/pretendard): 화면의 글씨체. 고치지 않은 가변 글꼴 하나(약 2MB)이고, 라이선스 글은 앱 안 `karly_app/ui/fonts/Pretendard-LICENSE.txt`에 같이 있습니다.
- **Opus**, **Ogg**, **Vorbis** (BSD, https://xiph.org), **LAME** (LGPL, https://lame.sourceforge.io), **yt-dlp** (Unlicense), **aiohttp** (Apache-2.0), **pywebview** (BSD), **keyring** (MIT), **pypresence** (MIT), **sounddevice** (MIT), **PortAudio** (MIT), **NumPy** (BSD), **certifi** (MPL-2.0), **Python** (PSF)

# 물어보는 바깥 서비스

- **LRCLIB** (https://lrclib.net): 가사. 곡 이름과 가수를 보냅니다. 끄면 묻지 않습니다. 길이가 다른 영상의 가사는 유튜브 뮤직에서 같은 노래의 음원을 찾아(가수와 곡 이름으로) 이 컴퓨터에서 소리를 견줘 시간을 맞춥니다.
- **iTunes Search API** (https://performance-partners.apple.com/search-api): 들은 곡의 장르 이름과, 가사를 못 찾은 한국 노래의 영어 제목. 곡 이름과 가수를 보냅니다. 같은 곡의 장르는 다시 묻지 않습니다. 그림이나 미리 듣기는 받지 않습니다.
- **SponsorBlock** (https://sponsor.ajay.app): 유튜브 영상의 광고 구간. 자료는 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)이고 Ajay Ramachandran과 여러 사람이 만들었습니다. 영상 번호 대신 해시 앞 4글자만 보냅니다. 끄면 묻지 않습니다.
- **YouTube 플레이어** (https://www.youtube.com): 영상 같이 보기. 유튜브가 주는 플레이어를 그대로 띄우며, 처음에 유튜브의 약관과 개인정보 처리방침을 보여 주고 물어봅니다. 영상 보기를 열 때만 이어집니다.
- **Apple Music 인기 목록** (https://rss.marketingtools.apple.com): 인기차트. 탭을 열 때 나라별 목록만 받고, 보내는 것은 없습니다.
- **디스코드 앱** (이 컴퓨터에 켜져 있는 것): 프로필에 듣는 곡 보이기. 켰을 때만 곡 이름과 가수를 보냅니다.
