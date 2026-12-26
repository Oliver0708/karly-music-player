"""앱 바꾸기: 풀기, 바꾸기, 안 켜지면 되돌리기. 앞부분은 어느 컴퓨터에서나, 끝부분(진짜로 앱을 켜고 끄기)은 리눅스에서만 돎.
묶은 앱을 Mac과 윈도우에서 진짜로 바꿔 보는 것은 packaging/check_update.py. (인터넷 필요 없음)"""
import asyncio, json, os, shutil, stat, subprocess, sys, tempfile, textwrap, threading, zipfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
T = Path(tempfile.mkdtemp()).resolve(); os.environ["KARLY_HOME"] = str(T / "home"); os.environ["KARLY_TOKEN_FILE"] = str(T / "home/data/tok")
from karly_app import APP_NAME, APP_VERSION, cleanup, swap


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


def pack(files, links=(), sep="/"):
    z = T / "t.zip"
    with zipfile.ZipFile(z, "w") as f:
        for n, text in files.items(): f.writestr(n.replace("/", sep), text)
        for n, aim in links:
            i = zipfile.ZipInfo(n); i.create_system = 3; i.external_attr = (stat.S_IFLNK | 0o777) << 16; f.writestr(i, aim)
    return z


def refused(fn, *a):
    try: fn(*a)
    except swap.Problem: return True
    return False


# ---- 풀기 (Mac은 ditto로 풀어서 안전 검사만 같음)
for name, kw in {"위로 나가는 이름": {"files": {"a/../../x": "1"}}, "맨 위에서 시작하는 이름": {"files": {"/etc/x": "1"}}, "드라이브 이름": {"files": {"C:/x": "1"}},
                 "밖을 가리키는 링크": {"files": {"a/b": "1"}, "links": [("a/l", "../../x")]}, "맨 위를 가리키는 링크": {"files": {"a/b": "1"}, "links": [("a/l", "/etc")]},
                 "\\로 밖을 가리키는 링크": {"files": {"a/b": "1"}, "links": [("a/l", "..\\..\\x")]}, "드라이브를 가리키는 링크": {"files": {"a/b": "1"}, "links": [("a/l", "C:\\x")]}}.items():
    check(f"풀지 않음: {name}", refused(swap.unpack, pack(**kw), T / "out") and not (T / "out").exists() and not (T / "x").exists())
(T / "bad.zip").write_text("아님"); check("zip이 아니면 멈춤", refused(swap.unpack, T / "bad.zip", T / "out"))
if not swap.MAC:
    swap.unpack(pack({"K/_internal/a.txt": "가", "K/b": "2"}, sep="\\"), T / "out")
    check("윈도우식 \\ 이름도 풂", (T / "out/K/_internal/a.txt").read_text(encoding="utf-8") == "가"); shutil.rmtree(T / "out")
    check("Karly 앱이 없으면 멈춤", (swap.unpack(pack({"K/b": "2"}), T / "out"), refused(swap.find_app, T / "out"))[1]); shutil.rmtree(T / "out")

# ---- 바꾸기와 되돌리기: 켜는 것만 가짜(파이썬 하나를 켬)
BASE = T / "앱 자리"; root = BASE / (f"{APP_NAME}.app" if swap.MAC else APP_NAME); new, old = swap.beside(root, swap.NEW), swap.beside(root, swap.OLD)
FAKE = textwrap.dedent('''
    import json, os, sys, time
    home, how = sys.argv[1:]
    def say(s): p = home + "/stage.json"; open(p + "t", "w").write(json.dumps({"stage": s, "pid": os.getpid()})); os.replace(p + "t", p)
    if how == "crash": sys.exit(1)
    say("begin")
    if how == "late_crash": say("ready"); sys.exit(1)
    if how == "hang": time.sleep(60)
    if how == "ask": say("keychain"); time.sleep(4)
    say("window"); time.sleep(.5)
''')
opened, kids = [], []


def app(where, mark):
    swap._drop(where); e = swap.exe_of(where); e.parent.mkdir(parents=True); e.write_text(mark)


def go(how, pid=None, no_new=False):
    app(root, "옛"); app(new, "새"); swap._drop(old); swap._drop(swap.home()); opened.clear()
    if no_new: swap._drop(new)
    def open_(r, args):
        opened.append((swap.exe_of(r).read_text(), list(args)))
        kids.append(subprocess.Popen([sys.executable, "-c", FAKE, str(swap.home()), how if len(opened) == 1 else "ok"])); return kids[-1]
    swap._open = open_
    quit_ = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(.4)"])
    plan = swap.home() / "plan.json"
    swap._write(plan, {"pid": pid or quit_.pid, "root": str(root), "new": str(new), "old": str(old), "helper": "", "from": "1", "to": "2", "args": ["x"]})
    kids.clear(); code = swap.run(str(plan)); quit_.wait()
    for k in kids: k.wait()                     # 되돌려 켠 앱이 다음 시험의 stage.json에 쓰지 않게
    return code, swap.exe_of(root).read_text(), swap._read("result.json")


swap._seen = lambda r: True; real_open = swap._open; swap.START_S = 2; swap.QUIT_S = 2
c, now, r = go("ok"); check("앱이 꺼진 뒤 바꾸고, 새 앱이 뜨면 옛 앱을 지움", c == 0 and now == "새" and r["ok"] and not old.exists() and not new.exists() and opened == [("새", ["x"])], (c, now, r, opened))
c, now, r = go("ask"); check("키체인 허락을 묻는 동안은 오래 걸려도 기다림", c == 0 and now == "새", r)
for how in ("crash", "late_crash", "hang"):
    c, now, r = go(how); check(f"새 앱이 안 뜨면({how}) 옛 앱을 돌려놓고 켬", c == 1 and now == "옛" and not r["ok"] and "되돌렸" in r["reason"] and not old.exists() and not new.exists() and opened == [("새", ["x"]), ("옛", [])], (c, now, r, opened))
check("멈춰 있던 새 앱은 끔", kids[0].returncode not in (0, None))
c, now, r = go("ok", pid=os.getpid()); check("앱이 안 꺼지면 아무것도 안 바꿈", c == 1 and now == "옛" and new.exists() and not old.exists() and not opened, (now, r))
real = swap._rename; swap._rename = lambda a, b, s: real(a, b, .5)
c, now, r = go("ok", no_new=True); check("새 앱을 못 놓으면 옛 앱을 돌려놓음", c == 1 and now == "옛" and not old.exists() and opened == [("옛", [])], (now, r)); swap._rename = real
swap._open = real_open

# ---- 남은 것 지우기
swap.app_root = lambda exe=None: root
app(new, "새"); app(old, "옛"); swap._write(swap.home() / "plan.json", {"to": "9"}); mine = BASE / "내 파일.txt"; mine.write_text("1")
check("앱을 지울 때 바꾸다 남은 앱도 목록에 보임", str(new) in cleanup.targets() and str(old) in cleanup.targets())
p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"]); swap._write(swap.home() / "helper.json", {"pid": p.pid})
check("도우미가 일하는 중이면 안 건드림", not swap.sweep(0) and new.exists()); p.wait()
check("남은 것만 지우고 앱과 내 파일은 그대로", swap.sweep() and not new.exists() and not old.exists() and not swap.home().exists() and root.exists() and mine.exists())
app(old, "옛"); cleanup.wipe(False); check("모두 지우고 닫기도 남은 앱을 지움", not old.exists() and root.exists())
os.makedirs(new); (new / "반쯤 복사된 것").write_text("1"); swap._write(swap.home() / "placed.json", {"paths": [str(new)]}); check("복사하다 끊긴 것도 알아보고 지움", swap.sweep() and not new.exists() and not swap.home().exists())
swap._write(swap.home() / "helper.json", {"pid": os.getpid()}); check("바꾸는 사이에 또 켜면 조용히 끝냄", swap.hold()); swap._write(swap.home() / "opened.json", {"at": 1}); check("새 앱은 그냥 켜짐", not swap.hold()); swap._drop(swap.home())
os.makedirs(old); (old / "사진.jpg").write_text("1"); check("Karly 앱이 아닌 폴더는 이름이 같아도 안 지움", swap.sweep() and old.exists()); shutil.rmtree(old)
if swap.WIN: check("임시 폴더(압축 파일 안)에서 켠 앱은 안 바꿈", "압축" in swap.blocked())
tempfile.tempdir = str(T / "home"); os.makedirs(tempfile.tempdir, exist_ok=True)      # 이 시험은 임시 폴더 안에서 도므로, 거기가 임시 폴더가 아닌 척
if not swap.MAC:
    check("바꿀 수 있는 자리", swap.blocked() == "", swap.blocked()); (root / "내 노래.mp3").write_text("1"); check("앱 폴더에 다른 파일이 있으면 통째로 바꾸지 않음", "다른 파일" in swap.blocked()); (root / "내 노래.mp3").unlink()
free = shutil.disk_usage; swap.shutil.disk_usage = lambda p: type("D", (), {"free": 1_000_000})(); check("저장 공간이 모자라면 말함", refused(swap.need_space, 10 ** 8, 10 ** 8)); swap.shutil.disk_usage = free
if sys.platform != "linux":
    shutil.rmtree(T, ignore_errors=True); print("모두 통과"); sys.exit()

# ---- 진짜로: 앱을 켜고, 가짜 GitHub에서 받고, 앱이 꺼지고, 도우미가 바꾸고, 새 앱이 켜짐 (창과 스피커만 가짜)
LAUNCH = '''#!{py}
import os, sys
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here + "/_internal")
sys.frozen, sys.executable, sys._MEIPASS = True, os.path.abspath(__file__), here + "/_internal"
if "{broken}" and not {{"--ready-check", "--swap"}} & set(sys.argv): sys.exit(3)
import test_window
from karly_app.main import main
main()
'''
WINDOW = '''
import json, os, sys, threading, types
from karly_app import APP_VERSION, updater
import aiohttp
from urllib.parse import urlsplit
sys.modules["sounddevice"] = types.ModuleType("sounddevice")
class Web:
    def __init__(s, **kw): s.http = aiohttp.ClientSession(**kw)
    async def __aenter__(s): return s
    async def __aexit__(s, *a): await s.http.close()
    def get(s, url, **kw): u = urlsplit(url); return s.http.get(os.environ["KARLY_FAKE"] + u.path, **kw)
updater._session, updater.file_name = Web, lambda: "Karly-Music-Player-windows.zip"
class Ev(list):
    def __iadd__(s, fn): s.append(fn); return s
over = threading.Event()
class Win:
    def __init__(s): s.events = types.SimpleNamespace(loaded=Ev(), closing=Ev())
    def destroy(s): over.set()
    def hide(s): pass
win = Win()
def create_window(name, url, **k):
    win.url = url; return win
def start(**k):
    for fn in win.events.loaded: fn()
    p = os.environ["KARLY_HOME"] + "/now.json"
    open(p + "t", "w").write(json.dumps({"url": win.url, "version": APP_VERSION, "pid": os.getpid()})); os.replace(p + "t", p)
    over.wait()
w = types.ModuleType("webview"); w.create_window, w.start = create_window, start
g = types.ModuleType("webview.guilib"); g.initialize = lambda: g; w.guilib = g
sys.modules["webview"], sys.modules["webview.guilib"] = w, g
'''


def make(where, version, broken=""):
    swap._drop(where); inside = where / "_internal"; shutil.copytree(ROOT / "karly_app", inside / "karly_app", ignore=shutil.ignore_patterns("__pycache__"))
    f = inside / "karly_app/__init__.py"; f.write_text(f.read_text().replace(f'"{APP_VERSION}"', f'"{version}"'))
    f = inside / "karly_app/defaults.json"; d = json.loads(f.read_text()); d["update_url"] = "https://api.github.com/repos/some/karly/releases/latest"; f.write_text(json.dumps(d))
    (inside / "test_window.py").write_text(WINDOW); e = where / APP_NAME; e.write_text(LAUNCH.format(py=sys.executable, broken=broken)); e.chmod(0o755); (where / "THIRD_PARTY.md").write_text("")


async def real_run():
    import aiohttp, hashlib
    from aiohttp import web
    home, inst = T / "real/home", T / "real/Karly Music Player"; zips = {}

    def release(version, broken=""):
        make(T / "build/Karly Music Player", version, broken); z = Path(shutil.make_archive(str(T / version), "zip", T / "build"))
        zips["now"] = (version, z.read_bytes())

    async def api(r):
        v, data = zips["now"]; n = "Karly-Music-Player-windows.zip"
        return web.json_response({"tag_name": f"v{v}", "html_url": "https://github.com/some/karly/releases", "assets": [{"name": n, "state": "uploaded", "size": len(data),
            "digest": "sha256:" + hashlib.sha256(data).hexdigest(), "browser_download_url": f"https://github.com/some/karly/releases/download/v{v}/{n}"}]})
    s = web.Application(); s.router.add_get("/repos/some/karly/releases/latest", api)
    async def give(r): return web.Response(body=zips["now"][1])
    s.router.add_get("/some/karly/releases/download/{tag}/{name}", give)
    run = web.AppRunner(s); await run.setup(); site = web.TCPSite(run, "127.0.0.1", 0); await site.start()
    env = {**os.environ, "KARLY_HOME": str(home), "KARLY_TOKEN_FILE": str(home / "data/tok"), "KARLY_FAKE": f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"}
    (home / "data").mkdir(parents=True); (home / "data/tok").write_text("토큰"); (home / "data/settings.json").write_text(json.dumps({"volume": 0.33, "bg_color": "#123456"})); (home / "data/lists.json").write_text("[1]")
    make(inst, APP_VERSION); log = home / "logs/karly.log"

    def now():
        try: return json.loads((home / "now.json").read_text())
        except (OSError, ValueError): return {}

    async def until(fn, what, seconds=30):
        for _ in range(seconds * 10):
            if (v := await fn() if asyncio.iscoroutinefunction(fn) else fn()): return v
            await asyncio.sleep(.1)
        raise AssertionError(what + "\n" + log.read_text()[-3000:])

    async def snap(h):
        d = now(); u = d.get("url", "")
        try:
            async with h.ws_connect(u.replace("http", "ws").replace("/?", "/events?")) as ws: return (await ws.receive_json(timeout=3))["data"]
        except Exception: return None

    async def press(h):
        u = now()["url"]; base, key = u.split("/?k=")
        async with h.post(base + "/api/update_now", json={"args": {}}, headers={"X-Karly-Key": key}) as r: return await r.json()
    left = lambda: [str(p) for p in (swap.beside(inst, swap.NEW), swap.beside(inst, swap.OLD), home / "cache/update") if p.exists()]
    async with aiohttp.ClientSession() as h:
        release("9.0.0", "yes"); old_app = subprocess.Popen([str(inst / APP_NAME)], env=env, start_new_session=True); threading.Thread(target=old_app.wait, daemon=True).start(); first = await until(now, "앱이 안 켜짐")
        async def is_new(): d = await snap(h); return d and d["update"]["state"] == "new"
        await until(is_new, "새 버전을 못 찾음"); assert (await press(h))["ok"]
        back = await until(lambda: now().get("pid") != first["pid"] and now(), "되돌린 앱이 안 켜짐"); await until(lambda: not left(), f"남은 것 {left()}")
        d = await snap(h); check("진짜로: 켜지지 않는 새 버전이면 쓰던 버전으로 되돌리고 까닭을 말함", back["version"] == APP_VERSION and d["update"]["state"] == "failed" and "되돌렸" in d["update"]["reason"] and "9.0.0" in d["update"]["reason"], d["update"])
        release("9.1.0"); assert (await press(h))["ok"]
        up = await until(lambda: now().get("version") == "9.1.0" and now(), "새 앱이 안 켜짐"); await until(lambda: not left(), f"남은 것 {left()}")
        d = await snap(h)
        check("진짜로: 다시 누르면 새 버전으로 바뀌고 최신이라고 보임", d["app"]["version"] == "9.1.0" and d["update"]["state"] == "newest" and not swap.alive(back["pid"]), d["update"])
        check("진짜로: 설정, 로그인, 목록은 그대로", d["settings"]["volume"] == 0.33 and d["settings"]["bg_color"] == "#123456" and (home / "data/tok").read_text() == "토큰" and (home / "data/lists.json").read_text() == "[1]")
        check("진짜로: 옆에 남긴 것이 없음", sorted(p.name for p in inst.parent.iterdir()) == ["Karly Music Player", "home"]); text = log.read_text()
        check("진짜로: 기록에 오류가 없음", " ERROR " not in text and "Traceback" not in text and "업데이트를 마쳤어요" in text, text[-3000:])
        os.kill(up["pid"], 9)
    await run.cleanup()
asyncio.run(real_run()); shutil.rmtree(T, ignore_errors=True); print("모두 통과")
