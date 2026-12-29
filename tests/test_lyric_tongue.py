"""가사의 말: 한국 노래에는 한국어판, 일본어판에는 일본어 가사가 나오는지. LRCLIB 자리에는 가짜 답(지어낸 가사)을 씀."""
import json, os, sys, tempfile, time, urllib.error, urllib.parse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import lyrics
from karly_app.lyrics import LyricStore, song_key, tongue, wanted
from karly_app.media import Track


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


KO, JA, EN = "[00:01.00]오늘 밤은 끝나지 않아 oh yeah\n[00:05.00]다 같이 놀아 보자", "[00:01.00]今夜は終わらない oh yeah\n[00:05.00]みんなで踊ろう", "[00:01.00]Tonight is all for you and me\n[00:05.00]We don't stop the music"
RO, ZH = "[00:01.00]Oneul bameun kkeutnaji ana\n[00:05.00]Da gachi nora boja", "[00:01.00]今晚不會結束\n[00:05.00]大家一起跳舞"
MIX = "\n".join(f"[00:{i:02d}.00]{x}" for i, x in enumerate(["Baby you know it's all right", "I'm on my way to the top", "We go up and we go down", "이 밤을 잡아", "Dance with me all night long", "너와 나"]))
NAME = {KO: "ko", JA: "ja", EN: "en", RO: "ro", ZH: "zh", MIX: "mix"}; n = [0]
def row(name, who, dur, text, album="음반"): n[0] += 1; return {"id": n[0], "trackName": name, "artistName": who, "albumName": album, "duration": dur, "syncedLyrics": text}
def yt(title, ch, sec=231, album=""): n[0] += 1; return Track(title, ch, album, kind="web", page_url=f"https://www.youtube.com/watch?v=x{n[0]:010d}", duration_ms=sec * 1000)
check("말 알아보기", [tongue(lyrics._TIME.sub(" ", x)) for x in (KO, JA, EN, RO, ZH, MIX)] == ["ko", "ja", "en", "la", "zh", "ko"])

asked, table = [], {}
def fake(u, timeout=6):
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(u).query)); asked.append(q); a = table.get(q.get("track_name"), table.get("q", []) if "q" in q else [])
    if isinstance(a, Exception): raise a
    return [r for r in a if "q" in q or not q.get("artist_name") or q["artist_name"].lower() in r["artistName"].lower()]
lyrics.get_json = fake
def got(t, **rows):
    table.clear(); table.update({k.replace("_", " "): v for k, v in rows.items()}); asked.clear(); lines = lyrics.find(t)[0]
    return next((NAME[x] for x in NAME if lyrics.parse(x) == lines), None)
B = lambda text, dur=232, **k: row("FANTASTIC BABY", "BIGBANG", dur, text, **k); FB = lambda *r: {"FANTASTIC BABY": list(r)}

seen = yt("BIGBANG(빅뱅) - FANTASTIC BABY [가사/Lyrics]", "올린 사람")
check("한국 노래에 일본어판이 길이가 더 가까워도 한국어", got(seen, **FB(B(JA, 231), B(KO, 233))) == "ko" and len(asked) == 1)
check("일본어판이 여러 개여도 한국어", got(seen, **FB(B(JA, 231), B(JA, 231), B(JA, 232), B(KO, 234))) == "ko")
check("소리 나는 대로 적은 것보다 한글", got(seen, **FB(B(RO, 231), B(RO, 231), B(KO, 233))) == "ko")
check("한국어판이 뒤에 물은 답에만 있어도 찾음", got(seen, **FB(B(JA, 231)), q=[B(KO, 233)]) == "ko" and len(asked) > 1)
check("일본어 가사밖에 없으면 그것이라도", got(seen, **FB(B(JA, 231))) == "ja" and len(asked) <= 5)
check("공식 채널처럼 제목에 한글이 없어도 한국어부터", got(yt("BIGBANG - FANTASTIC BABY M/V", "BIGBANG"), **FB(B(JA, 231), B(JA, 232), B(KO, 232))) == "ko")
check("일본어판이라고 적힌 곡은 일본어", all(got(yt(x, c, 231, a), **FB(B(KO, 231), B(KO, 231), B(JA, 233))) == "ja" for x, c, a in (("BIGBANG(빅뱅) - FANTASTIC BABY (Japanese Ver.)", "올린 사람", ""), ("BIGBANG - FANTASTIC BABY 일본어 버전", "올린 사람", ""),
      ("BIGBANG - FANTASTIC BABY -Japanese ver.-", "BIGBANG", ""), ("FANTASTIC BABY", "BIGBANG - Topic", "ALIVE (Japan Version)"))))
check("일본어판이라고 적혔는데 한국어 가사뿐이면 안 보임", got(yt("BIGBANG - FANTASTIC BABY (Japanese Ver.)", "BIGBANG"), **FB(B(KO, 231))) is None)
check("일본 공식 채널이면 일본어", got(yt("BIGBANG - FANTASTIC BABY M/V", "BIGBANG JAPAN OFFICIAL"), **FB(B(KO, 231), B(JA, 233))) == "ja")
check("일본어판만 길이가 꼭 맞으면(한글 표시 없는 곡) 일본어", got(yt("FANTASTIC BABY", "BIGBANG - Topic"), **FB(B(KO, 236), B(JA, 231))) == "ja")
check("한국어판이라고 적힌 곡은 한국어", got(yt("TWICE - Candy (Korean Ver.)", "TWICE"), Candy=[row("Candy", "TWICE", 231, JA), row("Candy", "TWICE", 234, KO)]) == "ko")
check("한국 노래, 영어 제목, 영어가 많은 가사", got(yt("에스파 (aespa) 'Next Step' MV", "SMTOWN"), Next_Step=[row("Next Step", "aespa", 231, JA), row("Next Step", "aespa", 233, MIX)]) == "mix")
check("영어로만 부른 한국 가수의 곡", got(yt("BTS (방탄소년단) 'Dynamo' Official MV", "HYBE LABELS"), Dynamo=[row("Dynamo", "BTS", 231, EN)]) == "en")
check("한국 채널이 올린 미국 노래: 번역 하나가 끼어 있어도 영어", got(yt("Ed Kim(에드 킴) - Perfect Day [가사/해석]", "올린 사람"), Perfect_Day=[row("Perfect Day", "Ed Kim", 231 + i % 3, EN) for i in range(6)] + [row("Perfect Day", "Ed Kim", 231, KO)]) == "en")
check("한국 채널이 올린 일본 노래: 일본어 제목", got(yt("YORU(요루) - アイドル [가사/발음/해석]", "올린 사람"), アイドル=[row("アイドル", "YORU", 231, KO), row("アイドル", "YORU", 232, JA)]) == "ja")
check("한국 채널이 올린 일본 노래: 영어 제목", got(yt("Kenji(켄지) - Lemon Tea [가사]", "올린 사람"), Lemon_Tea=[row("Lemon Tea", "Kenji", 231, RO)] + [row("Lemon Tea", "Kenji", 232, JA) for _ in "ab"]) == "ja")
check("한국 채널이 올린 일본 노래: 한자 제목", got(yt("LUNA(루나) - 紅蓮花 [가사]", "올린 사람"), 紅蓮花=[row("紅蓮花", "LUNA", 231, KO), row("紅蓮花", "LUNA", 233, JA)]) == "ja")
check("한국 채널이 올린 중국 노래", got(yt("周小倫(주소륜) - 晴天 [가사/번역]", "올린 사람"), 晴天=[row("晴天", "周小倫", 231, KO), row("晴天", "周小倫", 233, ZH)]) == "zh")
check("제목이 같은 다른 가수의 한국 노래를 고르지 않음", got(yt("Kenji(켄지) - Lemon Tea [가사]", "올린 사람"), Lemon_Tea=[row("Lemon Tea", "Kenji", 232, JA)], q=[row("Lemon Tea", "다른 가수", 231, KO)]) == "ja")
check("한국 이름의 곡은 한국어", got(yt("하늘 - 봄비 (Spring Rain)", "하늘"), 봄비=[row("봄비", "하늘", 231, JA), row("봄비", "하늘", 236, KO)]) == "ko")
check("영어 노래는 전처럼 길이가 가까운 것, 한 번만 물음", got(yt("Queen B - Stay Now (Official Video)", "Queen B"), Stay_Now=[row("Stay Now", "Queen B", 235, EN), row("Stay Now", "Queen B", 231, EN)]) == "en" and len(asked) == 1)
check("자막 표시는 노래의 말이 아님", wanted(yt("[日本語字幕] BIGBANG - LOSER", "x"))[1] < 3 and wanted(yt("[中文字幕] BIGBANG - LOSER", "x"))[1] < 3 and wanted(yt("BIGBANG(빅뱅) - LOSER [JPN/KOR SUB]", "x")) == ("ko", 1))

# ---- 전에 잘못 저장해 둔 것
st = LyricStore(); f = lambda t: st.dir / f"{song_key(t)}.json"; st.dir.mkdir(parents=True, exist_ok=True)
def put(t, text, **x): f(t).write_text(json.dumps({"at": 1, "lines": lyrics.parse(text), "cuts": [], "cut_ms": 0, **x}), encoding="utf-8")
def rows(*r): table.clear(); table.update(FB(*r)); asked.clear()
put(seen, JA); st.set_offset(seen, 700); rows(B(JA, 231), B(KO, 233))
check("옛 캐시의 일본어 가사는 다시 찾고, 맞춰 둔 싱크는 그대로", st.load(seen, []) == (lyrics.parse(KO), 0) and LyricStore().offset(seen) == 700 and asked); asked.clear()
check("그다음에는 안 물음", st.load(seen, []) == (lyrics.parse(KO), 0) and st.load(seen) == (lyrics.parse(KO), 0) and not asked)
put(seen, JA, cuts=[[0, 5000]], cut_ms=5000); rows(B(JA, 226), B(KO, 226)); check("구간을 모르고 불러도 저장해 둔 구간으로 다시 찾음", st.load(seen) == ([[ms + 5000, w] for ms, w in lyrics.parse(KO)], 5000), st.load(seen))
put(seen, KO); rows(B(JA, 231)); check("맞아 보이는 옛 캐시는 안 물음", st.load(seen, []) == (lyrics.parse(KO), 0) and not asked)
put(seen, JA); rows(B(JA, 231)); st.load(seen, []); k = len(asked); check("일본어뿐인 곡도 한 번만 다시 물음", k and st.load(seen, []) == (lyrics.parse(JA), 0) and len(asked) == k)
put(seen, JA); table["FANTASTIC BABY"] = OSError("먹통"); check("서비스가 안 되면 있던 가사를 보이고 다음에 다시", st.load(seen, [])[0] == lyrics.parse(JA) and "by" not in json.loads(f(seen).read_text(encoding="utf-8")))
other = yt("BIGBANG(빅뱅) - FANTASTIC BABY [가사]", "올린 사람"); rows(B(JA, 231)); table["BIGBANG"] = table["q"] = urllib.error.HTTPError("u", 503, "x", {}, None)
check("묻다가 끊기면 찾은 것을 보이고 다음에 다시 물음", st.load(other, [])[0] == lyrics.parse(JA) and json.loads(f(other).read_text(encoding="utf-8"))["by"] == 1); rows(B(JA, 231), B(KO, 232)); check("다시 물어 한국어", st.load(other, [])[0] == lyrics.parse(KO))
print("모두 통과")
