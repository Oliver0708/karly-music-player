"""내 기록의 올해와 지난 해(years.py): 끝난 날을 빠짐없이 한 번씩만 옮겨 적는지, 0.2.0과 오가기, 깨진 파일, 틀린 시계, 저장이 안 될 때, 크기."""
import json, os, random, sys, tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from karly_app import days, paths, years
from karly_app.days import Days
from karly_app.media import Track
from karly_app.years import Years


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
now = [date(2026, 12, 27)]; days.today = lambda: now[0]
A, B = paths.data_dir() / "days.json", paths.data_dir() / "years.json"
Y = lambda i: f"https://www.youtube.com/watch?v=v{i:010d}"
T = lambda i: Track(f"곡 {i}", f"가수 {i % 40}", duration_ms=200_000, kind="web", page_url=Y(i), thumb="https://i.ytimg.com/vi/x/hqdefault.jpg")
new = lambda: Days(Years())                                          # 이 버전
old = Days                                                           # 0.2.0: 옮겨 적는 곳을 모름. days.json은 두 버전이 같음
START = date(2026, 12, 27)


def fresh():
    for f in (A, B, B.with_suffix(".broken"), A.with_suffix(".broken")): f.unlink(missing_ok=True)
    now[0] = START


def live(app, start, n, per=12, pool=300, slow=False):
    """그 앱으로 n일 동안 들음. (날, 곡들, 시간)을 돌려줌."""
    did = []; now[0] = start; d = app(); save = d.save
    if not slow: d.save = lambda: True; d.years and setattr(d.years, "save", lambda: True)      # 디스크는 끝에 한 번만
    for i in range(n):
        now[0] = start + timedelta(i); r = random.Random(f"{start}{i}"); songs = [int(pool * r.random() ** 2) for _ in range(per)]
        d.hear(per * 200_000); [d.add(T(x)) for x in songs]; did.append((now[0], songs, per * 200_000))
    d.save = save; d.save()
    if d.years: d.years.__dict__.pop("save", None); d.years.save()
    return did


def right(d, did, y):
    """화면에 나올 것이 정말 들은 것과 같은지."""
    mine = [x for x in did if x[0].year == y]; c = Counter(s for x in mine for s in x[1]); r = d.public(str(y))
    months = Counter(); [months.update({x[0].month: x[2]}) for x in mine]
    return (r["ms"], r["plays"], r["count"], [s["n"] for s in r["songs"]], [b["ms"] for b in r["bars"]]) == (sum(x[2] for x in mine), sum(c.values()), len(c), sorted(c.values(), reverse=True)[:50], [months[m] for m in range(1, 13)])


def carry():
    fresh(); did = live(old, START, 40); now[0] = START + timedelta(40); d = new(); check("0.2.0으로 40일을 채우고 다음 날 이 버전: 하나도 안 빠짐", right(d, did, 2026) and right(d, did, 2027))
    d.hear(1000); d.add(T(1)); did.append((now[0], [1], 1000)); d.save(); check("그날 들어 첫날이 days.json에서 빠져도 올해와 지난 해는 그대로", START not in d.days and right(d, did, 2026) and right(d, did, 2027))
    fresh(); did, at = [], START
    for app, n in ((old, 20), (new, 50), (old, 30), (new, 60), (old, 35), (new, 10)): did += live(app, at, n); at += timedelta(n)
    d = new(); check("0.2.0으로 돌아갔다 와도 두 번 안 세고 안 빠짐", right(d, did, 2026) and right(d, did, 2027)); was = d.public("2027"), B.read_bytes(); check("여러 번 켜도 그대로", all(new().public("2027") == was[0] for _ in range(3)) and B.read_bytes() == was[1])
    check("어제와 오늘은 아직 안 옮김", max(d.years.days) == now[0] - timedelta(2)); r = d.public("7"); check("최근 7일은 전처럼 days.json으로", r["ms"] == sum(x[2] for x in did[-7:]) and len(r["bars"]) == 7 and r["bars"][-1]["at"] == now[0].isoformat())
    text = B.read_text(encoding="utf-8"); check("유튜브 그림 주소는 안 적음(번호로 찾음)", "ytimg" not in text); now[0] = date(2028, 1, 1); check("지난 해들도 넘겨 볼 수 있음", new().public("year")["years"] == [2026, 2027, 2028] and right(new(), did, 2027))


def screen():
    fresh(); d = new(); r = d.public("year"); check("처음: 비어 있음", (r["span"], r["ms"], r["plays"], r["songs"], r["years"]) == ("2026", 0, 0, [], [2026]) and not B.exists()); d.hear(5000); [d.add(T(3)) for _ in range(2)]
    r = d.public("year"); check("오늘 것도 바로 올해에", r["ms"] == 5000 and r["plays"] == 2 and r["songs"][0]["title"] == "곡 3" and r["singers"][0]["name"] == "가수 3"); check("세기 전과 아직 안 온 달은 막대 없음", [b["off"] for b in r["bars"]] == [True] * 11 + [False] and r["since"] == "2026-12-27")
    now[0] = date(2027, 1, 1); r = d.public("year"); check("새해 첫날: 올해는 비고 지난 해는 남음", r["ms"] == 0 and r["years"] == [2026, 2027] and r["since"] == "" and d.public("2026")["plays"] == 2 and sum(b["off"] for b in r["bars"]) == 11)


def odd():
    fresh(); did = live(new, START, 60); d = new(); did.append((now[0], [1], 1000)); now[0] = date(2030, 5, 1); d.hear(1000); d.add(T(1)); did.pop(); now[0] = START + timedelta(60); did += live(new, now[0], 30); d = new()
    check("시계가 잠깐 2030년이었어도 올해는 그대로", right(d, did, 2027) and d.public("year")["years"] == [2026, 2027], d.public("year")["years"])
    fresh(); did = live(new, START, 20); now[0] = START + timedelta(18); d = new(); d.hear(7000); d.add(T(5)); d.save(); did.append((now[0], [5], 7000)); did += live(new, START + timedelta(20), 5); check("시간대가 달라 어제로 돌아가도 안 빠짐", right(new(), did, 2027))
    keep = B.read_text(encoding="utf-8")
    for bad in ("{깨짐", "[]", '{"days": 3}', '{"days": {}, "months": [], "songs": [], "gone": {}}', '{"days": {"2027-01-01": 5}, "months": {}, "songs": [], "gone": {"2027": [1]}}', keep[:700]):
        B.write_text(bad, encoding="utf-8"); check(f"이상한 파일이어도 켜지고 남은 날은 다시 들어옴: {bad[:14]}", right(new(), did, 2027) and B.with_suffix(".broken").exists())
    B.write_text('{"days": {"어제": 5, "2027-01-02": "둘"}, "months": {"2027-01": {"x": 5}, "봄": 3}, "songs": [3, {"url": "http://x"}], "gone": {}}', encoding="utf-8"); check("모르는 것은 버리고 켜짐", new().public("2027")["plays"] > 0)
    B.unlink(); check("years.json만 없어져도 40일 안의 것은 다시 들어옴", right(new(), did, 2027))


def full_disk():
    fresh(); did = live(new, START, 45); d = new(); y = d.years; k = Y(did[0][1][0]); n = d.public("2026"), d.public("2027")
    y.save, was = (lambda: False), y.save; check("올해 쪽이 저장 안 되면 빼지 않음", not d.remove(k) and (d.public("2026"), d.public("2027")) == n and Days().public("30") == {**d.public("30"), "since": Days().public("30")["since"]}); y.save = was
    d.save, was = (lambda: False), d.save; check("날짜 쪽이 저장 안 돼도 그대로", not d.remove(k) and (d.public("2026"), d.public("2027")) == n); d.save = was
    check("빼면 올해와 지난 해에서도 빠지고 시간은 그대로", d.remove(k) and k not in B.read_text(encoding="utf-8") + A.read_text(encoding="utf-8") and all(x["url"] != k for s in ("2026", "2027", "30") for x in d.public(s)["songs"]) and d.public("2026")["ms"] == n[0]["ms"]); q = new(); check("껐다 켜도 빠진 채", q.public("2026") == d.public("2026"))
    gone = next(s for s in q.years.songs if s not in q.songs); check("days.json에는 없고 지난 해에만 있는 곡도 뺌", q.remove(q.years.songs[gone]["url"]) and gone not in new().years.songs); check("없는 곡을 빼도 괜찮음", q.remove(Y(99999)))
    real = os.replace; fail = [True]
    def flaky(a, b):
        if fail[0] and str(b).endswith("years.json"): raise OSError("꽉 참")
        real(a, b)
    os.replace = flaky; now[0] += timedelta(3); d = new(); check("새 날을 못 적어도 화면에는 다 나옴", d.years.unsaved and d.public("2027")["plays"] == q.public("2027")["plays"]); fail[0] = False; d.close(); os.replace = real; check("끌 때 다시 적음", not d.years.unsaved and max(new().years.days) == now[0] - timedelta(3), max(new().years.days))


def size():
    fresh(); did = live(new, START, 735, per=45, pool=3000); d = new(); kb = B.stat().st_size // 1024; check("두 해를 매일 들어도(곡 3천) 맞고 1MB를 안 넘음", right(d, did, 2027) and right(d, did, 2028) and kb < 1024, kb); print(f"  years.json {kb}KB")
    was, years.SONGS = years.SONGS, 500; fresh(); did = live(new, START, 120, per=30, pool=2000); r = new().public("2027"); years.SONGS = was; c = Counter(s for x in did if x[0].year == 2027 for s in x[1])
    check("곡이 넘치면 적게 들은 것부터 빠지고, 시간과 횟수와 위쪽 순위는 그대로", (r["ms"], r["plays"], [s["n"] for s in r["songs"][:10]]) == (sum(x[2] for x in did if x[0].year == 2027), sum(c.values()), sorted(c.values(), reverse=True)[:10]) and r["count"] >= len(c), (r["plays"], r["count"], len(c))); check("그래도 정한 수를 안 넘음", len(new().years.songs) <= 500 + 60)


carry(); screen(); odd(); full_disk(); size(); fresh(); print("올해 기록 시험 통과", flush=True)
