"""소리가 출력 장치를 따라가는지 진짜 장치로 봄. 배포 전 검사로만 씀(소리가 나고, Mac에서는 기본 출력 장치를 잠깐 바꿨다가 되돌림).
  python packaging/check_sound.py
Mac: 가상 장치를 만들어 '새로 꽂은 헤드셋'처럼 쓰고 지움. 윈도우: 장치를 만들 수 없어서 있는 장치끼리만 옮겨 봄. 장치가 없으면 있는 그대로 적고 넘어감.
장치 이름은 이 컴퓨터의 것이므로 사람이 쓰는 PC에서 돌린 결과를 남에게 줄 때는 지울 것."""
import ctypes
import logging
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = HOME = tempfile.mkdtemp()
logging.basicConfig(level=logging.INFO, format="     %(name)s %(message)s")
from karly_app import speaker  # noqa: E402
from karly_app.media import probe_file  # noqa: E402
from karly_app.player import LocalPlayer  # noqa: E402

MAC, bad = sys.platform == "darwin", []


def step(name, ok, more="", must=True):
    print("OK  " if ok else "FAIL" if must else "INFO", name, more, flush=True)
    if not ok and must:
        bad.append(name)
    return ok


def wait(fn, sec=8):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        if fn():
            return True
        time.sleep(0.05)
    return False


def show():
    for d in speaker.system.devices():
        print("    ", "*" if d.num == speaker.system.default() else " ", d.num, repr(d.name), "숨은 것" if d.hidden else "")


def pa(n):
    """PortAudio가 그 번호를 아는지와 이름."""
    import sounddevice as sd
    d = next((d for d in speaker.system.devices() if d.num == n), None)
    i = speaker.system.index(sd, d, speaker._table) if d else None
    return None if i is None else sd.query_devices(i)["name"]


class MacDevice:
    """지금 기본 장치를 감싼 가상 장치. 기본 출력으로 고를 수 있음."""

    def __init__(self):
        import objc
        from Foundation import NSDictionary
        self.ca = speaker.system.ca
        self.old = speaker.system.default()
        uid = next(d.id for d in speaker.system.devices() if d.num == self.old)
        d = NSDictionary.dictionaryWithDictionary_({"uid": "karly-check", "name": "Karly Check", "private": 0, "stacked": 0, "subdevices": [{"uid": uid}]})
        n = ctypes.c_uint32(0)
        self.ca.AudioHardwareCreateAggregateDevice.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
        err = self.ca.AudioHardwareCreateAggregateDevice(objc.pyobjc_id(d), ctypes.byref(n))
        if err or not n.value:
            raise OSError(f"가상 장치를 못 만듦 {err}")
        self.num = n.value

    def default(self, n):
        v = ctypes.c_uint32(n)
        self.ca.AudioObjectSetPropertyData.argtypes = (ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)
        return self.ca.AudioObjectSetPropertyData(1, speaker.system._at("dOut"), 0, None, 4, ctypes.byref(v))

    def remove(self):
        if self.num:
            self.ca.AudioHardwareDestroyAggregateDevice(ctypes.c_uint32(self.num)); self.num = 0


def run():
    if not step("장치를 물어볼 수 있음", speaker.system is not None):
        return
    show()
    devs = speaker.system.devices()
    listed = speaker.listing()
    step("고르는 목록", len({d["id"] for d in listed["devices"]}) == len(listed["devices"]) and all(d["name"] for d in listed["devices"]), str(len(listed["devices"])))
    tone = os.path.join(HOME, "tone.wav")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=d=120:r=48000", tone], check=True)
    p = LocalPlayer(lambda t: None, volume=0.02)
    p.play(probe_file(tone))
    if not devs:
        step("장치가 없으면 시간만 흐름", wait(lambda: p.null_output) and wait(lambda: p.position_ms > 500), str(p.error))
        print("INFO 이 컴퓨터에는 소리 장치가 없어서 옮겨 보지 못함")
        return p.quit()
    at = lambda: {s.aim for s in speaker._open}
    first = speaker.wanted()
    ok = wait(lambda: at() == {first} and p.position_ms > 500 and not p.null_output)
    if not step("소리가 남", ok, f"{p.error} {p.null_output}", must=MAC):
        return p.quit()

    def moved(name, uid, sec=4.0):
        x, t = p.position_ms, time.monotonic()
        ok = wait(lambda: at() == {uid}, sec); took = time.monotonic() - t
        y = p.position_ms; ok2 = wait(lambda: p.position_ms > y + 400, 5)
        lost = (p.position_ms - x) / 1000 - (time.monotonic() - t)
        step(name, ok and ok2 and p.playing and not p.null_output and not p.error and abs(lost) < 1.5, f"{took:.1f}초, 자리 차이 {lost:+.2f}초 {p.error or ''}")
    if MAC:
        v = None
        try:
            v = MacDevice(); one = lambda: next((d for d in speaker.system.devices() if d.num == v.num), None); wait(one, 5); new = one()      # 만든 장치는 조금 뒤에 나타남
            if new is None:
                raise OSError("만든 장치가 목록에 안 나타남")
            print("     PortAudio가 아는 새 장치:", pa(v.num))
            step("새 장치가 목록에 보임", any(d["id"] == new.id for d in speaker.listing()["devices"]))
            step("기본 장치를 바꿈", v.default(v.num) == 0 and wait(lambda: speaker.system.default() == v.num, 5)); moved("새로 꽂은 장치로 옮겨 감", new.id)
            print("     PortAudio가 아는 새 장치:", pa(v.num))
            speaker.choose({"id": first, "name": ""}); moved("직접 고르기", first, 2)
            speaker.choose({}); moved("기본 설정으로", new.id, 3)
            v.remove(); wait(lambda: speaker.system.default() not in (-1, new.num), 5); moved("쓰던 장치가 없어지면 남은 장치로", speaker.wanted() or first, 6)
        except (OSError, StopIteration, ImportError) as e:
            step("가상 장치", False, f"{type(e).__name__} {e}", must=False)
        finally:
            if v:
                v.remove(); v.default(v.old)
    else:
        for d in devs:
            if d.id != first:
                speaker.choose({"id": d.id, "name": d.name}); moved("직접 고르기", d.id); speaker.choose({}); moved("기본 설정으로", first)
                break
        else:
            print("INFO 장치가 하나뿐이라 옮겨 보지 못함")
    p.quit()


try:
    run()
except Exception as e:
    import traceback
    traceback.print_exc()
    step("검사", False, f"{type(e).__name__} {e}")
print("결과:", "FAIL " + ", ".join(bad) if bad else "OK", flush=True)
os._exit(1 if bad else 0)
