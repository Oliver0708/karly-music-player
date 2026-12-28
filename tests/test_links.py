"""이름과 링크: 낱자로 풀린 한글(맥의 이름)을 모으는지, 파일 경로는 그대로인지. 직접 붙여넣은 다른 곳의 링크는 목록에서도 열리는지. 가짜 유튜브."""
import json, os, sys, tempfile, types, unicodedata
from pathlib import Path
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import subprocess
from karly_app import charts, library, lyrics, media, net, party, paths, related, search, typed, video
def check(name, ok, d=""): print("통과" if ok else "실패", name, "" if ok else d); assert ok, d
nfd = lambda s: unicodedata.normalize("NFD", s)
FULL, WHO = "바닷가의 작은 불빛", "어떤 가수"; assert nfd(FULL) != FULL
Y = "https://www.youtube.com/watch?v=aaaaaaaaaaa"; asked, plan = [], {}


class YDL:
    def __init__(s, o): s.o = o
    def __enter__(s): return s
    def __exit__(s, *a): pass
    def extract_info(s, u, download=False, process=True):
        asked.append((u, s.o.get("allowed_extractors"))); one = {"id": "aaaaaaaaaaa", "title": nfd(FULL), "channel": nfd(WHO), "uploader": nfd(WHO), "duration": 200, "url": "https://rr1.googlevideo.com/a", "webpage_url": Y, **plan}
        return {"entries": [one]} if s.o.get("extract_flat") else one


sys.modules["yt_dlp"] = types.SimpleNamespace(YoutubeDL=YDL); media.at_home = lambda u: "192.168." in u or "127.0.0.1" in u
# ---- 이름
t = media.from_web(Y); check("링크의 제목과 가수", (t.title, t.artist, t.public()["title"]) == (FULL, WHO, FULL), t)
music = Path(H) / nfd("내 음악"); music.mkdir(); f = music / (nfd(FULL) + ".wav"); subprocess.run([media.tool("ffmpeg"), "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc", "-t", "0.2", "-metadata", "artist=" + nfd(WHO), str(f)], check=True)
t = media.probe_file(str(f)); check("파일의 이름과 가수는 모으고 경로는 그대로", (t.title, t.artist, t.src) == (FULL, WHO, str(f)) and os.path.isfile(t.src), t)
row = media.scan_folder(H)[0]; check("내 음악 폴더 목록도", (row["name"], row["folder"], row["path"]) == (FULL, "내 음악", str(f)), row); t.title = nfd("나중에 고친 이름"); check("나중에 바꿔도", t.title == "나중에 고친 이름")
song = library.clean_song({"title": nfd("각" * 250), "artist": nfd(WHO), "url": Y}); check("목록의 곡: 모은 다음에 자름", song["title"] == "각" * 200 and song["artist"] == WHO); song = library.clean_song({"title": nfd(FULL), "path": str(f)}); check("목록에 담은 파일의 경로도 그대로", song["path"] == str(f) and song["title"] == FULL)
L = library.PCLists(); L.act("pl_create", {"title": nfd("밤에 듣는 곡")}); check("플레이리스트 이름", L.playlists[0]["title"] == "밤에 듣는 곡" and library.PCLists().playlists[0]["title"] == "밤에 듣는 곡")
check("검색 결과, 인기차트, 영상", search.find_many(FULL)[0]["title"] == FULL and charts.song("1", nfd(FULL), nfd(WHO), "")["title"] == FULL and video.clean({"id": "aaaaaaaaaaa", "title": nfd(FULL)})["title"] == FULL and video.look("aaaaaaaaaaa")["title"] == FULL)
check("가사", lyrics.parse("[00:01.00]" + nfd("노랫말"))[0][1] == "노랫말" and lyrics.plain_lines(nfd("노랫말")) == ["노랫말"], lyrics.parse("[00:01.00]" + nfd("노랫말")))
paths.data_dir().mkdir(parents=True, exist_ok=True); (paths.data_dir() / "recent.json").write_text(json.dumps([{"url": Y, "title": nfd(FULL), "artist": nfd(WHO)}]), encoding="utf-8"); check("전에 저장한 최근 곡", related.Recent().rows[0]["title"] == FULL); check("다른 글자는 안 바뀜", media.Track("①ﬁＡ㈜").title == "①ﬁＡ㈜")
# ---- 링크
same = lambda u: net.link_in(u, party.SITES)
check("곡 링크를 바른 모양으로", [same(u) for u in (Y, "HTTPS://WWW.YouTube.com./watch?v=aaaaaaaaaaa#t=3", "https://youtu.be/aaaaaaaaaaa?t=3", "https://m.soundcloud.com:443/a/b", "https://soundcloud.com")] == [Y, Y, "https://youtu.be/aaaaaaaaaaa?t=3", "https://m.soundcloud.com/a/b", "https://soundcloud.com"], same("https://soundcloud.com"))
check("그 밖의 것은 빈 글", not any(same(u) for u in ("https://youtu.be/a(b)", "https://youtu.be/a[b]", "https://youtu.be/" + "a" * 1000, "", None, 3, "http://youtu.be/a", "https://example.com/a", "https://youtube.com.example.com/a", "https://a@youtube.com/", "https://youtube.com:80/", "https://you tube.com/", "https://..youtube.com/")))
asked.clear(); plan.update(webpage_url="https://music.example/song", url="https://music.example/a.mp3"); T = lambda u: media.Track("곡", kind="web", page_url=u)
def opens(u):
    try: return media.refresh(T(u)).src
    except media.AudioError as e: return e.why
check("모르는 곳의 링크는 목록에서 바로 안 열고 까닭을 말함", opens("https://music.example/song") == "mine" and not asked and "직접 붙여넣" in media.WHY_TEXT["mine"], asked)
check("직접 붙여넣으면 열리고", media.from_web("https://music.example/song?x=1").src and asked[-1][1] is None); typed._from = None; check("그다음부터는 목록에서도, 껐다 켜도 열림", opens("https://music.example/song") == opens("https://music.example/song?x=1") == "https://music.example/a.mp3" and typed.has("https://music.example/song"))
plan.update(url="http://192.168.0.5/a.mp3", webpage_url="http://192.168.0.5/a.mp3")
try: media.from_web("https://music.example/other"); ok = False
except ValueError: ok = True
check("집 안 음악 서버는 직접 넣었을 때만", ok and media.from_web("http://192.168.0.5/a.mp3").src and opens("http://192.168.0.5/a.mp3").startswith("http://192."))
asked.clear(); plan.clear(); media.from_web(Y); media.from_web("작은 불빛"); check("유튜브는 유튜브를 읽는 것만으로, 검색어는 전처럼", asked[0][1] == media.READERS and any(FULL[:2] in a or "aaaaaaaaaaa" in a for a, _ in asked[1:]), asked)
search.spotify_query = lambda u: "가수 곡"; search.find_song = lambda q: None; asked.clear(); media.from_web("https://open.spotify.com/track/abcdefghijk", False); check("스포티파이 링크는 유튜브에서 찾기만", asked == [("ytsearch1:가수 곡", media.READERS)], asked)
print("모두 통과")
