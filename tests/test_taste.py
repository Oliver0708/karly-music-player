"""취향 배우기와 오늘의 추천: 점수, 그만 듣기, 고르는 규칙, 지우기, 망가진 파일. 유튜브 믹스 자리에는 가짜 답을 씀."""
import asyncio, json, os, random, sys, tempfile, time
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import core as kcore, media, search
from karly_app import taste as ktaste
from karly_app.core import Core
from karly_app.media import Track
from karly_app.taste import Taste
from karly_app.titles import key


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
vid = lambda i: f"v{i:010d}"
link = lambda i: f"https://www.youtube.com/watch?v={vid(i)}"
def row(i, who, title=None, **k): return {"id": vid(i), "title": title or f"노래 {i}", "duration": 200, "channel": f"{who} - Topic", **k}
def cand(i, who, **k): return {"id": vid(i), "title": f"노래 {i}", "who": who, "genre": "", "from": "heard", **k}


def scores():
    t = Taste(); check("처음에는 빈 채로, 파일도 안 만듦", t.new and not t.path.exists() and t.public() == {"stops": [], "learned": 0})
    a, b = Track("곡", "가", duration_ms=200_000), Track("곡 2", "나", duration_ms=200_000)
    t.begin(a); t.hear(a, 2000); two = t.quick(a); t.hear(a, 5000); seven = t.quick(a); t.hear(a, 30000); late = t.quick(a); check("금방 넘김은 3초와 30초 사이만", (two, seven, late) == (False, True, False))
    full = [t.hear(a, 65_000) for _ in range(4)]; check("80%를 들으면 한 번만 끝까지 들은 것", full == [False, True, False, False] and not t.quick(a), full)
    t.begin(a, 5000); check("듣던 자리에서 이어 트는 것은 새로 안 셈", not t.hear(a, 200_000)); t.begin(a); check("처음부터 다시 들으면 셈", t.hear(a, 170_000)); check("다른 곡의 소리는 안 셈", not t.hear(b, 200_000))
    t.learn("가", "팝", True, vid(1)); t.learn("나", "록", False); s = lambda who, g="", f={}: t.score(who, g, f); check("끝까지 들은 가수가 위, 금방 넘긴 가수가 아래", s("가") > s("모름") == 0 > s("나") and s("모름", "팝") > 0 > s("모름", "록"))
    check("하트는 한 가수에 두 곡치까지만", s("다", f={key("다"): 1}) < s("다", f={key("다"): 2}) == s("다", f={key("다"): 9}))
    for _ in range(40): t.learn("가", "팝", True); t.learn("나", "록", False)
    check("점수에는 끝이 있음", t.singers[key("가")]["v"] == 12 and t.singers[key("나")]["v"] == -6); t.singers[key("가")]["at"] -= 45 * 86400; check("45일이면 반", abs(t._now(t.singers, key("가")) - 6) < .01)
    for i in range(600): t._add(t.singers, f"가수 {i}", 1)
    check("가수는 500명까지, 옅은 것부터 버림", len(t.singers) == 500 and key("나") in t.singers and key("가") in t.singers); t.save()
    u = Taste(); check("껐다 켜도 그대로", u.singers == t.singers and u.last == vid(1) and not u.new); u.seed([("새", "", 9)]); check("한 번 배웠으면 다시 채우지 않음", key("새") not in u.singers)
    # ---- 그만 듣기
    check("막기: 곡 하나와 가수", u.stop({"url": link(7), "title": "싫은 곡 (Official Video)", "artist": "라"}) and u.stop({}, "마") and not u.stop({"path": "/x.mp3", "title": "x"}) and not u.stop({}, " ")); no = u.stopped()
    check("막은 곡은 다른 영상도, 막은 가수는 모두", no(link(7), "", "") and no(link(8), "싫은 곡", "") and no(link(9), "다른 곡", "마") and not no(link(9), "다른 곡", "라")); u.stop({}, "마"); check("두 번 막아도 하나", len(u.stops) == 2)
    p = u.public()["stops"]; check("나중에 막은 것이 위", p[0] == {"singer": "마"}); u.unstop(p[0]); check("풀기", not u.stopped()(link(9), "다른 곡", "마") and len(Taste().stops) == 1)
    u.note([vid(i) for i in range(200)]); u.today = {"day": "2026-12-28", "songs": []}; u.wipe(); v = Taste(); check("지우기: 점수와 최근 추천만, 막은 것은 남음", v.singers == {} == v.genres and v.used == [] and v.today == {} and v.last == "" and len(v.stops) == 1 and not v.new); u.wipe(True); check("막은 것도 고르면 지움", Taste().stops == [])
    # ---- 망가진 파일
    for bad in ("{깨짐", "[]", '{"singers": [1], "stops": {"a": 1}, "used": 3, "today": {"day": 1, "songs": [{"url": "javascript:1"}]}, "last": 5}', '{"singers": {"a": {"name": "a", "v": 1e999, "at": 9e30}, "b": 3, "c": {"v": "x"}}, "stops": [{"singer": ""}, {"url": "http://x"}, 1], "used": ["짧음", 4]}'):
        u.path.write_text(bad, encoding="utf-8"); w = Taste(); assert w.today == {} and w.stops == [] and w.used == [] and all(-6 <= r["v"] <= 12 and r["at"] <= time.time() for r in w.singers.values()), bad; w.learn("가", "", True)
    check("망가진 파일이면 빈 것으로 시작하고 다시 저장됨", key("가") in Taste().singers)
    keep = u.path.parent; u.path.unlink(); u.path.mkdir(); w = Taste(); check("저장이 안 돼도 멈추지 않고, 막기는 안 됐다고 알림", w.stop({}, "가") is False and w.stops == []); w.learn("가", "", True); u.path.rmdir()


def rules():
    t, R = Taste(), random.Random(7); t.wipe(True); t.learn("좋아", "", True); [t.learn("좋아", "", True) for _ in range(6)]; [t.learn("별로", "", False) for _ in range(6)]
    pool = [cand(i, ["좋아", "별로", "보통", "평범"][i % 4]) for i in range(24)] + [cand(100 + i, f"새 가수 {i}") for i in range(6)]; [t.learn(w, "", True) or t.learn(w, "", False) for w in ("보통", "평범")]
    seen, near, most, news = Counter(), 0, 0, 0
    for _ in range(300):
        got = t.choose([dict(r) for r in pool], 10, {}, ["보통"], R); who = ["보통"] + [g["who"] for g in got]; seen.update(who[1:]); near += any(who[i] in who[max(0, i - 2):i] for i in range(1, len(who))); most = max(most, max(Counter(who[max(0, i - 7):i + 1]).most_common(1)[0][1] for i in range(len(who)))); news += got[3]["who"].startswith("새") and got[8]["who"].startswith("새"); assert len({g["id"] for g in got}) == 10
    check("좋아하는 가수가 별로인 가수보다 훨씬 자주", seen["좋아"] > 2 * seen["별로"], seen); check("이어지는 세 곡에 같은 가수 없음, 여덟 곡에 두 번까지", near == 0 and most <= 2, (near, most)); check("다섯에 하나는 처음 보는 가수", news == 300, news)
    got = t.choose([cand(i, "좋아") for i in range(5)], 5, {}, [], R); check("후보가 한 가수뿐이면 그 규칙은 풀음", len(got) == 5); check("후보가 없으면 빈 목록", t.choose([], 5, {}, [], R) == [])
    say = lambda c, f={}, new=False: t.why(c, f, new); check("까닭은 정말 그 점수일 때만", say(cand(1, "좋아"), {key("좋아"): 1}) == "하트 누른 좋아의 다른 곡" and say(cand(1, "좋아")) == "요즘 끝까지 들은 가수" and say(cand(1, "누구"), new=True) == "처음 만나는 가수" and "비슷한" in say(cand(1, "별로"), new=True) and say(cand(1, "", **{"from": "fav"}) if False else {**cand(1, ""), "from": "fav"}) == "하트 누른 곡과 비슷한 곡")
    t.path.unlink()


async def app():
    kcore.RELATED_DELAY_S = kcore.RELATED_GAP_S = .02; core = Core(asyncio.get_running_loop()); core.settings.update({"lyrics": False, "skip_sponsors": False, "fade_s": 0}); p = core.player
    async def cov(ts): pass
    core._load_covers = cov; asked = []; mixes = {}
    media.get_ready = lambda t, say=None: (setattr(t, "src", "x"), setattr(t, "found_at", time.time()), t)[2]
    p.play = lambda t, ms=0: (setattr(p, "track", t), setattr(p, "playing", True)); p.stop = lambda: setattr(p, "playing", False)
    def mix(v, n=25): asked.append(v); return mixes.get(v, [row(1000 * len(asked) + i, f"가수 {i}") for i in range(20)])
    search.mix = mix; W = lambda i, who="하늘정원": Track(f"내 곡 {i}", f"{who} - Topic", kind="web", page_url=link(i), duration_ms=100_000); S = lambda i, who="하늘정원": {"url": link(i), "title": f"내 곡 {i}", "artist": f"{who} - Topic"}
    def listen(s):                                          # 1초마다 재는 것을 흉내: s초를 들음
        t = core.current; core.taste.begin(t) if core.taste._track is not t else None
        if core._learning() and core.taste.hear(t, s * 1000): core._learn(t, True)
    await core._add([W(1), W(2, "종이배"), W(3, "종이배")], True); listen(90); v = lambda n: core.taste._now(core.taste.singers, key(n)); check("끝까지 들으면 배움, 가수는 채널 이름의 덧붙은 말 없이", round(v("하늘정원"), 1) == 1 and core.taste.last == vid(1), core.taste.singers)
    await core.next(); listen(10); await core.next(); check("목록에서 이어진 곡을 금방 넘기면 덜 좋아함", round(v("종이배"), 1) == -1); listen(1); await core.play_index(0); listen(10); n = dict(core.taste.singers); await core.next(); check("내가 눌러서 튼 곡을 바꾸는 것은 안 셈", core.taste.singers == n)
    core.together = {"run": None}; check("서버로 보내는 동안은 안 배움", not core._learning()); core.together = None; await core.save_settings({"learn": False}); check("끄면 안 배움", not core._learning()); await core.save_settings({"learn": True})
    # ---- 연관 재생: 싫어서 넘긴 곡에서는 안 이어 감, 하트 누른 곡에서도, 막은 것은 안 나옴
    core.queue = []; core.index = -1; await core.lib_act("fav_add", "pc", song=S(50, "달빛")); await core.save_settings({"related": True}); asked.clear()
    mixes.update({vid(1): [row(200 + i, f"옆집 {i}") for i in range(12)], vid(50): [row(300 + i, "달빛" if i % 3 == 0 else "별") for i in range(12)]}); core.taste.stop({}, "별"); await core._add([W(1)], True)
    for _ in range(200):
        if len(core.queue) == 6: break
        await asyncio.sleep(.02)
    who = [t.artist for t in core.queue[1:]]; check("붙인 다섯 곡: 넣은 곡과 하트 누른 곡의 믹스에서, 막은 가수는 없음", len(core.queue) == 6 and set(asked) == {vid(1), vid(50)} and not any("별" in w for w in who) and all(t.auto for t in core.queue[1:]), (asked, who))
    asked.clear(); core.taste._full = True; await core.next(); await asyncio.sleep(.2); core.order.go(len(core.queue) - 1); core._queue_changed(); core._rel_tried = (None, None); core._plan_related(); await asyncio.sleep(.3); check("이어지는 물음도 넘긴 연관 곡이 아니라 내가 넣은 곡에서", vid(1) in asked and set(asked) <= {vid(1), vid(50), *core.recent.ids()}, asked)
    t = next((t for t in core.queue[core.index + 1:] if t.auto), None)
    if t: r = await core.taste_act("stop_song", {"url": t.page_url, "title": t.title, "artist": t.artist}); check("막으면 아직 안 나온 그 곡이 대기열에서 빠짐", r["ok"] and all(x is not t for x in core.queue))
    # ---- 연관 재생이 넣은 곡의 ✕: 가수는 넘긴 것의 반만큼, 그 곡은 오래 안 나옴. 되돌리면 취소. 직접 넣은 곡, 비우기, 끈 때, 송출 중에는 안 셈
    await core._add([W(80, "골목길")], False); X = Track("연관 곡", "산책로 - Topic", kind="web", page_url=link(81), duration_ms=100_000, auto=True); Y = Track("연관 곡 2", "산책로 - Topic", kind="web", page_url=link(82), duration_ms=100_000, auto=True)
    core.queue.extend([X, Y]); core._queue_changed(); at = lambda t: next(i for i, x in enumerate(core.queue) if x is t); w = lambda n: round(core.taste._now(core.taste.singers, key(n)), 2); n = len(core.queue); r = await core.remove(at(X))
    check("✕: 조금 덜 좋아하고, 그 곡은 오래 안 고름", r == {"ok": True, "learned": True} and w("산책로") == -.5 and vid(81) in core.taste.refused() and Taste().refused() == core.taste.refused(), (r, w("산책로")))
    u = core.queue_many("undo", []); check("되돌리면 제자리로, 배운 것도 취소", u["ok"] and len(core.queue) == n and at(X) == at(Y) - 1 and w("산책로") == 0 and not core.taste.refused(), (u, w("산책로")))
    was = dict(core.taste.singers); r = await core.remove(next(i for i, t in enumerate(core.queue) if t.title == "내 곡 80")); await core.save_settings({"learn": False}); q = await core.remove(at(Y)); await core.save_settings({"learn": True}); check("직접 넣은 곡과 배우기를 끈 때는 안 셈", not r["learned"] and not q["learned"] and core.taste.singers == was)
    core.together = {"run": None}; core.queue.append(Y); r = await core.remove(at(Y)); core.together = None; core.queue.append(Y); core.clear_queue(); check("송출 중과 비우기도 안 셈", not r["learned"] and core.taste.singers == was and not core.taste.refused())
    core.taste.not_now("연관 곡", "산책로", "", vid(81)); keep = mixes[vid(1)]; mixes[vid(1)] = [row(81, "산책로", "연관 곡"), row(83, "언덕", "연관 곡"), row(84, "언덕", "다른 곡")]; got = await core._by_taste([(vid(1), "heard")], 5); check("뺀 곡은 다른 영상으로도 안 나옴", [e["id"] for e in got] == [vid(84)], got); mixes[vid(1)] = keep
    core.taste.nots[0]["at"] -= 181 * 86400; check("반년이 지나면 다시 고를 수 있음", not core.taste.refused())
    await core.save_settings({"related": False})
    # ---- 오늘의 추천
    asked.clear(); a, b = await asyncio.gather(core.today(), core.today()); check("오늘의 추천: 열 곡, 까닭이 붙음, 두 번 물어도 한 번만 만듦", a == b and len(a["songs"]) == 10 and all(s["why"] and s["url"].startswith("https://") for s in a["songs"]) and len(asked) <= 4 and not any(s["who"] == "별" for s in a["songs"]), (len(a["songs"]), asked))
    n = len(asked); c = await core.today(); check("그날은 다시 안 물음, 껐다 켜도", c == a and len(asked) == n and Taste().today["songs"] == core.taste.today["songs"]); r = await core.today(True); check("다시 고르기는 1분에 한 번", not r["ok"] and "1분" in r["message"] and r["songs"] == a["songs"] and len(asked) == n)
    core._today_at = -1e9; d = await core.today(True); check("다시 고르면 앞의 곡은 안 나옴", d["ok"] and not {s["url"] for s in d["songs"]} & {s["url"] for s in a["songs"]}); s = d["songs"][0]; await core.taste_act("stop_song", s); check("막은 곡은 추천에서 바로 빠짐", s["url"] not in {x["url"] for x in (await core.today())["songs"]}); await core.taste_act("unstop", core.taste.public()["stops"][0]); check("풀면 돌아옴", s["url"] in {x["url"] for x in (await core.today())["songs"]})
    core.taste.today["day"] = "2000-01-01"; m = search.mix; search.mix = lambda v, n=25: (_ for _ in ()).throw(OSError()); r = await core.today(); check("유튜브가 안 되면 전의 것을 보이고 알림", not r["ok"] and r["message"] and len(r["songs"]) == 10); search.mix = m
    r = await core.taste_act("who", S(70, "구름")); check("누구 곡인지 묻기", r == {"ok": True, "who": "구름"}); check("이상한 부탁", not (await core.taste_act("_save"))["ok"] and not (await core.taste_act("stop_song", {"url": "x"}))["ok"] and not (await core.taste_act("stop_singer", name=""))["ok"])
    fav = len(core.pc_lists.favorites); r = await core.taste_act("wipe"); check("배운 취향 지우기: 하트와 들은 기록은 그대로", r["ok"] and core.taste.singers == {} and len(core.pc_lists.favorites) == fav and core.recent.rows and core.taste.stops)
    await core.save_settings({"learn": False}); check("끄면 오늘의 추천도 쉼", (await core.today()) == {"ok": True, "off": True, "songs": []})
    core.queue = []; core.index = -1; core.taste.stop({}, "옆집 0"); asked.clear(); await core.save_settings({"related": True}); core.recent.rows = []; await core._add([W(1)], True); await asyncio.sleep(.3); check("끄면 연관 재생은 믹스 차례 그대로, 막은 것만 빼고", [t.title for t in core.queue[1:]] == [x for x in (f"노래 {200 + i}" for i in range(1, 12)) if x not in {s.get("title") for s in core.taste.stops}][:5] and asked == [vid(1)], [t.title for t in core.queue])
    f = "taste.json"; text = (Path(core.taste.path).read_text(encoding="utf-8")); check("파일에 내 PC 경로가 없음", "path" not in text and H not in text); await core.shutdown()


scores(); rules(); asyncio.run(app()); print("모두 통과"); os._exit(0)
