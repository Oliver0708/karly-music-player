"""앱에 든 안내소가 대답하고, 그 너머가 앱이 아는 칼리인지. 로그인은 하지 않음(앱이 로그인 버튼을 누를 때 맨 처음 묻는 것 하나만 물음).
  python packaging/check_front.py      칼리가 켜져 있어야 '됨'. 묶기와는 따로, 손으로만 돌림(.github/workflows/front.yml)"""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if sys.platform == "darwin":                    # 묶은 앱처럼(paths.use_bundled_certs): aiohttp보다 먼저
    import certifi
    os.environ["SSL_CERT_FILE"] = certifi.where()
from karly_app import front                      # noqa: E402
from karly_app.gate import VER                  # noqa: E402
from karly_app.settings import _builtin         # noqa: E402


async def main() -> int:
    d = _builtin()
    try:
        r = await front.ask(d["front"], d["front_pin"], {**VER, "type": "oauth_info"})
    except front.FrontError as e:
        print({"off": "안내소는 대답함, 칼리가 안 붙어 있음", "fake": "신분이 다름", "busy": "붐빔", "down": "안내소에 안 닿음"}.get(e.why, e.why))
        return 1
    try:                                        # 다른 신분을 기대하는 앱이면 거절해야 함
        await front.ask(d["front"], "0" * 64, {**VER, "type": "oauth_info"})
        print("다른 신분인데 받아들임")
        return 1
    except front.FrontError as e:
        wrong = e.why
    good = r.get("type") == "oauth_info" and bool(r.get("check")) and wrong == "fake"
    print("됨: 안내소가 대답하고 앱이 아는 칼리임" if good else f"이상함: {r.get('type')} {wrong}")
    return 0 if good else 1


sys.exit(asyncio.run(main()))
