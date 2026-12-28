"""소리가 나갈 장치: 무엇이 있는지, 지금 어디로 나가야 하는지, 바뀌었는지.

고른 장치가 있으면 그쪽, 없거나 빠져 있으면 컴퓨터의 기본 장치. 틀어 둔 곡은 1초에 한 번 stale()을 보고, 바뀌었으면 그 자리에서 다시 엶(player.py).
PortAudio는 켜질 때 본 장치만 알고 장치를 번호로 부르므로, 장치는 윈도우와 Mac에게 직접 묻고 PortAudio의 번호는 여는 순간에만 찾음.
PortAudio가 모르는 새 장치면 열린 스피커가 하나도 없을 때 PortAudio를 다시 켬. 장치를 물어볼 수 없으면 예전처럼 PortAudio의 기본 장치를 씀.
장치 이름은 이 PC의 설정에만 두고 기록에는 적지 않음.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time
from typing import Callable, NamedTuple, Optional

log = logging.getLogger("karly.speaker")
SPEAKER = threading.Lock()      # 스피커를 열고, 켜고, 끊고, 닫는 건 한 번에 하나씩. 두 곡을 동시에 끊으면 Mac에서 서로 기다리다 멈출 수 있음
LOOK_S = 1.0                    # 장치가 바뀌었는지 보는 간격(틀어 둔 곡이 있을 때만)
AGAIN_S = 5.0                   # 못 옮겼을 때 다시 해 보기까지
STUCK_S = 1.0                   # Mac: 이만큼 소리를 안 받으면 빠진 장치


class Device(NamedTuple):
    id: str                     # 껐다 켜도 같은 이름표
    name: str
    num: int                    # 지금 이 순간의 번호
    hidden: bool = False


class Busy(Exception):
    """PortAudio를 다시 켜야 하는데 다른 곡이 아직 스피커를 쓰는 중. 그 곡도 곧 비켜 줌(stale)."""


# -------------------------------------------------------------------- 윈도우
class Windows:
    """winmm(PortAudio가 쓰는 것과 같은 창구). 번호는 장치가 바뀔 때마다 다시 매겨지고, 이름은 31자에서 잘려서 온전한 이름은 등록 정보에서 읽음."""

    def __init__(self) -> None:
        self.m = ctypes.WinDLL("winmm")
        self.m.waveOutMessage.argtypes = (ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p)
        self.m.waveOutGetDevCapsW.argtypes = (ctypes.c_size_t, ctypes.c_void_p, ctypes.c_uint)
        self.names: dict[str, str] = {}

    def _id(self, i: int) -> str:
        n = ctypes.c_uint32(0)
        if self.m.waveOutMessage(i, 0x812, ctypes.byref(n), None) or not 2 < n.value < 2000:       # DRV_QUERYFUNCTIONINSTANCEIDSIZE
            return ""
        buf = ctypes.create_unicode_buffer(n.value // 2 + 1)
        return "" if self.m.waveOutMessage(i, 0x811, buf, n.value) else buf.value                  # DRV_QUERYFUNCTIONINSTANCEID

    def _short(self, i: int) -> str:
        class CAPS(ctypes.Structure):
            _fields_ = [("mid", ctypes.c_uint16), ("pid", ctypes.c_uint16), ("ver", ctypes.c_uint32), ("name", ctypes.c_wchar * 32),
                        ("formats", ctypes.c_uint32), ("channels", ctypes.c_uint16), ("r", ctypes.c_uint16), ("support", ctypes.c_uint32)]
        c = CAPS()
        return "" if self.m.waveOutGetDevCapsW(i, ctypes.byref(c), ctypes.sizeof(c)) else c.name

    def _name(self, uid: str, short: str) -> str:
        """'스피커(Realtek(R) Audio)'처럼 윈도우가 보여 주는 온전한 이름."""
        import winreg
        try:
            path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render" + "\\" + uid.rpartition(".")[2] + r"\Properties"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                what = winreg.QueryValueEx(k, "{a45c254e-df1c-4efd-8020-67d146a850e0},2")[0]
                of = winreg.QueryValueEx(k, "{b3f8fa53-0004-438e-9003-51a46e139bfc},6")[0]
        except OSError:
            return short
        return whole(short, str(what), str(of))

    def devices(self) -> list[Device]:
        out = []
        for i in range(self.m.waveOutGetNumDevs()):
            short = self._short(i)
            uid = self._id(i) or short
            if uid:
                if self.names.get(uid, "")[:31] != short:      # 이름은 처음 한 번만 찾음. 바꿔 붙였으면 다시
                    self.names[uid] = self._name(uid, short)
                out.append(Device(uid, self.names[uid], i))
        return out

    def default(self) -> int:
        num, flags = ctypes.c_uint32(0xFFFFFFFF), ctypes.c_uint32(0)
        if self.m.waveOutMessage(0xFFFFFFFF, 0x2015, ctypes.byref(num), ctypes.byref(flags)):       # WAVE_MAPPER, DRVM_MAPPER_PREFERRED_GET
            return -1
        return ctypes.c_int32(num.value).value

    def table(self) -> int:
        return self.m.waveOutGetNumDevs()

    def index(self, sd, dev: Device, table) -> Optional[int]:
        """PortAudio의 목록은 '윈도우가 고르는 장치' 하나 뒤에 0번부터. 열 때는 그 번호로 윈도우에 물으므로, 순서가 바뀌었어도 지금 번호면 맞음."""
        outs = [i for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] > 0 and sd.query_hostapis(d["hostapi"])["name"] == "MME"]
        return outs[dev.num + 1] if dev.num + 1 < len(outs) else None


def whole(short: str, what: str, of: str) -> str:
    """잘린 이름과 맞는 온전한 이름(언어마다 괄호 앞을 띄우기도 함). 안 맞으면 잘린 것 그대로."""
    for full in (f"{what}({of})", f"{what} ({of})", what):
        if full[:31].rstrip() == short.rstrip():
            return full
    return short


# -------------------------------------------------------------------- Mac
class Mac:
    def __init__(self) -> None:
        self.ca = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
        self.cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        u, p = ctypes.c_uint32, ctypes.c_void_p
        self.ca.AudioObjectGetPropertyDataSize.argtypes = (u, p, u, p, p)
        self.ca.AudioObjectGetPropertyData.argtypes = (u, p, u, p, p, p)
        self.cf.CFStringGetCString.argtypes, self.cf.CFStringGetCString.restype = (p, ctypes.c_char_p, ctypes.c_long, u), ctypes.c_bool
        self.cf.CFRelease.argtypes = (p,)

    @staticmethod
    def _at(what: str, scope: str = "glob"):
        return (ctypes.c_uint32 * 3)(int.from_bytes(what.encode(), "big"), int.from_bytes(scope.encode(), "big"), 0)

    def _size(self, obj: int, what: str, scope: str = "glob") -> int:
        n = ctypes.c_uint32(0)
        return 0 if self.ca.AudioObjectGetPropertyDataSize(obj, self._at(what, scope), 0, None, ctypes.byref(n)) else n.value

    def _numbers(self, obj: int, what: str) -> list[int]:
        n = ctypes.c_uint32(self._size(obj, what))
        buf = (ctypes.c_uint32 * (n.value // 4))()
        if not n.value or self.ca.AudioObjectGetPropertyData(obj, self._at(what), 0, None, ctypes.byref(n), buf):
            return []
        return list(buf[:n.value // 4])

    def _text(self, obj: int, what: str) -> str:
        s, n, buf = ctypes.c_void_p(), ctypes.c_uint32(8), ctypes.create_string_buffer(1000)
        if self.ca.AudioObjectGetPropertyData(obj, self._at(what), 0, None, ctypes.byref(n), ctypes.byref(s)) or not s.value:
            return ""
        ok = self.cf.CFStringGetCString(s, buf, 1000, 0x08000100)
        self.cf.CFRelease(s)
        return buf.value.decode("utf-8", "replace") if ok else ""

    def devices(self) -> list[Device]:
        out = []
        for n in self._numbers(1, "dev#"):
            if self._size(n, "stm#", "outp"):
                out.append(Device(self._text(n, "uid ") or str(n), self._text(n, "lnam"), n, bool((self._numbers(n, "hidn") or [0])[0])))
        return out

    def default(self) -> int:
        return (self._numbers(1, "dOut") or [-1])[0] or -1

    def table(self) -> tuple:
        return tuple(d.num for d in self.devices())

    def index(self, sd, dev: Device, table) -> Optional[int]:
        """번호는 꽂을 때마다 새로 생김. PortAudio가 본 때와 목록이 같을 때만 같은 차례의 것."""
        if table != self.table():
            return None
        outs = [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_output_channels"] > 0]
        if len(outs) == len(table) and outs[table.index(dev.num)][1].strip() == dev.name.strip():
            return outs[table.index(dev.num)][0]
        same = [i for i, name in outs if name.strip() == dev.name.strip()]
        return same[0] if len(same) == 1 else None


# -------------------------------------------------------------------- 지금 어디로
try:
    system = Windows() if sys.platform == "win32" else Mac() if sys.platform == "darwin" else None
except Exception as e:
    log.warning("소리 장치를 물어볼 수 없음: %s", type(e).__name__)
    system = None
on_move: Callable[[], None] = lambda: None        # 소리가 다른 장치로 옮겨감(또는 장치가 없어짐)
_chosen = {"id": "", "name": ""}                  # 사람이 고른 장치. 비어 있으면 컴퓨터의 기본 장치
_seen: tuple[float, Optional[str]] = (0.0, None)  # 마지막으로 본 때와 그때의 장치
_open: set = set()                                # 지금 열린 스피커
_table = None                                     # PortAudio가 장치를 본 때의 목록
_fresh = 0.0                                      # 이때까지는 PortAudio를 다시 켜려고 모두 스피커를 비켜 줌


def choose(d: Optional[dict]) -> None:
    global _seen
    d = d if isinstance(d, dict) else {}
    _chosen.update(id=str(d.get("id") or ""), name=str(d.get("name") or ""))
    _seen = (0.0, None)


def _pick(devs: list[Device]) -> Optional[Device]:
    """고른 것이 있으면 그것(다른 구멍에 꽂아 이름표가 바뀌었으면 이름으로), 아니면 기본."""
    if _chosen["id"]:
        for d in devs:
            if d.id == _chosen["id"]:
                return d
        same = [d for d in devs if d.name and d.name == _chosen["name"]]
        if same:
            return same[0]
    num = system.default()
    return next((d for d in devs if d.num == num), None)


def _look() -> Optional[Device]:
    global _seen
    if system is None:
        return None
    try:
        d = _pick(system.devices())
    except Exception as e:
        log.warning("소리 장치를 보지 못함: %s", type(e).__name__)
        d = None
    _seen = (time.monotonic(), d.id if d else None)
    return d


def wanted() -> Optional[str]:
    """지금 소리가 나가야 할 장치의 이름표. 1초 안에 본 것이면 그대로. 모르거나 장치가 없으면 None."""
    at, uid = _seen
    if not at or time.monotonic() - at > LOOK_S:
        d = _look()
        return d.id if d else None
    return uid


def wanted_name() -> str:
    """지금 소리가 나가는 장치의 이름(노래방이 목소리도 같은 곳으로 내려고 씀)."""
    d = _look()
    return d.name if d else ""


def listing() -> Optional[dict]:
    """고르는 화면에 보일 것. 장치를 물어볼 수 없는 컴퓨터면 None."""
    if system is None:
        return None
    devs = system.devices()
    now, num = _pick(devs), system.default()
    chosen = dict(_chosen) if _chosen["id"] else None
    here = chosen is not None and now is not None and now.num != -1 and (now.id == chosen["id"] or now.name == chosen["name"])
    return {"devices": [{"id": d.id, "name": d.name or "이름 없는 장치"} for d in devs if not d.hidden or (now and d.id == now.id)],
            "default": next((d.name for d in devs if d.num == num), ""), "now": now.id if now else "",
            "chosen": (now.id if here else chosen["id"]) if chosen else "", "missing": chosen["name"] if chosen and not here else ""}


# -------------------------------------------------------------------- PortAudio
def _sd():
    global _table
    import sounddevice as sd
    if _table is None and system is not None:
        _table = system.table()
    return sd


def _where(sd, d: Optional[Device]) -> Optional[int]:
    try:
        return system.index(sd, d, _table) if d is not None else None
    except Exception as e:
        log.info("장치의 번호를 찾지 못함: %s", type(e).__name__)
        return None


def _restart(sd) -> None:
    """PortAudio가 장치를 처음부터 다시 보게. 열린 스피커가 없을 때만(있으면 같이 닫혀 버림)."""
    global _table
    sd._terminate()
    sd._initialize()
    _table = system.table()


def pick_rate(want: int, channels: int) -> int:
    """그 장치가 받는 샘플레이트. 화면과 같은 스레드에서도 불리므로 오래 안 기다림."""
    if not SPEAKER.acquire(timeout=0.3):
        return want or 48000
    try:
        sd = _sd()
        at = _where(sd, _look())
        for rate in [r for r in (want, 48000, 44100) if r]:
            try:
                sd.check_output_settings(samplerate=rate, channels=channels, dtype="float32", **({} if at is None else {"device": at}))
                return rate
            except Exception:
                continue
    except Exception:
        pass
    finally:
        SPEAKER.release()
    return want or 48000


class Speaker:
    """열린 스피커 하나. sounddevice의 OutputStream과 같은 모양."""

    def __init__(self, rate: int, block: int, channels: int, force: bool = False, known: bool = False) -> None:
        """known: 음악이 아닌 짧은 알림(chime.py). 음악이 스피커를 비켜 주게 만들 일이면 열지 않고 Busy.
        force: 비켜 주기를 더 못 기다림. 지금 PortAudio가 아는 대로라도 열고 나중에 다시 해 봄."""
        global _fresh
        self.rate, self.again, self.room = rate, 0.0, 0
        self.t, self.last = 0.0, None                  # 샘플레이트를 바꿔 넘길 때: 다음 자리와 앞 조각의 끝
        with SPEAKER:
            if known and time.monotonic() < _fresh:    # 음악이 새 장치를 열려고 모두 비키기를 기다리는 중
                raise Busy
            sd, d = _sd(), _look()
            at = _where(sd, d)
            if d is not None and at is None:           # PortAudio가 켜진 뒤에 생긴 장치
                if not _open:
                    _restart(sd)
                    at = _where(sd, d)
                elif known:
                    raise Busy
                elif force:
                    self.again = time.monotonic() + AGAIN_S
                else:
                    _fresh = time.monotonic() + 1.0
                    raise Busy
            _fresh = 0.0
            self.aim = d.id if d else None             # 여기로 나가려고 엶. 못 열어서 다른 데로 열렸어도 1초마다 또 해 보지는 않게
            ways = [{}] if at is None else [{"device": at}, {}]
            err: Optional[Exception] = None
            for kw in ways:
                for r in dict.fromkeys((rate, 48000, 44100)) if system is not None else (rate,):
                    try:
                        self.s = sd.OutputStream(samplerate=r, channels=channels, dtype="float32", blocksize=block, **kw)
                    except Exception as e:
                        err = err or e
                        continue
                    self.real = r
                    _open.add(self)
                    return
            raise err or OSError("스피커가 없음")

    @property
    def latency(self) -> float:
        return float(getattr(self.s, "latency", 0) or 0)

    def stale(self) -> bool:
        """다른 장치로 옮겨야 하거나, 다른 곡이 새 장치를 열게 비켜 줘야 함."""
        if system is None:
            return False
        now = time.monotonic()
        if now < _fresh or (self.again and now > self.again):
            return True
        want = wanted()
        return want is not None and want != self.aim and not self.again

    def start(self) -> None:
        with SPEAKER:
            self.s.start()
        if isinstance(system, Mac):
            self.room = max(1, int(self.s.write_available) // 2)

    def write(self, a) -> None:
        if self.real != self.rate:
            a = self._convert(a)
        if self.room:                                  # Mac: 빠진 장치에 그냥 넘기면 PortAudio가 끝없이 기다림
            need, since = min(len(a), self.room), time.monotonic()
            while (left := need - self.s.write_available) > 0:
                if time.monotonic() - since > STUCK_S:
                    raise OSError("장치가 소리를 안 받음")
                time.sleep(min(0.02, left / self.real))
        self.s.write(a)

    def _convert(self, a):
        """새 장치가 이 곡의 샘플레이트를 안 받을 때, 이 곡이 끝날 때까지만. 다음 곡부터는 장치에 맞춰 풂."""
        import numpy as np
        b = a if self.last is None else np.concatenate((self.last, a))
        at = np.arange(self.t, len(b) - 1, self.rate / self.real)
        self.last = b[-1:].copy()
        self.t = (at[-1] + self.rate / self.real if len(at) else self.t) - (len(b) - 1)
        i = at.astype(np.int64)
        f = (at - i).astype(np.float32)[:, None]
        return (b[i] * (1 - f) + b[i + 1] * f).astype(np.float32)

    def close(self, how: str = "") -> None:
        """how: stop이면 남은 소리까지 내고, abort면 바로 끊고 닫음."""
        with SPEAKER:
            try:
                if how:
                    getattr(self.s, how)()
            finally:
                try:
                    self.s.close()
                finally:
                    _open.discard(self)
