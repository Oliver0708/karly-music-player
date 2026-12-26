"""앱을 끌 때 스피커가 다 닫힌 뒤에 끝나는지. 창과 스피커는 가짜, 앱은 main()을 그대로 돌림."""
import os, subprocess, sys, tempfile, textwrap
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
CHILD = textwrap.dedent('''
    import subprocess, sys, tempfile, time, types
    sys.path.insert(0, sys.argv[1]); mode = sys.argv[2]
    open_ = []
    class Out:
        def __init__(s, **k): s.rate = k["samplerate"]; open_.append(s)
        def start(s): pass
        def write(s, a): time.sleep(len(a) / s.rate)
        def stop(s): pass
        def abort(s): time.sleep(.2)
        def close(s): open_.remove(s)
    sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None)
    from karly_app import speaker; speaker.system = None                 # 이 컴퓨터의 진짜 장치 목록은 안 봄(가짜 스피커에는 없는 것이라 소리 없이 지나감)
    import os
    from karly_app import main as m, core
    from karly_app.media import Track
    real = os._exit
    def leave(code): print("RESULT", len(open_), len(made), flush=True); real(code)
    os._exit = leave
    f = tempfile.mkdtemp() + "/a.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=20", f], check=True)
    cores, made = [], []
    init = core.Core.__init__
    core.Core.__init__ = lambda s, *a, **k: (init(s, *a, **k), cores.append(s))[0]
    class Ev(list):
        def __iadd__(s, fn): s.append(fn); return s
    class Win:
        def __init__(s): s.events = types.SimpleNamespace(loaded=Ev(), closing=Ev(), before_show=Ev(), shown=Ev())
        def destroy(s): pass
        def hide(s): pass
    win = Win()
    def start(**k):
        cores[0].player.play(Track(title="a", src=f, kind="file", duration_ms=20000))
        for _ in range(100):
            if open_: made.append(1); break
            time.sleep(.05)
        time.sleep(.5)
        if mode == "cmdq": sys.platform = "darwin"; win.events.closing[0](); print("closing이 돌아옴: 실패"); real(3)
    sys.modules["webview"] = types.SimpleNamespace(create_window=lambda *a, **k: win, start=start)
    sys.argv = ["karly"]; m.main(); print("main이 돌아옴"); real(4)
''')
for mode in ("cmdq", "close"):
    home = tempfile.mkdtemp()
    env = {**os.environ, "HOME": home, "USERPROFILE": home, "APPDATA": home, "LOCALAPPDATA": home, "XDG_DATA_HOME": home, "XDG_CONFIG_HOME": home, "XDG_CACHE_HOME": home, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, "-c", CHILD, str(ROOT), mode], env=env, capture_output=True, text=True, encoding="utf-8", timeout=40)
    print(mode, r.returncode, r.stdout.strip()[-120:])
    assert r.returncode == 0 and "RESULT 0 1" in r.stdout, r.stderr[-1500:]
print("모두 통과")
