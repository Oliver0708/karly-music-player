"""디스코드가 켜지면 열기: 언제 여는지, 언제 넣고 빼는지. 디스코드와 컴퓨터의 기능은 가짜(진짜 묶은 앱으로 보는 것은 packaging/check_autostart.py)."""
import ctypes, json, os, plistlib, shutil, subprocess, sys, tempfile, textwrap, types
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
T = Path(tempfile.mkdtemp()).resolve(); H = T / "집 '하나'"; H.mkdir()
for n in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"): os.environ[n] = str(H)
os.environ.pop("KARLY_HOME", None)
from karly_app import FILE_NAME, autostart as A, cleanup, swap
from karly_app.settings import Settings


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


# ---- 새로 켜진 순간만 고르기 (윈도우 쪽 규칙)
def eye(text):
    e = A.Eye(); return "".join("O" if e.look(c == "1") else "." for c in text)


check("켜질 때 한 번만", eye("0011110") == "..O....", eye("0011110"))
check("감시를 시작할 때 이미 켜져 있으면 그것도 켜진 것", eye("111") == "O..")
check("업데이트하며 잠깐 꺼졌다 켜지는 것은 새로 켜진 것이 아님", eye("1100111") == "O......", eye("1100111"))
check("완전히 껐다 켜면 새로 켜진 것", eye("110001") == "O....O", eye("110001"))
check("이름은 디스코드 세 가지만(업데이트 도우미나 다른 봇 이름은 아님)", A.DISCORDS == {"discord.exe", "discordptb.exe", "discordcanary.exe"})

# ---- Mac 스크립트를 진짜 sh로. pgrep, open, launchctl은 가짜이고 sleep이 불릴 때마다 상황이 한 칸씩 넘어감
if os.name == "posix":
    F = T / "bin"; F.mkdir(); st = T / "st"
    app = T / "내 앱 (1)" / "Karly $HOME 'x'.app"; exe = app / "Contents/MacOS" / FILE_NAME
    tools = {"pgrep": f'case "$*" in *Discord*) [ -e "{st}/discord" ];; *MacOS*) [ -e "{st}/karly" ];; esac',
             "open": f'echo "$2|$4" >> "{st}/opened"; [ "$1" = -g ] && touch "{st}/karly"', "launchctl": f'echo "$*" >> "{st}/ctl"',
             "sleep": f'n=$(cat "{st}/n"); echo $((n+1)) > "{st}/n"; sh "{st}/step" $n'}
    for n, body in tools.items(): (F / n).write_text(f"#!/bin/sh\n{body}\n"); (F / n).chmod(0o755)

    def mac(steps, **start):
        """steps: 한 칸마다 할 일. D 디스코드 켬, d 끔, K Karly 켬, k 끔, A 앱 있음, a 없음, . 그대로. 다 쓰면 끝냄."""
        shutil.rmtree(st, ignore_errors=True); st.mkdir(); shutil.rmtree(app, ignore_errors=True)
        do = {"D": f'touch "{st}/discord"', "d": f'rm -f "{st}/discord"', "K": f'touch "{st}/karly"', "k": f'rm -f "{st}/karly"',
              "A": 'chmod +x "$E"', "a": 'chmod -x "$E"', ".": ":"}.items()
        exe.parent.mkdir(parents=True); exe.write_text(""); exe.chmod(0o755)
        A._save(A._script(), A.script_text(str(app)).encode(), 0o755); A._save(A._plist(), A.plist_bytes(), 0o644)
        (st / "n").write_text("0")
        (st / "step").write_text("case $1 in\n" + "".join(f"{i}) {dict(do)[c]};;\n" for i, c in enumerate(steps)) + f'*) rm -f "{A._plist()}";;\nesac\n')
        for k in start: (st / k).touch()
        r = subprocess.run([A._script()], env={**os.environ, "E": str(exe), "PATH": f"{F}:/usr/bin:/bin"}, capture_output=True, text=True, timeout=60)
        assert r.returncode == 0 and not r.stderr, r.stderr
        return (st / "opened").read_text().splitlines() if (st / "opened").exists() else []

    one = [f"{app}|{A.QUIET}"]
    got = mac("..D....")
    check("Mac: 디스코드가 켜지면 앱을 뒤에서 한 번 염(이상한 글자가 든 자리도)", got == one, got)
    check("Mac: 감시가 켜질 때 디스코드가 이미 떠 있으면 염", mac("...", discord=1) == one)
    check("Mac: Karly가 켜져 있으면 안 엶", mac("..D....", karly=1) == [])
    check("Mac: Karly가 죽어도 디스코드를 다시 켜기 전에는 안 엶", mac("..D..k.....") == one)
    check("Mac: Karly가 죽은 뒤 디스코드를 껐다 켜면 다시 엶", mac("..D..kd....D..") == one * 2)
    check("Mac: 디스코드가 업데이트하며 껐다 켜지는 것은 한 번으로 셈", mac("..D.kd.D...") == one, mac("..D.kd.D..."))
    check("Mac: 새 버전으로 바꾸느라 앱이 없는 사이에 디스코드가 켜지면, 앱이 돌아온 뒤에 엶", mac("a.D..A..") == one)
    Path(A._script()).with_name("settings.json").write_text("{}")
    mac("a" + "." * 80)
    check("Mac: 앱이 오래 없으면 감시만 스스로 지움. 설정은 그대로", not Path(A._script()).exists() and not Path(A._plist()).exists() and Path(A._script()).with_name("settings.json").exists()
          and (st / "ctl").read_text().split()[0] == "bootout" and int((st / "n").read_text()) == A.LOST_N, (st / "n").read_text())
    mac("a" + "." * 40 + "A" + "." * 40)
    check("Mac: 바꾸는 동안 3분쯤 없는 것은 견딤", int((st / "n").read_text()) > 80)

    # ---- Mac: 넣고 빼기. launchctl만 가짜
    ctl, loaded = [], []
    def launchctl(*a):
        ctl.append(a[0])
        if a[0] == "bootstrap": loaded.append(1)
        if a[0] == "bootout": loaded.clear()
        return 0 if loaded or a[0] in ("bootstrap", "bootout") else 113
    A._launchctl, real_ctl = launchctl, A._launchctl
    A.MAC, A.place = True, lambda: (str(app), "")
    check("Mac: 처음 넣기", A.put() and loaded and Path(A._plist()).exists() and os.access(A._script(), os.X_OK))
    p = plistlib.loads(Path(A._plist()).read_bytes())
    check("Mac: 켤 때마다 돌고, 관리자 자리가 아닌 내 폴더에만", p["RunAtLoad"] and p["ProgramArguments"] == [A._script()] and A._plist().startswith(str(H)))
    ctl.clear(); before = os.stat(A._plist()).st_mtime_ns, os.stat(A._plist()).st_ino
    check("Mac: 이미 있으면 파일을 다시 안 씀", A.put() and (os.stat(A._plist()).st_mtime_ns, os.stat(A._plist()).st_ino) == before and ctl == ["print", "kickstart"], ctl)
    A.place = lambda: (str(T / "옮긴 앱.app"), "")
    check("Mac: 앱을 옮기면 새 자리로 바꾸고, 켤 때 도는 파일(plist)은 그대로", A.put() and "옮긴 앱" in Path(A._script()).read_text(encoding="utf-8") and os.stat(A._plist()).st_ino == before[1])
    check("Mac: 지우기 목록에 보임", A._plist() in cleanup.targets())
    A.remove(); check("Mac: 빼면 파일도 없음", not A.marks() and not loaded and not list(Path(A._plist()).parent.iterdir()))
    A.remove(last=True); check("앱이 끝나는 중에는 늦게 온 넣기가 다시 넣지 않음", A.put() is False and not A.marks()); A._over = False
    if sys.platform != "darwin" and shutil.which("bash"):
        A.put(); (F / "security").write_text("#!/bin/sh\n"); (F / "security").chmod(0o755)
        r = subprocess.run(["bash", str(ROOT / "uninstall/uninstall_mac.sh"), "--yes"], env={**os.environ, "PATH": f"{F}:/usr/bin:/bin"}, capture_output=True, text=True)
        check("Mac: 지우기 스크립트가 감시도 지움", r.returncode == 0 and not Path(A._plist()).exists() and "LaunchAgents" in r.stdout, r.stdout + r.stderr)
    A.MAC, A._launchctl = sys.platform == "darwin", real_ctl

# ---- 윈도우: 레지스트리와 신호는 가짜
reg, live, spawned = {}, set(), []


class Key:
    def __init__(s, _, name, *a): s.name = name
    def __enter__(s): return s
    def __exit__(s, *a): pass


def gone(key, name):
    if (key.name, name) not in reg: raise FileNotFoundError
    del reg[key.name, name]


def ask(key, name):
    if (key.name, name) not in reg: raise FileNotFoundError
    return reg[key.name, name], 1


real = {n: sys.modules.get(n) for n in ("winreg",)}
sys.modules["winreg"] = types.SimpleNamespace(HKEY_CURRENT_USER=0, REG_SZ=1, KEY_SET_VALUE=2, OpenKey=Key, CreateKey=Key, QueryValueEx=ask, DeleteValue=gone, SetValueEx=lambda k, n, _, t, v: reg.__setitem__((k.name, n), v))
last = [0]
if not hasattr(ctypes, "get_last_error"): ctypes.get_last_error, ctypes.set_last_error = lambda: last[0], lambda v: last.__setitem__(0, v)


class K32:
    """감시가 도는지(STOP 신호가 있는지)와 앱이 켜져 있는지(MUTEX)만 흉내."""
    script = []
    def OpenEventW(s, _a, _b, name): return 7 if name in live else 0
    def OpenMutexW(s, _a, _b, name): return 8 if name in live else 0
    def SetEvent(s, h): live.discard(A.STOP); return 1
    def CloseHandle(s, h): return 1
    def GetCurrentProcess(s): return -1
    def K32EmptyWorkingSet(s, h): return 1
    def CreateEventW(s, _a, _b, _c, name):
        ctypes.set_last_error(183 if name in live else 0); live.add(name); return 7
    def WaitForSingleObject(s, h, ms): return 0x102 if s.script else 0


k = K32()
A._k32, A.WIN, A.MAC = lambda: k, True, False
A._spawn = lambda exe, arg: (spawned.append((exe, arg)), live.add(A.STOP if arg == A.FLAG else A.MUTEX))
exe = f"C:\\내 앱\\{FILE_NAME}.exe"; A.place = lambda: ("C:\\내 앱", "")
value = (A.RUN, FILE_NAME)
check("윈도우: 처음 넣기", A.put() and reg == {value: f'"{exe}" --watch-discord'} and spawned == [(exe, A.FLAG)], (reg, spawned))
check("윈도우: 이미 있으면 그대로", A.put() and len(spawned) == 1)
A.place = lambda: ("D:\\새 자리", ""); A.put()
check("윈도우: 앱을 옮기면 옛 감시를 끄고 새 자리로", reg[value].startswith('"D:\\새 자리') and len(spawned) == 2)
A.pause(); check("윈도우: 새 버전으로 바꾸기 직전에는 돌던 것만 멈춤", A.STOP not in live and value in reg)
A.put(); reg[A.APPROVED, FILE_NAME] = b"\2"; A.remove(); check("윈도우: 빼면 바로 멈추고 줄도 지움", A.STOP not in live and value not in reg and (A.APPROVED, FILE_NAME) in reg)
A.put(); A.remove(everything=True); check("윈도우: 앱을 지울 때는 작업 관리자가 적은 것까지", not reg and A.STOP not in live)


def win(steps, exe_=exe, run=True):
    live.clear(); spawned.clear(); reg.clear(); sys.executable, keep = exe_, sys.executable
    if run: reg[value] = f'"{exe}" --watch-discord'
    k.script = list(steps[1:]); now = {"on": False}

    def on():
        c = steps[len(steps) - len(k.script) - 1]
        if c in "Dd": now["on"] = c == "D"
        if c == "K": live.add(A.MUTEX)
        if c == "k": live.discard(A.MUTEX)
        return now["on"]
    def wait(h, ms):
        if not k.script: return 0
        k.script.pop(0); return 0x102
    A.discord_on, k.WaitForSingleObject = on, wait
    try: assert A.watch() == 0
    finally: sys.executable = keep
    return spawned[:]


up = [(exe, A.QUIET)]
check("윈도우: 디스코드가 켜지면 한 번 염", win("..D...") == up, spawned)
check("윈도우: Karly가 켜져 있으면 안 엶", win(".KD...") == [])
check("윈도우: Karly가 죽은 뒤 디스코드를 껐다 켜면 다시 엶", win(".D.k...d...D.") == up * 2, spawned)
check("윈도우: 다른 데서 줄을 지웠으면 열지 않고 끝남", win(".D.....", run=False) == [])
check("윈도우: 자리의 큰 글씨 작은 글씨가 달라도 같은 앱", win(".D.", exe_=exe.upper()) == [(exe.upper(), A.QUIET)], spawned)
live.add(A.STOP); check("윈도우: 감시는 하나만", A.watch() == 0)
A.WIN = sys.platform == "win32"
if real["winreg"]: sys.modules["winreg"] = real["winreg"]
else: del sys.modules["winreg"]

# ---- 0.1.7이 저장한 설정: 켜져 있고, 아직 안 알린 것으로
s = Settings(); s.path.parent.mkdir(parents=True, exist_ok=True); s.path.write_text(json.dumps({"volume": 0.3, "presence": False}), encoding="utf-8")
s = Settings(); check("옛 설정에서도 처음에는 켜짐", s.get("discord_start") is True and s.get("discord_start_told") is False and s.get("volume") == 0.3)

# ---- 앱을 통째로(창은 가짜): 끝나는 까닭마다 감시를 빼는지 두는지
CHILD = textwrap.dedent('''
    import asyncio, os, sys, threading, time, types
    sys.path.insert(0, sys.argv[1]); mode = sys.argv[2]
    from karly_app import autostart, cleanup, core, main as m, native, swap
    did, made = [], {}
    autostart.place = lambda: (None, "") if mode == "source" else ("/x", "")
    autostart.put = lambda: did.append("put") or True
    autostart.remove = lambda last=False, everything=False: did.append("remove" + ("-all" if everything else ""))
    autostart.keep = lambda: did.append("keep")
    native.ending = lambda: mode == "logout"
    native._show = lambda w: w.show()
    native.window_args = lambda q: {"hidden": True} if q else {}
    swap.report = lambda s: did.append(s) if s == "window" else None
    real = os._exit
    def leave(code): print("DID", *did, "| hidden" if made.get("hidden") else "|", flush=True); real(code)
    os._exit = leave
    cores = []; init = core.Core.__init__
    core.Core.__init__ = lambda s, *a, **k: (init(s, *a, **k), cores.append(s))[0]
    class Ev(list):
        def __iadd__(s, fn): s.append(fn); return s
        def wait(s, t=None): return True
    class Win:
        def __init__(s): s.events = types.SimpleNamespace(loaded=Ev(), closing=Ev(), minimized=Ev(), restored=Ev(), maximized=Ev(), before_show=Ev(), shown=Ev())
        def destroy(s): pass
        def hide(s): did.append("hide")
        def show(s): did.append("show")
        minimize = restore = destroy
    win = Win()
    def start(**k):
        for fn in win.events.loaded: fn()
        c = cores[0]
        def go(x): return asyncio.run_coroutine_threadsafe(x, c.loop).result(10)
        if mode == "toggle": go(c.save_settings({"discord_start": False})); go(c.save_settings({"discord_start": True})); go(c.save_settings({"volume": 0.4}))
        if mode == "update": c.update["state"] = "swapping"
        if mode in ("ask", "logout_live"):
            c.together = {"run": types.SimpleNamespace(phase="live")}; native.ending = lambda: mode == "logout_live"
            print("CLOSING", win.events.closing[0](), flush=True); c.together = None
        assert mode == "source" or c._autostart_public()["why"] == ""
    sys.modules["webview"] = types.SimpleNamespace(create_window=lambda *a, **k: (made.update(k), win)[1], start=start)
    sys.argv = ["karly"] + sys.argv[3:]; m.main()
''')


def run(mode, *args, settings=None, known=True):
    home = Path(tempfile.mkdtemp())
    env = {**os.environ, **{n: str(home) for n in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME")}, "PYTHONIOENCODING": "utf-8", "KARLY_TOKEN_FILE": str(home / "tok")}
    if known:                                            # 칼리가 한 번 확인한 사람(아니면 감시를 넣지 않음)
        code = "import sys;sys.path.insert(0,sys.argv[1]);from karly_app import paths;p=paths.data_dir();p.mkdir(parents=True,exist_ok=True);(p/'access.json').write_text('{}')"
        subprocess.run([sys.executable, "-c", code, str(ROOT)], env=env, check=True)
    if settings is not None:
        code = "import json,sys;sys.path.insert(0,sys.argv[1]);from karly_app import paths;p=paths.data_dir();p.mkdir(parents=True,exist_ok=True);(p/'settings.json').write_text(sys.argv[2])"
        subprocess.run([sys.executable, "-c", code, str(ROOT), json.dumps(settings)], env=env, check=True)
    r = subprocess.run([sys.executable, "-c", CHILD, str(ROOT), mode, *args], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr[-2000:]
    return " / ".join(r.stdout.split("\n")).strip(" /")


for name, want, *a in [("직접 끄면 바로 뺌", "DID window put remove |", "hand"), ("로그아웃이나 컴퓨터 끄기면 그대로", "DID window put keep |", "logout"),
                       ("새 버전으로 바꾸려고 닫히면 그대로", "DID window put keep |", "update"), ("설정에서 끄면 빼고 켜면 넣음. 다른 설정은 상관없음", "DID window put remove put remove |", "toggle"),
                       ("송출 중에 닫으면 창을 보이고 물어봄", "CLOSING False / DID window put show remove |", "ask"), ("송출 중에 컴퓨터를 끄면 묻느라 막지 않음", ("" if sys.platform == "darwin" else "CLOSING True / ") + "DID window put keep |", "logout_live"),
                       ("소스로 켠 앱은 설치한 앱의 감시를 건드리지 않음", "DID window |", "source"), ("디스코드가 켠 앱은 창을 띄우지 않고 시작", "DID window put remove | hidden", "hand", A.QUIET)]:
    got = run(*a)
    check(name, got == want, got)
got = run("hand", known=False)
check("칼리가 확인한 적 없는 사람은 디스코드가 켜져도 앱이 저절로 열리지 않게 함", " put" not in got, got)
got = run("hand", settings={"discord_start": False}); check("설정에서 꺼 둔 채 앱을 열면 넣지 않음", got == "DID window remove remove |", got)
print("모두 통과")
