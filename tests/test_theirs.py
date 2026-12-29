"""같이 듣는 방에서 만든 사람의 대기열 보기: 무엇을 알리고 무엇을 안 알리는지, 크기와 빠르기의 한도, 받는 쪽이 옛 칼리와 옛 앱에서도 그대로인지. 스피커와 칼리는 없음. (인터넷 필요 없음)
python tests/test_theirs.py"""
import asyncio, json, os, random, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import party
from karly_app.core import Core
from karly_app.media import Track
U = lambda i: f"https://www.youtube.com/watch?v=v{i:010d}"
T = lambda i, **k: Track(title=f"곡{i}", artist="가수", kind="web", page_url=U(i), duration_ms=100_000 + i, **k)
F = lambda i, **k: Track(title=f"비밀 녹음 {i}", kind="file", src=f"/home/me/비밀 {i}.flac", duration_ms=5_000, **k)


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


async def main():
    core = Core(asyncio.get_running_loop()); p, sent, said, up = core.party, [], [], [True]; core.settings.update({"presence": False, "lyrics": False})
    async def send(d): up[0] and sent.append(d); return up[0]
    core.gate.send = send; emit = core.emit
    def hear(kind, data=None, *a): said.append(kind); return emit(kind, data, *a)
    core.emit = hear; names = lambda d: [s.get("title") or s["own"] for s in d["songs"]]; lists = lambda: [d for d in sent if d["type"] == "party_list"]

    # ---- 만든 사람: 알리는 것
    core.features = ["party", "party_list"]; p.role, p.id = "host", "P"
    core.queue, core.index = [T(9), T(0), T(1, by="윤슬", by_id="22"), F(1), F(2), T(2), F(3), Track(title="다른 사이트", kind="web", page_url="https://x.bandcamp.com/track/1?secret=1", thumb="https://f4.bcbits.com/a.jpg"), Track(title="사클", kind="web", page_url="https://soundcloud.com/a/b", thumb="https://i1.sndcdn.com/a.jpg")], 1
    d = p._my_list(); check("앞으로 나올 곡만, 이어진 내 PC 파일은 모아서", names(d) == ["곡1", 2, "곡2", 1, "다른 사이트", "사클"] and d["more"] == 0 and d["songs"][1] == {"own": 2, "duration_ms": 10_000}, d)
    raw = json.dumps(d, ensure_ascii=False); check("파일 이름과 자리, 받는 쪽이 못 여는 주소는 안 나감", not any(x in raw for x in ("비밀", "/home", "bandcamp", "bcbits", "secret", "윤슬")), raw)
    check("신청한 사람은 번호만, 커버 주소는 유튜브가 아닐 때만", d["songs"][0]["by"] == "22" and "thumb" not in d["songs"][0] and d["songs"][5]["thumb"].endswith("a.jpg"), d["songs"])
    core.settings.update({"repeat": "all"}); d = p._my_list(); check("전체 반복: 한 바퀴를 한 번씩, 지금 곡은 빼고", names(d)[-1] == "곡9" and "곡0" not in names(d) and d["repeat"] == "all", d)
    core.settings.update({"shuffle": True}); d = p._my_list(); check("섞어서 전체 반복: 같은 곡이 두 번 안 나옴", len(set(names(d)) & {f"곡{i}" for i in (1, 2, 9)}) == 3 and sum(n if isinstance(n, int) else 1 for n in names(d)) == 8, d)
    core.settings.update({"repeat": "one", "shuffle": False}); d = p._my_list(); check("한 곡 반복: 넘기면 나올 곡", d["repeat"] == "one" and names(d)[0] == "곡1"); core.settings.update({"repeat": "off"})
    core.queue, core.index = [T(0)] + [Track(title="긴 제목 " * 60, artist="이름 " * 60, kind="web", page_url=U(i), duration_ms=1) for i in range(1, 400)], 0
    d = p._my_list(); size = len(json.dumps({"type": "party_list", "party_id": "P" * 40, **d})); check("아무리 길어도 40KB 아래, 나머지는 몇 곡인지", size < 40_000 and len(d["songs"]) + d["more"] == 399 and d["songs"], (size, len(d["songs"]), d["more"]))
    core.queue = [T(i) for i in range(250)]; d = p._my_list(); check("보통 제목이면 백 곡까지", len(d["songs"]) == 100 and d["more"] == 149, (len(d["songs"]), d["more"]))
    core.queue = [T(0)] + [F(i) for i in range(300)]; d = p._my_list(); check("내 PC 파일 삼백 곡도 한 줄", d == {"songs": [{"own": 300, "duration_ms": 1_500_000}], "more": 0, "repeat": "off"}, d); core.queue[5].duration_ms = 0; check("길이를 모르는 파일이 있으면 합도 모름", p._my_list()["songs"][0]["duration_ms"] == 0)

    # ---- 만든 사람: 언제 알리는지
    core.queue, core.index = [T(i) for i in range(4)], 0; sent.clear(); core._queue_changed(); check("바뀌면 표시", p._list_new); await p._tell_list(); check("알림", names(lists()[0]) == ["곡1", "곡2", "곡3"] and not p._list_new); core._queue_changed(); await p._tell_list(); check("그대로면 다시 안 보냄", len(lists()) == 1)
    core.preparing = "곡1"; core.index = 1; core._queue_changed(); await p._tell_list(); check("다음 곡을 여는 동안에는 기다림", len(lists()) == 1 and p._list_new); core.preparing = ""; await p._tell_list(); check("열리면 알림", names(lists()[-1]) == ["곡2", "곡3"])
    up[0] = False; core.queue.append(T(7)); core._queue_changed(); await p._tell_list(); check("못 보냈으면 다시", p._list_new); up[0] = True; await p._tell_list(); check("이어지면 마지막 모습", names(lists()[-1]) == ["곡2", "곡3", "곡7"]); n = len(lists()); p._back(); await p._tell_list(); check("끊겼다 오면 한 번 더 알림", len(lists()) == n + 1)
    core.features = ["party"]; core.queue.append(T(8)); core._queue_changed(); await p._tell_list(); check("옛 칼리에는 안 보냄", len(lists()) == n + 1); core.features = ["party", "party_list"]

    # ---- 받는 사람
    p.role = None; msg = lambda t, **d: p.on_msg({"type": t, "party_id": "P", **d}); song = lambda i: {"title": f"곡{i}", "artist": "가수", "url": U(i), "duration_ms": 100_000 + i, "thumb": ""}
    core.me = {"user_id": "7", "name": "나"}; msg("party_list", songs=[song(1)]); check("듣고 있지 않으면 무시", p.theirs is None); msg("party_in", host={"user_id": "2", "name": "하늘"}); p._open = lambda gen, t: asyncio.sleep(0); p._get_ready = lambda t: asyncio.sleep(0, True); msg("party_list", songs=[song(1)]); check("곡보다 먼저 오면 무시", p.theirs is None)
    msg("party_song", gen=1, song=song(0), start_ms=0, speed=1, skips=[]); check("옛 만든 사람: 목록을 모름", p.public()["list"] is None); msg("party_next", song=song(1)); check("다음 곡 하나는 전처럼", p.public()["next"]["title"] == "곡1")
    msg("party_list", songs=[{**song(1), "who": {"user_id": "7", "name": "나"}}, {**song(2), "who": {"user_id": "3", "name": "민들레"}}, {"own": 2, "duration_ms": 9}, {**song(3), "url": "https://evil.example/x"}, "x", None], more=4, repeat="all"); l = p.public()["list"]
    check("목록", [s.get("title") for s in l["songs"]] == ["곡1", "곡2", None, "곡3"] and [s.get("mine") for s in l["songs"]] == [True, False, None, False] and l["songs"][1]["by"] == "민들레" and l["more"] == 4 and l["repeat"] == "all", l); check("모르는 주소는 버림", l["songs"][3]["page_url"] == "" and l["songs"][0]["page_url"] == U(1))
    said.clear(); msg("party_list", songs=[{**song(1), "who": {"user_id": "7", "name": "나"}}, {**song(2), "who": {"user_id": "3", "name": "민들레"}}, {"own": 2, "duration_ms": 9}, {**song(3), "url": "https://evil.example/x"}], more=4, repeat="all"); check("같은 목록이면 화면을 안 건드림", "party" not in said, said)
    top = lambda: [s.get("title") or s["own"] for s in p.theirs["songs"]]; msg("party_song", gen=2, song=song(1), start_ms=0, speed=1, skips=[]); check("나온 곡은 새 목록이 오기 전에 바로 지움", top() == ["곡2", 2, "곡3"], top()); msg("party_song", gen=3, song=song(5), start_ms=0, speed=1, skips=[]); check("목록 맨 위가 아닌 곡이면 그대로", top() == ["곡2", 2, "곡3"]); msg("party_song", gen=4, song=song(2), start_ms=0, speed=1, skips=[])
    for g, want in ((5, [1, "곡3"]), (6, ["곡3"])): msg("party_song", gen=g, song={"title": "그 PC의 곡", "duration_ms": 4}, start_ms=0, speed=1, skips=[]); check(f"그 PC의 곡이 나오면 하나씩 줄어듦 {want}", top() == want, top())
    for _ in range(300): msg("party_list", songs=[random.choice(({"own": random.choice((-1, 0, 2))}, song(1), {}, {"title": None}, {"duration_ms": None, "who": None})) for _ in range(random.randint(0, 130))], more=random.choice((0, None, 5)), repeat=random.choice((None, "one", 3)))
    check("이상한 목록이 와도 그대로 돎", p.guest and len(p.theirs["songs"]) <= 100); json.dumps(p.public())
    p._finish("host_left"); check("나가면 사라짐", p.theirs is None and p.public()["list"] is None)
    for t in list(p._tasks): t.cancel()
    print("모두 통과"); os._exit(0)


asyncio.run(main())
