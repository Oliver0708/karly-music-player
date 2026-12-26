"""가사: 읽기, 맞는 곡 고르기, 캐시와 싱크 저장, 먹통일 때. LRCLIB 자리에는 저장해 둔 모양의 가짜 답을 씀."""
import asyncio, os, sys, tempfile, time, urllib.parse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import lyrics, titles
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
check("찾기와 캐시: 두 번째는 안 물어봄", st.load(t) == [[1000, "가"], [5000, "나"]] and st.load(t) == [[1000, "가"], [5000, "나"]] and len(asked) == 1 and asked[0] == {"track_name": "밤편지", "artist_name": "아이유"}, asked)
asked.clear(); no = yt("없는 노래", "누구", v="nnnnnnnnnnn"); check("못 찾은 것도 하루는 기억, 묻는 건 다섯 번까지", st.load(no) is None and 0 < len(asked) <= 5 and st.load(no) is None and len(asked) <= 5, asked)
f1, f2 = Track("곡", "가수", duration_ms=9000, src="/a/x.flac"), Track("곡", "가수", duration_ms=9000, src="/b/y.flac"); check("내 PC 파일은 옮겨도 같은 곡, 경로는 안 남음", song_key(f1) == song_key(f2) != song_key(Track("곡", "다른 가수", duration_ms=9000)))
for i in range(230): lyrics.KEEP_SONGS = 200; st.load(yt("없음", "", v=f"q{i:010d}")) if i > 205 or i < 5 else (st.dir / f"z{i}.json").write_text('{"at":0,"lines":[[1,"x"]]}')
check("캐시는 200곡까지", len(list(st.dir.glob("*.json"))) == 200)
st.set_offset(t, 700); st.set_offset(f1, -99_999_999); again = LyricStore(); check("싱크: 곡마다 저장, 껐다 켜도 남음, 1분까지만", again.offset(t) == 700 and again.offset(f2) == -60_000 and (again.set_offset(t, 0), LyricStore().offset(t))[1] == 0)
(Path(H) / "data" / "lyric_sync.json").write_text("깨진 파일"); check("저장 파일이 깨져도 켜짐", LyricStore().sync == {})


async def app():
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
    await core.save_settings({"lyrics": True}); await asyncio.sleep(.2); check("앱: 켜면 지금 곡부터", core.lyrics["track_id"] == no.id); await core.shutdown()


asyncio.run(app()); print("모두 통과")
