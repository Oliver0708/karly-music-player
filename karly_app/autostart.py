"""디스코드가 켜지면 Karly를 최소화해서 여는 감시 기능. 처음에는 켜져 있고 설정에서 끔.

앱을 열면 넣고, 사람이 직접 끄면 바로 뺌. 컴퓨터가 꺼지거나 로그아웃하거나 앱이 멈춰 죽거나 새 버전으로 바꾸는 중이면 그대로 둠.
디스코드가 켜져 있는지만 봄: 이 컴퓨터에 떠 있는 프로그램 이름만 확인하고, 디스코드의 다른 것은 안 봄. 관리자 권한은 필요 없음.

Mac      ~/Library/LaunchAgents/com.karly.player.discord.plist 와 그것이 돌리는 작은 셸 스크립트(설정 폴더의 'Maru', 이름은 name.json).
         앱 파일을 붙잡지 않아서 앱을 옮기거나 바꿀 때 걸리지 않음. 앱이 5분 넘게 없으면 이 둘만 스스로 지움(설정과 데이터는 그대로)
         앱을 직접 끄면 멈추기만 하고 두 파일은 둠: 지웠다가 다시 넣으면 Mac이 새 항목으로 보고 앱을 켤 때마다 '백그라운드 항목'을 또 알림.
         쉬는 동안 Mac을 켜면 스크립트가 한 번 돌고 바로 끝남(앱이 없어졌으면 둘 다 지우고)
윈도우   HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run 의 'Karly Music Player' 한 줄. 이 앱을 --watch-discord 로 돌림(창 없음)

이 파일은 감시하는 동안 메모리에 떠 있으므로 맨 위에서는 가벼운 것만 불러옴(launch.py).
"""
from __future__ import annotations

import os
import sys
import threading
import time
from typing import Optional

from . import FILE_NAME

MAC, WIN = sys.platform == "darwin", sys.platform == "win32"
FLAG, QUIET = "--watch-discord", "--with-discord"        # 감시하기 / 디스코드 때문에 켜진 앱(최소화)
EVERY_S = 5             # 디스코드가 켜졌는지 보는 간격
GONE_N = 3              # 이만큼 잇달아 안 보여야 꺼진 것(디스코드가 스스로 업데이트하며 껐다 켜는 것을 새로 켠 것으로 세지 않게)
LOST_N = 60             # Mac: 이만큼 잇달아 앱이 없으면(5분) 감시 기능만 스스로 지움. 새 버전으로 바꾸는 동안 잠깐 없는 것은 견딤

LABEL = "com.karly.player.discord"
DISCORDS = {"discord.exe", "discordptb.exe", "discordcanary.exe"}
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"     # 작업 관리자의 '시작 앱'에서 끄고 켠 것
MUTEX, SHOW, STOP = "Local\\KarlyMusicPlayer", "Local\\KarlyMusicPlayerShow", "Local\\KarlyMusicPlayerWatchStop"


# -------------------------------------------------------------------- 넣고 빼기 (앱이 부름)
def place() -> tuple[Optional[str], str]:
    """(감시 기능이 열 앱의 자리, 못 넣거나 못 돌리는 까닭). 소스로 켠 앱이면 (None, "")."""
    from . import swap
    root = swap.app_root()
    if root is None or not (MAC or WIN) or os.getenv("KARLY_HOME"):
        return None, ""
    if MAC and "/AppTranslocation/" in str(root):
        return None, "앱을 응용 프로그램 폴더로 옮기고 다시 켜면 쓸 수 있어요."
    if MAC and _mac_off():
        return str(root), "Mac의 시스템 설정에서 꺼져 있어요. 일반 → 로그인 항목에서 켤 수 있어요."
    if WIN:
        import tempfile
        from pathlib import Path
        if swap._inside(root, Path(tempfile.gettempdir())):
            return None, "압축을 풀고 설치한 뒤에 다시 켜면 쓸 수 있어요."
    return str(root), ""


_turn = threading.Lock()                          # 넣기와 빼기가 겹치지 않게
_over = False                                     # 앱이 끝나는 중: 늦게 온 넣기가 다시 넣지 않게


def put() -> bool:
    """감시 기능을 넣고 돌림. 이미 제대로 있으면 아무것도 안 바꿈."""
    root, why = place()
    with _turn:
        if root is None or _over:
            return False
        return _mac_put(root, not why) if MAC else _win_put(root)


def remove(last: bool = False, everything: bool = False) -> None:
    """감시 기능을 멈추고 뺌. last는 앱이 끝날 때(Mac은 파일을 두고 쉬게만 함), everything은 앱을 지울 때(윈도우 작업 관리자가 적어 둔 것까지 지움)."""
    global _over
    with _turn:
        _over = _over or last
        if os.getenv("KARLY_HOME"):               # 시험용으로 따로 켠 앱은 진짜 것을 건드리지 않음
            return
        if MAC:
            if everything or not last or not _mac_rest():
                _mac_remove()
        elif WIN:
            _win_remove(everything)


def keep() -> None:
    """감시 기능은 그대로 두고 앱만 끝남(컴퓨터 끄기, 새 버전으로 바꾸기)."""
    global _over
    _over = True


def pause() -> None:
    """윈도우: 앱 폴더의 파일을 놓게 돌던 것만 멈춤(새 버전으로 바꾸기 직전). 다시 켜진 앱이 put()으로 되살림."""
    if WIN:
        _win_stop()


def marks() -> list[str]:
    """이 컴퓨터에 남아 있는 것(지우기 목록에 보여 줌)."""
    if os.getenv("KARLY_HOME"):
        return []
    if MAC:
        return [p for p in (_plist(), _script(), *_olds()) if os.path.exists(p)]
    if WIN and _run_value() is not None:
        return ["윈도우를 켤 때 도는 'Karly Music Player' (디스코드 감시)"]
    return []


# -------------------------------------------------------------------- Mac
def _plist() -> str:
    return os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")


def _script() -> str:
    from . import names, paths
    return str(paths.data_dir() / names.LATIN)     # Mac이 '백그라운드 항목'을 알릴 때와 로그인 항목에 이 파일 이름이 보임. 이름이 바뀌면 한 번 더 알리지만, 사람이 꺼 둔 것은 LABEL이 같으면 꺼진 채로 있음


def _olds() -> list[str]:
    """옛 이름으로 넣었던 스크립트의 자리."""
    from . import names, paths
    return [str(paths.data_dir() / n) for n in dict.fromkeys((FILE_NAME, *names.BEFORE)) if n != names.LATIN]


SCRIPT = r"""#!/bin/sh
# @SHOWN@: 디스코드가 켜지면 앱을 최소화해서 열어요.
# 앱의 설정에서 끄면 이 파일도 지워져요. 앱을 직접 끄면 다시 열 때까지 쉬어요(rest=1).
rest=@REST@
app=@APP@
plist=@PLIST@
uid=$(id -u)
bin="$app/Contents/MacOS/@NAME@"
discord() { pgrep -U "$uid" -x 'Discord( PTB| Canary)?' >/dev/null 2>&1; }
karly() { pgrep -U "$uid" -f '/Contents/MacOS/@NAME@' >/dev/null 2>&1; }
clear() { rm -f "$plist" "$0"; launchctl bootout "gui/$uid/@LABEL@"; exit 0; }
if [ "$rest" = 1 ]; then
  [ -x "$bin" ] || clear
  exit 0
fi
seen=0 gone=0 lost=0
while [ -e "$plist" ]; do
  if [ -x "$bin" ]; then
    lost=0
  else
    lost=$((lost + 1))
    if [ "$lost" -ge @LOST@ ]; then clear; fi
  fi
  if discord; then
    gone=0
    if [ "$seen" = 0 ] && [ -x "$bin" ]; then
      seen=1
      karly || open -g "$app" --args @QUIET@
    fi
  elif [ "$seen" = 1 ]; then
    gone=$((gone + 1))
    if [ "$gone" -ge @GONE@ ]; then seen=0; fi
  fi
  sleep @EVERY@
done
"""


def script_text(root: str, rest: bool = False) -> str:
    import shlex
    from .names import NAME
    text = SCRIPT
    for k, v in {"SHOWN": NAME, "REST": int(rest), "NAME": FILE_NAME, "LABEL": LABEL, "QUIET": QUIET, "LOST": LOST_N, "GONE": GONE_N, "EVERY": EVERY_S,
                 "PLIST": shlex.quote(_plist()), "APP": shlex.quote(root)}.items():
        text = text.replace(f"@{k}@", str(v))
    return text


def plist_bytes() -> bytes:
    import plistlib
    return plistlib.dumps({"Label": LABEL, "ProgramArguments": [_script()], "RunAtLoad": True, "ProcessType": "Background",
                           "LimitLoadToSessionType": "Aqua", "EnvironmentVariables": {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin"}})


def _launchctl(*a: str) -> int:
    import subprocess
    try:
        return subprocess.run(["/bin/launchctl", *a], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15).returncode
    except (OSError, subprocess.SubprocessError):
        return -1


def _same(p: str, data: bytes) -> bool:
    try:
        with open(p, "rb") as f:
            return f.read() == data
    except OSError:
        return False


def _save(p: str, data: bytes, mode: int) -> None:
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.chmod(tmp, mode)
    os.replace(tmp, p)


def _mac_off() -> bool:
    """사람이 Mac의 로그인 항목에서 꺼 두었는지(macOS 13부터, 관리자 권한 없이 물을 수 있음). 알 수 없으면 아닌 것으로."""
    if not os.path.exists(_plist()):
        return False
    try:
        import Foundation
        import objc
        objc.loadBundle("ServiceManagement", {}, bundle_path="/System/Library/Frameworks/ServiceManagement.framework")
        return objc.lookUpClass("SMAppService").statusForLegacyURL_(Foundation.NSURL.fileURLWithPath_(_plist())) == 2      # requiresApproval
    except Exception:
        return False


def _drop(files: list[str]) -> None:
    for p in files:
        try:
            os.unlink(p)
        except OSError:
            pass


def _mac_put(root: str, run: bool = True) -> bool:
    """run이 False면(사람이 Mac에서 꺼 둠) 파일만 지금 것으로 맞추고 돌리지 않음."""
    me = f"gui/{os.getuid()}"
    files = [(_script(), script_text(root).encode(), 0o755), (_plist(), plist_bytes(), 0o644)]
    if run and all(_same(p, d) for p, d, _ in files) and _launchctl("print", f"{me}/{LABEL}") == 0:
        _drop(_olds())
        return _launchctl("kickstart", f"{me}/{LABEL}") == 0          # 멈춰 있으면 돌리고, 돌고 있으면 그대로
    _launchctl("bootout", f"{me}/{LABEL}")
    for p, d, mode in files:
        if not _same(p, d) or not os.access(p, os.X_OK if mode & 0o100 else os.R_OK):       # 같으면 다시 안 씀: Mac이 새 항목으로 또 알리지 않게
            _save(p, d, mode)
    _drop(_olds())
    if not run:
        return False
    for n in range(5):                            # 방금 멈춘 것이 정리되는 동안은 다시 넣기가 거절될 때가 있음
        if _launchctl("bootstrap", me, _plist()) == 0:
            return True
        time.sleep(0.3)
    return _launchctl("print", f"{me}/{LABEL}") == 0


def _mac_rest() -> bool:
    """멈추고 쉬게 함. 제대로 넣은 것이 없으면(앱이 소스거나 옛 이름의 것) False."""
    root, _ = place()
    if root is None or not _same(_plist(), plist_bytes()):
        return False
    _launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")
    try:
        _save(_script(), script_text(root, rest=True).encode(), 0o755)
    except OSError:
        return False                              # 못 적으면 다음에 Mac을 켤 때 감시가 다시 돌므로 다 지움
    _drop(_olds())
    return True


def _mac_remove() -> None:
    there = marks()
    _drop(there)
    if there:
        _launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")


# -------------------------------------------------------------------- 윈도우
def _k32():
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    for name in ("CreateEventW", "OpenEventW", "CreateMutexW", "OpenMutexW", "CreateToolhelp32Snapshot", "GetCurrentProcess"):
        getattr(k, name).restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    for name in ("CloseHandle", "SetEvent", "ReleaseMutex"):
        getattr(k, name).argtypes = [ctypes.c_void_p]
    return k


def _exists(kind: str, name: str) -> bool:
    k = _k32()
    h = getattr(k, f"Open{kind}W")(0x00100000, False, name)          # SYNCHRONIZE
    if h:
        k.CloseHandle(h)
        return True
    import ctypes
    return ctypes.get_last_error() == 5           # 권한이 없을 뿐 있기는 함


def _run_value() -> Optional[str]:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            return str(winreg.QueryValueEx(key, FILE_NAME)[0])
    except OSError:
        return None


def _command(exe: str) -> str:
    return f'"{exe}" {FLAG}'


def _mine(exe: str) -> bool:
    return (_run_value() or "").lower() == _command(exe).lower()


def _spawn(exe: str, arg: str) -> None:
    import subprocess
    from .swap import _quiet, child_env
    subprocess.Popen([exe, arg], cwd=os.environ.get("SystemRoot") or None, env=child_env(), **_quiet())


def _win_put(root: str) -> bool:
    import winreg
    exe = f"{root}\\{FILE_NAME}.exe"
    if not _mine(exe):
        _win_stop()                               # 앱을 옮겼거나 옛 자리의 것이 남아 있음
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            winreg.SetValueEx(key, FILE_NAME, 0, winreg.REG_SZ, _command(exe))
    if not _exists("Event", STOP):
        _spawn(exe, FLAG)
    return True


def _win_stop(seconds: float = 5) -> bool:
    k = _k32()
    end = time.monotonic() + seconds
    while True:
        h = k.OpenEventW(0x0002, False, STOP)     # EVENT_MODIFY_STATE
        if not h:
            return True
        k.SetEvent(h)
        k.CloseHandle(h)
        if time.monotonic() > end:
            return False
        time.sleep(0.05)


def _win_remove(everything: bool) -> None:
    import winreg
    for where in (RUN, APPROVED) if everything else (RUN,):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, where, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, FILE_NAME)
        except OSError:
            pass
    _win_stop()


def discord_on() -> bool:
    """윈도우: 내가 로그인한 화면에 디스코드(정식, PTB, Canary)가 떠 있는지. 프로그램 이름만 봄."""
    import ctypes
    from ctypes import wintypes as w

    class Entry(ctypes.Structure):
        _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t), ("module", w.DWORD), ("threads", w.DWORD),
                    ("parent", w.DWORD), ("priority", w.LONG), ("flags", w.DWORD), ("exe", w.WCHAR * 260)]
    k = _k32()
    snap = k.CreateToolhelp32Snapshot(2, 0)       # TH32CS_SNAPPROCESS
    if not snap or snap == ctypes.c_void_p(-1).value:
        return False
    snap, mine, other = ctypes.c_void_p(snap), w.DWORD(), w.DWORD()
    k.ProcessIdToSessionId(os.getpid(), ctypes.byref(mine))
    e = Entry(size=ctypes.sizeof(Entry))
    try:
        more = k.Process32FirstW(snap, ctypes.byref(e))
        while more:
            if e.exe.lower() in DISCORDS and k.ProcessIdToSessionId(e.pid, ctypes.byref(other)) and other.value == mine.value:
                return True
            more = k.Process32NextW(snap, ctypes.byref(e))
        return False
    finally:
        k.CloseHandle(snap)


class Eye:
    """디스코드가 새로 켜진 순간만 골라냄. Mac 스크립트의 seen, gone과 같은 규칙."""

    def __init__(self) -> None:
        self.seen, self.gone = False, 0

    def look(self, on: bool) -> bool:
        if on:
            new, self.seen, self.gone = not self.seen, True, 0
            return new
        if self.seen:
            self.gone += 1
            if self.gone >= GONE_N:
                self.seen = False
        return False


def watch() -> int:
    """--watch-discord: 윈도우에서 감시하는 쪽. 컴퓨터를 켤 때 Run이 켜거나 앱이 켬. 하나만 돎."""
    import ctypes
    k, eye, exe = _k32(), Eye(), sys.executable
    ctypes.set_last_error(0)
    stop = k.CreateEventW(None, True, False, STOP)
    if not stop or ctypes.get_last_error() == 183:                   # 이미 도는 것이 있음
        return 0
    tidy = True
    while True:
        if eye.look(discord_on()):
            if not _mine(exe):                                       # 다른 데서 지웠거나 앱을 옮김
                return 0
            if not _exists("Mutex", MUTEX):                          # Karly가 이미 켜져 있으면 그대로
                _spawn(exe, QUIET)
                tidy = True
        if tidy:                                                     # 켤 때만 쓴 메모리를 돌려줌
            k.K32EmptyWorkingSet(ctypes.c_void_p(k.GetCurrentProcess()))
            tidy = False
        if k.WaitForSingleObject(stop, EVERY_S * 1000) != 0x102:     # 멈추라는 신호가 오면 바로 끝냄
            return 0
