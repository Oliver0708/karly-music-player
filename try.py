"""노래 하나의 가사들이 서로 얼마나 다른지: 길이, 첫 줄과 끝 줄의 시각, 줄 사이. 가사의 글은 찍지 않음(줄의 글자 수만)."""
import hashlib, json, os, subprocess, sys, tempfile, time
os.environ["KARLY_HOME"] = tempfile.mkdtemp(); sys.path.insert(0, sys.argv[1])
from karly_app import lyrics
from karly_app.media import Track
TITLE, CH = "10CM - 사랑은 은하수 다방에서 [가사/Lyrics]", "웅키"
if sys.argv[1] == ".":
    r = subprocess.run(["yt-dlp", "--flat-playlist", "-J", f"ytsearch10:{TITLE} {CH}"], capture_output=True, text=True)
    try: vids = [(e["id"], e.get("duration"), e["title"], e.get("channel")) for e in json.loads(r.stdout)["entries"]]
    except Exception: vids = []; print(r.stderr[-500:])
    json.dump(vids, open("vids.json", "w"))
    for v in vids: print("영상", *v)
    seen = {}
    for q in ({"track_name": "사랑은 은하수 다방에서"}, {"track_name": "사랑은 은하수 다방에서", "artist_name": "10CM"}, {"q": "10CM 사랑은 은하수 다방에서"}, {"q": "10cm Love in the Milky Way Cafe"}):
        for x in lyrics.get_json(lyrics.API + "search?" + lyrics.urllib.parse.urlencode(q)): seen[x["id"]] = x
        time.sleep(1)
    base = None
    for x in sorted(seen.values(), key=lambda x: x.get("duration") or 0):
        L = lyrics.parse(x.get("syncedLyrics") or ""); W = [(a, w) for a, w in L if w]
        print("\n가사", x["id"], "|", x.get("trackName"), "|", x.get("artistName"), "|", x.get("albumName"), "|", x.get("duration"), "초 | 줄", len(L), "합친 줄", sum(" / " in w for _, w in W))
        if W: print("   첫 줄", W[0][0], "끝 줄", W[-1][0]); print("   ", " ".join(f"{a/1000:.1f}:{hashlib.md5(w.replace(' ','').encode()).hexdigest()[:3]}" for a, w in W))
for v in [v for v in json.load(open("vids.json")) if v[1]] + [["photo", d, TITLE, CH] for d in (170.6, 171, 171.4)] or [["?", d, TITLE, CH] for d in (240, 245, 250)]:
    t = Track(v[2], v[3] or CH, kind="web", page_url=f"https://www.youtube.com/watch?v={v[0]}", duration_ms=int(v[1] * 1000)); got = lyrics.look(t); L = got[0]
    print("고름", sys.argv[1], v[0], v[1], "→", len(L), "줄", (L[0][0], L[-1][0]) if L else "")
