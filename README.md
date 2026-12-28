# Karly Music Player

혼자 들을 때는 내 PC에서 원음(하이레스)으로 듣고, **음악 공유**를 누르면 링크를 복사하거나 디스코드 봇 칼리로 통화방에서 다 같이 듣는 데스크톱 앱입니다. Mac과 윈도우에서 씁니다.

칼리가 있는 디스코드 서버의 친구들이 쓰려고 만든 앱입니다. 디스코드로 로그인하면 저절로 연결됩니다.

## 쓸 수 있는 사람

칼리가 있고, 봇 주인이 허가한 서버에 한 곳이라도 있는 사람만 씁니다. 0.1.8부터 앱을 열면 먼저 칼리에게 확인하고, 아니면 까닭을 보여 주고 멈춥니다. 그때도 설정, 업데이트, 지우기는 됩니다. 듣는 중에 허가가 빠지면 재생과 공유도 끝납니다.

- 확인은 칼리의 접속구가 합니다. 앱에는 서버 목록을 넣지 않습니다.
- 칼리가 꺼져 있으면, 전에 확인된 사람은 마지막으로 이어진 때부터 3일 동안 혼자 들을 수 있습니다. 칼리가 돌아오면 바로 다시 확인합니다.
- 통화방 공유, 채팅, 같이 듣기, 음악봇 목록은 칼리의 접속구가 부탁을 받을 때마다 따로 확인합니다.

받기, 처음 열기, 지우기는 [packaging/FRIENDS.md](packaging/FRIENDS.md)를 보세요.

## 이 PC에 남기는 것

| 무엇 | Mac | 윈도우 |
|---|---|---|
| 로그인 토큰 | 키체인 'Karly Music Player' | 자격 증명 관리자 'Karly Music Player' |
| 설정(고른 배경 사진 포함) | ~/Library/Application Support/Karly | %APPDATA%\Karly |
| 칼리가 마지막으로 확인한 때(`access.json`) | 설정과 같은 폴더 | 설정과 같은 폴더 |
| 최근에 들은 링크 곡 50개, 링크 곡을 들은 횟수와 장르(1000곡까지), 날짜별로 들은 시간과 곡(40일까지), 가사 싱크, 이 PC에만 둔 즐겨찾기와 플레이리스트, 직접 붙여넣어 연 다른 사이트의 링크 | 설정과 같은 폴더 | 설정과 같은 폴더 |
| 캐시(앨범커버와 그림, 가사 200곡까지). 설정의 **캐시 초기화**로 비움 | ~/Library/Caches/Karly | %LOCALAPPDATA%\Karly\Cache |
| 새 버전으로 바꾸는 동안만: 받은 파일, 옆에 둔 새 앱과 옛 앱 | 캐시의 update, 앱 옆의 `.karly-new.app`, `.karly-old.app` | 캐시의 update, 설치 폴더 옆의 `.karly-new`, `.karly-old` |
| 디스코드가 켜지면 여는 감시 기능(앱을 직접 끄면 바로 사라짐) | ~/Library/LaunchAgents/com.karly.player.discord.plist, 설정 폴더의 `Karly Music Player` | 레지스트리 HKCU의 Run에 `Karly Music Player` 한 줄 |
| 기록 | ~/Library/Logs/Karly | %LOCALAPPDATA%\Karly\Logs |

저장한 MP3는 사용자의 파일이라 앱을 지워도 남습니다. 채팅 내용은 저장하지 않습니다. 앱의 **설정 → 모두 지우고 닫기**로 앱까지 전부 지워집니다(Mac은 앱이 휴지통으로 갑니다). 앱이 켜지지 않으면 윈도우는 '설치된 앱'에서, Mac은 같이 들어 있는 `uninstall_mac.sh`로 지웁니다. 디스코드와 칼리는 건드리지 않습니다.

## 디스코드와 함께 열리기

앱을 열면 작은 감시 기능이 같이 돌다가, 디스코드가 새로 켜지면 Karly를 최소화해서 엽니다. 디스코드가 떠 있는지만 5초마다 봅니다. 처음에는 켜져 있고 설정에서 끕니다. 앱을 직접 끄면 감시 기능도 사라지고, 다시 열면 살아납니다. 컴퓨터를 끄거나 앱이 멈춰 죽거나 새 버전으로 바꿀 때는 남습니다. Mac에서 앱을 휴지통에 넣기만 하면 감시 기능은 5분쯤 뒤 스스로 사라지고 설정은 남습니다. 윈도우는 창 대신 작업표시줄 오른쪽에 아이콘이 생깁니다.

## 새 버전

앱은 켤 때와 6시간마다 이 저장소의 최신 릴리스를 확인합니다. 새 버전이 있으면 뒤에서 조용히 받아 두고, 앱을 끄면 바꿉니다. 다음에 켤 때 새 버전이 뜹니다. '지금 다시 켜기'를 누르면 바로 바꾸고, 듣거나 공유하는 중에 앱이 저절로 닫히지는 않습니다. 설정에서 끄면 버튼을 누를 때만 받습니다. 어느 쪽이든 이 컴퓨터용 파일을 받아 크기와 sha256을 맞춰 보고, 새 앱을 한 번 돌려 본 뒤 앱을 끄고 바꿉니다. 새 앱의 창이 뜨지 않으면 쓰던 앱으로 되돌립니다. 릴리스 파일 이름은 `build.yml`이 만드는 그대로 두어야 앱이 찾습니다.

## 소스로 켜기

파이썬 3.10 이상과 ffmpeg가 필요합니다.

```bash
bash install_dev.sh               # 이 폴더에 .venv 하나만 만듦
.venv/bin/python -m karly_app
bash uninstall_dev.sh             # .venv와 앱이 남긴 것 지우기
```

윈도우는 `install_dev.ps1`과 `uninstall_dev.ps1`입니다.

## 설치 파일 (윈도우)

친구들은 `Karly-Music-Player.exe`(0.3MB쯤) 하나만 받습니다. 켜면 무엇이 깔리는지 보여 주고, 동의하면 이 저장소의 가장 새 릴리스에서 나머지(`….pack`)를 받아 sha256을 본 다음, 내 계정 폴더에 풀고 한 번 돌려 본 뒤 자리에 놓습니다. 끊기면 받던 곳부터 이어 받습니다. 동의하기 전에는 아무것도 쓰지 않고, 취소하면 받은 것까지 지웁니다. 관리자 권한은 필요 없고, WebView2가 없는 윈도우 10에서만 Microsoft에서 그것을 받습니다. 인터넷이 자꾸 끊기거나 작은 파일이 막히면 다 들어 있는 `Karly-Music-Player-full.exe`를 씁니다. 소스는 `packaging/setup/`이고, 윈도우에 들어 있는 .NET Framework로 묶습니다.

릴리스에는 아홉 파일이 다 있어야 합니다(`packaging/release_files.txt`). `….json`은 부품표라서, 앱의 업데이트가 이것을 보고 `….zip`에서 바뀐 자리만 받습니다(`karly_app/parts.py`). 0.2.2까지의 앱은 `….zip`을 통째로 받습니다.

Mac은 앱을 처음 켤 때 같은 화면이 나옵니다(`agree.py`).

## 묶기

`.github/workflows/build.yml`이 Mac 둘(애플칩, 인텔)과 윈도우용을 묶고, 묶은 앱이 스스로 검사(`--selftest`)를 통과해야 결과를 남깁니다. Actions에서 돌릴 때 '릴리스 초안도 만들기'를 켜면 받는 페이지 초안까지 만들고, 공개는 사람이 합니다.

직접 묶을 때는 `packaging/build_mac.sh`나 `packaging\build_windows.ps1`을 씁니다. 칼리의 접속 주소와 그 지문은 `defaults.json`에 넣지 않습니다. 들어 있으면 GitHub 묶기가 멈춥니다.

## 폴더

```
karly_app/    앱 (core 중심, gate 칼리 연결, player 재생, media 곡 정보, encoder 인코딩, timeline 배속과 건너뛰기,
              related 연관 재생, plays 들은 횟수, days 날짜별 기록, genres 장르, search 곡 찾기, lyrics 가사, sponsor 광고 구간,
              library 즐겨찾기와 플레이리스트, video 유튜브 영상 같이 보기, charts 인기차트, carry 칼리가 이어서 트는 대기열, front 처음 로그인할 때 칼리를 찾아 주는 안내소, chime 알림 소리, names 앱 이름, updater 새 버전 찾기와 받기, swap 앱 바꾸기와 되돌리기, autostart 디스코드 감시, native 최소화와 작업표시줄 아이콘, agree 처음 켤 때의 동의, winapp 윈도우의 앱 목록과 지우기, mp3 MP3로 저장(이 파일만 지우면 빠짐), ui 화면)
packaging/    묶기
uninstall/    앱이 안 켜질 때 Mac에서 지우기
tests/        시험
```

같이 들어 있는 다른 프로그램은 [THIRD_PARTY.md](THIRD_PARTY.md)에 있습니다.
