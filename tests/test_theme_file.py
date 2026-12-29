"""테마 파일(.marutheme): 사진까지 그대로 오가는지, 남이 만든 깨진·큰·나쁜 파일은 통째로 거절하는지, 저장할 자리와 이름, 연타, 꽉 찬 디스크, 남는 것이 없는지."""
import asyncio, base64, hashlib, json, os, random, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import aiohttp
from karly_app import paths, themes
from karly_app.core import Core
from karly_app.server import UIServer
from karly_app.themes import EXT, FILE_MAX, MARK, PIC_MAX, Bad, clean_jpg, file_name, make, make_file, open_file


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
R = random.Random(7); FULL = os.environ.get("KARLY_LONG")
seg = lambda kind, body: bytes([0xFF, kind]) + (len(body) + 2).to_bytes(2, "big") + body
sof = lambda w, h, kind=0xC0, n=3, bits=8: seg(kind, bytes([bits]) + h.to_bytes(2, "big") + w.to_bytes(2, "big") + bytes([n]) + b"\x01\x11\x00" * n)
SCAN = seg(0xDA, b"\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00")
def jpg(w=1920, h=1080, body=b"\x12\x34\xff\x00\x56\xff\xd0\x78", scans=1, extra=b"", **k): return b"\xff\xd8" + extra + seg(0xDB, b"\0" * 65) + sof(w, h, **k) + seg(0xC4, b"\0" * 20) + (SCAN + body) * scans + b"\xff\xd9"
def bad_pic(b):
    try: clean_jpg(b); return False
    except ValueError: return True
def why(b):
    try: open_file(b); return ""
    except Bad as e: return str(e)
def pack(code: bytes, pic: bytes, blur=0, ver=1, n=None, m=None, tail=b""):                       # 오타 확인까지 맞춘, 일부러 만든 파일
    b = MARK + bytes([ver, blur, len(code) if n is None else n]) + (len(pic) if m is None else m).to_bytes(4, "big") + code + pic + tail; return b + hashlib.sha256(b).digest()

# ---- 사진의 틀
P = jpg(); check("보통 사진은 그대로", clean_jpg(P) == P and clean_jpg(jpg(scans=9, kind=0xC2)) and clean_jpg(jpg(1, 1, n=1)))
GPS = seg(0xE1, b"Exif\0\0" + b"N37.5665 E126.9780"); note = seg(0xFE, b"my home"); more = jpg(extra=seg(0xE0, b"JFIF\0" + b"\0" * 9) + GPS + seg(0xE2, b"ICC") + seg(0xED, b"8BIM") + note)
check("찍은 곳, 덧붙은 글은 빠지고 그림은 그대로", clean_jpg(more) == P and b"37.5665" not in clean_jpg(more) and b"home" not in clean_jpg(more))
check("너무 큰 그림, 0인 그림, 이상한 색은 거절", all(bad_pic(x) for x in (jpg(1921, 100), jpg(100, 1921), jpg(65535, 65535), jpg(0, 5), jpg(5, 0), jpg(n=4), jpg(n=2), jpg(bits=12), jpg(kind=0xC3), jpg(kind=0xC9))))
check("사진이 아닌 것", all(bad_pic(x) for x in (b"", b"\xff\xd8", b"\x89PNG\r\n\x1a\n" + b"0" * 99, b"GIF89a" + b"0" * 99, b"RIFF0000WEBP", b"<svg onload=alert(1)>", b"MZ" + b"0" * 99, b"PK\3\4")))
check("앞뒤에 붙인 것, 두 장, 잘린 것", all(bad_pic(x) for x in (P + b"PK\3\4zip", P + P, b"MZ" + P, P[:-2], P[:-1], P[:30], b"\xff\xd8\xff\xd9", b"\xff\xd8" + sof(9, 9) + b"\xff\xd9", b"\xff\xd8" + SCAN + b"\x12\xff\xd9", b"\xff\xd8" + sof(9, 9) + sof(9, 9) + SCAN + b"\1\xff\xd9")))
check("끝없이 거듭 그리게 하는 사진, 2MB 넘는 사진", bad_pic(jpg(scans=21, kind=0xC2)) and bad_pic(jpg(body=b"\1" * PIC_MAX)))
t0 = time.time(); worst = b"\xff\xd8" + seg(0xFE, b"") * (PIC_MAX // 4 - 9); check("토막을 수십만 개로 나눈 것도 금방", bad_pic(worst) and time.time() - t0 < 3, time.time() - t0)

# ---- 파일
K = {**themes.START, "bg": "image", "accent": "cover", "shape": "cover", "icon": "pink", "fine": {"r": 180, "bars": "dots"}, "shade": .5, "blur": True, "pic": "17"}
F = make_file("밤바다", K, more); n, k, p = open_file(F); check("그대로 오감. 어둡기와 사진 번호는 안 믿음", (n, p) == ("밤바다", P) and k == {**K, "shade": .7, "pic": ""} and open_file(make_file("가", {**K, "blur": False}, P))[1]["blur"] is False, (n, k))
check("파일에 찍은 곳이나 이 PC의 것이 없음", b"37.5665" not in F and H.encode() not in F and len(F) < len(P) + 300)
code = make("밤바다", K); check("다른 종류의 파일은 테마 파일이 아니라고", all("테마 파일이 아니" in why(x) for x in (b"", b"hi", P, b"PK\3\4", code.encode(), MARK[:-1], MARK.replace(b"\r\n", b"\n") + F[len(MARK):], b"\xef\xbb\xbf" + F)))
check("새 버전의 파일이면 업데이트하라고", "새 버전" in why(pack(code.encode(), P, ver=2)) and "새 버전" in why(MARK))
check("덜 받은 파일, 한 글자만 바뀐 파일", all("깨졌거나" in why(x) for x in (F[:-1], F[:200], F + b"\0", F[:60] + bytes([F[60] ^ 1]) + F[61:], F[:len(MARK) + 1], F[:len(MARK) + 40])))
check("크기가 안 맞거나 너무 큰 파일", all(why(x) for x in (pack(code.encode(), P, n=255), pack(code.encode(), P, n=0), pack(code.encode(), P, m=2 ** 32 - 1), pack(code.encode(), P, m=0), pack(code.encode(), P, tail=b"hidden"), pack(b"", P), pack(code.encode(), b""), pack(code.encode(), P + b"\0" * FILE_MAX))))
sky, red, base = make("가", {**themes.START, "bg": "sky", "sky": "noon", "clock": True}), make("가", {**themes.START, "bg": "color", "color": "#ff0000"}), make("가", themes.START)
check("오타 확인까지 맞춘 나쁜 파일", all("모르는 값" in why(x) for x in (pack(code.encode(), more), pack(code.encode(), jpg(9999, 9999)), pack(code.encode(), P + b"<script>"), pack(code.encode(), b"\x89PNG\r\n\x1a\n" + b"0" * 99), pack(sky.encode(), P), pack(red.encode(), P), pack(base.encode(), P), pack(b"THEME1-\xff\xfe", P), pack(b"<script>alert(1)</script>", P), pack(b"../../../x", P), pack(b" " + code.encode(), P))) and why(pack(code.encode(), P, blur=2)))
def evil(raw):                                                          # 이름 칸에 아무 글이나 넣은 코드
    b = bytes([1, 0]) + bytes.fromhex("14141c") + bytes([len(raw)]) + raw; v, s = int.from_bytes(b"\x01" + b + themes._crc(b).to_bytes(2, "big"), "big"), ""
    while v: v, q = divmod(v, len(themes.ABC)); s = themes.ABC[q] + s
    return ("THEME1-" + s).encode()
check("이름 칸: 줄바꿈, 방향을 뒤집는 글자, 너무 긴 글, 깨진 글", all(why(pack(evil(x), P)) for x in (b"a\nb", "\u202egpj.exe".encode(), b"a" * 60, b"\xff\xfe", b"\0", b" a ", "\u200b".encode())))
n = open_file(pack(evil(b"<img src=x onerror=1>"), P))[0]; check("태그처럼 생긴 이름은 글자로만(화면은 textContent)", n == "<img src=x onerror=1>" and n == themes.name_ok(n))
ok = 0
for i in range(60000 if FULL else 6000):
    b = bytearray(F[:-32]); [b.__setitem__(R.randrange(len(b)), R.randrange(256)) for _ in range(R.randrange(1, 4))]; b = bytes(b) if i % 3 else bytes(b[:R.randrange(len(b))]); b += hashlib.sha256(b).digest()
    try: n, k, p = open_file(b); ok += 1; assert n == themes.name_ok(n) and k["bg"] == "image" and clean_jpg(p) == p and (k["accent"] in ("", "cover") or themes.is_hex(k["accent"]))
    except Bad: pass
check("아무렇게나 망가뜨린 파일: 거절하거나 정해진 값뿐", True); print("  읽힌 것", ok)
names = {x: file_name(x) for x in ("밤바다", "../../etc/passwd", "C:\\Windows\\x", "a/b:c*d?e\"f<g>h|i", "...", "CON", "가 나", "가" * 40)}
check("파일 이름: 폴더로 못 새고 늘 영어로 시작, 비지 않음", all(v.startswith("theme-") and v.endswith(EXT) and not set(v) & set('\\/:*?"<>|\n ') and os.path.basename(v) == v for v in names.values()) and names["밤바다"] == "theme-밤바다.marutheme" and file_name("...") == "theme-.marutheme", names)
try: make_file("가", themes.START, P); check("사진 없는 테마는 파일로 안 만듦", False)
except Bad as e: check("사진 없는 테마는 파일로 안 만듦", "코드" in str(e))


async def app():
    out = Path(tempfile.mkdtemp()); asked, where = [], {"to": lambda n: str(out / n)}
    def save_as(n): asked.append(n); return where["to"](n)
    core = Core(asyncio.get_running_loop()); s = core.settings; server = UIServer(core, save_as=save_as); await server.start(); D = paths.data_dir(); D.mkdir(parents=True, exist_ok=True)
    async with aiohttp.ClientSession() as http:
        async def api(m, **a):
            async with http.post(f"http://127.0.0.1:{server.port}/api/{m}", json={"args": a}, headers={"X-Karly-Key": server.key}) as r: return await r.json()
        async def post(path, data, k=None):
            async with http.post(f"http://127.0.0.1:{server.port}{path}", data=data, headers={"X-Karly-Key": k or server.key}) as r: return r.status, (await r.json() if r.status == 200 else None)
        check("사진 배경이 아니면 저장 창도 안 뜸", not (await api("theme_file"))["ok"] and not asked); core.set_background(P, .5); core.set_look({"bg_blur": True, "accent": "cover"}); one = core.theme_save("밤바다")
        r = await api("theme_file", id=one["id"]); f = out / "theme-밤바다.marutheme"; check("저장", r["ok"] and asked == ["theme-밤바다.marutheme"] and open_file(f.read_bytes())[0] == "밤바다" and len(list(out.iterdir())) == 1, r)
        r = await api("theme_file", name="지금\n모습"); check("저장 안 한 지금 모습도, 이름을 붙여서", r["ok"] and open_file((out / asked[-1]).read_bytes())[0] == "지금모습", (r, asked)); check("없는 테마", "없어요" in (await api("theme_file", id="zz"))["message"] and len(asked) == 2)
        where["to"] = lambda n: str(out / "이름만"); await api("theme_file", id=one["id"]); check("끝 이름을 지워도 붙여 줌", (out / "이름만.marutheme").exists()); where["to"] = lambda n: ""; r = await api("theme_file", id=one["id"]); check("그만두면 조용히", not r["ok"] and r["stopped"])
        where["to"] = lambda n: str(out / "없는폴더" / n); r = await api("theme_file", id=one["id"]); check("못 적으면 말로, 쓰다 만 것은 없음", not r["ok"] and r["message"] and not [x for x in out.rglob("*.part")])
        def slow(n): time.sleep(.4); return str(out / n)
        where["to"] = slow; n = len(asked); r = await asyncio.gather(*(api("theme_file", id=one["id"]) for _ in range(12))); check("열두 번 눌러도 저장 창은 하나", len(asked) == n + 1 and sum(x["ok"] for x in r) == 1 and all(x.get("stopped") for x in r if not x["ok"]))
        seen = []; from karly_app import native; real, native.reveal = native.reveal, lambda p: (seen.append(p), True)[1]; [await api("theme_file_show") for _ in range(9)]; native.reveal = real; check("폴더 열기: 우다다 눌러도 하나", len(seen) == 1 and seen[0].endswith(EXT))
        (D / "background.jpg").write_bytes(b"\xff\xd8 broken"); r = await api("theme_file"); check("배경 파일이 깨졌으면 말로", not r["ok"] and "사진" in r["message"]); (D / "background.jpg").write_bytes(P)
        # 받기
        data = f.read_bytes(); core.theme_use("start"); st, r = await post("/theme-read", data); check("미리 보기: 값과 사진. 아직 아무것도 저장 안 됨", st == 200 and r["ok"] and r["name"] == "밤바다" and base64.b64decode(r["pic"].split(",")[1]) == P and r["pic"].startswith("data:image/jpeg;base64,") and len(core.themes.rows) == 1 and s.get("bg_mode") == "default")
        new = jpg(640, 360); q = f"/theme-add?t={r['t']}&shade=0.61&use=1"; got = [x[1] for x in await asyncio.gather(*(post(q, new) for _ in range(10)))]; row = core.themes.rows[-1]
        check("열 번 눌러도 하나만 저장, 다시 그린 사진으로 바로 씀", sum(x["ok"] for x in got) == 1 and len(core.themes.rows) == 2 and row["name"] == "밤바다 2" and row["given"] and core.themes.pic(row["id"]).read_bytes() == new and (D / "background.jpg").read_bytes() == new and s.get("bg_mode") == "image" and s.get("bg_shade") == .61 and s.get("bg_blur") is True and core.public_settings()["theme"] == row["id"], got)
        u = core.theme_undo(); check("되돌리기", u["ok"] and s.get("bg_mode") == "default" and core.public_settings()["theme"] == "start", (u, s.get("bg_mode"), core.public_settings()["theme"], themes.look_of(s)))
        check("열쇠 없이는 안 됨", (await post("/theme-read", data, "x"))[0] == 403 and (await post(q, new, "x"))[0] == 403); check("안 읽은 파일은 저장 못 함", not (await post("/theme-add?t=&use=1", new))[1]["ok"] and not (await post("/theme-add?t=abc", new))[1]["ok"])
        for x in (b"", b"\0" * 9, b"\0" * (FILE_MAX + 1), b"\1" * 9_000_000, data[:-9], pack(code.encode(), jpg(9999, 9999))): st, r = await post("/theme-read", x); assert st == 200 and not r["ok"] and r["message"], (len(x), st, r)
        check("나쁜 파일은 말로 거절, 앞서 읽은 것도 잊음", core._opened is None and len(core.themes.rows) == 2)
        big = make_file("큰 것", K, jpg(body=b"\1" * (PIC_MAX - 300))); st, r = await post("/theme-read", big); check("가장 큰 사진도 읽힘", st == 200 and r["ok"], st); before = len(list(D.glob("theme-*.jpg")))
        for x in (b"", b"GIF89a", more[:-1], jpg(9999, 9)): assert not (await post(f"/theme-add?t={r['t']}", x))[1]["ok"]
        for x in ("nan", "x", "-9", "9e9", ""): await post(f"/theme-read", big); st, g = await post(f"/theme-add?t={core._opened[0]}&shade={x}&use=0", P); assert g["ok"] and .35 <= core.themes.rows[-1]["look"]["shade"] <= .8, (x, g); core.theme_drop(core.themes.rows[-1]["id"])
        check("저장할 때 온 사진과 어둡기도 다시 봄", len(list(D.glob("theme-????????.jpg"))) == 2); st, r = await post("/theme-read", data)
        real = themes.os.replace
        def full(a, b): raise OSError(28, "꽉 참")
        themes.os.replace = full; st, g = await post(f"/theme-add?t={r['t']}&use=1", P); themes.os.replace = real; check("디스크가 꽉 차면 저장 안 되고 남는 것도 없음, 화면은 그대로", not g["ok"] and "message" in g and len(core.themes.rows) == 2 and not list(D.glob("*.part")) and s.get("bg_mode") == "default", g)
        real, core.theme_use = core.theme_use, lambda i: {"ok": False, "message": "자리가 없어요."}; st, g = await post(f"/theme-add?t={r['t']}&use=1", P); core.theme_use = real; check("저장만 되고 쓰지 못하면 그렇게 말함", not g["ok"] and g["saved"] and len(core.themes.rows) == 3)
        for i in range(9): await post("/theme-read", data); st, g = await post(f"/theme-add?t={core._opened[0]}", P)
        check("12개까지", g["ok"]); await post("/theme-read", data); t = core._opened[0]; st, g = await post(f"/theme-add?t={t}", P); check("다 차면 말로. 하나 지우면 그대로 이어서 저장됨", "12개" in g["message"] and core.theme_drop(core.themes.rows[-1]["id"])["ok"] and (await post(f"/theme-add?t={t}", P))[1]["ok"])
        server.save_as = None; check("창이 없으면 못 한다고", not (await api("theme_file", id=one["id"]))["ok"])
    from karly_app import cleanup
    await server.stop(); await core.shutdown(); await asyncio.to_thread(cleanup.wipe, False); check("모두 지우면 받은 것은 없고, 저장한 파일은 그 사람 것이라 남음", not D.exists() and f.exists())
asyncio.run(app()); print("모두 통과")
