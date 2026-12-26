"""창의 X: 묻기, 남기기, 완전히 종료. 못 닫는 앱이 되지 않는지."""
import asyncio, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import leave
from karly_app.core import Core
leave.ANSWER_S, leave.AGAIN_S = .3, .2
how, can, did = [""], [True], []
def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok, d
x = leave.Leave(lambda: how[0], lambda: can[0], lambda: did.append("묻기"), lambda: did.append("숨기기"), lambda: did.append("닫기"))
check("처음에는 물어보고 안 닫음", x.press() is False and did == ["묻기"]); x.answer("asked"); time.sleep(.5); check("물어보는 동안 기다림", did == ["묻기"])
x.answer("stay"); did.clear(); check("취소하면 다음에 또 물어봄", x.press() is False and did == ["묻기"]); x.answer("asked"); x.answer("tray"); check("남기기", did == ["묻기", "숨기기"])
did.clear(); x.press(); x.answer("asked"); x.answer("quit"); check("완전히 종료", did == ["묻기", "닫기"])
did.clear(); x.press(); time.sleep(.5); check("묻는 창이 안 뜨면 그냥 닫힘", did == ["묻기", "닫기"]); x.at = 0.0
did.clear(); x.press(); x.answer("asked"); check("바로 두 번 누른 것은 한 번으로", x.press() is False and did == ["묻기"]); time.sleep(.25); check("묻는 중에 또 누르면 닫힘", x.press() is True); x.answer("stay")
did.clear(); how[0] = "tray"; check("남기기를 기억하면 안 묻고 숨김", x.press() is False and did == ["숨기기"]); how[0] = "quit"; check("종료를 기억하면 안 묻고 닫힘", x.press() is True and did == ["숨기기"])
how[0] = "tray"; can[0] = False; did.clear(); check("다시 열 길이 없으면 숨기지 않고 닫힘", x.press() is True and not did); can[0] = True
x._ask = lambda: 1 / 0; how[0] = ""; check("묻다가 오류가 나면 닫힘", x.press() is True)


async def app():
    c = Core(asyncio.get_running_loop()); got = []; c.window_ops["leave"] = got.append
    await c.close_app("asked"); await c.close_app("tray"); check("앱: 이번만", got == ["asked", "tray"] and c.settings.get("close_to") == "")
    await c.close_app("stay", keep=True); check("앱: 취소는 기억 안 함", c.settings.get("close_to") == ""); await c.close_app("quit", keep=True); check("앱: 다음부터 묻지 않기", c.settings.get("close_to") == "quit" and got[-1] == "quit")
    check("앱: 설정에서 바꿈", (await c.save_settings({"close_to": ""}))["ok"] and c.settings.get("close_to") == "" and not (await c.save_settings({"close_to": "x"}))["ok"] and c.settings.get("close_to") == "")
asyncio.run(app()); print("모두 통과")
