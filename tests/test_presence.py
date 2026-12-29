"""디스코드 프로필의 '듣는 중': 앱 ID가 옛 설정에서도 들어가는지, 켜고 끄기, 디스코드가 꺼져 있을 때. 디스코드는 가짜."""
import json, os, sys, tempfile, time, types
from pathlib import Path
os.environ["KARLY_HOME"] = tempfile.mkdtemp(); sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from karly_app.settings import Settings
from karly_app import presence as P


def check(name, ok):
    assert ok, name; print("통과", name)


calls, alive = [], [True]


class RPC:
    def __init__(self, cid): calls.append(("id", cid))
    def connect(self):
        if not alive[0]: raise ConnectionError("디스코드가 꺼짐")
        calls.append(("connect",))
    def update(self, **k): calls.append(("update", k))
    def clear(self): calls.append(("clear",))
    def close(self): calls.append(("close",))


sys.modules["pypresence"] = types.SimpleNamespace(Presence=RPC, ActivityType=types.SimpleNamespace(LISTENING=2))
s = Settings(); cid = s.get("discord_client_id"); check("앱에 ID가 들어 있음", cid.isdigit() and 17 <= len(cid) <= 20)
s.path.parent.mkdir(parents=True, exist_ok=True); s.path.write_text(json.dumps({"discord_client_id": "", "presence": True, "skips_chosen": True}), encoding="utf-8")
o = Settings(); check("0.1.10에서 켜져 있던 것은 고른 것이 아님: 꺼진 채로 한 번 물어봄", not o.get("presence") and not o.get("presence_asked"))
o.save(); o = Settings(); check("답하기 전에 저장돼도 그대로", not o.get("presence") and not o.get("presence_asked"))
s.path.write_text(json.dumps({"presence": False}), encoding="utf-8"); o = Settings(); check("스스로 꺼 둔 사람에게는 안 물음", not o.get("presence") and o.get("presence_asked"))
s.path.write_text(json.dumps({"presence": True, "presence_asked": True}), encoding="utf-8"); check("고른 것은 그대로", Settings().get("presence")); s.path.write_text(json.dumps({"discord_client_id": ""}), encoding="utf-8")
check("옛 버전에서 빈 채로 저장된 것은 앱의 ID로", Settings().get("discord_client_id") == cid); s.path.write_text(json.dumps({"discord_client_id": "123456789012345678"}), encoding="utf-8"); check("직접 적은 ID는 그대로", Settings().get("discord_client_id") == "123456789012345678")


def until(f, t=4):
    e = time.time() + t
    while time.time() < e:
        if f(): return True
        time.sleep(.02)
    return False


run = Path(tempfile.mkdtemp()); os.environ["XDG_RUNTIME_DIR"] = str(run)
if sys.platform == "win32": P.near = lambda: (run / "discord-ipc-0").exists()
import asyncio
from karly_app.core import Core


async def answer():
    seen = []; fake = types.SimpleNamespace(configure=lambda *a: seen.append(a), status="off", show=lambda *a: None, clear=lambda: None, shutdown=lambda: None)
    Settings().path.unlink(missing_ok=True); c = Core(asyncio.get_running_loop(), presence=fake); check("새로 받은 사람도 꺼진 채로 물어봄", seen[-1] == (cid, False, True))
    await c.save_settings({"presence_asked": True}); check("보기만 하고 답이 없으면 안 보이는 쪽, 다시 안 물음", seen[-1] == (cid, False, False) and not Settings().get("presence"))
    await c.save_settings({"presence": True}); check("보이기를 고르면 켜지고 남음", seen[-1] == (cid, True, False) and Settings().get("presence")); await c.save_settings({"presence": False}); check("설정에서 끄기", seen[-1] == (cid, False, False))
    c.player.close() if hasattr(c.player, "close") else None


asyncio.run(answer())
p = P.Presence(); p.configure(cid, False, True); p.show("가", "", 0, 0, False); time.sleep(.2); check("디스코드가 꺼져 있으면 안 물음", p.status == "off" and not P.near())
(run / "discord-ipc-0").write_text(""); check("디스코드가 켜져 있음", P.near()); p.clear(); time.sleep(.2); check("곡이 없으면 안 물음", p.status == "off"); p.show("나", "", 0, 0, False); check("켜져 있고 곡이 나오면 물어봄", until(lambda: p.status == "ask"))
check("답하기 전에는 디스코드에 아무것도 안 보냄", not calls); p.configure(cid, False, False); check("안 보이기", until(lambda: p.status == "off") and not calls); p.clear()
p.configure(cid, True); p.show("가", "하늘정원", 30000, 200000, False)
check("띄움", until(lambda: any(c[0] == "update" for c in calls)) and p.status == "on"); a = next(c[1] for c in calls if c[0] == "update")
check("곡 이름(한 글자여도), 가수, 끝나는 시각", len(a["details"]) == 2 and a["details"].startswith("가") and a["state"].startswith("하늘정원 · ") and a["end"] - a["start"] == 200 and a["activity_type"] == 2 and "large_text" not in a)
p.show("가", "하늘정원", 30000, 200000, False, paused=True); check("멈추면 시각 없이", until(lambda: "start" not in [c[1] for c in calls if c[0] == "update"][-1])); p.clear(); check("곡이 없으면 지움", until(lambda: ("clear",) in calls))
calls.clear(); p.configure(cid, False); check("끄면 바로 지우고 끊음", until(lambda: ("close",) in calls and p.status == "off")); p.show("나나", "", 0, 0, True); time.sleep(.2); check("꺼 두면 아무것도 안 보냄", not any(c[0] == "update" for c in calls))
P.AGAIN_S = .1; alive[0] = False; p.configure(cid, True); check("디스코드가 켜져 있는데 안 이어지면 꺼져 있다고 하지 않음", until(lambda: p.status == "no_answer"))
(run / "discord-ipc-0").unlink(); p._wake.set(); check("디스코드가 꺼져 있으면 조용히 기다림", until(lambda: p.status == "no_discord")); (run / "discord-ipc-0").write_text(""); alive[0] = True; p.show("다다", "", 0, 0, True); check("켜지면 다시", until(lambda: any(c[0] == "update" and "칼리로 다 같이" in c[1]["state"] for c in calls)))
real = RPC.update; miss = [1]
def once(self, **k):
    if miss: miss.pop(); raise ConnectionError("한 번 끊김")
    real(self, **k)
RPC.update = once; calls.clear(); p.show("라라", "", 0, 0, False); check("한 번 끊긴 것은 곧 다시 이어지고, 그동안 다른 말을 안 함", until(lambda: any(c[0] == "update" for c in calls)) and p.status == "on" and ("close",) in calls); RPC.update = real
p.configure("", True); check("ID가 없으면 쉼", until(lambda: p.status == "no_id")); p.shutdown()
