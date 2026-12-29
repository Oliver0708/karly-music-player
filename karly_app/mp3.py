"""지금 듣는 링크 곡을 MP3 파일로 저장. 처음에는 꺼져 있고 설정에서 켜야 보입니다.

이 기능은 이 파일 하나에 모여 있습니다. 앱에서 빼려면 이 파일만 지우면 됩니다(다른 곳은 파일이 없으면 버튼을 숨김).
저장한 MP3는 사용자의 파일이라 앱을 지울 때 지우지 않습니다. 받는 동안 쓰는 임시 파일은 캐시에 두고 바로 지웁니다.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Callable, Optional

from . import paths
from .names import LATIN
from .media import Track, _door, _no_window, _ydl_opts, at_home, tool

QUALITY = ["-c:a", "libmp3lame", "-q:a", "0"]        # 유튜브 음원(약 130kbps)보다 넉넉한 가변 음질
MAX_MS = 3 * 3600 * 1000
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


class Stopped(Exception):
    pass


def can_encode() -> bool:
    """같이 든 ffmpeg가 MP3를 만들 수 있는지."""
    ffmpeg = tool("ffmpeg")
    if not ffmpeg:
        return False
    try:
        out = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, encoding="utf-8", errors="replace", timeout=15, **_no_window()).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "libmp3lame" in (out or "")


def folder(music_dir: str = "") -> Path:
    """내 음악 폴더를 골라 두었으면 거기, 아니면 다운로드 폴더."""
    if music_dir and os.path.isdir(music_dir):
        return Path(music_dir)
    home = Path(os.path.expanduser("~"))
    return home / "Downloads" if (home / "Downloads").is_dir() else home


def file_name(t: Track) -> str:
    name = f"{t.artist} - {t.title}" if t.artist and t.artist.casefold() not in t.title.casefold() else t.title
    name = re.sub(r"\s+", " ", _BAD.sub(" ", name)).strip(" .")[:120].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", name):          # 윈도우가 못 쓰는 이름
        name += "_"
    return name or LATIN


def free_path(where: Path, name: str) -> Path:
    """이미 있는 파일은 덮어쓰지 않음."""
    p, n = where / f"{name}.mp3", 2
    while p.exists():
        p, n = where / f"{name} ({n}).mp3", n + 1
    return p


def save(t: Track, where: Path, cover: Optional[str], stop: threading.Event, say: Callable[[str], None] = lambda s: None) -> Path:
    """받아서 바꾸고 저장한 파일을 돌려줌. 작업 스레드에서 부름. stop이 켜지면 Stopped."""
    import yt_dlp
    if t.kind != "web" or not t.page_url:
        raise ValueError("이미 내 PC에 있는 파일이에요.")
    if t.duration_ms > MAX_MS:
        raise ValueError("3시간이 넘는 영상은 저장하지 않아요.")
    base = paths.cache_dir()
    base.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="mp3-", dir=base))
    part = None
    try:
        def hook(d: dict) -> None:
            if stop.is_set():
                raise Stopped()
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if d.get("status") == "downloading" and total:
                say(f"MP3로 저장하는 중… {min(99, int(d.get('downloaded_bytes', 0) * 100 / total))}%")
        say("MP3로 저장하는 중…")
        door = _door(t.page_url)                              # 틀 때와 같은 규칙

        def outside(info: dict, *, incomplete: bool = False) -> Optional[str]:
            return "집 안 주소" if not door.home and any(at_home(str(f.get("url") or "")) for f in (info, *(info.get("requested_formats") or ()))) else None
        opts = {**_ydl_opts(door), "match_filter": outside, "skip_download": False, "outtmpl": str(tmp / "src.%(ext)s"), "progress_hooks": [hook], "noprogress": True, "socket_timeout": 20}
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(door.page, download=True)
        src = next((f for f in tmp.iterdir() if f.name.startswith("src.") and not f.name.endswith((".part", ".ytdl")) and f.stat().st_size), None)
        if src is None:
            raise RuntimeError("받은 파일이 없어요")
        say("MP3로 바꾸는 중…")
        art = cover if cover and os.path.isfile(cover) else None
        out = tmp / "out.mp3"
        cmd = [tool("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(src), *(["-i", art] if art else []), "-map", "0:a:0",
               *(["-map", "1:v:0", "-c:v", "mjpeg", "-disposition:v", "attached_pic"] if art else []), *QUALITY, "-map_metadata", "-1", "-id3v2_version", "3",
               "-metadata", f"title={t.title}", "-metadata", f"artist={t.artist}", "-metadata", f"album={t.album}", str(out)]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **_no_window())
        while True:
            try:
                _, err = proc.communicate(timeout=0.3)
                break
            except subprocess.TimeoutExpired:
                if stop.is_set():
                    proc.kill()
                    proc.communicate()
                    raise Stopped()
        if proc.returncode or not out.exists():
            raise RuntimeError((err or b"").decode("utf-8", "replace")[-200:])
        if stop.is_set():
            raise Stopped()
        where.mkdir(parents=True, exist_ok=True)
        dest = free_path(where, file_name(t))
        part = dest.with_suffix(".karly-part")
        shutil.copyfile(out, part)                  # 다른 디스크일 수 있어 복사한 뒤 이름을 바꿈(반쪽 파일이 안 보이게)
        os.replace(part, dest)
        return dest
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        if part is not None:
            part.unlink(missing_ok=True)
