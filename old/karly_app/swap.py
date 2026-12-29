"""앱을 새 버전으로 바꾸기. 받기와 확인은 updater.py, 여기는 파일을 푸는 것부터 새 앱이 켜진 것을 보는 데까지.

1. 받은 zip을 캐시 폴더에 풀고, 그 새 앱을 한 번 돌려 봄(--ready-check). 버전이 다르거나 안 돌면 여기서 멈춤
2. 새 앱을 쓰던 앱 바로 옆에 '….karly-new'로 놓음. 여기까지는 쓰던 앱을 전혀 안 건드림
3. 1에서 풀어 둔 새 앱을 도우미(--swap)로 켜 두고 앱이 닫힘. 도우미는 앱이 꺼지면 이름만 바꿈: 쓰던 앱 → '….karly-old', 새 앱 → 원래 이름
4. 새 앱을 켜고, 창이 떴다는 말(stage.json)을 기다림. 안 뜨면 옛 앱을 제자리에 돌려놓고 다시 켬
5. 새 앱이 떴으면 옛 앱과 캐시의 파일을 지움. 못 지운 것은 앱이 켜질 때마다 다시 지워 보고, 지우기 스크립트도 지움

알아서 받아 둔 새 버전(plan.json에 key가 있음)은 2까지 해 두고 기다리다가, 사람이 앱을 끌 때 바꿈(quiet). 이때 도우미는 바꾸기 전에
아직 그 릴리스가 맞는지 한 번 더 묻고, 새 앱을 숨은 채로(--settle) 켜 봐서 창이 뜨는 것만 보고 끔. 다음에 켜는 앱이 새 버전임.
그 사이 사람이 앱을 켜면(wanted.json) 다 된 뒤에 열어 줌. 도중에 안 되면 옛 앱이 그대로이고, 계획은 다음에 끌 때 다시 씀.

설정, 로그인, 플레이리스트는 앱 폴더 밖에 있어서 그대로 남음.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import plistlib
import posixpath
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path, PurePosixPath
from typing import Optional

from . import APP_VERSION, FILE_NAME, paths
from .names import fit

MAC, WIN = sys.platform == "darwin", sys.platform == "win32"
BUNDLE_ID = "com.karly.player"
NEW, OLD = ".karly-new", ".karly-old"
SETUP = ".karly-setup"                 # 윈도우의 설치 파일이 새 앱을 푸는 곳(packaging/setup/Work.cs)
# 윈도우 설치 폴더에 있어도 되는 것. 다른 파일이 섞여 있으면(받은 폴더에 바로 푼 경우 등) 폴더를 통째로 바꾸지 않음
OURS = {f"{FILE_NAME}.exe", FILE_NAME, "_internal", "Install.cmd", "Uninstall.cmd", "install_windows.ps1", "uninstall_windows.ps1",
        "THIRD_PARTY.md", "desktop.ini", "Thumbs.db"}
CHECK_S = 180           # 새 앱을 돌려 보는 데 기다리는 시간(처음에는 백신이나 Mac이 검사하느라 느림)
QUIT_S = 60             # 앱이 닫히기를 기다리는 시간
LOCK_S = 45             # 윈도우에서 파일이 놓일 때까지 이름 바꾸기를 다시 해 보는 시간
QUIET_LOCK_S = 10       # 사람이 끈 뒤에 바꿀 때는 짧게 해 보고, 안 되면 다음에 끌 때 다시
SETTLE = "--settle"     # 새 앱을 숨은 채로 켜서 창이 뜨는지만 보고 끔
START_S = 120           # 새 앱이 다음 단계로 넘어가기를 기다리는 시간. 키체인 허락을 묻는 동안은 세지 않음


class Problem(Exception):
    """바꾸지 못하는 까닭(화면에 보여 줄 말)."""


class NoRoom(Problem):
    """저장 공간이 모자람."""


class Cancel(threading.Event):
    pass


def home() -> Path:
    """바꾸는 동안만 쓰는 폴더. 캐시 안이라 '모두 지우고 닫기'와 지우기 스크립트가 같이 지움."""
    return paths.cache_dir() / "update"


# -------------------------------------------------------------------- 앱의 자리
def app_root(exe: Optional[str] = None) -> Optional[Path]:
    """이 앱의 자리: Mac은 .app, 윈도우는 설치 폴더. 소스로 켰으면 None."""
    if exe is None:
        if not getattr(sys, "frozen", False):
            return None
        exe = sys.executable
    p = Path(exe)
    if MAC:
        return p.parents[2] if len(p.parents) > 2 and p.parents[2].suffix == ".app" else None
    return p.parent


def exe_of(root: Path) -> Path:
    return root / "Contents" / "MacOS" / FILE_NAME if MAC else root / (f"{FILE_NAME}.exe" if WIN else FILE_NAME)


def beside(root: Path, mark: str) -> Path:
    return root.with_name(root.stem + mark + root.suffix) if MAC else root.with_name(root.name + mark)


def blocked() -> str:
    """이 자리에서는 스스로 바꿀 수 없는 까닭. 바꿀 수 있으면 빈 글."""
    root = app_root()
    if root is None:
        return "소스로 켠 앱은 스스로 바꾸지 못해요. 받는 곳에서 직접 받아 주세요."
    if MAC and "/AppTranslocation/" in str(root):
        return "앱을 응용 프로그램 폴더로 옮기고 다시 켠 뒤에 해 주세요."
    if not MAC:
        if WIN and _inside(root, Path(tempfile.gettempdir())):
            return "압축 파일 안에서 켠 앱이에요. 압축을 풀고 설치한 뒤에 해 주세요."
        try:
            if any(n not in OURS for n in os.listdir(root)):
                return fit("{앱} 폴더에 다른 파일이 같이 있어요. 그 파일이 지워지지 않게 멈췄어요. 받는 곳에서 직접 받아 주세요.")
        except OSError:
            return fit("{앱} 폴더를 읽지 못했어요. 받는 곳에서 직접 받아 주세요.")
    try:
        os.rmdir(tempfile.mkdtemp(prefix=".karly", dir=root.parent))
        ok = os.access(root, os.W_OK)
    except OSError:
        ok = False
    return "" if ok else "이 자리의 앱을 바꿀 권한이 없어요. 받는 곳에서 직접 받아 주세요."


def _inside(p: Path, folder: Path) -> bool:
    try:
        return p.resolve().is_relative_to(folder.resolve())
    except OSError:
        return False


def need_space(zip_size: int, app_size: int) -> None:
    """zip 하나, 캐시에 푼 앱 하나, 옆에 놓을 앱 하나가 들어갈 자리."""
    home().mkdir(parents=True, exist_ok=True)
    root = app_root()
    free = shutil.disk_usage(home()).free
    need = zip_size + app_size
    if root:
        there = shutil.disk_usage(root.parent).free
        if os.stat(home()).st_dev == os.stat(root.parent).st_dev:
            need += app_size
        elif there < app_size + 50_000_000:
            free, need = there, app_size
    need += 50_000_000
    if free < need:
        raise NoRoom(f"저장 공간이 모자라요. {(need - free) // 1_000_000 + 1}MB를 더 비우고 다시 해 주세요.")


# -------------------------------------------------------------------- 풀고 돌려 보기
def unpack(zip_: Path, to: Path) -> None:
    """zip 풀기. 밖을 가리키는 이름이나 링크가 있으면 풀지 않음. Mac은 서명이 깨지지 않게 ditto로 풂."""
    try:
        z = zipfile.ZipFile(zip_)
    except (OSError, zipfile.BadZipFile):
        raise Problem("받은 파일을 열지 못했어요. 다시 해 주세요.") from None
    with z:
        items = []
        for i in z.infolist():
            name = i.filename.replace("\\", "/")          # 윈도우의 압축 도구는 \로 적을 때가 있음
            parts = PurePosixPath(name).parts
            if not parts or name.startswith("/") or ".." in parts or ":" in parts[0]:
                raise Problem("받은 파일의 모양이 이상해서 멈췄어요.")
            mode = i.external_attr >> 16
            if stat.S_ISLNK(mode):
                aim = z.read(i).decode("utf-8", "replace").replace("\\", "/")
                there = posixpath.normpath(posixpath.join(posixpath.dirname("/".join(parts)), aim))     # os.path는 윈도우에서 \로 바꿔 아래 비교가 빗나감
                if aim.startswith("/") or ":" in aim.split("/")[0] or there == ".." or there.startswith("../"):
                    raise Problem("받은 파일의 모양이 이상해서 멈췄어요.")
            items.append((i, to.joinpath(*parts), name.endswith("/"), mode))
        total = sum(i.file_size for i, *_ in items)
        need_space(0, total)
        to.mkdir(parents=True, exist_ok=True)
        if MAC:
            r = subprocess.run(["/usr/bin/ditto", "-x", "-k", str(zip_), str(to)], capture_output=True, timeout=600)
            if r.returncode:
                raise Problem("받은 파일의 압축을 풀지 못했어요.")
            return
        links = []
        for i, p, is_dir, mode in items:
            if is_dir:
                p.mkdir(parents=True, exist_ok=True)
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            if stat.S_ISLNK(mode):
                links.append((z.read(i).decode("utf-8"), p))
                continue
            with z.open(i) as src, open(p, "wb") as out:
                shutil.copyfileobj(src, out, 1024 * 1024)
            if mode & 0o777 and not WIN:
                os.chmod(p, mode & 0o777)
        for aim, p in links:
            os.symlink(aim, p)


def find_app(folder: Path) -> Path:
    """푼 폴더에서 Karly 앱 하나를 찾음."""
    spots = [folder, *(d for d in sorted(folder.iterdir()) if d.is_dir() and not d.is_symlink())]
    roots = [s / f"{FILE_NAME}.app" for s in spots] if MAC else spots
    apps = [r for r in roots if exe_of(r).is_file() and not r.is_symlink()]
    if len(apps) != 1:
        raise Problem(fit("받은 파일에 {앱} 앱이 없어서 멈췄어요."))
    if MAC:
        try:
            info = plistlib.loads((apps[0] / "Contents" / "Info.plist").read_bytes())
        except (OSError, ValueError, plistlib.InvalidFileException):
            info = {}
        if info.get("CFBundleIdentifier") != BUNDLE_ID:
            raise Problem(fit("받은 파일이 {앱} 앱이 아니어서 멈췄어요."))
    return apps[0]


def check_seal(app: Path) -> None:
    """Mac: 앱의 서명이 온전한지(파일이 빠지거나 바뀌지 않았는지), 인터넷에서 받은 표시로 막히지 않을지."""
    if not MAC:
        return
    r = subprocess.run(["/usr/bin/codesign", "--verify", "--deep", str(app)], capture_output=True, text=True, timeout=180)
    if r.returncode:
        log(f"codesign: {r.stderr.strip()[-500:]}")
        raise Problem("새 앱의 파일이 온전하지 않아서 멈췄어요.")
    if subprocess.run(["/usr/bin/xattr", "-p", "com.apple.quarantine", str(app)], capture_output=True, timeout=20).returncode == 0:
        raise Problem("Mac이 새 앱을 바로 열지 못하게 표시해 뒀어요. 받는 곳에서 직접 받아 주세요.")


def child_env() -> dict:
    """다른 Karly 앱을 켤 때의 환경. 지금 앱의 것(인증서 자리, 묶기 도구의 값)이 새 앱으로 넘어가지 않게."""
    env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    if str(env.get("SSL_CERT_FILE", "")).startswith(str(getattr(sys, "_MEIPASS", "\0"))):
        del env["SSL_CERT_FILE"]
    return env


def _quiet() -> dict:
    kw: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if WIN:
        kw["creationflags"] = 0x08000000 | 0x00000200            # 검은 창 없이, 이 앱과 따로
    else:
        kw["start_new_session"] = True
    return kw


def try_out(app: Path, version: str, stop: Cancel) -> None:
    """새 앱을 창 없이 한 번 돌려 봄: 이 컴퓨터에서 켜지는지, 부품이 다 있는지, 버전이 맞는지."""
    out = home() / "ready.json"
    out.unlink(missing_ok=True)
    try:
        p = subprocess.Popen([str(exe_of(app)), "--ready-check", str(out)], cwd=str(home()), env=child_env(), **_quiet())
    except OSError as e:
        log(f"새 앱을 켜지 못함: {e}")
        raise Problem("이 컴퓨터가 새 앱을 막았어요. 받는 곳에서 직접 받아 주세요.") from None
    end = time.monotonic() + CHECK_S
    while p.poll() is None:
        if stop.is_set() or time.monotonic() > end:
            p.kill()
            p.wait()
            raise Problem("새 앱이 제때 답하지 않아서 멈췄어요.")
        time.sleep(0.1)
    try:
        got = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        got = {}
    log(f"돌려 본 결과: 끝난 값 {p.returncode}, {json.dumps(got, ensure_ascii=False)[:1500]}")
    if p.returncode or not got.get("ok") or got.get("app") != BUNDLE_ID:
        raise Problem("새 앱이 이 컴퓨터에서 제대로 돌지 않아서 바꾸지 않았어요.")
    if got.get("version") != version:
        raise Problem("받은 앱의 버전이 릴리스와 달라서 바꾸지 않았어요.")


def _copy(a: Path, b: Path) -> None:
    if MAC:
        r = subprocess.run(["/usr/bin/ditto", str(a), str(b)], capture_output=True, text=True, timeout=600)
        if r.returncode:
            raise OSError(r.stderr.strip()[-300:])
    else:
        shutil.copytree(a, b, symlinks=True)


def prepare(zip_: Path, version: str, stop: Cancel, start_args: Optional[list] = None, key: Optional[dict] = None) -> Path:
    """zip(또는 이미 푼 폴더)을 확인해서 쓰던 앱 옆에 놓음. 바꿀 차례를 적은 plan.json의 자리를 돌려줌. 작업 스레드에서 부름."""
    root = app_root()
    why = blocked()
    if why or root is None:
        raise Problem(why)
    new, old = beside(root, NEW), beside(root, OLD)
    try:
        sweep_beside(3)
        if not _drop(home() / "run", 3) or new.exists() or old.exists():
            raise Problem(f"앱 옆에 있는 '{(old if old.exists() else new).name}'을 치우지 못했어요. 휴지통에 넣고 다시 해 주세요.")
        if zip_.is_dir():                                    # 바뀐 부분만 받아서 이미 만들어 둔 것(parts.py)
            for n in ("parts.bin", "parts.json"):
                (home() / n).unlink(missing_ok=True)
            if not _rename(zip_, home() / "run", 10):        # 백신이 막 만든 파일을 보느라 잠깐 붙잡을 때가 있음
                raise OSError("만들어 둔 앱을 옮기지 못함")
        else:
            unpack(zip_, home() / "run")
        if zip_.parent == home():
            zip_.unlink(missing_ok=True)
        app = find_app(home() / "run")
        check_seal(app)
        try_out(app, version, stop)
        _write(home() / "placed.json", {"paths": [str(new), str(old)]})       # 복사하다 끊겨도 다음에 켤 때 알아보고 지우게
        _copy(app, new)
        check_seal(new)
        if stop.is_set():
            raise Problem("멈췄어요.")
    except (OSError, subprocess.SubprocessError) as e:
        log(f"준비 실패: {type(e).__name__} {e}")
        raise Problem("새 앱을 준비하지 못했어요. 저장 공간과 권한을 확인해 주세요.") from None
    plan = home() / "plan.json"
    _write(plan, {"pid": os.getpid(), "root": str(root), "new": str(new), "old": str(old), "helper": str(exe_of(app)),
                  "from": APP_VERSION, "to": version, "args": list(start_args or []), "key": key})
    return plan


def waiting() -> Optional[dict]:
    """받아서 옆에 놓아 두고 아직 안 바꾼 새 앱이 있으면 그 계획(앱을 껐다 켜도 이어서 기다림)."""
    d, root, pid = _read("plan.json"), app_root(), _read("helper.json").get("pid")
    if not d.get("key") or root is None or str(root) != d.get("root") or d.get("from") != APP_VERSION or _read("result.json") or (pid and alive(pid)):
        return None
    ok = exe_of(Path(d["new"])).is_file() and Path(d["helper"]).is_file() and not Path(d["old"]).exists()
    return d if ok else None


def hand_over(plan: Path, quiet: bool = False) -> None:
    """도우미를 켬. 이 뒤에 앱이 닫히면 도우미가 바꿈. quiet: 사람이 앱을 끄는 것이라 바꾼 뒤 다시 열지 않음."""
    try:
        d = json.loads(plan.read_text(encoding="utf-8"))
        for n in ("stage.json", "result.json", "opened.json", "helper.json", "wanted.json"):
            (home() / n).unlink(missing_ok=True)
        _write(plan, {**d, "pid": os.getpid(), "quiet": quiet})      # 계획은 앞서 켰던 앱이 만든 것일 수 있음
        from . import autostart
        autostart.pause()                                    # 윈도우: 디스코드 감시가 앱 폴더를 붙잡고 있으면 이름을 못 바꿈
        subprocess.Popen([d["helper"], "--swap", str(plan)], cwd=str(home()), env=child_env(), **_quiet())
    except (OSError, ValueError) as e:
        log(f"도우미를 켜지 못함: {e}")
        raise Problem("앱을 바꾸는 도우미를 켜지 못했어요. 쓰던 앱은 그대로예요.") from None


# -------------------------------------------------------------------- 도우미 (새 앱 파일로 따로 돎)
def run(plan_file: str) -> int:
    """--swap: 앱이 꺼지기를 기다려 바꾸고, 새 앱이 뜨는지 보고, 안 뜨면 되돌림."""
    d = json.loads(Path(plan_file).read_text(encoding="utf-8"))
    root, new, old = Path(d["root"]), Path(d["new"]), Path(d["old"])
    _write(home() / "helper.json", {"pid": os.getpid()})
    log(f"{d['from']} → {d['to']}: 앱이 꺼지기를 기다림")
    quiet = bool(d.get("quiet"))
    if not _gone(d["pid"], QUIT_S):
        return _put_off(root, "앱이 안 닫힘") if quiet else _result(d, False, "앱이 닫히지 않아서 바꾸지 못했어요. 쓰던 앱은 그대로예요.")
    if quiet and d.get("key"):                                # key가 없는 것은 배포 전 검사뿐
        from . import updater
        good = updater.still(d["key"])
        if good is not True:
            if good is False:                                 # 릴리스가 바뀌었거나 거둬들임: 이 파일은 버리고, 다음에 켤 때 새로 받음
                _write(home() / "result.json", {"skip": True})
            return _put_off(root, "릴리스의 파일이 바뀌어서 버림" if good is False else "릴리스를 확인하지 못함")
    if not _rename(root, old, QUIET_LOCK_S if quiet else LOCK_S):
        if quiet:
            return _put_off(root, "앱 파일을 다른 프로그램이 쓰고 있음")
        _result(d, False, "앱 파일을 다른 프로그램이 쓰고 있거나 컴퓨터가 막아서 바꾸지 못했어요. 쓰던 앱은 그대로예요.")
        _open(root, [])
        return 1
    if not _rename(new, root, 10):
        back = _rename(old, root, LOCK_S)
        _result(d, False, "새 앱을 제자리에 놓지 못해서 쓰던 앱을 돌려놓았어요.")
        if back:
            _open_again(root, quiet)
        return 1
    settle = quiet and not _read("wanted.json")
    log("새 앱을 숨은 채로 켜 봄" if settle else "새 앱을 켬")
    _write(home() / "opened.json", {"at": time.time()})
    p = _open(root, [SETTLE] if settle else _wanted() if quiet else d.get("args") or [])
    if _started(p):
        _result(d, True, "")
        if settle:
            _open_again(root, True)
        _drop(old, 30)
        log("옛 앱을 지움" if not old.exists() else "옛 앱이 아직 남음(앱이 다시 지움)")
        return 0
    log("새 앱이 뜨지 않아서 되돌림")
    _stop_new(p)
    if not (_rename(root, new, LOCK_S) and _rename(old, root, LOCK_S)):
        log(f"되돌리지 못함: {root} {old}")
        if not root.exists():
            _rename(new, root, 5)
        return _result(d, False, "새 앱이 켜지지 않았고 옛 앱도 돌려놓지 못했어요. 받는 곳에서 직접 받아 주세요.")
    _result(d, False, f"새 버전 {d['to']}이 켜지지 않아서 쓰던 버전으로 되돌렸어요.")
    _open_again(root, quiet)
    _drop(new, 30)
    return 1


def _wanted() -> list:
    return [str(x) for x in _read("wanted.json").get("args") or []]


def _open_again(root: Path, quiet: bool) -> None:
    """앱을 다시 엶. 사람이 끈 앱(quiet)이면 그 사이에 켜려고 했을 때만."""
    if not quiet or _read("wanted.json"):
        _open(root, _wanted() if quiet else [])


def _put_off(root: Path, why: str) -> int:
    """이번에는 안 바꿈. 쓰던 앱은 그대로."""
    log(f"다음으로 미룸: {why}")
    (home() / "helper.json").unlink(missing_ok=True)
    _open_again(root, True)
    return 1


def _started(p: Optional[subprocess.Popen]) -> bool:
    """새 앱이 창을 띄웠는지. 꺼졌거나, 한 단계에 START_S 넘게 멈춰 있으면 아님."""
    last, since = None, time.monotonic()
    while True:
        st = _read("stage.json")
        if st.get("stage") == "window":
            return True
        if st.get("stage") != last:
            last, since = st.get("stage"), time.monotonic()
            log(f"새 앱: {last}")
        pid = st.get("pid")
        if (pid and not alive(pid)) or (not pid and p is not None and p.poll() is not None):
            return _read("stage.json").get("stage") == "window"
        if MAC and not pid and time.monotonic() - since > 20 and not _seen(Path(_read("plan.json").get("root", "/"))):
            return False                                  # open은 켜진 프로세스를 안 알려 줘서, 뜨자마자 꺼진 앱은 이름으로 알아봄
        # Mac이 키체인을 써도 되는지 묻는 동안은 사람이 답할 때까지 기다림(그 앱이 살아 있는 한)
        if last != "keychain" and time.monotonic() - since > START_S:
            return False
        time.sleep(0.2)


def _seen(root: Path) -> bool:
    try:
        r = subprocess.run(["/bin/ps", "-axo", "command="], capture_output=True, text=True, errors="replace", timeout=10)
        return r.returncode != 0 or any(line.startswith(str(exe_of(root))) for line in r.stdout.splitlines())
    except (OSError, subprocess.SubprocessError):
        return True


def _stop_new(p: Optional[subprocess.Popen]) -> None:
    pid = _read("stage.json").get("pid")
    if p is not None and p.poll() is None:
        p.kill()
        p.wait()
    if pid and alive(pid):
        try:
            os.kill(pid, 9 if not WIN else 15)
        except OSError:
            pass
        _gone(pid, 15)


def _open(root: Path, args: list) -> Optional[subprocess.Popen]:
    """앱을 켬. Mac은 Finder에서 여는 것과 같게 open으로(그래서 프로세스를 돌려받지 못함)."""
    if MAC:
        hide = ["-g", "-j"] if SETTLE in args else []           # 하던 일의 앞으로 나서지 않고 숨은 채로
        r = subprocess.run(["/usr/bin/open", "-n", *hide, str(root), *(["--args", *args] if args else [])], capture_output=True, text=True, timeout=120)
        if r.returncode:
            log(f"open: {r.stderr.strip()[-300:]}")
            return subprocess.Popen(["/usr/bin/false"])          # 켜지 못함: 기다리지 않고 바로 되돌리게
        return None
    try:
        return subprocess.Popen([str(exe_of(root)), *args], cwd=str(root), env=child_env(), **_quiet())
    except OSError as e:
        log(f"켜지 못함: {e}")
        return subprocess.Popen([os.environ.get("COMSPEC", "cmd.exe"), "/c", "exit 1"] if WIN else ["false"], **_quiet())


def _rename(a: Path, b: Path, seconds: float) -> bool:
    end = time.monotonic() + seconds
    said = ""
    while True:
        try:
            if not b.exists():
                os.rename(a, b)
                return True
            err = "그 이름이 이미 있음"
        except OSError as e:
            err = str(e)
        if err != said:
            log(f"이름 바꾸기 {a.name} → {b.name}: {err}")
            said = err
        if time.monotonic() > end:
            return False
        time.sleep(0.4)


def _result(d: dict, ok: bool, reason: str) -> int:
    log("끝: " + ("바꿈" if ok else reason))
    _write(home() / "result.json", {"ok": ok, "reason": reason, "from": d["from"], "to": d["to"]})
    return 0 if ok else 1


# -------------------------------------------------------------------- 새로 켜진 앱 쪽
def hold(args: Optional[list] = None) -> bool:
    """도우미가 이름을 바꾸는 사이에 사람이 앱을 또 켰으면 True: 조용히 끝내야 파일이 잠기지 않음. 곧 새 앱이 저절로 켜짐."""
    pid = _read("helper.json").get("pid")
    if not pid or app_root() is None or _read("result.json") or not alive(pid):
        return False
    if _read("plan.json").get("quiet"):                  # 끈 뒤에 바꾸는 중이라 저절로 켜지지 않음: 켜 달라고 적어 둠
        want(args)
        return True
    return not _read("opened.json")


def want(args: Optional[list] = None) -> None:
    try:
        _write(home() / "wanted.json", {"at": time.time(), "args": list(args or [])})
    except OSError:
        pass


def report(stage: str) -> None:
    """켜지는 중인 앱이 도우미에게 어디까지 왔는지 알림(begin, keychain, ready, window). 바꾸는 중이 아니면 아무것도 안 함."""
    d = _read("plan.json")
    if d and d.get("to") == APP_VERSION and app_root() is not None and str(app_root()) == d.get("root") and d.get("pid") != os.getpid():
        try:
            _write(home() / "stage.json", {"stage": stage, "pid": os.getpid()})
        except OSError:
            pass


async def outcome() -> Optional[dict]:
    """바꾸고 나서 켜진 앱이면 도우미가 끝난 뒤 결과를 돌려줌. 도우미의 기록은 karly.log로 옮김."""
    if not _read("plan.json") or waiting():
        return None
    for n in range(600):                                 # 도우미가 옛 앱을 지우는 동안 기다림
        pid = _read("helper.json").get("pid")
        if (pid and not alive(pid)) or (not pid and n > 25):
            break
        await asyncio.sleep(0.2)
    drain_log()
    if not _read("result.json") and _read("plan.json").get("to") == APP_VERSION:
        return {"ok": True}                              # 바꾼 직후에 컴퓨터가 꺼짐: 새 앱이 이렇게 켜졌으니 된 것
    return _read("result.json") or {"ok": False, "reason": "업데이트가 도중에 끊겼어요. 쓰던 앱은 그대로예요."}


def drain_log() -> None:
    """바꾸는 동안의 기록을 karly.log로 옮김(update 폴더는 곧 지워지므로)."""
    try:
        text = (home() / "swap.log").read_text(encoding="utf-8")
        (home() / "swap.log").unlink()
    except OSError:
        return
    for line in text.splitlines()[-80:]:
        logging.getLogger("karly.swap").info("%s", line)


def leftovers() -> list[Path]:
    """바꾸다 남은 것: 옆에 둔 새 앱과 옛 앱, 캐시의 update 폴더. 지금 돌고 있는 앱은 넣지 않음."""
    root, out = app_root(), []
    if root is not None and NEW not in root.name and OLD not in root.name:
        placed = _read("placed.json").get("paths") or []
        out = [p for p in (beside(root, NEW), beside(root, OLD)) if p.exists() and (exe_of(p).exists() or str(p) in placed)]
    return out + ([home()] if home().exists() else [])


def abandoned() -> None:
    """설치 파일이 풀다 꺼져서 남은 폴더를 '남은 것'의 이름으로 바꿈. 설치 파일이 쓰고 있으면 파일 하나를 열어 두고 있어서 이름이 안 바뀜: 그대로 둠."""
    root = app_root()
    if WIN and root is not None and not any(x in root.name for x in (NEW, OLD, SETUP)):
        try:
            os.rename(beside(root, SETUP), beside(root, NEW))
        except OSError:
            pass


def drop_got() -> bool:
    """작은 설치 파일이 받다가 컴퓨터가 꺼져서 남은 것. 지금 받는 중이면 둠: 윈도우는 열린 파일이라 안 지워지고, Mac은 설치 파일이 걸어 둔 잠금으로 앎."""
    spot = paths.cache_dir() / "setup"
    if MAC:
        import fcntl
        for p in spot.glob("*.part"):
            try:
                with open(p, "rb") as f:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return False
    return _drop(spot)


def sweep_beside(seconds: float) -> bool:
    abandoned()
    mine = [p for p in leftovers() if p != home()]
    if mine:
        _write(home() / "placed.json", {"paths": [str(p) for p in mine]})     # 덜 지워지고 끝나도 다음에 이어서 지우게
    return all([_drop(p, seconds) for p in mine])


def sweep(seconds: float = 3) -> bool:
    """남은 것 지우기. 도우미가 일하는 중이면 건드리지 않음."""
    pid = _read("helper.json").get("pid")
    if pid and pid != os.getpid() and alive(pid):
        return False
    if sweep_beside(seconds):
        return _drop(home(), seconds)
    for p in home().iterdir():                           # 옆의 앱을 아직 못 지웠으면 그 이름을 적은 것만 남김
        if p.name != "placed.json":
            _drop(p)
    return False


# -------------------------------------------------------------------- 작은 도구
def log(text: str) -> None:
    try:
        home().mkdir(parents=True, exist_ok=True)
        with open(home() / "swap.log", "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {text}\n")
    except OSError:
        pass


def _write(p: Path, d: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    for n in range(20):                                  # 윈도우는 다른 쪽이 읽는 순간에 못 바꿈
        try:
            os.replace(tmp, p)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp, p)


def _read(name: str) -> dict:
    try:
        d = json.loads((home() / name).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _drop(p: Path, seconds: float = 0) -> bool:
    """폴더 하나를 지움. 잠긴 파일이 있으면 seconds 동안 다시 해 봄."""
    def writable(fn, path, _):                           # 읽기 전용 파일은 풀고 다시
        try:
            os.chmod(path, stat.S_IRWXU)
            fn(path)
        except OSError:
            pass
    end = time.monotonic() + seconds
    while p.exists() or p.is_symlink():
        if p.is_symlink() or p.is_file():
            p.unlink(missing_ok=True)
        else:
            shutil.rmtree(p, onerror=writable)
        if not p.exists() or time.monotonic() > end:
            break
        time.sleep(0.5)
    return not p.exists()


def alive(pid: int) -> bool:
    if WIN:
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x00100000, False, int(pid))    # SYNCHRONIZE
        if not h:
            return ctypes.get_last_error() == 5           # 권한이 없을 뿐 있기는 함
        try:
            return k.WaitForSingleObject(ctypes.c_void_p(h), 0) == 0x102
        finally:
            k.CloseHandle(ctypes.c_void_p(h))
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:                                                  # 끝났지만 아직 안 거둔 자식(좀비)은 꺼진 것
        if os.waitpid(int(pid), os.WNOHANG)[0] == int(pid):
            return False
    except (ChildProcessError, OSError):
        pass
    return True


def _gone(pid: int, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while alive(pid):
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True
