"""반복, 섞기, 이전 곡, 다음 곡 목록: 대기열 순서 규칙과, 앱에서 정말 그 순서로 나오는지. (인터넷과 스피커 필요 없음)"""
import asyncio, os, random, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.modules["sounddevice"] = None                       # 진짜 스피커는 안 씀: 소리 없이 시간만 흐르게
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp()
os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app.core import Core
from karly_app.media import Track, probe_file
from karly_app.playorder import PlayOrder
from karly_app.settings import Settings


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d); assert ok


class Mem(dict):
    def update(self, ch): dict.update(self, ch)


def order(n, repeat="off", at=0):
    o = PlayOrder(Mem(repeat=repeat, shuffle=False)); o.add([Track(title=str(i)) for i in range(n)])
    if n: o.go(at)
    return o


def names(o): return [t.title for t in o.queue]


def step(o, auto=True):
    """한 곡이 끝남. 목록이 말한 다음 곡과 정말 나온 곡이 같은지도 봄."""
    said, want = o.upcoming(), o.peek()
    first = o.queue[said[0]] if said else None
    i = o.after(auto)
    if i is None:
        assert not said; return None
    o.go(i)
    if not (auto and o.repeat == "one"): assert o.current is first, "목록과 다른 곡이 나옴"
    if auto: assert o.current is want, "미리 알려 준 곡과 다름"
    return o.current.title


def rules():
    o = order(3); check("반복 끔: 순서대로 틀고 끝남", [step(o) for _ in range(3)] == ["1", "2", None])
    o = order(3, "all"); check("전체 반복: 한 바퀴 돌아 처음부터", [step(o) for _ in range(5)] == ["1", "2", "0", "1", "2"])
    o = order(1, "all"); check("전체 반복에 한 곡뿐이면 그 곡을 다시", step(o) == "0" and step(o, False) == "0")
    o = order(3, "one", 1); check("한 곡 반복: 저절로 끝나면 같은 곡", [step(o), step(o)] == ["1", "1"])
    check("한 곡 반복 중 다음을 누르면 넘어감, 끝에서는 처음으로", [step(o, False), step(o), step(o, False)] == ["2", "2", "0"])
    # 이전 곡은 정말 들었던 곡
    o = order(9, at=2); o.go(o.pick(7)); i = o.before(); o.go(i, True)
    check("이전: 앞 번호가 아니라 들었던 곡", o.current.title == "2" and step(o, False) == "3")
    o = order(5, at=3); check("이전: 들은 곡이 없으면 앞 번호", o.before() == 2)
    o = order(4, "one", 1); step(o); step(o, False); o.go(o.before(), True); check("한 곡 반복 뒤에도 이전은 앞 곡", o.current.title == "1")
    o = order(5); step(o); step(o); o.remove(1); check("이전: 뺀 곡은 건너뜀", o.queue[o.before()].title == "0")
    for seed in range(300):
        random.seed(seed); n = random.randint(1, 9); at = random.randrange(n)
        o = order(n, "all" if seed % 2 else "off", at); cur = o.current; plain = names(o)
        o.set_shuffle(True)
        assert o.current is cur and sorted(names(o)) == sorted(plain), "지금 곡이 바뀜"
        heard = [cur.title]
        while len(heard) < n: heard.append(step(o))
        assert sorted(heard) == sorted(plain), "한 바퀴에 모든 곡이 한 번씩 안 나옴"
        if o.repeat == "off": assert step(o) is None
        else:
            r2 = [step(o) for _ in range(n)]
            assert sorted(r2) == sorted(plain) and (n == 1 or r2[0] != heard[-1]), "다음 바퀴"
        back = [o.current.title]
        if n > 2:                                        # 이전 두 번, 다음 두 번이면 제자리
            a = o.current; o.go(o.before(), True); b = o.current; o.go(o.before(), True)
            assert step(o, False) == b.title and step(o, False) == a.title, "이전 뒤에 다음이 어긋남"
        o.set_shuffle(False); assert names(o) == plain and o.current.title == back[0], "원래 순서로 안 돌아옴"
    check("섞기: 지금 곡은 그대로, 한 바퀴에 모두 한 번씩, 새 바퀴는 새로, 끄면 원래 순서", True)
    random.seed(4); o = order(6, "all"); o.set_shuffle(True); seen = set()
    for _ in range(12): seen.add(tuple(step(o) for _ in range(6)))
    check("섞기 + 전체 반복: 바퀴마다 다르게 섞임", len(seen) > 6)
    # 섞는 중에 고르기, 넣기, 빼기
    for seed in range(200):
        random.seed(seed); o = order(8); o.set_shuffle(True); step(o); heard = [t.title for t in o.queue[:2]]
        o.go(o.pick(random.randrange(3, 8))); heard.append(o.current.title)
        o.add([Track(title="새 곡")]); gone = o.queue[-1]; o.remove(len(o.queue) - 1)
        while (x := step(o)): heard.append(x)
        assert sorted(heard + [gone.title]) == sorted([str(i) for i in range(8)] + ["새 곡"]), "섞는 중에 고르면 빠지는 곡이 생김"
        o.set_shuffle(False); assert [t for t in names(o) if t != "새 곡"] == sorted(t for t in names(o) if t != "새 곡")
    check("섞는 중에 고르고 넣고 빼도 빠지거나 두 번 나오는 곡이 없음", True)
    o = PlayOrder(Mem(repeat="off", shuffle=True)); ts = [Track(title=str(i)) for i in range(6)]; i = o.add(ts, ts[3]); o.go(o.pick(i))
    check("섞기를 켜 둔 채 처음 넣으면 고른 곡부터, 나머지도 다 나옴", o.current is ts[3] and len(o.upcoming()) == 5)
    o = order(3); was = o.current; o.remove(0); check("공유하던 곡을 빼면 그 자리에 온 곡이 다음", o.queue[o.after(True, was)].title == "1")
    o = order(3, at=2); was = o.current; o.remove(2); check("공유하던 마지막 곡을 빼면 끝", o.after(True, was) is None)
    o = order(0, "all"); check("빈 대기열", o.upcoming() == [] and o.after(True) is None and o.before() is None and o.peek() is None); o.set_shuffle(True); o.set_shuffle(False)


async def until(f, t=8.0):
    e = time.monotonic() + t
    while time.monotonic() < e:
        if f(): return True
        await asyncio.sleep(.02)
    return False


async def app():
    core = Core(asyncio.get_running_loop()); core.settings.update({"fade_s": 0}); files = []
    for i in range(3):
        f = os.path.join(H, f"{i}.wav"); files.append(f)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=f={300 + i * 100}:d=1.5", "-metadata", f"title={i}", f], check=True)
    played, ev = [], []
    real = core.player.play
    core.player.play = lambda t, s=0: (played.append((t.title, s)), real(t, s))
    async def sub(m): ev.append(m)
    core.subscribers.add(sub)
    core.set_mode(repeat="all"); await core.add_files(files)
    await until(lambda: len(played) == 5, 12); check("앱: 전체 반복으로 처음 곡부터 다시", [p[0] for p in played[:5]] == ["0", "1", "2", "0", "1"], (played, core.player.state()))
    core.set_mode(repeat="one"); n = len(played); await until(lambda: len(played) >= n + 2, 8)
    check("앱: 한 곡 반복", [p[0] for p in played[n:n + 2]] == ["1", "1"], played)
    await core.next(); check("앱: 한 곡 반복 중 다음은 넘어감", played[-1][0] == "2")
    await core.prev(); check("앱: 이전은 들었던 곡", played[-1][0] == "1")
    n, gen = len(played), core.player.gen; core.set_mode(shuffle=True); core.set_mode(repeat="off"); await asyncio.sleep(.3)
    check("앱: 섞기와 반복을 눌러도 나오던 곡이 안 끊김", core.player.gen == gen and len(played) == n and core.player.playing)
    q = [m for m in ev if m["kind"] == "queue"][-1]["data"]; want = [q["queue"][i]["title"] for i in q["next"]]
    await until(lambda: not core.player.playing and len(played) >= n + len(want), 10); await asyncio.sleep(.2)
    check("앱: 화면에 알린 다음 곡 순서대로 나오고 끝남", [p[0] for p in played[n:]] == want and not core.player.playing, (want, played[n:]))
    await core.toggle(); await until(lambda: core.player.position_ms > 100, 3)
    check("앱: 다 들은 뒤 다시 누르면 처음부터", played[-1][1] == 0 and core.player.playing and not core.player.error, core.player.error)
    check("반복과 섞기를 기억함", Settings().get("shuffle") is True and Settings().get("repeat") == "off")
    check("이상한 반복 값은 거절", not core.set_mode(repeat="x")["ok"] and core.order.repeat == "off")
    # 0.05초짜리 파일을 반복해도 쉬지 않고 돌지 않음
    f = os.path.join(H, "tiny.wav"); subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=0.05", f], check=True)
    core.player.stop(); core.set_mode(shuffle=False, repeat="one"); await core.add_files([f], play=True); n = len(played); await asyncio.sleep(2.5)
    check("아주 짧은 곡 반복은 쉬어 가며", 1 <= len(played) - n <= 3, len(played) - n)
    core.player.quit()

rules(); asyncio.run(app()); print("모두 통과")
