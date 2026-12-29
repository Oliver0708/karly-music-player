"""유튜브에서 소리를 받을 수 있는지."""
import os, tempfile, time, subprocess, yt_dlp
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from karly_app import media
for q in ("https://www.youtube.com/watch?v=9bZkp7q19f0", "장덕철 그날처럼 MV"):
    for route in ("1", "2"):
        media.set_route(route); a = time.time()
        try:
            t = media.from_web(q); media.get_ready(t); print(route, "찾음", t.title, t.duration_ms, t.fmt, round(time.time() - a, 1), flush=True)
            r = subprocess.run(["ffmpeg", "-v", "error", *media.ffmpeg_input_args(t, 0), "-t", "60", "-f", "null", "-"], capture_output=True, text=True, timeout=120); print("   풀기", r.returncode, r.stderr[:300], round(time.time() - a, 1))
        except Exception as e: print(route, "안 됨", type(e).__name__, str(e)[:300], flush=True)
