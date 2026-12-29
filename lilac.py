import os, tempfile, sys, time; os.environ["KARLY_HOME"] = tempfile.mkdtemp()
import importlib.util, karly_app.titles, karly_app.lyrics as now
from karly_app.media import Track
real = now.get_json; memo = {}
def ask(u, timeout=8):
    if u not in memo: time.sleep(.5); memo[u] = real(u, timeout)
    return memo[u]
t = Track("[MV] IU(아이유)_LILAC(라일락)", "1theK (원더케이)", kind="web", page_url="https://www.youtube.com/watch?v=v7bnOxV4jAc", duration_ms=223_000)
keep = {k: karly_app.titles.__dict__[k] for k in ("guesses", "clean")}
s = importlib.util.spec_from_file_location("karly_app.titles", "was/titles.py"); w = importlib.util.module_from_spec(s); s.loader.exec_module(w)
now.get_json = ask; a = now.look(t)[0]; now.guesses, now.clean = w.guesses, w.clean; b = now.look(t)[0]
print("결과 라일락 전", len(b), b[0][0], b[-1][0], "후", len(a), a[0][0], a[-1][0], "글이 겹치는 정도 %.2f" % now.shares(a, b), "같은 줄의 시간 차이", sorted(x[0] - y[0] for x in a for y in b if x[1] == y[1] and x[1] and abs(x[0] - y[0]) < 3000)[::8])
