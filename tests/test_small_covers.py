"""목록의 작은 커버와 캐시 초기화: 몇 개씩만 받기, 듣기를 안 막기, 다른 사이트 그림 줄이기, 비워도 남아야 하는 것. (인터넷 필요 없음)"""
import asyncio, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "data", "tok")
from karly_app import cleanup, media, paths, sponsor
from karly_app.core import Core
from karly_app.media import Track
DATA = Path(__file__).resolve().parent / "data"


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
async def until(f, t=30):               # 빌린 컴퓨터는 그림 하나 줄이는 데 몇 초씩 걸리기도 함
    e = time.monotonic() + t
    while time.monotonic() < e and not f(): await asyncio.sleep(.01)
    return f()


async def main():
    m = Path(H) / "m"; m.mkdir(); shutil.copy(DATA / "withcover.mp3", m / "a.mp3"); shutil.copy(DATA / "plain.mp3", m / "b.mp3")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:d=1", "-frames:v", "1", str(m / "yt.jpg")], check=True); small = (m / "yt.jpg").read_bytes(); big = (DATA / "red900.png").read_bytes()
    core = Core(asyncio.get_running_loop()); core.settings.update({"lyrics": False, "skip_sponsors": False}); im = core.images; got, asked, busy = {}, [], [0, 0]
    async def sub(x): got.update(x["data"]) if x["kind"] == "covers" else None
    core.subscribers.add(sub)
    async def read(url, session):
        asked.append(url); busy[0] += 1; busy[1] = max(busy); await asyncio.sleep(.03); busy[0] -= 1
        if "gone" in url: return None
        if "boom" in url: raise OSError("먹통")
        return big if "sndcdn" in url else small
    im._read = read
    vid = lambda i: f"v{i:010d}"; yt = lambda i, **k: {"key": vid(i), "url": f"https://youtu.be/{vid(i)}", "title": "칼리가 준 것은 제목과 링크뿐", **k}
    t0 = time.monotonic(); r = core.covers([yt(i) for i in range(12)]); dt = time.monotonic() - t0
    check("묻자마자 답함(화면을 붙잡지 않음)", r == {"ok": True, "names": {}} and dt < .05, dt); await until(lambda: len(got) == 12)
    check("링크만 있어도 작은 그림을, 한 번에 세 개까지", len(got) == 12 and all(got.values()) and busy[1] == 3 and set(asked) == {f"https://i.ytimg.com/vi/{vid(i)}/mqdefault.jpg" for i in range(12)}, (busy, asked[:2]))
    asked.clear(); check("받은 것은 바로 알려 주고 또 받지 않음", core.covers([yt(3)])["names"] == {vid(3): got[vid(3)]} and not asked and im.path_of(got[vid(3)]))
    snd = {"key": "s", "url": "https://soundcloud.com/a/b", "thumb": "https://i1.sndcdn.com/x-original.png", "title": "x"}; fa, fb = {"key": "fa", "path": str(m / "a.mp3")}, {"key": "fb", "path": str(m / "b.mp3")}; got.clear()
    evil = {"key": "e", "url": "https://example.com/a", "thumb": "https://example.com/a.jpg"}; r = core.covers([snd, fa, fb, evil, yt(99, url="https://youtu.be/gonegonegon", key="g"), {"key": "x", "url": "http://a"}, {}, "글"]); await until(lambda: len(got) == 4)
    check("다른 사이트의 큰 그림은 줄이고, 파일 속 커버도 작게", all(got[k] and Path(im.path_of(got[k])).stat().st_size < 12_000 and Path(im.path_of(got[k])).read_bytes()[:2] == b"\xff\xd8" for k in ("s", "fa")), got)
    check("없는 것은 없다고 하고, 모르는 사이트는 안 받음", got["fb"] is None and got["g"] is None and r["names"] == {"e": None} and not any("example" in u for u in asked), (got, r))
    asked.clear(); check("없던 것은 한동안 다시 안 찾음", core.covers([fb, yt(99, url="https://youtu.be/gonegonegon", key="g")])["names"] == {"fb": None, "g": None} and not asked)
    n = len(asked); core.covers([yt(1000 + i) for i in range(60)]); core.covers([yt(2000 + i) for i in range(60)]); core.covers([yt(3000 + i) for i in range(60)]); core.covers([yt(4000 + i) for i in range(60)]); await asyncio.sleep(.02)
    check("빨리 넘기면 지금 보이는 것부터, 줄은 200개까지", asked[-1].split("/")[4].startswith("v0000004") and len(core._cover_wait) <= 200); await until(lambda: not core._cover_jobs, 10)
    check("작은 커버는 저절로 지우지 않음", len(list(im.small_dir.glob("*.jpg"))) > 210 and not [f for f in im.small_dir.iterdir() if f.suffix != ".jpg"])
    # 캐시 초기화: 듣는 중에
    s = [Track("지금 곡", kind="file", src=str(m / "a.mp3"), duration_ms=60_000), Track("다음 곡", kind="file", src=str(m / "a.mp3"), duration_ms=60_000)]; os.utime(m / "a.mp3", (1, 1)); shutil.copy(m / "a.mp3", m / "c.mp3"); s[1].src = str(m / "c.mp3")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=30", str(m / "t.wav")], check=True); w = Track("소리", src=str(m / "t.wav"), duration_ms=30_000)
    await core._add([w, *s], True); await until(lambda: s[1].cover and s[0].cover); w.cover = s[0].cover; core.pc_lists.act("fav_add", {"song": yt(1)}); core.lyric_store.set_offset(yt_t := Track("곡", kind="web", page_url="https://youtu.be/" + vid(1)), 700)
    (paths.cache_dir() / "lyrics").mkdir(exist_ok=True); (paths.cache_dir() / "lyrics" / "a.json").write_text("{}"); (paths.cache_dir() / "update").mkdir(); (paths.cache_dir() / "update" / "new.zip").write_text("받는 중"); (im.dir / "p.part").write_text("쓰는 중"); core.remote.take({"favorites": [{"url": "https://a", "title": "칼리"}]}); core.vault.set("토큰") if hasattr(core.vault, "set") else None
    tok, before = core.vault.get(), (await core.cache_info())["bytes"]; pos = core.player.position_ms; r = await core.clear_cache(); await asyncio.sleep(.3)
    check("캐시 초기화: 쓰던 크기가 줄고, 소리는 끊기지 않음", r["ok"] and r["bytes"] < before / 10 and core.player.playing and core.player.position_ms > pos, (before, r))
    check("지금 보이는 커버는 남고, 나머지 그림과 가사 캐시는 비움", im.path_of(w.cover) and s[1].cover == "" and not list(im.small_dir.iterdir()) and not list((paths.cache_dir() / "lyrics").iterdir()))
    from karly_app.library import PCLists, RemoteCopy; from karly_app.lyrics import LyricStore
    check("로그인, 설정, 즐겨찾기, 칼리 목록, 가사 싱크, 받는 중인 새 버전은 그대로", core.vault.get() == tok and (paths.data_dir() / "settings.json").exists() and len(PCLists().favorites) == 1 and RemoteCopy().data["favorites"] and LyricStore().offset(yt_t) == 700 and (paths.cache_dir() / "update" / "new.zip").exists() and (im.dir / "p.part").exists())
    await core.play_index(2); check("비운 뒤 다음 곡의 큰 커버는 다시 옴", await until(lambda: s[1].cover and im.path_of(s[1].cover))); got.clear(); core.covers([yt(1)]); check("비운 뒤 목록 커버도 다시 받음", await until(lambda: got.get(vid(1))))
    import threading; core._mp3_stop = threading.Event(); check("MP3로 저장하는 중에는 비우지 않음", not (await core.clear_cache())["ok"]); core._mp3_stop = None
    await core.shutdown(); await asyncio.to_thread(cleanup.wipe, False); check("앱을 지우면 커버까지 모두 없어짐", not paths.cache_dir().exists() and not paths.data_dir().exists()); print("모두 통과")
asyncio.run(main())
