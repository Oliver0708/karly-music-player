"""내 기록: 날짜별로 세기, 자정과 달이 바뀔 때, 0.1.8에서 올라오고 돌아가기, 저장과 크기, 앱의 1초마다 세기."""
import json
import asyncio, json, os, sys, tempfile, time
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import cleanup, core as kcore, days, paths
from karly_app.core import Core
from karly_app.days import Days
from karly_app.media import Track
from karly_app.titles import singer


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
Y = lambda i: f"https://www.youtube.com/watch?v=v{i:010d}"
T = lambda i, who="가수", **k: Track(f"곡 {i}", who, duration_ms=200_000, kind="web", page_url=Y(i), **k)
now = [date(2026, 12, 30)]; days.today = lambda: now[0]          # 수요일
FILE = lambda: paths.data_dir() / "days.json"
rows = lambda r: [(s["title"], s["n"]) for s in r["songs"]]


def counting():
    d = Days(); r = d.public(); check("처음: 비어 있고 파일도 안 만듦", (r["ms"], r["plays"], r["songs"], r["singers"]) == (0, 0, [], []) and not FILE().exists())
    check("세기 시작한 날을 알림", r["from"] == "2026-12-24" and r["since"] == "2026-12-30" and d.public("30")["from"] == "2026-12-01" and [b["off"] for b in r["bars"]] == [True] * 6 + [False])
    d.hear(60_000); d.add(T(1)); d.add(T(1)); d.add(T(2, "다른 가수")); check("횟수 순서", rows(d.public()) == [("곡 1", 2), ("곡 2", 1)] and d.public()["ms"] == 60_000)
    now[0] = date(2026, 12, 31); d.hear(1000); now[0] = date(2027, 1, 1); d.hear(2000); d.add(T(2, "다른 가수")); d.add(T(2, "다른 가수"))
    w = d.public(); check("자정과 해를 넘어도 최근 7일은 이어짐", w["ms"] == 63_000 and rows(w) == [("곡 2", 3), ("곡 1", 2)] and [(b["ms"], b["n"]) for b in w["bars"]][-3:] == [(60_000, 3), (1000, 0), (2000, 2)], w); check("30일도 같음", (d.public("30")["ms"], len(d.public("30")["bars"])) == (63_000, 30))
    now[0] = date(2027, 1, 4); r = d.public(); check("월요일이어도 비지 않음", r["ms"] == 63_000 and r["from"] == "2026-12-29"); now[0] = date(2027, 1, 7); check("7일이 지난 날은 빠짐", d.public()["ms"] == 2000 and d.public()["since"] == "")
    now[0] = date(2027, 2, 1); check("30일이 지나면 빠짐", d.public("30")["plays"] == 0); now[0] = date(2027, 1, 1)
    q = Days(); check("껐다 켜도 그대로", q.public() == d.public() and q.public("30") == d.public("30") and q.since == date(2026, 12, 30))
    check("가수별로 모음", [(s["name"], s["n"], s["count"]) for s in q.public()["singers"]] == [("다른 가수", 3, 1), ("가수", 2, 1)])
    check("빼면 곡만 빠지고 시간은 그대로", q.remove(Y(2)) and rows(q.public()) == [("곡 1", 2)] and q.public()["ms"] == 63_000 and Y(2) not in FILE().read_text(encoding="utf-8"))
    save = q.save; q.save = lambda: False; check("저장이 안 되면 그대로", not q.remove(Y(1)) and rows(q.public()) == [("곡 1", 2)]); q.save = save; check("없는 곡을 빼도 괜찮음", q.remove(Y(77)))
    now[0] = date(2026, 12, 25); r = q.public(); check("시계가 뒤로 가도 앞날은 안 셈", r["plays"] == 0 and r["ms"] == 0 and r["since"] == "2026-12-25"); now[0] = date(2027, 1, 1)


def limits():
    FILE().unlink(missing_ok=True); now[0] = date(2026, 3, 1); d = Days()
    for i in range(60): now[0] = date(2026, 3, 1) + timedelta(i); d.hear(1000); d.add(T(i))
    check("오래된 날과 그날만 들은 곡은 버림", len(d.days) == days.DAYS and len(d.songs) == days.DAYS and min(d.days) == date(2026, 3, 21))
    now[0] = date(2031, 1, 1); d.hear(5); now[0] = date(2026, 4, 30); d.hear(5); check("시계가 잠깐 틀렸어도 그 날만 빠짐", date(2031, 1, 1) not in d.days and len(d.days) == days.DAYS and date(2026, 4, 29) in d.days)
    was, days.SONGS = days.SONGS, 10; [d.add(T(7)) for _ in range(3)]; [d.add(T(200 + i)) for i in range(60)]; days.SONGS = was
    check("곡이 많아지면 적게 들은 것부터 버리고 방금 것은 남김", len(d.songs) <= 41 and "곡 7" in [s["title"] for s in d.songs.values()] and "곡 259" in [s["title"] for s in d.songs.values()], len(d.songs))
    for bad in ("{깨짐", "[]", '{"days": 3, "songs": []}', '{"days": {"어제": {}, "2026-04-30": {"ms": "많이", "songs": {"x": 5, "v0000000001": "둘"}}, "2026-04-29": 7}, "songs": [3, {"url": "http://x"}, {"url": "https://youtu.be/v0000000001", "who": 5}], "since": 9}', '{"days": {"2026-04-30": {"ms": NaN, "songs": []}}, "songs": []}'):
        FILE().write_text(bad, encoding="utf-8"); r = Days(); check(f"이상한 파일이어도 켜짐: {bad[:16]}", r.public()["ms"] == 0 and r.public()["plays"] == 0); r.hear(1); r.add(T(1)); check("그 뒤에도 셈", Days().public()["plays"] == 1)
    d = Days(); wrote = []; keep = d.save; d.save = lambda: wrote.append(1) or keep(); [d.hear(1000) for _ in range(299)]; check("1초마다 파일에 쓰지 않음", not wrote); d.hear(1000); check("5분 들으면 한 번 저장", len(wrote) == 1); d.close(); check("새로 들은 것이 없으면 끌 때도 안 씀", len(wrote) == 1); d.hear(1000); d.close(); check("남은 시간은 끌 때 저장", len(wrote) == 2 and Days().public()["ms"] == d.public()["ms"])
    big = Days(); [big._put({"url": Y(i), "title": "가" * 200, "artist": "나" * 200, "who": "다" * 200, "duration_ms": 1}) for i in range(days.SONGS)]; big.save(); check("꽉 차도 파일이 2.5MB를 안 넘음", FILE().stat().st_size < 2_500_000, FILE().stat().st_size)
    FILE().unlink()


def names():
    for title, who, want in (("Dynamite", "BTS - Topic", "BTS"), ("BTS (방탄소년단) 'Dynamite' Official MV", "HYBE LABELS", "BTS"), ("[MV] IU(아이유) - 밤편지", "1theK (원더케이)", "IU"), ("아이유 - 밤편지", "아이유", "아이유"),
                             ("Hello", "AdeleVEVO", "Adele"), ("봄비", "하늘정원", "하늘정원"), ("", "누구", "누구"), ("곡", "", "")):
        check(f"가수: {title or '빈 제목'} / {who}", singer(title, who) == want, singer(title, who))
    d = Days(); d.add(Track("Night - Tropical Remix", "BTS", album="Night (Remixes)", kind="web", page_url=Y(1))); check("앨범까지 아는 곡은 적힌 가수 그대로", d.public()["singers"][0]["name"] == "BTS")
    d.add(Track("ab", "bts", kind="web", page_url=Y(2))); check("대소문자가 달라도 한 가수", d.public()["singers"][0]["n"] == 2 and len(d.public()["singers"]) == 1); FILE().unlink()
    # 채널에 자기 이름으로 된 곡이 여럿이면, 혼자 튀는 짐작은 제목을 잘못 읽은 것. 전에 잘못 적은 이름도 바로잡힘. 음반사 채널은 곡마다 가수 그대로
    who = lambda rows: (lambda d: ([d.add(Track(t, a, kind="web", page_url=Y(20 + i))) for i, (t, a) in enumerate(rows)], {s["name"]: s["n"] for s in d.public()["singers"]}, FILE().unlink())[1])(Days())
    mine = [("노래 하나 MV", "어느채널"), ("노래 둘 MV", "어느채널"), ("노래 셋", "어느채널"), ('노래 넷 - "부제목" MV', "어느채널"), ('😈 노래 다섯 - "부제목"', "어느채널")]
    check("혼자 튀는 짐작은 채널 이름으로", who(mine) == {"어느채널": 5}, who(mine)); check("그림 글자로 시작하면 가수가 아님", who(mine[-1:]) == {"어느채널": 1}, who(mine[-1:]))
    check("가수 - '제목'의 줄은 이름에 안 남음", singer("IU - 'Blueming' MV", "1theK") == "IU", singer("IU - 'Blueming' MV", "1theK"))
    label = [("BTS 'Dynamite' MV", "HYBE LABELS"), ("BTS 'Butter' MV", "HYBE LABELS"), ("NewJeans 'Ditto' MV", "HYBE LABELS"), ("2025 연말 인사", "HYBE LABELS"), ("공연 모음", "HYBE LABELS")]
    check("음반사 채널은 곡마다 가수", who(label) == {"BTS": 2, "NewJeans": 1, "HYBE LABELS": 2}, who(label))
    d = Days(); [d.add(Track(t, a, kind="web", page_url=Y(20 + i))) for i, (t, a) in enumerate(mine)]; r = json.loads(FILE().read_text(encoding="utf-8")); r["songs"][-1]["who"] = "😈 노래 다섯 -"; FILE().write_text(json.dumps(r), encoding="utf-8")
    check("전에 잘못 적어 둔 이름도 바로잡힘", [s["name"] for s in Days().public()["singers"]] == ["어느채널"], Days().public()["singers"]); FILE().unlink()


def cards():
    FILE().unlink(missing_ok=True); now[0] = date(2026, 11, 28); d = Days(); C = lambda: d.cards(); check("카드: 두 곡까지는 없음", C() == {"months": [], "pick": 0} and not d.public("30")["card"]); d.hear(60_000); d.add(T(1)); d.add(T(2)); check("세 곡부터", not C()["months"]); d.add(T(3)); d.add(T(3))
    m = C()["months"][0]; check("달 중간에 세기 시작했으면 그날부터", (m["month"], m["first"], m["days"], m["ms"], m["plays"], m["count"], m["last"]) == (11, 28, [60_000], 60_000, 4, 3, False) and m["songs"][0]["title"] == "곡 3" and m["songs"][0]["who"] == "가수", m); check("30일 화면에 단추", d.public("30")["card"] and not d.public()["card"])
    now[0] = date(2026, 11, 30); d.hear(5000); check("안 들은 날은 0", C()["months"][0]["days"] == [60_000, 0, 5000]); now[0] = date(2026, 12, 1); r = C(); check("달이 바뀐 첫날: 이번 달은 아직 없고 지난달", [x["month"] for x in r["months"]] == [11] and r["pick"] == 0 and r["months"][0]["last"] and r["months"][0]["days"] == [60_000, 0, 5000])
    for i in range(3): d.add(T(i))
    r = C(); check("첫 주에는 지난달이 먼저", [x["month"] for x in r["months"]] == [12, 11] and r["pick"] == 1); now[0] = date(2026, 12, 8); r = C(); check("그 뒤에는 이번 달이 먼저", r["pick"] == 0 and len(r["months"]) == 2); now[0] = date(2026, 12, 9); check("9일까지는 지난달도", len(C()["months"]) == 2); now[0] = date(2026, 12, 10); check("10일부터는 없음", [x["month"] for x in C()["months"]] == [12])
    FILE().unlink(missing_ok=True); now[0] = date(2026, 12, 1); d = Days()
    for i in range(31): now[0] = date(2026, 12, 1) + timedelta(i); d.hear(1000 * (i + 1)); d.add(T(i % 4))
    now[0] = date(2027, 1, 9); [d.hear(1) or d.add(T(9)) for _ in range(1)]
    for i in range(9): now[0] = date(2027, 1, 1) + timedelta(i); d.hear(7); d.add(T(i % 4))
    m = d.cards()["months"][-1]; check("날마다 들어도 1월 9일까지 12월이 온전함", m["month"] == 12 and len(m["days"]) == 31 and m["days"] == [1000 * (i + 1) for i in range(31)] and m["plays"] == 31, m["days"]); check("짧은 파일 시간은 안 알림", not m["files"]); d.hear(9_000_000); check("파일을 많이 들었으면 알림", d.cards()["months"][0]["files"])
    now[0] = date(2026, 6, 1); check("시계가 뒤로 가도 괜찮음", d.cards()["months"] == []); FILE().unlink(missing_ok=True); now[0] = date(2026, 12, 30)


async def app():
    old = [{"url": Y(1), "title": "전부터 듣던 곡", "artist": "가", "duration_ms": 200_000, "thumb": "", "n": 41, "last": 5, "g": "K-Pop", "g_at": 5, "out": False}]
    plays = paths.data_dir() / "plays.json"; plays.parent.mkdir(parents=True, exist_ok=True); plays.write_text(json.dumps({"songs": old}), encoding="utf-8")
    now[0] = date(2026, 12, 31); core = Core(asyncio.get_running_loop(), presence=NS(configure=lambda *a: None, status="off", show=lambda *a: None, clear=lambda: None, shutdown=lambda: None))
    check("0.1.8의 횟수는 그대로 추천곡에", core.library_public()["mine"]["top"][0]["n"] == 41 and core.listened()["plays"] == 0)
    clock, pos = [100.0], [0]; kcore.time = NS(monotonic=lambda: clock[0], time=time.time); p = core.player; type(p).position_ms = property(lambda self: pos[0]); type(p).playing = property(lambda self: True); type(p).paused = property(lambda self: pos[0] < 0)
    songs = [T(1), Track("비밀 파일", src="/집/비밀 파일.flac", duration_ms=200_000)]; core.order.add(songs, None); emitted = []; core.emit = lambda k, d=None: emitted.append(k)
    def on(i): core.index = i; p.track = songs[i]; core.plays.begin(songs[i])
    def sec(n, move=1000):
        for _ in range(n): clock[0] += 1; pos[0] += move; core._count_plays()
    on(0); core._count_plays(); base = core.listened()["ms"]; ms = lambda: core.listened()["ms"] - base
    sec(20); check("20초 들음: 시간만", ms() == 20_000 and core.listened()["plays"] == 0); sec(10, 0); check("멈춘 동안은 안 셈", ms() == 20_000)
    now[0] = date(2027, 1, 1); sec(20); r = core.listened(); check("자정을 넘겨 30초가 되면 그날의 한 번", ms() == 40_000 and r["plays"] == 1 and core.listened("year")["span"] == "2027" and core.listened("year")["plays"] == 1 and core.listened("year")["ms"] == 20_000 and core.listened("2026")["plays"] == 0 and core.listened("x")["span"] == "2027" and core.listened("99999")["span"] == "2027" and "library" in emitted)
    check("추천곡에도 이어서 셈", core.library_public()["mine"]["top"][0]["n"] == 42); on(1); sec(40); check("내 PC 파일은 시간만, 이름은 안 남음", ms() == 80_000 and core.listened()["plays"] == 1)
    was = type(core.party).guest; type(core.party).guest = property(lambda self: True); sec(40); type(core.party).guest = was; check("남이 연 같이 듣기는 안 셈", ms() == 80_000); core.days.close(); check("파일에 내 PC 파일의 이름과 길이 없음", "비밀" not in FILE().read_text(encoding="utf-8") + plays.read_text(encoding="utf-8"))
    r = await core.lib_act("days_remove", song={"url": Y(1), "title": "곡 1"}); check("내 기록에서 빼도 추천곡은 그대로", r["ok"] and core.listened()["plays"] == 0 and core.library_public()["mine"]["top"][0]["n"] == 42)
    saved = json.loads(plays.read_text(encoding="utf-8")); check("plays.json은 0.1.8이 읽는 모양 그대로", isinstance(saved["songs"], list) and set(saved["songs"][0]) == set(old[0]))
    base18 = os.environ.get("KARLY_OLD_APP")                    # 옛 앱 폴더를 주면 정말로 0.1.8의 코드로 읽어 봄
    if base18:
        import subprocess
        before = FILE().read_bytes(); out = subprocess.run([sys.executable, "-B", "-c", f"import sys; sys.path.insert(0, {base18!r})\nfrom karly_app.plays import Plays\nfrom karly_app.media import Track\np = Plays(); t = Track('곡 1', '가수', duration_ms=200000, kind='web', page_url={Y(1)!r}); p.begin(t); p.hear(t, 40000); print(p.public()['top'][0]['n'])"], capture_output=True, text=True)
        check("0.1.8로 돌아가도 이어서 셈", out.stdout.strip() == "43", out.stderr[-300:]); check("0.1.8은 days.json을 안 건드림", FILE().read_bytes() == before); from karly_app.plays import Plays; check("다시 0.1.9로 와도 그대로", Plays().public()["top"][0]["n"] == 43 and Days().since == date(2026, 12, 31))
    core.presence = NS(shutdown=lambda: None); core.days.hear(1000); core.days.close(); cleanup.wipe(remote_logout=False); check("모두 지우기에 같이 지워짐", not FILE().exists() and not paths.data_dir().exists())
    print("내 기록 시험 통과", flush=True); os._exit(0)

counting(); limits(); cards(); names(); asyncio.run(app())
