"""길이가 다른 영상의 가사: 두 소리를 견줘 시간을 옮기기(fit), 음원 찾기부터 저장까지(lyrics), 앱에서의 차례(core). 노래와 가사는 모두 여기서 지어낸 것."""
import asyncio, json, os, sys, tempfile, threading, time, urllib.parse, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np
from karly_app import core as kc, fit, lyrics, media, sponsor
from karly_app.lyrics import LyricStore, longer, look, song_key
from karly_app.media import Track

R = fit.RATE
def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


def song(seed, sec=120, bpm=100):
    """지어낸 노래: 화음, 북, 가락. 후렴은 되풀이됨"""
    g, beat = np.random.default_rng(seed), 60 / bpm; x = np.zeros((sec + 4) * R, np.float32)
    chords, scale, hook = g.choice([0, 2, 4, 5, 7, 9], 8), [0, 2, 4, 7, 9, 12], [(int(g.integers(0, 6)), float(g.choice([.5, 1, 1, 2]))) for _ in range(24)]
    def tone(at, f, d, a):
        n = int(d * R); i, t = int(at * R), np.arange(n) / R
        if i + n < len(x): x[i:i + n] += (a * np.minimum(1, t / .02) * np.exp(-t * 2) * sum(np.sin(6.2832 * f * h * t + g.random() * 6) / h for h in range(1, 6) if f * h < 3800)).astype(np.float32)
    at, k = 0.0, 0
    while at < sec:
        bar = round(at / (4 * beat)); root = 110 * 2 ** (chords[bar % 8] / 12)
        for r in (2, 2.52, 3): tone(at, root * r, 4 * beat, .1)
        for b in range(4): tone(at + b * beat, 180 if b % 2 else 60, .2, .4)
        t = 0.0
        while t < 4 * beat - 1e-6:
            deg, d = hook[k % 24] if bar // 8 % 2 else (int(g.integers(0, 6)), float(g.choice([.5, 1])))
            tone(at + t, 440 * 2 ** (scale[deg] / 12), d * beat, .3); t += d * beat; k += 1
        at += 4 * beat
    return (x[:sec * R] / np.abs(x).max() * 20000).astype(np.int16)
def talk(sec, seed=1): g = np.random.default_rng(seed); t = np.arange(sec * R) / R; return (sum(np.sin(6.2832 * h * (150 * t + 8 * np.sin(4 * t))) / h for h in range(1, 12)) * np.clip(np.sin(20 * t) + g.normal(0, .3, len(t)), 0, 1) * 4000).astype(np.int16)

A = song(3); B = song(4); LINES = [[6000 + i * 4000, f"지어낸 줄 {i}"] for i in range(27)]; MA = fit.marks(A)
glue = lambda *x: np.concatenate(x)
def off(video, want):
    got = fit.fit(LINES, MA, fit.marks(video)); return None if got is None else (len(got), max(abs(ms - want(int(w.split()[-1]) * 4000 + 6000)) for ms, w in got))
def good(n, video, want, least=27): r = off(video, want); check(n, bool(r) and r[0] >= least and r[1] <= 80, r)
good("그대로면 그대로", A, lambda m: m); good("앞에 15초", glue(talk(15), A), lambda m: m + 15000); good("작은 소리로 앞뒤에 이야기", glue(talk(40), (A * .2).astype(np.int16), talk(30, 2)), lambda m: m + 40000)
good("앞에 5초, 가운데 20초", glue(talk(5), A[:R * 50], talk(20, 2), A[R * 50:]), lambda m: m + 5000 + (20000 if m >= 50000 else 0)); good("앞 20초를 자른 영상: 없는 줄은 뺌", A[R * 20:], lambda m: m - 20000, 22)
mixed = glue(talk(10), A).astype(np.int32); mixed[R * 60:R * 72] += talk(12, 5).astype(np.int32) * 3; good("몇 줄이 대사에 묻혀도 앞뒤로 앎", np.clip(mixed, -32000, 32000).astype(np.int16), lambda m: m + 10000)
turn = lambda k: np.interp(np.arange(0, len(A) - 1, k), np.arange(len(A)), A).astype(np.int16)
for n, v in (("다른 노래", B), ("25% 빠르게 돌린 것", turn(1.25)), ("느리게 돌린 것", turn(.85)), ("박이 흔들리는 연주", np.interp(np.cumsum(1 + .02 * np.sin(np.arange(len(A) - 9) / R / 9)), np.arange(len(A)), A).astype(np.int16)), ("말소리만", talk(120)), ("소리 없음", np.zeros(R * 120, np.int16)), ("짧은 토막", A[:R * 5]), ("30초 티저", A[R * 40:R * 70])): check(f"모르면 모른다고: {n}", off(v, lambda m: m) is None)
check("빈 가사, 빈 소리", fit.fit([], MA, MA) is None and fit.fit([[1, ""]], MA, MA) is None and len(fit.marks(A[:10])) == 0)

# 진짜 ffmpeg로 풀기: 도중에 끊긴 것과 그만두기
def save(name, x): p = os.path.join(H, name); w = wave.open(p, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes(x.tobytes()); w.close(); return p
FA, FV = save("a.wav", A), save("v.wav", glue(talk(15), A)); f = lambda p, sec: Track("x", "", kind="file", src=p, duration_ms=sec * 1000)
check("소리 풀기", len(fit.pcm(f(FA, 120))) == R * 120 and fit.pcm(f(FA, 200)) is None and fit.pcm(f("/없는/파일", 10)) is None and fit.pcm(f(FA, 0)) is None and fit.pcm(f(FA, 3600)) is None)

# ---- 어떤 가사를 볼지: 가수와 제목이 똑같고 길이만 다른 것
def row(name, who, sec, text="[00:06.00]가\n[00:10.00]나", n=1, **x): return {"id": n, "trackName": name, "artistName": who, "duration": sec, "syncedLyrics": text, "plainLyrics": "가\n나", **x}
def yt(title, ch="1theK", sec=247, v="vvvvvvvvvv1"): return Track(title, ch, kind="web", page_url=f"https://www.youtube.com/watch?v={v}", duration_ms=sec * 1000)
MV = "[MV] HANEUL BAND(하늘밴드) _ Bright day(밝은 날)"; tries = [("HANEUL BAND", "Bright day"), ("HANEUL BAND", "밝은 날"), ("하늘밴드", "Bright day")]
far = lambda title, *rows, sec=247: longer(list(rows), yt(title, sec=sec), tries)
check("길이만 다른 가사", len(far(MV, row("Bright day", "Haneul Band", 232))[0]) == 1 and far(MV, row("밝은 날", "하늘밴드", 232))[1] and len(far(MV, row("Bright day (밝은 날)", "하늘밴드", 232))[0]) == 1)
check("제목이 조금이라도 다르거나 다른 판이면 아님", far(MV, row("Bright day 2", "하늘밴드", 232), row("Bright days", "하늘밴드", 232), row("Bright day (Live)", "하늘밴드", 232), row("Bright day (Inst.)", "하늘밴드", 232), row("Bright day (Remix)", "하늘밴드", 232), row("밝은 날 (일본어 버전)", "하늘밴드", 232)) == ([], False))
check("가수가 다르면 글은 안 보이고, 소리로 볼 만하다고만", far(MV, row("Bright day", "딴 사람", 232)) == ([], True) and far(MV, row("Bright day", "딴 사람", 232, None)) == ([], False))
check("커버, 리믹스, 모음, 빠르게 돌린 것은 안 봄", all(far(MV + x, row("Bright day", "하늘밴드", 232)) == ([], False) for x in (" cover", " 커버", " (Remix)", " sped up", " 메들리", " 노래 모음", " 1시간 반복", " 노래방", " (Inst.)", " teaser")))
check("라이브는 글만", len(far(MV + " Live", row("Bright day", "하늘밴드", 232))[0]) == 1 and not far(MV + " Live", row("Bright day", "하늘밴드", 232))[1])
check("너무 길거나 짧은 영상은 안 봄", far(MV, row("Bright day", "하늘밴드", 232), sec=3600) == far(MV, row("Bright day", "하늘밴드", 232), sec=30) == far(MV, row("Bright day", "하늘밴드", 232), sec=120) == ([], False))

# ---- 처음부터 끝까지, 유튜브와 가사 서비스 자리에는 가짜
TEXT = "\n".join(f"[{ms // 60000:02d}:{ms % 60000 / 1000:05.2f}]{w}" for ms, w in LINES); shelf, asked, tube = {"rows": [row("Bright day", "Haneul Band", 120, TEXT)]}, [], []
def api(u, timeout=6): asked.append(u); return shelf["rows"] if "Bright" in urllib.parse.unquote_plus(u) and "itunes" not in u else {} if "itunes" in u else []
lyrics.get_json = api; MUSIC = [{"id": "ooooooooooI", "title": "Bright day (Instrumental)"}, {"id": "ooooooooooX", "title": "전혀 다른 곡"}, {"id": "ooooooooooA", "title": "Bright day(밝은 날)"}]; SRC = {"A": (FA, 120)}
lyrics.songs.flat = lambda what, n, **k: (tube.append(what), MUSIC)[1]
def web(url, typed=True): tube.append(url); p, sec = SRC[url[-1]]; return Track("Bright day", "하늘밴드", kind="web", page_url=url, src=p, duration_ms=sec * 1000, found_at=time.time())
media.from_web, media.get_ready = web, lambda t, on_wait=None: t; fit.ffmpeg_input_args = lambda t, s: ["-i", t.src]      # 가짜 음원은 이 PC의 파일
def video(p=FV, sec=135, v="vvvvvvvvvv1", title=MV): t = yt(title, sec=sec, v=v); t.src, t.skips_known = p, True; return t
st = LyricStore(); t = video(); got = st.load_all(t, [])
check("먼저 글만, 시간은 맞춰 볼 곡", got[0] == [] and got[2][0] == "지어낸 줄 0" or got[2] == ["가", "나"] and st.fit_state(t) == "want", got); n = len(asked)
check("소리로 시간을 맞춤", st.fit(t) and st.fit_state(t) == "" and [x[1] for x in st.load(t)[0]] == [x[1] for x in LINES] and all(abs(a[0] - b[0] - 15000) <= 80 for a, b in zip(st.load(t)[0], LINES)), st.load(t)[0][:3])
check("이미 물은 것은 다시 안 묻고, 음원은 하나만 엶", len(asked) == n and len(tube) == 2 and tube[1].endswith("ooooooooooA"), (len(asked) - n, tube)); n = len(asked)
check("다음부터는 캐시에서. 건너뛸 구간을 알게 돼도 그대로", LyricStore().load(t, [(0, 15_000)])[0] == st.load(t)[0] and not st.fit(t) and len(asked) == n and len(tube) == 2)
st.set_offset(t, 900); check("손으로 맞춘 값은 이 시간에 따로", st.offset(t) == 900 and st.offset(t, st.load(t)[1]) == 0); st.set_offset(t, 0)
u = video(save("b.wav", glue(talk(15), B)), v="vvvvvvvvvv2"); st.load_all(u, []); check("소리가 다르면 글만 두고 그렇다고 적음", st.fit(u) and st.fit_state(u) == "unfit" and st.load_all(u)[0] == [] and st.load_all(u)[2])
p = st.dir / f"{song_key(u)}.json"; d = json.loads(p.read_text(encoding="utf-8")); d["at"] = 0; p.write_text(json.dumps(d)); tube.clear(); st.load_all(u, []); check("하루 뒤에 다시 물어도 소리는 한 달 동안 또 안 받음", st.fit_state(u) == "unfit" and not st.fit(u) and not tube); st.load_all(u, [], True); check("'다시 찾기'를 누르면 다시", st.fit_state(u) == "want")
w = video(v="vvvvvvvvvv3"); st.load_all(w, []); keep = media.from_web
def dead(*a, **k): raise OSError("먹통")
media.from_web = dead; check("유튜브가 안 되면 보이던 것 그대로, 조금 쉼", not st.fit(w) and st.fit_state(w) == "" and st.load_all(w)[2] and st.fit_state(LyricStore() and w) == ""); media.from_web = keep; check("앱을 다시 켜면 다시 해 봄", LyricStore().fit_state(w) == "want")
stop = threading.Event(); stop.set(); s2 = LyricStore(); check("곡이 지나가면 저장하지 않음", not s2.fit(w, stop) and s2.fit_state(w) == "want")
s2.pick(w, row("고른 것", "x", 120, "[00:03.00]고른 줄", 77)); check("직접 고른 가사는 건드리지 않음", s2.fit_state(w) == "" and not s2.fit(w) and s2.load(w) == ([[3000, "고른 줄"]], 0)); s2.unpick(w)
s2.load_all(w, []); real = lyrics.by_sound
def slow(*a): s2.pick(w, row("고른 것", "x", 120, "[00:03.00]고른 줄", 77)); return [[1, "늦게 온 것"]]
lyrics.by_sound = slow; check("맞추는 사이에 직접 고르면 고른 것", not s2.fit(w) and s2.load(w)[0] == [[3000, "고른 줄"]]); lyrics.by_sound = real; s2.unpick(w)
z = video(sec=135, v="vvvvvvvvvv4"); shelf["rows"] = [row("Bright day", "Haneul Band", 129, TEXT)]; SRC["A"] = (FA, 120); L = st.load(z, []); check("길이가 6초 다른 가사: 전처럼 먼저 보이고, 맞춰 볼 곡으로", L[0] == LINES and st.fit_state(z) == "want")
shelf["rows"] = [row("Bright day", "Haneul Band", 133, TEXT)]; q = video(sec=135, v="vvvvvvvvvv5"); check("길이가 맞는 곡은 전과 같고 소리도 안 견줌", st.load(q, [])[0] == LINES and st.fit_state(q) == ""); shelf["rows"] = [row("Bright day", "Haneul Band", 120, TEXT)]
mine = Track("Bright day", "하늘밴드", duration_ms=135_000, src=FV); st.load_all(mine); check("내 PC 파일은 유튜브에 묻지 않음", st.fit_state(mine) == "" and not st.fit(mine))


async def app():
    sponsor.lookup = lambda v, d=0, timeout=3: []; kc.FIT_WAIT_S = .2; c = kc.Core(asyncio.get_running_loop()); seen = []
    async def sub(m): seen.append((m["data"]["state"], m["data"]["fit"], len(m["data"]["lines"]))) if m["kind"] == "lyrics" else None
    c.subscribers.add(sub); c.queue = [video(v="vvvvvvvvvv6"), video(v="vvvvvvvvvv7"), video(v="vvvvvvvvvv8")]
    async def on(i, s): c.index = i; c._song_started(c.current); await asyncio.sleep(s)
    async def until(ok):
        for _ in range(200):
            if ok(): return True
            await asyncio.sleep(.05)
    await on(0, 0); check("앱: 글이 먼저, 몇 초 뒤 시간이 붙음", await until(lambda: seen and seen[-1][0] == "ok") and seen[0][0] == "loading" and seen[1] == ("none", "want", 0) and seen[-1] == ("ok", "", 27), seen); tube.clear()
    kc.FIT_WAIT_S = 3                                # 느린 시험용 컴퓨터가 멈칫해도 휙휙 넘기는 것이 되게
    for i in (1, 2, 1, 2, 1, 2, 1, 0): await on(i, .05)
    await asyncio.sleep(.5); kc.FIT_WAIT_S = .2; check("앱: 휙휙 넘기는 동안에는 유튜브에 안 물음", not tube and c.lyrics["state"] == "ok", tube)
    await on(1, 0); check("앱: 머문 곡은 맞춤", await until(lambda: c.lyrics["state"] == "ok") and len(tube) == 2 and c._fitting is None or await until(lambda: c._fitting is None))
    await on(2, .05); await c.save_settings({"lyrics": False}); await asyncio.sleep(.5); check("앱: 가사를 끄면 멈춤", c.lyrics["state"] == "off" and len(tube) == 2, tube)
    await c.shutdown()
asyncio.run(app())
print("모두 통과")
