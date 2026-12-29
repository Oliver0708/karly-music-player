"""시험을 차례로 돌림. 하나가 2분 넘게 안 끝나면 어디서 멈췄는지 적고 실패로 끝냄.   python tests/run.py covers login …
--again: 시간을 재는 시험(TIMED)은 느린 시험용 컴퓨터가 멈칫하면 어긋나서, 안 되면 두 번까지 다시 함. 정말 고장이면 세 번 다 실패함. 다시 해서 된 것은 끝에 모아 적음"""
import subprocess
import sys
from pathlib import Path

LIMIT = 120
TIMED = {"pace", "air", "along", "loudness", "fit", "speaker", "quit", "order", "fade", "sound", "speed", "output", "bar", "update", "related", "lyrics", "find", "library", "tray", "chime", "resume"}
CHILD = f'''
import asyncio, faulthandler, gc, os, runpy, sys, threading, time
def stuck():
    time.sleep({LIMIT})
    print("\\n실패: {LIMIT}초가 지나도 안 끝남", flush=True)
    faulthandler.dump_traceback(all_threads=True)
    for t in [o for o in gc.get_objects() if isinstance(o, asyncio.Task) and not o.done()]:
        t.print_stack()
    sys.stderr.flush(); os._exit(1)
threading.Thread(target=stuck, daemon=True).start()
sys.argv = [sys.argv[1]]; sys.path[0] = os.path.dirname(sys.argv[0])
runpy.run_path(sys.argv[0], run_name="__main__")
'''
again, late = "--again" in sys.argv, []
for name in [a for a in sys.argv[1:] if a != "--again"]:
    for n in range(3 if again and name in TIMED else 1):
        print(f"--- {name}" + (f" (다시 {n})" if n else ""), flush=True)
        r = subprocess.run([sys.executable, "-u", "-c", CHILD, str(Path(__file__).resolve().parent / f"test_{name}.py")])
        if not r.returncode:
            late += [name] * bool(n)
            break
    if r.returncode:
        sys.exit(f"{name}: 끝난 값 {r.returncode}")
if late:
    print("다시 해서 통과한 시험:", ", ".join(late), flush=True)
