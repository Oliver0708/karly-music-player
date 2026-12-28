"""한 곡의 다른 가사를 제목 말고 다른 길로 찾을 수 있는지. 글은 안 찍음."""
import json, os, tempfile, time, urllib.parse
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from karly_app import lyrics, titles
def ask(q):
    time.sleep(1.5); return lyrics.get_json(lyrics.API + "search?" + urllib.parse.urlencode(q))
one = next(x for x in ask({"track_name": "사랑은 은하수 다방에서", "artist_name": "10CM"}) if x["id"] == 40279776)
mine = {titles.key(p) for _, w in lyrics.parse(one["syncedLyrics"]) for p in w.split(" / ") if w}
for q in ({"q": "10CM 1.0"}, {"q": "10CM"}, {"q": "10cm 1.0"}, {"track_name": "사랑은", "artist_name": "10CM"}, {"track_name": "Love", "artist_name": "10CM"}, {"q": "사랑은 은하수 다방에서", "album_name": "1.0"}, {"track_name": " ", "artist_name": "10CM", "album_name": "1.0"}, {"q": "사랑은 은하수 다방에서 10CM"}):
    try: rows = ask(q)
    except Exception as e: print(q, type(e).__name__, e); continue
    hit = [(x["id"], x["trackName"], x["duration"], round(len(mine & {titles.key(w) for _, w in lyrics.parse(x.get("syncedLyrics") or "") if w}) / len(mine), 2)) for x in rows if abs((x["duration"] or 0) - 171) < 4]
    print(q, len(rows), hit)
for c in ("US", "KR", "JP"):
    for term in ("10CM 사랑은 은하수 다방에서", "사랑은 은하수 다방에서"):
        try: r = lyrics.get_json("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": term, "country": c, "entity": "song", "limit": 5})); print(c, term, [(x["trackName"], x["artistName"], x["trackTimeMillis"]) for x in r["results"]])
        except Exception as e: print(c, term, type(e).__name__, e)
