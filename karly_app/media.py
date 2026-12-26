"""곡 정보와 음원: 내 PC 파일(ffprobe)과 링크·검색(yt-dlp, 칼리와 같은 방식)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout, as_completed
from dataclasses import asdict, dataclass, field
from typing import Optional

from . import paths, search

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
    kind: str = "file"             # file | web
    page_url: str = ""             # 원래 링크(유튜브 등). 링크 복사와 칼리 이어받기에 씀
    fmt: str = ""                  # "FLAC · 24bit / 96kHz"
    hires: bool = False
    sample_rate: int = 0
    headers: dict = field(default_factory=dict)
    ready_at: float = 0.0          # 유튜브가 음원 주소를 열어 주는 시각. 그 전에 열면 403
    found_at: float = 0.0          # 음원 주소를 찾은 시각
    thumb: str = ""
    skips: list = field(default_factory=list)   # 건너뛸 구간 [(시작, 끝)] ms. 처음 틀 때 찾음(sponsor)
    cuts: list = field(default_factory=list)    # 음악이 아닌 구간을 아는 대로 전부. 건너뛰기를 꺼 두어도 가사 시간을 맞추는 데 씀
    skips_known: bool = False                   # cuts를 찾아봤음
    auto: bool = False             # 연관 재생이 붙인 곡
    cover: str = ""                # 저장해 둔 앨범 커버 이름(ImageCache). 없으면 색으로 그림
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    def public(self) -> dict:
        d = asdict(self)
        for k in ("headers", "ready_at", "found_at", "thumb", "cuts", "skips_known"):
            d.pop(k, None)
        if self.kind == "web":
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
                found.append({"path": full, "name": os.path.splitext(name)[0],
                              "folder": os.path.relpath(root, folder) if root != folder else ""})
                if len(found) >= limit:
                    return found
    return found


def _ydl_opts() -> dict:
    return {"format": "bestaudio/best", "quiet": True, "no_warnings": True, "noplaylist": True,
            "default_search": "ytsearch", "skip_download": True}


NOWAIT_CLIENTS = ("visionos", "ios_producer")     # 광고 대기가 없는 유튜브 방식(칼리 음악봇과 같은 목록)


def _opens(url: str, headers: dict) -> bool:
    """음원 주소가 지금 정말 열리는지. 앞부분만 물으면 막힌 주소도 열린 척해서, 전체를 청하고 바로 끊음."""
    req = urllib.request.Request(url, headers={**headers, "Range": "bytes=0-"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.status in (200, 206) and bool(r.read(1024))
    except Exception:
        return False


def _quick_info(page: str, abr: float, opts: dict, client: str) -> Optional[dict]:
    import yt_dlp
    try:
        with yt_dlp.YoutubeDL({**opts, "socket_timeout": 10,
                               "extractor_args": {"youtube": {"player_client": [client]}}}) as ydl:
            info = ydl.extract_info(page, download=False)
        ok = (info.get("url") and float(info.get("available_at") or 0) <= time.time()
              and float(info.get("abr") or abr or 0) >= abr * 0.75          # 음질이 많이 떨어지면 안 씀
              and _opens(info["url"], info.get("http_headers") or {}))
        return info if ok else None
    except Exception:
        return None


def skip_wait(info: dict, page: str, opts: dict) -> dict:
    """유튜브가 광고 길이만큼 막아 둔 주소면, 대기 없는 방식으로도 찾아서 정말 열리는 걸 먼저 씀.
    없으면 원래 주소를 그대로 돌려줌(열릴 때까지 기다렸다 틂)."""
    left = float(info.get("available_at") or 0) - time.time()
    if left <= 1.0 or "youtu" not in page:
        return info
    pool = ThreadPoolExecutor(len(NOWAIT_CLIENTS))
    try:
        jobs = [pool.submit(_quick_info, page, float(info.get("abr") or 0), opts, c) for c in NOWAIT_CLIENTS]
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


def from_web(query: str) -> Track:
    """유튜브 등 링크나 검색어 → 곡. 칼리처럼 yt-dlp로 음원 주소를 찾음. 검색어와 스포티파이 링크는 원곡을 골라서."""
    import yt_dlp
    if not search.is_link(query) or search.SPOTIFY.match(query):
        query = (search.spotify_query(query) if search.is_link(query) else None) or query
        try:
            query = search.find_song(query) or query
        except Exception:
            pass                            # 고르지 못하면 유튜브의 첫 결과(default_search)
    with yt_dlp.YoutubeDL(_ydl_opts()) as ydl:
        info = ydl.extract_info(query, download=False)
    if info.get("entries"):
        info = next(iter(info["entries"]))
    page = info.get("webpage_url") or info.get("original_url") or ""
    quick = skip_wait(info, page, _ydl_opts())
    if quick is not info:                   # 제목·앨범은 처음 찾은 것, 음원 주소만 바꿈
        info = {**info, **{k: quick.get(k) for k in ("url", "http_headers", "available_at", "abr", "acodec")}}
    return _track_from_info(info)


def _track_from_info(info: dict) -> Track:
    abr = info.get("abr")
    codec = (info.get("acodec") or "").split(".")[0].upper().replace("MP4A", "AAC")
    return Track(title=info.get("track") or info.get("title") or "제목 없음",
                 artist=info.get("artist") or info.get("uploader") or info.get("channel") or "",
                 album=info.get("album") or "",
                 duration_ms=int((info.get("duration") or 0) * 1000),
                 src=info.get("url") or "", kind="web",
                 page_url=info.get("webpage_url") or info.get("original_url") or "",
                 fmt=(codec or "스트리밍") + (f" · {int(abr)}kbps" if abr else ""),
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
    fresh = from_web(track.page_url)
    track.src, track.headers = fresh.src, fresh.headers
    if not track.fmt:                       # 목록에서 온 곡: 이제야 자세한 정보를 앎
        track.page_url = fresh.page_url or track.page_url      # 스포티파이 링크로 담은 곡은 여기서 유튜브 주소를 앎
        track.title, track.artist, track.album, track.fmt = fresh.title, fresh.artist, fresh.album, fresh.fmt
        track.duration_ms = fresh.duration_ms or track.duration_ms
        track.thumb = track.thumb or fresh.thumb
    track.ready_at, track.found_at = fresh.ready_at, fresh.found_at
    return track


def get_ready(track: Track, on_wait=None) -> Track:
    """바로 열 수 있는 음원 주소로 만듦. 유튜브는 갓 찾은 주소를 광고 길이만큼 403으로 막아서,
    yt-dlp가 알려 준 시각(available_at)까지 기다림(칼리 음악봇의 _ready_data와 같은 이유)."""
    refresh(track)
    left = wait_left(track)
    if left > 0.2:
        if on_wait:
            on_wait(left)
        time.sleep(left + 0.3)
    return track


def forget_address(track: Track) -> None:
    """이 음원 주소는 못 씀: 새로 넣은 곡처럼 주소, 요청 머리, 열리는 시각을 모두 처음부터 다시 찾게."""
    if track.kind == "web":
        track.src, track.headers, track.ready_at, track.found_at = "", {}, 0.0, 0.0


# 음원을 못 연 까닭. ffmpeg와 yt-dlp가 남긴 말에서 앞의 것부터 알아봄
_WHY = (("gone", r"\b(?:404|410)\b|Not Found|4XX|unavailable|private video|removed|terminated|no longer available|(?<!format is )not available|지워진|삭제"),
        ("refused", r"\b403\b|\b401\b|\b429\b|Forbidden|access denied|sign in to confirm|not a bot"),
        ("net", r"resolve|unreachable|timed? ?out|refused|reset|Input/output error|prematurely|Network|getaddrinfo|urlopen|5XX|\b50\d\b|TLS|SSL|End of file|Temporary failure|Connection"))
WHY_TEXT = {"gone": "이 영상은 지워졌거나 볼 수 없게 됐어요.", "refused": "유튜브가 이 곡의 음원을 열어 주지 않았어요.",
            "net": "인터넷이 끊겼거나 유튜브에 닿지 않아요. 연결을 확인하고 다시 눌러 주세요.", "other": "이 곡의 음원을 열지 못했어요."}


def why(text) -> str:
    """gone | refused | net | other"""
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

    def __init__(self, text: str):
        super().__init__(clean_error(text) or "까닭 모름")
        self.why = why(text)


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
        # 403은 갓 찾은 주소에서 잠깐 나는 경우가 많아서 0, 1, 3, 7초 뒤 다시 열어 봄
        args += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_on_http_error", "403,5xx", "-reconnect_delay_max", "8"]
        if track.headers:
            args += ["-headers", "".join(f"{k}: {v}\r\n" for k, v in track.headers.items())]
    return args + ["-i", track.src]


def link_for(track: Track, template: str = "") -> str:
    """링크 복사로 나가는 글. 링크 모양은 아직 안 정해서 설정(share_link_template)으로 바꿀 수 있게 둠."""
    line = f"{track.title}" + (f" · {track.artist}" if track.artist else "")
    url = track.page_url
    if template:
        return template.format(url=url or "", title=track.title, artist=track.artist)
    return f"{line}\n{url}" if url else line
