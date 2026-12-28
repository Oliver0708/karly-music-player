"""디스코드 옆 좁은 창(beside.py): 어디에 놓을지, 따라가기, 내가 옮기면 놓아주기, 자리가 없을 때. 창은 가짜. 진짜 창은 packaging/check_beside.py가 봄."""
import asyncio, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import beside
from karly_app.beside import Beside, Box, place
from karly_app.core import Core


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
A, B = Box(0, 0, 1920, 1040), Box(1920, 0, 1920, 1040)
check("오른쪽에 자리가 있으면 오른쪽, 높이는 디스코드와 같게", place(Box(100, 50, 1200, 800), [A], 400, 420) == (Box(1300, 50, 400, 800), "right"))
check("없으면 왼쪽", place(Box(700, 50, 1200, 800), [A], 400, 420) == (Box(300, 50, 400, 800), "left")); check("지금 쪽에 자리가 있으면 안 넘어감", place(Box(500, 50, 800, 800), [A], 400, 420, "left")[1] == "left")
check("양쪽 다 없으면 못 놓음", place(Box(0, 0, 1920, 1040), [A], 400, 420)[0] is None); check("화면이 둘이면 옆 화면으로. 최대화한 창은 몇 칸 삐져나와 있음", place(Box(-8, -8, 1936, 1056), [A, B], 400, 420)[0] == Box(1920, 0, 400, 1040))
check("낮은 디스코드 옆에서도 가장 낮은 높이는 지키고 화면 안에", place(Box(100, 900, 900, 300), [A], 400, 420)[0] == Box(1000, 620, 400, 420)); check("화면 경계에 걸치지 않음", place(Box(100, 50, 1700, 800), [A, B], 400, 420)[0] is None)


class Fake:
    SETTLE = False
    def __init__(s): s.d, s.m, s.s, s.k, s.down, s.big, s.gone, s.top, s.log, s.low = Box(100, 50, 1000, 800), Box(300, 100, 1200, 780), [A], 1.0, False, False, False, False, [], (480, 420)
    def run(s, fn): fn()
    def discord(s): return s.d
    def mine(s): return s.m
    def screens(s): return s.s
    def scale(s, d): return s.k
    def move(s, at): s.m = at; s.log.append(at)
    def held(s): return s.down
    def hidden(s): return s.gone
    def plain(s): return not s.big
    def front(s): return s.top
    def lift(s): s.log.append("앞으로")
    def rest(s, on): s.nap = on
    def begin(s, low): s.low, s.big = low, False; return s.m
    def end(s, back): s.m, s.low = back, (480, 420)


import threading, types
beside.threading = types.SimpleNamespace(Event=threading.Event, RLock=threading.RLock, Thread=lambda **k: types.SimpleNamespace(start=lambda: None))      # 여기서는 한 번씩 손으로 돌림
f, said, kept = Fake(), [], []; b = Beside(f, said.append, kept.append)
f.d = None; check("디스코드가 없으면 그대로", not b.start()["ok"] and f.m == Box(300, 100, 1200, 780) and not said); f.d = Box(0, 0, 1920, 1040); check("자리가 없으면 그대로", "자리가 없" in b.start()["message"] and not said); f.d = Box(100, 50, 1000, 800)
check("붙음", b.start(400)["ok"] and f.m == Box(1100, 50, 400, 800) and f.low == (360, 420) and said == [{"on": True, "small": True}] and b.start()["ok"] and len(said) == 1)
n = len(f.log); check("가만히 있으면 아무것도 안 함", b.tick() == beside.STILL and len(f.log) == n); f.d = Box(150, 80, 1000, 700); check("디스코드가 움직이면 따라가고 그동안은 자주 봄", b.tick() == beside.MOVING and f.m == Box(1150, 80, 400, 700))
f.d = None; b.tick(); f.d = Box(0, 0, 1920, 1040); b.tick(); check("최소화하거나 최대화하면 그 자리에서 기다림", f.m == Box(1150, 80, 400, 700) and b.on); f.d = Box(200, 80, 1000, 700); b.tick(); check("다시 자리가 나면 옆으로", f.m == Box(1200, 80, 400, 700))
f.log.clear(); f.top = True; b.tick(); b.tick(); check("디스코드를 앞으로 꺼내면 같이 앞으로, 한 번만", f.log == ["앞으로"]); f.gone = True; f.d = Box(0, 80, 900, 700); b.tick(); check("내려 둔 창은 안 건드림", f.m.x == 1200); f.gone = False; b.tick(); check("다시 꺼내면 옆으로", f.m.x == 900)
f.down, f.m = True, Box(900, 80, 440, 700); b.tick(); check("폭을 끄는 동안에는 기다림", b.width == 400); f.down = False; b.tick(); check("놓으면 그 폭으로", b.width == 440 and kept == [440] and f.m == Box(900, 80, 440, 700)); f.m = Box(900, 80, 900, 700); b.tick(); check("너무 넓히면 460까지", f.m.w == 460 and kept[-1] == 460)
f.k = 1.5; f.m = Box(900, 80, 600, 700); f.d = Box(10, 80, 900, 700); b.tick(); check("배율이 다른 화면으로 가면 폭도 그만큼, 내가 바꾼 것으로 안 셈", f.m == Box(910, 80, 690, 700) and kept[-1] == 460 and b.on, f.m); f.k = 1.0; f.m = Box(910, 80, 460, 700); b.tick()
f.m = Box(300, 300, *f.m[2:]); b.tick(); check("내가 창을 옮기면 놓아주고 그 자리에", not b.on and f.nap and f.m[:2] == (300, 300) and said[-1] == {"on": False, "small": True}); b.stop(); check("원래 크기로: 처음 자리와 처음 크기", f.m == Box(300, 100, 1200, 780) and f.low == (480, 420) and said[-1] == {"on": False, "small": False})
b.start(400); f.m = Box(1, 1, *f.m[2:]); b.tick(); b.start(400); b.stop(); check("떨어졌다 다시 붙어도 처음 크기를 기억함", f.m == Box(300, 100, 1200, 780)); b.start(400); f.big = True; b.tick(); check("최대화하면 놓아줌", not b.on); b.stop(); f.big = False
f.SETTLE = True; f.d = Box(100, 50, 1000, 800); b.start(400); at = f.m
for k in range(5): f.d = Box(100 + 40 * k, 50 + 60 * k, 900 - 90 * k, 700 - 70 * k); b.tick()
check("맥: 크기가 줄곧 바뀌는 동안(최소화)은 안 따라감", f.m == at); f.d = Box(100, 50, 900, 700); b.tick(); b.tick(); check("맥: 크기가 멈추면 따라감", f.m == Box(1000, 50, 400, 700)); f.d = Box(130, 50, 900, 700); b.tick(); check("맥: 옮기기만 하면 바로", f.m.x == 1030); b.stop(); f.SETTLE = False
def boom(): raise OSError("창이 없음")
b.start(400); f.discord = boom
real = beside.STILL; beside.STILL = .001; b._loop(b.turn); check("자꾸 안 되면 그만 따라가고 앱은 그대로", not b.on and b.fails == 3 and said[-1]["on"] is False); beside.STILL = real; f.begin = lambda low: boom(); f.discord = lambda: f.d; b.back = None; check("붙이다 안 되면 말해 줌", not b.start(400)["ok"] and not b.on)


async def app():
    core = Core(asyncio.get_running_loop()); check("안 되는 컴퓨터에서는 버튼도 없음", core.snapshot()["app"]["beside"] is None and not (await core.beside())["ok"])
    g = Fake(); one = Beside(g, core.beside_is, core.beside_wide); core.window_ops["beside"] = lambda: one; core.settings.update({"beside_w": 420})
    check("앱에서 붙이고 떼기", (await core.beside(True))["ok"] and g.m.w == 420 and core.snapshot()["app"]["beside"] == {"on": True, "small": True} and (await core.beside(False))["ok"] and g.m.w == 1200 and not core.beside_on["small"])
    await core.shutdown()
asyncio.run(app()); print("모두 통과")
