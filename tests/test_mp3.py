"""MP3로 저장: 이름, 덮어쓰지 않기, 그만두기, 남는 임시 파일 없음, 꺼 두면 안 됨, 이 파일이 없어도 앱이 켜짐. 유튜브 자리에는 가짜를 씀."""
import asyncio, os, subprocess, sys, tempfile, threading, time, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
MODE = {"m": "ok"}
class YDL:
    def __init__(s, o): s.o = o
    def __enter__(s): return s
    def __exit__(s, *a): pass
    def extract_info(s, u, download=False):
        if MODE["m"] == "dead": raise RuntimeError("막힘")
        for i in range(1, 5):
            time.sleep(.05)
            for h in s.o["progress_hooks"]: h({"status": "downloading", "downloaded_bytes": i, "total_bytes": 4})
        subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=440:d=3", "-c:a", "libopus", s.o["outtmpl"].replace("%(ext)s", "webm")], check=True)
sys.modules["yt_dlp"] = types.SimpleNamespace(YoutubeDL=YDL)
from karly_app import mp3, paths
from karly_app.core import Core
from karly_app.media import Track, probe_file


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
if not mp3.can_encode(): print("이 PC의 ffmpeg에는 MP3 만들기가 없음"); sys.exit(1)
T = Track("노래: 하나/둘?", "가수", "앨범", 3000, kind="web", page_url="https://www.youtube.com/watch?v=abcdefghijk"); out = Path(H) / "내 음악"; art = str(ROOT / "tests/data/red900.png")
left = lambda: [p.name for p in paths.cache_dir().glob("mp3-*")] + [p.name for p in out.glob("*part")]
check("파일 이름: 쓸 수 없는 글자를 뺌", mp3.file_name(T) == "가수 - 노래 하나 둘" and mp3.file_name(Track("CON")) == "CON_" and mp3.file_name(Track("///")) == "Karly" and len(mp3.file_name(Track("가" * 500))) == 120 and mp3.file_name(Track("가수 - 곡", "가수")) == "가수 - 곡" and ".." not in mp3.file_name(Track("../../x")), mp3.file_name(Track("../../x")))
said = []; p = mp3.save(T, out, art, threading.Event(), said.append); q = probe_file(str(p))
check("저장: 진짜 MP3, 제목과 가수와 커버", p.name == "가수 - 노래 하나 둘.mp3" and q.title == T.title and q.artist == "가수" and q.album == "앨범" and abs(q.duration_ms - 3000) < 120 and q.fmt.startswith("MP3") and b"APIC" in p.read_bytes()[:4096], q)
check("얼마나 받았는지 알림, 임시 파일은 안 남음", any("50%" in s for s in said) and not left(), said); b = p.read_bytes(); p2 = mp3.save(T, out, None, threading.Event()); check("있는 파일은 덮어쓰지 않음", p2.name.endswith("(2).mp3") and p.read_bytes() == b)
def fails(t, stop=None):
    try: mp3.save(t, out, None, stop or threading.Event()); return None
    except Exception as e: return type(e)
s = threading.Event(); threading.Timer(.08, s.set).start(); check("받는 도중 그만두기", fails(T, s) is mp3.Stopped and not left() and len(list(out.iterdir())) == 2)
MODE["m"] = "dead"; check("못 받으면 예외, 남는 것 없음", fails(T) is RuntimeError and not left()); MODE["m"] = "ok"; check("내 PC 파일과 3시간 넘는 것은 안 함", fails(Track("x", src="/x")) is ValueError and fails(Track("x", kind="web", page_url="https://x", duration_ms=4 * 3600 * 1000)) is ValueError)


async def app():
    core = Core(asyncio.get_running_loop()); core.queue = [T]; core.index = 0; check("앱: 처음에는 꺼져 있음", not core.settings.get("mp3") and not (await core.save_mp3())["ok"])
    await core.save_settings({"mp3": True, "music_dir": str(out)}); a = asyncio.create_task(core.save_mp3()); await asyncio.sleep(.05); b = await core.save_mp3(); r = await a; check("앱: 내 음악 폴더에 저장, 한 번에 하나씩", r["ok"] and "내 음악" in r["message"] and Path(r["path"]).parent == out and not b["ok"], (r, b))
    a = asyncio.create_task(core.save_mp3()); await asyncio.sleep(.25); core.stop_mp3(); r = await a; check("앱: 그만두기", not r["ok"] and "그만" in r["message"] and not left(), r); MODE["m"] = "dead"; r = await core.save_mp3(); check("앱: 안 되면 알리고 계속 씀", not r["ok"] and core._mp3_stop is None); core.presence.shutdown()
asyncio.run(app())
r = subprocess.run([sys.executable, "-c", "import sys;sys.modules['karly_app.mp3']=None\nimport asyncio\nfrom karly_app.core import Core\nasync def m():\n c=Core(asyncio.get_running_loop());print(c.snapshot()['app']['mp3'],(await c.save_mp3())['ok']);c.presence.shutdown()\nasyncio.run(m())"], capture_output=True, text=True, cwd=ROOT)
check("mp3.py를 빼도 앱이 켜짐", r.stdout.strip() == "False False", r.stderr[-400:]); print("모두 통과")
