"""가사: 읽기, 맞는 곡 고르기, 캐시와 싱크 저장, 먹통일 때. LRCLIB 자리에는 저장해 둔 모양의 가짜 답을 씀."""
import asyncio, os, sys, tempfile, time, urllib.parse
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
asked.clear(); no = yt("없는 노래", "누구", v="nnnnnnnnnnn"); check("못 찾은 것도 하루는 기억, 묻는 건 다섯 번까지", st.load(no) == ([], 0) and 0 < len(asked) <= 5 and st.load(no) == ([], 0) and len(asked) <= 5, asked)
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
near = yt("아이유 - 밤편지 M/V", "아이유", 256, "eeeeeeeeeee"); check("앞에 6초만 붙은 영상: 전에는 6초 빨리 나오던 것", lyrics.find(near)[0][0][0] == 1000 and lyrics.find(near, [(0, 6000)])[0][0][0] == 7000)
old = st.dir / f"{song_key(mv)}.json"; old.write_text('{"at": %d, "lines": []}' % time.time()); asked.clear()
check("전에 못 찾았다고 적어 둔 것이 새 답을 막지 않음", st.load(mv, None) == ([], 0) and not asked and st.load(mv, CUTS)[1] == 60_000 and asked); asked.clear()
check("다음부터는 캐시, 구간을 모를 때도 옮긴 것 그대로", st.load(mv, CUTS)[0] == MV and st.load(mv, None) == (MV, 60_000) and not asked)
(st.dir / f"{song_key(near)}.json").write_text('{"at": 0, "lines": [[1000, "옛"]]}'); check("옛 캐시: 구간이 없는 곡은 그대로 쓰고, 있으면 다시 찾음", st.load(near, []) == ([[1000, "옛"]], 0) and not asked and st.load(near, [(0, 6000)])[0][0] == [7000, "가"])
st.set_offset(near, 6000); check("틀린 시간에 손으로 맞춘 값이 옮긴 가사에 또 더해지지 않음", st.offset(near) == 6000 and st.offset(near, 6000) == 0 and (st.set_offset(near, 300, 6000), LyricStore().offset(near, 6000), LyricStore().offset(near))[1:] == (300, 6000)); st.set_offset(near, 0); st.set_offset(near, 0, 6000)
answer["밤편지"] = [res("밤편지", "아이유", 250, "[00:01.00]가\n[00:05.00]나")]


async def app():
    sponsor.lookup = lambda v, d=0, timeout=3: []
    core = Core(asyncio.get_running_loop()); got = []
    async def sub(m): got.append(m["data"]["state"]) if m["kind"] == "lyrics" else None
    core.subscribers.add(sub); core.queue = [t, no, yt("먹통", "", v="ddddddddddd")]
    async def on(i): core.index = i; core._song_started(core.current); await asyncio.sleep(.25)
    await on(0); s = core.snapshot()["lyrics"]; check("앱: 곡이 나오면 가사가 옴", got == ["loading", "ok"] and s["track_id"] == t.id and len(s["lines"]) == 2)
    check("앱: 싱크 맞추기", core.set_lyric_sync(500)["ok"] and core.snapshot()["lyrics"]["offset_ms"] == 500 and core.lyric_store.offset(t) == 500)
    await on(1); check("앱: 없으면 없다고, 싱크는 못 맞춤", core.lyrics["state"] == "none" and not core.set_lyric_sync(500)["ok"])
    def dead(u, timeout=6): raise OSError("먹통")
    lyrics.get_json = dead; await on(2); check("앱: 먹통이면 조용히", core.lyrics["state"] == "error"); await on(0); check("앱: 돌아오면 캐시와 싱크 그대로", core.lyrics["state"] == "ok" and core.lyrics["offset_ms"] == 500)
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
