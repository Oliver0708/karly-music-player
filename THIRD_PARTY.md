# 같이 들어 있는 다른 프로그램

- **FFmpeg** (ffmpeg, ffprobe): 고치지 않고 따로 실행만 합니다. 소스: https://ffmpeg.org/download.html
  Mac용은 `packaging/build_ffmpeg_mac.sh`가 FFmpeg, Opus, LAME 소스로 만든 것(LGPL), 윈도우용은 https://www.gyan.dev/ffmpeg/builds/ 에서 받은 것(GPL)입니다.
- **Opus** (BSD), **LAME** (LGPL, https://lame.sourceforge.io), **yt-dlp** (Unlicense), **aiohttp** (Apache-2.0), **pywebview** (BSD), **keyring** (MIT), **pypresence** (MIT), **sounddevice** (MIT), **PortAudio** (MIT), **NumPy** (BSD), **certifi** (MPL-2.0), **Python** (PSF)

# 물어보는 바깥 서비스

- **LRCLIB** (https://lrclib.net): 가사. 곡 이름과 가수를 보냅니다. 끄면 묻지 않습니다.
- **SponsorBlock** (https://sponsor.ajay.app): 유튜브 영상의 광고 구간. 자료는 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/)이고 Ajay Ramachandran과 여러 사람이 만들었습니다. 영상 번호 대신 해시 앞 4글자만 보냅니다. 끄면 묻지 않습니다.
