"""디스코드 옆 좁은 창(beside.py): 어디에 놓을지, 따라가기, 내가 옮기거나 크기를 바꾸면 떨어지기, 자리가 없을 때. 창은 가짜. 진짜 창은 packaging/check_beside.py가 봄."""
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
check("낮은 디스코드 옆에서도 가장 낮은 높이는 지키고 화면 안에", place(Box(100, 900, 900, 300), [A], 400, 420)[0] == Box(1000, 620, 400, 420)); check("한쪽에 온전한 자리가 있으면 화면 경계에 걸치지 않음", place(Box(700, 50, 1000, 800), [A, B], 400, 420) == (Box(300, 50, 400, 800), "left")); check("어느 쪽에도 없으면 이어진 두 화면에 걸쳐서라도 붙음", place(Box(100, 50, 1700, 800), [A, B], 400, 420)[0] == Box(1800, 50, 400, 800))
D = Box(0, 1080, 1920, 1040)                                              # 위아래로 놓은 두 화면(위 화면의 작업표시줄 40칸이 사이에)
for y, at in ((60, 60), (400, 400), (700, 700), (1000, 1000), (1100, 1100), (1500, 1320)): check(f"위아래 두 화면: 디스코드가 {y}에 있어도 옆에 나란히", place(Box(100, y, 1200, 800), [A, D], 400, 420)[0] == Box(1300, at, 400, 800), place(Box(100, y, 1200, 800), [A, D], 400, 420))
check("화면 목록의 차례가 달라도 같음", place(Box(100, 400, 1200, 800), [D, A], 400, 420)[0] == Box(1300, 400, 400, 800)); check("위아래 두 화면에서 최대화: 그 화면 안에만", place(Box(-8, -8, 1536, 1056), [Box(0, 0, 1920, 1040), D], 390, 420)[0] == Box(1528, 0, 390, 1040), place(Box(-8, -8, 1536, 1056), [A, D], 390, 420))
N = Box(400, 1080, 1280, 680)                                             # 아래 화면이 좁음(노트북): 창이 설 폭이 위 화면에만 있으면 위 화면 안에
check("한쪽 화면에만 폭이 있으면 그 화면 안에", place(Box(300, 500, 1200, 800), [A, N], 400, 420) == (Box(1500, 240, 400, 800), "right")); check("둘 다 담으면 걸친 채로", place(Box(300, 500, 900, 800), [A, N], 400, 420)[0] == Box(1200, 500, 400, 800))
U = Box(0, -1200, 1920, 1160); check("위에 놓은 화면(음수 자리)에서도", place(Box(100, -500, 1200, 800), [A, U], 400, 420)[0] == Box(1300, -500, 400, 800)); check("떨어진 화면은 하나로 안 봄", place(Box(100, 700, 1200, 800), [A, Box(0, 1300, 1920, 1000)], 400, 420)[0] == Box(1300, 240, 400, 800))
last = None
for x in range(100, 2300, 20):                                            # 왼쪽 화면에서 오른쪽 화면으로 끌고 가는 내내 붙어 있음
    at, last = place(Box(x, 50, 1200, 800), [A, B], 400, 420, last or "right"); assert at and (at.x == x + 1200 or at.right == x) and at.y == 50, (x, at)
check("좌우 두 화면 사이로 끌고 가는 내내 옆에", True); check("높이가 다른 좌우 화면에 걸치면 둘 다에 있는 높이만", place(Box(100, 0, 1700, 1000), [A, Box(1920, 200, 1920, 1040)], 400, 420)[0] == Box(1800, 200, 400, 840), place(Box(100, 0, 1700, 1000), [A, Box(1920, 200, 1920, 1040)], 400, 420))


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
    def wide(s): return s.m.w >= 480 and s.m.h >= 420
    def usual(s): s.low = (480, 420); s.log.append("가장 작은 크기")
    def front(s): return s.top
    def lift(s): s.log.append("앞으로")
    def rest(s, on): s.nap = on
    def begin(s, low): s.low, s.big = low, False; return s.m
    def end(s, back): s.m, s.low = back, (480, 420)


import threading, types
beside.threading = types.SimpleNamespace(Event=threading.Event, RLock=threading.RLock, Thread=lambda **k: types.SimpleNamespace(start=lambda: None))      # 여기서는 한 번씩 손으로 돌림
f, said, kept = Fake(), [], []; b = Beside(f, said.append, kept.append)
f.d = None; check("디스코드가 없으면 그대로", not b.start()["ok"] and f.m == Box(300, 100, 1200, 780) and not said); f.d = Box(0, 0, 1920, 1040); check("자리가 없으면 그대로", "자리가 없" in b.start()["message"] and not said); f.d = Box(100, 50, 1000, 800)
check("붙음", b.start(400)["ok"] and f.m == Box(1100, 50, 400, 800) and f.low == (360, 420) and said == [{"on": True, "narrow": False}] and b.start()["ok"] and len(said) == 1)
b.until = 0.0; n = len(f.log); check("가만히 있으면 아무것도 안 함", b.tick() == beside.STILL and len(f.log) == n); f.d = Box(150, 80, 1000, 700); check("디스코드가 움직이면 따라가고 그동안은 자주 봄", b.tick() == beside.MOVING and f.m == Box(1150, 80, 400, 700))
f.d = None; b.tick(); f.d = Box(0, 0, 1920, 1040); b.tick(); check("최소화하거나 최대화하면 그 자리에서 기다림", f.m == Box(1150, 80, 400, 700) and b.on); f.d = Box(200, 80, 1000, 700); b.tick(); check("다시 자리가 나면 옆으로", f.m == Box(1200, 80, 400, 700))
f.log.clear(); f.top = True; b.tick(); b.tick(); check("디스코드를 앞으로 꺼내면 같이 앞으로, 한 번만", f.log == ["앞으로"]); f.gone = True; f.d = Box(0, 80, 900, 700); b.tick(); check("내려 둔 창은 안 건드림", f.m.x == 1200); f.gone = False; b.tick(); check("다시 꺼내면 옆으로", f.m.x == 900)
f.s, f.m = [A, D], Box(1200, 80, 400, 700); f.d = Box(200, 700, 1000, 700); b.want = f.m; b.tick(); check("위아래 두 화면 사이에 걸친 채로 따라감", f.m == Box(1200, 700, 400, 700) and b.on, f.m); f.s = [A]; f.d = Box(10, 80, 900, 700); b.tick()
f.k = 1.5; f.m = Box(900, 80, 600, 700); b.tick(); check("배율이 다른 화면으로 가면 폭도 그만큼, 내가 바꾼 것으로 안 셈", f.m == Box(910, 80, 600, 700) and not kept and b.on, f.m); f.k = 1.0; b.tick(); f.m = Box(910, 80, 610, 700); b.tick(); check("배율이 돌아온 뒤에도", f.m == Box(910, 80, 400, 700) and b.on, f.m)
FIRST, OFF, NARROW, ON = Box(300, 100, 1200, 780), {"on": False, "narrow": False}, {"on": False, "narrow": True}, {"on": True, "narrow": False}
def calm(): b.until = 0.0; b.tick()                                       # 디스코드도 창도 한참 가만히 있던 때로
def hold(m): f.down = True; f.m = m; b.tick(); f.down = False             # 마우스로 끌고 있는 것을 앱이 봄
def again(d=Box(100, 50, 1000, 800)): f.d, f.s, f.k, f.big, f.gone, f.m = d, [A], 1.0, False, False, FIRST; b.stop(); f.m, b.back, f.low = FIRST, None, (480, 420); assert b.start(400)["ok"]; calm(); kept.clear(); said.clear(); f.log.clear(); return f.m

# 끌어서 떼기
at = again(); f.down, f.m = True, Box(700, 300, 400, 800); n = len(f.log); check("끄는 동안에는 싸우지도 떨어지지도 않음", b.tick() == beside.STILL and b.on and len(f.log) == n and not said); f.down = False; b.tick()
check("놓으면 완전히 떨어지고 놓은 자리에 그대로", not b.on and f.m == Box(700, 300, 400, 800) and f.nap and said == [NARROW], (f.m, said)); check("아직 좁으면 가장 작은 크기는 그대로(창이 안 튐)", f.low == (360, 420) and b.narrow)
f.d = Box(400, 60, 900, 700)
for _ in range(5): b.tick()
check("떨어진 뒤에는 디스코드가 움직여도 안 따라감", f.m == Box(700, 300, 400, 800) and len(said) == 1)
f.down, f.m = True, Box(700, 300, 900, 800); b.tick(); check("넓히는 도중에는 가장 작은 크기를 안 건드림", f.low == (360, 420) and said == [NARROW]); f.down = False; b.tick(); check("넓혀 놓으면 보통 창: 가장 작은 크기가 돌아오고 돌아갈 자리는 잊음", f.low == (480, 420) and said[-1] == OFF and b.back is None and not b.narrow and f.m == Box(700, 300, 900, 800))
f.d = Box(100, 50, 1000, 800); b.start(400); check("그 뒤에 붙였다 원래 크기로 하면 넓힌 그 크기로", f.m == Box(1100, 50, 400, 800)); b.stop(); check("넓힌 크기", f.m == Box(700, 300, 900, 800) and f.low == (480, 420) and said[-1] == OFF, f.m)
again(); hold(Box(500, 200, 400, 800)); b.tick(); b.stop(); check("떨어진 좁은 창에서 넓은 창으로: 붙기 전의 크기와 자리", f.m == FIRST and f.low == (480, 420) and said[-1] == OFF, f.m)
again(); hold(Box(500, 200, 400, 800)); b.tick(); check("떨어진 좁은 창을 다시 붙임", b.start(400)["ok"] and f.m == Box(1100, 50, 400, 800) and said[-1] == ON); b.stop(); check("그래도 처음 크기를 기억함", f.m == FIRST)

# 크기 바꾸기
again(); hold(Box(1100, 50, 700, 800)); b.tick(); check("넓히면 떨어지고 새 크기 그대로, 바로 보통 창", not b.on and f.m == Box(1100, 50, 700, 800) and said == [OFF] and f.low == (480, 420) and not kept, (f.m, said))
again(); hold(Box(1100, 50, 440, 800)); b.tick(); check("조금 넓혀도 떨어지고, 그 폭은 다음에 붙을 때", not b.on and f.m == Box(1100, 50, 440, 800) and kept == [440] and said == [NARROW]); b.start(kept[-1]); check("다시 붙이면 고른 폭으로", f.m == Box(1100, 50, 440, 800))
again(); hold(Box(1100, 50, 400, 600)); b.tick(); check("높이만 바꿔도 떨어짐, 폭은 새로 안 적음", not b.on and f.m.h == 600 and not kept)
again(); hold(Box(200, 90, 440, 800)); b.tick(); check("다른 화면으로 끌어 놓아 폭이 달라진 것은 고른 폭으로 안 셈", not b.on and not kept)
again(); f.big = True; b.tick(); check("최대화하면 떨어짐. 넓은 창이라 버튼도 안 남음", not b.on and said == [OFF] and f.low == (360, 420)); f.big = False; b.tick(); check("최대화를 풀면 좁은 창으로", said[-1] == NARROW and f.m.w == 400); b.stop(); check("거기서도 처음 크기로", f.m == FIRST)

# 살짝 건드림
at = again(); hold(Box(at.x + 9, at.y - 7, 400, 800)); b.tick(); check("제목 줄을 누르다 몇 칸 밀리면 제자리로, 안 떨어짐", b.on and f.m == at and not said, f.m); hold(Box(at.x, at.y, 403, 800)); b.tick(); check("가장자리를 살짝 건드린 것도", b.on and f.m == at and not kept, f.m)
hold(Box(at.x + 200, at.y, 400, 800)); f.down, f.m = True, at; b.tick(); f.down = False; b.tick(); calm(); check("끌다가 제자리에 놓으면 그대로 붙어 있음", b.on and f.m == at and not b.hand); f.k = 2.0; b.scale = 2.0; f.m = b.want = Box(1100, 50, 800, 800); calm(); hold(Box(1128, 50, 800, 800)); b.tick(); check("배율이 큰 화면에서는 그만큼 넉넉하게", b.on)

# 내 손이 아닌 것
at = again(); f.d = None
for _ in range(4): b.tick()
check("디스코드가 닫히거나 최소화돼도 안 떨어짐", b.on and f.m == at and not said); f.d = Box(150, 60, 1000, 800); b.tick(); check("다시 나오면 옆으로", f.m == Box(1150, 60, 400, 800) and b.on)
f.d = None; b.tick(); hold(Box(300, 300, 400, 800)); b.tick(); f.d = Box(100, 50, 1000, 800); b.tick(); b.tick(); check("디스코드가 없는 동안 끌어 옮긴 것도 떨어진 것: 돌아와도 안 끌려감", not b.on and f.m == Box(300, 300, 400, 800), f.m)
again(); f.d = Box(0, 0, 1920, 1040); b.tick(); calm(); hold(Box(300, 300, 400, 800)); b.tick(); check("최대화한 디스코드 위에서 기다리던 창을 끌어도 떨어짐", not b.on)
at = again(); f.d = Box(60, 50, 1000, 800); f.m = Box(at.x + 300, 50, 620, 900); b.tick(); check("디스코드가 움직이는 사이에 창이 저절로 달라지면(배율이 다른 화면) 다시 옆으로", b.on and f.m == Box(1060, 50, 400, 800), f.m)
f.m = Box(1060, 50, 620, 900); b.tick(); check("옮긴 바로 뒤에 늦게 달라진 것도 내가 한 것이 아님", b.on and f.m == Box(1060, 50, 400, 800) and not said, f.m); calm(); f.s = [Box(0, 0, 2560, 1400)]; f.m = Box(300, 0, 400, 800); b.tick(); check("모니터를 빼거나 해상도가 바뀌어 밀려난 것도", b.on and f.m == Box(1060, 50, 400, 800), f.m)
again(); f.m = Box(0, 0, 960, 1040); b.tick(); check("Win+화살표로 화면 반쪽에 붙이면(마우스 없이) 떨어짐", not b.on and f.m == Box(0, 0, 960, 1040) and said == [OFF])
at = again(); hold(Box(500, 300, 400, 800)); f.d = Box(160, 70, 1000, 800); b.tick(); check("앱을 끄는 동안 디스코드가 저절로 움직였어도 떨어짐", not b.on and f.m == Box(500, 300, 400, 800))
again(); b.until = time.monotonic() + 9; n = len(f.log)
for i in range(60): f.m = Box(600 + i * 30, 50, 700, 800); b.tick()
check("다른 프로그램이 자꾸 옮기면 끝없이 싸우지 않음", len(f.log) - n <= 6 and b.on, len(f.log) - n); f.d = Box(120, 50, 1000, 800); f.m = b.want; b.tick(); check("그래도 디스코드가 움직이면 다시 옆으로", f.m == Box(1120, 50, 400, 800), f.m)

# 우다다
import random
r = random.Random(5); again()
for i in range(6000):
    x = r.random(); f.big = f.big and x > .2
    if x < .1: b.start(r.choice([360, 400, 460]))
    elif x < .16: b.stop()
    elif x < .3: f.down = not f.down
    elif x < .5 and f.down: f.m = Box(r.randrange(-200, 1900), r.randrange(0, 900), max(f.low[0], r.randrange(300, 1300)), max(f.low[1], r.randrange(300, 1000)))
    elif x < .6: f.d = r.choice([None, Box(r.randrange(0, 900), 50, 1000, 800), Box(0, 0, 1920, 1040)])
    elif x < .63: f.big = True
    elif x < .7: f.gone = not f.gone
    elif x < .75: f.k = r.choice([1.0, 1.5])
    elif x < .8: b.until = 0.0
    was = f.m; off = not b.on; b.tick(); assert not (b.on and b.narrow) and not (off and f.m != was) and (b.on or b.narrow or f.low == (480, 420)), (i, b.on, b.narrow, f.low)
f.down = f.big = f.gone = False; f.k, f.s = 1.0, [A]; b.stop(); check("누르고 끌고 최대화하기를 마구 섞어도: 떨어진 창은 안 움직이고, 끝나면 보통 창", not b.on and not b.narrow and f.low == (480, 420) and said[-1] == OFF)
again(); f.SETTLE = True; at = f.m
for k in range(5): f.d = Box(100 + 40 * k, 50 + 60 * k, 900 - 90 * k, 700 - 70 * k); b.tick()
check("맥: 크기가 줄곧 바뀌는 동안(최소화)은 안 따라감", f.m == at); f.d = Box(100, 50, 900, 700); b.tick(); b.tick(); check("맥: 크기가 멈추면 따라감", f.m == Box(1000, 50, 400, 700)); f.d = Box(130, 50, 900, 700); b.tick(); check("맥: 옮기기만 하면 바로", f.m.x == 1030); b.stop(); f.SETTLE = False
def boom(): raise OSError("창이 없음")
b.start(400); f.discord = boom
real = beside.STILL; beside.STILL = .001; b._loop(b.turn); check("자꾸 안 되면 그만 따라가고 앱은 그대로", not b.on and b.fails == 3 and said[-1] == NARROW); beside.STILL = real; f.begin = lambda low: boom(); f.discord = lambda: f.d; b.back = None; check("붙이다 안 되면 말해 줌", not b.start(400)["ok"] and not b.on)


async def app():
    core = Core(asyncio.get_running_loop()); check("안 되는 컴퓨터에서는 버튼도 없음", core.snapshot()["app"]["beside"] is None and not (await core.beside())["ok"])
    g = Fake(); one = Beside(g, core.beside_is, core.beside_wide); core.window_ops["beside"] = lambda: one; core.settings.update({"beside_w": 420})
    check("앱에서 붙이고 떼기", (await core.beside(True))["ok"] and g.m.w == 420 and core.snapshot()["app"]["beside"] == ON and (await core.beside(False))["ok"] and g.m.w == 1200 and core.beside_on == OFF)
    await core.shutdown()
asyncio.run(app()); print("모두 통과")
