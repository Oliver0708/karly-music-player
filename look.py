"""look.py 나라: 그 나라의 목록을 받아서 곡마다 앱이 고를 유튜브 영상과 견줌"""
import sys, os, tempfile, time, json, re
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from concurrent.futures import ThreadPoolExecutor
from karly_app import search
from karly_app.charts import Charts
from karly_app.titles import key
c = Charts(); r = c.get(sys.argv[1]); print(r["ok"], r.get("day"), len(r.get("songs", [])), flush=True)
def one(s):
    for n in range(3):
        try:
            t = time.time(); rows = search.find_many(f"{s['artist']} {s['title']}".strip(), 8); return rows[:2], time.time() - t
        except Exception as e: err = e; time.sleep(3)
    return repr(err)[:100], 0
with ThreadPoolExecutor(3) as p: got = list(p.map(one, r["songs"]))
hit = 0
for i, (s, (g, t)) in enumerate(zip(r["songs"], got), 1):
    if isinstance(g, str) or not g: print(i, "??", s["title"], "/", s["artist"], g, flush=True); continue
    base = re.split(r"[(\[]| - feat", s["title"])[0]; ok = key(base) in key(g[0]["title"]); hit += ok
    print(f"{i} {'O' if ok else '-'} {s['title']} / {s['artist']}  =>  {g[0]['title']} / {g[0]['artist']} {g[0]['duration_ms']//1000}s" + ("" if ok else f"   || {g[1]['title'] if len(g) > 1 else ''}"), flush=True)
print("제목이 그대로 들어 있음", hit, "/", len(got), "가운데 걸린 시간", round(sorted(t for _, t in got)[len(got)//2], 1))
