"""내 테마: 코드가 그대로 오가고 이상한 글은 통째로 거절, 저장과 되돌리기, 사진, 꽉 찬 디스크, 깨진 파일, 지우면 남는 것이 없는지."""
import asyncio, json, os, random, re, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import paths, themes
from karly_app.core import FINE, FINE_PICK, LOOK_CHOICES, Core, fine_ok
from karly_app.themes import ABC, HEAD, Bad, Themes, make, name_ok, read


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
R = random.Random(1); hx = lambda: "#%06x" % R.randrange(1 << 24); FULL = os.environ.get("KARLY_LONG")
def a_look():
    k = R.choice([{"bg": "default"}, {"bg": "color", "color": hx()}, {"bg": "sky", "sky": R.choice(themes.SKY), "clock": R.random() < .5}]); f = {}
    if R.random() < .7: f = fine_ok({"r": R.randrange(21) * 10, "bw": R.randrange(6) / 2, "glow": R.randrange(16) * 10, "vinyl": R.choice(["", "accent", "cover", hx()]), "groove": R.choice(themes.GROOVE), "bars": R.choice(themes.BARS), "nb": R.choice(themes.NB)})
    return {**k, "accent": R.choice(["", "cover", hx()]), "shape": R.choice(themes.SHAPE), "icon": R.choice(themes.ICON), "fine": f}
def refused(s):
    try: read(s); return False
    except Bad: return True
longest = 0
for _ in range(20000 if FULL else 2500):
    n, k = name_ok("".join(R.choice("가나다밤바다 abc☆노을e\u0301") for _ in range(R.randrange(1, 30)))), a_look(); c = make(n, k); longest = max(longest, len(c)); assert read(c) == (n, k), (n, k, read(c)); assert read(f" {c[:9]}\n{c[9:]} ") == (n, k)
check("코드가 그대로 오감(줄이 나뉘어 붙여넣어져도), 가장 긴 것 124자 아래", longest <= 124, longest); check("보기의 코드", re.fullmatch(HEAD + rf"[{ABC}]+", make("밤바다", {**themes.START, "bg": "color", "color": "#0d1b2a", "accent": "#7fd1c7"})) is not None)
check("하늘, 모양, 아이콘, 세밀하게의 이름이 core와 같음", themes.SKY == LOOK_CHOICES["sky"] and set(themes.SHAPE) == set(LOOK_CHOICES["now_shape"]) and set(themes.ICON) == set(LOOK_CHOICES["app_icon"]) and set(themes.LOOKS) <= set(FINE) | set(FINE_PICK) and themes.VINYL[1:] == FINE_PICK["vinyl"] and themes.GROOVE[1:] == FINE_PICK["groove"] and themes.BARS[1:] == FINE_PICK["bars"] and themes.NB[1:] == FINE_PICK["nb"])
def fair(n, k): return n == name_ok(n) and k["bg"] in ("default", "color", "sky") and (k["bg"] != "color" or re.fullmatch("#[0-9a-f]{6}", k["color"])) and (k["bg"] != "sky" or k["sky"] in themes.SKY) and re.fullmatch("(#[0-9a-f]{6}|cover)?", k["accent"]) is not None and k["shape"] in themes.SHAPE and k["icon"] in themes.ICON and fine_ok(k["fine"]) == k["fine"] and set(k["fine"]) <= set(themes.LOOKS)
junk, ok, no = ABC + "0O1lI<>\"'&;{}()\\/:%#. \n\x00\u202e\u200b가🙂", 0, 0
for i in range(300000 if FULL else 30000):
    if i % 6 == 0:                                                       # 오타 확인까지 맞춘, 일부러 만든 코드
        b = bytes([R.randrange(32), R.randrange(16)]) + R.randbytes(R.randrange(3, 24)); n, s = int.from_bytes(b"\x01" + b + themes._crc(b).to_bytes(2, "big"), "big"), ""
        while n: n, q = divmod(n, len(ABC)); s = ABC[q] + s
        s = HEAD + s
    elif i % 3 == 0: s = HEAD + "".join(R.choice(ABC) for _ in range(R.randrange(0, 80)))
    elif i % 3 == 1: s = list(make("노을", a_look())); s[R.randrange(len(s))] = R.choice(junk); s = "".join(s)
    else: s = "".join(R.choice(junk) for _ in range(R.randrange(0, 400)))
    try: got = read(s); ok += 1; assert fair(*got), (s, got)
    except Bad: no += 1
check("망가뜨린 글: 거절하거나 정해진 값뿐", no > ok * 20, (no, ok))
check("이상한 것은 거절", all(refused(x) for x in (None, 3, "", "THEME", "THEME2-abc", HEAD, HEAD + "A" * 5000, "<script>", make("가", themes.START)[:-1], make("가", themes.START) + "A", "x" * 10 ** 6)))
try: read("THEME2-abc")
except Bad as e: check("새 버전의 코드라고 말해 줌", "새 버전" in str(e))
check("이름: 안 보이는 글자와 방향을 뒤집는 글자를 뺌", name_ok("\u202eabc\u200b\n 가  나") == "abc 가 나" and name_ok(" \n") == "이름 없는 테마" and len(name_ok("가" * 90)) == 24)

# ---- 저장
D = paths.data_dir(); D.mkdir(parents=True, exist_ok=True); st = Themes(fine_ok); JPG = b"\xff\xd8\xff" + b"1" * 50 + b"\xff\xd9"
a = st.add("밤바다", {**themes.START, "bg": "color", "color": "#0d1b2a"}); b = st.add("밤바다", themes.START); check("같은 이름이면 뒤에 2", b["name"] == "밤바다 2" and [r["name"] for r in Themes(fine_ok).rows] == ["밤바다", "밤바다 2"])
st.rename(b["id"], "밤바다"); check("이름을 바꿔도 겹치지 않음, 제 이름 그대로는 됨", st.get(b["id"])["name"] == "밤바다 2" and (st.rename(a["id"], "밤바다"), a["name"])[1] == "밤바다" and (st.rename(a["id"], "\n"), a["name"])[1] == "밤바다")
st.drop(a["id"]); check("지우고 되돌리면 제자리", [r["id"] for r in st.rows] == [b["id"]] and st.undrop() and st.rows[0]["id"] == a["id"] and not st.undrop() and len(Themes(fine_ok).rows) == 2)
for i in range(10): st.add(f"테마 {i}", themes.START)
try: st.add("하나 더", themes.START); check("12개까지", False)
except Bad as e: check("12개까지", "12개" in str(e) and len(st.rows) == 12)
(D / "themes.json").write_text(json.dumps([{"id": "../../x1", "look": {}}, 3, None, {"id": "aaaaaaaa", "name": 7, "look": {"bg": "color", "color": "red;x", "accent": "<b>", "shape": 3, "icon": [], "fine": {"r": 9e9, "bars": "dots"}}}, {"id": "bbbbbbbb", "name": "사진이 없는 것", "look": {"bg": "image"}}, {"id": "cccccccc"}])); (D / "theme-dddddddd.jpg").write_bytes(JPG)
rows = Themes(fine_ok).rows; check("깨진 줄은 버리고 이상한 값은 처음 값으로, 주인 없는 사진은 지움", [(r["id"], r["look"]) for r in rows] == [("aaaaaaaa", {**themes.START, "bg": "color", "color": "#14141c", "fine": {"bars": "dots"}})] and not list(D.glob("theme-*.jpg")), rows)
(D / "themes.json").write_text("깨진 파일"); check("파일이 깨져도 켜짐", Themes(fine_ok).rows == [])


async def app():
    core = Core(asyncio.get_running_loop()); s = core.settings; seen = []
    async def sub(m): seen.append(m["kind"])
    core.subscribers.add(sub); check("처음 모양이 쓰는 중", core.public_settings()["theme"] == "start" and core.snapshot()["themes"] == [])
    core.set_look({"accent": "#38bdf8"}); core.theme_use("start"); check("배경색을 한 번도 안 고른 사람도 되돌아감", s.get("accent") == "" and core.theme_undo()["ok"] and s.get("accent") == "#38bdf8"); core.set_look({"accent": ""})
    core.set_look({"bg_mode": "color", "bg_color": "#f3efe4", "accent": "#38bdf8", "fine": {"r": 180, "row": 56, "speed": 2}, "title_size": "xl", "motion": "off", "menu": "library,now"}); one = core.theme_save("크림"); check("저장하면 쓰는 중", one["ok"] and core.public_settings()["theme"] == one["id"])
    k = core.themes.get(one["id"])["look"]; check("줄 간격, 빠르기, 글자 크기는 테마에 없음", k["fine"] == {"r": 180} and set(k) == {"bg", "color", "accent", "shape", "icon", "fine"})
    r = core.theme_use("start"); check("처음 모양: 글자 크기, 움직임, 줄 간격, 메뉴는 그대로", r["ok"] and s.get("bg_mode") == "default" and s.get("accent") == "" and s.get("fine") == {"row": 56, "speed": 2} and s.get("title_size") == "xl" and s.get("motion") == "off" and s.get("menu") == "library,now" and core.public_settings()["theme"] == "start")
    check("되돌리기는 한 번", core.theme_undo()["ok"] and core.public_settings()["theme"] == one["id"] and s.get("fine") == {"r": 180, "row": 56, "speed": 2} and not core.theme_undo()["ok"])
    # 사진
    core.set_background(JPG, .5); core.set_look({"bg_blur": True}); two = core.theme_save("바다 사진"); pic = core.themes.pic(two["id"]); check("사진 테마는 사진을 한 장 더 둠", pic.read_bytes() == JPG and core.public_settings()["theme"] == two["id"])
    other = JPG.replace(b"1", b"2"); core.set_background(other, .8); check("사진이 바뀌면 다른 모습", core.public_settings()["theme"] == ""); core.theme_use(two["id"]); bg = D / "background.jpg"; check("쓰면 그 사진과 어둠과 흐림으로", bg.read_bytes() == JPG and s.get("bg_shade") == .5 and s.get("bg_blur") is True and core.public_settings()["theme"] == two["id"])
    core.theme_undo(); check("되돌리면 저장 안 한 사진도 돌아옴", bg.read_bytes() == other and s.get("bg_shade") == .8 and core.background_path()); core.clear_background(); core.theme_use(two["id"]); check("사진을 뺀 뒤에도 쓸 수 있음", bg.read_bytes() == JPG and s.get("bg_mode") == "image"); core.theme_undo(); check("전에 사진이 없었으면 기본으로", s.get("bg_mode") == "default" and not s.get("bg_image"))
    real = themes.shutil.copyfile
    def full(a, b): Path(b).write_bytes(b"\xff"); raise OSError(28, "꽉 참")
    before = dict(s.values); themes.shutil.copyfile = full; r = core.theme_use(two["id"]); check("디스크가 꽉 차면 화면은 그대로, 말로 알림", not r["ok"] and r["message"] and s.values == before and not list(D.glob("*.part"))); core.set_look({"bg_mode": "sky", "sky": "noon"}); check("사진이 아닌 테마는 됨", core.theme_save("하늘")["ok"]); themes.shutil.copyfile = real
    # 코드
    c = core.theme_code(one["id"]); check("코드로 주고받기", core.theme_read(c["code"])["look"] == k and not c["photo"]); r = core.theme_add(c["code"], True); check("받아서 쓰기: 같은 이름이면 2, 받은 것 표시", r["ok"] and r["name"] == "크림 2" and core.themes.get(r["id"])["given"] and s.get("bg_color") == "#f3efe4")
    c = core.theme_code(two["id"], color="#123456"); check("사진 테마의 코드에는 비슷한 색만", c["photo"] and core.theme_read(c["code"])["look"]["color"] == "#123456"); check("지금 모습도 코드로", core.theme_read(core.theme_code("", "아무 이름")["code"])["name"] == "아무 이름"); n = len(core.themes.rows); check("이상한 코드는 저장 안 함", not core.theme_add("THEME1-zz", True)["ok"] and len(core.themes.rows) == n)
    core.theme_drop(two["id"]); check("지우면 사진도, 되돌리면 사진도", not pic.exists() and core.theme_undrop()["ok"] and pic.read_bytes() == JPG); core.theme_drop(two["id"]); check("다시 켜면 되돌리기에 쓰던 사진도 없음", (Themes(fine_ok), list(D.glob("theme-*.jpg")))[1] == [])
    check("없는 테마", not any(f("zz")["ok"] for f in (core.theme_use, core.theme_drop, core.theme_edit))); await asyncio.sleep(.05); check("화면에 알림", "themes" in seen and "settings" in seen)
    from karly_app import cleanup
    await core.shutdown(); await asyncio.to_thread(cleanup.wipe, False); check("앱을 지우면 테마도 없음", not D.exists())
asyncio.run(app()); print("모두 통과")
