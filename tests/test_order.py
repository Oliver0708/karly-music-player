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


def shown(o): return [o.queue[i].title for i in o.upcoming()]


def test_reorder():
    """끌어서 놓은 자리에 그대로 보이고, 지금 곡과 곡의 수는 그대로. 모든 반복, 섞기, 자리에서."""
    R = random.Random(3); random.seed(3); done = 0
    for _ in range(6000):
        n = R.randint(1, 8); o = order(n, R.choice(("off", "all", "one")), R.randrange(n))
        if R.random() < .5: o.set_shuffle(True)
        if R.random() < .1: o.index = -1
        for _ in range(R.randint(1, 4)):
            if R.random() < .3 and o.after(False) is not None: o.go(o.after(False))
            up = o.upcoming()
            if not up: break
            a, b, cur, was, key = R.randrange(len(up)), R.randrange(len(up)), o.current, shown(o), o.key()
            ids, rest = sorted(names(o)), len(o.queue) - o.index - 1; t = o.queue[up[a]]
            got = o.reorder(a, b); now = shown(o)
            assert o.current is cur and sorted(names(o)) == ids
            if t is cur or (cur is None and o.shuffle and o.repeat != "off" and a < rest <= b): assert got is None and now == was and o.key() == key; continue
            assert got is t; want = was[:a] + was[a + 1:]; want.insert(b, t.title)
            if not (o.shuffle and o.repeat != "off"):
                if want[-1] != was[-1] and cur is not None and was[-1] == cur.title: want = [x for x in want if x != cur.title] + [cur.title]      # 한 바퀴의 끝은 늘 지금 곡
                assert now == want, (was, a, b, now, want)
            else:                                           # 다음 바퀴까지 이어진 목록: 같은 곡이 두 번 있으면 옮긴 것 말고 하나가 합쳐질 수 있음
                left = len(o.queue) - o.index - 1
                if a < rest and b < rest: assert now[:left] == want[:left]
                elif a < rest: assert left == rest - 1 and now[left:] == [x for k, x in enumerate(want[left:]) if x != t.title or k == b - left] and t.title not in now[:left]
                elif b >= rest: assert now == want
                else: assert now[:left] == [x for k, x in enumerate(want[:rest + 1]) if x != t.title or k == b]
            assert o.key() == o.key(); done += 1
    o = order(4); assert o.reorder(3, 0) is None and o.reorder(0, 3) is None and o.reorder(-1, 0) is None and names(o) == list("0123")
    k = o.key(); o.reorder(0, 2); assert o.key() != k and names(o) == list("0231")
    k = o.key(); o.go(1); assert o.key() != k
    check("대기열 순서 바꾸기: 놓은 자리에 그대로", done > 5000, done)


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


def test_many():
    """여러 곡을 한 번에: 다음에 듣기는 준 차례대로, 빼고 되돌리면 앞으로 나올 차례가 그대로. 지금 곡은 늘 그대로."""
    R = random.Random(5); random.seed(5)
    for _ in range(3000):
        n = R.randint(1, 9); o = order(n, R.choice(("off", "all", "one")), R.randrange(n))
        if R.random() < .4: o.set_shuffle(True)
        if R.random() < .1: o.index = -1
        cur, ids = o.current, sorted(names(o)); pick = [t.id for t in R.sample(o.queue, R.randint(0, n))] + ["없는 곡"]
        want = [t.title for i in pick for t in o.queue if t.id == i and t is not cur]
        if R.random() < .5:
            assert o.next_many(pick) == len(want) and shown(o)[:len(want)] == want
        else:
            was, ahead, up, plain = list(o.queue), o.queue[o.index + 1:], shown(o), o.shuffle and o.repeat != "off"
            gone = [t for t in was if t.id in pick and t is not cur]; o.drop(lambda t: t.id in pick); assert not any(t in o.queue for t in gone)
            moved = R.random() < .4 and o.index + 1 < len(o.queue)
            if moved: o.go(o.index + 1); cur = o.current
            assert o.put_back(was, gone, ahead) == len(gone)
            if not moved and not plain and cur is not None: assert shown(o) == up, (shown(o), up)
            if moved: left = [o.queue[i] for i in range(o.index + 1, len(o.queue))]; assert all(t in left for t in gone if t in ahead), "되돌린 곡은 아직 나올 곡으로"
            assert o.put_back(was, gone, ahead) == 0
        assert o.current is cur and sorted(names(o)) == ids
    print("통과 여러 곡을 한 번에 옮기고 빼고 되돌리기 3000번")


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
    # 순서 바꾸기: 화면이 본 차례와 다르면 아무것도 안 옮김, 연관 곡은 사람이 고른 곡이 됨, 나오던 곡은 안 끊김
    core.player.stop(); core.queue = [Track(title=f"곡{i}", src=files[0], auto=i > 2) for i in range(5)]; core.index = 0; core.set_mode(shuffle=False); n = len(ev); k = core.order.key()
    r = core.reorder(3, 0, k); await asyncio.sleep(.1); q = [m for m in ev[n:] if m["kind"] == "queue"][-1]["data"]
    check("순서 바꾸기: 화면에 알림", r["ok"] and [t["title"] for t in q["queue"]] == ["곡0", "곡4", "곡1", "곡2", "곡3"] and q["order"] == core.order.key() != k, q)
    check("옮긴 연관 곡은 내가 고른 곡", not core.queue[1].auto and core.queue[4].auto)
    was = list(core.queue); r = core.reorder(0, 3, k); check("그사이 바뀐 차례면 안 옮김", not r["ok"] and r["changed"] and core.queue == was, r)
    core.order.go(1); r = core.reorder(0, 2, q["order"]); check("곡이 넘어간 뒤 놓아도 안 옮김", not r["ok"] and core.queue == was)
    check("없는 자리는 거절", not core.reorder(0, 9, core.order.key())["ok"] and not core.reorder(-1, 0, core.order.key())["ok"] and core.queue == was)
    # 틀던 중에 다음 곡을 바꾸면 미리 준비한 곡 대신 놓은 곡이 나옴. 겹치기를 켜도
    for fade in (0, 1):
        core.player.stop(); await core.save_settings({"fade_s": fade}); core.queue = [probe_file(f) for f in files]; core.index = -1; core.order._history = []; n = len(played)
        seen = []; look = lambda: (core.current and core.current.title not in seen and seen.append(core.current.title), len(seen) == 3)[1]
        await core.play_index(0); await asyncio.sleep(.15); core.reorder(1, 0, core.order.key()); await until(look, 8)      # 겹칠 때는 플레이어가 스스로 넘어가서 지금 곡으로 봄
        check(f"앱: 바꾼 차례대로 나옴(겹치기 {fade}초)", seen == ["0", "2", "1"], (seen, played[n:]))
    core.player.stop(); await core.save_settings({"fade_s": 0})
    # 남의 곡을 같이 듣는 동안의 대기열은 내 것: 고쳐도 되고, 듣던 소리는 그대로
    core.queue = [Track(title=f"곡{i}", src=files[0]) for i in range(4)]; core.index = 0; core.party.role = "guest"; n = len(played); r = core.reorder(2, 0, core.order.key())
    check("같이 듣는 중에 내 대기열 고치기", core.party.guest and r["ok"] and [t.title for t in core.queue] == ["곡0", "곡3", "곡1", "곡2"] and len(played) == n); core.party.role = None
    core.queue = [Track(title=f"곡{i}", src=files[0]) for i in range(6)]; core.index = 1; ids = [t.id for t in core.queue]
    r = core.queue_many("next", [ids[5], ids[1], ids[3]]); check("고른 곡을 다음으로(지금 곡은 빼고)", r["n"] == 2 and [t.title for t in core.queue] == ["곡0", "곡1", "곡5", "곡3", "곡2", "곡4"])
    r = core.queue_many("remove", [ids[5], ids[2], ids[1]]); check("고른 곡 빼기", r["n"] == 2 and [t.title for t in core.queue] == ["곡0", "곡1", "곡3", "곡4"]); r = core.queue_many("undo", []); check("되돌리기", r["n"] == 2 and [t.title for t in core.queue] == ["곡0", "곡1", "곡5", "곡3", "곡2", "곡4"]); check("되돌리기는 한 번", not core.queue_many("undo", [])["ok"] and not core.queue_many("이상한 말", ids)["ok"])
    # 0.05초짜리 파일을 반복해도 쉬지 않고 돌지 않음
    f = os.path.join(H, "tiny.wav"); subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=0.05", f], check=True)
    core.player.stop(); core.set_mode(shuffle=False, repeat="one"); await core.add_files([f], play=True); n = len(played); await asyncio.sleep(2.5)
    check("아주 짧은 곡 반복은 쉬어 가며", 1 <= len(played) - n <= 3, len(played) - n)
    core.player.quit()

rules(); test_reorder(); test_many(); asyncio.run(app()); print("모두 통과")
