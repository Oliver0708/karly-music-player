"""새 버전 찾기와 받기. 새 버전은 두 곳에서 알아냄:
1) 칼리 접속구가 hello_ok로 알려 주는 최신 버전과 받는 곳(칼리 관리자가 접속구 설정에 적음). 받는 곳 페이지만 열어 줌
2) 설정의 update_url. GitHub의 releases/latest면 이 컴퓨터에 맞는 파일을 앱이 받아서 스스로 바꿀 수 있음

받는 것은 이 앱에 처음부터 적힌 저장소의 릴리스 파일만, https로만. 크기와 GitHub이 알려 준 sha256이 맞고, 새 앱을 한 번
돌려 봐서 멀쩡할 때만 바꾸기(swap.py)로 넘어감. 그 전에 멈추면 쓰던 앱은 하나도 안 바뀜.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urljoin, urlsplit

import aiohttp

from . import APP_VERSION, swap
from .settings import _builtin

log = logging.getLogger("karly.update")

EVERY_S = 6 * 3600                 # 저절로 확인하는 사이. GitHub은 로그인 없이 한 시간에 60번까지 답함
AGAIN_S = 15 * 60                  # 확인하지 못했으면(인터넷이 끊김 등) 이만큼 뒤에 다시
PRESS_S = 5                        # 눌러서 확인하기는 이보다 자주 묻지 않음
SHARE_BPS = 2_000_000              # 송출 중에는 이보다 빨리 받지 않음(통화방 소리가 끊기지 않게)
MAX_SIZE = 600 * 1024 * 1024
API = re.compile(r"https://api\.github\.com/repos/([\w.-]+/[\w.-]+)/releases/latest")
HEADERS = {"Accept": "application/json", "User-Agent": "KarlyPlayer"}


class Stop(Exception):
    """업데이트를 멈춘 까닭(화면에 그대로 보여 줄 말)."""


def parse(v: str) -> tuple:
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def newer(latest: Optional[str], current: str = APP_VERSION) -> bool:
    if not latest or not re.search(r"\d", str(latest)):
        return False
    return parse(latest) > parse(current)


def _session(**kw) -> aiohttp.ClientSession:
    return aiohttp.ClientSession(headers=HEADERS, **kw)


async def look(url: str) -> dict:
    """update_url을 읽음: {latest, download, files}. 못 읽으면 까닭을 적은 Stop."""
    if not url.startswith("https://"):
        raise Stop("새 버전 확인 주소가 https가 아니에요.")
    try:
        async with _session(timeout=aiohttp.ClientTimeout(total=10)) as http:
            async with http.get(url) as r:
                if r.status == 404:
                    raise Stop("아직 공개된 새 버전이 없어요.")
                if r.status in (403, 429):
                    raise Stop("GitHub이 지금은 답하지 않아요. 조금 뒤에 다시 해 주세요.")
                if r.status != 200:
                    raise Stop("새 버전을 알려 주는 곳이 지금 안 돼요.")
                data = await r.json(content_type=None)
    except Stop:
        raise
    except Exception as e:
        log.info("새 버전 확인 실패: %s", type(e).__name__)
        raise Stop("인터넷이 안 되는 것 같아요.") from None
    latest = (data.get("tag_name") or data.get("latest")) if isinstance(data, dict) else None
    if not latest or not re.search(r"\d", str(latest)):
        raise Stop("새 버전 정보를 읽지 못했어요.")
    page = data.get("html_url") or data.get("download")
    files = data.get("assets") if isinstance(data.get("assets"), list) else []
    return {"latest": str(latest).lstrip("vV"), "tag": str(latest), "download": page if str(page or "").startswith("https://") else None,
            "files": [f for f in files if isinstance(f, dict)]}


def _apple_chip() -> bool:
    """애플칩인지. 인텔용 앱을 애플칩에서 돌리면(Rosetta) platform은 인텔이라고 답해서 따로 물어봄."""
    if platform.machine() == "arm64":
        return True
    try:
        out = subprocess.run(["/usr/sbin/sysctl", "-n", "hw.optional.arm64"], capture_output=True, text=True, timeout=5).stdout
        return out.strip() == "1"
    except (OSError, subprocess.SubprocessError):
        return False


def file_name() -> Optional[str]:
    """이 컴퓨터에 맞는 파일 이름(build_mac.sh, build_windows.ps1이 짓는 이름)."""
    if sys.platform == "win32":
        return "Karly-Music-Player-windows.zip"
    if sys.platform == "darwin":
        return f"Karly-Music-Player-mac-{'apple' if _apple_chip() else 'intel'}.zip"
    return None


def pick(found: dict, repo: str) -> dict:
    """릴리스에서 이 컴퓨터용 파일. 주소, 크기, 지문이 다 있어야 함."""
    name = file_name()
    f = next((x for x in found["files"] if x.get("name") == name), None) if name else None
    if not f or f.get("state", "uploaded") != "uploaded":
        raise Stop("새 버전에 이 컴퓨터용 파일이 아직 없어요.")
    url, size, digest = str(f.get("browser_download_url") or ""), f.get("size"), str(f.get("digest") or "")
    if url != f"https://github.com/{repo}/releases/download/{found['tag']}/{name}":
        raise Stop("받을 주소가 Karly의 것이 아니어서 멈췄어요.")
    if not isinstance(size, int) or not 0 < size <= MAX_SIZE:
        raise Stop("새 버전 파일의 크기가 이상해서 멈췄어요.")
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise Stop("파일이 진짜인지 확인할 값이 없어서 멈췄어요.")
    return {"url": url, "size": size, "sha256": digest[7:].lower()}


def allowed(url: str) -> bool:
    """받아도 되는 곳: GitHub과, GitHub이 파일을 두는 곳. https만."""
    try:
        u = urlsplit(url)
        host, port = (u.hostname or "").lower(), u.port
    except ValueError:
        return False
    return u.scheme == "https" and port in (None, 443) and not u.username and (host == "github.com" or host.endswith(".githubusercontent.com"))


async def fetch(f: dict, to: Path, percent: Callable[[int], None], slow: Callable[[], bool] = lambda: False) -> None:
    """파일 받기: .part에 받고, 크기와 sha256이 맞을 때만 이름을 바꿈. 멈추면 .part를 지움."""
    part = to.with_name(to.name + ".part")
    to.parent.mkdir(parents=True, exist_ok=True)
    try:
        async with _session(timeout=aiohttp.ClientTimeout(total=None, sock_connect=15, sock_read=40)) as http:
            url = f["url"]
            for _ in range(6):
                if not allowed(url):
                    raise Stop("받을 주소가 GitHub 밖을 가리켜서 멈췄어요.")
                r = await http.get(url, allow_redirects=False, headers={"Accept": "application/octet-stream"})
                if r.status not in (301, 302, 303, 307, 308):
                    break
                url = urljoin(url, r.headers.get("Location", ""))
                r.release()
            else:
                raise Stop("새 버전을 받는 주소가 계속 바뀌어서 멈췄어요.")
            async with r:
                if r.status != 200:
                    raise Stop("새 버전 파일을 받지 못했어요. 조금 뒤에 다시 해 주세요.")
                got, sha, shown = 0, hashlib.sha256(), -1
                with open(part, "wb") as out:
                    def put(block: bytes) -> None:
                        sha.update(block)
                        out.write(block)
                    async for block in r.content.iter_chunked(512 * 1024):
                        got += len(block)
                        if got > f["size"]:
                            break
                        await asyncio.to_thread(put, block)
                        if (now := got * 100 // f["size"]) != shown:
                            percent(shown := now)
                        if slow():
                            await asyncio.sleep(len(block) / SHARE_BPS)
        if got != f["size"] or sha.hexdigest() != f["sha256"]:
            raise Stop("받은 파일이 원래 파일과 달라서 버렸어요. 다시 해 주세요.")
        os.replace(part, to)
    except (aiohttp.ClientError, asyncio.TimeoutError):
        raise Stop("받다가 인터넷이 끊겼어요. 다시 눌러 주세요.") from None
    except OSError as e:
        log.warning("새 버전 저장 실패: %s", e)
        raise Stop("받은 파일을 저장하지 못했어요. 저장 공간을 확인해 주세요.") from None
    finally:
        part.unlink(missing_ok=True)


class Updater:
    """버튼 뒤의 일. state는 화면으로 그대로 가는 core.update.
    state["state"]: off(확인 주소 없음) checking newest unknown new getting testing ready swapping failed"""

    def __init__(self, state: dict, setting: Callable[[str], str], tell: Callable[[], None], toast: Callable[[str], None],
                 sharing: Callable[[], bool], ask: Callable[[], None], busy: Callable[[], bool], close: Callable[[], bool]) -> None:
        self.s, self.setting, self._tell, self.toast = state, setting, tell, toast
        self.sharing, self.ask, self.busy, self.close = sharing, ask, busy, close
        state.update(state="checking" if setting("update_url") else "off", percent=0, reason="", auto=False)
        self.found: Optional[dict] = None
        self.job: Optional[asyncio.Task] = None
        self.loops: list[asyncio.Task] = []
        self.plan: Optional[Path] = None         # 새 앱이 옆에 준비돼 있고 바꾸기만 남음
        self.start_args: list[str] = []          # 배포 전 검사에서만 씀
        self._asked = 0.0
        self._lock = asyncio.Lock()

    def set(self, **kw) -> None:
        self.s.update(kw)
        self._tell()

    @property
    def working(self) -> bool:
        return bool(self.job and not self.job.done())

    # ---------------------------------------------------------------- 확인
    def start(self) -> None:
        self.loops = [asyncio.create_task(self._every()), asyncio.create_task(self._after())]

    async def stop(self) -> None:
        """앱을 끌 때: 받던 것을 멈추고 받다 만 파일을 지움."""
        tasks = [t for t in [*self.loops, self.job] if t and t is not asyncio.current_task()]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self.s["state"] in ("getting", "testing", "ready"):       # 바꾸는 중(swapping)이면 도우미가 쓰는 것이라 두고 감
            await asyncio.to_thread(swap.sweep, 1)

    async def _every(self) -> None:
        while True:
            ok = await self.check()
            await asyncio.sleep(EVERY_S if ok or not self.setting("update_url") else AGAIN_S)

    def _repo(self) -> Optional[str]:
        """스스로 받아도 되는 저장소: 앱을 묶을 때 적은 것만. 설정에서 주소를 바꿨으면 받는 곳 페이지만 열어 줌."""
        m = API.fullmatch(_builtin().get("update_url", ""))
        return m[1] if m and self.setting("update_url") == m[0] else None

    async def check(self) -> bool:
        async with self._lock:
            return await self._check()

    async def _check(self) -> bool:
        url = self.setting("update_url")
        idle = lambda: not self.working and not self.plan and self.s["state"] != "failed"      # noqa: E731  받는 중이거나 멈춘 까닭을 보여 주는 중이면 안 덮음
        if not url:
            if idle():
                self.set(state="new" if self.s["available"] else "off", reason="", auto=False)
            return True
        if idle() and self.s["state"] in ("off", "unknown", "newest"):
            self.set(state="checking", reason="")
        self._asked = time.monotonic()
        try:
            found = await look(url)
        except Stop as e:
            if idle():
                if self.s["available"]:                      # 새 버전이 있는 건 이미 앎(칼리가 알려 줬거나 앞서 찾음)
                    self.set(state="new")
                else:
                    self.set(state="unknown", reason=str(e))
            return False
        if newer(found["latest"]):
            self.found = found
            self.s.update(available=True, latest=found["latest"], auto=bool(self._repo()),
                          download=found["download"] or self.s.get("download") or self.setting("download_url"))
        elif self.found or not self.s["available"]:
            self.found = None                                # 냈던 릴리스를 거둬들였으면 버튼도 다시 꺼짐
            self.s.update(available=False, auto=False)
        if idle():
            self.set(state="new" if self.s["available"] else "newest", reason="")
        else:
            self._tell()
        return True

    def told(self, latest: Optional[str], download: Optional[str]) -> None:
        """칼리가 알려 준 새 버전."""
        self.s.update(available=True, download=download or self.setting("download_url"))
        if not self.found or newer(latest, self.found["latest"]):
            self.s["latest"] = latest
        if not self.working and not self.plan and self.s["state"] not in ("failed", "checking"):
            self.s["state"] = "new"
        self._tell()

    # ---------------------------------------------------------------- 누르기
    async def press(self, confirmed: bool = False) -> dict:
        """버튼을 누름. {"open": True}면 받는 곳 페이지를 열어야 함."""
        if self.working:
            return {"ok": True}
        if self.plan:
            self.job = asyncio.create_task(self._guarded(self._swap(confirmed)))
            return {"ok": True}
        st = self.s["state"]
        if not self.s["available"]:
            if st in ("unknown", "failed") and time.monotonic() - self._asked > PRESS_S:
                self.s["state"] = "unknown"
                await self.check()
            return {"ok": True}
        if not self.s["auto"]:
            if self.setting("update_url") and time.monotonic() - self._asked > PRESS_S:      # 칼리에게 먼저 들었을 때: 받을 파일이 있는지 한 번 봄
                self.set(state="checking")
                await self.check()
            if not self.s["auto"]:
                return {"ok": True, "open": True}
        self.job = asyncio.create_task(self._guarded(self._install()))
        return {"ok": True}

    async def _guarded(self, work) -> None:
        try:
            await work
        except asyncio.CancelledError:
            raise
        except (Stop, swap.Problem) as e:
            log.info("업데이트를 멈췄어요: %s", e)
            await self._undo()
            self.set(state="failed", reason=str(e))
        except Exception:
            log.exception("업데이트 오류")
            await self._undo()
            self.set(state="failed", reason="뜻밖의 문제로 멈췄어요. 쓰던 앱은 그대로예요.")

    async def _undo(self) -> None:
        self.plan = None
        await asyncio.to_thread(swap.drain_log)
        await asyncio.to_thread(swap.sweep, 3)

    async def _install(self) -> None:
        why = await asyncio.to_thread(swap.blocked)          # 바꿀 수 없는 자리면 받기 전에 알림
        if why:
            raise Stop(why)
        self.set(state="getting", percent=0, reason="")
        self.found = await look(self.setting("update_url"))   # 누른 때의 파일 정보로
        if not newer(self.found["latest"]):
            self.found = None
            self.s.update(available=False, auto=False)
            self.set(state="newest")
            return
        self.s.update(latest=self.found["latest"])
        f = pick(self.found, self._repo() or "")
        await asyncio.to_thread(swap.sweep, 3)
        swap.need_space(f["size"], f["size"] * 4)
        zip_ = swap.home() / "karly.zip"
        await fetch(f, zip_, lambda n: self.set(percent=n), self.sharing)
        await self.install_zip(zip_, self.found["latest"])

    async def install_zip(self, zip_: Path, version: str) -> None:
        """받아 둔 파일을 풀고, 돌려 보고, 바꿈."""
        self.set(state="testing", reason="")
        stop = swap.Cancel()
        work = asyncio.create_task(asyncio.to_thread(swap.prepare, zip_, version, stop, self.start_args))
        try:
            self.plan = await asyncio.shield(work)
        except asyncio.CancelledError:
            stop.set()                                       # 앱을 끄는 중: 돌려 보던 새 앱도 끔
            await asyncio.gather(work, return_exceptions=True)
            raise
        await self._swap(False)

    async def _swap(self, confirmed: bool) -> None:
        while self.busy():                                   # MP3로 저장하는 중이면 끝날 때까지 기다림
            await asyncio.sleep(0.5)
        if self.sharing() and not confirmed:
            self.set(state="ready", reason="")
            self.ask()
            return
        self.set(state="swapping", reason="")
        await asyncio.to_thread(swap.hand_over, self.plan)
        log.info("새 버전 %s로 바꾸려고 앱을 닫아요", self.s.get("latest"))
        if self.close():
            await asyncio.sleep(swap.QUIT_S + 15)            # 보통은 이 안에 앱이 꺼짐
        raise Stop("앱이 닫히지 않아서 바꾸지 못했어요. 앱을 직접 껐다 켠 뒤 다시 해 주세요.")

    # ---------------------------------------------------------------- 바꾼 뒤 처음 켜졌을 때
    async def _after(self) -> None:
        res = await swap.outcome()
        if res:
            log.info("업데이트 결과: %s", res)
            if res.get("ok"):
                self.toast(f"새 버전 {APP_VERSION}으로 바꿨어요.")
                log.info("업데이트를 마쳤어요: %s", APP_VERSION)
            else:
                self.set(state="failed", reason=str(res.get("reason") or "")[:200])
        if not self.working and not self.plan and not await asyncio.to_thread(swap.sweep, 60 if res else 5):
            left = [p.name for p in swap.leftovers() if p != swap.home()]
            log.info("아직 못 지운 것: %s", left)
            if res and left:
                self.toast(f"옛 앱을 지우지 못했어요. '{left[0]}'을 휴지통에 넣어 주세요.")
