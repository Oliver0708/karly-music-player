"""새 버전 찾기와 받기. 새 버전은 두 곳에서 알아냄:
1) 칼리 접속구가 hello_ok로 알려 주는 최신 버전과 받는 곳(칼리 관리자가 접속구 설정에 적음). 받는 곳 페이지만 열어 줌
2) 설정의 update_url. GitHub의 releases/latest면 이 컴퓨터에 맞는 파일을 앱이 받아서 스스로 바꿀 수 있음

받는 것은 이 앱에 처음부터 적힌 저장소의 릴리스 파일만, https로만. 크기와 GitHub이 알려 준 sha256이 맞고, 새 앱을 한 번
돌려 봐서 멀쩡할 때만 바꾸기(swap.py)로 넘어감. 그 전에 멈추면 쓰던 앱은 하나도 안 바뀜.
릴리스에 부품표(….json)가 있으면 바뀐 부분만 받아 새 앱을 만듦(parts.py). 없거나 잘 안 맞으면 zip을 통째로 받음.

알아서 받기(설정 auto_update, 처음에는 켜짐): 새 버전을 찾으면 뒤에서 천천히 받아 쓰던 앱 옆에 준비해 두고 한 줄로 알림.
'지금 다시 켜기'를 누르거나, 안 누르면 사람이 앱을 끌 때 바꿈. 앱을 스스로 닫지 않음. 바꾸기 직전에 그 릴리스가 아직 맞는지 다시 물음.
뒤에서 하던 일이 안 되면 말없이 나중에 다시 하고, 파일이 잘못된 것이면 두 번 만에 멈추고 한 번 알림(릴리스의 파일이 바뀌면 다시).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import platform
import random
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urljoin, urlsplit

import aiohttp

from . import APP_VERSION, FILE_NAME, native, parts, paths, swap
from .names import fit
from .net import host_of, mend, trouble
from .settings import _builtin

log = logging.getLogger("karly.update")

EVERY_S = 3600                     # 저절로 확인하는 사이. GitHub은 로그인 없이 한 인터넷 주소에 한 시간 60번까지 답함(같은 집의 PC끼리 나눠 씀)
SPREAD_S = 300                     # 앱마다 이 안에서 조금씩 늦게 물음(한꺼번에 몰리지 않게)
SLOW_S = 6 * 3600                  # 뒤에서 받다가 자꾸 끊기면 다시 받기까지 가장 길게
AGAIN_S = 15 * 60                  # 확인하지 못했으면(인터넷이 끊김 등) 이만큼 뒤에 다시
PRESS_S = 10                       # 눌러서 확인한 지 이만큼 안 됐으면 묻지 않고 방금의 답을 씀
PRESS_MAX = 20                     # 눌러서 묻는 것은 한 시간에 이만큼까지
SHARE_BPS = 2_000_000              # 송출 중에는 이보다 빨리 받지 않음(통화방 소리가 끊기지 않게)
FIRST_S = 20                       # 알아서 받기는 앱이 켜지고 이만큼 뒤부터
WRONG_S = 10 * 60                  # 받은 파일이 이상하면 이만큼 뒤에 다시(GitHub의 답이 1분쯤 옛것일 때가 있음)
WRONG_MAX = 2                      # 같은 파일을 이만큼 해 봐도 안 되면 멈춤
STILL_S = 5                        # 끈 뒤 바꾸기 전에 릴리스를 다시 묻는 시간
MAX_SIZE = 600 * 1024 * 1024
PATCH_WAIT = (1, 2, 4, 8, 15)      # 바뀐 부분을 받다가 끊기면 이만큼씩 쉬고 이어 받음
API = re.compile(r"https://api\.github\.com/repos/([\w.-]+/[\w.-]+)/releases/latest")
HEADERS = {"Accept": "application/json", "User-Agent": "KarlyPlayer"}


class Stop(Exception):
    """업데이트를 멈춘 까닭(화면에 그대로 보여 줄 말)."""


class Net(Stop):
    """인터넷이나 GitHub이 잠깐 안 됨. 나중에 다시 하면 될 수 있음."""
    until = 0.0                    # GitHub이 이때까지 쉬라고 함


class Gone(Stop):
    """공개된 릴리스가 없음."""


class Wrong(Stop):
    """받은 파일이 릴리스에 적힌 것과 다름."""


def parse(v: str) -> tuple:
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def newer(latest: Optional[str], current: str = APP_VERSION) -> bool:
    if not latest or not re.search(r"\d", str(latest)):
        return False
    return parse(latest) > parse(current)


def _session(**kw) -> aiohttp.ClientSession:
    return aiohttp.ClientSession(headers=HEADERS, **kw)


def _rest_until(h) -> float:
    """너무 자주 물었을 때 GitHub이 알려 주는 다시 물어도 되는 때. 길어도 한 시간."""
    try:
        now = time.time()
        if h.get("Retry-After"):
            return now + max(0, min(3600, int(h["Retry-After"])))
        if h.get("X-RateLimit-Remaining") == "0":
            return min(now + 3600, float(h.get("X-RateLimit-Reset") or 0))
    except ValueError:
        pass
    return 0.0


async def look(url: str) -> dict:
    """update_url을 읽음: {latest, download, files}. 못 읽으면 까닭을 적은 Stop."""
    if not url.startswith("https://"):
        raise Stop("새 버전 확인 주소가 https가 아니에요.")
    try:
        async with _session(timeout=aiohttp.ClientTimeout(total=10)) as http:
            async with http.get(url) as r:
                if r.status == 404:
                    raise Gone("아직 공개된 새 버전이 없어요.")
                if r.status in (403, 429):
                    e = Net("GitHub이 지금은 답하지 않아요. 조금 뒤에 다시 해 주세요.")
                    e.until = _rest_until(r.headers)
                    raise e
                if r.status != 200:
                    raise Net("새 버전을 알려 주는 곳이 지금 안 돼요.")
                data = await r.json(content_type=None)
    except Stop:
        raise
    except Exception as e:
        kind, line = trouble(e)
        log.info("새 버전 확인 실패: %s", line)
        raise Net(mend(kind) or "새 버전을 알려 주는 곳에 안 닿아요. 인터넷을 확인해 주세요.") from None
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


def pick(found: dict, repo: str, name: Optional[str] = None) -> dict:
    """릴리스에서 이 컴퓨터용 파일(또는 name). 주소, 크기, 지문이 다 있어야 함."""
    name = name or file_name()
    f = next((x for x in found["files"] if x.get("name") == name), None) if name else None
    if not f or f.get("state", "uploaded") != "uploaded":
        raise Stop("새 버전에 이 컴퓨터용 파일이 아직 없어요.")
    url, size, digest = str(f.get("browser_download_url") or ""), f.get("size"), str(f.get("digest") or "")
    if url != f"https://github.com/{repo}/releases/download/{found['tag']}/{name}":
        raise Stop(fit("받을 주소가 {앱}의 것이 아니어서 멈췄어요."))
    if not isinstance(size, int) or not 0 < size <= MAX_SIZE:
        raise Stop("새 버전 파일의 크기가 이상해서 멈췄어요.")
    if not re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest):
        raise Stop("파일이 진짜인지 확인할 값이 없어서 멈췄어요.")
    return {"url": url, "size": size, "sha256": digest[7:].lower()}


def key_of(found: dict, repo: str, url: str) -> dict:
    """어느 릴리스의 어느 파일인지. 나중에 같은 것인지 견줌."""
    f = pick(found, repo)
    return {"url": url, "repo": repo, "tag": found["tag"], "sha256": f["sha256"]}


def still(key: dict) -> Optional[bool]:
    """받아 둔 것이 아직 그 릴리스의 그 파일인지. 도우미가 바꾸기 직전에 물음. 답을 못 들으면 None."""
    try:
        return key_of(asyncio.run(asyncio.wait_for(look(key["url"]), STILL_S)), key["repo"], key["url"]) == key
    except Net:
        return None
    except Stop:
        return False
    except Exception as e:
        swap.log(f"릴리스 확인: {type(e).__name__}")
        return None


def allowed(url: str) -> bool:
    """받아도 되는 곳: GitHub과, GitHub이 파일을 두는 곳. https만."""
    try:
        u = urlsplit(url)
        host, port = (u.hostname or "").lower(), u.port
    except ValueError:
        return False
    return u.scheme == "https" and port in (None, 443) and not u.username and (host == "github.com" or host.endswith(".githubusercontent.com"))


async def _open(http: aiohttp.ClientSession, url: str, **head) -> aiohttp.ClientResponse:
    """받을 주소를 엶. 넘겨주는 곳을 하나하나 보고, GitHub 밖이면 멈춤."""
    for _ in range(6):
        if not allowed(url):
            raise Stop("받을 주소가 GitHub 밖을 가리켜서 멈췄어요.")
        r = await http.get(url, allow_redirects=False, headers={"Accept": "application/octet-stream", "Accept-Encoding": "identity", **head})
        if r.status not in (301, 302, 303, 307, 308):
            return r
        url = urljoin(url, r.headers.get("Location", ""))
        r.release()
    raise Stop("새 버전을 받는 주소가 계속 바뀌어서 멈췄어요.")


async def fetch_spots(f: dict, spots: list, to: Path, percent: Callable[[int], None], slow: Callable[[], bool] = lambda: False) -> None:
    """파일의 정해진 자리들만 받아 to에 이어 적음. 끊기면 받던 글자부터 다시 이어 받음. 맞는지는 parts.build가 파일마다 봄."""
    want, got, shown, tries = parts.total(spots), 0, -1, 0
    async with _session(timeout=aiohttp.ClientTimeout(total=None, sock_connect=15, sock_read=20)) as http:
        with open(to, "wb") as out:
            for at, size in spots:
                n = 0
                while n < size:
                    try:
                        r = await _open(http, f["url"], Range=f"bytes={at + n}-{at + size - 1}")
                        async with r:
                            if r.status in (403, 429) or r.status >= 500:
                                raise Net("새 버전 파일을 받지 못했어요. 조금 뒤에 다시 해 주세요.")
                            if r.status != 206 or r.headers.get("Content-Range") != f"bytes {at + n}-{at + size - 1}/{f['size']}":
                                raise parts.Cannot(f"한 부분만 받을 수 없음: {r.status}")
                            async for block in r.content.iter_chunked(256 * 1024):
                                block = block[:size - n]
                                await asyncio.to_thread(out.write, block)
                                n, got, tries = n + len(block), got + len(block), 0
                                if (now := got * 100 // want) != shown:
                                    percent(shown := now)
                                if slow():
                                    await asyncio.sleep(len(block) / SHARE_BPS)
                        if n < size:                         # 덜 주고 끝냄: 끊긴 것과 같이 쉬었다가
                            raise Net("새 버전 파일을 받지 못했어요. 조금 뒤에 다시 해 주세요.")
                    except (aiohttp.ClientError, asyncio.TimeoutError, Net):
                        tries += 1
                        if tries > len(PATCH_WAIT):
                            raise Net("받다가 인터넷이 끊겼어요. 다시 눌러 주세요.") from None
                        await asyncio.sleep(PATCH_WAIT[tries - 1])


async def fetch(f: dict, to: Path, percent: Callable[[int], None], slow: Callable[[], bool] = lambda: False) -> None:
    """파일 받기: .part에 받고, 크기와 sha256이 맞을 때만 이름을 바꿈. 멈추면 .part를 지움."""
    part = to.with_name(to.name + ".part")
    to.parent.mkdir(parents=True, exist_ok=True)
    try:
        async with _session(timeout=aiohttp.ClientTimeout(total=None, sock_connect=15, sock_read=40)) as http:
            async with await _open(http, f["url"]) as r:
                if r.status != 200:
                    raise Net("새 버전 파일을 받지 못했어요. 조금 뒤에 다시 해 주세요.")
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
            raise Wrong("받은 파일이 원래 파일과 달라서 버렸어요. 다시 해 주세요.")
        os.replace(part, to)
    except (aiohttp.ClientError, asyncio.TimeoutError):
        raise Net("받다가 인터넷이 끊겼어요. 다시 눌러 주세요.") from None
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
        self.key: Optional[dict] = None          # 그 새 앱이 어느 릴리스의 어느 파일인지
        self.hidden = False                      # 뒤에서 말없이 받는 중. 버튼을 누르면 보통의 업데이트가 됨
        self.keep_plan = False                   # 끌 때 바꾸지 않음(컴퓨터를 끄는 중, 모두 지우는 중)
        self._behind: dict = {}                  # 말없이 하는 동안의 state와 percent
        self._wake = asyncio.Event()
        self._pause: Optional[float] = None      # 알아서 받기를 이만큼 뒤에 다시. None이면 다음 확인 때
        self._net_fails = 0
        self._told = ""
        self.start_args: list[str] = []          # 배포 전 검사에서만 씀
        self._asked = -1e9                       # 마지막으로 물은 때, 그 답을 들었는지
        self._fine = False
        self._presses: list[float] = []          # 한 시간 안에 눌러서 물은 때
        self._held = 0.0                         # GitHub이 쉬라고 한 때까지
        self._looking = False
        self._just = False                       # 방금 눌러서 확인했음: 뒤의 일은 그 답으로
        self._later = 0.0                        # 알아서 받기를 이때까지 미룸
        self._spread = random.uniform(0, SPREAD_S)
        self._lock = asyncio.Lock()

    def set(self, **kw) -> None:
        if self.hidden:
            self._behind.update(kw)
            return
        self.s.update(kw)
        self._tell()

    @property
    def working(self) -> bool:
        return bool(self.job and not self.job.done())

    # ---------------------------------------------------------------- 확인
    def start(self) -> None:
        d = swap.waiting() if self.auto() else None      # 지난번에 받아 둔 새 버전이 아직 기다리는 중
        if d:
            self.plan, self.key = swap.home() / "plan.json", d["key"]
            self.s.update(available=True, latest=d["to"], auto=True, later=True, state="ready")
        self.loops = [asyncio.create_task(self._every()), asyncio.create_task(self._after())]

    async def stop(self) -> None:
        """앱을 끌 때: 받던 것을 멈추고 받다 만 파일을 지움."""
        tasks = [t for t in [*self.loops, self.job] if t and t is not asyncio.current_task()]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self.plan and self.key and self.s["state"] == "ready" and self.auto():
            if not self.keep_plan:
                try:
                    if not await asyncio.to_thread(swap.blocked):
                        await asyncio.to_thread(swap.hand_over, self.plan, True)
                        log.info("앱이 꺼지면 새 버전 %s로 바꿔요", self.s.get("latest"))
                except swap.Problem as e:
                    log.info("이번에는 바꾸지 못함: %s", e)
            return
        if self.hidden or self.s["state"] in ("getting", "testing", "ready"):       # 바꾸는 중(swapping)이면 도우미가 쓰는 것이라 두고 감
            await asyncio.to_thread(swap.sweep, 1)

    async def _every(self) -> None:
        began = time.monotonic()
        while True:
            now, just, self._just = self._wake.is_set(), self._just, False      # now: 새로 알게 된 것이 있어서 미뤄 둔 것도 바로
            self._wake.clear()
            self.s["quiet"] = self.auto() and not self.plan  # 곧 알아서 받을 것이라 '새 버전이 나왔어요'는 말하지 않음
            ok = just or await self.check(quiet=True)
            wait = EVERY_S + self._spread if ok or not self.setting("update_url") else max(AGAIN_S, self._held - time.time())
            if self.auto() and self.s["available"]:
                await asyncio.sleep(max(0, began + FIRST_S - time.monotonic()))
                await asyncio.wait({self.loops[1]})          # 지난 업데이트의 뒷정리가 끝난 다음에
                if now or time.monotonic() >= self._later:
                    self._pause = None
                    await self._quietly()
                    self._later = time.monotonic() + (self._pause or 0)
                if self._later > time.monotonic():
                    wait = min(wait, self._later - time.monotonic())
            if self.s["quiet"] and not self.hidden:
                self.s["quiet"] = False
                self._tell()
            await self._rest(wait)

    async def _rest(self, wait: float) -> None:
        """wait초 쉼. 컴퓨터가 잠든 동안도 쳐서, 깨어나면 1분 안에 이어 감(Mac의 시계는 잠든 동안 멈춤)."""
        end = time.time() + wait
        while wait > 0 and time.time() < end:
            t = min(60, wait, end - time.time())
            try:
                return await asyncio.wait_for(self._wake.wait(), max(0.01, t)) and None
            except asyncio.TimeoutError:
                wait -= max(0.01, t)

    # ---------------------------------------------------------------- 알아서 받아 두기
    def auto(self) -> bool:
        return bool(self.setting("auto_update")) and self._repo() is not None

    async def auto_changed(self) -> None:
        """설정의 '알아서 받아 두기'를 켜거나 끔. 끄면 받던 것과 받아 둔 것을 치움."""
        if self.auto():
            self._wake.set()
        elif self.hidden or (self.plan and self.s["state"] == "ready"):
            if self.job:
                self.job.cancel()
                await asyncio.gather(self.job, return_exceptions=True)
            await self._undo()
            self._show()
            self.set(state="new" if self.s["available"] else "newest", reason="", later=False)

    def _show(self) -> None:
        self.hidden, self._behind, self.s["quiet"] = False, {}, False

    async def _quietly(self) -> None:
        if self.working or self.plan or not self.found or self.s["state"] != "new":
            return
        try:
            key = key_of(self.found, self._repo() or "", self.setting("update_url"))
        except Stop as e:                                    # 릴리스에 파일을 올리는 중일 수 있음
            log.info("알아서 받기를 미룸: %s", e)
            self._pause = AGAIN_S
            return
        if self._bad(key) >= WRONG_MAX:
            return
        why = await asyncio.to_thread(swap.blocked)
        if why:                                              # 스스로 바꿀 수 없는 자리: 지금처럼 버튼만
            log.info("알아서 받지 않음: %s", why)
            return
        self.hidden, self._behind = True, {}
        self.s["quiet"] = True
        self._tell()
        self.job = asyncio.create_task(self._guarded(self._install()))
        await asyncio.wait({self.job})
        if self.hidden:                                      # 도중에 버튼을 누르지 않았음
            self._show()
            self._tell()

    def _quiet_fail(self, e: Exception) -> None:
        """뒤에서 하던 일이 안 됨. 쓰던 앱은 그대로이고, 까닭에 따라 나중에 다시 하거나 멈춤."""
        self._show()
        if isinstance(e, Net):
            self._net_fails += 1
            self._pause = min(SLOW_S, AGAIN_S * 2 ** (self._net_fails - 1))
        elif self.key and not isinstance(e, swap.NoRoom) and (isinstance(e, (Wrong, swap.Problem)) or not isinstance(e, Stop)):
            n = self._bad(self.key) + 1
            self._mark(self.key, n)
            if n >= WRONG_MAX:
                self.set(state="failed", reason="새 버전 파일에 문제가 있어서 업데이트를 멈췄어요. 쓰던 앱은 그대로예요. 파일이 고쳐지면 다시 받아요.")
                return
            self._pause = WRONG_S
        self.set(state="new" if self.s["available"] else "newest", reason="")

    def _bad(self, key: Optional[dict]) -> int:
        """이 파일로 몇 번 안 됐는지. 앱을 껐다 켜도 기억함."""
        try:
            d = json.loads((paths.data_dir() / "update.json").read_text(encoding="utf-8"))
            return int(d["n"]) if d["key"] == key else 0
        except (OSError, ValueError, KeyError, TypeError):
            return 0

    def _mark(self, key: Optional[dict], n: int) -> None:
        p = paths.data_dir() / "update.json"
        try:
            if n:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps({"key": key, "n": n}), encoding="utf-8")
            else:
                p.unlink(missing_ok=True)
        except OSError as e:
            log.info("업데이트 기록을 적지 못함: %s", e)

    def _repo(self) -> Optional[str]:
        """스스로 받아도 되는 저장소: 앱을 묶을 때 적은 것만. 설정에서 주소를 바꿨으면 받는 곳 페이지만 열어 줌."""
        m = API.fullmatch(_builtin().get("update_url", ""))
        return m[1] if m and self.setting("update_url") == m[0] else None

    async def check(self, quiet: bool = False) -> bool:
        """quiet: 저절로 하는 확인. 화면에 '확인하는 중'을 안 띄우고, 안 돼도 말하지 않음."""
        async with self._lock:
            return await self._check(quiet)

    async def _check(self, quiet: bool) -> bool:
        url = self.setting("update_url")
        idle = lambda: not self.working and not self.plan and self.s["state"] != "failed"      # noqa: E731  받는 중이거나 멈춘 까닭을 보여 주는 중이면 안 덮음
        if not url:
            if idle():
                self.set(state="new" if self.s["available"] else "off", reason="", auto=False)
            return True
        if quiet and time.time() < self._held:
            return False
        was = self.s["state"]
        if idle() and not quiet and was in ("off", "unknown", "newest"):
            self.set(state="checking", reason="")
        self._asked, self._fine = time.monotonic(), False
        try:
            found = await look(url)
        except Stop as e:
            self._held = getattr(e, "until", 0.0)
            if isinstance(e, Gone) and self.key and not self.working:      # 냈던 릴리스를 거둬들임
                await self._forget()
            if idle():
                if self.s["available"]:                      # 새 버전이 있는 건 이미 앎(칼리가 알려 줬거나 앞서 찾음)
                    self.set(state="new")
                elif not quiet:
                    self.set(state="unknown", reason=str(e))
                elif was != "unknown":                       # 눌러서 들은 까닭은 그대로 두고, 아니면 말없이 '업데이트 확인'으로
                    self.set(state="newest", reason="")
            return False
        self._fine = True
        if newer(found["latest"]):
            self.found = found
            self.s.update(available=True, latest=found["latest"], auto=bool(self._repo()), later=self.auto(),
                          download=found["download"] or self.s.get("download") or self.setting("download_url"))
            if self.key and not self.working and not self._same(found):      # 더 새 버전이 나왔거나 릴리스의 파일이 바뀜
                await self._forget()
        elif self.found or not self.s["available"]:
            self.found = None                                # 냈던 릴리스를 거둬들였으면 버튼도 다시 꺼짐
            if self.key and not self.working:
                await self._forget()
            self.s.update(available=False, auto=False)
        if idle():
            self.set(state="new" if self.s["available"] else "newest", reason="")
        else:
            self._tell()
        return True

    def _same(self, found: dict) -> bool:
        try:
            return key_of(found, self.key["repo"], self.key["url"]) == self.key
        except Stop:
            return False

    async def _forget(self) -> None:
        """받아 둔 것이나 멈춘 까닭이 이제 맞지 않음: 치우고 처음부터."""
        log.info("릴리스가 바뀌어서 받아 둔 것을 치움")
        await self._undo()
        self.s.update(state="new" if self.s["available"] else "newest", reason="")

    def told(self, latest: Optional[str], download: Optional[str]) -> None:
        """칼리가 알려 준 새 버전."""
        own = self.setting("download_url")               # 받는 곳은 앱에 적힌 것이 먼저
        self.s.update(available=True, download=own or (download if host_of(download or "", ("github.com",)) else None))
        if not self.found or newer(latest, self.found["latest"]):
            self.s["latest"] = latest
        if not self.working and not self.plan and self.s["state"] not in ("failed", "checking"):
            self.s["state"] = "new"
        if self.auto() and not self.found and str(latest) != self._told:      # 다음 차례를 기다리지 않고 바로 확인
            self._told = str(latest)
            self._wake.set()
        self._tell()

    # ---------------------------------------------------------------- 누르기
    async def press(self, confirmed: bool = False) -> dict:
        """버튼을 누름. {"open": True}면 받는 곳 페이지를 열어야 함."""
        if self.working:
            if self.hidden:                                  # 뒤에서 받던 것을 이어서 보여 주고, 다 되면 바로 바꿈
                behind = self._behind
                self._show()
                self.set(**{"state": "getting", "percent": 0, "reason": "", **behind})
            return {"ok": True}
        if self.plan:
            self.job = asyncio.create_task(self._guarded(self._go(confirmed)))
            return {"ok": True}
        st = self.s["state"]
        if not self.s["available"]:
            return await self._ask_now() if st in ("newest", "unknown", "failed") else {"ok": True}
        if not self.s["auto"]:
            if self.setting("update_url") and time.monotonic() - self._asked > PRESS_S:      # 칼리에게 먼저 들었을 때: 받을 파일이 있는지 한 번 봄
                self.set(state="checking")
                await self.check()
            if not self.s["auto"]:
                return {"ok": True, "open": True}
        self.job = asyncio.create_task(self._guarded(self._install()))
        return {"ok": True}

    async def _ask_now(self) -> dict:
        """'업데이트 확인'을 누름. 확인만 하고 바꾸지는 않음. said: newest(새 버전 없음) new unknown later(너무 자주 눌러서 안 물음)."""
        now, st = time.monotonic(), self.s["state"]
        if self._looking:
            return {"ok": True}
        if now - self._asked < PRESS_S and (self._fine or st == "unknown"):
            return {"ok": True, "said": st}
        self._presses = [t for t in self._presses if now - t < 3600]
        if len(self._presses) >= PRESS_MAX or time.time() < self._held:
            ago = int(now - self._asked) // 60
            return {"ok": True, "said": "later", "message": "조금 뒤에 다시 확인할 수 있어요." + (f" 마지막 확인: {f'{ago}분 전' if ago else '방금'}" if self._fine else "")}
        self._presses.append(now)
        self._looking = True
        try:
            if st == "failed":                               # 멈춘 까닭은 다시 확인하는 동안 덮어도 됨
                self.s["state"] = "unknown"
            await self.check()
        finally:
            self._looking = False
        if self.s["available"] and self.auto():              # 알아서 받아 두기가 켜져 있으면 뒤에서 받기 시작
            self._just = True
            self._wake.set()
        return {"ok": True, "said": self.s["state"]}

    async def _guarded(self, work) -> None:
        try:
            await work
        except asyncio.CancelledError:
            raise
        except (Stop, swap.Problem) as e:
            log.info("업데이트를 멈췄어요: %s", e)
            key = self.key
            await self._undo()
            self.key = key                                   # 이 파일이 바뀌면 다시 해 보려고
            if self.hidden:
                return self._quiet_fail(e)
            self.set(state="failed", reason=str(e))
        except Exception as e:
            log.exception("업데이트 오류")
            key = self.key
            await self._undo()
            self.key = key
            if self.hidden:
                return self._quiet_fail(e)
            self.set(state="failed", reason="뜻밖의 문제로 멈췄어요. 쓰던 앱은 그대로예요.")

    async def _undo(self) -> None:
        self.plan = self.key = None
        await asyncio.to_thread(swap.drain_log)
        await asyncio.to_thread(swap.sweep, 3)

    async def _install(self) -> None:
        why = await asyncio.to_thread(swap.blocked)          # 바꿀 수 없는 자리면 받기 전에 알림
        if why:
            raise Stop(why)
        self.set(state="getting", percent=0, reason="")
        self.key = None
        self.found = await look(self.setting("update_url"))   # 누른 때의 파일 정보로
        if not newer(self.found["latest"]):
            self.found = None
            self.s.update(available=False, auto=False)
            self._show()
            self.set(state="newest")
            return
        self.s.update(latest=self.found["latest"])
        f = pick(self.found, self._repo() or "")
        self.key = key_of(self.found, self._repo() or "", self.setting("update_url"))
        await asyncio.to_thread(swap.sweep, 3)
        if await self._few(f):
            return await self._placed(self.found["latest"])
        swap.need_space(f["size"], f["size"] * 4)
        self.set(state="getting", percent=0, reason="")
        zip_ = swap.home() / "karly.zip"
        await fetch(f, zip_, lambda n: self.set(percent=n), lambda: self.hidden or self.sharing())
        self._net_fails = 0
        await self.install_zip(zip_, self.found["latest"])

    async def _few(self, f: dict) -> bool:
        """바뀐 부분만 받아서 새 앱을 만들고 돌려 봄. 안 맞으면 False: 통째로 받으면 됨. 인터넷이 안 되는 것은 그대로 던짐."""
        root, table = swap.app_root(), swap.home() / "parts.json"
        name = (file_name() or "").removesuffix(".zip")
        if root is None or not any(x.get("name") == f"{name}.json" for x in self.found["files"]):
            return False
        gone, work = swap.Cancel(), None
        slow = lambda: self.hidden or self.sharing()                              # noqa: E731
        try:
            g = pick(self.found, self._repo() or "", f"{name}.json")
            if g["size"] > parts.MAX_TABLE:
                raise parts.Cannot("부품표가 너무 큼")
            await fetch(g, table, lambda n: None)
            t = parts.read(table.read_bytes(), self.found["latest"], f"{name}.zip", f["size"])
            work = asyncio.create_task(asyncio.to_thread(parts.plan, t, root))
            p = await asyncio.shield(work)
            size, whole = parts.total(p["get"]), sum(x[1] for x in t["files"])
            if size > f["size"] * 0.8:
                raise parts.Cannot("거의 다 바뀜")
            swap.need_space(size, whole)
            log.info("바뀐 부분만 받아요: %.1fMB (통째로는 %.0fMB), %d번에 나눠서", size / 1e6, f["size"] / 1e6, len(p["get"]))
            await fetch_spots(f, p["get"], swap.home() / "parts.bin", lambda n: self.set(percent=n), slow)
            self._net_fails = 0
            self.set(state="testing", reason="")
            work = asyncio.create_task(asyncio.to_thread(parts.build, t, root, p, swap.home() / "parts.bin", swap.home() / "made" / (FILE_NAME + (".app" if swap.MAC else "")), gone.is_set))
            await asyncio.shield(work)
            work = None
            await self._try(swap.home() / "made", self.found["latest"])
            return True
        except asyncio.CancelledError:
            gone.set()
            if work:
                await asyncio.gather(work, return_exceptions=True)
            raise
        except (Net, swap.NoRoom):
            raise
        except Exception as e:                               # 쓰던 앱은 그대로임. 통째로 받는 길로
            log.info("바뀐 부분만 받는 것이 안 돼서 통째로 받아요: %s %s", type(e).__name__, e)
            await asyncio.to_thread(swap.sweep, 3)
            return False

    async def install_zip(self, zip_: Path, version: str) -> None:
        """받아 둔 파일을 풀고, 돌려 보고, 바꿈."""
        await self._try(zip_, version)
        await self._placed(version)

    async def _try(self, zip_: Path, version: str) -> None:
        self.set(state="testing", reason="")
        stop = swap.Cancel()
        work = asyncio.create_task(asyncio.to_thread(swap.prepare, zip_, version, stop, self.start_args, self.key))
        try:
            self.plan = await asyncio.shield(work)
        except asyncio.CancelledError:
            stop.set()                                       # 앱을 끄는 중: 돌려 보던 새 앱도 끔
            await asyncio.gather(work, return_exceptions=True)
            raise

    async def _placed(self, version: str) -> None:
        """새 앱이 옆에 준비됐음: 바로 바꾸거나, 뒤에서 한 것이면 기다림."""
        if self.hidden:                                      # 뒤에서 한 것이면 여기까지. 다시 켜기를 누르거나 앱을 끌 때 바꿈
            self._show()
            self.set(state="ready", reason="", later=True)
            log.info("새 버전 %s을 받아 뒀어요", version)
            return
        await self._swap(False)

    async def _go(self, confirmed: bool) -> None:
        """받아 둔 새 버전으로 바꿈. 받아 둔 지 오래됐을 수 있어서 아직 그 파일이 맞는지 먼저 봄."""
        if self.key:
            try:
                found = await look(self.setting("update_url"))
            except Gone:
                self.s.update(available=False, auto=False)
                return await self._forget()
            except Stop:
                self.toast("인터넷을 확인하고 다시 눌러 주세요.")
                return
            if not newer(found["latest"]) or not self._same(found):
                await self._forget()
                return await self._install()
            why = await asyncio.to_thread(swap.blocked)
            if why:
                raise Stop(why)
        await self._swap(confirmed)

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
        if self.plan:                                        # 받아 둔 것이 아직 기다리는 중
            return
        if res and res.get("skip"):
            log.info("받아 둔 새 버전은 릴리스가 바뀌어서 버렸어요")
        elif res:
            log.info("업데이트 결과: %s", res)
            if res.get("ok"):
                self.toast(f"새 버전 {APP_VERSION}으로 바꿨어요.")
                await asyncio.to_thread(native.redraw, swap.app_root())
                log.info("업데이트를 마쳤어요: %s", APP_VERSION)
                self._mark(None, 0)
            else:
                if swap._read("plan.json").get("quiet"):      # 켜지지 않던 파일을 알아서 또 받지 않게
                    self.key = swap._read("plan.json").get("key")
                    self._mark(self.key, WRONG_MAX)
                self.set(state="failed", reason=str(res.get("reason") or "")[:200])
        await asyncio.to_thread(swap.drop_got)
        if not self.working and not self.plan and not await asyncio.to_thread(swap.sweep, 60 if res else 5):
            left = [p.name for p in swap.leftovers() if p != swap.home()]
            log.info("아직 못 지운 것: %s", left)
            if res and left:
                self.toast(f"옛 앱을 지우지 못했어요. '{left[0]}'을 휴지통에 넣어 주세요.")
