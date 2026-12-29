"""즐겨찾기와 플레이리스트(앱 쪽): 이 PC의 목록, 칼리와 같이 쓰는 목록, 끊겼을 때와 로그아웃. 칼리 자리에는 가짜 답을 씀."""
import asyncio, json, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import cleanup, core as kcore, media, paths
from karly_app.core import Core
from karly_app.library import PCLists, RemoteCopy, clean_song, same, track_of
from karly_app.media import Track


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
Y = lambda i: f"https://www.youtube.com/watch?v=v{i:010d}"
S = lambda i, **k: {"url": Y(i), "title": f"곡 {i}", **k}
wav = os.path.join(H, "내 노래.wav"); Path(wav).write_bytes(b"RIFF")
GONE = os.path.join(H, "없는", "파일.mp3")       # 윈도우에서는 드라이브까지 있어야 전체 경로
F = {"path": wav, "title": "내 노래", "artist": "나", "duration_ms": 5000}


def pc():
    check("곡 검사", clean_song({"url": "http://x", "title": "a"}) is None and clean_song({"path": "rel/x.mp3"}) is None and clean_song(None) is None and clean_song({"url": Y(1), "duration_ms": "이상함"}) == {"title": "제목 없음", "artist": "", "duration_ms": 0, "url": Y(1)})
    check("같은 곡 알아보기", same(S(1), {"url": "https://youtu.be/v0000000001"}) and not same(S(1), S(2)) and same(F, dict(F)) and not same(F, S(1)))
    t = track_of(S(1)); check("담은 곡은 음원 주소 없이 대기열로", t.kind == "web" and not t.src and not t.found_at and "v0000000001" in t.thumb)
    p = PCLists(); p.act("fav_add", {"song": F}); p.act("fav_add", {"song": S(1)}); pl = p.act("pl_create", {"title": " 겨울\n "}); p.act("pl_add", {"pl": pl, "song": F}); p.act("pl_edit", {"pl": pl, "title": "봄"})
    q = PCLists(); check("이 PC의 목록: 파일과 링크를 같이 담고, 껐다 켜도 남음", [s["title"] for s in q.favorites] == ["내 노래", "곡 1"] and q.playlists == [{"id": pl, "title": "봄", "songs": [clean_song(F)]}], q.playlists)
    def no(op, d):
        try: p.act(op, d); return ""
        except ValueError as e: return str(e)
    check("안 되는 까닭을 알려 줌", "이미" in no("fav_add", {"song": F}) and "이름" in no("pl_create", {"title": " "}) and "없어요" in no("pl_add", {"pl": "x", "song": F}) and no("pick_add", {"song": F}) and no("fav_add", {"song": None}))
    p.act("pl_remove", {"pl": pl, "song": F}); p.act("pl_delete", {"pl": pl}); p.act("fav_remove", {"song": F}); q = PCLists(); check("빼기와 지우기", q.playlists == [] and [s["title"] for s in q.favorites] == ["곡 1"])
    p.path.write_text("{깨짐"); q = PCLists(); check("파일이 깨져도 켜지고, 깨진 파일은 남겨 둠", q.favorites == [] and p.path.with_suffix(".broken").read_text() == "{깨짐"); q.act("fav_add", {"song": S(3)}); check("그 뒤에도 담김", len(PCLists().favorites) == 1); p.path.unlink()


async def app():
    core = Core(asyncio.get_running_loop()); core.settings.update({"lyrics": False, "skip_sponsors": False}); asked, played, ev = [], [], []
    async def sub(m): ev.append(m["kind"])
    core.subscribers.add(sub)
    async def cov(ts): pass
    core._load_covers = cov; core.player.play = lambda t, ms=0: (played.append(t.title), setattr(core.player, "track", t), setattr(core.player, "playing", True))
    def ready(t, say=None): t.src, t.found_at = "x", time.time(); return t
    media.get_ready = ready; media.probe_file = lambda f: Track("내 노래", src=f)
    home = {"favorites": [S(1)], "playlists": [{"id": "7", "title": "겨울", "desc": "", "songs": [S(2)]}], "history": [S(3)], "history_guild": "5", "picks": {"items": [S(4)], "note": "글"}, "genres": ["POP"], "can_edit_picks": False}
    answer = {"home": home, "fav_add": {"favorites": [S(1), S(9)]}, "genre": {"songs": [S(i) for i in range(20, 35)]}}; mute = set()
    async def send(p):
        asked.append(p)
        if p["type"] == "lib" and p["op"] not in mute:
            a = answer.get(p["op"], {"ok": False, "reason": "full", "message": "꽉 찼어요."}); asyncio.get_running_loop().call_later(.02, core._on_gate_msg, {"type": "lib", "id": p["id"], "ok": True, **a})
        return True
    core.gate.send = send; L = lambda: core.snapshot()["library"]
    check("로그인 전: 이 PC에 담김", L()["state"] == "login" and (await core.lib_act("fav_add", song=S(50)))["where"] == "pc" and L()["pc"]["favorites"][0]["url"] == Y(50) and not asked)
    core.vault.set("t"); core._on_gate_event("conn", {"state": "connecting"}); core._on_gate_event("hello", {"features": ["guilds"], "guilds": [{"id": "5", "name": "서버"}]}); await asyncio.sleep(.05)
    check("옛 접속구: 묻지 않고, 담으면 이 PC에", L()["state"] == "old" and not asked and (await core.lib_act("pl_create", title="여기"))["where"] == "pc" and not (await core.lib_refresh())["ok"])
    core._on_gate_event("hello", {"features": ["library"], "guilds": [{"id": "5", "name": "서버"}]}); await asyncio.sleep(.1)
    check("새 접속구: 붙자마자 한 번 받음", L()["state"] == "ok" and L()["karly"]["favorites"] == [S(1)] and [a["op"] for a in asked] == ["home"] and asked[0]["guild_id"] == "5"); core._tick = asyncio.create_task(core._ticker()); await asyncio.sleep(1.2); check("그 뒤로는 저절로 묻지 않음", len(asked) == 1)
    r = await core.lib_act("fav_add", song=S(9, artist="가수")); check("담으면 칼리에게 부탁, 가수도 제목에", r["ok"] and r["where"] == "karly" and asked[-1] == {"type": "lib", "id": 2, "op": "fav_add", "url": Y(9), "title": "가수 - 곡 9"} and len(L()["karly"]["favorites"]) == 2 and L()["karly"]["playlists"][0]["title"] == "겨울", asked[-1])
    r = await core.lib_act("pl_add", pl="7", song=S(9)); check("칼리가 안 된다고 하면 까닭을 그대로", not r["ok"] and r["message"] == "꽉 찼어요."); n = len(asked)
    r = await core.lib_act("fav_add", song=F); check("내 PC 파일은 이 PC에만, 칼리에 경로가 안 감", r["where"] == "pc" and len(asked) == n and not (await core.lib_act("pl_add", "karly", pl="7", song=F))["ok"] and len(asked) == n)
    check("모르는 부탁은 안 보냄", not (await core.lib_act("home"))["ok"] and not (await core.lib_act("_save", "karly"))["ok"] and not (await core.lib_act("fav_add", song={"url": "x"}))["ok"] and len(asked) == n)
    r = await core.lib_play([S(1), F, S(2), {"path": GONE, "title": "x"}, {"url": "bad"}]); await asyncio.sleep(.1); check("모두 재생: 첫 곡부터, 없어진 파일은 셈", r == {"ok": True, "added": 3, "missing": 1} and played == ["곡 1"] and [t.title for t in core.queue] == ["곡 1", "내 노래", "곡 2"])
    r = await core.lib_play([S(5)], "queue"); await asyncio.sleep(.05); check("대기열에만 넣기", len(played) == 1 and core.queue[-1].title == "곡 5"); check("없어진 파일뿐이면 알림", "파일" in (await core.lib_play([{"path": GONE}]))["message"])
    r = await core.lib_genre("POP"); await asyncio.sleep(.05); check("장르: 듣는 중이면 뒤에 15곡", r["added"] == 15 and len(played) == 1 and len(core.queue) == 19); core.player.playing = False; core.clear_queue(); await core.lib_genre("POP"); await asyncio.sleep(.05); check("장르: 쉬는 중이면 바로 틂", played[-1] == "곡 20")
    kcore.LIB_WAIT_S = .2; mute.add("fav_remove"); core._ask_karly.__func__.__defaults__ = (.2,); r = await core.lib_act("fav_remove", song=S(1)); check("칼리가 대답이 없으면 기다리다 알림", not r["ok"] and "대답" in r["message"] and not core._asks); core._ask_karly.__func__.__defaults__ = (10,)
    job = asyncio.create_task(core.lib_act("fav_remove", song=S(1))); await asyncio.sleep(.05); t0 = time.monotonic(); core._on_gate_event("conn", {"state": "offline"}); r = await job; check("도중에 끊기면 바로 알림", not r["ok"] and time.monotonic() - t0 < .5 and L()["state"] == "offline")
    check("끊긴 동안: 마지막 목록이 보이고, 고치기는 안 됨", len(L()["karly"]["favorites"]) == 2 and not (await core.lib_act("fav_add", "karly", song=S(8)))["ok"]); c2 = Core(asyncio.get_running_loop()); check("칼리 없이 켜도 마지막 목록이 보임", c2.snapshot()["library"]["karly"]["playlists"][0]["title"] == "겨울" and c2.snapshot()["library"]["pc"]["playlists"][0]["title"] == "여기")
    # ---- 최근에서 여러 곡 빼기와 되돌리기, 이 PC의 목록에 여러 곡
    rec = core.recent; now = int(time.time()); rec.rows = [{"url": Y(i), "title": f"곡 {i}", "artist": "", "duration_ms": 0, "thumb": "", "at": now - 100 + i} for i in range(50)]; before = list(rec.rows); saves = []; keep = rec._save; rec._save = lambda: saves.append(1) or keep()
    r = await core.lib_bulk("recent_remove", [S(i) for i in range(10, 50)] + [{"url": "https://youtu.be/v0000000000", "title": "같은 곡"}]); check("최근: 여러 곡을 빼고 저장은 한 번", r["ok"] and [x["title"] for x in rec.rows] == [f"곡 {i}" for i in range(1, 10)] and len(saves) == 1 and len(L()["recent"]) == 9, r)
    rec.add(Track("새 곡", kind="web", page_url=Y(900))); rec.add(Track("곡 20", kind="web", page_url=Y(20))); r = await core.lib_undo(); check("되돌리기: 제자리로, 그 사이 들은 곡은 맨 위에", r["ok"] and [x["url"] for x in rec.rows[-2:]] == [Y(900), Y(20)] and len(rec.rows) == 50 and [x["url"] for x in rec.rows[:18]] == [x["url"] for x in before[1:19]] and rec.rows[0] is before[1])
    check("한 번만 되돌림", not (await core.lib_undo())["ok"]); rec._save = lambda: False; r = await core.lib_bulk("recent_remove", [S(5)]); check("저장이 안 되면 그대로 두고 알림", not r["ok"] and "저장" in r["message"] and Y(5) in {x["url"] for x in rec.rows} and not (await core.lib_undo())["ok"]); rec._save = keep
    big = [S(i) for i in range(1000, 1150)]; pl = core.pc_lists.act("pl_create", {"title": "많이"}); r = await core.lib_bulk("pl_add", big, "pc", pl); r2 = await core.lib_bulk("pl_add", [S(i) for i in range(1100, 1250)], "pc", pl)
    check("이 PC의 플레이리스트: 200곡까지, 못 담은 수를 알림", r["added"] == 150 and r2["added"] == 50 and r2["already"] == 50 and r2["left"] == 50 and "200곡까지" in r2["message"] and len(PCLists()._get(pl)["songs"]) == 200, r2)
    f1 = os.path.join(core.pc_lists.path.parent, "내파일.mp3"); r = await core.lib_bulk("pl_add", [{"path": f1, "title": "파일"}] + [S(i) for i in range(2000, 2230)], "pc", core.pc_lists.act("pl_create", {"title": "아주 많이"})); check("한 번에 200곡을 넘으면 넘은 수도 알림", r["added"] == 200 and r["left"] == 31 and "31곡은 못" in r["message"], r)
    core.lib_state = "ok"; r = await core.lib_bulk("fav_add", [{"path": f1, "title": "파일"}], "karly"); check("칼리 목록에는 내 PC 파일을 못 담는다고 알림", not r["ok"] and r["left"] == 1 and r["already"] == 0 and "이 PC에서만" in r["message"], r); core.lib_state = "offline"
    # ---- 즐겨찾기는 500곡까지: 200곡에서 안 자르고, 다 차면 더 담기만 거절
    path = core.pc_lists.path; keep_file = path.read_bytes(); fill = lambda n: path.write_text(json.dumps({"favorites": [S(i) for i in range(n)], "playlists": [{"id": "p", "title": "하나", "songs": [S(i) for i in range(250)]}]}), encoding="utf-8")
    left = lambda: [len(PCLists().favorites), len(json.loads(path.read_text(encoding="utf-8"))["favorites"])]
    fill(500); PCLists().act("fav_remove", {"song": S(3)}); check("즐겨찾기 500곡을 읽고 한 곡만 뺌", left() == [499, 499]); fill(500); x = PCLists(); x.act("pl_edit", {"pl": "p", "title": "둘"}); check("다른 목록을 고쳐도 500곡 그대로", left() == [500, 500] and len(x._get("p")["songs"]) == 200)
    fill(500); x = PCLists()
    try: x.act("fav_add", {"song": S(900)}); full = ""
    except ValueError as e: full = str(e)
    check("500곡이 차면 더 담기만 거절", "500곡까지" in full and x.add_many([S(900), S(1), S(901)]) == (0, 1, 2) and left() == [500, 500]); fill(520); check("501곡째부터는 자름", len(PCLists().favorites) == 500); path.write_bytes(keep_file)
    check("없는 목록, 이상한 부탁", not (await core.lib_bulk("pl_add", big, "pc", "없음"))["ok"] and not (await core.lib_bulk("pl_delete", big, "pc", pl))["ok"] and not (await core.lib_bulk("fav_add", [{"url": "x"}]))["ok"] and not (await core.lib_bulk("fav_add", None))["ok"]); core.pc_lists.act("pl_delete", {"pl": pl})
    r = await core.lib_bulk("fav_add", [S(8), S(7)], "karly"); check("끊긴 동안: 칼리의 목록에는 못 담고 까닭을 알림", not r["ok"] and "연결" in r["message"] and "2곡은 못" in r["message"], r)
    async def out(): return True
    core.gate.logout = out; core.gate.reconnect = lambda: None; await core.logout(); check("로그아웃하면 칼리 목록은 지우고 이 PC의 것은 남김", L()["state"] == "login" and L()["karly"]["favorites"] == [] and not RemoteCopy().have and len(L()["pc"]["favorites"]) == 2)
    core._tick.cancel(); core.presence.shutdown()
    t = Track("담은 이름", kind="web", page_url="https://open.spotify.com/track/abcdefghijk"); media.from_web = lambda q, typed=True: Track("진짜 제목", "가수", kind="web", page_url=Y(77), src="s", fmt="OPUS", duration_ms=9000, found_at=time.time()); media.refresh(t)
    check("스포티파이로 담은 곡은 틀 때 유튜브 주소로 바뀜", t.page_url == Y(77) and t.title == "진짜 제목" and t.duration_ms == 9000 and t.src == "s")
    cleanup.wipe(remote_logout=False); check("모두 지우면 목록 파일도 안 남음", not paths.data_dir().exists() and not paths.cache_dir().exists())


pc(); asyncio.run(app()); print("모두 통과")
