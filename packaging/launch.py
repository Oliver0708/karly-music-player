# PyInstaller 시작 파일 (묶은 앱이 여기서 시작)
import sys

if sys.argv[1:2] == ["--watch-discord"]:         # 디스코드 감시(윈도우): 앱의 나머지를 불러오지 않아 가벼움
    from karly_app import autostart
    sys.exit(autostart.watch())

from karly_app.main import main                  # noqa: E402

main()
