"""많이 들은 곡 세기, 장르별 목록, 목록에서 빼기. 소리와 장르 서비스 자리에는 가짜를 씀."""
import asyncio, json, os, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace as NS
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import cleanup, core as kcore, genres, paths, plays
from karly_app.core import Core
from karly_app.media import Track
from karly_app.plays import Plays


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
Y = lambda i: f"https://www.youtube.com/watch?v=v{i:010d}"
T = lambda i, ms=200_000, **k: Track(f"곡 {i}", "가수", duration_ms=ms, kind="web", page_url=Y(i), **k)
def listen(p, t, s, start=0):
    p.begin(t, start); return sum(p.hear(t, 1000) for _ in range(s))
names = lambda rows: [r["title"] for r in rows]


def counting():
    p = Plays([{"url": Y(90), "title": "전에 들은 곡", "artist": "가", "at": 5}, {"title": "주소 없음"}])
    check("처음: 최근 곡은 장르에만, 횟수는 0", names(p.public()["genres"][0]["songs"]) == ["전에 들은 곡"] and p.public()["top"] == [] and p.path.exists())
    a, b = T(1), T(2)
    check("몇 초 듣고 넘긴 곡은 안 셈", listen(p, a, 29) == 0 and p.public()["top"] == [])
    check("30초 넘게 들으면 한 번만", listen(p, a, 200) == 1 and p.public()["top"][0]["n"] == 1)
    check("듣던 자리에서 이어 틀면 또 안 셈", listen(p, a, 100, start=40_000) == 0)
    p.begin(b); [p.hear(b, 1000) for _ in range(20)]; p.begin(b, 20_000); check("넘어간 자리에서 이어도 들은 시간은 이어짐", sum(p.hear(b, 1000) for _ in range(20)) == 1)
    check("반복해서 처음부터 들으면 또 셈", listen(p, a, 40) == 1 and [(r["title"], r["n"]) for r in p.public()["top"]] == [("곡 1", 2), ("곡 2", 1)])
    check("짧은 곡은 절반", listen(p, T(3, 20_000), 9) == 0 and listen(p, T(3, 20_000), 11) == 1); check("길이를 모르면 30초", listen(p, T(4, 0), 29) == 0 and listen(p, T(4, 0), 30) == 1)
    check("같은 곡의 다른 주소는 한 곡", listen(p, Track("곡 1", kind="web", page_url="https://youtu.be/v0000000001"), 40) == 1 and p.public()["top"][0]["n"] == 3)
    f = Track("내 파일", src="/집/내 파일.flac", duration_ms=200_000); listen(p, f, 60); check("내 PC 파일은 안 적음", "내 파일" not in p.path.read_text(encoding="utf-8"))
    check("다른 곡으로 넘어간 뒤의 앞 곡은 안 셈", p.hear(a, 99_000) is False)
    q = Plays([{"url": Y(99), "title": "x"}]); check("껐다 켜도 남고, 최근 곡을 또 넣지 않음", q.public() == p.public())
    check("추천곡에서 빼면 횟수만 지움", q.remove("top_remove", Y(1)) and "곡 1" not in names(q.public()["top"]) and "곡 1" in names(q.public()["genres"][0]["songs"]) and listen(q, a, 40) and [r["n"] for r in q.public()["top"] if r["title"] == "곡 1"] == [1])
    check("장르에서 빼면 추천곡에는 남음", q.remove("genre_remove", Y(1)) and "곡 1" in names(q.public()["top"]) and "곡 1" not in names(q.public()["genres"][0]["songs"]) and listen(q, a, 40) and "곡 1" not in names(q.public()["genres"][0]["songs"]))
    old = q.save; q.save = lambda: False; check("저장이 안 되면 그대로", not q.remove("top_remove", Y(2)) and "곡 2" in names(q.public()["top"])); q.save = old
    was = plays.KEEP, plays.FRESH; plays.KEEP, plays.FRESH = 10, 3; [listen(q, T(100 + i), 40) for i in range(20)]
    check("많아지면 적게 들은 것부터 버림", len(q.rows) == 10 and "곡 1" in names(q.public()["top"]) and "곡 119" in names(q.public()["top"])); plays.KEEP, plays.FRESH = was
    for bad in ("{깨짐", "[]", '{"songs": 3}', '{"songs": [{"url": "http://x"}, 5, {"url": "https://a.b/c", "n": "많이", "thumb": 3, "g": 7}]}'):
        p.path.write_text(bad, encoding="utf-8"); r = Plays([{"url": Y(1), "title": "a"}]); check(f"이상한 파일이어도 켜짐: {bad[:14]}", r.public()["top"] == [] and len(r.rows) <= 1)
    p.path.unlink(missing_ok=True); p.path.with_suffix(".broken").unlink()


def other_store():
    """0.1.8이 다른 스토어에서 못 찾은 곡: 업데이트 뒤 한 번만 다시 물어봄."""
    path = paths.data_dir() / "plays.json"; now = int(time.time()); row = lambda i, g, n=0, **k: {"url": Y(i), "title": f"곡 {i}", "n": n, "last": now, "g": g, "g_at": now, **k}
    path.write_text(json.dumps({"songs": [row(1, "", 4), row(2, ""), row(3, "K-Pop", 2), row(4, None), row(5, "", out=True)]}), encoding="utf-8")
    p = Plays([{"url": Y(9), "title": "x"}]); check("옛 파일: 못 찾은 곡만 다시 물어봄", p.public()["finding"] == 3 and p.rows["v0000000003"]["g"] == "K-Pop" and len(p.rows) == 5 and p.public()["top"][0]["n"] == 4 and p.unknown()["title"] == "곡 1")
    asked = []
    while (s := p.unknown()): asked.append(s["title"]); p.learned(s["url"], "")
    check("한 바퀴만 물어봄", sorted(asked) == ["곡 1", "곡 2", "곡 4"], asked); q = Plays(); check("다시 켜도 또 묻지 않음", q.unknown() is None and q.public()["finding"] == 0 and json.loads(path.read_text(encoding="utf-8"))["store"] == genres.WAY)
    p = Plays(); p.path.write_text(json.dumps({"songs": [row(1, "")]}), encoding="utf-8"); Plays(); check("켜기만 하고 꺼도 적혀 있음", json.loads(path.read_text(encoding="utf-8"))["store"] == genres.WAY and Plays().unknown()["title"] == "곡 1"); path.unlink()


def marks():
    """제목에 적힌 것과 직접 옮긴 것."""
    m = genres.marked
    for t in ("(Not by AI) 별빛소녀 - RUN (Cover by Mochi) | 게임 이야기", "밤하늘 (Cover)", "[Cover] 밤하늘 - 하늘", "밤하늘 / cover by 하늘", "밤하늘 | Covered by 하늘", "Fix Me (Coldwater cover)", "밤하늘 (Piano Cover)", "밤하늘 (cover ver.)", "밤하늘 커버", "【커버곡】 밤하늘", "밤하늘 (하늘 커버)", "밤하늘 (불러보았다)", "夜空 歌ってみた", "[OST] 어느 게임 (Cover by 하늘)", "（Ｃｏｖｅｒ） 밤하늘"):
        check(f"커버: {t}", m(t) == "커버", m(t))
    for t in ("[OST] 2주년 잔치 : (04) Moka - 끝까지 ft. 하늘", "하늘 - 첫눈 (어느 드라마 OST Part.9)", "[MV] 하늘(Sky) - 첫눈 / 어느 드라마 OST", "어느 드라마 OST 하늘 - 첫눈", "첫눈 (Original Soundtrack)", "첫눈 (O.S.T)", "첫눈 [Drama Ost Part 2]", "첫눈 (오리지널 사운드트랙)"):
        check(f"OST: {t}", m(t) == "OST", m(t))
    for t in ("Run for Cover", "Take Cover", "Under Cover", "Cover Girl", "Cover Me Up", "하늘 - Cover Me", "Lover (Cover Story)", "Covered By Your Grace", "Artist - Covered By Love", "Recover", "Discover (Official Video)", "밤하늘 (Album Cover Ver.)", "밤하늘 (Dance Cover by 하늘)", "밤하늘 커버댄스", "이불 커버", "Lost", "The Lost Song", "Ghost (Official MV)", "Post", "Ostwind", "Most Wanted", "Soundtrack of My Life", "사운드트랙", "밤하늘 (드라마 '어느 날' 삽입곡)", "하늘 '밤하늘' MV", "커버 챌린지", "밤하늘 (커버 챌린지)", "", None):
        check(f"보통 제목: {t}", m(t) == "", m(t))
    path = paths.data_dir() / "plays.json"; now = int(time.time()); row = lambda i, g, title="", n=0, **k: {"url": Y(i), "title": title or f"곡 {i}", "artist": "가수", "n": n, "last": now, "g": g, "g_at": now, **k}
    path.write_text(json.dumps({"store": genres.WAY, "songs": [row(1, "K-Pop", "[OST] 잔치", 3), row(2, "K-Pop", "밤 (Cover by 하늘)", 2), row(3, "K-Pop", "", 1), row(4, None, "[OST] 새 곡"), row(5, None, artist="나"), row(6, "", artist="다")]}), encoding="utf-8")
    p = Plays(); lists = lambda p: {g["name"]: names(g["songs"]) for g in p.public()["genres"]}
    check("이미 나눈 곡도 다시 묻지 않고 바로잡힘", lists(p) == {"케이팝": ["곡 3"], "OST": ["[OST] 잔치", "[OST] 새 곡"], "커버": ["밤 (Cover by 하늘)"], "": ["곡 5", "곡 6"]}, lists(p)); check("제목으로 아는 곡은 안 물어봄", p.public()["finding"] == 1 and p.unknown()["title"] == "곡 5")
    check("직접 옮김: 제목보다도 먼저", p.move(Y(3), "힙합") and p.move(Y(1), "록") and p.move(Y(5), "재즈") and p.move(Y(6), "발라드") and lists(p) == {"힙합": ["곡 3"], "록": ["[OST] 잔치"], "OST": ["[OST] 새 곡"], "커버": ["밤 (Cover by 하늘)"], "재즈": ["곡 5"], "발라드": ["곡 6"]}, lists(p))
    check("직접 옮긴 곡은 안 물어봄, 화면에 표시", p.unknown() is None and p.public()["finding"] == 0 and [s.get("own") for g in p.public()["genres"] if g["name"] in ("힙합", "OST") for s in g["songs"]] in ([True, None], [None, True])); check("고를 수 있는 이름", {"커버", "OST", "밈·재미", "그 밖", "힙합", "발라드"} <= set(p.public()["names"]) and len(set(p.public()["names"])) == len(p.public()["names"]))
    q = Plays(); check("껐다 켜도 그대로", lists(q) == lists(p)); q.learned(Y(3), "Rock"); listen(q, Track("곡 3", kind="web", page_url=Y(3), duration_ms=200_000), 40); check("다시 듣거나 답이 와도 그대로", "곡 3" in lists(Plays())["힙합"])
    check("되돌리면 알아서 나눈 곳으로", q.move(Y(1), "") and "[OST] 잔치" in lists(q)["OST"] and q.move(Y(5), "") and q.unknown()["title"] == "곡 5" and "own" not in q.rows[plays.song_id(Y(1))])
    was = q.save; q.save = lambda: False; check("저장이 안 되면 그대로", not q.move(Y(3), "팝") and "곡 3" in lists(q)["힙합"] and not q.move(Y(3), "") and "곡 3" in lists(q)["힙합"]); q.save = was
    # 이 가수 노래 모두: 있는 곡도, 앞으로 듣는 곡도. 따로 옮긴 곡도 같이 가고, 되돌리면 그것까지 그대로
    before = lists(q); r = q.move_singer(Y(1), "재즈"); check("가수의 노래를 모두", r[0] and r[1] == "가수" and r[2] == 3 and set(lists(q)) == {"재즈", "힙합", "발라드", ""}, (r, lists(q)))
    listen(q, Track("새로 들은 곡", "가수", kind="web", page_url=Y(77), duration_ms=200_000), 40); listen(q, Track("남의 곡", "다른 가수", kind="web", page_url=Y(78), duration_ms=200_000), 40)
    s = Plays(); g = {x["name"]: x["songs"] for x in s.public()["genres"]}; check("앞으로 듣는 곡도, 껐다 켜도", "새로 들은 곡" in names(g["재즈"]) and set(names(g[""])) == {"곡 5", "남의 곡"} and all(x["by_who"] and x["who"] == "가수" for x in g["재즈"]), g); check("그 가수의 곡은 안 물어봄", s.unknown()["title"] == "남의 곡" and s.public()["finding"] == 2)
    check("이 곡만 따로", s.move(Y(77), "록") and "새로 들은 곡" in lists(s)["록"] and s.move(Y(77), "")); q.rows.pop(plays.song_id(Y(77))); q.rows.pop(plays.song_id(Y(78))); check("되돌리기", q.undo_singer() and lists(q) == before and not q.undo_singer(), lists(q))
    q.save = lambda: False; check("저장이 안 되면 그대로", not q.move_singer(Y(1), "재즈")[0] and lists(q) == before); q.save = was; q.move_singer(Y(1), "재즈"); check("알아서 나누기로", q.move_singer(Y(1), "")[0] and "재즈" not in lists(q) and not q.singers); q.save()
    for bad in (5, {}, [3, {"name": "가수"}, {"name": 1, "genre": "록"}, {"name": " ", "genre": "록"}]): d = json.loads(path.read_text(encoding="utf-8")); path.write_text(json.dumps({**d, "singers": bad}), encoding="utf-8"); check(f"이상한 가수 표 {str(bad)[:12]}", not Plays().singers and Plays().rows)
    p = Plays(); p.move(Y(3), "힙합"); p.move(Y(6), "발라드"); q = p
    keep = plays.KEEP, plays.FRESH; plays.KEEP, plays.FRESH = 8, 1; q.rows[plays.song_id(Y(6))]["last"] = 1; [listen(q, T(200 + i), 40) for i in range(12)]; check("많아져도 직접 옮긴 곡은 나중에 버림", {plays.song_id(Y(3)), plays.song_id(Y(6))} <= set(q.rows) and len(q.rows) == 8); plays.KEEP, plays.FRESH = keep
    for bad in (5, None, [], {}, ""): path.write_text(json.dumps({"store": genres.WAY, "songs": [row(1, "K-Pop", own=bad)]}), encoding="utf-8"); check(f"이상한 값 {bad!r}은 없는 것", list(lists(Plays())) == ["케이팝"])
    path.unlink()


def follows():
    """0.2.5: 같은 가수 따라가기, 노래방 답, 밈·재미, 그 밖."""
    path = paths.data_dir() / "plays.json"; now = int(time.time()); row = lambda i, title, artist, g=None, **k: {"url": Y(i), "title": title, "artist": artist, "n": 1, "last": now, "g": g, "g_at": now, **k}
    def book(*rows, store=genres.WAY): path.write_text(json.dumps({"store": store, "songs": rows}), encoding="utf-8"); return Plays()
    lists = lambda p: {g["name"]: sorted(names(g["songs"])) for g in p.public()["genres"]}
    sheet = [row(1, "하늘정원 - 첫눈 [가사/Lyrics]", "가사상점", "K-Pop"), row(2, "하늘정원 - 봄비 (Feat.윤슬) [가사/Lyrics]", "가사상점", ""), row(3, "문라이트 - 새벽 [가사/Lyrics]", "가사상점", ""), row(4, "잠 안 올 때 듣는 노래 [가사]", "가사상점", ""), row(5, "하늘정원 - 여름", "하늘정원", None)]
    p = book(*sheet); check("같은 가수의 모르는 곡은 따라감(채널이 달라도), 가사 채널의 다른 가수는 아님", lists(p) == {"케이팝": sorted([sheet[0]["title"], sheet[1]["title"], sheet[4]["title"]]), "": sorted([sheet[2]["title"], sheet[3]["title"]])}, lists(p)); check("따라간 곡도 아직 안 물었으면 물어봄", p.unknown()["title"] == "하늘정원 - 여름")
    p = book(row(1, "봄 OST", "가수", None), row(2, "여름", "가수", "TV Soundtrack"), row(3, "가을", "가수", ""), row(4, "겨울", "가수", "Holiday")); check("드라마 노래와 캐럴은 따라가지 않음", names(next(g for g in p.public()["genres"] if g["name"] == "")["songs"]) == ["가을"], lists(p))
    p = book(row(1, "밤바다", "가", "Karaoke"), row(2, "모르는 곡", "나", ""), row(3, "아는 곡", "다", "Rock"), store="US"); check("노래방 답을 받은 곡과 못 찾은 곡은 한 번 다시 물어봄", p.public()["finding"] == 2 and lists(p) == {"록": ["아는 곡"], "": ["모르는 곡", "밤바다"]}, lists(p)); check("한 번만", Plays().rows[plays.song_id(Y(1))]["g"] is None and json.loads(path.read_text(encoding="utf-8"))["store"] == genres.WAY)
    fun = [row(1, "[카페팝] 커피는 이제 비싸다고 MV", "웃음공장", "K-Pop"), row(2, "[지각팝] 늦잠 - 감히 출근을 하려고 해? MV", "웃음공장", ""), row(3, "라면 먹을래 MV", "웃음공장", None), row(4, "하늘정원 - 첫눈", "하늘정원", "K-Pop"), row(5, "하늘정원 '봄비' 라이브", "웃음공장", "K-Pop"), row(6, "첫눈 [가사]", "가사상점", "")]
    p = book(*fun); ok = p.move(Y(1), "밈·재미"); check("밈·재미로 한 곡을 옮기면 그 채널의 곡도 따라감, 다른 가수로 찾은 곡은 말고", ok and p.along == 2 and lists(p) == {"밈·재미": sorted(x["title"] for x in fun[:3]), "케이팝": sorted([fun[3]["title"], fun[4]["title"]]), "": ["첫눈 [가사]"]}, (p.along, lists(p)))
    check("따라간 곡은 안 물어봄, 껐다 켜도 그대로", Plays().unknown() is None and lists(Plays()) == lists(p)); check("손으로 옮긴 곡이 늘 이김", p.move(Y(3), "힙합") and "라면 먹을래 MV" in lists(p)["힙합"] and p.along == 0); check("되돌리면 따라간 곡도 제자리", p.move(Y(1), "") and p.along == 1 and "밈·재미" not in lists(p), (p.along, lists(p)))
    p = book(*sheet); p.move(Y(4), "밈·재미"); check("가사 채널의 곡을 옮기면 그 곡만", p.along == 0 and lists(p)["밈·재미"] == [sheet[3]["title"]], lists(p)); p.move(Y(3), "밈·재미"); check("가사 채널이어도 가수를 알면 그 가수만", lists(p)["밈·재미"] == sorted([sheet[2]["title"], sheet[3]["title"]]))
    was = p.save; p.save = lambda: False; b = lists(p); check("저장이 안 되면 따라간 것도 그대로", not p.move(Y(1), "밈·재미") and lists(p) == b); p.save = was
    p = book(row(1, "가", "가", "Hardcore"), row(2, "나", "나", "Worldbeat"), row(3, "다", "다", "Country"), row(4, "라", "라", "Country"), row(5, "마", "마", "Country"), row(6, "바", "바", "Reggae", own="Reggae"), row(7, "사", "사", "")); check("한두 곡뿐인 낯선 장르는 그 밖으로, 모르는 곡 바로 위에", lists(p) == {"Country": ["다", "라", "마"], "Reggae": ["바"], "그 밖": ["가", "나"], "": ["사"]} and [g["name"] for g in p.public()["genres"]][-2:] == ["그 밖", ""], lists(p))
    path.unlink()


def english():
    """진짜 답의 모양(2026년 12월에 물어본 것): 한국 곡이 영어 이름으로 오고, 가수는 번호로만 같음."""
    genres.PAUSE_S = 0; R = lambda i, a, t, g, ms: {"artistId": i, "artistName": a, "trackName": t, "primaryGenreName": g, "trackTimeMillis": ms}; asked = []
    who = {"이무진": [{"artistId": 1, "artistName": "Lee Mujin", "primaryGenreName": "K-Pop"}], "버스커 버스커": [{"artistId": 2, "artistName": "Busker Busker", "primaryGenreName": "K-Pop"}], "너드커넥션": [{"artistId": 3, "artistName": "Nerd Connection", "primaryGenreName": "K-Pop"}], "장난꾼": [{"artistId": 4, "artistName": "장난감", "primaryGenreName": "Korean Hip-Hop"}], "첫사랑": [{"artistId": 5, "artistName": "CSR", "primaryGenreName": "K-Pop"}], "가사상점": [{"artistId": 6, "artistName": "Sheet Shop", "primaryGenreName": "Dance"}], "QWER": [{"artistId": 7, "artistName": "QWER", "primaryGenreName": "K-Pop"}]}
    songs = {"이무진 눈이 오잖아": [R(1, "LEE Mujin", "When it snows (feat. HEIZE)", "K-Pop", 232027), R(1, "LEE Mujin", "Episode", "Korean Rock", 205213)], "이무진 없는 곡": [R(1, "LEE Mujin", "Episode", "Korean Rock", 205213)], "버스커 버스커 여수 밤바다": [R(2, "Busker Busker", "Yeosu Night Sea", "K-Pop", 279909), R(9, "코케", "여수 밤바다 : Originally Performed By 버스커 버스커 (Karaoke Version)", "Karaoke", 279831)], "너드커넥션 그대만 있다면": [R(9, "MR", "If only I had you (Summer Day Our X Nerd Connection) (MR)", "K-Pop", 250000)]}
    def answer(url):
        q = dict(genres.urllib.parse.parse_qsl(url.split("?")[1])); asked.append((q["entity"], q["term"])); return {"results": (who if q["entity"] == "musicArtist" else songs).get(q["term"], [])}
    was, genres.get_json = genres.get_json, answer; genres._SINGERS.clear()
    def find(title, ch, ms):
        for a, t in genres.terms({"title": title, "artist": ch, "duration_ms": ms}):
            if g := genres.ask({"title": title, "artist": ch, "duration_ms": ms}, a, t): return g
        return ""
    check("영어 이름으로 온 곡: 같은 가수에 길이가 같은 것", find("이무진 - 눈이 오잖아 (Feat.헤이즈) [가사/Lyrics]", "가사상점", 232000) == "K-Pop"); check("노래방 답은 안 씀", find("버스커 버스커 - 여수 밤바다 [가사/Lyrics]", "가사상점", 280000) == "K-Pop"); check("그 곡이 없으면 가수의 장르", find("이무진 - 없는 곡", "가사상점", 100000) == "K-Pop"); check("답의 제목에 가수 이름이 있어도", find("너드커넥션 - 그대만 있다면", "가사상점", 200000) == "K-Pop")
    check("엉뚱한 사람을 돌려주면 안 믿음", find("장난꾼 - 감히 놀려고 해?", "장난방송", 180000) == ""); check("뒤집어 본 짐작에서 곡 이름과 같은 가수로 안 봄", find("모르는이 - 첫사랑", "가사상점", 200000) == "" and ("musicArtist", "첫사랑") not in asked); check("가사 채널의 이름으로 안 정함", find("잠 안 올 때 [가사]", "가사상점", 200000) == ""); check("가수의 채널이면 가수로", find("내 이름 맑음 MV", "QWER", 200000) == "K-Pop")
    n = len(asked); find("이무진 - 없는 곡", "가사상점", 100000); check("가수는 한 번만 찾음", len(asked) == n + 1, asked[n:]); genres.get_json = was; genres._SINGERS.clear()


def finding():
    R = lambda t, a, g, ms=200_000: {"trackName": t, "artistName": a, "primaryGenreName": g, "trackTimeMillis": ms}
    S = {"title": "아이유(IU) - 밤편지 [Official MV]", "artist": "1theK", "duration_ms": 253_000}
    c = lambda rows, s=S, a="아이유", t="밤편지": genres.choose(rows, s, a, t)
    check("곡과 가수가 맞는 것", c([R("다른 노래", "아이유", "팝"), R("밤편지", "아이유", "K-Pop")]) == "K-Pop")
    check("가수 이름이 영어여도 곡 이름이 같고 길이가 비슷하면", c([R("밤편지 (Through the Night)", "IU", "K-Pop", 252_000)]) == "K-Pop" and c([R("밤편지", "EUN", "Jazz", 100_000)]) == "")
    check("곡이 없으면 그 가수의 흔한 장르", c([R("봄", "아이유", "K-Pop"), R("꽃", "아이유", "K-Pop"), R("잎", "아이유", "Soundtrack")]) == "K-Pop")
    check("한 곡만 맞거나 장르가 갈리면 그 가수의 장르로 안 정함", c([R("봄", "아이유", "K-Pop")]) == "" and c([R("봄", "아이유", "K-Pop"), R("꽃", "아이유", "Rock")]) == "" and c([R("봄", "아이유", "K-Pop"), R("꽃", "아이유", "Rock"), R("잎", "아이유", "Pop"), R("눈", "아이유", "Pop")]) == "")
    check("이름이 비슷하기만 한 가수의 곡으로 안 정함", c([R("봄", "아이유와 친구들", "K-Pop"), R("꽃", "아이유와 친구들", "K-Pop")]) == "")
    B = {"title": "나비 이야기", "artist": "웃긴방송", "duration_ms": 200_000}; check("한 글자 가수 이름이 제목에 섞여 있어도 그 가수로 안 봄", c([R("이야기", "비", "K-Pop", 90_000), R("나비", "비", "K-Pop", 90_000)], B, "", "나비 이야기") == "" and c([R("나비 이야기", "비", "K-Pop", 100_000)], {**B, "artist": "비"}, "비", "나비 이야기") == "K-Pop")
    check("엉뚱한 답과 이상한 답은 모름", c([R("Night", "Someone", "Rock")]) == "" and c(None) == "" and c([5, {}, {"primaryGenreName": 3}, {"primaryGenreName": "Rock"}]) == "")
    g = genres.group; check("장르 이름", [g(x) for x in ("K-Pop", "Korean Hip-Hop", "Hip-Hop/Rap", "R&B/Soul", "Korean Indie", "Indie Pop", "J-Pop", "Rock", "Pop", "Holiday", "발라드", "Worldbeat", "Comedy", "")] == ["케이팝", "힙합", "힙합", "알앤비·소울", "인디", "인디", "제이팝", "록", "팝", "캐럴", "발라드", "Worldbeat", "밈·재미", ""])
    check("한 시간짜리 모음은 안 물어봄", genres.terms({"title": "겨울 노래 모음", "duration_ms": 3_600_000}) == [] and genres.terms(S)[0][1] == "밤편지", genres.terms(S))
    sent = []; genres.get_json = lambda u: sent.append(u) or {"results": [R("밤편지", "아이유", "K-Pop")]}
    check("곡 이름과 가수만 보냄", genres.ask(S, "아이유", "밤편지") == "K-Pop" and sent[0].startswith("https://itunes.apple.com/search?term=") and set(p.split("=")[0] for p in sent[0].split("?")[1].split("&")) == {"term", "country", "media", "entity", "limit"})
    check("미국 스토어에서 찾음(한국 스토어는 곡이 안 나옴)", "country=US" in sent[0]); genres.PAUSE_S = 0; logs = []; genres.log.info, was = (lambda m, *x: logs.append(m % x)), genres.log.info
    genres.ask(S, "아이유", "밤편지"); genres.get_json = lambda u: {"results": []}; genres.ask(S, "아이유", "밤편지"); genres.get_json = lambda u: {"results": [R("다른 곡", "남", "Pop")]}; genres.ask(S, "아이유", "밤편지"); genres.log.info = was
    check("답이 몇 개였는지 기록에 남고 곡 이름은 안 남음", logs == ["genre: 1 results, matched", "genre: 0 results, not matched", "genre: 1 results, not matched"], logs)


async def app():
    core = Core(asyncio.get_running_loop()); core.settings.update({"lyrics": False, "skip_sponsors": False}); ev = []
    async def sub(m): ev.append(m["kind"])
    core.subscribers.add(sub)
    async def cov(ts): pass
    core._load_covers = cov
    p = core.player; p.play = lambda t, ms=0: (setattr(p, "track", t), setattr(p, "playing", True))
    async def ready(t, say=None): t.found_at = time.time()
    core._make_ready = ready; pos = [0]; type(p).position_ms = property(lambda self: pos[0]); clock = [100.0]; real = time.monotonic; kcore.time = NS(monotonic=lambda: clock[0], time=time.time)
    def sec(n, moving=True):
        for _ in range(n): clock[0] += 1; pos[0] += 1000 * moving; core._count_plays()
    mine = lambda: core.library_public()["mine"]
    a = T(1); await core._add([a, T(2)], True); sec(25); p.paused = True; sec(60); p.paused = False; check("멈춘 동안은 안 셈", mine()["top"] == [])
    sec(60, False); check("소리가 안 나가면 안 셈", mine()["top"] == []); clock[0] += 5000; pos[0] += 1000; core._count_plays(); check("PC가 잠들었다 깬 시간은 안 셈", mine()["top"] == [])
    ev.clear(); sec(10); await asyncio.sleep(0); check("30초를 넘으면 세고 화면에 알림", [r["n"] for r in mine()["top"]] == [1] and ev.count("library") == 1); sec(100); check("한 번 들을 때 한 번", mine()["top"][0]["n"] == 1)
    await core._play_local(a, 60_000, again=True); sec(60); check("끊겨서 다시 연 곡은 또 안 셈", mine()["top"][0]["n"] == 1)
    run = NS(track=a, phase="live", now_moving=True, speed=1.0, now_ms=0, played_ms=0, bitrate_k=0, queue_pos=0, reason=""); core.together = {"guild_id": "1", "run": run}; core._song_started(a, 90_000); sec(60); check("공유로 옮겨도 또 안 셈", mine()["top"][0]["n"] == 1)
    b = core.queue[1]; core.index = 1; run.track = b; core._song_started(b); run.now_moving = False; sec(50); check("공유: 통화방에 안 나가는 동안은 안 셈", len(mine()["top"]) == 1); run.now_moving = True; sec(31); check("공유: 통화방에 나간 곡도 셈", len(mine()["top"]) == 2)
    core.together = None; core.party.role = "guest"; core._song_started(a); core.index = 0; g = core.party.guest; sec(60); check("남의 같이 듣기를 듣는 동안은 안 셈", g and mine()["top"][-1]["n"] == 1); core.party.role = ""
    for op, left in (("recent_remove", lambda l: l["recent"]), ("top_remove", lambda l: l["mine"]["top"]), ("genre_remove", lambda l: l["mine"]["genres"][0]["songs"] if l["mine"]["genres"] else [])):
        n = len(left(core.library_public())); r = await core.lib_act(op, song={"url": Y(1), "title": "곡 1"}); check(f"빼기 {op}: 그 목록에서만", r["ok"] and len(left(core.library_public())) == n - 1 and Y(1) not in [s["url"] for s in left(core.library_public())])
    check("저장된 최근 목록에서도 빠짐", Y(1) not in (paths.data_dir() / "recent.json").read_text(encoding="utf-8")); check("다시 들으면 1번부터", core.plays.rows["v0000000001"]["n"] == 0)
    listen(core.plays, T(2), 40); r = await core.lib_act("genre_move", song={"url": Y(2), "title": "곡 2"}, genre="재즈"); check("앱에서 옮기기", r["ok"] and [g["name"] for g in mine()["genres"]] == ["재즈"] and json.loads((paths.data_dir() / "plays.json").read_text(encoding="utf-8"))["songs"][-1].get("own") == "재즈", r); core._genre_more.clear()
    r = await core.lib_act("genre_move", song={"url": Y(2), "title": "곡 2"}, genre=""); check("되돌리면 안 물어본 곡은 물어봄", r["ok"] and core._genre_more.is_set() and [g["name"] for g in mine()["genres"]] == [""]); check("없는 곡과 긴 이름은 안 됨", not (await core.lib_act("genre_move", song={"url": Y(77), "title": "x"}, genre="팝"))["ok"] and not (await core.lib_act("genre_move", song={"url": Y(2), "title": "x"}, genre="가" * 41))["ok"])
    # 장르 찾기: 하나씩, 안 되면 쉬었다 다시, 아는 곡은 다시 안 물어봄
    asked = []; down = [True]
    def ask(song, artist, title):
        asked.append((song["title"], real()))
        if down[0]: down[0] = False; raise OSError("먹통")
        return "K-Pop" if song["title"] != "곡 7" else ""
    genres.ask = ask; kcore.GENRE_FIRST_S, kcore.GENRE_GAP_S, kcore.GENRE_REST_S = .05, .02, .2; [listen(core.plays, T(i) if i != 7 else Track("곡 7", "남", duration_ms=200_000, kind="web", page_url=Y(7)), 40) for i in (5, 6, 7)]
    job = asyncio.create_task(core._find_genres()); await asyncio.sleep(.02); check("켜자마자는 안 물어봄", not asked); await asyncio.sleep(.13); check("서비스가 안 되면 쉼", len(asked) == 1); await asyncio.sleep(.6)
    got = {g["name"]: sorted(names(g["songs"])) for g in mine()["genres"]}; check("장르별 목록, 모르는 곡은 따로", got == {"케이팝": ["곡 2", "곡 5", "곡 6"], "": ["곡 7"]} and mine()["genres"][-1]["name"] == "" and mine()["finding"] == 0, got)
    n = len(asked); listen(core.plays, T(5), 40); core._genre_more.set(); await asyncio.sleep(.1); check("아는 곡은 다시 안 물어봄", len(asked) == n)
    listen(core.plays, T(8), 40); core._genre_more.set(); await asyncio.sleep(.1); check("새 곡만 물어봄", [x[0] for x in asked[n:]] == ["곡 8"]); core.plays.rows["v0000000007"]["g_at"] -= plays.RETRY_S + 9; check("못 찾은 곡은 한 달 뒤에 다시", core.plays.unknown()["title"] == "곡 7"); job.cancel()
    kcore.time = time; core.presence.shutdown(); cleanup.wipe(remote_logout=False); check("모두 지우면 아무것도 안 남음", not paths.data_dir().exists())


counting(); other_store(); marks(); follows(); english(); finding(); asyncio.run(app()); print("모두 통과")
