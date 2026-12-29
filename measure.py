"""길이 때문에 버려지는 가사가 얼마나 되는지. 글은 어디에도 안 남김(시간과 이름만)."""
import os, sys, tempfile, time, json, collections
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from karly_app import lyrics, sponsor
from karly_app.media import Track
from karly_app.search import flat
from karly_app.titles import key
n, of = int(sys.argv[1]), int(sys.argv[2])
songs = [s for s in open("songs.txt", encoding="utf-8").read().split("\n") if s][n::of]
real, asked = lyrics.get_json, []
def slow(u, timeout=8):
    time.sleep(0.4)
    for k in range(3):
        try:
            rows = real(u, timeout); break
        except OSError as e:
            if k == 2 or getattr(e, "code", 0) == 404: raise
            time.sleep(3)
    asked.append((u, rows)); return rows
lyrics.get_json = slow
out = []
for s in songs:
    try: found = flat(f"ytsearch6:{s} MV", 6)
    except Exception as e: print("검색 안 됨", s, type(e).__name__, str(e)[:150], flush=True); continue
    mv = [e for e in found if e.get("duration") and 90 < e["duration"] < 720]
    first = next((e for e in mv if any(w in e["title"].lower() for w in ("mv", "m/v", "music video", "뮤직비디오", "official video"))), None)
    for e in ([first] if first else mv[:1]):
        t = Track(e["title"], e.get("channel") or e.get("uploader") or "", kind="web", page_url="https://www.youtube.com/watch?v=" + e["id"], duration_ms=int(e["duration"] * 1000))
        try: cuts = sponsor.lookup(e["id"], t.duration_ms)
        except Exception: cuts = []
        asked.clear()
        try: L, moved, whole, plain, inst = lyrics.look(t, cuts)
        except Exception as x: print("가사 안 됨", s, type(x).__name__, flush=True); continue
        rows = {}
        for u, rs in asked:
            for r in rs if isinstance(rs, list) else []:
                if isinstance(r, dict) and r.get("id"): rows[r["id"]] = {"id": r["id"], "name": r.get("trackName"), "who": r.get("artistName"), "album": r.get("albumName"), "dur": r.get("duration"), "synced": [x[0] for x in lyrics.parse(r.get("syncedLyrics") or "")], "plain": bool(r.get("plainLyrics")), "lang": lyrics.tongue(lyrics._TIME.sub(" ", r.get("syncedLyrics") or r.get("plainLyrics") or ""))}
        out.append({"s": s, "id": e["id"], "title": t.title, "ch": t.artist, "ms": t.duration_ms, "cuts": cuts, "lines": [x[0] for x in L], "plain": len(plain), "moved": moved, "asked": len(asked), "rows": list(rows.values())})
        state = "시간" if L else "글만" if plain else "없음"
        ds = sorted({round((r["dur"] or 0) - t.duration_ms / 1000) for r in rows.values() if r["synced"]}, key=abs)[:6]
        print(state, "|", s, "|", t.title[:70], "|", t.artist[:25], "|", t.duration_ms // 1000, "|", "구간", sum(b - a for a, b in cuts) // 1000, "| 차이", ds, "| 물음", len(asked), flush=True)
json.dump(out, open(f"out-{n}.json", "w"), ensure_ascii=False)
