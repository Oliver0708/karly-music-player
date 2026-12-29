"""소리 견주기를 진짜 음악으로: 애플의 30초 미리듣기. 같은 녹음(다른 음반), 다시 녹음한 것, 다른 노래. 소리는 어디에도 안 남김."""
import os, sys, tempfile, time, json, urllib.parse, urllib.request, subprocess
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
import numpy as np
from karly_app import fit
def get(u):
    for k in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=20).read()
        except Exception as e: err = e; time.sleep(8)
    raise err
def songs(term, country="US"): time.sleep(3); return [x for x in json.loads(get("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": term, "country": country, "entity": "song", "limit": 25})))["results"] if x.get("previewUrl")]
def run(*a, data=None): p = subprocess.run(["ffmpeg", "-v", "error", *a], input=data, capture_output=True); return p.stdout
def pcm(b): return np.frombuffer(run("-i", "pipe:0", "-ac", "1", "-ar", "8000", "-f", "s16le", "-", data=b), np.int16)
def video(x, front, rng):       # 앞에 말소리 같은 것, 작게, opus 48k
    y = np.concatenate([(rng.normal(0, 1, int(front * 8000)) * 2500 * np.abs(np.sin(np.arange(int(front * 8000)) / 1100))).astype(np.int16), (x * 0.5).astype(np.int16)])
    o = run("-f", "s16le", "-ar", "8000", "-ac", "1", "-i", "pipe:0", "-ar", "48000", "-c:a", "libopus", "-b:a", "48k", "-f", "ogg", "-", data=y.tobytes()); return pcm(o)
T = ["장덕철 그날처럼", "아이유 밤편지", "성시경 너의 모든 순간", "버즈 겁쟁이", "BTS Dynamite", "BLACKPINK Kill This Love", "TWICE TT", "NewJeans Ditto", "Taylor Swift Blank Space", "Taylor Swift Love Story", "Queen Don't Stop Me Now", "Coldplay Yellow", "Adele Hello", "The Weeknd Blinding Lights", "Daft Punk One More Time", "10cm Phonecert", "에일리 첫눈처럼 너에게 가겠다", "BIGBANG Haru Haru", "Ed Sheeran Perfect", "YOASOBI Idol"]
n, of = int(sys.argv[1]), int(sys.argv[2]); rng = np.random.default_rng(1); one = []
for q in T[n::of]:
    try: S = songs(q)
    except Exception as e: print("안 됨", q, type(e).__name__); continue
    if not S: print("없음", q); continue
    a = S[0]; A = pcm(get(a["previewUrl"])); ma = fit.marks(A); one.append((q, A, ma))
    L = [[i * 3000, f"{i}"] for i in range(1, 8)]
    v = fit.marks(video(A, 12.4, rng)); r = fit.fit(L, ma, v); f = fit.places(ma, v)
    print("결과 영상처럼", q, "|", a["trackName"], "|", "찾음 %+.2f초" % ((r[0][0] - L[0][0]) / 1000) if r else "모름", "닮음 %.2f" % np.median([x[2] for x in f]), flush=True)
    seen = {a["previewUrl"]}; k = 0
    for b in S[1:]:                                    # 다른 음반의 같은 이름, 라이브, 다시 녹음
        if b["previewUrl"] in seen or k >= 5: continue
        seen.add(b["previewUrl"]); k += 1; B = fit.marks(pcm(get(b["previewUrl"]))); f = fit.places(ma, B); w = fit.shifts(f); r = fit.fit(L, ma, B)
        print("결과 다른 판", q, "|", b["trackName"][:50], "|", b["artistName"][:20], "|", b["trackTimeMillis"] // 1000, "|", "자리 " + str([round(x, 2) for x in w]), "닮음 %.2f" % np.median([x[2] for x in f]), "찾음" if r else "모름", flush=True)
bad = 0; tops = []
for i, (qa, A, a) in enumerate(one):
    for j, (qb, B, b) in enumerate(one):
        if i != j: f = fit.places(a, b); tops += [x[2] for x in f]; r = fit.fit([[k * 3000, "x"] for k in range(1, 8)], a, b); bad += bool(r); print("결과 다른 노래인데 맞다고 함", qa, qb) if r else None
print("결과 다른 노래끼리", len(one) * (len(one) - 1), "쌍, 잘못 맞춤", bad, "닮음 가운데 %.2f 큰 것 %.2f" % (np.median(tops), np.max(tops)))
