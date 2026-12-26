"""시험을 차례로 돌림. 하나가 2분 넘게 안 끝나면 어디서 멈췄는지 적고 실패로 끝냄.   python tests/run.py covers login …"""
import subprocess
import sys
from pathlib import Path

LIMIT = 120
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
for name in sys.argv[1:]:
    print(f"--- {name}", flush=True)
    r = subprocess.run([sys.executable, "-u", "-c", CHILD, str(Path(__file__).resolve().parent / f"test_{name}.py")])
    if r.returncode:
        sys.exit(f"{name}: 끝난 값 {r.returncode}")
