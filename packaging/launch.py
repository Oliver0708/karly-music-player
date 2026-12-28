# PyInstaller 시작 파일 (묶은 앱이 여기서 시작)
import sys

if sys.argv[1:2] == ["--watch-discord"]:         # 디스코드 감시(윈도우): 앱의 나머지를 불러오지 않아 가벼움
    from karly_app import autostart
    sys.exit(autostart.watch())

if sys.argv[1:2] == ["--voice"]:                 # 노래방의 목소리(sing.py가 켬): 앱과 떨어진 프로그램이라 앱이 바빠도 안 끊김
    from karly_app import voice
    sys.exit(voice.main())

if sys.platform == "win32":
    from karly_app import winready
    winready.unmark()                            # 받은 zip을 푼 파일의 '받은 파일' 표시를, .NET 부품을 열기 전에 뗌

from karly_app.main import main                  # noqa: E402

main()
