"""가사: 읽기, 맞는 곡 고르기, 캐시와 싱크 저장, 먹통일 때. LRCLIB 자리에는 저장해 둔 모양의 가짜 답을 씀."""
import asyncio, json, os, sys, tempfile, time, urllib.parse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import lyrics, media, sponsor, titles
from karly_app.core import Core
from karly_app.lyrics import LyricStore, choose, parse, song_key
from karly_app.media import Track


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
def res(name, who, dur, text="[00:01.00] 한 줄"): return {"trackName": name, "artistName": who, "duration": dur, "syncedLyrics": text, "plainLyrics": "x"}
def yt(title, ch, sec=250, v="abcdefghijk"): return Track(title, ch, kind="web", page_url=f"https://www.youtube.com/watch?v={v}", duration_ms=sec * 1000)

g = titles.guesses
check("제목 가려내기", g("[MV] IU(아이유) _ Through the Night(밤편지)", "1theK")[:2] == [("IU", "Through the Night"), ("IU", "밤편지")] and g("NewJeans (뉴진스) 'Ditto' Official MV", "HYBE LABELS")[0] == ("NewJeans", "Ditto")
      and g("YOASOBI「アイドル」 Official Music Video", "Ayase")[0] == ("YOASOBI", "アイドル") and g("밤편지", "IU - Topic") == [("IU", "밤편지")] and g("AC/DC - Back In Black (Official 4K Video)", "acdcVEVO")[0] == ("AC/DC", "Back In Black")
      and g("Queen - Don't Stop Me Now (Official Video)", "Queen Official")[0] == ("Queen", "Don't Stop Me Now") and g("", "") == [])
check("가사 읽기: 여러 시간, 소수 자리, 빈 줄, 밀린 값, 낱말 시간", parse("[ar:가수]\n[offset:500]\n[00:10.5]나\n[00:01.00][01:02.250] 가\n[00:20]\n[00:21.00]<00:21.00>다 <00:21.50>라\n그냥 글") == [[500, "가"], [10_000, "나"], [19_500, ""], [20_500, "다 라"], [61_750, "가"]], parse("[offset:500]\n[00:10.5]나"))
t = yt("아이유 - 밤편지 [가사]", "노래채널"); pick = lambda *rows, tr=t: (choose(list(rows), tr, "아이유", "밤편지") or {}).get("duration")
check("고르기: 길이가 가까운 것", pick(res("밤편지", "아이유", 256), res("밤편지", "아이유", 251)) == 251)
check("고르기: 다른 노래, 다른 가수, 길이가 많이 다른 판, 시간 없는 가사는 안 씀", pick(res("다른 노래", "아이유", 250)) is None and pick(res("밤편지", "다른 사람", 256)) is None and pick(res("밤편지", "아이유", 262)) is None
      and pick({**res("밤편지", "아이유", 250), "syncedLyrics": None}) is None and choose({"엉뚱": 1}, t, "a", "b") is None and choose([3, None], t, "a", "b") is None)
check("고르기: 길이를 모르는 곡은 가수가 맞을 때만", pick(res("밤편지", "아이유", 250), tr=yt("아이유 - 밤편지", "x", 0)) == 250 and pick(res("밤편지", "다른 사람", 250), tr=yt("아이유 - 밤편지", "x", 0)) is None)
asked, answer = [], {"밤편지": [res("밤편지", "아이유", 250, "[00:01.00]가\n[00:05.00]나")]}
def fake(u, timeout=6): q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(u).query)); asked.append(q); return answer.get(q.get("track_name"), [])
lyrics.get_json = fake; st = LyricStore()
check("찾기와 캐시: 두 번째는 안 물어봄", st.load(t) == ([[1000, "가"], [5000, "나"]], 0) and st.load(t) == ([[1000, "가"], [5000, "나"]], 0) and len(asked) == 1 and asked[0] == {"track_name": "밤편지", "artist_name": "아이유"}, asked)
# 앞은 맞는데 뒤로 가며 어긋난 가사: 진짜로 있었던 두 가사의 시각 그대로(글은 지어낸 것). 후렴이 되풀이될 때 줄 사이가 다름
from karly_app.lyrics import bent, shares
W = {c: f"{c}로 시작하는 지어낸 줄" for c in "가나다라마바사아자차카타파하거"}
stamp = lambda rows: "\n".join(f"[{int(a // 60):02d}:{a % 60:05.2f}]{' / '.join(W[c] for c in x)}" for a, x in rows)
OFF = stamp([(8.7, "가"), (15.0, "나"), (19.0, "다"), (24.2, "라"), (30.7, "마"), (34.6, "바"), (40.8, "사"), (48.4, "아자"), (56.3, "차"), (61.5, "카"), (63.1, "타"), (68.0, "파"), (87.1, "아자"), (95.5, "차"), (103.4, "카"), (108.4, "타"), (110.8, "파가"), (118.6, "다"), (129.4, "가나"), (134.7, "다"), (145.1, "하하"), (150.8, "거")])
GOOD = stamp([(8.9, "가"), (14.9, "나"), (19.4, "다"), (24.5, "라"), (31.2, "마"), (35.1, "바"), (40.9, "사"), (48.7, "아"), (57.0, "자"), (59.7, "차"), (63.7, "카"), (67.8, "타"), (88.1, "사"), (96.2, "아"), (104.2, "자"), (107.0, "차"), (111.0, "카"), (114.8, "타"), (118.6, "가"), (125.8, "나"), (129.9, "다"), (135.2, "가"), (141.8, "나"), (145.6, "다"), (151.4, "하"), (155.1, "하"), (158.9, "하"), (163.0, "거")])
check("어긋난 가사 알아보기", bent(parse(OFF)) and not bent(parse(GOOD)) and not bent([]) and not bent([[0, "가"]] * 30) and shares(parse(OFF), parse(GOOD)) > .7 and shares(parse(OFF), [[0, "아주 다른 노래"]]) == 0)
odd, fine, talk = {**res("은하수", "십센치", 171, OFF), "albumName": "일집", "id": 1}, {**res("Milky Way", "십센치", 173, GOOD), "albumName": "일집", "id": 2}, []
def shelf(u, timeout=6):
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(u).query)); talk.append(q); return [odd, fine, {**res("딴 곡", "십센치", 171, GOOD.replace("지어낸", "모르는")), "id": 3}] if q.get("q") == "십센치 일집" else [odd] if q.get("track_name") == "은하수" else []
lyrics.get_json, keep = shelf, lyrics.get_json; song171 = yt("십센치 - 은하수 [가사/Lyrics]", "노래채널", 171, "milkymilky1")
check("어긋났으면 같은 음반에서 멀쩡한 것으로, 한 번만 더 물음", lyrics.look(song171)[0] == parse(GOOD) and len(talk) == 2, talk)
fine["syncedLyrics"] = GOOD.replace("지어낸", "모르는"); check("글이 다른 노래로는 안 바꿈", lyrics.look(song171)[0] == parse(OFF)); fine["syncedLyrics"], fine["duration"] = GOOD, 190; check("길이가 다른 판으로도 안 바꿈", lyrics.look(song171)[0] == parse(OFF)); fine["duration"] = 173
check("직접 찾기: 멀쩡한 것이 위에", [r["id"] for r in lyrics.by_hand("은하수", "십센치", song171)] == [2, 1])
shop = LyricStore(); shop._keep(shop.dir / f"{song_key(song171)}.json", {"at": int(time.time()), "lines": parse(OFF), "cuts": [], "cut_ms": 0, "by": 2}); shop.set_offset(song171, 1500)
check("0.2.2가 저장해 둔 어긋난 가사는 다시 찾고, 그때 맞춰 둔 싱크는 지움", shop.load(song171)[0] == parse(GOOD) and shop.offset(song171) == 0); talk.clear(); check("다음부터는 안 물음", shop.load(song171)[0] == parse(GOOD) and not talk)
# 영어 제목으로만 올라온 한국 노래
def shop_en(u, timeout=6):
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(u).query)); talk.append(q)
    if "itunes" in u: return {"results": [{"artistName": "Sipcenti", "trackName": "Spring End", "trackTimeMillis": 261_000}, {"artistName": "딴이", "trackName": "Other", "trackTimeMillis": 100_000}]}
    return [{**res("Spring End", "Sipcenti", 261, EN[0]), "id": 9}] if q.get("track_name") == "Spring End" else []
EN = [GOOD]; lyrics.get_json = shop_en; en = yt("십센치 - 봄의 끝 [가사]", "노래채널", 262, "springspri1"); check("영어 제목으로만 올라온 곡: 길이가 같은 영어 이름으로 찾음", lyrics.look(en)[0] == parse(GOOD))
EN[0] = "[00:01.00]only english words here\n[00:02.00]the end of my you"; check("한국어 가사가 아니면 안 씀", lyrics.look(en)[0] == []); EN[0] = GOOD; check("길이를 모르거나 멀면 안 물음", lyrics.look(yt("십센치 - 봄의 끝", "x", 0, "springspri2"))[0] == [] and lyrics.look(yt("십센치 - 봄의 끝", "x", 240, "springspri3"))[0] == [])
lyrics.get_json = keep
# 시간 없는 가사와 연주곡: 시간 붙은 것이 없을 때만, 가수까지 맞을 때만, 더 묻지 않고
P = lambda w, **x: {**res("달빛", "가수", 200, None), "plainLyrics": w, "syncedLyrics": None, "id": 9, **x}; moon = yt("가수 - 달빛", "가수", 200, "ppppppppppp"); asked.clear(); answer["달빛"] = [P("첫 줄\n\n\n둘째 줄\n")]
check("시간 없는 가사도 알려 줌", st.load_all(moon) == ([], 0, ["첫 줄", "", "둘째 줄"], False) and st.load(moon) == ([], 0) and len(asked) <= 5, asked); n = len(asked); st.load_all(moon); check("그것도 캐시에", len(asked) == n)
answer["달빛"] = [P("첫 줄"), {**res("달빛", "가수", 201, "[00:01.00]시간"), "id": 10}]; check("다시 찾기: 시간 붙은 것이 있으면 그것", st.load_all(moon)[2] and st.load_all(moon, again=True) == ([[1000, "시간"]], 0, [], False) and "plain" not in json.loads((st.dir / f"{song_key(moon)}.json").read_text(encoding="utf-8")))
(st.dir / f"{song_key(moon)}.json").unlink(); answer["달빛"] = [P("남의 노래", artistName="다른 사람")]; check("가수가 다르면 시간 없는 가사도 안 보임", st.load_all(moon) == ([], 0, [], False))
answer["달빛"] = [P(None, instrumental=True)]; check("연주곡", st.load_all(moon, again=True) == ([], 0, [], True)); answer["달빛"] = [P(None, instrumental=True), P("글", id=11)]; check("글이 있으면 연주곡이라고 안 함", st.load_all(moon, again=True) == ([], 0, ["글"], False))
f = st.dir / f"{song_key(moon)}.json"; f.write_text('{"at": %d, "lines": [], "cuts": [], "cut_ms": 0, "by": %d}' % (time.time(), lyrics.FOUND_BY)); check("0.1.10이 적어 둔 '없음'은 한 번만 다시 물음", st.load_all(moon)[2] == ["글"]); n = len(asked); st.load_all(moon); check("그다음에는 안 물음", len(asked) == n)
f.write_text('{"at": %d, "lines": [], "plain": 3}' % time.time()); check("깨진 칸이어도 다시 찾음", st.load_all(moon)[2] == ["글"]); f.unlink(); del answer["달빛"]
asked.clear(); no = yt("없는 노래", "누구", v="nnnnnnnnnnn"); check("못 찾은 것도 하루는 기억, 묻는 건 아홉 번까지", st.load(no) == ([], 0) and 0 < len(asked) <= 9 and st.load(no) == ([], 0) and len(asked) <= 9, asked)
# 아무것도 못 찾으면 몇 번 더. 가수와 길이는 까다롭게 봄
(st.dir / f"{song_key(no)}.json").write_text('{"at": %d, "lines": [], "plain": [], "by": 2}' % time.time()); asked.clear(); st.load(no); check("전 버전이 못 찾은 곡은 한 번 다시 물음", asked); asked.clear()
nn = yt("이무진 - 잠깐 시간 될까 / Kpop / Lyrics / 가사", "NN Music", 200, "nnmusic0001"); answer["잠깐 시간 될까"] = [res("잠깐 시간 될까", "이무진", 201)]; check("제목 뒤에 말이 붙은 영상", lyrics.find(nn)[0] and asked[0] == {"track_name": "잠깐 시간 될까", "artist_name": "이무진"}, asked)
def only(rows, title, ch="채널", sec=200): asked.clear(); lyrics.get_json = lambda u, timeout=6: (lambda q: (asked.append(q), rows if "artist_name" not in q and "q" not in q else [])[1])(dict(urllib.parse.parse_qsl(urllib.parse.urlparse(u).query))); got = lyrics.find(yt(title, ch, sec))[0]; lyrics.get_json = fake; return bool(got)
check("가수가 로마자로 적힌 노래: 긴 제목이 똑같고 길이가 맞고 하나뿐일 때만", only([res("잠깐 시간 될까", "Lee Mujin", 201)], "이무진 - 잠깐 시간 될까") and not only([res("잠깐 시간 될까", "Lee Mujin", 203)], "이무진 - 잠깐 시간 될까") and not only([res("잠깐 시간 될까", "Lee Mujin", 201), res("잠깐 시간 될까", "딴 사람", 200)], "이무진 - 잠깐 시간 될까") and not only([res("신호등", "딴 사람", 200)], "이무진 - 신호등") and not only([res("잠깐 시간 될까요", "딴 사람", 200)], "이무진 - 잠깐 시간 될까"))
def tries(title, ch="채널"): t0 = yt(title, ch); a = [(x, n, {"track_name": n}) for x, n in titles.guesses(title, ch)]; return [(x, n) for x, n, _ in lyrics.more_tries(title, t0, a)]
check("더 물어보는 것: 빗금, 한글만, 그림 글자", ("이무진", "신호등") in tries("이무진 / 신호등") and ("IU", "밤편지") in tries("IU - 밤편지 Through the Night") and ("QWER", "고민중독") in tries("QWER - 🎵 고민중독 🎶"), [tries(x) for x in ("이무진 / 신호등", "IU - 밤편지 Through the Night", "QWER - 🎵 고민중독 🎶")])
check("더 물어보는 수는 정해져 있음", all(len(tries(x)) <= lyrics.MORE_TRIES for x in ("가 / 나", "a", "가나 ab - 다라 cd / 마바", "♡")))
f1, f2 = Track("곡", "가수", duration_ms=9000, src="/a/x.flac"), Track("곡", "가수", duration_ms=9000, src="/b/y.flac"); check("내 PC 파일은 옮겨도 같은 곡, 경로는 안 남음", song_key(f1) == song_key(f2) != song_key(Track("곡", "다른 가수", duration_ms=9000)))
for i in range(230): lyrics.KEEP_SONGS = 200; st.load(yt("없음", "", v=f"q{i:010d}")) if i > 205 or i < 5 else (st.dir / f"z{i}.json").write_text('{"at":0,"lines":[[1,"x"]]}')
check("캐시는 200곡까지", len(list(st.dir.glob("*.json"))) == 200)
st.set_offset(t, 700); st.set_offset(f1, -99_999_999); again = LyricStore(); check("싱크: 곡마다 저장, 껐다 켜도 남음, 1분까지만", again.offset(t) == 700 and again.offset(f2) == -60_000 and (again.set_offset(t, 0), LyricStore().offset(t))[1] == 0)
(Path(H) / "data" / "lyric_sync.json").write_text("깨진 파일"); check("저장 파일이 깨져도 켜짐", LyricStore().sync == {})

# ---- 뮤직비디오: 앞 10초, 가운데 30초, 끝 20초가 음악이 아님. 영상 310초, 노래는 250초
mv, CUTS = yt("아이유 - 밤편지 M/V", "아이유", 310, "mmmmmmmmmmm"), [(0, 10_000), (100_000, 130_000), (290_000, 310_000)]
song = "[00:01.00]가\n[01:29.00]나\n[01:31.00]다"; answer["밤편지"] = [res("밤편지", "아이유", 250, song)]
check("뮤직비디오: 구간을 모르면 길이가 달라서 못 씀(전에는 늘 이랬음)", lyrics.find(mv) == ([], 0))
MV, cut = lyrics.find(mv, CUTS); check("뮤직비디오: 구간을 알면 그 가사를 찾아 영상 시간으로 옮김", MV == [[11_000, "가"], [99_000, "나"], [131_000, "다"]] and cut == 60_000, MV)
full = yt("아이유 - 밤편지 M/V", "아이유", 250, "fffffffffff"); check("구간이 있어도 영상 길이에 맞는 가사면 안 옮김", lyrics.find(full, [(0, 10_000)]) == ([[1000, "가"], [89_000, "나"], [91_000, "다"]], 0))
answer["밤편지"] = [{**res("밤편지", "아이유", 310, song.replace("가", "틀린 시간")), "id": 91}, {**res("밤편지", "아이유", 250, song), "id": 92}]; check("길이만 영상에 맞춰 적고 시간은 음반의 것인 가사보다, 음반 길이의 가사를 옮긴 것", lyrics.find(mv, CUTS)[0] == MV)
answer["밤편지"] = [res("밤편지", "아이유", 250, song)]; near = yt("아이유 - 밤편지 M/V", "아이유", 256, "eeeeeeeeeee"); check("앞에 6초만 붙은 영상: 전에는 6초 빨리 나오던 것", lyrics.find(near)[0][0][0] == 1000 and lyrics.find(near, [(0, 6000)])[0][0][0] == 7000)
old = st.dir / f"{song_key(mv)}.json"; old.write_text('{"at": %d, "lines": [], "plain": [], "by": %d}' % (time.time(), lyrics.FOUND_BY)); asked.clear()
check("전에 못 찾았다고 적어 둔 것이 새 답을 막지 않음", st.load(mv, None) == ([], 0) and not asked and st.load(mv, CUTS)[1] == 60_000 and asked); asked.clear()
check("다음부터는 캐시, 구간을 모를 때도 옮긴 것 그대로", st.load(mv, CUTS)[0] == MV and st.load(mv, None) == (MV, 60_000) and not asked)
(st.dir / f"{song_key(near)}.json").write_text('{"at": 0, "lines": [[1000, "옛"]]}'); check("옛 캐시: 구간이 없는 곡은 그대로 쓰고, 있으면 다시 찾음", st.load(near, []) == ([[1000, "옛"]], 0) and not asked and st.load(near, [(0, 6000)])[0][0] == [7000, "가"])
st.set_offset(near, 6000); check("틀린 시간에 손으로 맞춘 값이 옮긴 가사에 또 더해지지 않음", st.offset(near) == 6000 and st.offset(near, 6000) == 0 and (st.set_offset(near, 300, 6000), LyricStore().offset(near, 6000), LyricStore().offset(near))[1:] == (300, 6000)); st.set_offset(near, 0); st.set_offset(near, 0, 6000)
answer["밤편지"] = [res("밤편지", "아이유", 250, "[00:01.00]가\n[00:05.00]나")]


# ---- 직접 고르기: 그 곡은 늘 그 가사, 캐시를 비워도 번호로 다시, 없어졌으면 저절로 찾은 것으로
own = yt("아이유 - 밤편지", "아이유", 250, "ooooooooooo"); row = {**res("밤편지 (다른 판)", "아이유", 250, "[00:03.00]고른 것"), "id": 77}; st.load(own); asked.clear(); st.pick(own, row)
check("직접 고른 가사", st.load_all(own) == ([[3000, "고른 것"]], 0, [], False) and LyricStore().load(own)[0] == [[3000, "고른 것"]] and not asked and st.load_all(own, again=True)[0] == [[3000, "고른 것"]]); check("구간을 알면 그 가사도 옮김", st.load(yt("아이유 - 밤편지", "아이유", 260, "ooooooooooo"), [(0, 10_000)]) == ([[13_000, "고른 것"]], 10_000))
import urllib.error
(st.dir / f"{song_key(own)}.json").unlink(); lyrics.get_json = lambda u, timeout=6: row if u.endswith("/get/77") else []; check("캐시를 비워도 고른 것 그대로", st.load(own)[0] == [[3000, "고른 것"]] and st.load(own)[0])
def down(u, timeout=6): raise OSError("먹통")
(st.dir / f"{song_key(own)}.json").write_text("깨짐"); lyrics.get_json = down
try: st.load(own); check("먹통이면 예외", False)
except OSError: check("먹통이어도 고른 것은 안 잊음", LyricStore().picks[song_key(own)] == 77)
def gone(u, timeout=6):
    if "/get/" in u: raise urllib.error.HTTPError(u, 404, "", {}, None)
    return fake(u)
lyrics.get_json = gone; check("없어진 가사면 저절로 찾은 것으로", st.load(own)[0] == [[1000, "가"], [5000, "나"]] and song_key(own) not in LyricStore().picks); lyrics.get_json = fake
st.pick(own, {**row, "syncedLyrics": None, "plainLyrics": "글만\n둘"}); check("시간 없는 것도 고를 수 있음", st.load_all(own) == ([], 0, ["글만", "둘"], False)); check("되돌리기", st.unpick(own) and st.load(own)[0][0] == [1000, "가"] and not st.unpick(own))
(Path(H) / "data" / "lyric_picks.json").write_text('{"a": "x"}'); check("고른 것의 파일이 깨져도 켜짐", LyricStore().picks == {})
lyrics.get_json = lambda u, timeout=6: [3, None, {"id": "x"}, {**res("가", "나", 240), "id": 1}, {**res("가", "나", 251), "id": 2}, {**P("글"), "id": 3, "duration": 250}, {**res("가", "나", 250, "시간이 아님"), "id": 4, "plainLyrics": ""}]; check("직접 찾기: 시간 있는 것, 길이가 가까운 것부터", [r["id"] for r in lyrics.by_hand(" 가  나 ", "", t)] == [2, 1, 3]); lyrics.get_json = fake


async def app():
    sponsor.lookup = lambda v, d=0, timeout=3: []
    core = Core(asyncio.get_running_loop()); got = []
    async def sub(m): got.append(m["data"]["state"]) if m["kind"] == "lyrics" else None
    core.subscribers.add(sub); core.queue = [t, no, yt("먹통", "", v="ddddddddddd")]
    async def on(i): core.index = i; core._song_started(core.current); await asyncio.sleep(.25)
    await on(0); s = core.snapshot()["lyrics"]; check("앱: 곡이 나오면 가사가 옴", got == ["loading", "ok"] and s["track_id"] == t.id and len(s["lines"]) == 2)
    lyrics.get_json = lambda u, timeout=6: [{**res("밤편지", "딴 판", 252, "[00:02.00]고른 줄"), "id": 5}]; r = await core.lyric_search(); check("앱: 직접 찾기는 짐작한 이름으로 시작", r["ok"] and (r["artist"], r["title"]) == ("아이유", "밤편지") and r["rows"] == [{"id": 5, "title": "밤편지", "artist": "딴 판", "album": "", "ms": 252_000, "timed": True, "bent": False, "first": "고른 줄", "on": False}], r)
    check("앱: 다른 곡이나 없는 번호는 거절", not (await core.lyric_pick("x", 5))["ok"] and not (await core.lyric_pick(t.id, 6))["ok"]); check("앱: 고르면 바로 바뀌고 표시", (await core.lyric_pick(t.id, 5))["ok"] and core.lyrics["lines"] == [[2000, "고른 줄"]] and core.lyrics["picked"] and (await core.lyric_search("밤편지", ""))["rows"][0]["on"])
    lyrics.get_json = fake; check("앱: 되돌리기", (await core.lyric_auto())["ok"] and core.lyrics["lines"][0] == [1000, "가"] and not core.lyrics["picked"] and not (await core.lyric_auto())["ok"]); got.clear(); got += ["loading", "ok"]
    def bad(u, timeout=6): raise OSError("먹통")
    lyrics.get_json = bad; r = await core.lyric_search("가", "나"); check("앱: 먹통이면 말해 주고 이름은 남음", not r["ok"] and r["title"] == "가" and r["message"]); lyrics.get_json = fake
    check("앱: 싱크 맞추기", core.set_lyric_sync(500)["ok"] and core.snapshot()["lyrics"]["offset_ms"] == 500 and core.lyric_store.offset(t) == 500)
    await on(1); check("앱: 없으면 없다고, 싱크는 못 맞춤", core.lyrics["state"] == "none" and not core.set_lyric_sync(500)["ok"])
    def dead(u, timeout=6): raise OSError("먹통")
    lyrics.get_json = dead; await on(2); check("앱: 먹통이면 조용히", core.lyrics["state"] == "error"); await on(0); check("앱: 돌아오면 캐시와 싱크 그대로", core.lyrics["state"] == "ok" and core.lyrics["offset_ms"] == 500)
    check("앱: 찾은 곡에는 다시 찾기가 없음", not (await core.find_lyrics_again())["ok"]); await on(1); got.clear(); answer["없는 노래"] = [{**res("없는 노래", "누구", 250), "syncedLyrics": None, "plainLyrics": "가\n나"}]
    r = await core.find_lyrics_again(); await asyncio.sleep(.05); check("앱: 다시 찾는데 아직 먹통이면 그렇다고", r["ok"] and got == ["loading", "error"]); lyrics.get_json = fake; r = await core.find_lyrics_again(); check("앱: 다시 찾으면 시간 없는 가사가 옴", r["ok"] and core.lyrics["state"] == "none" and core.lyrics["plain"] == ["가", "나"] and core.lyrics["instrumental"] is False)
    del answer["없는 노래"]; lyrics.get_json = dead; await on(0)
    await core.save_settings({"lyrics": False}); check("앱: 끄면 사라지고 묻지 않음", core.lyrics["state"] == "off"); await asyncio.sleep(.05); n = len(got); await on(1); check("앱: 꺼 둔 동안에는 조용함", len(got) == n)
    await core.save_settings({"lyrics": True}); await asyncio.sleep(.2); check("앱: 켜면 지금 곡부터", core.lyrics["track_id"] == no.id); 
    # 건너뛰기를 켜든 끄든 같은 시간의 가사, 끈 채로는 소리를 안 건드림
    lyrics.get_json = fake; answer["밤편지"] = [res("밤편지", "아이유", 250, song)]; n = []; sponsor.lookup = lambda v, d=0, timeout=3: (n.append(v), CUTS if v[0] == "m" else [])[1]; core._sponsor_rest = 0
    async def mv_on(skip, say=None): m = yt("아이유 - 밤편지 M/V", "아이유", 310, "mmmmmmmmmmm"); core.settings.update({"skip_sponsors": skip}); core.queue = [m]; await on(0); return m, core.lyrics
    for f in st.dir.glob("*.json"): f.unlink()
    a, la = await mv_on(False); b, lb = await mv_on(True); check("앱: 건너뛰기를 꺼도 켜도 가사가 영상 시간에 맞음", la["lines"] == lb["lines"] == MV and a.skips == [] and b.skips == CUTS and la["state"] == "ok", (la, a.skips, b.skips))
    check("앱: 화면에는 건너뛸 구간만 보냄", "cuts" not in core.snapshot()["queue"][0])
    core.settings.update({"skip_sponsors": False}); await core._skips_changed(); check("앱: 끄면 구간은 기억하되 소리는 그대로", b.skips == [] and b.cuts == CUTS and len(n) == 2, n)
    # 구간 서비스가 느리면 가사부터 찾고, 답이 오면 다시 맞춤
    from karly_app import core as kc
    for f in st.dir.glob("*.json"): f.unlink()
    kc.CUTS_WAIT_S = .1; sponsor.lookup = lambda v, d=0, timeout=3: (time.sleep(.4), CUTS)[1]; got.clear(); m, _ = await mv_on(False); first = core.lyrics["state"]; await asyncio.sleep(.5)
    check("앱: 구간을 늦게 알면 그때 다시 맞춤", first == "none" and core.lyrics["state"] == "ok" and core.lyrics["lines"][0][0] == 11_000, (first, core.lyrics["state"]))
    def off(v, d=0, timeout=3): n.append("x"); raise OSError
    sponsor.lookup = off; m, l = await mv_on(False); check("앱: 구간 서비스가 먹통이면 저장해 둔 가사를 그대로", l["state"] == "ok" and l["lines"][0][0] == 11_000)
    ready, media.get_ready = media.get_ready, lambda t, say=None: t; core._sponsor_rest = 0; sponsor.lookup = lambda v, d=0, timeout=3: (time.sleep(.5), [])[1]; t0 = time.monotonic(); await core._make_ready(yt("곡", "가수", 200, "yyyyyyyyyyy")); media.get_ready = ready
    check("앱: 건너뛰기를 끄면 구간의 답을 기다리느라 소리가 늦지 않음", time.monotonic() - t0 < .2)
    core.settings.update({"lyrics": False, "skip_sponsors": False}); core._sponsor_rest = 0; sponsor.lookup = off; n.clear(); core.queue = [yt("곡", "가수", 200, "zzzzzzzzzzz")]; await core._know_skips(core.queue[0]); check("앱: 가사도 건너뛰기도 끄면 묻지 않음", not n)
    await core.shutdown()


asyncio.run(app()); print("모두 통과")
