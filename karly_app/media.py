"""곡 정보와 음원: 내 PC 파일(ffprobe)과 링크·검색(yt-dlp, 칼리와 같은 방식)."""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout, as_completed, wait
from dataclasses import asdict, dataclass, field
from typing import NamedTuple, Optional

from . import paths, search, typed as typed_links
from .net import YTDLP, host_of, link_in
from .titles import joined

log = logging.getLogger("karly.media")

AUDIO_EXT = {".flac", ".wav", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".aiff", ".aif", ".alac", ".wma", ".dsf", ".ape"}
LENGTH_TOLERANCE_MS = 5000          # 칼리 접속구와 같은 기준


def tool(name: str) -> Optional[str]:
    """ffmpeg/ffprobe 찾기: 앱 안에 같이 넣은 것 먼저, 없으면 PC에 설치된 것."""
    exe = name + (".exe" if sys.platform == "win32" else "")
    bundled = paths.resource("bin", exe)
    if bundled.exists():
        return str(bundled)
    return shutil.which(name)


def _no_window() -> dict:
    if sys.platform == "win32":                 # Windows에서 검은 창이 뜨지 않게
        return {"creationflags": 0x08000000}
    return {}


@dataclass
class Track:
    title: str
    artist: str = ""
    album: str = ""
    duration_ms: int = 0
    src: str = ""                  # ffmpeg가 여는 것: 파일 경로나 음원 주소
    kind: str = "file"             # file | web | stream(같이 듣는 사람의 앱이 보내 주는 소리)
    page_url: str = ""             # 원래 링크(유튜브 등). 링크 복사와 칼리 이어받기에 씀
    fmt: str = ""                  # "FLAC · 24bit / 96kHz"
    hires: bool = False
    sample_rate: int = 0
    headers: dict = field(default_factory=dict)
    ready_at: float = 0.0          # 유튜브가 음원 주소를 열어 주는 시각. 그 전에 열면 403
    found_at: float = 0.0          # 음원 주소를 찾은 시각
    checked_at: float = 0.0        # 그 주소가 정말 열리는지 본 시각
    route: str = ""                # 그 주소를 찾은 루트(ROUTES)와 걸린 시간. 기록에만 씀
    find_s: float = 0.0
    thumb: str = ""
    skips: list = field(default_factory=list)   # 건너뛸 구간 [(시작, 끝)] ms. 처음 틀 때 찾음(sponsor)
    cuts: list = field(default_factory=list)    # 음악이 아닌 구간을 아는 대로 전부. 건너뛰기를 꺼 두어도 가사 시간을 맞추는 데 씀
    skips_known: bool = False                   # cuts를 찾아봤음
    auto: bool = False             # 연관 재생이 붙인 곡
    by: str = ""                   # 같이 듣는 친구가 신청한 곡이면 그 이름(wishes)
    by_id: str = ""                # 그 친구가 누구인지(손님들에게 대기열을 보여 줄 때. 이름은 칼리가 붙임)
    home: str = ""                 # 이 곡을 튼 플레이리스트(어디|번호). 분위기(moods)에만 씀
    cover: str = ""                # 저장해 둔 앨범 커버 이름(ImageCache). 없으면 색으로 그림
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def __setattr__(self, name: str, value) -> None:
        """맥에서 온 이름은 한글이 낱자로 풀려 있기도 해서, 어디서 넣든 모아 둠. 파일 경로(src)는 그대로."""
        object.__setattr__(self, name, joined(value) if name in ("title", "artist", "album") else value)

    def public(self) -> dict:
        d = asdict(self)
        for k in ("headers", "ready_at", "found_at", "checked_at", "thumb", "cuts", "skips_known"):
            d.pop(k, None)
        if self.kind != "file":
            d.pop("src", None)                   # 만료되는 음원 주소는 화면에 안 보냄
        return d


def probe_file(path: str) -> Track:
    ffprobe = tool("ffprobe")
    title = os.path.splitext(os.path.basename(path))[0]
    t = Track(title=title, src=path, kind="file")
    if not ffprobe:
        return t
    try:
        out = subprocess.run([ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                              "-select_streams", "a:0", path], capture_output=True, encoding="utf-8", errors="replace", timeout=20,
                             **_no_window()).stdout
        info = json.loads(out or "{}")
    except (subprocess.SubprocessError, ValueError, OSError):
        return t
    fmt = info.get("format", {})
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    st = (info.get("streams") or [{}])[0]
    tags.update({k.lower(): v for k, v in (st.get("tags") or {}).items() if k.lower() not in tags})
    t.title = tags.get("title") or title
    t.artist = tags.get("artist") or tags.get("album_artist") or ""
    t.album = tags.get("album") or ""
    try:
        t.duration_ms = int(float(fmt.get("duration") or st.get("duration") or 0) * 1000)
    except ValueError:
        pass
    codec = (st.get("codec_name") or "").upper()
    rate = int(st.get("sample_rate") or 0)
    bits = int(st.get("bits_per_raw_sample") or st.get("bits_per_sample") or 0)
    t.sample_rate = rate
    label = {"PCM_S16LE": "WAV", "PCM_S24LE": "WAV", "PCM_S32LE": "WAV", "MP3": "MP3", "AAC": "AAC"}.get(codec, codec)
    if label.startswith("PCM"):
        label = "WAV"
    t.fmt = label + (f" · {bits}bit / {rate / 1000:g}kHz" if bits and rate else (f" · {rate / 1000:g}kHz" if rate else ""))
    t.hires = (bits >= 24 or rate > 48000) and codec not in ("MP3", "AAC", "OPUS", "VORBIS")
    return t


def extract_cover(path: str, out: str, width: int = 600) -> bool:
    """음악 파일 속 그림(없으면 같은 폴더의 cover.jpg 같은 그림)을 JPG로 저장. width보다 넓으면 줄임."""
    ffmpeg = tool("ffmpeg")
    if not ffmpeg:
        return False
    folder = os.path.dirname(path)
    side = [os.path.join(folder, n) for n in ("cover.jpg", "cover.png", "folder.jpg", "folder.png", "Cover.jpg", "Folder.jpg")]
    for src in [path] + [p for p in side if os.path.isfile(p)][:1]:
        try:
            subprocess.run([ffmpeg, "-loglevel", "error", "-nostdin", "-y", "-i", src, "-map", "0:v:0", "-frames:v", "1",
                            "-vf", f"scale='min({width},iw)':-2", "-f", "mjpeg", out], capture_output=True, timeout=20, **_no_window())
        except (subprocess.SubprocessError, OSError):
            continue
        if os.path.exists(out) and os.path.getsize(out) > 0:
            return True
        if os.path.exists(out):
            os.remove(out)
    return False


def scan_folder(folder: str, limit: int = 3000) -> list[dict]:
    """내 음악 폴더의 음악 파일 목록(이름만, 빠르게). 곡 정보는 틀 때 읽음."""
    found = []
    for root, _dirs, files in os.walk(folder):
        for name in sorted(files):
            if os.path.splitext(name)[1].lower() in AUDIO_EXT:
                full = os.path.join(root, name)
                found.append({"path": full, "name": joined(os.path.splitext(name)[0]),
                              "folder": joined(os.path.relpath(root, folder)) if root != folder else ""})
                if len(found) >= limit:
                    return found
    return found


MUSIC_SITES = ("youtube.com", "youtu.be", "soundcloud.com")
READERS = [r"youtube(:.+)?", r"soundcloud(:.+)?"]               # yt-dlp에서 그 두 곳만 읽는 것
NOT_FOUND, NOT_MINE = "이 링크에서는 음원을 찾지 못했어요.", "다른 곳의 링크라서 직접 붙여넣어야 열 수 있어요."


class Door(NamedTuple):
    """yt-dlp에 넘길 것. tight: 아는 사이트를 읽는 것만 씀. home: 직접 넣은 집 안 음악 서버라 집 안 주소도 엶."""
    page: str
    tight: bool = True
    home: bool = False


def _door(query: str, typed: bool = False) -> Door:
    """링크나 검색어를 열어도 되는지, 어떻게 열지를 정하는 단 한 곳. 안 되면 예외.
    typed는 이 PC의 사람이 직접 넣은 것. 그 밖의 것(목록, 같이 듣기, 다른 사람의 곡)은 아는 사이트가 확실할 때만 엶."""
    page = link_in(query, MUSIC_SITES)
    if page:
        return Door(page)
    if not search.is_link(query):
        return Door(query, False) if typed else Door("ytsearch1:" + query)
    if typed or typed_links.has(query):
        named = urllib.parse.unquote(re.split(r"[/?#]", query.strip().split("://", 1)[1], maxsplit=1)[0]).lower()
        if any(site in unicodedata.normalize("NFKC", named).replace("\u3002", ".") for site in MUSIC_SITES):       # 그 사이트인 척하지만 확실하지 않음
            raise ValueError(NOT_FOUND)
        return Door(query, False, at_home(query))
    raise AudioError(NOT_MINE, tried=True)


def _ydl_opts(door: Door = Door("", False)) -> dict:
    opts = {"format": "bestaudio/best", "quiet": True, "no_warnings": True, "noplaylist": True,
            "default_search": "ytsearch", "skip_download": True, **YTDLP}
    return {**opts, "allowed_extractors": READERS} if door.tight else opts


SOUND_HOSTS = ("googlevideo.com", "youtube.com", "sndcdn.com", "soundcloud.com", "soundcloud.cloud")


def _within(host: str, sites: tuple) -> bool:
    return any(host == s or host.endswith("." + s) for s in sites)


def at_home(url: str) -> bool:
    """내 PC나 집 안 네트워크의 주소인지. 이름을 못 찾으면 아니라고 봄(어차피 안 열림)."""
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower().rstrip(".")
        if _within(host, SOUND_HOSTS):
            return False
        return any(not ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM))
    except (OSError, ValueError, UnicodeError):
        return False


HOME = "집 안 주소로 넘김"


class _Home(ValueError):
    pass


class _Hops(urllib.request.HTTPRedirectHandler):
    """바깥 주소가 집 안 주소로 넘기면 따라가지 않음."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if at_home(newurl) and not at_home(req.full_url):
            raise _Home(HOME)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _long(page: str) -> str:
    """사운드클라우드의 짧은 링크(on.soundcloud.com) → 곡 링크. 사운드클라우드 안에서만 따라감."""
    for _ in range(3):
        if host_of(page) != "on.soundcloud.com":
            break
        try:
            with urllib.request.build_opener(_Stay).open(urllib.request.Request(page, method="HEAD", headers={"User-Agent": "Mozilla/5.0"}), timeout=8):
                return page
        except urllib.error.HTTPError as e:
            to = urllib.parse.urljoin(page, e.headers.get("Location") or "") if e.code in (301, 302, 303, 307, 308) else ""
        page = link_in(to, ("soundcloud.com",))
        if not page:
            raise ValueError(NOT_FOUND)
    return page


def _read(door: Door, opts: dict) -> dict:
    """yt-dlp로 읽기. 소리 주소가 집 안이면, 집 안 주소를 직접 넣은 때가 아니면 안 씀."""
    import yt_dlp
    page = _long(door.page) if door.tight else door.page
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(page, download=False)
    if info.get("entries") and not opts.get("extract_flat"):
        info = next(iter(info["entries"]))
    if not door.home and at_home(str(info.get("url") or "")):
        raise ValueError(NOT_FOUND)
    return info


NOWAIT_CLIENTS = ("visionos", "ios_producer")     # 광고 대기가 없는 유튜브 방식(칼리 음악봇과 같은 목록)


# 유튜브에 주소를 물어보는 길. 설정의 yt_route. 어느 것이든 거절당하면 _find_other가 두 방식으로 다시 찾음
ROUTES = ("1", "2", "3")            # 1: yt-dlp의 기본 방식(visionos, Opus) 먼저 | 2: ios_producer(AAC) 먼저 | 3: 둘을 한꺼번에 물어 먼저 열리는 것
_route = {"now": "1"}


def set_route(value) -> str:
    """모르는 값(다른 버전이 남긴 설정)은 루트 1."""
    _route["now"] = str(value) if str(value) in ROUTES else "1"
    return _route["now"]


def _way(way: str) -> dict:
    return {"extractor_args": {"youtube": {"player_client": [way]}}} if way else {}


def _refusal(url: str, headers: dict) -> str:
    """음원 주소가 지금 정말 열리는지. 열리면 빈 글, 아니면 'HTTP 403' 같은 까닭.
    유튜브가 앞 1MB만 열어 주는 주소도 있어서, 앞부분만 물으면 열린 척함. ffmpeg처럼 전체를 청하고 바로 끊음."""
    try:
        req = urllib.request.Request(url, headers={**headers, "Range": "bytes=0-"})
        with urllib.request.build_opener(_Hops).open(req, timeout=8) as r:
            return "" if r.read(1024) else "빈 답"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}"
    except _Home:
        return HOME
    except Exception as e:
        return f"{type(e).__name__} {clean_error(e, 80)}"


def _opens(url: str, headers: dict) -> bool:
    return not _refusal(url, headers)


def _quick_info(door: Door, abr: float, opts: dict, client: str) -> Optional[dict]:
    try:
        info = _read(door, {**opts, "socket_timeout": 10, **_way(client)})
        ok = (info.get("url") and float(info.get("available_at") or 0) <= time.time()
              and float(info.get("abr") or abr or 0) >= abr * 0.75          # 음질이 많이 떨어지면 안 씀
              and _opens(info["url"], info.get("http_headers") or {}))
        return info if ok else None
    except Exception:
        return None


def skip_wait(info: dict, door: Door) -> dict:
    """유튜브가 광고 길이만큼 막아 둔 주소면, 대기 없는 방식으로도 찾아서 정말 열리는 걸 먼저 씀.
    없으면 원래 주소를 그대로 돌려줌(열릴 때까지 기다렸다 틂)."""
    left = float(info.get("available_at") or 0) - time.time()
    if left <= 1.0 or not host_of(door.page, MUSIC_SITES[:2]):
        return info
    pool = ThreadPoolExecutor(len(NOWAIT_CLIENTS))
    try:
        jobs = [pool.submit(_quick_info, door, float(info.get("abr") or 0), _ydl_opts(door), c) for c in NOWAIT_CLIENTS]
        for job in as_completed(jobs, timeout=min(left, 60)):
            if job.result():
                return job.result()
    except FuturesTimeout:
        pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return info


YT_LINK = re.compile(r"(?:youtube\.com/(?:watch\?(?:[^#\s]*&)?v=|shorts/|live/|embed/)|youtu\.be/)([\w-]{11})(?![\w-])")


def video_id(url: str) -> str:
    """유튜브 링크의 영상 ID. 유튜브가 아니면 빈 글."""
    m = YT_LINK.search(url or "")
    return m[1] if m else ""


def _tell(route: str, said: str, url: str, seconds: float) -> None:
    """처음 찾은 주소가 열렸는지 한 곡에 한 줄(루트 3은 방식마다 한 줄). 루트끼리 견줄 수 있게 열린 것도 남김. 주소는 안 남김."""
    log.info("유튜브 루트 %s: %s (%s), %.1f초", route, "열림" if not said else f"거절당함 {said}" if said in REFUSED else f"열어 보지 못함 {said}", _about(url), seconds)


def _ask(door: Door, way: str = "") -> dict:
    info = _read(door, {**_ydl_opts(door), **_way(way)})
    if way and not str(info.get("url") or "").startswith(("https://", "http://")):
        raise ValueError("음원 주소를 안 줌")
    return info


# ios_producer가 주소를 주면서도 막힌 곡이라고 적어 준 것 → 기본 방식이 그런 곡에 하는 말. 비었거나 모르는 값은 보통 곡
_CLOSED = {"private": "Private video", "premium_only": "Music Premium members only", "subscriber_only": "Join this channel to get access to members-only content",
           "needs_auth": "Sign in to confirm your age"}


def _closed(info: dict) -> str:
    """나이, 로그인, 회원, 결제로 막힌 곡이면 그 까닭. yt-dlp가 영상 페이지에서 읽은 것이라 지역 때문에 막힌 것은 여기서 모름."""
    age = info.get("age_limit")
    if isinstance(age, (int, float)) and age >= 18:
        return _CLOSED["needs_auth"]
    return _CLOSED.get(str(info.get("availability") or ""), "")


def _ask_both(door: Door) -> tuple[dict, bool]:
    """루트 3: 두 방식에 한꺼번에 묻고 먼저 열리는 것을 씀. (찾은 것, 열어 봤는지). 둘 다 안 열리면 기본 방식 것을 그대로(get_ready가 다시 찾음)."""
    stop, began, spare = threading.Event(), time.monotonic(), None

    def one(way: str) -> tuple[dict, str]:
        info = _ask(door, way)
        if way and _closed(info):                           # 여기 것은 안 쓰고, 같이 물은 기본 방식의 답을 따름
            raise ValueError(_closed(info))
        left = float(info.get("available_at") or 0) - time.time()
        if stop.is_set() or (left > 0.2 and stop.wait(min(left, WAIT_MAX_S) + 0.3)):
            return info, "늦음"
        said = _refusal(info["url"], info.get("http_headers") or {}) if info.get("url") else "음원 주소를 안 줌"
        if not stop.is_set():
            _tell("3", said, info.get("url") or "", time.monotonic() - began)
        return info, said
    pool = ThreadPoolExecutor(2)
    try:
        jobs = [pool.submit(one, w) for w in ("", "ios_producer")]
        for job in as_completed(jobs):
            e = job.exception()
            if e:
                log.info("유튜브 루트 3: %s 방식은 안 됨: %s", "기본" if job is jobs[0] else "ios_producer", clean_error(e))
                if job is jobs[0] and _is_shut(e):          # 유튜브가 안 보여 주는 곡: 다른 방식으로 돌아가지 않음
                    raise e
                continue
            info, said = job.result()
            if not said:
                return info, True
            if spare is None or job is jobs[0]:
                spare = info
        if spare is None:
            raise jobs[0].exception()
        return spare, False
    finally:
        stop.set()
        pool.shutdown(wait=False, cancel_futures=True)


def from_web(query: str, typed: bool = True) -> Track:
    """유튜브 등 링크나 검색어 → 곡. typed: 이 PC의 사람이 직접 넣은 것(_door). 칼리처럼 yt-dlp로 음원 주소를 찾음. 검색어와 스포티파이 링크는 원곡을 골라서."""
    typed_link = query if typed and search.is_link(query) else ""
    if not link_in(query, MUSIC_SITES) and (not search.is_link(query) or search.SPOTIFY.match(query)):
        if search.is_link(query):
            query, typed = search.spotify_query(query) or "", False        # 여기부터는 그 페이지가 적어 준 글
        try:
            query = search.find_song(query) or query
        except Exception:
            pass                            # 고르지 못하면 유튜브의 첫 결과(default_search)
    door = _door(query, typed)
    route, began = _route["now"], time.monotonic()
    if route == "3" and video_id(query):
        info, opened = _ask_both(door)
    else:
        info = None
        if route == "2" and (video_id(query) or not search.is_link(query)):
            try:
                info = _ask(door, "ios_producer")
            except Exception as e:          # 못 보는 곡인지도 기본 방식의 답으로 앎
                log.info("유튜브 루트 2: ios_producer 방식은 안 됨: %s. 기본 방식으로", clean_error(e))
            if info and _closed(info):      # 루트 1에서처럼 틀지 않음. 다시 묻지도 않음
                log.info("유튜브 루트 2: 막힌 곡이라고 적혀 있어서 안 틂: %s", _closed(info))
                raise AudioError(_closed(info), tried=True)
        info = info or _ask(door)
        page = link_in(info.get("webpage_url") or info.get("original_url") or "", MUSIC_SITES)
        quick = skip_wait(info, Door(page)) if page else info
        opened = quick is not info          # 대기 없는 방식으로 찾은 것은 열어 본 것
        if opened:                          # 제목·앨범은 처음 찾은 것, 음원 주소만 바꿈
            info = {**info, **{k: quick.get(k) for k in ("url", "http_headers", "available_at", "abr", "acodec")}}
            _tell(route, "", info["url"], time.monotonic() - began)
    t = _track_from_info(info)
    t.checked_at = t.found_at if opened else 0.0
    t.route, t.find_s = route, time.monotonic() - began
    if typed_link and not door.tight and (door.home or not at_home(t.page_url)):
        typed_links.add(typed_link, t.page_url)
    return t


def _fmt(info: dict) -> str:
    codec, abr = (info.get("acodec") or "").split(".")[0].upper().replace("MP4A", "AAC"), info.get("abr")
    return (codec or "스트리밍") + (f" · {int(abr)}kbps" if abr else "")


def _track_from_info(info: dict) -> Track:
    if info.get("url") and not str(info["url"]).startswith(("https://", "http://")):      # 이상한 페이지가 이 PC의 파일을 가리키는 것
        raise ValueError(NOT_FOUND)
    return Track(title=info.get("track") or info.get("title") or "제목 없음",
                 artist=info.get("artist") or info.get("uploader") or info.get("channel") or "",
                 album=info.get("album") or "",
                 duration_ms=int((info.get("duration") or 0) * 1000),
                 src=info.get("url") or "", kind="web",
                 page_url=info.get("webpage_url") or info.get("original_url") or "",
                 fmt=_fmt(info),
                 headers=dict(info.get("http_headers") or {}),
                 ready_at=float(info.get("available_at") or 0), found_at=time.time(),
                 thumb=info.get("thumbnail") or "")


YT_THUMB = re.compile(r"^https://i\d?\.ytimg\.com/vi(?:_webp)?/([\w-]{11})/(\w+)")


def cover_urls(thumb: str) -> list[str]:
    """커버로 받아 볼 주소를 좋은 것부터. 유튜브의 4:3 그림(hqdefault, sddefault)은 위아래 검은 띠가 그림 안에
    그려져 있어서, 띠가 없는 16:9 그림을 먼저 받아 봄(영상에 따라 없으면 다음 것)."""
    if not thumb:
        return []
    m = YT_THUMB.match(thumb)
    if not m:
        return [thumb]
    base = f"https://i.ytimg.com/vi/{m[1]}/"
    wide = m[2].startswith(("maxres", "hq720")) or "sqp=" in thumb
    return list(dict.fromkeys(([thumb] if wide else []) + [base + "maxresdefault.jpg", base + "hq720.jpg", thumb, base + "hqdefault.jpg"]))


FRESH_S = 30 * 60                   # 찾은 지 이만큼 안 됐으면 같은 주소를 다시 씀(유튜브 주소는 몇 시간 감)


WAIT_MAX_S = 60                     # 칼리 음악봇(AVAILABLE_WAIT_MAX)과 같은 상한


def wait_left(track: Track) -> float:
    return min(max(0.0, track.ready_at - time.time()), WAIT_MAX_S) if track.kind == "web" else 0.0


def is_fresh(track: Track) -> bool:
    return bool(track.src) and time.time() - track.found_at < FRESH_S


def refresh(track: Track) -> Track:
    """음원 주소는 몇 시간 뒤 만료되므로 오래됐으면 틀기 직전에 다시 찾음."""
    if track.kind != "web" or not track.page_url or is_fresh(track):
        return track
    fresh = from_web(track.page_url, False)
    track.src, track.headers = fresh.src, fresh.headers
    if not track.fmt:                       # 목록에서 온 곡: 이제야 자세한 정보를 앎
        track.page_url = fresh.page_url or track.page_url      # 스포티파이 링크로 담은 곡은 여기서 유튜브 주소를 앎
        track.title, track.artist, track.album = fresh.title, fresh.artist, fresh.album
        track.duration_ms = fresh.duration_ms or track.duration_ms
        track.thumb = track.thumb or fresh.thumb
    track.fmt, track.route, track.find_s = fresh.fmt, fresh.route, fresh.find_s      # 루트를 바꾸면 음질도 달라짐
    track.ready_at, track.found_at, track.checked_at = fresh.ready_at, fresh.found_at, fresh.checked_at
    return track


def is_sure(track: Track) -> bool:
    """미리 준비가 끝난 곡: 주소가 새것이고, 정말 열리는 것까지 봤음."""
    return track.kind != "web" or (is_fresh(track) and track.checked_at >= track.found_at and not wait_left(track))


def get_ready(track: Track, on_wait=None) -> Track:
    """바로 열 수 있는 음원 주소로 만듦. 유튜브는 갓 찾은 주소를 광고 길이만큼 403으로 막아서,
    yt-dlp가 알려 준 시각(available_at)까지 기다림(칼리 음악봇의 _ready_data와 같은 이유).
    그 뒤 정말 열리는지 보고, 거절하면 다른 주소와 다른 방식으로 찾음. 끝내 안 되면 AudioError.
    on_wait(초): 기다리는 중. 0이면 거절당해서 다시 찾는 중."""
    if track.kind != "web":
        return track
    with track.__dict__.setdefault("_finding", threading.Lock()):       # 미리 찾는 중이면 그 답을 기다림(두 번 묻지 않게)
        refresh(track)
        left = wait_left(track)
        if left > 0.2:
            if on_wait:
                on_wait(left)
            time.sleep(left + 0.3)
        if not track.src or time.time() - track.checked_at < CHECKED_S or (time.time() < _trust["until"] and host_of(track.page_url, MUSIC_SITES)):
            track.checked_at = max(track.checked_at, track.found_at)
            return track
        first, began = track.checked_at < track.found_at, time.monotonic()
        said = _refusal(track.src, track.headers)
        for _ in range(2 if left > 0.2 else 0):                         # 광고 시간은 1~2초쯤 어긋나기도 함
            if said not in REFUSED:
                break
            time.sleep(1.5)
            said = _refusal(track.src, track.headers)
        if first and track.route in ("1", "2") and video_id(track.page_url):      # 루트 3은 찾으면서 남겼음
            _tell(track.route, said, track.src, track.find_s + time.monotonic() - began)
        if said == HOME:
            raise AudioError(NOT_FOUND, tried=True)
        if said in REFUSED:
            if on_wait:
                on_wait(0.0)
            _find_other(track, said)
        elif said:                                                      # 인터넷 문제 같은 것: 여기서 판단하지 않고 틀어 보고 앎
            log.info("음원 주소를 미리 열어 보지 못함: %s", said)
        track.checked_at = time.time()
    return track


# ---- 유튜브가 거절한 주소. 2026년 가을부터 자바스크립트 없이 쓰는 방식(visionos)의 주소 가운데 일부가 거절당함(yt-dlp 이슈 18323).
# 방식 전체가 아니라 그 주소 하나만 그래서 다시 찾으면 거의 열림. 로그인, 나이, 지역 때문에 못 보는 곡은 여기서 돌아가지 않음
REFUSED = ("HTTP 401", "HTTP 403")
CHECKED_S = 30                      # 방금 열어 본 주소는 또 안 봄
OTHER_WAYS = (("", 3), ("ios_producer", 2))     # (yt-dlp 방식, 찾아 볼 횟수). 빈 글은 yt-dlp의 기본 방식
OTHER_MAX_S = 25                    # 다시 찾는 데 쓰는 시간의 끝
BETTER_S = 0.7                      # 다른 방식이 먼저 열려도 음질이 조금 나은 기본 방식을 이만큼 더 기다림
_SHUT = re.compile(r"\bcountr|\bregion|\bage\b|sign in|log ?in|join this|members|premium|payment", re.I)
_trust = {"until": 0.0}             # 미리 열어 보기가 틀렸을 때(거절이라는데 실제로는 틀림) 이때까지 안 봄


def _is_shut(e) -> bool:
    """지워졌거나 로그인, 나이, 지역 때문에 막힌 곡."""
    return why(e) in ("gone", "refused") or bool(_SHUT.search(str(e)))


class _NoWay(Exception):
    """이 방식으로 찾은 주소는 모두 거절당함."""


def _about(url: str) -> str:
    """기록에 남길 주소의 종류. 주소와 IP는 안 남김."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    client, itag, ip = (re.sub(r"[^\w:.]", "", (q.get(k) or [""])[0])[:40] for k in ("c", "itag", "ip"))
    return f"{client.lower()[:20] or '?'} {itag[:5]}" + ((" IPv6" if ":" in ip else " IPv4") if ip else "")


def _find_way(door: Door, way: str, tries: int, stop: threading.Event) -> dict:
    """한 방식으로 주소를 찾아 정말 열리는 것만 돌려줌."""
    opts = {**_ydl_opts(door), "socket_timeout": 10, **_way(way)}
    for n in range(tries):
        if stop.is_set():
            break
        info = _read(door, opts)
        if not str(info.get("url") or "").startswith(("https://", "http://")):
            raise ValueError("음원 주소를 안 줌")
        left = float(info.get("available_at") or 0) - time.time()
        if left > 0.2 and stop.wait(min(left, WAIT_MAX_S) + 0.3):
            break
        said = _refusal(info["url"], info.get("http_headers") or {})
        if not stop.is_set():
            log.info("다시 찾기: %s 방식 %d번째 (%s): %s", way or "기본", n + 1, _about(info["url"]), said or "열림")
        if said == HOME:
            raise ValueError(NOT_FOUND)
        if said not in REFUSED:
            return info
    raise _NoWay()


def _find_other(track: Track, said: str) -> None:
    """거절당한 주소 대신 정말 열리는 것을 여러 방식으로 한꺼번에 찾아 곡에 넣음."""
    import yt_dlp
    log.warning("유튜브가 음원 주소를 거절함: %s (%s), 찾은 지 %d초, yt-dlp %s, 루트 %s. 다른 방법으로 다시 찾음", said, _about(track.src),
                time.time() - track.found_at, getattr(getattr(yt_dlp, "version", None), "__version__", "?"), track.route or "?")
    page, stop, began, got, errors = track.page_url, threading.Event(), time.monotonic(), None, []
    ways = OTHER_WAYS if video_id(page) else OTHER_WAYS[:1]
    if _about(track.src).startswith("ios"):                        # 루트 2: 처음 것이 다른 방식이었으니 기본 방식은 한 번 더. 어느 루트든 기본 방식을 네 번까지
        ways = tuple((w, n if w else n + 1) for w, n in ways)
    pool = ThreadPoolExecutor(len(ways)) if page else None
    try:
        jobs = [pool.submit(_find_way, _door(page), *w, stop) for w in ways] if pool else []
        for job in as_completed(jobs, timeout=OTHER_MAX_S):
            if job is not jobs[0] and not job.exception():
                wait(jobs[:1], timeout=BETTER_S)
            bad = jobs[0].exception() if jobs[0].done() else None
            if bad and _is_shut(bad):                # 돌아가지 않음
                raise AudioError(str(bad), tried=True)
            good = next((j for j in jobs if j.done() and not j.exception()), None)
            if good:
                got = good.result()
                break
            errors.append(job.exception())
            if not isinstance(job.exception(), _NoWay):
                log.info("다시 찾기: %s 방식은 안 됨: %s", ways[jobs.index(job)][0] or "기본", clean_error(job.exception()))
    except FuturesTimeout:
        log.info("다시 찾기: %d초가 지나 그만둠", OTHER_MAX_S)
    finally:
        stop.set()
        if pool:
            pool.shutdown(wait=False, cancel_futures=True)
    if got:
        track.src, track.headers, track.fmt = got["url"], dict(got.get("http_headers") or {}), _fmt(got)
        track.ready_at, track.found_at = float(got.get("available_at") or 0), time.time()
        log.info("다시 찾은 주소로 틂: 루트 %s, %s, %s, %.1f초 걸림", track.route or "?", _about(track.src), track.fmt, time.monotonic() - began)
    elif not _refusal(track.src, track.headers):    # 처음 주소가 그새 열림(광고 시간이 알려진 것보다 길었음)
        log.info("처음 주소가 %.1f초 뒤에 열림", time.monotonic() - began)
    elif _really_opens(track):                      # 열어 보기가 틀렸음: 노래가 먼저라 한동안 그냥 틂
        _trust["until"] = time.time() + 6 * 3600
        log.warning("거절당했다던 주소가 실제로는 열림: 6시간 동안 미리 열어 보지 않음")
    else:
        log.info("다시 찾아도 못 엶: 루트 %s, %.1f초 걸림", track.route or "?", time.monotonic() - began)
        net = next((e for e in errors if why(e) == "net"), None) if not any(isinstance(e, _NoWay) for e in errors) else None
        raise AudioError(str(net) if net else f"{said}, 다른 방법으로도 못 찾음", tried=True)


def _really_opens(track: Track) -> bool:
    """ffmpeg로 직접 열어 소리가 나오는지(아주 조금만)."""
    try:
        r = subprocess.run([tool("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", *ffmpeg_input_args(track, 0), "-map", "0:a:0", "-t", "0.1",
                            "-f", "s16le", "pipe:1"], capture_output=True, timeout=8, **_no_window())
        return bool(r.stdout)
    except (subprocess.SubprocessError, OSError):
        return False


def forget_address(track: Track) -> None:
    """이 음원 주소는 못 씀: 새로 넣은 곡처럼 주소, 요청 머리, 열리는 시각을 모두 처음부터 다시 찾게."""
    if track.kind == "web":
        track.src, track.headers, track.ready_at, track.found_at, track.checked_at = "", {}, 0.0, 0.0, 0.0


# 음원을 못 연 까닭. ffmpeg와 yt-dlp가 남긴 말에서 앞의 것부터 알아봄
_WHY = (("mine", r"직접 붙여넣어야"), ("gone", r"\b(?:404|410)\b|Not Found|4XX|unavailable|private video|removed|terminated|no longer available|(?<!format is )not available|지워진|삭제"),
        ("refused", r"\b403\b|\b401\b|\b429\b|Forbidden|access denied|sign in to confirm|not a bot"),
        ("net", r"resolve|unreachable|timed? ?out|refused|reset|Input/output error|prematurely|Network|getaddrinfo|urlopen|5XX|\b50\d\b|TLS|SSL|End of file|Temporary failure|Connection"))
WHY_TEXT = {"mine": NOT_MINE, "gone": "이 영상은 지워졌거나 볼 수 없게 됐어요.", "refused": "유튜브가 이 곡의 음원을 열어 주지 않았어요.",
            "lost": "파일이 없어졌거나 다른 곳으로 옮겨졌어요.",
            "net": "인터넷이 끊겼거나 유튜브에 닿지 않아요. 연결을 확인하고 다시 눌러 주세요.", "other": "이 곡의 음원을 열지 못했어요."}


def why(text) -> str:
    """mine | gone | refused | net | other"""
    return next((name for name, pat in _WHY if re.search(pat, str(text), re.I)), "other")


def clean_error(text, limit: int = 200) -> str:
    """기록에 남길 오류 글: 주소, 파일 경로, 긴 암호 같은 글자는 뺌(음원 주소에는 이 PC의 IP와 열쇠가 들어 있음)."""
    s = re.sub(r"\w+://\S+", "<주소>", str(text))
    s = re.sub(r"(?i)[\w.-]+\.(?:googlevideo|youtube)\.com\S*", "<주소>", s)
    s = re.sub(r"(?:[A-Za-z]:\\|(?<![\w/<])/)[^\n:'\"]+", "<파일>", s)
    s = re.sub(r"\[[^\]\n]* @ 0x[0-9a-f]+\]\s*", "", s)
    s = re.sub(r"[\w%=&.+-]{40,}", "…", s)
    lines = list(dict.fromkeys(x.strip() for x in s.splitlines() if x.strip()))
    return " / ".join(lines)[:limit]


class AudioError(RuntimeError):
    """음원을 못 열었거나 도중에 끊김. 글에는 주소가 없음(clean_error)."""

    def __init__(self, text: str, tried: bool = False):
        super().__init__(clean_error(text) or "까닭 모름")
        self.why = why(text)
        self.tried = tried                  # 다른 방법까지 다 해 봤음: 또 되풀이하지 않음


def find_fallback(track: Track) -> Optional[str]:
    """내 PC에만 있는 곡의 대체 링크: 같은 곡을 찾아 길이가 5초 안쪽인 것만 씀."""
    if not track.title:
        return None
    try:
        import yt_dlp
        q = f"ytsearch5:{track.artist} {track.title}".strip()
        with yt_dlp.YoutubeDL({**_ydl_opts(), "extract_flat": True}) as ydl:
            info = ydl.extract_info(q, download=False)
    except Exception:
        return None
    for e in info.get("entries") or []:
        dur = int((e.get("duration") or 0) * 1000)
        url = e.get("url") or e.get("webpage_url")
        if url and dur and (not track.duration_ms or abs(dur - track.duration_ms) <= LENGTH_TOLERANCE_MS):
            return url if url.startswith("https://") else f"https://www.youtube.com/watch?v={e.get('id')}"
    return None


def fade_ms(seconds: int, track: Track, nxt: Optional[Track] = None, speed: float = 1.0) -> int:
    """곡이 저절로 넘어갈 때 겹칠 길이(실제 시간). 길이를 모르는 곡은 0, 짧은 곡은 그 곡의 4분의 1까지(음악봇과 같은 규칙)."""
    if track.duration_ms <= 0:
        return 0
    short = min(t.duration_ms for t in (track, nxt) if t and t.duration_ms > 0)
    return min(max(0, int(seconds)) * 1000, int(short / speed) // 4)


def ffmpeg_input_args(track: Track, start_s: float) -> list[str]:
    args = ["-ss", f"{max(0.0, start_s):.3f}"]
    if track.kind == "web":
        # 403은 여기서 되풀이하지 않음: 같은 주소는 다시 물어도 거절당해 11초 동안 조용하기만 함. 새 주소를 찾는 게 빠름(get_ready)
        if track.src.startswith("http"):                 # 재생 목록 안에 적힌 이 PC의 파일까지 따라가지 않게
            args += ["-protocol_whitelist", "http,https,tls,tcp,crypto,httpproxy"]
        args += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_on_http_error", "5xx", "-reconnect_delay_max", "8"]
        if track.headers:
            args += ["-headers", "".join(f"{k}: {v}\r\n" for k, v in track.headers.items() if not re.search(r"[\r\n]", f"{k}{v}"))]
    return args + ["-i", track.src]


def link_for(track: Track, template: str = "") -> str:
    """링크 복사로 나가는 글. 링크 모양은 아직 안 정해서 설정(share_link_template)으로 바꿀 수 있게 둠."""
    line = f"{track.title}" + (f" · {track.artist}" if track.artist else "")
    url = track.page_url
    if template:
        return template.format(url=url or "", title=track.title, artist=track.artist)
    return f"{line}\n{url}" if url else line
