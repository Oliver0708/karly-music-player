"""고치기 전과 후: 같은 답으로 둘 다 돌려, 되던 곡은 그대로인지와 새로 되는 곡. 글은 안 찍음."""
import os, sys, tempfile, time, importlib.util, importlib, collections, re
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
def load(path):      # 두 판을 따로 불러옴
    for m in [m for m in sys.modules if m.startswith("karly_app")]: del sys.modules[m]
    sys.path.insert(0, path); a = importlib.import_module("karly_app.lyrics"), importlib.import_module("karly_app.media"), importlib.import_module("karly_app.sponsor"), importlib.import_module("karly_app.search"); sys.path.pop(0); return a
was, wm, _, _ = load("old"); now, nm, sponsor, search = load(".")
assert was.FOUND_BY == 3 and now.FOUND_BY == 4
n, of = int(sys.argv[1]), int(sys.argv[2]); real, memo, count = now.get_json, {}, [0]
def ask(u, timeout=8):
    count[0] += 1
    if u in memo:
        if isinstance(memo[u], Exception): raise memo[u]
        return memo[u]
    time.sleep(0.4 if "lrclib" in u else 3.0)
    for k in range(3):
        try: memo[u] = real(u, timeout); return memo[u]
        except OSError as e:
            if k == 2 or getattr(e, "code", 0) == 404: memo[u] = e; raise
            time.sleep(4)
was.get_json = now.get_json = ask
for s in [s for s in open("songs.txt", encoding="utf-8").read().split("\n") if s][n::of]:
    try: found = search.flat(f"ytsearch6:{s} MV", 6)
    except Exception as e: print("검색 안 됨", s, str(e)[:80], flush=True); continue
    mv = [e for e in found if e.get("duration") and 90 < e["duration"] < 720]
    if not mv: continue
    e = next((e for e in mv if any(w in e["title"].lower() for w in ("mv", "m/v", "music video", "뮤직비디오", "official video"))), None) or mv[0]
    a = dict(title=e["title"], artist=e.get("channel") or "", kind="web", page_url="https://www.youtube.com/watch?v=" + e["id"], duration_ms=int(e["duration"] * 1000))
    try: cuts = sponsor.lookup(e["id"], a["duration_ms"])
    except Exception: cuts = []
    memo.clear()
    try:
        o = was.look(wm.Track(**a), cuts); no = count[0]; count[0] = 0; heard = {}
        t = nm.Track(**a); w = now.look(t, cuts, heard); nn = count[0]; count[0] = 0
    except Exception as x: print("가사 안 됨", s, type(x).__name__, x, flush=True); continue
    kind = lambda r: "시간" if r[0] else "글" if r[3] else "없음"
    f = lambda r: f"{len(r[0])}줄 {r[0][0][0] / 1000:.1f}~{r[0][-1][0] / 1000:.1f}" if r[0] else "-"
    if o[0] and o[:2] != w[:2]: print("다름", s, "전", f(o), "후", f(w), "구간", cuts, "영상", a["duration_ms"] // 1000, "글 겹침 %.2f" % now.shares(w[0], o[0]), flush=True)
    line = [kind(o) + ">" + kind(w), "같음" if o[:2] == w[:2] else "달라짐", "견줌" if w[5] else "-"]
    if w[5]:                                    # 소리는 여기서 못 받음: 음원 길이를 가사들의 가장 흔한 길이로 치고, 그 앞까지 되는지
        try: urls = now.originals(t)
        except Exception as x: urls = []; line.append("음원 " + type(x).__name__)
        names = set().union(*(now.names_of(b) for _, b in now.guesses(t.title, t.artist)))
        ds = collections.Counter(round(r["duration"]) for rs in heard.values() if isinstance(rs, list) for r in rs if isinstance(r, dict) and r.get("syncedLyrics") and r.get("duration") and now.names_of(str(r.get("trackName") or "")) & names)
        ok = ""
        for d, _ in ds.most_common(3):
            r = now.look(nm.Track(a["title"], a["artist"], "", d * 1000, kind="web"), (), heard)
            if r[0] and not r[5]: ok = f"음원이 {d}초면 {len(r[0])}줄"; break
        line += [f"음원 후보 {len(urls)}", ok or "가사 못 고름", f"영상 {a['duration_ms'] // 1000}초"]
    print("결과", " | ".join(line), "|", s, "|", e["title"][:60], "| 물음", no, nn, flush=True)
