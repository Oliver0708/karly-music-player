"""연관 재생, 원곡 찾기, 대기열 고치기: 유튜브 자리에는 저장해 둔 모양의 가짜 답을 씀(인터넷 없이)."""
import asyncio, functools, os, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import core as kcore, media, related, search
from karly_app.core import Core
from karly_app.media import Track, video_id


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
vid = lambda i: f"v{i:010d}"
link = lambda i: f"https://www.youtube.com/watch?v={vid(i)}"
def row(i, title=None, dur=200, **k): return {"id": vid(i), "title": title or f"노래 {i}", "duration": dur, "channel": f"가수 {i}", **k}
async def until(f, t=5):
    e = time.monotonic() + t
    while time.monotonic() < e and not f(): await asyncio.sleep(.01)
    return f()


def picking():
    check("영상 번호 읽기", [video_id(u) for u in (link(1), f"https://youtu.be/{vid(2)}?t=3", f"https://music.youtube.com/watch?list=x&v={vid(3)}", f"https://www.youtube.com/shorts/{vid(4)}", "https://soundcloud.com/a/b", "")] == [vid(1), vid(2), vid(3), vid(4), "", ""])
    rows = [row(1), row(2, "짧은 것", 20), row(3, "모음", 4000), row(4, "들은 곡"), row(5, "노래 1 (Official Video)"), row(6, "생방송", None, live_status="is_live"), row(7, "[Deleted video]"), *[row(i) for i in range(8, 20)]]
    got = related.choose(rows, {vid(4)}, set()); check("고르기: 다섯 곡, 짧은 것, 모음, 들은 곡, 같은 곡의 다른 영상, 지워진 것은 뺌", [t.page_url for t in got] == [link(i) for i in (1, 8, 9, 10, 11)], [t.title for t in got])
    r = related.Recent()
    for i in range(70): r.add(Track(f"곡 {i}", kind="web", page_url=link(i)))
    r.add(Track("내 파일", src="/x.mp3")); r.add(Track("곡 30", kind="web", page_url=link(30))); again = related.Recent()
    check("최근 곡: 50곡까지, 다시 들으면 맨 뒤로, 내 PC 파일은 안 적음, 껐다 켜도 기억", len(again.rows) == 50 and again.rows[-1]["title"] == "곡 30" and again.rows[0]["title"] == "곡 20" and again.rows == r.rows)
    asked = []; mixes = {vid(69): [row(i) for i in range(40, 60)], vid(68): [row(i) for i in range(45, 90)]}
    search.mix = lambda v, n=25: (asked.append(v), mixes.get(v, []))[1]
    got = related.find([vid(69), vid(68)], r, []); check("남는 곡이 없으면 다른 최근 곡의 믹스에서", asked == [vid(69), vid(68)] and [t.page_url for t in got] == [link(i) for i in range(70, 75)], [t.title for t in got])
    def bad(v, n=25): raise OSError("먹통")
    search.mix = bad
    try: related.find([vid(1)], r, []); check("먹통이면 예외", False)
    except OSError: pass
    r.path.unlink()


def originals():
    s = lambda *rows, songs=(), q="아이유 밤편지": search.best(list(rows), list(songs), q)
    live, cover, real, topic = row(1, "아이유 밤편지 LIVE 라이브", channel="방송국"), row(2, "밤편지 - 아이유 (cover by 누구)"), row(3, "[MV] IU(아이유) _ Through the Night(밤편지)", channel="1theK (원더케이)"), row(4, "밤편지", channel="아이유 - Topic")
    check("검색: 라이브, 커버보다 원곡", s(live, cover, real, topic) in (vid(3), vid(4)) and s(live, cover, topic) == vid(4) and s(live, real) == vid(3))
    check("검색: 커버를 찾으면 커버", s(topic, cover, q="밤편지 cover") == vid(2)); check("검색: 한 시간짜리 반복보다 원곡", s(row(5, "밤편지 1시간", 3600), topic) == vid(4))
    check("검색: 유튜브에 다른 판만 나오면 유튜브 뮤직의 노래", s(live, cover, songs=[row(9)]) == vid(9) and s(songs=[row(9)]) == vid(9) and s() is None)
    check("검색: 영어 낱말 속 글자는 안 셈(mr, live)", search.score(row(1, "Mr. Brightside"), "mr brightside", 0) > 0 and not search._has("alive", "live"))
    check("여러 링크 알아보기", search.links_in(f"{link(1)}\n{link(2)} {link(1)}") == [link(1), link(2)] and search.links_in(link(1)) == [] and search.links_in("노래 이름") == [])
    page = '<meta property="og:title" content="Rock &amp; Roll"/><meta property="og:description" content="어느 밴드 · 첫 앨범 · Song · 2020"/>'; urls = []
    search.get_text = lambda u: (urls.append(u), page)[1]; sp = "https://open.spotify.com/intl-ko/track/4uLU6hMCjMI75M1A2tKUQC?si=abc"
    check("스포티파이 곡 링크: 가수와 제목으로 찾음, 주소의 덧붙은 값은 안 보냄", search.spotify_query(sp) == "어느 밴드 Rock & Roll" and urls == ["https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC"], (search.spotify_query(sp), urls))
    def dead(u): raise OSError()
    search.get_text = dead; search.get_json = lambda u: {"title": "곡 이름"}; check("스포티파이: 페이지를 못 읽으면 제목만이라도", search.spotify_query(sp) == "곡 이름" and search.spotify_query(link(1)) is None)
    try: search.spotify_query("https://open.spotify.com/album/4uLU6hMCjMI75M1A2tKUQC"); check("앨범은 안 됨", False)
    except ValueError as e: check("스포티파이 앨범은 까닭을 알려 줌", "곡 하나" in str(e))


async def app():
    kcore.RELATED_DELAY_S = kcore.RELATED_GAP_S = .05; core = Core(asyncio.get_running_loop()); s = core.settings; s.update({"lyrics": False, "skip_sponsors": False, "fade_s": 0}); toasts = []
    async def sub(m): toasts.append(m["data"]["text"]) if m["kind"] == "toast" else None
    core.subscribers.add(sub)
    async def cov(ts): pass
    core._load_covers = cov
    played, broken = [], set()
    def ready(t, say=None):
        if t.kind == "web":
            if t.page_url in broken: raise RuntimeError("지워진 영상")
            t.src, t.found_at = "x", time.time()
        return t
    media.get_ready = ready
    def play(t, ms=0): played.append(t.title); core.player.track, core.player.playing = t, True
    core.player.play = play; core.player.stop = lambda: setattr(core.player, "playing", False)
    async def end():                                     # 지금 곡이 끝까지 나옴
        core._started -= 5; t = core.player.track; core.player.playing = False; core._on_local_end(t); await asyncio.sleep(.15)
    asked, step = [], [100]
    def mix(v, n=25): asked.append(v); step[0] += 10; return [row(step[0] + i) for i in range(10)]
    search.mix = mix
    W = lambda i: Track(f"내 곡 {i}", kind="web", page_url=link(i), duration_ms=200_000)
    await core._add([W(1)], True); await asyncio.sleep(.2); check("처음에는 꺼져 있음", not asked and len(core.queue) == 1)
    await core.save_settings({"related": True}); await until(lambda: len(core.queue) == 6)
    check("켜면 마지막 곡 동안 다섯 곡을 미리 붙임", asked == [vid(1)] and [t.auto for t in core.queue] == [False] + [True] * 5 and core.order.upcoming() == [1, 2, 3, 4, 5] and played == ["내 곡 1"])
    await core._add([W(2), W(3)], False); check("직접 넣은 곡이 먼저, 붙어 있던 곡은 빠짐", [t.title for t in core.queue] == ["내 곡 1", "내 곡 2", "내 곡 3"] and len(asked) == 1)
    await end(); await until(lambda: len(core.queue) == 8); check("한 곡 남으면 그 곡으로 미리 고름, 직접 넣은 곡 뒤에", asked[-1] == vid(3) and core.current.title == "내 곡 2" and core.order.peek().title == "내 곡 3")
    for _ in range(5): await end()
    await until(lambda: len(core.queue) == 13); check("붙인 곡이 하나 남으면 또 이어짐, 들은 곡은 다시 안 나옴", len(asked) == 3 and core.index == 6 and len({t.page_url for t in core.queue}) == 13 and core.current.auto)
    # 지워진 영상이 섞여 있어도 듣기가 안 멈춤
    a, b = core.queue[core.index + 1], core.queue[core.index + 2]; broken.add(a.page_url); a.found_at = 0; await end(); await until(lambda: core.player.playing)
    check("못 여는 곡은 알리고 다음으로", core.current is b and any("다음 곡으로" in x for x in toasts), toasts)
    broken.update(t.page_url for t in core.queue); n = len(toasts); 
    for t in core.queue: t.found_at = 0
    await end(); await asyncio.sleep(.4); check("다 안 열리면 세 번 만에 멈추고 알림", not core.player.playing and 2 <= len(toasts) - n <= 4, toasts[n:]); broken.clear()
    await core.play_index(core.index); await core.save_settings({"related": False}); check("끄면 아직 안 나온 연관 곡이 빠짐, 지금 곡은 그대로", core.order.peek() is None and core.current is not None)
    # 반복, 섞기와 같이
    n = len(asked); core.set_mode(repeat="all"); await core.save_settings({"related": True}); await asyncio.sleep(.2); check("전체 반복이나 한 곡 반복이면 붙이지 않음", len(asked) == n); core.set_mode(repeat="one"); await asyncio.sleep(.15); check("한 곡 반복도", len(asked) == n)
    core.set_mode(repeat="off", shuffle=True); await until(lambda: len(asked) == n + 1 and core.order.peek()); check("섞기 중에도 뒤에만 붙음", core.order.peek() and len(core.order.upcoming()) == 5); core.set_mode(shuffle=False); check("섞기를 꺼도 지금 곡 그대로", core.current is not None and core.player.track is core.current)
    # 먹통이면 조용히, 끝날 때 한 번 더
    core.clear_queue(); check("비우기: 지금 곡만 남음", len(core.queue) == 1 and core.index == 0); await asyncio.sleep(.2); check("비우자마자 또 채우지 않음", len(core.queue) == 1)
    calls = []
    def dead(v, n=25): calls.append(v); raise OSError("먹통")
    search.mix = dead; core._rel_tried = (None, None); core._queue_changed(); await until(lambda: calls); await asyncio.sleep(.1); n = len(calls); core._queue_changed(); await asyncio.sleep(.15); check("먹통이면 되풀이해서 묻지 않음", len(calls) == n)
    search.mix = mix; await end(); await until(lambda: core.player.playing); check("곡이 끝났을 때 되면 이어서 나옴", core.current.auto and len(core.queue) == 6)
    # 찾는 동안 '다음'을 여러 번 눌러도 한 번만 찾고, 듣기가 안 멈춤
    core.clear_queue(); core._rel_tried = core._rel_at(); cur = core.current; n = len(asked); search.mix = lambda v, n=25: (time.sleep(.3), mix(v))[1]
    await asyncio.gather(core.next(), core.next(), core.next()); check("찾는 동안 다음을 세 번 눌러도 한 번만 넘어감", len(asked) == n + 1 and core.index == 1 and core.player.playing and core.current is not cur, (len(asked) - n, core.index)); search.mix = mix
    # 다음 곡 고르기와 비우기
    core.play_next(core.index + 4); t = core.queue[core.index + 1]; check("다음에 재생: 바로 다음 자리로", core.order.peek() is t and not t.auto and not core.play_next(core.index)["ok"] and not core.play_next(99)["ok"])
    await core.save_settings({"related": False}); core.queue = []; core.index = -1; await core._add([W(i) for i in range(20, 25)], True); await core.play_index(3); cur = core.current; core.play_next(0); check("앞에 있던 곡도 다음으로 옮김", core.current is cur and [t.title for t in core.queue] == ["내 곡 21", "내 곡 22", "내 곡 23", "내 곡 20", "내 곡 24"])
    core.set_mode(shuffle=True); core.play_next(len(core.queue) - 1); t = core.order.peek(); core.set_mode(shuffle=False); check("섞는 중에도", t is not None and len(core.queue) == 5 and core.current is cur)
    core.queue = []; core.index = -1; check("빈 대기열 비우기", core.clear_queue()["removed"] == 0 and core.current is None)
    real = media.from_web; media.from_web = lambda q: (_ for _ in ()).throw(RuntimeError()) if q == link(8) else W(int(q[-3:])); r = await core.add_web(f"{link(7)} {link(8)}\n{link(9)}"); media.from_web = real
    check("여러 링크: 순서대로, 못 여는 건 빼고", r["ok"] and r["added"] == 2 and r["failed"] == 1 and [t.title for t in core.queue] == ["내 곡 7", "내 곡 9"])
    # 끝난 뒤 비슷한 곡을 찾는 사이(끝내 못 찾아도) 사람이 튼 곡은 안 멈춤
    core.queue = []; core.index = -1; await core.save_settings({"related": False}); await core._add([W(1)], True); await core.save_settings({"related": True}); core._rel_tried = core._rel_at(); await asyncio.sleep(.2); core.clear_queue(); search.mix = lambda v, n=25: (time.sleep(.4), dead(v))[1]; await end(); await core.play_index(0, 3000); await asyncio.sleep(.6)
    check("찾는 사이 다시 튼 곡은 안 멈춤", core.player.playing and core.index == 0); search.mix = mix
    await core.shutdown()


async def ahead():
    """미리 찾기: 유튜브의 답과 음원 주소가 느릴 때 '다음'을 누르고 기다린 시간."""
    kcore.RELATED_DELAY_S, kcore.RELATED_GAP_S = .1, .6; core = Core(asyncio.get_running_loop()); s = core.settings
    s.update({"lyrics": False, "skip_sponsors": False, "fade_s": 0, "related": True, "repeat": "off", "shuffle": False}); p = core.player
    async def cov(ts): pass
    core._load_covers = cov; asks, opened, step = [], [], [1000]; slow = {"mix": .5, "song": .3, "fail": 0}; busy = []; core.emit = lambda k, d, e=core.emit: (busy.append(d["text"]) if k == "busy" else None, e(k, d))[1]
    def mix(v, n=25):
        asks.append((time.monotonic(), v)); time.sleep(slow["mix"])
        step[0] += 10; return [row(step[0] + i) for i in range(10)]
    def ready(t, say=None):
        with t.__dict__.setdefault("_l", __import__("threading").Lock()):
            if not t.src: opened.append(t.title); time.sleep(slow["song"]); t.src, t.found_at = "x", time.time(); t.checked_at = t.found_at
        return t
    def flaky(real, *a):
        if slow["fail"]: slow["fail"] -= 1; asks.append((time.monotonic(), "")); time.sleep(slow["mix"]); raise OSError("먹통")
        return real(*a)
    search.mix, media.get_ready = mix, ready; related.find, related.gather = functools.partial(flaky, related.find), functools.partial(flaky, related.gather)
    p.play = lambda t, ms=0: (setattr(p, "track", t), setattr(p, "playing", True), core._plan_fade()); p.stop = lambda: setattr(p, "playing", False)
    W = lambda i: Track(f"내 곡 {i}", kind="web", page_url=link(i), duration_ms=200_000); no = [300]
    async def fresh(n=1, open_s=0):
        while core._rel_task and not core._rel_task.done(): await asyncio.sleep(.02)
        await asyncio.sleep(.05); core._rel_asked = -1e9; core.queue = []; core.index = -1; core._rel_tried = (None, None); p.stop(); asks.clear(); opened.clear(); busy.clear(); no[0] += n; slow["song"] = open_s; await core._add([W(no[0])], True); slow["song"] = .3
        for i in range(1, n): await core._add([W(no[0] - i)], False)
    async def press():
        t0 = time.monotonic(); await core.next(); assert p.playing and p.track is core.current; return time.monotonic() - t0
    await fresh(); await asyncio.sleep(1.2); d = await press(); check("한 곡 넣고 나중에 다음: 안 기다림, 물음 한 번", d < .1 and len(asks) == 1 and not any("비슷한" in x for x in busy[:-1]) and core.current.auto, (d, len(asks), busy))
    await fresh(); await asyncio.sleep(.3); assert core._rel_asking; d = await press(); check("찾는 중에 다음: 하던 물음의 남은 만큼만, 새로 안 물음", d < .75 and len(asks) == 1, (d, len(asks)))
    await fresh(); d = await press(); check("쉬는 중에 다음: 바로 물음", d < .95 and len(asks) == 1, (d, len(asks)))
    await fresh(); await asyncio.sleep(1); ds = []
    for _ in range(12): ds.append(await press()); await asyncio.sleep(.02)
    check("다음을 잇달아 열두 번: 안 멈춤, 한 묶음에 한 번만 물음, 같은 곡 없음", len(asks) in (3, 4) and max(ds) < 1.1 and len({t.page_url for t in core.queue}) == len(core.queue) and core.index == 12, (ds, len(asks), core.index))
    await fresh()
    for i in range(6): await core._add([W(900 + i)], False); await asyncio.sleep(.005)
    await asyncio.sleep(1); check("여러 곡을 잇달아 넣으면 안 물음", not asks and len(core.queue) == 7, asks)
    await fresh(open_s=.3)                               # 첫 곡을 여는 동안 이미 물음
    for i in range(6): await core._add([W(910 + i)], False); await asyncio.sleep(.1)
    await asyncio.sleep(.8); check("천천히 넣어도 많아야 한 번 묻고, 연관 곡은 안 끼어듦", len(asks) <= 1 and len(core.queue) == 7 and not any(t.auto for t in core.queue), asks)
    await fresh(); await asyncio.sleep(.3); assert core._rel_asking; await core._add([W(950)], False); await asyncio.sleep(1.6)
    check("찾는 사이 곡을 넣으면 그 곡이 먼저, 답은 버리고 그 곡으로 다시", [t.auto for t in core.queue] == [False] * 2 + [True] * 5 and len(asks) == 2 and asks[1][1] == vid(950) and asks[1][0] - asks[0][0] >= .55, (asks, [t.title for t in core.queue]))
    slow["mix"] = 1.5; await fresh(); await asyncio.sleep(.5); j = asyncio.ensure_future(core.next()); await asyncio.sleep(.1); await core._add([W(960)], False); t0 = time.monotonic(); await j
    check("'다음'이 기다리는 사이 곡을 넣으면 바로 그 곡으로", core.current.title == "내 곡 960" and time.monotonic() - t0 < .7 and p.playing, core.current.title); slow["mix"] = .5
    await fresh(); slow["fail"] = 1; await asyncio.sleep(.4); d = await press(); check("하던 물음이 안 되면 한 번 새로 물어 이어짐", d < 1.5 and len(asks) == 2 and core.current.auto, (d, len(asks)))
    await fresh(); slow["fail"] = 9; await asyncio.sleep(1.3); n = len(asks); core._queue_changed(); await asyncio.sleep(.8); check("먹통이면 조용히, 되풀이하지 않음", n == len(asks) == 1 and p.playing, asks)
    t0 = time.monotonic(); await core.next(); check("그래도 다음을 누르면 한 번 묻고 멈춤", len(asks) == 2 and not p.playing and time.monotonic() - t0 < 1, len(asks)); slow["fail"] = 0
    await fresh(2); await asyncio.sleep(1.2); check("한 곡 남았을 때 미리 붙고, 주소는 바로 다음 곡이 연관 곡일 때만 찾음", len(core.queue) == 7 and len(opened) == 1, (len(core.queue), opened))
    core.set_mode(shuffle=True); check("섞기를 켜도 직접 넣은 곡이 먼저", [t.auto for t in core.queue] == [False] * 2 + [True] * 5); core.set_mode(shuffle=False)
    await core.save_settings({"related": False}); check("끄면 빠짐", len(core.queue) == 2); core.set_mode(shuffle=True); await core.save_settings({"related": True}); await asyncio.sleep(1.4); check("섞는 중에 붙어도 맨 뒤", [t.auto for t in core.queue] == [False] * 2 + [True] * 5, [t.title for t in core.queue]); core.set_mode(shuffle=False)
    await fresh(); await asyncio.sleep(1.2); n = len(asks)
    while len(core.queue) > 1: await core.remove(len(core.queue) - 1)
    await asyncio.sleep(1); check("연관 곡을 하나씩 빼면 바로 또 채우지 않음", len(core.queue) == 1 and len(asks) == n)
    await fresh(); await asyncio.sleep(.4); await core.save_settings({"related": False}); await asyncio.sleep(.8); check("찾는 사이 끄면 안 붙음", len(core.queue) == 1); await core.save_settings({"related": True})
    for how in ("all", "one"):
        await fresh(); core.set_mode(repeat=how); await asyncio.sleep(.8); check(f"반복({how})이면 안 물음", not asks and len(core.queue) == 1, asks); core.set_mode(repeat="off")
    await fresh(); await asyncio.sleep(1.1); left = lambda: core._readying; a = core.order.peek(); a.found_at = 0; a.src = ""; n = len(opened); [core._plan_fade() for _ in range(5)]; await asyncio.sleep(.5); check("오래 멈춰 두어도 주소를 되풀이해서 묻지 않음", len(opened) == n, opened)
    slow.update(mix=.02, song=.01)
    for _ in range(70): core._rel_now.set(); await core.next(); core._rel_asked = -1e9
    check("오래 들어도 대기열이 끝없이 늘지 않음", len(core.queue) <= kcore.RELATED_BEHIND + 12, len(core.queue))
    await core.shutdown()


picking(); originals(); asyncio.run(app()); asyncio.run(ahead()); print("모두 통과")
