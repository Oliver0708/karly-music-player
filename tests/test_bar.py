"""재생바: 목록에서 골라 길이를 모르던 곡도, 틀기 직전에 길이를 알면 화면이 바로 앎(혼자든 공유든)."""
import asyncio, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.modules["sounddevice"] = None
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import core as kcore, media
from karly_app.core import Core
from karly_app.media import Track


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


class Run:                                      # 송출 자리: 가수와 길이를 받는지만 봄
    def __init__(self, *a, **k): self.track, self.phase, self.played_ms, self.speed, self.end_reason = a[3], "live", 91000, 1.0, ""; self.task = None; self._e = asyncio.Event(); self.replaced = False
    def start(self): pass
    async def wait(self): await self._e.wait()
    async def stop(self): self.phase = "stopped"; self._e.set()
    async def handoff(self): await self.stop()
    def __getattr__(self, n): return lambda *a, **k: None


async def main():
    core = Core(asyncio.get_running_loop()); core.settings.update({"lyrics": False, "skip_sponsors": False, "related": False})
    seen = []
    async def sub(m):
        if m["kind"] == "queue": seen.append([(t["title"], t["artist"], t["duration_ms"]) for t in m["data"]["queue"]])
    core.subscribers.add(sub)
    async def cov(ts): pass
    core._load_covers = cov; core.player.play = lambda t, ms=0: None
    def ready(t, say=None):
        t.src, t.found_at = "x", time.time()
        if not t.fmt: t.title, t.artist, t.duration_ms, t.fmt = "곡", "가수", 200000, "OPUS"
        return t
    media.get_ready = ready
    T = lambda i: Track("제목만 아는 곡", kind="web", page_url=f"https://www.youtube.com/watch?v=v{i:010d}")
    await core._add([T(1)], True); await asyncio.sleep(.1)
    check("혼자 들을 때: 길이와 가수가 화면에 감", seen[-1][0] == ("곡", "가수", 200000), seen[-1])
    kcore.ShareRun = Run; core.together = {"guild_id": "1", "guild_name": "서버", "message": ""}
    async def fb(t): return None, ""
    core._fallback_for = fb
    await core._add([T(2)], True); await asyncio.sleep(.1)
    check("공유할 때: 길이와 가수가 화면에 감", seen[-1][1] == ("곡", "가수", 200000), seen[-1])
    n = len(seen); await core._make_ready(core.current); check("바뀐 게 없으면 다시 안 보냄", len(seen) == n)
    os._exit(0)
asyncio.run(asyncio.wait_for(main(), 20))
