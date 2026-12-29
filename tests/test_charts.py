"""인기차트: 애플의 답 읽기, 6시간에 한 번, 안 될 때 마지막 목록, 고른 곡만 유튜브에서 찾기, 그림, 초기화. 애플과 유튜브 자리에는 가짜를 씀."""
import asyncio, json, os, sys, tempfile, time, urllib.error
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import charts, paths, search
from karly_app.charts import Charts, read
from karly_app.core import Core
from karly_app.server import LOCKED_OK, METHODS


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
R = lambda i, **k: {"id": str(1000 + i), "name": f"노래 {i}", "artistName": f"가수 {i}", "artworkUrl100": f"https://is1-ssl.mzstatic.com/image/{i}/100x100bb.jpg", "url": "https://music.apple.com/kr/album/x", **k}
A = lambda n=50, day="Sat, 26 Dec 2026 03:00:00 +0000", **k: {"feed": {"title": "Top Songs", "updated": day, "results": [R(i, **k) for i in range(n)]}}
real_time, asked, answer = time.time, [], {"kr": A(), "us": A(3)}
def fake(url, timeout=6):
    asked.append(url); x = answer[url.split("/v2/")[1][:2]]
    if isinstance(x, Exception): raise x
    return x
charts.get_json = fake; clock = [real_time()]; charts.time.time = lambda: clock[0]

d = read(A()); check("50곡과 날짜", len(d["songs"]) == 50 and d["day"] == "2026-12-26" and d["songs"][0] == {"id": "1000", "title": "노래 0", "artist": "가수 0", "cover": "https://is1-ssl.mzstatic.com/image/0/100x100bb.jpg"}, d["songs"][0])
odd = {"feed": {"updated": "엉뚱", "results": [R(1), R(1), R(2, id="../x"), R(3, name="  "), R(4, artworkUrl100="https://evil.example/a.jpg"), R(5, artworkUrl100="https://mzstatic.com@evil.example/a.jpg"), 7, None, {}, R(6, name="긴" * 900, artistName=None)]}}
d = read(odd); check("이상한 줄은 빼고, 남의 그림 주소는 안 씀", [s["id"] for s in d["songs"]] == ["1001", "1004", "1005", "1006"] and [bool(s["cover"]) for s in d["songs"]] == [True, False, False, True] and len(d["songs"][3]["title"]) == 200 and d["songs"][3]["artist"] == "" and d["day"] == time.strftime("%Y-%m-%d"))
for bad in ({}, [], None, {"feed": None}, {"feed": {"results": []}}, {"feed": {"results": "x"}}, "글"):
    try: read(bad); check("빈 답", False, bad)
    except ValueError: pass
print("통과 빈 답이나 다른 모양은 안 받음")
c = Charts(); r = c.get("kr"); check("받아서 보여 줌. 나가는 것은 나라 이름뿐", r["ok"] and not r["old"] and len(r["songs"]) == 50 and asked == ["https://rss.marketingtools.apple.com/api/v2/kr/music/most-played/50/songs.json"])
clock[0] += 6 * 3600 - 1; c.get("kr"); Charts().get("kr", True); check("6시간 안에는 껐다 켜도, 다시 받기를 눌러도 안 물음", len(asked) == 1); check("다른 나라는 따로", len(c.get("us")["songs"]) == 3 and len(asked) == 2); check("없는 나라는 안 물음", not c.get("../x")["ok"] and len(asked) == 2)
clock[0] += 2; n = len(asked); answer["kr"] = A(2, "Sun, 27 Dec 2026 03:00:00 +0000"); r = c.get("kr"); check("6시간이 지나면 새 목록", len(asked) == n + 1 and r["day"] == "2026-12-27" and len(r["songs"]) == 2)
for why, x in {"403": urllib.error.HTTPError("u", 403, "x", {}, None), "500": urllib.error.HTTPError("u", 500, "x", {}, None), "다른 주소로 넘김": urllib.error.HTTPError("u", 302, "x", {}, None), "끊김": OSError("x"), "깨진 답": json.JSONDecodeError("x", "", 0), "빈 답": A(0), "엉뚱한 답": {"feed": {"results": {"a": 1}}}}.items():
    clock[0] += 7 * 3600; answer["kr"] = x; r = c.get("kr"); check(f"{why}: 마지막 목록을 날짜와 함께", r["ok"] and r["old"] and r["day"] == "2026-12-27" and len(r["songs"]) == 2)
n = len(asked); clock[0] += 60; c.get("kr"); check("안 된 뒤에는 5분 동안 저절로는 안 물음", len(asked) == n); c.get("kr", True); check("다시 받기는 바로", len(asked) == n + 1); c.get("kr", True); check("연달아 눌러도 한 번", len(asked) == n + 1)
clock[0] -= 30 * 3600; n = len(asked); answer["kr"] = A(4); check("PC 시계를 되돌려도 다시 받음", len(c.get("kr")["songs"]) == 4 and len(asked) == n + 1)
p = paths.cache_dir() / "charts.json"; again = Charts(); check("켤 때 저장해 둔 것을 읽음", again.lists == c.lists and len(asked) == n + 1)
for text in ("깨짐", "[]", '{"kr": 3}', '{"kr": {"songs": [{"id": "1", "title": "a", "artist": "b", "cover": ""}], "day": "x", "at": 1}}', '{"kr": {"songs": 5, "day": "2026-12-01", "at": 1}}'): p.write_text(text, encoding="utf-8"); check("깨진 저장 파일이어도 켜짐", Charts().lists == {}, text)
J = {"id": "7", "title": "春が灯り", "artist": "米津玄師", "cover": "https://is1-ssl.mzstatic.com/a.jpg"}
p.write_text(json.dumps({"kr": {"at": clock[0], "day": "2026-12-28", "songs": [J]}}), encoding="utf-8"); old = Charts(); answer["jp"] = A(3, name="好きすぎて滅！", artistName="M!LK"); n = len(asked); r = old.get("jp"); check("일본이 없던 때(0.2.8까지) 저장한 파일에서도 일본을 받음", r["ok"] and r["songs"][0]["title"] == "好きすぎて滅！" and asked[n:] == ["https://rss.marketingtools.apple.com/api/v2/jp/music/most-played/50/songs.json"] and old.get("kr")["songs"][0]["title"] == "春が灯り")
again = Charts(); check("껐다 켜도 두 나라 그대로", set(again.lists) == {"kr", "jp"} and again.lists["jp"]["songs"][0]["artist"] == "M!LK"); answer["jp"] = OSError("x"); clock[0] += 7 * 3600; r = again.get("jp"); check("일본만 안 되면 일본만 지난 목록", r["ok"] and r["old"])
p.unlink(); answer["kr"] = OSError("x"); r = Charts().get("kr"); check("저장한 것도 없으면 한 줄로", not r["ok"] and "받지 못했어요" in r["message"] and "songs" not in r)

finds = []
def many(q, limit=20): finds.append(q); return [{"url": "https://www.youtube.com/watch?v=v0000000001", "title": "노래 0 M/V", "artist": "1theK", "duration_ms": 200_000}, {"url": "x", "title": "y", "artist": "", "duration_ms": 0}]
search.find_many = many
async def app():
    core = Core(asyncio.get_running_loop()); core.charts = c; r = await core.chart("kr"); check("앱: 목록", r["ok"] and len(r["songs"]) == 4 and "chart" in METHODS and not {"chart", "chart_song"} & LOCKED_OK and not finds, "50곡을 미리 찾지 않음")
    a, b = await asyncio.gather(core.chart_song("1000"), core.chart_song("1000")); check("앱: 고른 한 곡만, 두 번 눌러도 한 번 찾음", a == b == {"ok": True, "song": {"url": "https://www.youtube.com/watch?v=v0000000001", "title": "노래 0", "artist": "가수 0", "duration_ms": 200_000}} and finds == ["가수 0 노래 0"], (a, finds))
    check("앱: 목록에 없는 번호", not (await core.chart_song("9"))["ok"] and not (await core.chart_song("__proto__"))["ok"]); search.find_many = lambda q, n=20: []; check("앱: 유튜브에 없음", "찾지 못했어요" in (await core.chart_song("1001"))["message"])
    def dead(q, n=20): raise TimeoutError
    search.find_many = dead; check("앱: 유튜브가 먹통", "대답하지" in (await core.chart_song("1001"))["message"]); search.find_many = many
    got = []
    async def small(url="", path="", session=None): got.append(url); return "x.jpg"
    core.images.small = small; r = core.covers([{"key": "c:1000", "chart": "1000"}, {"key": "c:9", "chart": "9"}, {"key": "c:1001", "chart": "1001", "url": "https://evil.example/", "thumb": "https://evil.example/a.jpg"}]); await asyncio.sleep(.2)
    check("앱: 커버는 목록에 있는 애플 그림만", sorted(got) == [s["cover"] for s in c.lists["kr"]["songs"][:2]] and r["names"] == {"c:9": None}, (got, r))
    c._save(); check("캐시 초기화에 들어감", p.exists() and core.images.used() >= p.stat().st_size); core.images.clear(); check("초기화하면 없어짐", not p.exists()); core.presence.shutdown()
asyncio.run(app())
print("인기차트 시험 통과")
