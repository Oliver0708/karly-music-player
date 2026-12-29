"""음악 고르기에서 여러 곡 빼기와 되돌리기(lib_bulk의 GO_OUT, lib_undo), 카드로 보는 자리의 저장. 칼리 자리에는 한 곡씩만 받는 가짜."""
import asyncio, json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import core as kcore
from karly_app.core import Core
from karly_app.library import PCLists, same
from karly_app.media import Track
from karly_app.plays import Plays
from karly_app.settings import DEFAULTS, Settings


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
Y = lambda i: f"https://www.youtube.com/watch?v=v{i:010d}"
S = lambda i, **k: {"url": Y(i), "title": f"곡 {i}", **k}
F = {"path": os.path.join(H, "내 노래.wav"), "title": "내 노래"}


async def main():
    loop = asyncio.get_running_loop(); core = Core(loop); kcore.BULK_GAP_S = .005; core._ask_karly.__func__.__defaults__ = (.2,); seen = []; emit = core.emit; core.emit = lambda k, d: (seen.append((k, d)), emit(k, d))[1]
    favs, lists, asked, how = [S(i) for i in range(4)], [{"id": "7", "title": "겨울", "songs": [S(1), S(2), S(3), S(2)]}], [], {"fail": None}
    def answer(p):
        op, s = p["op"], {k: p.get(k) for k in ("url", "title")}; box = favs if op.startswith("fav") else next((x["songs"] for x in lists if x["id"] == p.get("pl")), [])
        if how["fail"] and op != "home" and how["fail"](op): return {"ok": False, "reason": "refused_all", "message": "지금은 안 돼요."}
        if op.endswith("_remove"): box[:] = [x for x in box if not same(x, s)]
        elif op.endswith("_add"): box.append(s)
        return json.loads(json.dumps({"ok": True, "favorites": favs, "playlists": lists, "history": [], "picks": {"items": [], "note": ""}, "genres": []}))
    async def send(p):
        if p["type"] == "lib": asked.append(p["op"]); loop.call_later(.003, core._on_gate_msg, {"type": "lib", "id": p["id"], **answer(p)})
        return True
    core.gate.send = send; core.vault.set("t"); core._on_gate_event("hello", {"features": ["library"], "guilds": [{"id": "5", "name": "서버"}]}); await asyncio.sleep(.1)
    pc = core.pc_lists; names = lambda l: [x["title"] for x in l]; karly = lambda: names(core.remote.data["favorites"])
    # ---- 즐겨찾기: 칼리와 이 PC에 나뉘어 있어도 한 번에
    for i in (10, 11, 12, 13): pc.act("fav_add", {"song": S(i)})
    pc.act("fav_add", {"song": F}); pc.act("fav_add", {"song": S(1)}); asked.clear(); seen.clear(); r = await core.lib_bulk("fav_remove", [S(1), S(2), S(11), S(13), F])
    check("즐겨찾기: 양쪽에서 한 번에 빠짐", r["ok"] and r["n"] == 5 and not r["left"] and karly() == ["곡 0", "곡 3"] and names(core.pc_lists.favorites) == ["곡 10", "곡 12"] and asked == ["fav_remove"] * 2, r)
    check("몇 곡째인지 알리고, 저장도 됨", [d for k, d in seen if k == "bulk"][-1] == {"done": 2, "total": 2, "out": True} and names(PCLists().favorites) == ["곡 10", "곡 12"])
    pc.act("fav_add", {"song": S(20)}); u = await core.lib_undo(r["undo"]); check("되돌리기: 이 PC의 곡은 있던 자리로, 칼리의 곡은 맨 끝에", u["ok"] and "맨 끝" in u["message"] and names(core.pc_lists.favorites) == ["곡 10", "곡 11", "곡 12", "곡 13", "내 노래", "곡 1", "곡 20"] and karly() == ["곡 0", "곡 3", "곡 1", "곡 2"], (u, names(core.pc_lists.favorites), karly()))
    check("한 번만 되돌림", not (await core.lib_undo(r["undo"]))["ok"])
    r = await core.lib_bulk("fav_remove", [S(10)]); r2 = await core.lib_bulk("fav_remove", [S(12)]); u = await core.lib_undo(r["undo"]); check("그 뒤에 또 뺐으면 엉뚱한 곡을 되돌리지 않음", not u["ok"] and "곡 10" not in names(pc.favorites) and "곡 12" not in names(pc.favorites), u)
    r3 = await core.lib_bulk("fav_remove", [S(12)]); check("이미 없는 곡이면 앞에 뺀 것을 그대로 되돌릴 수 있음", r3["ok"] and r3["n"] == 0 and (await core.lib_undo(r2["undo"]))["ok"] and "곡 12" in names(pc.favorites), r3)
    n = []; how["fail"] = lambda op: n.append(1) or len(n) > 1; r = await core.lib_bulk("fav_remove", [S(0), S(3), S(1), S(12)]); how["fail"] = None
    check("칼리가 도중에 안 되면 뺀 수와 못 뺀 수를 말함", r["ok"] and r["n"] == 2 and r["left"] == 2 and "안 돼요" in r["why"] and karly() == ["곡 3", "곡 1", "곡 2"], (r, karly())); await core.lib_undo(r["undo"]); check("된 것만 되돌림", karly() == ["곡 3", "곡 1", "곡 2", "곡 0"] and "곡 12" in names(pc.favorites), karly())
    core.lib_state = "offline"; r = await core.lib_bulk("fav_remove", [S(3)]); check("끊긴 동안 칼리의 곡은 못 빼고 까닭을 말함", not r["ok"] and "연결" in r["message"] and "곡 3" in karly(), r); core.lib_state = "ok"
    # ---- 플레이리스트: 칼리의 것과 이 PC의 것
    r = await core.lib_bulk("pl_remove", [S(2), S(3)], "karly", "7"); check("칼리의 플레이리스트", r["ok"] and r["n"] == 2 and names(core.remote.data["playlists"][0]["songs"]) == ["곡 1"], r); u = await core.lib_undo(r["undo"]); check("되돌리면 그 차례대로 맨 끝에", u["ok"] and names(core.remote.data["playlists"][0]["songs"]) == ["곡 1", "곡 2", "곡 3"], u)
    p = pc.act("pl_create", {"title": "여름"}); pc.add_many([S(i) for i in range(30, 40)], p); L = lambda: names(core.pc_lists._get(p)["songs"]); r = await core.lib_bulk("pl_remove", [S(39), S(31), S(35)], "pc", p); check("이 PC의 플레이리스트", r["n"] == 3 and len(L()) == 7)
    u = await core.lib_undo(r["undo"]); check("되돌리면 모두 있던 자리로", u == {"ok": True, "message": "되돌렸어요."} and L() == [f"곡 {i}" for i in range(30, 40)], (u, L()))
    r = await core.lib_bulk("pl_remove", [S(30)], "pc", p); pc.act("pl_delete", {"pl": p}); u = await core.lib_undo(r["undo"]); check("그사이 목록을 지웠으면 까닭을 말함", not u["ok"] and "플레이리스트가 없어요" in u["message"], u); check("없는 목록", not (await core.lib_bulk("pl_remove", [S(30)], "pc", p))["ok"])
    save, core.pc_lists._save = core.pc_lists._save, lambda: (_ for _ in ()).throw(OSError()); r = await core.lib_bulk("fav_remove", [S(11)], "pc"); check("저장이 안 되면 그대로 두고 알림", not r["ok"] and "저장" in r["message"] and "곡 11" in names(core.pc_lists.favorites), r)
    core.pc_lists.add_many([S(i) for i in range(1000, 1400)]); r = await core.lib_bulk("fav_remove", [S(i) for i in range(1000, 1400)]); check("400곡도 한 번에", r["n"] == 400 and not any("곡 1000" == x for x in names(core.pc_lists.favorites)), r["n"]); check("400곡 되돌리기", (await core.lib_undo(r["undo"]))["ok"] and len([x for x in names(core.pc_lists.favorites) if len(x) == 6]) == 400)
    # ---- 추천곡(횟수)과 장르
    q = core.plays
    for i in range(5): q._put({**S(i), "n": 10 - i, "g": "K-Pop"})
    top = lambda: names(q.public()["top"]); r = await core.lib_bulk("top_remove", [S(0), S(2)]); check("추천곡에서 여러 곡", r["n"] == 2 and top() == ["곡 1", "곡 3", "곡 4"], top()); q.rows["v0000000002"]["n"] += 1; await core.lib_undo(r["undo"]); check("되돌리면 횟수도, 그사이 들은 것은 더해서", top() == ["곡 0", "곡 1", "곡 2", "곡 3", "곡 4"] and q.rows["v0000000002"]["n"] == 9, top())
    songs = lambda: sum((names(g["songs"]) for g in q.public()["genres"]), []); r = await core.lib_bulk("genre_remove", [S(1), S(3)]); check("장르에서 여러 곡, 추천곡에는 남음", sorted(songs()) == ["곡 0", "곡 2", "곡 4"] and len(top()) == 5, songs()); await core.lib_undo(r["undo"]); check("장르 되돌리기, 파일에도", len(songs()) == 5 and len(Plays().rows) == 5 and not any(x["out"] for x in Plays().rows.values()))
    keep = q.save; q.save = lambda: False; r = await core.lib_bulk("top_remove", [S(0)]); check("저장이 안 되면 횟수 그대로", not r["ok"] and top()[0] == "곡 0"); q.save = keep
    # ---- 최근도 같은 길로
    for i in range(60, 66): core.recent.add(Track(f"곡 {i}", kind="web", page_url=Y(i)))
    r = await core.lib_bulk("recent_remove", [S(61), S(63)]); check("최근", r["n"] == 2 and names(core.recent.rows) == ["곡 60", "곡 62", "곡 64", "곡 65"], r); check("최근 되돌리기", (await core.lib_undo(r["undo"]))["ok"] and len(core.recent.rows) == 6)
    # ---- 우다다: 같은 부탁이 한꺼번에 와도 한 번만 빠지고, 되돌리면 다 돌아옴
    was = karly(); rs = await asyncio.gather(*(core.lib_bulk("fav_remove", [S(3), S(1)]) for _ in range(6))); good = [r for r in rs if r.get("undo")]; check("한꺼번에 여섯 번", len(good) == 1 and "곡 3" not in karly(), rs); await core.lib_undo(good[0]["undo"]); check("그래도 다 돌아옴", sorted(karly()) == sorted(was), karly())
    # ---- 카드로 볼 자리
    ok = lambda ch: core.set_look(ch)["ok"]; check("아는 자리만, 한 번씩", ok({"pick_cards": "fav,pl_in,fav,-chart,<x>,genre"}) and core.settings.get("pick_cards") == "fav,pl_in,genre", core.settings.get("pick_cards"))
    check("최근의 모양", ok({"recent_view": "covers"}) and not ok({"recent_view": "x"}) and Settings().get("recent_view") == "covers" and Settings().get("pick_cards") == "fav,pl_in,genre"); check("처음에는 모두 지금처럼 목록", DEFAULTS["pick_cards"] == "")
    print("모두 통과")

asyncio.run(main())
