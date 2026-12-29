"""플레이리스트의 분위기: 저장과 한도, 사진, 이상한 값, 목록을 지우면 같이 없어지는지, 곡에 붙는 목록의 이름, 앱을 지우면 남는 것이 없는지."""
import asyncio, json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import moods, paths
from karly_app.core import Core
from karly_app.moods import Moods, home_ok
from karly_app.server import UIServer


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
D = paths.data_dir(); D.mkdir(parents=True, exist_ok=True); JPG = b"\xff\xd8\xff" + b"1" * 50 + b"\xff\xd9"; m, A = Moods(), "pc|abc-1"
check("목록의 이름", home_ok(A) == A and home_ok("karly|123") and not any(home_ok(x) for x in ("", None, 3, "x|1", "pc|", "pc|../../x", "pc|a b", "pc|" + "a" * 99, "pc|a\n")))
check("색을 정하면 남음", m.set(A, bg="#1b2a41") and m.set(A, accent="#f472b6") and Moods().public() == {A: {"bg": "#1b2a41", "accent": "#f472b6", "pic": "", "own": False, "shade": 0.7}}, Moods().public())
check("이상한 값은 아무것도 안 바꿈", not any(m.set(A, **x) for x in ({"bg": "red"}, {"bg": "cover"}, {"accent": "url(x)"}, {"accent": 3}, {"own": True}, {"own": "예"})) and not m.set("../x", bg="#000000") and m.public()[A]["bg"] == "#1b2a41"); check("모두 풀면 줄이 없어짐", m.set(A, bg="") and m.set(A, accent="") and m.public() == {})
check("사진: 첫 곡의 커버는 배경으로", m.picture(A, JPG, .5, False) and m.public()[A]["bg"] == "cover" and not m.public()[A]["own"] and m.pic(A).read_bytes() == JPG); check("배경을 색으로 바꾸면 안 쓰는 사진은 지움", m.set(A, bg="#000000") and not m.pic(A).exists() and not m.public()[A]["pic"])
check("내 사진: 커버로만 써도 남음", m.set(A, bg="") and m.picture(A, JPG, 9, True) and m.public()[A] == {**m.public()[A], "bg": "", "own": True, "shade": 1.0} and m.set(A, bg="cover") and len(Moods().public()) == 1); check("사진이 아니거나 큰 것은 거절", not m.picture(A, b"hello", .5, True) and not m.picture(A, b"\xff\xd8\xff" + b"1" * 700_000 + b"\xff\xd9", .5, True))
(D / "list-0000.jpg").write_bytes(JPG); saved = json.loads((D / "list_looks.json").read_text()); (D / "list_looks.json").write_text(json.dumps({**saved, "x": 1, "pc|q": {"bg": "cover"}, "pc|w": {"bg": "url(x)", "accent": "#00ff00", "shade": "9", "used": None}, "pc|e": []})); n = Moods()
check("깨진 줄은 버리고, 사진이 없으면 배경도 없음, 주인 없는 사진은 지움", set(n.rows) == {A, "pc|w"} and n.rows["pc|w"]["bg"] == "" and not (D / "list-0000.jpg").exists(), n.rows); (D / "list_looks.json").write_text("깨짐"); check("파일이 깨져도 켜짐", Moods().rows == {})
m = Moods(); m.picture("pc|old", JPG, .5, True); m.rows["pc|old"]["used"] = 1
for i in range(50): m.set(f"karly|{i}", bg="#101010")
check("50개까지, 가장 오래 안 쓴 것부터 사진도 같이", len(m.rows) == 50 and "pc|old" not in m.rows and not m.pic("pc|old").exists()); check("빼기", m.drop("karly|3") and not m.drop("karly|3")); m.rows["karly|4"]["used"] = 1; m.used("karly|4"); check("들으면 쓴 때를 적음", Moods().rows["karly|4"]["used"] > 1e9)
for k in list(m.rows): m.drop(k)


async def app():
    core = Core(asyncio.get_running_loop()); seen = []
    async def sub(x): seen.append(x["kind"])
    core.subscribers.add(sub); got = []
    async def add(tracks, now, first=False): got.extend(tracks)
    core._add = add; song = {"url": "https://www.youtube.com/watch?v=abcdefghijk", "title": "가", "artist": "나"}
    await core.lib_play([song], "play", "pc|1"); await core.lib_play([song], "queue"); await core.lib_play([song], "queue", "<b>"); await asyncio.sleep(.02); check("곡에 어느 목록에서 왔는지 붙음, 이상한 이름은 빈 글", [t.home for t in got] == ["pc|1", "", ""] and got[0].public()["home"] == "pc|1")
    made = await core.lib_act("pl_create", "pc", title="바다"); home = f"pc|{made['created']}"; check("정하기", core.mood_set(home, "#1b2a41")["ok"] and core.snapshot()["moods"][home]["bg"] == "#1b2a41" and not core.mood_set(home, "빨강")["ok"])
    core.mood_picture(home, JPG, .5, True); p = core.moods.pic(home); await core.lib_act("pl_delete", "pc", pl=made["created"]); check("목록을 지우면 분위기도 사진도", home not in core.moods.rows and not p.exists())
    core.mood_picture("pc|z", JPG, .5, True); core.set_look({"moods": False}); check("끄는 스위치", core.settings.get("moods") is False and not core.set_look({"moods": "x"})["ok"]); await asyncio.sleep(.05); check("화면에 알림", "moods" in seen)
    import aiohttp
    ui = UIServer(core); await ui.start(); core.access.state = "ok"
    async with aiohttp.ClientSession(headers={"X-Karly-Key": ui.key}) as h:
        base = f"http://127.0.0.1:{ui.port}/mood"
        async with h.post(f"{base}?home=pc|r&shade=nan&own=1", data=JPG) as r: check("화면이 보낸 사진을 받음", (await r.json())["ok"] and core.moods.rows["pc|r"]["shade"] == 0.7)
        async with h.get(f"{base}?home=pc|r") as r: check("화면이 사진을 읽음", r.status == 200 and await r.read() == JPG)
        async with h.get(f"{base}?home=pc|../x") as r: check("없는 목록", r.status == 404)
    await ui.stop()
    from karly_app import cleanup
    await core.shutdown(); await asyncio.to_thread(cleanup.wipe, False); check("앱을 지우면 없음", not D.exists())
asyncio.run(app()); print("모두 통과")
