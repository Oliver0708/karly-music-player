"""하트(즐겨찾기): 칼리에 20곡까지, 꽉 찼거나 끊겼거나 칼리가 못 받는 곡은 이 PC에. 옮기기, 여러 번 누르기, 늦은 대답. 칼리 자리에는 20곡에서 거절하는 가짜."""
import asyncio, json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import core as kcore
from karly_app.core import Core
from karly_app.library import PCLists, same


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
Y = lambda i: f"https://www.youtube.com/watch?v=v{i:010d}"
S = lambda i, **k: {"url": Y(i), "title": f"곡 {i}", **k}
F = {"path": os.path.join(H, "내 노래.wav"), "title": "내 노래"}


async def app():
    loop = asyncio.get_running_loop(); core = Core(loop); kcore.BULK_GAP_S = .01; core._ask_karly.__func__.__defaults__ = (.3,)
    there, asked, how = [], [], {"late": 0, "mute": set()}          # there: 칼리에 있는 즐겨찾기
    def answer(p):
        op, s = p["op"], {k: p.get(k) for k in ("url", "title")}
        if op == "fav_add":
            if "bandcamp" in s["url"]: return {"ok": False, "reason": "bad_link", "message": "담을 수 없는 링크"}
            if any(same(x, s) for x in there): return {"ok": False, "reason": "duplicate", "message": "이미 즐겨찾기에 있어요."}
            if len(there) >= 20: return {"ok": False, "reason": "full", "message": "즐겨찾기는 20곡까지예요."}
            there.append(s)
        elif op == "fav_remove": there[:] = [x for x in there if not same(x, s)]
        return {"ok": True, "favorites": list(there), **({"playlists": [], "history": [], "picks": {"items": [], "note": ""}, "genres": []} if op == "home" else {})}
    async def send(p):
        if p["type"] != "lib": return True
        asked.append(p["op"]); a = answer(p)
        if p["op"] not in how["mute"]: loop.call_later(.01 + how["late"], core._on_gate_msg, {"type": "lib", "id": p["id"], **a})
        return True
    core.gate.send = send; core.vault.set("t"); K = lambda: len(core.remote.data["favorites"]); P = lambda: [x["title"] for x in core.pc_lists.favorites]; put = lambda s, w="": core.lib_act("fav_add", w, song=s)
    r = await put(S(500)); check("로그인 전에는 이 PC에", r["ok"] and r["where"] == "pc" and P() == ["곡 500"]); await core.lib_act("fav_remove", "pc", song=S(500))
    core._on_gate_event("hello", {"features": ["library"], "guilds": [{"id": "5", "name": "서버"}]}); await asyncio.sleep(.1)
    for i in range(20): r = await put(S(i))
    check("20곡까지는 칼리에", r["where"] == "karly" and K() == len(there) == 20 and P() == [])
    r = await put(S(20)); r2 = await put(S(21)); check("21번째부터 이 PC에, 말은 처음 한 번만", r["ok"] and r["where"] == "pc" and r.get("full") and r2["ok"] and "full" not in r2 and P() == ["곡 20", "곡 21"], (r, r2))
    r = await put(S(21)); check("칼리가 꽉 찬 채 있는 곡을 또 담으면 한 번만", not r["ok"] and "이미" in r["message"] and P() == ["곡 20", "곡 21"])
    r = await core.lib_act("fav_move", "karly", song=S(20)); check("꽉 찼으면 옮기지 않고 알림, 잃지 않음", not r["ok"] and "먼저" in r["message"] and "곡 20" in P() and K() == 20, r)
    r = await core.lib_act("fav_move", "pc", song=S(3)); check("이 PC로 옮기기", r["ok"] and r["where"] == "pc" and K() == 19 and "곡 3" in P())
    r = await core.lib_act("fav_move", "karly", song=S(20)); check("빈자리에는 고른 곡만 올라감", r["ok"] and K() == 20 and any(same(x, S(20)) for x in there) and P() == ["곡 21", "곡 3"], P())
    r = await core.lib_act("fav_move", "바깥", song=S(20)); check("모르는 자리로는 안 옮김", not r["ok"] and K() == 20)
    await core.lib_act("fav_remove", "karly", song=S(5)); r = await put(F); r2 = await put({"url": "https://a.bandcamp.com/track/x", "title": "밴드"}); check("내 PC 파일과 칼리가 못 받는 링크는 이 PC에, 말 없이", r["where"] == r2["where"] == "pc" and "full" not in r2 and K() == 19 and {"내 노래", "밴드"} <= set(P()))
    # ---- 빠르게 여러 번, 대답이 늦을 때
    how["late"] = .1; got = await asyncio.gather(*(put(S(30)) for _ in range(6))); how["late"] = 0
    check("대답 전에 여섯 번 눌러도 한 번만 담김", sum(r["ok"] for r in got) == 1 and sum(bool(r.get("busy")) for r in got) == 5 and sum(same(x, S(30)) for x in there) == 1 and "곡 30" not in P() and not core._favs)
    await core.lib_act("fav_remove", "karly", song=S(30)); how["mute"] = {"fav_add"}; r = await put(S(31)); check("칼리가 담고도 대답을 못 했으면 목록을 새로 받아 하트를 맞춤, 이 PC에 또 담지 않음", r["ok"] and r["where"] == "karly" and any(same(x, S(31)) for x in core.remote.data["favorites"]) and "곡 31" not in P(), r)
    how["mute"] = {"fav_add", "home"}; await core.lib_act("fav_remove", "karly", song=S(31)); r = await put(S(32)); check("그 목록도 못 받으면 담겼다고 하지 않음", not r["ok"] and "대답" in r["message"] and "곡 32" not in P()); how["mute"] = set(); await core.lib_refresh()
    there[:] = [x for x in there if not same(x, S(32))]; await core.lib_refresh(); check("디스코드에서 뺀 곡은 새로 받으면 풀림", K() == len(there) == 19, K())
    there.append(S(40)); r = await put(S(40)); check("디스코드에서 이미 담은 곡이면 담긴 것으로", r["ok"] and r["where"] == "karly" and any(same(x, S(40)) for x in core.remote.data["favorites"]) and "곡 40" not in P())
    # ---- 여러 곡 한꺼번에
    await core.lib_act("fav_remove", "karly", song=S(40)); n = len(P()); r = await core.lib_bulk("fav_add", [S(i) for i in range(100, 130)] + [S(100), S(0), F]); check("여러 곡: 칼리에 자리만큼, 나머지는 이 PC에", r["ok"] and r["added"] == 30 and r["already"] == 3 and r["left"] == 0 and K() == 20 and len(P()) == n + 29, r)
    how["mute"] = {"fav_add"}; await core.lib_act("fav_remove", "karly", song=S(0)); n = len(P()); r = await core.lib_bulk("fav_add", [S(200), S(201), S(202)]); check("여러 곡을 담다 대답이 없으면 멈추고 못 담은 수를 말함", not r["ok"] and r["left"] == 3 and len(P()) == n, r); how["mute"] = set(); await core.lib_refresh()
    # ---- 옮기는 도중에 끊김: 양쪽에 남을 뿐 잃지 않음
    how["mute"] = {"fav_remove"}; r = await core.lib_act("fav_move", "pc", song=S(7)); check("옮기는 도중 대답이 없으면 양쪽에 남음", not r["ok"] and "곡 7" in P() and any(same(x, S(7)) for x in core.remote.data["favorites"])); how["mute"] = set()
    core._on_gate_event("conn", {"state": "offline"}); r = await put(S(300)); r2 = await core.lib_act("fav_remove", "karly", song=S(8)); check("끊긴 동안: 하트는 이 PC에, 칼리의 것은 못 뺀다고 알림", r["ok"] and r["where"] == "pc" and not r2["ok"] and "연결" in r2["message"])
    # ---- 이 PC에는 500곡까지, 말없이 지우지 않음
    core.pc_lists.path.write_text(json.dumps({"favorites": [S(i) for i in range(1000, 1500)], "playlists": []}), encoding="utf-8"); core.pc_lists = PCLists(); r = await put(S(2000)); check("이 PC도 500곡이 차면 못 담는다고 알림", not r["ok"] and "500곡까지" in r["message"] and len(PCLists().favorites) == 500, r)
    async def still(i, ms=0): pass
    core.play_index = still; r = await core.lib_play([S(i) for i in range(1000, 1500)], "queue"); await asyncio.sleep(.05); check("모두 재생은 500곡까지", r["added"] == 500 and len(core.queue) == 500, r)
    core.presence.shutdown()

asyncio.run(app()); os._exit(0)
