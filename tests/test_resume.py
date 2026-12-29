"""껐다 켜도 대기열과 듣던 자리가 그대로인지: 보통으로 껐을 때, 갑자기 꺼졌을 때, 새 버전으로 바꿨을 때, 칼리에게 넘기고 껐을 때. (인터넷과 스피커 필요 없음)"""
import asyncio, json, os, random, shutil, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path
from types import SimpleNamespace as NS
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.modules["sounddevice"] = None                       # 진짜 스피커는 안 씀: 소리 없이 시간만 흐르게
if "KARLY_HOME" not in os.environ or sys.argv[1:2] != ["child"]:
    os.environ["KARLY_HOME"] = tempfile.mkdtemp()
H = os.environ["KARLY_HOME"]; os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import cleanup, core as kcore, media, paths, player as kplayer, resume
from karly_app.core import Core
from karly_app.media import Track
from karly_app.playorder import PlayOrder

DATA = paths.data_dir(); BOOK, MARK = DATA / "queue.json", DATA / "place.json"
ears = []                                               # 정말 소리를 내려 한 것: (곡, 자리)
opened = []                                             # 주소를 새로 찾은 링크 곡


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok, d


def get_ready(t, say=None):
    with t.__dict__.setdefault("_finding", threading.Lock()):
        if t.kind == "web" and not media.is_fresh(t):
            opened.append(t.title); time.sleep(.05)
            if "지워진" in t.title: raise media.AudioError("Video unavailable", tried=True)
            t.src, t.found_at, t.checked_at, t.fmt = SOUND, time.time(), time.time() + 1, "OPUS · 128kbps"
    return t


media.get_ready = get_ready; kplayer.ffmpeg_input_args = lambda t, s=0.0: ["-ss", f"{s:.3f}", "-i", t.src]; kcore.sponsor.lookup = lambda v, d=0, timeout=3: []
SOUND = os.path.join(H, "s.wav"); subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=8000:cl=mono:d=200", SOUND], check=True)
WEB = lambda i, **k: Track(title=f"링크{i}", artist="가수", duration_ms=200_000, kind="web", page_url=f"https://www.youtube.com/watch?v=t{i:010d}", **k)
def FILE(i):
    f = os.path.join(H, f"파일{i}.wav"); os.path.exists(f) or shutil.copy(SOUND, f); return Track(title=f"파일{i}", duration_ms=200_000, src=f, fmt="WAV · 16bit / 8kHz", sample_rate=8000)
async def until(f, s=6):
    end = time.monotonic() + s
    while not f():
        assert time.monotonic() < end, "기다려도 안 됨"; await asyncio.sleep(.02)


async def on(quiet=False, **s):
    """앱을 켬: core.start를 그대로 부르고, 칼리와 새 버전 확인만 없음."""
    c = Core(asyncio.get_running_loop(), presence=NS(configure=lambda *a: None, status="off", show=lambda *a: c.shown.append(a), clear=lambda: None, shutdown=lambda: None)); c.shown = []
    async def none(*a, **k): return False
    c.settings.update({"lyrics": False, "skip_sponsors": False, "fade_s": 0, "learn": False, **s})
    c.gate.start = c.updater.start = lambda: None; c.gate.stop = c.updater.stop = c.gate.send = c._load_covers = none; c.access.state = "ok"; c.resume.quiet = quiet
    play = c.player.play; c.player.play = lambda t, ms=0, **k: (ears.append((t.title, ms)), play(t, ms, **k))[1]
    ears.clear(); opened.clear(); await c.start(); return c
async def off(c, swapping=False):
    if swapping: c.update["state"] = "swapping"
    await c.shutdown()
names = lambda c: [t.title for t in c.queue]
def fresh():
    for f in (BOOK, MARK, DATA / "plays.json", DATA / "settings.json", DATA / "recent.json"): f.unlink(missing_ok=True)


def order():
    """차례: 섞기, 전체 반복의 다음 바퀴, 원래 순서, 들은 곡까지 그대로 돌아오고, 그 뒤에 하는 일도 똑같음."""
    R = random.Random(5); Mem = type("Mem", (dict,), {"update": lambda s, ch: dict.update(s, ch)})
    for n in range(4000):
        o = PlayOrder(Mem(repeat=R.choice(("off", "all", "one")), shuffle=False)); o.add([Track(title=str(i), auto=R.random() < .2) for i in range(R.randint(0, 9))])
        for _ in range(R.randint(0, 8)):
            k = R.random()
            if k < .3: o.set_shuffle(not o.shuffle)
            elif k < .6 and o.after(False) is not None: o.go(o.after(False))
            elif k < .7 and o.queue: o.go(R.randrange(len(o.queue)))
            elif k < .8 and o.queue: o.remove(R.randrange(len(o.queue)))
            elif k < .9: o.add([Track(title="x")])
            else: o.upcoming() and o.reorder(R.randrange(len(o.upcoming())), 0)
        up = o.upcoming(); d = json.loads(json.dumps({"songs": [resume.row_of(Track(**{**t.__dict__, "src": os.path.abspath("/x")})) for t in o.queue], **o.keep()}))
        b = PlayOrder(Mem(o.settings)); b.bring([resume.track_from(r) for r in d["songs"]], d); ids = lambda q: [t.id for t in q]
        assert ids(b.queue) == ids(o.queue) and b.index == o.index and b.key() == o.key() and b.upcoming() == up, n
        if o.current: b.heard(b.current)
        x, y = o.before(), b.before(); assert o._slid or x == y, (n, x, y)
        o.set_shuffle(False); b.set_shuffle(False); assert ids(o.queue) == ids(b.queue) and o.index == b.index, n
        # 못 읽는 줄과 이상한 번호가 섞여도 자리가 어긋나거나 멈추지 않음
        bad = [None if R.random() < .3 else resume.track_from(r) for r in d["songs"]]; cur = bad[d["index"]] if d["index"] >= 0 else None
        for k in ("plain", "again", "heard"): d[k] = R.choice((d[k], d[k] + [99, -1, "a", None, 0, 0], None, "x", {}))
        b = PlayOrder(Mem(repeat="all", shuffle=R.random() < .5)); b.bring(bad, d); assert (b.current is cur if cur else True) and -1 <= b.index < max(1, len(b.queue)); b.upcoming(); b.key()
    print("통과 차례가 그대로 돌아옴 4000번")


async def plain():
    """보통으로 끄고 켬."""
    c = await on(); await c._add([WEB(0), FILE(1), WEB(2, auto=True, home="pc|abc"), FILE(3), WEB(4, by="친구")], False)
    await until(lambda: c.player.playing); await c.play_index(1); await c.seek(83_000); c.set_speed(1.5); await asyncio.sleep(1.3)
    c.queue[2].cover = "없는그림.jpg"; ids = [t.id for t in c.queue]; pos = c.player.position_ms; await off(c)
    raw = BOOK.read_text(); check("음원 주소와 친구 이름은 안 적음", "친구" not in json.dumps(json.loads(raw), ensure_ascii=False) and json.loads(raw)["songs"][0].get("path") is None and "headers" not in raw)
    c = await on(); p = c.player
    check("대기열이 그대로", names(c) == ["링크0", "파일1", "링크2", "파일3", "링크4"] and [t.id for t in c.queue] == ids and c.index == 1, names(c))
    check("듣던 자리가 그대로", 0 <= p.position_ms - pos < 2500 and p.track is c.current, (pos, p.position_ms))
    check("연관 재생이 넣은 곡, 정보, 분위기도", c.queue[2].auto and not c.queue[0].auto and c.queue[1].fmt.startswith("WAV") and c.queue[2].home == "pc|abc" and c.queue[2].cover == "" and c.queue[1].sample_rate == 8000)
    check("배속은 전처럼 보통으로", p.speed == 1.0); today = c.days.today_ms(); await asyncio.sleep(2.2)
    check("누르기 전에는 조용함", not ears and not opened and not p.playing and not c.shown and c.showing._hearing() is None and c.days.today_ms() == today, (ears, opened, c.shown, c.days.today_ms(), today))
    s = c.snapshot(); check("화면에 갈 것", s["index"] == 1 and s["player"]["position_ms"] == p.position_ms and not s["player"]["playing"] and s["next"] == [2, 3, 4])
    was = p.position_ms; await c.seek(120_000); check("안 튼 채로 재생바를 옮기면 자리만", p.position_ms == 120_000 and not ears and not p.playing); await c.prev(); check("처음으로도", p.position_ms == 0 and not ears and c.index == 1)
    await c.seek(was); await c.toggle(); check("재생을 누르면 그 자리부터", ears == [("파일1", was)] and p.playing, ears)
    await c.next(); await until(lambda: ears[-1][0] == "링크2"); check("링크 곡은 주소를 새로 찾음", opened == ["링크2"]); await c.prev(); check("이전 곡", ears[-1][0] == "파일1"); await off(c)
    # 다시 두 번: 안 틀고 껐다 켜도 그대로
    c = await on(); await c.seek(50_000); await off(c); c = await on(); await off(c); c = await on(); check("안 틀고 여러 번 껐다 켜도 그대로", c.player.position_ms == 50_000 and c.index == 1 and len(c.queue) == 5)
    c.clear_queue(); await c.remove(0); await off(c); c = await on(); check("비우고 끄면 빈 대기열", not c.queue and c.current is None and c.player.track is None)
    await c._add([FILE(1)], False); check("빈 대기열에 넣으면 전처럼 바로 나옴", ears == [("파일1", 0)]); await off(c)
    # 끝까지 다 들은 뒤, 끝에 거의 닿은 자리
    MARK.write_text(json.dumps({"id": c.queue[0].id, "pos": 199_500})); c = await on(); check("다 들은 곡은 처음부터", c.player.position_ms == 0 and c.index == 0); await off(c)
    # 섞기와 이전 곡
    c = await on(); await c._add([FILE(i) for i in range(2, 9)], False); c.set_mode(shuffle=True, repeat="all"); await c.play_index(3); await c.next(); await c.next(); seen = names(c), c.index, c.order.upcoming(), names(c)[c.order.before()]; await off(c)
    c = await on(); c.settings.update({"shuffle": True, "repeat": "all"}); check("섞은 순서, 다음 바퀴, 이전 곡", (names(c), c.index, c.order.upcoming(), names(c)[c.order.before()]) == seen); c.set_mode(shuffle=False); check("섞기를 끄면 원래 순서", names(c) == [f"파일{i}" for i in range(1, 9)], names(c)); await off(c); fresh()


async def counts():
    """이어 들은 곡은 한 번으로 셈. 되살리기만 한 곡은 안 셈."""
    kcore.related.find = lambda *a: found.append(1) or []; found = []; c = await on(learn=True); await c._add([WEB(7), WEB(8)], False); await until(lambda: ears)
    n = lambda c: {r["title"]: r["n"] for r in c.plays.rows.values()}.get("링크7", 0); c.plays.hear(c.current, 31_000); await c.seek(40_000); await asyncio.sleep(1.2); check("한 번 셈", n(c) == 1); await off(c)
    c = await on(learn=True, related=True); await asyncio.sleep(1.2); check("되살린 것은 안 셈", n(c) == 1 and c.recent.rows[-1]["title"] == "링크7" and len(c.recent.rows) == 1)
    learned = []; c._learn = lambda *a: learned.append(a); await c.toggle(); await until(lambda: ears); c.plays.hear(c.current, 60_000); check("이어 들어도 또 안 셈", n(c) == 1)
    c.resume.still = None; await c.next(); check("켜자마자 넘겨도 싫어한다고 안 배움", not learned); await off(c); fresh()
    kcore.RELATED_DELAY_S = kcore.RELATED_GAP_S = .02; c = await on(); await c._add([WEB(7)], False); await until(lambda: ears); await off(c)
    asks = []; c = await on(related=True); real = c._fill_related; c._fill_related = lambda d=0: asks.append(1) or real(d); c._queue_changed(); await asyncio.sleep(1.3); check("틀기 전에는 비슷한 곡도 안 찾음", not asks and not found)
    await c.toggle(); await until(lambda: asks); check("틀면 찾음", True); await off(c); fresh()


async def gone():
    """그사이 없어진 파일, 지워진 영상."""
    c = await on(); await c._add([FILE(1), FILE(11), WEB(3), FILE(4)], False); c.queue[2].title = "지워진 영상"; await c.play_index(1); await off(c); os.remove(c.queue[1].src)
    c = await on(); said = []; emit = c.emit; c.emit = lambda k, d=None: (said.append((k, d)), emit(k, d))[1]; check("없는 파일도 목록에는 남음(뺀 디스크를 다시 꽂으면 되게)", len(c.queue) == 4 and c.index == 1)
    await c.toggle(); await until(lambda: len(ears) > 1); check("없는 곡은 까닭을 말하고 다음 곡으로", [e[0] for e in ears] == ["파일11", "파일4"] and c.player.playing and any(k == "toast" and "옮겨졌어요" in d["text"] for k, d in said), (ears, said)); await off(c)
    c = await on(); c.queue[:] = [FILE(1)] + [Track(title=f"없음{i}", src=os.path.join(H, f"없음{i}.wav")) for i in range(5)]; c.index = 1; await c.toggle(); await asyncio.sleep(1.5); check("다 없으면 셋만 해 보고 멈춤", len(ears) == 3 and not c.player.playing and c.player.error == media.WHY_TEXT["lost"]); await off(c); fresh()


async def swapped():
    """새 버전으로 바꾸느라 닫힘."""
    async def one(before=None, change=None, quiet=False, song=FILE, swapping=True, wait=1.4):
        fresh(); c = await on(); await c._add([song(1), FILE(2)], False); await until(lambda: c.player.playing); await c.seek(60_000); c.set_speed(1.25)
        if before: await before(c)
        await off(c, swapping)
        if change: MARK.write_text(json.dumps({**json.loads(MARK.read_text()), **change}))
        c = await on(quiet); kept = MARK.read_text(); c.first_mark = kept; await asyncio.sleep(wait); return c
    c = await one(); check("듣던 곡을 그 자리부터 스스로 이어서 틂", len(ears) == 1 and ears[0][0] == "파일1" and 60_000 <= ears[0][1] < 62_000 and c.player.playing and c.player.speed == 1.25, ears); check("이어서 틀 표시는 한 번만", '"go"' not in c.first_mark); await off(c); c = await on(); await asyncio.sleep(1.2); check("그 뒤 보통으로 켜면 조용함", not ears); await off(c)
    c = await one(song=WEB, wait=1.6); check("링크 곡도(주소는 새로)", opened == ["링크1"] and ears and ears[0][1] >= 60_000, (opened, ears)); await off(c)
    async def pause(c): await c.toggle()
    c = await one(pause); check("멈춰 두었으면 멈춘 채로", not ears and c.player.position_ms >= 60_000); await off(c)
    c = await one(swapping=False); check("그냥 껐으면 조용함", not ears); await off(c)
    c = await one(quiet=True); check("디스코드와 같이 켜졌으면 조용함", not ears); await off(c)
    c = await one(change={"go": int(time.time()) - 3600}); check("한참 뒤에 켜졌으면 조용함", not ears); await off(c)
    async def share(c): c.together = {"guild_id": "5", "run": NS(track=c.current, played_ms=70_000, phase="karly", now_ms=0, now_moving=False, bitrate_k=0, queue_pos=0, reason="", cut_off=False, over=True)}
    c = await one(share); check("통화방에 보내던 중이었으면 조용함(칼리가 이어서 틂)", not ears and c.player.position_ms == 70_000, (ears, c.player.position_ms)); await off(c)
    # 잠겨 있으면 풀릴 때까지 기다렸다가. 그사이 사람이 눌렀다 멈추면 스스로 안 틂
    c = await one(wait=0); c.access.state = "checking"; await asyncio.sleep(1.4); check("확인되기 전에는 안 나옴", not ears); c.access.state = "ok"; await until(lambda: ears); check("확인되면 나옴", True); await off(c)
    c = await one(wait=0); await c.toggle(); await c.toggle(); n = len(ears); await asyncio.sleep(1.4); check("그사이 사람이 멈췄으면 그대로", len(ears) == n and c.player.paused); await off(c); fresh()


async def karly():
    """칼리에게 넘기고 껐다 켬: 이미 나온 곡을 또 안 듣게, 이어받을 때 대기열이 두 벌이 안 되게."""
    c = await on(); await c._add([WEB(i) for i in range(5)], False); await until(lambda: ears); await c.seek(30_000); ids = [t.id for t in c.queue]; await off(c)
    row = lambda i: {"title": f"링크{i}", "artist": "가수", "ms": 200_000, "url": f"https://www.youtube.com/watch?v=t{i:010d}", "n": ids[i], "thumb": ""}
    say = lambda now, *rest: c._on_gate_msg({"type": "share_rest", "items": [{"guild_id": "5", "now": now and row(now), "files": 0, "started": True, "songs": [row(i) for i in rest]}]})
    c = await on(); say(2, 3, 4); check("자리가 칼리가 트는 곡으로", c.index == 2 and c.player.position_ms == 0 and not ears); say(3, 4); check("칼리가 넘어가면 따라감", c.index == 3 and names(c)[c.order.before()] == "링크2")
    say(None, 4); check("남의 곡이 나오는 중이면 내 다음 곡", c.index == 4); shared = []; c.vault.get = lambda: "t"
    async def go(ms=0, follows=False): shared.append((c.current.title, len(c.queue))); c.resume.sounded(c.current)
    c._share_current = go; r = await c.rest_take(); check("이어받으면 그 곡부터, 곡이 두 벌이 안 됨", r["ok"] and shared == [("링크4", 5)], (r, shared)); c.together = None; await off(c)
    c = await on(); await c.play_index(0); await until(lambda: ears); say(2, 3); check("이미 튼 뒤에는 안 건드림", c.index == 0 and c.player.playing); await off(c)
    c = await on(); c._on_gate_msg({"type": "share_rest", "items": [{"guild_id": "5", "now": {"n": "모름"}, "songs": "x"}, 3]}); c._on_gate_msg({"type": "share_rest", "items": []}); check("모르는 곡이면 그대로", c.index == 0); await off(c); fresh()


async def mash():
    """켜자마자 버튼을 마구 누름."""
    R = random.Random(9)
    for n in range(12):
        fresh(); c = await on(related=False, repeat=R.choice(("off", "all"))); await c._add([WEB(1), FILE(2), WEB(3), FILE(4)], False); await until(lambda: ears); await c.seek(45_000); await off(c, n % 3 == 0)
        c = await on(); size = len(c.queue); jobs = []; err = []; c.loop.set_exception_handler(lambda l, x: err.append(x))
        for _ in range(60):
            f = R.choice((c.toggle, c.toggle, c.toggle, c.next, c.prev, lambda: c.seek(R.randrange(190_000)), lambda: c.play_index(R.randrange(4)), lambda: asyncio.sleep(0, c.set_mode(shuffle=R.random() < .5)), lambda: asyncio.sleep(0, c.play_next(R.randrange(4)))))
            jobs.append(asyncio.ensure_future(f())); await asyncio.sleep(R.choice((0, 0, .01, .05)))
        res = await asyncio.gather(*jobs, return_exceptions=True); bad = [r for r in res if isinstance(r, Exception)]; await asyncio.sleep(.3)
        assert not bad and not err and len(c.queue) == size and c.current and not c.player.error, (n, bad, err, c.player.error)
        if not c.player.playing: await c.toggle()
        await until(lambda: c.player.playing and c.player.track is c.current); await off(c)
    check("켜자마자 마구 눌러도 멈추지 않음(12번)", True)
    c = await on(); await c.play_index(0); await off(c); c = await on(); was = [t.title for t in c.queue]; await asyncio.gather(*(c.toggle() for _ in range(2))); c.player.stop(); await off(c)
    # 여는 중에 재생바를 옮김
    fresh(); c = await on(); await c._add([WEB(1)], False); await until(lambda: ears); await c.seek(20_000); await off(c); c = await on(); a = asyncio.ensure_future(c.toggle()); await asyncio.sleep(.02); await c.seek(90_000); await a; await until(lambda: ears); check("여는 중에 재생바를 옮기면 그 자리부터", ears == [("링크1", 90_000)] and opened == ["링크1"], (ears, opened)); await off(c); fresh()


async def broken():
    """깨진 파일, 꽉 찬 디스크."""
    DATA.mkdir(parents=True, exist_ok=True); song = {"id": "a" * 12, "title": "ㄱ", "path": SOUND}
    many = ["", "{", "[]", "null", "3", "\x00\x00", "[" * 100_000, '{"songs": 3}', '{"songs": {}}', json.dumps({"songs": [None, 3, [], {}, {"path": "rel.wav"}, {"url": "file:///etc/passwd"}, {"url": "javascript:1"}, {"title": 3, "url": "https://a b"}]}), json.dumps({"songs": [song], "index": "0"}), json.dumps({"songs": [song, song], "index": 1e999, "plain": 4, "heard": [[]]}), json.dumps({"songs": [{**song, "ms": float("nan"), "home": 5, "cover": "../../x", "thumb": 7, "hires": 1, "rate": "x"}], "index": 0})]
    for i, raw in enumerate(many):
        for mark in ("", "{", "[]", json.dumps({"id": 3, "pos": "x", "go": "y"}), json.dumps({"id": "a" * 12, "pos": -5, "go": 1e400, "plays": 7, "taste": [1], "speed": []})):
            BOOK.write_text(raw); MARK.write_text(mark); c = Core(asyncio.get_running_loop()); c.settings.values.update(lyrics=False); c.resume.load(); c.resume.tick(); json.dumps(c.snapshot(), default=str); c.order.key(); assert len(c.queue) <= 2 and not c.player.playing and c.player.position_ms == 0 and len({t.id for t in c.queue}) == len(c.queue), (i, mark, c.queue); await c.resume.close()
    BOOK.write_bytes(b"\xff\xfe\x00broken"); c = Core(asyncio.get_running_loop()); c.resume.load(); check("깨진 파일이어도 켜짐", not c.queue); await c.resume.close(); fresh()
    c = await on(); await c._add([FILE(1)], False); real, resume.write = resume.write, lambda *a: (_ for _ in ()).throw(OSError(28, "꽉 참")); await asyncio.sleep(2.3); check("디스크가 꽉 차도 소리는 그대로", c.player.playing); resume.write = real; await until(BOOK.exists, 4); check("자리가 나면 적음", len(json.loads(BOOK.read_text())["songs"]) == 1); await off(c)
    # 모두 지우고 닫기: 앱을 닫는 일이 두 번 불려도 다시 안 생김
    c = await on(); await c.shutdown(); await asyncio.to_thread(cleanup.finish, 2, [DATA]); c._queue_changed(); c.resume.tick(); await c.shutdown(); await asyncio.sleep(.2); check("모두 지우면 남지 않음", not DATA.exists())
    c = Core(asyncio.get_running_loop()); await c._add([FILE(1)], False); c.resume.tick(); await c.shutdown(); check("숨은 채로 켜 보는 앱(--settle)은 적지 않음", not BOOK.exists() and not MARK.exists())
    # 긴 대기열
    c = await on(); c.queue = [WEB(i) for i in range(6000)]; c.index = 5500; c.player.park(c.current, 9000); a = time.perf_counter(); d = c.resume._book(); b = time.perf_counter(); c._queue_changed(); await off(c); a2 = time.perf_counter(); c = await on(); took = time.perf_counter() - a2
    check(f"6000곡: 앞에서 잘라 5000곡, 지금 곡은 그대로 (모으기 {(b - a) * 1000:.0f}ms, 되살리기 {took * 1000:.0f}ms, {BOOK.stat().st_size // 1024}KB)", len(c.queue) == 5000 and c.current.title == "링크5500" and c.player.position_ms == 9000 and names(c)[-1] == "링크5999" and b - a < .5 and took < 3, (len(c.queue), c.index, took)); await off(c); fresh()


async def child():
    """갑자기 꺼지는 앱: 대기열과 자리를 계속 바꾸다가 밖에서 죽임."""
    c = await on(); R = random.Random(); print("켜짐", len(c.queue), c.index, flush=True)
    resume.EVERY_S = .05
    for i in range(10 ** 9):
        c.queue = [WEB(j) for j in range(R.randint(200, 900))]; c.index = R.randrange(len(c.queue)); c.player.park(c.current, R.randrange(1000, 100_000)); c._queue_changed(); c.resume.tick(); await asyncio.sleep(.003)
        if i == 20: print("시작", flush=True)


def killed():
    env = {**os.environ, "PYTHONPATH": str(ROOT)}; got = []
    for n in range(6):
        p = subprocess.Popen([sys.executable, __file__, "child"], stdout=subprocess.PIPE, text=True, env=env); first = p.stdout.readline().split(); got.append(int(first[1])); assert p.stdout.readline().strip() == "시작"; time.sleep(random.uniform(0, .25)); p.kill(); p.wait()
        d, m = json.loads(BOOK.read_text()), json.loads(MARK.read_text()); assert 200 <= len(d["songs"]) <= 900 and m["pos"] >= 1000, "반쪽 파일"
    check("쓰는 도중에 죽여도 파일이 온전하고, 다시 켜면 되살아남(6번)", got[0] == 0 and all(200 <= x <= 900 for x in got[1:]), got); fresh()


async def crash():
    """10초마다 적은 자리까지는 남음."""
    resume.EVERY_S = .5; c = await on(); await c._add([FILE(1), FILE(2)], False); await c.play_index(1); await c.seek(70_000); await asyncio.sleep(2.6); c.resume._on = False; await c.shutdown()
    c = await on(); check("갑자기 꺼져도 조금 전 자리", c.index == 1 and c.player.position_ms >= 70_500 and not ears, c.player.position_ms); await off(c); fresh(); resume.EVERY_S = 10.0


async def all_():
    for f in (plain, counts, gone, swapped, karly, mash, broken, crash): await f()
if sys.argv[1:2] == ["child"]: asyncio.run(child())
order(); killed(); asyncio.run(all_()); print("모두 통과")
