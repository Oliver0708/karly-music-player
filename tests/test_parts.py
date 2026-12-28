"""바뀐 부분만 받기: 부품표 만들고 읽기, 조각내기, 새 앱 만들기, 그리고 가짜 GitHub에서 업데이트까지. (인터넷 필요 없음)"""
import asyncio, hashlib, json, os, random, shutil, stat, sys, tempfile, zipfile
from pathlib import Path
from urllib.parse import urlsplit
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "packaging")]
os.environ["KARLY_HOME"] = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(os.environ["KARLY_HOME"], "tok")
import aiohttp
from aiohttp import web
import parts_table
from karly_app import FILE_NAME, parts, swap, updater

W, R, TOP, MAIN = Path(tempfile.mkdtemp()), random.Random(5), FILE_NAME, f"{FILE_NAME}.exe"
REPO, URL, ZIP = "someone/karly", "https://api.github.com/repos/someone/karly/releases/latest", "Karly-Music-Player-windows.zip"


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d); assert ok
def tree(p): return {f.relative_to(p).as_posix(): os.readlink(f) if f.is_symlink() else f.read_bytes() for f in p.rglob("*") if f.is_symlink() or f.is_file()}


def pack(files: dict, to: Path) -> Path:
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in files.items(): z.writestr(zipfile.ZipInfo(f"{TOP}/{n}"), d, zipfile.ZIP_STORED if n == MAIN else zipfile.ZIP_DEFLATED)
    return to


big = R.randbytes(3_000_000)
A = {MAIN: big, "_internal/ff/ffmpeg.exe": R.randbytes(900_000), "_internal/ui/app.js": b"one" * 9000, "_internal/gone.txt": b"x", "_internal/empty": b"", "THIRD_PARTY.md": "글".encode()}
B = {**{k: v for k, v in A.items() if "gone" not in k}, MAIN: big[:400_000] + b"new code" * 40 + big[400_000:2_000_000] + big[2_000_900:], "_internal/ui/app.js": b"two" * 9000, "_internal/ui/more.css": b"c" * 500}
old = W / "old"
for n, d in A.items(): (old / n).parent.mkdir(parents=True, exist_ok=True); (old / n).write_bytes(d)
Z = pack(B, W / ZIP); T = parts_table.table(Z, TOP, MAIN); V, SIZE = parts_table.VERSION, Z.stat().st_size


def spots(p):
    out, raw = W / "got", Z.read_bytes(); out.write_bytes(b"".join(raw[a:a + n] for a, n in p["get"])); return out


def refuse(name, change):
    t = json.loads(json.dumps(T)); change(t)
    try: parts.read(json.dumps(t).encode(), V, ZIP, SIZE); check(name, False)
    except parts.Cannot: check(name, True)


def plain():
    c = parts.cut(big); check("조각은 모두 이으면 그대로, 너무 길거나 짧지 않음", sum(c) == len(big) and max(c) <= parts.MOST and min(c[:-1]) >= parts.LEAST and parts.cut(b"") == [] and parts.cut(b"a") == [1])
    n = lambda d: {d[sum(x[:i]):sum(x[:i + 1])] for x in [parts.cut(d)] for i in range(len(x))}                  # noqa: E731
    a, b = n(big[:900_000]), n(b"\1" * 777 + big[:900_000]); check("앞이 밀려도 거의 같은 조각", len(b - a) <= 3, len(b - a))
    parts_table.write(T, Z); t = parts.read(Z.with_suffix(".json").read_bytes(), V, ZIP, SIZE)
    p = parts.plan(t, old); check("바뀐 것만 받음", parts.total(p["get"]) < 150_000 and "_internal/ff/ffmpeg.exe" in p["same"] and "_internal/ui/app.js" not in p["same"], (parts.total(p["get"]), p["same"]))
    parts.build(t, old, p, spots(p), W / "new"); check("만든 앱이 새 앱과 한 글자도 안 다름(없어진 파일은 없음)", tree(W / "new") == B); shutil.rmtree(W / "new")
    nothing = W / "nothing"; nothing.mkdir(); p = parts.plan(t, nothing); parts.build(t, nothing, p, spots(p), W / "new"); check("쓰던 앱이 비어 있어도 다 받아서 만듦", tree(W / "new") == B); shutil.rmtree(W / "new")
    p = parts.plan(t, old); g = spots(p); raw = bytearray(g.read_bytes()); raw[len(raw) // 2] ^= 1; g.write_bytes(raw)
    try: parts.build(t, old, p, g, W / "new"); check("받은 것이 한 글자라도 다르면 멈춤", False)
    except parts.Cannot: check("받은 것이 한 글자라도 다르면 멈춤", True)
    shutil.rmtree(W / "new"); p = parts.plan(t, old); g = spots(p); (old / "_internal/ff/ffmpeg.exe").write_bytes(b"!" * 900_000)
    try: parts.build(t, old, p, g, W / "new"); check("견준 뒤에 쓰던 파일이 바뀌어도 알아챔", False)
    except parts.Cannot: check("견준 뒤에 쓰던 파일이 바뀌어도 알아챔", True)
    shutil.rmtree(W / "new"); (old / "_internal/ff/ffmpeg.exe").write_bytes(A["_internal/ff/ffmpeg.exe"])
    refuse("다른 버전의 표", lambda t: t.update(version="9.9.9")); refuse("다른 zip의 표", lambda t: t["zip"].update(size=5))
    for bad in ("../x", "/x", "a/../../x", "C:x", "a\\b", ""): refuse(f"폴더 밖을 가리키는 이름 {bad!r}", lambda t: t["files"][0].__setitem__(0, bad))
    refuse("zip 밖의 자리", lambda t: t["files"][0].__setitem__(4, SIZE)); refuse("조각의 길이가 안 맞음", lambda t: t["cuts"][MAIN].pop()); refuse("장치 파일", lambda t: t["files"][0].__setitem__(3, stat.S_IFCHR)); refuse("모양이 다름", lambda t: t.pop("files"))
    if os.name != "nt": mac()


def mac():
    app = W / "m/Karly-Music-Player-mac-apple/Karly Music Player.app"; exe = app / "Contents/MacOS/Karly Music Player"; exe.parent.mkdir(parents=True); exe.write_bytes(big); exe.chmod(0o755)
    (app / "Contents/Frameworks").mkdir(); (app / "Contents/Frameworks/lib.dylib").write_bytes(b"lib" * 99); os.symlink("../Frameworks/lib.dylib", app / "Contents/MacOS/link"); z = W / "Karly-Music-Player-mac-apple.zip"
    with zipfile.ZipFile(z, "w") as f:
        for p in sorted((W / "m").rglob("*")):
            i = zipfile.ZipInfo(p.relative_to(W / "m").as_posix() + ("/" if p.is_dir() and not p.is_symlink() else "")); i.create_system, i.external_attr = 3, p.lstat().st_mode << 16
            f.writestr(i, os.readlink(p) if p.is_symlink() else b"" if p.is_dir() else p.read_bytes())
    j = parts_table.mac(z); t = parts.read(j.read_bytes(), V, z.name, z.stat().st_size); p = parts.plan(t, app); check("맥: 같은 앱이면 받을 것은 링크뿐", parts.total(p["get"]) == len("../Frameworks/lib.dylib"), p["get"])
    raw = z.read_bytes(); (W / "got").write_bytes(b"".join(raw[a:a + n] for a, n in p["get"])); n = parts.build(t, app, p, W / "got", W / "new"); check("맥: 링크와 실행 권한까지 같음", tree(n) == tree(app) and os.access(n / "Contents/MacOS/Karly Music Player", os.X_OK) and not os.access(n / "Contents/Frameworks/lib.dylib", os.X_OK)); shutil.rmtree(W / "new")
    f = next(x for x in t["files"] if x[0].endswith("link")); bad = b"../../../../etc/x"; f[1], f[2], f[4], f[5], f[6] = len(bad), hashlib.sha256(bad).hexdigest(), 0, len(bad), 0; g = W / "got2"; g.write_bytes(bad)
    try: parts.build(t, app, {**p, "get": [(0, len(bad))]}, g, W / "new"); check("맥: 앱 밖을 가리키는 링크는 안 만듦", False)
    except parts.Cannot: check("맥: 앱 밖을 가리키는 링크는 안 만듦", True)
    shutil.rmtree(W / "new")


class Web:
    port = 0
    def __init__(self, **kw): self.http = aiohttp.ClientSession(**kw)
    async def __aenter__(self): return self
    async def __aexit__(self, *a): await self.http.close()
    def get(self, url, **kw): u = urlsplit(url); return self.http.get(f"http://127.0.0.1:{Web.port}/{u.hostname}{u.path}", **kw)


async def whole():
    """가짜 GitHub에서: 바뀐 부분만, 끊기면 이어서, 안 되면 통째로."""
    raw, table = Z.read_bytes(), Z.with_suffix(".json").read_bytes(); gh = {"table": table, "cut": 0, "range": True, "digest": None, "empty": False}; asked = []
    async def api(r):
        a = lambda n, d, s=None: {"name": n, "state": "uploaded", "size": len(d), "digest": "sha256:" + (s or hashlib.sha256(d).hexdigest()), "browser_download_url": f"https://github.com/{REPO}/releases/download/v9.9.9/{n}"}      # noqa: E731
        return web.json_response({"tag_name": "v9.9.9", "html_url": "https://github.com/x", "assets": [a(ZIP, raw), *([a(ZIP[:-3] + "json", gh["table"], gh["digest"])] if gh["table"] else [])]})
    async def file(r):
        d = raw if r.match_info["n"] == ZIP else gh["table"]; h = r.headers.get("Range"); a, b = 0, len(d)
        if h and gh["range"]: a, b = (int(x) for x in h[6:].split("-")); b += 1
        if h and gh["empty"]: asked.append((ZIP, 0)); s = web.StreamResponse(status=206, headers={"Content-Range": f"bytes {a}-{b - 1}/{len(d)}"}); s.enable_chunked_encoding(); await s.prepare(r); return s
        asked.append((r.match_info["n"], b - a)); s = web.StreamResponse(status=206 if h and gh["range"] else 200, headers={"Content-Length": str(b - a), **({"Content-Range": f"bytes {a}-{b - 1}/{len(d)}"} if h and gh["range"] else {})}); await s.prepare(r)
        if h and gh["cut"] and b - a > 2000: gh["cut"] -= 1; await s.write(d[a:a + 1000]); r.transport.close(); return s
        await s.write(d[a:b]); return s
    app = web.Application(); app.router.add_get("/api.github.com/{x:.*}", api); app.router.add_get("/github.com/{x:.*}/{n}", lambda r: move(r)); app.router.add_get("/release-assets.githubusercontent.com/{n}", file)
    async def move(r): return web.Response(status=302, headers={"Location": f"https://release-assets.githubusercontent.com/{r.match_info['n']}"})
    run = web.AppRunner(app, shutdown_timeout=0.1); await run.setup(); site = web.TCPSite(run, "127.0.0.1", 0); await site.start(); Web.port = site._server.sockets[0].getsockname()[1]
    updater._session = lambda **kw: Web(**kw); updater.file_name = lambda: ZIP; updater._builtin = lambda: {"update_url": URL}; updater.PATCH_WAIT = (.05, .05, .05); real = parts.read; parts.read = lambda d, v, n, s: real(d, V, n, s)
    swap.blocked = lambda: ""; swap.app_root = lambda exe=None: old; swap.need_space = lambda *a: None; made = []; bad = [None]
    def prepare(z, v, stop, args, key=None):
        if bad[0] and Path(z).is_dir(): raise swap.Problem(bad[0])
        made.append(tree(next(Path(z).iterdir())) if Path(z).is_dir() else Path(z).read_bytes() == raw); return swap.home() / "plan.json"
    swap.prepare = prepare; swap.hand_over = lambda p, quiet=False: None
    async def go():
        made.clear(); asked.clear(); s = {"available": False, "latest": None, "download": None}; u = updater.Updater(s, lambda k: URL if k == "update_url" else "", lambda: None, lambda t: None, lambda: False, lambda: None, lambda: False, lambda: False)
        await u.check(); await u.press(); await asyncio.wait({u.job}); swap._drop(swap.home()); return sum(n for x, n in asked if x == ZIP)
    n = await go(); check(f"업데이트가 바뀐 부분만 받음({n:,} / {len(raw):,})", made == [B] and n < len(raw) / 15, (n, asked))
    gh["cut"] = 2; n = await go(); check("끊겨도 받던 곳부터 이어 받음", made == [B] and gh["cut"] == 0 and n < len(raw) / 8, asked)
    for name, change in (("표가 없는 릴리스", {"table": None}), ("표의 sha256이 다름", {"digest": "0" * 64}), ("표가 깨짐", {"table": b"{}"}), ("한 부분만 주지 않는 곳", {"range": False}), ("표가 다른 파일을 말함", {"table": table.replace(T["files"][2][2].encode(), b"0" * 64)})):
        was = dict(gh); gh.update(change); await go(); check(f"{name}: 통째로 받음", made == [True], (made, asked)); gh.clear(); gh.update(was)
    gh["empty"] = True; await asyncio.wait_for(go(), 20); check("맞다고 하면서 아무것도 안 주면 몇 번 해 보고 멈춤", made == [] and len(asked) <= 6, (made, len(asked))); gh["empty"] = False
    bad[0] = "새 앱이 안 켜짐"; await go(); check("만든 앱이 안 켜지면 통째로 받아서 다시 해 봄", made == [True]); bad[0] = None
    await run.cleanup()

plain(); asyncio.run(whole()); print("모두 통과")
