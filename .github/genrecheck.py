# 읽기만: 앱의 genres.py로 유명한 곡의 장르를 물어봄
import json, sys, time, urllib.parse
sys.path.insert(0, "."); sys.stdout.reconfigure(encoding="utf-8")
from karly_app import genres as G
from karly_app.net import get_json
G.STORE = sys.argv[1]
SONGS = [("BIGBANG - 뱅뱅뱅 (BANG BANG BANG) M/V", "BIGBANG", 224), ("[MV] IU(아이유) _ Through the Night(밤편지)", "1theK (원더케이)", 262),
 ("NewJeans (뉴진스) 'Ditto' Official MV (side A)", "HYBE LABELS", 332), ("폴킴 (Paul Kim) - 모든 날, 모든 순간 (Every day, Every Moment) [가사/Lyrics]", "Lyrics channel", 239),
 ("YOASOBI「アイドル」 Official Music Video", "Ayase / YOASOBI", 225), ("米津玄師  Kenshi Yonezu - Lemon", "Kenshi Yonezu  米津玄師", 276),
 ("Ed Sheeran - Shape of You (Official Music Video)", "Ed Sheeran", 263), ("Queen – Bohemian Rhapsody (Official Video Remastered)", "Queen Official", 360)]
real, last = get_json, [None]
def spy(url, *a, **k):
    time.sleep(3.2)
    try: last[0] = real(url, *a, **k)
    except Exception as e: print("    오류", type(e).__name__, getattr(e, "code", ""), str(e)[:200]); last[0] = None; raise
    return last[0]
G.get_json = spy
for title, artist, sec in SONGS:
    song = {"title": title, "artist": artist, "duration_ms": sec * 1000}; got = ""
    print(f"\n## {title} | {artist}\n  물을 것 {G.terms(song)}", flush=True)
    for a, t in G.terms(song):
        try: got = G.ask(song, a, t)
        except Exception: continue
        d = last[0] or {}; rows = d.get("results") or []
        print(f"  [{G.STORE}] '{a} {t}' → 결과 {d.get('resultCount')}개, 고른 장르 '{got}' → '{G.group(got)}'")
        for r in rows[:4]: print("     ", r.get("artistName"), "|", r.get("trackName"), "|", r.get("primaryGenreName"), "|", r.get("trackTimeMillis"))
        if got: break
# 결과가 없는 스토어라면, 다른 물음에도 없는지
for q in ({"term": "Queen Bohemian Rhapsody", "country": G.STORE}, {"term": "Queen", "country": G.STORE, "entity": "album"}, {"term": "아이유", "country": G.STORE, "media": "music"}):
    try: d = spy(G.API + urllib.parse.urlencode({**q, "limit": 5})); print("다른 물음", q, "→", d.get("resultCount"), [(r.get("kind") or r.get("collectionType"), r.get("primaryGenreName")) for r in d["results"][:3]])
    except Exception: pass
