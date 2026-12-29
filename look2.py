"""못 찾은 곡마다: 가사 쪽에 무엇이 있는지와 음원(유튜브 뮤직)의 이름, 길이. 글은 안 찍음."""
import os, sys, tempfile, time, collections, urllib.parse, json
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from karly_app import lyrics, sponsor
from karly_app.media import Track
from karly_app.search import flat
from karly_app.titles import key
n, of = int(sys.argv[1]), int(sys.argv[2])
songs = [s for s in open("songs.txt", encoding="utf-8").read().split("\n") if s][n::of]
real, asked = lyrics.get_json, []
def slow(u, timeout=8):
    time.sleep(0.5)
    for k in range(3):
        try: rows = real(u, timeout); break
        except OSError as e:
            if k == 2 or getattr(e, "code", 0) == 404: raise
            time.sleep(3)
    asked.append((u, rows)); return rows
lyrics.get_json = slow
first = True
for s in songs:
    try: found = flat(f"ytsearch6:{s} MV", 6)
    except Exception as e: print("검색 안 됨", s, str(e)[:100]); continue
    mv = [e for e in found if e.get("duration") and 90 < e["duration"] < 720]
    e = next((e for e in mv if any(w in e["title"].lower() for w in ("mv", "m/v", "music video", "뮤직비디오", "official video"))), None) or mv[0]
    t = Track(e["title"], e.get("channel") or "", kind="web", page_url="https://www.youtube.com/watch?v=" + e["id"], duration_ms=int(e["duration"] * 1000)); asked.clear()
    try: lyrics.look(t, [])
    except Exception as x: print("가사 안 됨", s, type(x).__name__); continue
    print("##", s, "|", t.title[:90], "|", t.duration_ms // 1000, "|", e["id"], flush=True)
    G = lyrics.guesses(t.title, t.artist); print("   짐작", G[:5])
    rows = {r["id"]: r for u, rs in asked for r in (rs if isinstance(rs, list) else []) if isinstance(r, dict) and r.get("id")}
    def show(rows, tag):
        c = collections.Counter((r.get("trackName") or "", r.get("artistName") or "", round(r.get("duration") or 0), "시간" if r.get("syncedLyrics") else "글" if r.get("plainLyrics") else "-") for r in rows)
        for (a, b, d, k), m in c.most_common(12): print("   ", tag, k, d, "|", a[:50], "|", b[:40], "| x", m)
    show(rows.values(), "가사")
    try:
        S = flat("https://music.youtube.com/search?q=" + urllib.parse.quote(f"{G[0][0]} {G[0][1]}") + "#songs", 4)
        if first: print("   뮤직 답의 모양", json.dumps({k: v for k, v in S[0].items() if k not in ("thumbnails", "description")}, ensure_ascii=False)[:700]); first = False
        for x in S: print("    음원", x["id"], x.get("duration"), "|", x.get("title"), "|", x.get("channel") or x.get("uploader"), "|", x.get("artists"), x.get("album"))
    except Exception as x: print("    음원 안 됨", type(x).__name__, str(x)[:200]); S = []
    try:
        for x in flat(f"ytsearch8:{G[0][0]} {G[0][1]} topic", 8):
            if str(x.get("channel") or "").endswith("- Topic") or "official audio" in x["title"].lower(): print("    유튜브", x["id"], x.get("duration"), "|", x["title"][:60], "|", x.get("channel"))
    except Exception as x: print("    유튜브 안 됨", str(x)[:100])
    try: show([r for r in slow(lyrics.API + "search?" + urllib.parse.urlencode({"q": s})) if r["id"] not in rows], "말로")
    except Exception as x: print("    말로 안 됨", type(x).__name__)
    sys.stdout.flush()
