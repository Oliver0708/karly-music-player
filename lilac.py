import os, tempfile, sys, time; os.environ["KARLY_HOME"] = tempfile.mkdtemp()
import importlib.util, karly_app.titles, karly_app.lyrics as now
from karly_app.media import Track
real = now.get_json; memo = {}
def ask(u, timeout=8):
    if u not in memo: time.sleep(.5); memo[u] = real(u, timeout)
    return memo[u]
from karly_app.search import flat
e = next(x for x in flat("ytsearch6:아이유 라일락 MV", 6) if "LILAC" in x["title"] and x.get("duration"))
from karly_app import sponsor
t = Track(e["title"], e.get("channel") or "", kind="web", page_url="https://www.youtube.com/watch?v=" + e["id"], duration_ms=int(e["duration"] * 1000)); C = sponsor.lookup(e["id"], t.duration_ms); print("결과", e["title"], e["duration"], C)
keep = {k: karly_app.titles.__dict__[k] for k in ("guesses", "clean")}
s = importlib.util.spec_from_file_location("karly_app.titles", "was/titles.py"); w = importlib.util.module_from_spec(s); s.loader.exec_module(w)
now.get_json = ask; a = now.look(t, C)[0]; now.guesses, now.clean = w.guesses, w.clean; b = now.look(t, C)[0]
if not a or not b: print("결과", len(a), len(b)); sys.exit()
print("결과 라일락 전", len(b), b[0][0], b[-1][0], "후", len(a), a[0][0], a[-1][0], "글이 겹치는 정도 %.2f" % now.shares(a, b), "같은 줄의 시간 차이", sorted(x[0] - y[0] for x in a for y in b if x[1] == y[1] and x[1] and abs(x[0] - y[0]) < 3000)[::8])
