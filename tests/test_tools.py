"""음악 도구(tools.py): 원래 파일은 그대로, 형식마다 만들기, 자른 자리, 소리 크기, 곡 정보, 빠르기와 울림, 이상한 파일, 그만두기, 꽉 찬 디스크, 남는 것 없음, 지우기."""
import asyncio, hashlib, os, struct, subprocess, sys, tempfile, threading, time, wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np
from karly_app import cleanup, media, paths, speaker, tools as t
from karly_app.core import Core


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
FF = media.tool("ffmpeg"); I = Path(H) / "들어온 것"; I.mkdir(); O = Path(H) / "나온 것"; ON = t.encoders(); READ = {f for f in ("mp3", "wav", "ogg", "flac", "m4a", "opus", "aiff")}
check("만들 수 있는 형식", {"mp3", "wav", "flac", "opus"} <= ON, ON); print("  이 컴퓨터:", sorted(ON), t._plain_ir())
def ff(*a): subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y", *map(str, a)], check=True)


def song(path, sec, rate=44100, amp=.5, seed=1, deep=False):
    r = np.random.default_rng(seed); n_ = int(sec * rate); x = np.zeros((n_, 2)); u = np.arange(int(rate * .9)) / rate
    for b in range(int(sec * 2)):
        a = int(b * rate / 2); n = min(len(u), n_ - a); f = (220, 261.6, 329.6, 392, 440, 523.2)[r.integers(6)]; s = sum(np.sin(2 * np.pi * f * k * u[:n]) / k for k in (1, 2, 3)) * np.exp(-u[:n] * 4); p = r.random()
        x[a:a + n, 0] += s * p; x[a:a + n, 1] += s * (1 - p); k = min(4000, n); x[a:a + k] += r.standard_normal((k, 2)) * np.exp(-np.arange(k) / 500)[:, None] * .5
    x = x / np.abs(x).max() * amp; d = (x * 32767).astype("<i2").tobytes() if not deep else (x * 8388607).astype("<i4").view("u1").reshape(-1, 2, 4)[:, :, :3].tobytes()
    with wave.open(str(path), "wb") as w: w.setnchannels(2); w.setsampwidth(3 if deep else 2); w.setframerate(rate); w.writeframes(d)


W = I / "새벽 두 시의 편의점.wav"; song(W, 12); song(I / "hires.wav", 6, 96000, .6, 2, True); song(I / "큰 곡.wav", 10, 44100, .99, 3); song(I / "작은 곡.wav", 10, 44100, .05, 4); song(I / "아주 작은 곡.wav", 10, 44100, .004, 5)
RED = ROOT / "tests/data/red900.png"; ff("-i", RED, I / "cover.jpg"); M = ["-metadata", "title=새벽 두 시의 편의점 🌙", "-metadata", "artist=달빛세탁소", "-metadata", "album=골목", "-metadata", "date=2026", "-metadata", "track=3/10"]
PIC = ["-i", I / "cover.jpg", "-map", "0:a", "-map", "1:v", "-c:v", "copy", "-disposition:v", "attached_pic"]; MP3 = I / "달 100%25 #1 & 'x' 🌙.mp3"; ff("-i", W, *PIC, "-c:a", "libmp3lame", "-b:a", "192k", "-id3v2_version", "3", *M, MP3); ff("-i", W, *PIC, "-c:a", "flac", *M, I / "a.flac"); ff("-i", W, "-c:a", "libopus", *M, I / "a.webm")
ff("-i", W, "-c:a", "libopus", *M, I / "a.opus"); ff("-i", W, "-ac", "6", "-c:a", "flac", I / "six.flac"); ff("-f", "lavfi", "-i", "anullsrc=d=3", I / "silent.wav"); ff("-i", W, "-t", "0.2", I / "tiny.wav"); SRC = [W, MP3, I / "a.flac", I / "a.webm", I / "a.opus"]
if "m4a" in ON: ff("-i", W, *PIC, "-c:a", "aac", *M, I / "a.m4a"); ff("-f", "lavfi", "-i", "testsrc2=s=160x120:d=3", "-i", W, "-shortest", "-c:v", "mjpeg", "-c:a", "aac", I / "video.mp4"); SRC += [I / "a.m4a", I / "video.mp4"]
if "ogg" in ON: ff("-i", W, "-c:a", "libvorbis", *M, I / "a.ogg"); SRC.append(I / "a.ogg")
if "aiff" in ON: ff("-i", W, "-c:a", "pcm_s16be", I / "a.aiff"); SRC.append(I / "a.aiff")
b = MP3.read_bytes(); (I / "half.mp3").write_bytes(b[:len(b) // 2]); (I / "zero.mp3").write_bytes(b""); (I / "text.mp3").write_text("이건 글이에요\n" * 200, encoding="utf-8"); (I / "rnd.mp3").write_bytes(np.random.default_rng(1).bytes(300000)); f = (I / "a.flac").read_bytes(); (I / "hurt.flac").write_bytes(f[:len(f) // 2])
ff("-f", "lavfi", "-i", "testsrc2=s=160x120:d=1", "-c:v", "mjpeg", I / "mute.mkv")
ff("-i", W, "-t", "4", "-c:a", "libmp3lame", "-map_metadata", "-1", "-id3v2_version", "0", "-write_id3v1", "0", I / "raw.mp3")
def frame(i, s): d = b"\0" + s.encode("cp949"); return i.encode() + struct.pack(">IH", len(d), 0) + d
body = frame("TIT2", "오래된 노래") + frame("TPE1", "종점까지") + frame("TALB", "첫차"); n = len(body); OLD = I / "옛날.mp3"; OLD.write_bytes(b"ID3\x03\0\0" + bytes([(n >> 21) & 127, (n >> 14) & 127, (n >> 7) & 127, n & 127]) + body + (I / "raw.mp3").read_bytes())
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest(); BEFORE = {p: sha(p) for p in I.iterdir()}
def pcm(p, rate=44100, ch=2): return np.frombuffer(subprocess.run([FF, "-loglevel", "error", "-i", str(p), "-map", "0:a:0", "-ac", str(ch), "-ar", str(rate), "-f", "s16le", "-"], capture_output=True).stdout, "<i2").reshape(-1, ch)
def packets(p): return hashlib.md5(subprocess.run([FF, "-loglevel", "error", "-i", str(p), "-map", "0:a:0", "-c", "copy", "-f", "data", "-"], capture_output=True).stdout).hexdigest()
LED = t.Ledger(); left = lambda: [p.name for p in Path(H).rglob("*karly-part*")] + [p.name for p in (paths.cache_dir() / "tools").glob("*")]
POOL = ThreadPoolExecutor(4)

# ---- 형식 바꾸기: 읽는 것 모두 × 만드는 것 모두
def conv(a):
    s, fmt = a; i = t.look(str(s)); d, e = t.write(str(s), O / "형식", f"{Path(s).stem}-{Path(s).suffix[1:]}", fmt, i, LED, copy=i["raw"] == fmt); j = t.look(str(d)); x = i["tags"].get("title"), i["tags"].get("artist")
    ok = d.suffix == t.FORMATS[fmt][0] and j["same"] == fmt and abs(j["dur"] - i["dur"]) < .12 and (not x[0] or (j["tags"].get("title"), j["tags"].get("artist")) == x) and j["pic"] == (i["pic"] and fmt != "wav") and not e
    return None if ok else (Path(s).name, fmt, i, j, e)
bad = [r for r in POOL.map(conv, [(s, f) for s in SRC for f in sorted(ON)]) if r]; check(f"형식 바꾸기 {len(SRC)}가지에서 {len(ON)}가지로: 길이, 제목, 가수, 커버", not bad, bad[:2])
same = [f for f in ("flac", "wav", "aiff") if f in ON]; ok = all((pcm(O / "형식" / f"{W.stem}-wav{t.FORMATS[f][0]}") == pcm(W)).all() for f in same); check("무손실끼리는 소리가 똑같음", ok)
i = t.look(str(I / "hires.wav")); d, _ = t.write(str(I / "hires.wav"), O, "h", "flac", i, LED); j = t.look(str(d)); d2, _ = t.write(str(I / "hires.wav"), O, "h", "mp3", i, LED); check("24bit 96kHz는 FLAC에서 그대로, MP3에서 48kHz", i["bits"] == j["bits"] == 24 and j["rate"] == 96000 and t.look(str(d2))["rate"] == 48000, (i, j))
i = t.look(str(MP3)); d, _ = t.write(str(MP3), O, "m", "wav", i, LED); d2, _ = t.write(str(I / "six.flac"), O, "s", "mp3", t.look(str(I / "six.flac")), LED); check("줄인 파일은 16bit로, 5.1채널은 두 채널로", t.look(str(d))["bits"] == 16 and t.look(str(d2))["ch"] == 2)
check("커버는 진짜 그림으로 들어감", media.extract_cover(str(O / "형식" / f"{MP3.stem}-mp3.opus"), str(Path(H) / "c.jpg")) and t._jpg_size((Path(H) / "c.jpg").read_bytes())[0] == 600, "")
qs = [t.write(str(W), O, f"q-{q}", "mp3", t.look(str(W)), LED, quality=q)[0].stat().st_size for q in ("best", "mid", "small")]; check("음질이 낮을수록 작음", qs[0] > qs[1] * 1.4 > qs[2] * 1.4, qs)

# ---- 자르기
full = pcm(W)
def cut(s): pre, f = t.cut_filter(5.34, 8.34); d, _ = t.write(str(s), O / "자르기", Path(s).suffix[1:], "wav", t.look(str(s)), LED, pre=pre, af=f, total=3); return s, pcm(d)
for s, x in POOL.map(cut, [s for s in SRC if s.suffix not in (".mp4", ".webm")]):
    r = full[235494:][:132300]; k = np.corrcoef(x[2000:-2000, 0], r[2000:len(x) - 2000, 0])[0, 1]; check(f"자른 자리와 길이: {s.suffix}", abs(len(x) - 132300) < 3 and k > (.995 if s.suffix in (".wav", ".flac", ".aiff") else .97) and abs(int(x[0, 0])) < 40 and abs(int(x[-1, 0])) < 40, (len(x), k))
raw, step = t.peaks(str(W), 12); p = np.frombuffer(raw, np.uint8); check("파형: 칸의 수와 가장 큰 값", abs(len(p) * step - 12) < .05 and p.max() == 255 and 0 < p.mean() < 200, (len(p), step))
check("자를 자리는 범위 안으로", t.cut_opts({"a": -3, "b": 99, "use": "board"}, 12) == (0.0, 5.0, 0.0) and t.cut_opts({"a": "x", "use": "free"}, 12)[:2] == (0.0, 12) and t.cut_opts({"a": 11.99, "b": 12, "use": "ring", "fade": "2"}, 12)[2] == 2.0 and t.cut_opts({"a": float("nan"), "b": 3}, 12)[:2] == (0.0, 12))

# ---- 소리 크기
LV = [I / "큰 곡.wav", I / "작은 곡.wav", MP3, I / "a.flac"] + ([I / "a.m4a"] if "m4a" in ON else []) + ([I / "a.ogg"] if "ogg" in ON else [])
def lev(a):
    s, tg = a; i = t.look(str(s)); got = t.loud(str(s)); d, _ = t.level(str(s), O / "크기", f"{Path(s).stem}{Path(s).suffix[1:]}{tg}", i, LED, got, tg); return Path(s).name, tg, got, t.loud(str(d)), t.reach(*got, tg)[1], t.look(str(d))["same"] == i["same"], abs(t.look(str(d))["dur"] - i["dur"])
rows = list(POOL.map(lev, [(s, v) for s in LV for v in t.TARGETS.values()])); bad = [r for r in rows if r[3][1] > .05 or not r[5] or r[6] > .12 or (not r[4] and abs(r[3][0] - r[1]) > (1.3 if ".m4a" in r[0] else .6))]; check(f"소리 크기 {len(rows)}번: 맞춘 크기, 봉우리, 형식, 길이", not bad, bad)
got = t.loud(str(I / "아주 작은 곡.wav")); check("너무 작은 곡은 눌러 줄 수 있는 데까지만", t.reach(-40, -20, -14) == (25.0, True) and t.reach(-20, -10, -14) == (6.0, False) and t.reach(-8, 0, -14) == (-6.0, False), got)

# ---- 곡 정보
NEW = {"title": "=새; 제목 #1 \\ 🌙", "artist": "가수\n둘", "album": "앨범", "lyrics": "첫 줄\n둘째 줄"}
for s in [x for x in SRC if x.suffix not in (".webm", ".mp4")] + [OLD]:
    i = t.look(str(s)); d, _ = t.write(str(s), O / "정보", f"{s.stem}-{s.suffix[1:]}", i["same"], i, LED, tags=NEW, cover=str(RED), copy=True); j = t.look(str(d)); a, b = pcm(s), pcm(d)
    # ogg(Vorbis)를 옮겨 담으면 새 ffmpeg는 맨 끝의 자르기 표시를 잃어서 몇 밀리초가 붙음(소리 묶음은 그대로)
    want = {"title", "artist", "album"} if i["same"] == "wav" else set(NEW); check(f"곡 정보 {s.name[-12:]}: 글과 커버만 바뀌고 소리는 똑같음", packets(s) == packets(d) and 0 <= len(b) - len(a) <= (1024 if s.suffix == ".ogg" else 0) and (a == b[:len(a)]).all() and all(j["tags"].get(k) == NEW[k] for k in want) and j["pic"] == (i["same"] != "wav") and "달빛세탁소" not in str(j["tags"]), (j["tags"], a.shape, b.shape))
g = t.look(str(OLD))["tags"]; check("깨진 한글", [t.mended(g[k]) for k in ("title", "artist", "album")] == ["오래된 노래", "종점까지", "첫차"] and not any(map(t.mended, ("새벽", "Café", "Beyoncé", "Björk", "Señor", "", "plain"))), g)
png = I / "한 장 100%d.png"; png.write_bytes(RED.read_bytes()); BEFORE[png] = sha(png); t.picture(str(png), Path(H) / "p.jpg"); check("그림: 이름에 %가 있어도 읽고, 긴 쪽은 1000까지", max(t._jpg_size((Path(H) / "p.jpg").read_bytes())) <= 1000)
try: t.picture(str(I / "text.mp3"), Path(H) / "x.jpg"); ok = False
except t.Bad as e: ok = "그림" in str(e)
check("그림이 아니면 까닭을 말함", ok)

# ---- 빠르기, 음높이, 울림
ff("-f", "lavfi", "-i", "sine=440:d=6:r=44100", "-ac", "2", I / "440.wav"); BEFORE[I / "440.wav"] = sha(I / "440.wav")
def freq(p): x = pcm(p, 44100, 1)[44100:44100 * 3, 0].astype(float); return np.abs(np.fft.rfft(x * np.hanning(len(x)))).argmax() * 44100 / len(x)
def sp(o): d, _ = t.respeed(str(I / "440.wav"), O / "빠르기", t.speed_name(*o), t.look(str(I / "440.wav")), LED, o); return o, d, freq(d), t.look(str(d))["dur"], t.loud(str(d))
for (s, m, l, w), d, hz, dur, (lu, pk) in POOL.map(sp, [(.85, 0.0, True, .45), (1.25, 0.0, True, 0.0), (1.0, 0.0, True, .3), (1.0, 3.0, False, 0.0), (1.5, -5.0, False, .2), (2.0, 12.0, False, 1.0), (.5, -12.0, False, 1.0)]):
    want = 440 * (s if l else 2 ** (m / 12)); check(f"빠르기 {d.stem}: 길이, 음, 봉우리", abs(dur - (6 / s + (t.TAIL_S if w else 0))) < .06 and abs(hz - want) < 3 and pk <= .05, (dur, hz, want, lu, pk))
check("이름과 범위", t.speed_name(.85, 0.0, True, .45) == "느리고 울리게" and t.speed_name(1.0, 0.0, False, .3) == "울림만" and t.speed_name(1.1, -2.0, False, 0) == "1.1배 반음 2개 아래" and t.speed_opts({"speed": 9, "semi": -99, "linked": False, "wet": "x"}) == (2, -12.0, False, 0.0) and t.speed_opts({"speed": float("nan")})[0] == 1)

# ---- 이상한 것
def why(s):
    try: t.look(str(s)); return ""
    except t.Bad as e: return str(e)
check("깨진 파일과 소리 없는 영상은 까닭을 말함", all(why(I / x) == t.BROKEN for x in ("zero.mp3", "text.mp3", "없는 파일.mp3")) and why(I / "mute.mkv") == t.SILENT, [why(I / x) for x in ("zero.mp3", "text.mp3", "mute.mkv")])
check("이름: 못 쓰는 글자, 윈도우가 못 쓰는 이름, 긴 이름", t.safe_name('a/b:c*?"<>|') == "a b c" and t.safe_name("con") == "con_" and t.safe_name("..") == "Maru" and len(t.safe_name("가" * 300)) == 120)
i = t.look(str(W)); names = [t.write(str(W), O / "이름", "같은 이름", "mp3", i, LED)[0].name for _ in range(3)]; check("있는 파일은 덮어쓰지 않음", names == ["같은 이름.mp3", "같은 이름 (2).mp3", "같은 이름 (3).mp3"], names)
long = Path(H) / "긴 곡.wav"; ff("-stream_loop", "59", "-i", W, "-c", "copy", long); stop = threading.Event(); threading.Timer(.4, stop.set).start(); t0 = time.time()
try: t.write(str(long), O / "그만", "그만", "mp3", t.look(str(long)), LED, stop=stop); ok = False
except t.Stopped: ok = True
check("그만두기: 바로 멈추고 남는 것 없음", ok and time.time() - t0 < 2.5 and not left() and not list((O / "그만").iterdir()) and not LED.parts, (time.time() - t0, left()))
if sys.platform != "win32" and os.getuid():
    ro = Path(H) / "잠긴 곳"; ro.mkdir(); ro.chmod(0o500)
    try: t.write(str(W), ro, "x", "mp3", i, LED); ok = ""
    except t.Bad as e: ok = str(e)
    check("못 쓰는 폴더", ok == t.NO_WRITE and not left(), ok); ro.chmod(0o700)
if sys.platform.startswith("linux") and not os.getuid() and subprocess.run("mkdir -p /tmp/kfull && mount -t tmpfs -o size=1m tmpfs /tmp/kfull", shell=True, capture_output=True).returncode == 0:
    for fmt in sorted(ON):
        try: t.write(str(long), Path("/tmp/kfull"), "x", fmt, t.look(str(long)), LED); ok = "됨"
        except t.Bad as e: ok = str(e)
        check(f"꽉 찬 디스크: {fmt}", ok == t.NO_ROOM and not os.listdir("/tmp/kfull"), ok)
    subprocess.run("umount /tmp/kfull; rmdir /tmp/kfull", shell=True)
check("원래 파일은 모두 그대로", all(sha(p) == h for p, h in BEFORE.items())); check("남은 반쪽과 임시 파일 없음", not left() and not LED.parts, left())
part = O / ".0123456789ab.karly-part"; part.write_bytes(b"x"); mine = O / "내 파일.mp3"; mine.write_bytes(b"y"); LED.parts = [str(part), str(mine)]; LED._save(); again = t.Ledger(); again.sweep(); check("도중에 꺼졌으면 다음에 그 반쪽만 지움. 다른 이름은 안 건드림", not part.exists() and mine.exists() and not t.Ledger().parts)


# ---- 앱에서: 넣기, 하기, 듣기, 지우기
class Spk:
    made = []
    def __init__(s, rate, block, ch, force=False, known=False): s.n = 0; s.known = known; Spk.made.append(s)
    def start(s): pass
    def write(s, a): s.n += len(a); s.top = max(getattr(s, "top", 0), float(np.abs(a).max())); time.sleep(len(a) / 48000 / 8)
    def close(s, how=""): s.how = how


async def app():
    core = Core(asyncio.get_running_loop()); T = core.tools; seen = []; core.subscribers.add(lambda m: seen.append(m) or asyncio.sleep(0)); do = core.tools_do
    out = Path(H) / "내 음악"; out.mkdir(); core.settings.update({"music_dir": str(out)}); home = out / "마루 도구"
    async def until(fn, sec=40):
        end = time.time() + sec
        while not fn():
            assert time.time() < end, (T.job, T.public()); await asyncio.sleep(.03)
    box = Path(H) / "폴더"; (box / "속").mkdir(parents=True); (box / "속/하나.mp3").write_bytes(MP3.read_bytes()); (box / "글.txt").write_text("x"); r = await do("add", files=[str(box), str(W), str(W), str(I / "text.mp3"), str(OLD)])
    rows = T.public()["files"]; check("넣기: 폴더 속 음악만, 같은 것은 한 번, 못 쓰는 파일은 까닭", r["ok"] and [x["name"] for x in rows] == ["새벽 두 시의 편의점 🌙", W.stem, "text", "옛날"] and rows[2]["error"] == t.BROKEN and rows[0]["cover"] and rows[0]["fmt"] == "MP3" and rows[3]["garbled"], rows); check("파일의 자리와 속은 화면에 안 보냄", not any({"path", "i"} & set(x) for x in rows) and H not in str(T.public()["files"]))
    check("저장할 곳의 이름", T.public()["where"].endswith("내 음악 › 마루 도구"), T.public()["where"]); c = await do("check", tool="convert", opts={"fmt": "wav"}); check("자리 셈", c["ok"] and c["room"] and 2e6 < c["need"] < 9e6, c)
    r = await do("run", tool="convert", opts={"fmt": "mp3"}); r2 = await do("run", tool="convert", opts={"fmt": "wav"}); r3 = await do("add", files=[str(MP3)]); check("하는 중에는 하나씩", r["ok"] and not r2["ok"] and not r3["ok"] and T.busy and core.updater.busy()); await until(lambda: not T.busy)
    st = [x.get("state") for x in T.public()["files"]]; check("이미 MP3면 건너뛰고, 나머지만", st == ["skip", "ok", None, "skip"] and sorted(p.name for p in home.iterdir()) == [f"{W.stem}.mp3"] and T.job["state"] == "done" and any(m["kind"] == "tools_done" for m in seen), (st, T.job))
    r = await do("queue"); check("대기열에 넣기", r["ok"] and len(core.queue) == 1 and core.queue[0].src == str(home / f"{W.stem}.mp3")); await do("again"); check("다시 고르기", not T.job and not any("state" in x for x in T.public()["files"]))
    w = T.files[1]["id"]; old = T.files[3]["id"]
    for o, name in (({"use": "board", "a": 1, "b": 99}, f"{W.stem} (사운드보드).mp3"), ({"use": "ring", "ring": "m4r", "a": 0, "b": 12, "fade": "1"}, f"{W.stem} (벨소리).{'m4r' if 'm4a' in ON else 'mp3'}"), ({"use": "free", "a": 2, "b": 4}, f"{W.stem} (자른 것).wav")):
        await do("run", tool="cut", opts={"id": w, **o}); await until(lambda: not T.busy); p = home / name; check(f"앱에서 자르기: {name[-10:]}", p.exists() and p.stat().st_size < 512 * 1024 * (9 if o["use"] == "free" else 2) and (o["use"] != "board" or t.look(str(p))["dur"] < 5.1 and p.stat().st_size < 512 * 1024), list(home.iterdir()))
    await do("measure"); await until(lambda: not T._loud_task); check("크기 재기", T.files[1]["lufs"] < -5 and T.files[1]["reach"]["mid"][0] <= -13.9, T.files[1]); await do("run", tool="loud", opts={"target": "mid"}); await until(lambda: not T.busy); check("앱에서 크기 맞추기", abs(t.loud(str(home / f"{W.stem} (크기 맞춤).wav"))[0] + 14) < .6)
    g = await do("tags", id=old); check("곡 정보 읽기와 고칠 글", g["ok"] and g["fixed"] == {"title": "오래된 노래", "artist": "종점까지", "album": "첫차"} and not g["to"], g); pic = await do("picked", path=str(RED)); check("커버 고르기", pic["ok"] and core.images.path_of(pic["cover"]))
    await do("run", tool="tag", opts={"edits": {old: {"tags": g["fixed"], "cover": pic["cover"]}}}); await until(lambda: not T.busy); j = t.look(str(home / "옛날.mp3")); check("앱에서 곡 정보 고치기", j["tags"]["title"] == "오래된 노래" and j["pic"] and packets(home / "옛날.mp3") == packets(OLD), (j, T.files[3]))
    await do("run", tool="tag", opts={"edits": {old: {"tags": {}, "cover": "no-such.jpg"}}}); await until(lambda: not T.busy); check("고른 그림이 없어졌으면 까닭을 말함", T.files[3]["state"] == "bad" and "그림" in T.files[3]["note"], T.files[3])
    await do("run", tool="speed", opts={"id": w, "speed": .85, "linked": True, "wet": .45}); await until(lambda: not T.busy); check("앱에서 느리고 울리게", abs(t.look(str(home / f"{W.stem} (느리고 울리게).wav"))["dur"] - (12 / .85 + t.TAIL_S)) < .06)
    # 듣기
    real, speaker.Speaker = speaker.Speaker, Spk; p = core.player; tr = media.Track("곡", src=str(W), duration_ms=12000); p.track, p.playing, p.paused = tr, True, False
    r = await do("hear", tool="cut", opts={"id": w, "use": "board", "a": 1, "b": 4}); await until(lambda: p.paused); check("들어 보기: 듣던 곡은 잠깐 멈춤", r["ok"] and p.paused); await until(lambda: Spk.made and getattr(Spk.made[0], "how", None)); await until(lambda: not p.paused); check("끝나면 이어짐. 고른 만큼만, 음량대로", abs(Spk.made[0].n / 48000 - 3) < .05 and Spk.made[0].how == "stop" and Spk.made[0].top <= .71, Spk.made[0].__dict__)
    await do("hear", tool="speed", opts={"id": w, "speed": .85, "linked": True, "wet": .45, "at": 3}); await until(lambda: len(Spk.made) == 2 and Spk.made[1].n); on = [m["data"] for m in seen if m["kind"] == "tools_hear" and m["data"]["state"] == "on"][-1]; check("듣던 자리부터", on["a"] == 3 and p.paused, on)
    await do("hear", tool="speed", opts={"id": w, "speed": 1.25, "linked": True, "wet": 0}); await until(lambda: len(Spk.made) == 3 and Spk.made[2].n); check("잇달아 들어도 음악은 멈춘 채", p.paused); await do("hush"); await until(lambda: not p.paused); check("그만 들으면 이어짐", Spk.made[2].how == "abort")
    await do("hear", tool="cut", opts={"id": w, "use": "free", "a": 0, "b": 12}); await until(lambda: len(Spk.made) == 4 and Spk.made[3].n); p.resume(); await until(lambda: getattr(Spk.made[3], "how", None)); await asyncio.sleep(.05); check("음악을 다시 틀면 들어 보기가 비킴", not p.paused and Spk.made[3].n < 48000 * 11)
    core.together = {"run": None}; await do("hear", tool="cut", opts={"id": w, "use": "board", "a": 0, "b": 1}); await until(lambda: len(Spk.made) == 5 and getattr(Spk.made[4], "how", None)); check("송출하는 동안에는 음악을 안 멈춤", not p.paused); core.together = None; p.track, p.playing, p.paused = None, False, False; speaker.Speaker = real
    # 우다다: 한꺼번에 스무 번씩
    core.together = None; p.track, p.playing, p.paused = tr, True, False; speaker.Speaker, n0 = Spk, len(Spk.made); H1 = {"tool": "cut", "opts": {"id": w, "use": "free", "a": 0, "b": 12}}
    await asyncio.gather(*[do(*(("hear",) if i % 2 == 0 else ("hush",)), **(H1 if i % 2 == 0 else {})) for i in range(25)]); await asyncio.sleep(1); on = [x for x in Spk.made[n0:] if not hasattr(x, "how")]; check("듣기와 그만 듣기 25번: 나는 소리는 하나뿐", len(on) == 1 and p.paused and sum(x.name == "tools-hear" for x in threading.enumerate()) == 1, (len(on), p.paused)); await do("hush"); await until(lambda: not p.paused)
    await asyncio.gather(*[do("hear", **H1) for _ in range(20)], do("hush")); await asyncio.sleep(.8); await do("hush"); await until(lambda: not p.paused and not any(x.name == "tools-hear" for x in threading.enumerate())); check("다 멈추면 듣던 곡이 이어지고 남는 소리 없음", all(hasattr(x, "how") for x in Spk.made[n0:])); p.track, p.playing, p.paused = None, False, False; speaker.Speaker = real
    pop, opened = subprocess.Popen, []; subprocess.Popen = lambda *a, **k: opened.append(a); T._shown = 0
    if hasattr(os, "startfile"): os.startfile = lambda *a: opened.append(a)
    try:
        for _ in range(20): await do("show")
    finally: subprocess.Popen = pop
    check("폴더 열기 20번: 창은 하나", len(opened) == 1, opened)
    await do("drop"); await do("add", files=[str(W)]); had = set(home.iterdir()); rs = await asyncio.gather(*[do("run", tool="convert", opts={"fmt": "flac"}) for _ in range(25)]); await until(lambda: not T.busy); new = sorted(x.name for x in set(home.iterdir()) - had); check("바꾸기 25번: 한 번만, 파일도 하나", sum(r["ok"] for r in rs) == 1 and len(new) == 1 and "(2)" not in new[0], (new, rs[:3]))
    await do("drop"); await do("add", files=[str(long)]); had = set(home.iterdir())
    for i in range(12): await asyncio.gather(do("run", tool="convert", opts={"fmt": "mp3"}), do("stop"), do("run", tool="convert", opts={"fmt": "mp3"})); await asyncio.sleep(.03); await do("stop")
    await do("stop"); await until(lambda: not T.busy); kids = [x for x in subprocess.run(["ps", "-A", "-o", "ppid=,stat=,args="], capture_output=True, text=True).stdout.splitlines() if x.split()[0] == str(os.getpid()) and "ffmpeg" in x and "karly-part" in x or x.split()[:2] == [str(os.getpid()), "Z"]] if sys.platform != "win32" else []; check("시작과 그만두기 번갈아 36번: 반쪽도, 도는 것도 없음", not left() and not T.ledger.parts and not kids and set(home.iterdir()) == had, (left(), kids, set(home.iterdir()) - had))
    check("이상한 부름", not (await do("ledger"))["ok"] and not (await do("run", tool="x"))["ok"] and not (await do("run", tool="cut", opts={"id": "없음"}))["ok"] and not (await do("run", tool="convert", opts={"fmt": "exe"}))["ok"] and not (await do("place", path="/없는 폴더"))["ok"])
    # 그만두기와 끄기
    await do("again"); await do("run", tool="convert", opts={"fmt": "mp3"}); await until(lambda: T.files[0].get("pct", 0) > 5); await do("stop"); await until(lambda: not T.busy); check("그만두기", T.job["state"] == "stopped" and not (home / "긴 곡.mp3").exists() and not left(), T.job)
    await do("run", tool="convert", opts={"fmt": "mp3"}); await until(lambda: T.files[0].get("pct", 0) > 5); led = t.Ledger(); check("쓰는 중인 것은 적혀 있음", len(led.parts) == 1 and str(home) in led.dirs, led.__dict__); t0 = time.time(); await T.close(); check("앱을 끄면 바로 멈추고 치움", not T.busy and time.time() - t0 < 2 and not left(), left())
    await core.shutdown(); kept = sorted(p.name for p in home.iterdir()); (Path(H) / "빈").mkdir(); led = t.Ledger(); led.made(Path(H) / "빈"); led.begin(home / ".aaaaaaaaaaaa.karly-part"); (home / ".aaaaaaaaaaaa.karly-part").write_bytes(b"x")
    await asyncio.to_thread(cleanup.wipe, False); check("모두 지우기: 저장한 파일은 남고, 반쪽과 빈 폴더와 기록은 없어짐", sorted(p.name for p in home.iterdir()) == kept and len(kept) >= 7 and not (Path(H) / "빈").exists() and not paths.data_dir().exists() and not paths.cache_dir().exists(), kept)
asyncio.run(app())
check("원래 파일은 끝까지 그대로", all(sha(p) == h for p, h in BEFORE.items())); import shutil; shutil.rmtree(H, ignore_errors=True); print("모두 통과")
