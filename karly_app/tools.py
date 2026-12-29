"""음악 도구: 내 컴퓨터의 음악 파일을 손봐서 새 파일로 저장. 형식 바꾸기, 구간 자르기, 소리 크기 맞추기, 곡 정보, 빠르기·음높이·울림.

원래 파일은 읽기만 합니다. 앱에 든 ffmpeg만 쓰고, 인터넷은 안 씁니다. 이 기능은 이 파일과 화면의 tools.js, tools.css에 모여 있어서
빼려면 이 파일만 지우면 됩니다(다른 곳은 파일이 없으면 메뉴를 숨김). 저장한 파일은 사용자의 것이라 앱을 지울 때 지우지 않습니다.

반쪽 파일이 안 보이게: 저장할 폴더에 '.무작위.karly-part'로 쓰고 다 되면 이름을 바꿉니다. 쓰는 중인 것의 자리는 tools.json에 적었다가 끝나면 지우고,
앱이 도중에 꺼졌으면 다음에 켤 때 거기 적힌 것만 지웁니다.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Callable, Iterable, Optional

from . import media, paths
from .loudness import _I, _PEAK
from .names import LATIN, fit
from .titles import joined

log = logging.getLogger("karly.tools")
MAX_FILES = 200                     # 목록에 한 번에 두는 파일
EXTRA_EXT = {".webm", ".mp4", ".mkv", ".mov", ".avi", ".mka", ".oga", ".m4b", ".m4r", ".wv", ".tta", ".amr", ".ac3", ".mp2", ".3gp", ".caf", ".weba"}      # 폴더에서 고를 때 음악으로 보는 것 더
PIC_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic"}
SPARE = 200 * 1024 * 1024           # 저장하고도 이만큼은 남아야 시작함
BOARD_S, RING_S = 5.0, 30.0         # 디스코드 사운드보드, 벨소리의 가장 긴 길이(초)
BOARD_BYTES = 512 * 1024
TARGETS = {"low": -18.0, "mid": -14.0, "high": -11.0}       # 맞출 크기(LUFS)
CEIL, PRESS = -1.0, 6.0             # 가장 큰 소리의 천장(dB), 넘치는 것을 눌러 주는 데의 끝(dB)
TAIL_S = 2.4                        # 울림의 길이(초)
HEAR_S, HEAR_MOST_S = 15.0, 60.0    # 들어 보기의 길이. 자르기는 고른 만큼(끝은 60초)
PEAK_S, PEAKS_MOST = 0.02, 60_000   # 파형 한 칸의 길이(초)와 가장 많은 칸
PART = re.compile(r"\.[0-9a-f]{12}\.karly-part")
_BAD = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')
TAGS = ("title", "artist", "album", "album_artist", "date", "track", "disc", "genre", "composer", "comment", "lyrics")
Q = ["-hide_banner", "-loglevel", "error", "-nostdin", "-y"]

# 형식: (확장자, 상자, 음질마다 만드는 값, 가장 높은 주파수(0 그대로, -1 늘 48000), 커버 넣는 법, 필요한 인코더)
FORMATS: dict[str, tuple] = {
    "mp3": (".mp3", "mp3", {"best": ["-c:a", "libmp3lame", "-b:a", "320k"], "mid": ["-c:a", "libmp3lame", "-b:a", "192k"], "small": ["-c:a", "libmp3lame", "-b:a", "128k"]}, 48000, "pic", "libmp3lame"),
    "wav": (".wav", "wav", {"best": []}, 0, "", "pcm_s24le"),
    "ogg": (".ogg", "ogg", {"best": ["-c:a", "libvorbis", "-q:a", "8"], "mid": ["-c:a", "libvorbis", "-q:a", "6"], "small": ["-c:a", "libvorbis", "-q:a", "3"]}, 48000, "block", "libvorbis"),
    "flac": (".flac", "flac", {"best": ["-c:a", "flac", "-compression_level", "8"]}, 0, "pic", "flac"),
    "m4a": (".m4a", "ipod", {"best": ["-c:a", "aac", "-b:a", "256k"], "mid": ["-c:a", "aac", "-b:a", "192k"], "small": ["-c:a", "aac", "-b:a", "128k"]}, 48000, "pic", "aac"),
    "opus": (".opus", "opus", {"best": ["-c:a", "libopus", "-b:a", "192k"], "mid": ["-c:a", "libopus", "-b:a", "128k"], "small": ["-c:a", "libopus", "-b:a", "96k"]}, -1, "block", "libopus"),
    "aiff": (".aiff", "aiff", {"best": []}, 0, "aiff", "pcm_s24be"),
}
LOSSLESS = ("flac", "wav", "aiff")
KBPS = {"mp3": (320, 192, 128), "ogg": (256, 192, 112), "m4a": (256, 192, 128), "opus": (192, 128, 96)}      # 자리 셈에만 씀
RAW = {"flac": "flac", "opus": "opus", "vorbis": "ogg", "mp3": "mp3", "aac": "m4a", "alac": "m4a"}           # 속의 소리 → 그대로 옮겨 담을 수 있는 형식
SPEEDS = ((0.85, 0, True, .45, "느리고 울리게"), (1.25, 0, True, 0.0, "빠르고 높게"), (1.0, 0, True, .30, "울림만"))      # 화면의 세 가지와 저장할 때의 이름


class Stopped(Exception):
    pass


class Bad(Exception):
    """까닭을 사람에게 그대로 보여 줄 수 있는 것."""


BROKEN, SILENT, NO_ROOM, NO_WRITE = "파일이 깨졌거나 덜 받아졌어요. 다시 받아서 넣어 보세요.", "소리가 없는 파일이에요.", "저장할 곳이 꽉 찼어요. 다른 곳을 골라 주세요.", "그 폴더에 저장할 수 없어요. 다른 곳을 골라 주세요."


# -------------------------------------------------------------------- ffmpeg 부르기
def _calm(cmd: list[str]) -> tuple[list[str], dict]:
    """듣는 일이 먼저: 다른 프로그램에 늘 양보하게(윈도우는 낮은 순위, Mac과 리눅스는 nice)."""
    if sys.platform == "win32":
        return cmd, {"creationflags": 0x08000000 | 0x00004000}
    return (["/usr/bin/nice", "-n", "10", *cmd] if os.path.exists("/usr/bin/nice") else cmd), {}


def run(cmd: list[str], stop: Optional[threading.Event] = None, say: Optional[Callable[[float], None]] = None, total: float = 0.0, keep: bool = False) -> tuple[int, bytes, str]:
    """(끝난 값, 나온 것, 남긴 말). stop이 켜지면 바로 끄고 Stopped. say는 0~1. keep이면 나온 것을 모아 돌려줌."""
    cmd, kw = _calm(cmd)
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **kw)
    err: list[bytes] = []
    out: list[bytes] = []

    def listen() -> None:
        tail = b""
        for part in iter(lambda: p.stderr.read1(8192), b""):
            tail = (tail + part)[-20000:]
        err.append(tail)

    def read() -> None:
        if keep:
            for part in iter(lambda: p.stdout.read1(1 << 16), b""):
                out.append(part)
            return
        for line in p.stdout:
            if say and total > 0 and line.startswith(b"out_time_us="):
                try:
                    say(max(0.0, min(0.99, int(line[12:]) / 1e6 / total)))
                except ValueError:
                    pass
    threads = [threading.Thread(target=f, daemon=True) for f in (listen, read)]
    for t in threads:
        t.start()
    try:
        while True:
            try:
                p.wait(0.05)
                break
            except subprocess.TimeoutExpired:
                if stop is not None and stop.is_set():
                    raise Stopped() from None
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        for t in threads:
            t.join(5)
        p.stdout.close()
        p.stderr.close()
    if stop is not None and stop.is_set():
        raise Stopped()
    return p.returncode, b"".join(out), (err[0] if err else b"").decode("utf-8", "replace").strip()


def ff() -> str:
    return media.tool("ffmpeg") or "ffmpeg"


_can: dict = {}


def encoders() -> set[str]:
    """같이 든 ffmpeg가 만들 줄 아는 형식. 한 번만 물어봄."""
    key = ff()
    if _can.get("ff") != key:
        try:
            out = subprocess.run([key, "-hide_banner", "-encoders"], capture_output=True, encoding="utf-8", errors="replace", timeout=20, **media._no_window()).stdout or ""
        except (OSError, subprocess.SubprocessError):
            return set()
        names = {line.split()[1] for line in out.splitlines() if len(line.split()) > 1}
        _can.update(ff=key, on={f for f, v in FORMATS.items() if v[5] in names})
    return _can["on"]


def _plain_ir() -> list[str]:
    """afir에게 울림의 크기를 저절로 맞추지 말라고 하는 말. 판마다 이름이 다름(6은 gtype, 7부터는 irnorm)."""
    if "ir" not in _can:
        try:
            text = subprocess.run([ff(), "-hide_banner", "-h", "filter=afir"], capture_output=True, encoding="utf-8", errors="replace", timeout=20, **media._no_window()).stdout or ""
        except (OSError, subprocess.SubprocessError):
            text = ""
        _can["ir"] = "irnorm=-1" if "irnorm" in text else "gtype=none"
    return _can["ir"]


# -------------------------------------------------------------------- 파일 알아보기
def look(path: str) -> dict:
    """파일의 속. 못 쓰는 파일이면 Bad."""
    try:
        r = subprocess.run([media.tool("ffprobe") or "ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path], capture_output=True, timeout=40, **media._no_window())
        d = json.loads(r.stdout.decode("utf-8", "replace") or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        d = {}
    all_ = d.get("streams") or []
    a = next((s for s in all_ if s.get("codec_type") == "audio"), None)
    if not all_:
        raise Bad(BROKEN)
    if not a or not int(a.get("sample_rate") or 0) or not int(a.get("channels") or 0):
        if a or not any(s.get("codec_type") == "video" for s in all_):
            raise Bad(BROKEN)
        raise Bad(SILENT)
    f, codec = d.get("format") or {}, str(a.get("codec_name") or "")
    v = next((s for s in all_ if (s.get("disposition") or {}).get("attached_pic")), None)
    tags: dict[str, str] = {}
    for src in (a.get("tags") or {}, f.get("tags") or {}):
        for k, x in src.items():
            k = k.lower()
            tags["lyrics" if k.startswith("lyrics") or k == "unsyncedlyrics" else {"tracknumber": "track", "discnumber": "disc", "year": "date"}.get(k, k)] = str(x)
    raw = codec.startswith("pcm") or codec in ("flac", "alac", "ape", "wavpack", "tta", "truehd", "mlp")
    bits = int(a.get("bits_per_raw_sample") or 0) or {"u8": 8, "u8p": 8, "s16": 16, "s16p": 16}.get(str(a.get("sample_fmt")), 24 if raw else 0)
    try:
        dur = float(f.get("duration") or a.get("duration") or 0)
    except ValueError:
        dur = 0.0
    box = str(f.get("format_name") or "")
    kind = "wav" if codec.startswith("pcm") and "wav" in box else "aiff" if codec.startswith("pcm") and "aiff" in box else RAW.get(codec, "")
    film = any(s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic") for s in all_)
    home = "" if film else {"wav": "wav", "aiff": "aiff", "flac": "flac", "mp3": "mp3", "ogg": "ogg", "opus": "ogg", "m4a": "mp4"}.get(kind)       # 그 소리가 제 상자에 담겨 있는지
    return {"codec": codec, "rate": int(a["sample_rate"]), "ch": int(a["channels"]), "bits": bits, "dur": max(0.0, dur), "tags": tags, "pic": bool(v), "lossy": not raw,
            "raw": kind, "same": kind if home and home in box else ""}


LABEL = {"wav": "WAV", "aiff": "AIFF", "flac": "FLAC", "mp3": "MP3", "ogg": "OGG", "opus": "OPUS", "m4a": "M4A"}


def label(i: dict, path: str) -> str:
    return LABEL.get(i["same"]) or os.path.splitext(path)[1][1:].upper()[:5] or i["codec"].upper()


def spread(paths_: Iterable[str]) -> tuple[list[str], bool]:
    """고르거나 놓은 것 → 음악 파일들. 폴더는 그 안의 음악 파일만. (파일들, 다 못 넣었는지)"""
    out: list[str] = []
    for p in paths_:
        p = os.path.abspath(str(p))
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = sorted(d for d in dirs if not d.startswith("."))
                out += [os.path.join(root, n) for n in sorted(files) if os.path.splitext(n)[1].lower() in media.AUDIO_EXT | EXTRA_EXT and not n.startswith(".")]
                if len(out) > MAX_FILES:
                    break
        elif os.path.isfile(p):
            out.append(p)
    out = list(dict.fromkeys(out))
    return out[:MAX_FILES], len(out) > MAX_FILES


def mended(s: str) -> str:
    """옛 MP3의 깨진 한글(CP949를 서양 글자로 읽은 것)을 고친 글. 고칠 것이 없으면 빈 글."""
    try:
        got = str(s).encode("latin-1").decode("cp949")
    except UnicodeError:
        return ""
    return got if got != s and re.search("[가-힣]", got) and not re.search(r"[\x00-\x08\x0e-\x1f]", got) else ""


# -------------------------------------------------------------------- 저장할 곳과 이름
def base_folder(music_dir: str = "") -> Path:
    """내 음악 폴더를 골라 두었으면 거기, 아니면 다운로드 폴더."""
    if music_dir and os.path.isdir(music_dir):
        return Path(music_dir)
    home = Path(os.path.expanduser("~"))
    return home / "Downloads" if (home / "Downloads").is_dir() else home


def safe_name(s: str) -> str:
    name = re.sub(r"\s+", " ", _BAD.sub(" ", str(s))).strip(" .")[:120].strip(" .")
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)", name):          # 윈도우가 못 쓰는 이름
        name += "_"
    return name or LATIN


def free_path(where: Path, name: str, ext: str) -> Path:
    """이미 있는 파일은 덮어쓰지 않음."""
    p, n = where / f"{name}{ext}", 2
    while p.exists():
        p, n = where / f"{name} ({n}){ext}", n + 1
    return p


class Ledger:
    """쓰는 중인 반쪽 파일과, 만들어 준 폴더. 앱이 도중에 꺼지거나 앱을 지울 때 이것만 치움."""

    def __init__(self) -> None:
        self.path, self.lock = paths.data_dir() / "tools.json", threading.Lock()
        self.parts: list[str] = []
        self.dirs: list[str] = []
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.parts = [p for p in d.get("parts", []) if isinstance(p, str) and PART.fullmatch(os.path.basename(p))]
            self.dirs = [p for p in d.get("dirs", []) if isinstance(p, str)][-20:]
        except (OSError, ValueError, AttributeError, TypeError):
            pass

    def _save(self) -> None:
        try:
            if not self.parts and not self.dirs:
                return self.path.unlink(missing_ok=True)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"parts": self.parts, "dirs": self.dirs}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            log.info("tools.json not saved: %s", type(e).__name__)

    def begin(self, part: Path) -> None:
        with self.lock:
            self.parts.append(str(part))
            self._save()

    def end(self, part: Path) -> None:
        with self.lock:
            self.parts = [p for p in self.parts if p != str(part)]
            self._save()

    def made(self, folder: Path) -> None:
        with self.lock:
            if str(folder) not in self.dirs:
                self.dirs.append(str(folder))
                self._save()

    def sweep(self) -> None:
        """지난번에 쓰다 만 것을 지움."""
        with self.lock:
            left = []
            for p in self.parts:
                try:
                    Path(p).unlink(missing_ok=True)
                except OSError:
                    left.append(p)                       # USB를 뽑아 둔 것처럼 지금은 못 지우는 것은 다음에
            self.parts = left
            self._save()

    def forget(self) -> None:
        """앱을 지울 때: 반쪽 파일과, 우리가 만든 폴더 가운데 빈 것만. 저장한 파일은 그대로."""
        self.sweep()
        for d in self.dirs:
            try:
                os.rmdir(d)                              # 비어 있을 때만 지워짐
            except OSError:
                pass


# -------------------------------------------------------------------- 새 파일 하나 쓰기
def _esc(s: str) -> str:
    return re.sub(r"([=;#\\\n])", r"\\\1", s)


def _block(img: bytes, w: int, h: int) -> str:
    """OGG와 OPUS의 커버(FLAC의 그림 칸과 같은 모양을 글로 적음)."""
    m = b"image/jpeg"
    return base64.b64encode(struct.pack(">II", 3, len(m)) + m + struct.pack(">I", 0) + struct.pack(">IIIII", w, h, 24, 0, len(img)) + img).decode()


def _jpg_size(b: bytes) -> tuple[int, int]:
    i = 2
    while i + 9 < len(b):
        if b[i] != 0xFF:
            break
        if 0xC0 <= b[i + 1] <= 0xCF and b[i + 1] not in (0xC4, 0xC8, 0xCC):
            return struct.unpack(">H", b[i + 7:i + 9])[0], struct.unpack(">H", b[i + 5:i + 7])[0]
        i += 2 + struct.unpack(">H", b[i + 2:i + 4])[0]
    return 0, 0


def picture(src: str, out: Path, side: int = 1000) -> None:
    """커버로 쓸 그림(음악 파일이면 그 안의 커버)을 JPG로. 긴 쪽은 side까지."""
    ext = os.path.splitext(src)[1].lower()
    tmp = None
    try:
        if ext in PIC_EXT:                               # 이름에 %가 있으면 ffmpeg가 번호로 읽음: 우리 이름으로 옮겨서 엶
            tmp = out.with_name(f"src-{uuid.uuid4().hex[:8]}{ext}")
            shutil.copyfile(src, tmp)
        code, _, _ = run([ff(), *Q, "-i", str(tmp or src), "-an", "-map", "0:v:0", "-frames:v", "1", "-vf",
                          f"scale='min({side},iw)':'min({side},ih)':force_original_aspect_ratio=decrease,format=yuvj444p", "-c:v", "mjpeg", "-q:v", "3", "-f", "image2", "-update", "1", str(out)])
    except OSError:
        code = 1
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    if code or not out.exists() or not out.stat().st_size:
        raise Bad("그림을 읽지 못했어요. JPG나 PNG로 넣어 주세요.")


def _enc(fmt: str, quality: str, i: dict, plain: bool = False) -> list[str]:
    """그 형식으로 만드는 값. plain: 줄인 파일을 무손실로 담는 것이라 16bit면 됨."""
    a = list(FORMATS[fmt][2].get(quality) or FORMATS[fmt][2]["best"])
    deep = i["bits"] > 16 and not plain
    if fmt == "wav":
        a = ["-c:a", "pcm_s24le" if deep else "pcm_s16le", "-rf64", "auto"]
    elif fmt == "aiff":
        a = ["-c:a", "pcm_s24be" if deep else "pcm_s16be"]
    elif fmt == "flac":
        a += ["-sample_fmt", "s32", "-bits_per_raw_sample", "24"] if deep else ["-sample_fmt", "s16"]
    top = FORMATS[fmt][3]
    if top == -1:
        a += ["-ar", "48000"]
    elif top and i["rate"] > top:
        a += ["-ar", "44100" if i["rate"] % 11025 == 0 else "48000"]
    elif top and fmt == "mp3" and i["rate"] not in (48000, 44100, 32000, 24000, 22050, 16000):
        a += ["-ar", "44100"]
    if i["ch"] > 2 and fmt not in LOSSLESS:
        a += ["-ac", "2"]
    return a


def write(src: str, where: Path, name: str, fmt: str, i: dict, ledger: Ledger, *, quality: str = "best", af: str = "", graph: str = "", pre: Iterable[str] = (), extra: Iterable[str] = (),
          tags: Optional[dict] = None, cover=None, copy: bool = False, ext: str = "", stop=None, say=None, total: float = 0.0) -> tuple[Path, str]:
    """새 파일 하나. (저장한 파일, ffmpeg가 남긴 말)
    tags: None이면 있던 것 그대로. cover: None이면 있던 것 그대로, False면 뺌, 글이면 그 그림. af와 graph(출구 [out])는 하나만."""
    own, box, _, _, how, _ = FORMATS[fmt]
    ext = ext or own
    try:
        if not where.exists():
            where.mkdir(parents=True, exist_ok=True)
            ledger.made(where)
    except OSError:
        raise Bad(NO_WRITE) from None
    base = paths.cache_dir() / "tools"
    base.mkdir(parents=True, exist_ok=True)
    tmp, part = Path(tempfile.mkdtemp(prefix="t-", dir=base)), where / f".{os.urandom(6).hex()}.karly-part"
    ledger.begin(part)
    try:
        ins, maps, vid, n = [*pre, "-i", src], ["-map", "[out]"] if graph else ["-map", "0:a:0"], [], 1
        for e in extra:
            ins += ["-i", str(e)]
            n += 1
        pic = None
        if cover is not False and how and (cover or i["pic"]):
            pic = tmp / "c.jpg"
            try:
                picture(str(cover or src), pic)
            except Bad:
                if cover:
                    raise
                pic = None                               # 원래 파일의 커버가 상했음: 커버 없이
        meta = {k: str(v) for k, v in (i["tags"] if tags is None else tags).items() if k in TAGS and str(v).strip()}
        lines = [";FFMETADATA1", *(f"{_esc(k)}={_esc(v.replace(chr(13), ''))}" for k, v in meta.items())]
        if pic and how == "block":
            data = pic.read_bytes()
            lines.append("METADATA_BLOCK_PICTURE=" + _esc(_block(data, *_jpg_size(data))))
        (tmp / "m.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        ins += ["-f", "ffmetadata", "-i", str(tmp / "m.txt")]
        mi, n = n, n + 1
        if pic and how != "block":
            ins += ["-i", str(pic)]
            maps += ["-map", f"{n}:v:0"]
            vid = ["-c:v", "copy", "-disposition:v:0", "attached_pic"]
        box_args = {"mp3": ["-id3v2_version", "3"], "aiff": ["-write_id3v2", "1"], "ipod": ["-movflags", "+faststart"]}.get(box, [])
        cmd = [ff(), *Q, "-progress", "pipe:1", *ins, *maps, *(["-filter_complex", graph] if graph else ["-af", af] if af else []), "-map_metadata", str(mi), "-map_metadata:s:a:0", "-1", "-map_chapters", "-1",
               *(["-c:a", "copy"] if copy else _enc(fmt, quality, i, i["lossy"])), *box_args, *vid, "-f", box, str(part)]
        code, _, err = run(cmd, stop, say, total or i["dur"])
        if code or not part.exists():
            low = err.lower()
            if "no space left" in low or "not enough space" in low:
                raise Bad(NO_ROOM)
            if str(part).lower() in low and ("permission denied" in low or "no such file" in low or "read-only" in low or "error opening output" in low):
                raise Bad(NO_WRITE)
            log.info("tool failed: %s", re.sub(r"(/|[A-Za-z]:\\)\S+", "…", err)[-300:])
            raise Bad(BROKEN)
        dest = free_path(where, safe_name(name), ext)
        try:
            os.replace(part, dest)
        except OSError:
            raise Bad(NO_WRITE) from None
        return dest, err
    finally:
        gone = True
        try:
            part.unlink(missing_ok=True)
        except OSError:
            gone = False                                 # 못 지웠으면 적어 둔 채로: 다음에 켤 때 지움
        if gone:
            ledger.end(part)
        shutil.rmtree(tmp, ignore_errors=True)


# -------------------------------------------------------------------- 소리 크기
def loud(src: str, af: str = "", graph: str = "", extra: Iterable[str] = (), stop=None) -> tuple[float, float]:
    """(LUFS, 가장 큰 점 dBTP). 못 재면 (-inf, -inf)."""
    meter = "ebur128=peak=true:framelog=quiet"
    f = ["-filter_complex", f"{graph};[out]{meter}[m]", "-map", "[m]"] if graph else ["-map", "0:a:0", "-af", (af + "," if af else "") + "aformat=channel_layouts=stereo," + meter]
    _, _, text = run([ff(), "-hide_banner", "-nostdin", "-nostats", "-i", src, *(x for e in extra for x in ("-i", str(e))), *f, "-f", "null", "-"], stop)
    text = text[text.rfind("Summary:"):]
    i, p = _I.findall(text), _PEAK.findall(text)
    low = float("-inf")
    return (float(i[-1]) if i else low), (low if not p or p[-1] == "-inf" else float(p[-1]))


def reach(i: float, peak: float, target: float) -> tuple[float, bool]:
    """(더할 dB, 거기까지 못 키우는지). 곡 전체에 같은 만큼만. 넘치는 봉우리를 눌러 주는 것은 PRESS까지."""
    g = target - i
    over = peak + g - CEIL
    return (round(g - (over - PRESS), 2), True) if over > PRESS else (round(g, 2), False)


def _gain(db: float, peak: float, rate: int, ceil: float = CEIL) -> str:
    """크기를 바꾸는 필터. 천장을 넘으면 192kHz로 올려 점과 점 사이의 봉우리까지 눌러 줌."""
    f = f"volume={db:.2f}dB"
    if peak + db > ceil:
        f += f",aresample=192000,alimiter=limit={10 ** ((ceil - .3) / 20):.4f}:attack=5:release=80:level=false:latency=true,aresample={rate}"
    return f


def own_format(i: dict) -> str:
    """고친 소리를 담을 형식: 원래와 같은 것. 못 만드는 형식이면 MP3."""
    on = encoders()
    f = "flac" if i["codec"] == "alac" else i["raw"] or ("flac" if not i["lossy"] else "mp3")
    return f if f in on else "flac" if not i["lossy"] and "flac" in on else "mp3"


def _rate(fmt: str, i: dict) -> int:
    top = FORMATS[fmt][3]
    return 48000 if top == -1 else i["rate"] if not top or i["rate"] <= top else 44100 if i["rate"] % 11025 == 0 else 48000


def level(src: str, where: Path, name: str, i: dict, ledger: Ledger, got: tuple[float, float], target: float, stop=None, say=None) -> tuple[Path, str]:
    """소리 크기 맞추기. got은 잰 (LUFS, 봉우리)."""
    fmt, (now, peak) = own_format(i), got
    db, short = reach(now, peak, target)
    rate, ceil, dest = _rate(fmt, i), CEIL, None
    late = (lambda x: say(.3 + .65 * x)) if say else None
    try:
        for n in range(3):
            g = db
            if peak + db > ceil and not short:           # 누르느라 모자란 만큼 한 번 더 재서 더함
                g = db + min(2.0, max(0.0, target - loud(src, af=_gain(db, peak, rate, ceil), stop=stop)[0]))
            dest, err = write(src, where, name, fmt, i, ledger, af=_gain(g, peak, rate, ceil), stop=stop, say=late)
            top = -1.0 if fmt in LOSSLESS or n == 2 else loud(str(dest), stop=stop)[1]
            if top <= 0:
                return dest, err
            dest.unlink(missing_ok=True)                 # 줄이면서 봉우리가 다시 튀는 형식이 있음(M4A): 천장을 낮춰 다시
            ceil = max(-4.0, ceil - top - .5)
    except Stopped:
        if dest:
            dest.unlink(missing_ok=True)
        raise
    return dest, err


# -------------------------------------------------------------------- 자르기
def cut_filter(a: float, b: float, fade: float = 0.0) -> tuple[list[str], str]:
    """(먼저 줄 값, 필터). 양 끝은 늘 0.01초 부드럽게(딱 소리가 안 나게). fade: 처음과 끝을 이만큼 더 부드럽게."""
    skip = max(0.0, a - 1.0) if a > 2 else 0.0
    n = b - a
    fi, fo = (min(max(.01, fade / 2), n / 3), min(max(.01, fade), n / 2)) if fade else (min(.01, n / 4), min(.01, n / 4))
    f = f"atrim=start={a - skip:.4f}:end={b - skip:.4f},asetpts=PTS-STARTPTS,afade=t=in:d={fi:.4f}:curve=tri,afade=t=out:st={n - fo:.4f}:d={fo:.4f}:curve=tri"
    return (["-ss", f"{skip:.4f}"] if skip else []), f


def peaks(src: str, dur: float, stop=None) -> tuple[bytes, float]:
    """파형: (칸마다 가장 큰 값 0~255, 한 칸의 길이 초)."""
    import numpy as np
    step = max(PEAK_S, dur / PEAKS_MOST)
    n = max(1, int(8000 * step))
    cmd, kw = _calm([ff(), *Q, "-i", src, "-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"])
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, **kw)
    out, rest = [], b""
    try:
        for part in iter(lambda: p.stdout.read(n * 2 * 200), b""):
            if stop is not None and stop.is_set():
                raise Stopped()
            rest += part
            k = len(rest) // (n * 2)
            if k:
                x = np.abs(np.frombuffer(rest[:k * n * 2], "<i2").astype(np.int32)).reshape(k, n).max(1)
                out.append(x)
                rest = rest[k * n * 2:]
    finally:
        p.kill()
        p.wait()
        p.stdout.close()
    if not out:
        raise Bad(BROKEN)
    x = np.concatenate(out).astype(np.float64)
    x = x / max(1.0, x.max())
    return (x * 255).astype(np.uint8).tobytes(), n / 8000


# -------------------------------------------------------------------- 빠르기, 음높이, 울림
def hall(path: Path, rate: int = 48000) -> None:
    """울림의 모양: 뒤로 갈수록 작아지고 어두워지는 소리. 받아 온 것이 아니라 식으로 만듦."""
    import numpy as np
    r, n = np.random.default_rng(7), int(TAIL_S * rate)
    t = np.arange(n) / rate
    x = r.standard_normal((n, 2)) * np.exp(-6.9 * t / TAIL_S)[:, None]
    k = np.array([.15, .35, .35, .15])
    for c in (0, 1):
        x[:, c] = np.convolve(np.convolve(x[:, c], k, "same"), k, "same")
    m = int(.012 * rate)
    x[:m] *= np.linspace(0, 1, m)[:, None]
    x = np.vstack([np.zeros((int(.018 * rate), 2)), x])
    x = x / np.sqrt((x ** 2).sum(0)) * .5
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def speed_graph(speed: float, semi: float, linked: bool, wet: float, rate: int, first: str = "") -> str:
    """첫 입력의 소리를 바꾸는 길. wet이 있으면 둘째 입력이 울림의 모양. 출구는 [out]."""
    if linked:                                           # 테이프처럼: 느리면 낮아짐
        b = f"asetrate={round(rate * speed)},aresample={rate}" if speed != 1 else "anull"
    else:
        b = f"rubberband=tempo={speed}:pitch={2 ** (semi / 12):.6f}:pitchq=quality:transients=mixed:formant=preserved" if semi or speed != 1 else "anull"
    b = (first + "," if first else "") + b
    if wet <= 0:
        return f"[0:a:0]{b}[out]"
    return (f"[0:a:0]{b},aresample=48000,aformat=channel_layouts=stereo,apad=pad_dur={TAIL_S},asplit[d][w];[1:a:0]aformat=channel_layouts=stereo[ir];"
            f"[w][ir]afir=dry=1:wet=1:{_plain_ir()},highpass=f=180[v];[d]volume={1 - wet * .35:.3f}[d1];[v]volume={wet:.3f}[v1];[d1][v1]amix=inputs=2:normalize=0:duration=longest[out]")


def speed_opts(o: dict) -> tuple[float, float, bool, float]:
    """화면에서 온 값을 범위 안으로."""
    def num(k: str, d: float, lo: float, hi: float) -> float:
        try:
            v = float(o.get(k, d))
        except (TypeError, ValueError):
            v = d
        return max(lo, min(hi, v if v == v else d))
    linked = o.get("linked") is not False
    return round(num("speed", 1, .5, 2), 2), 0.0 if linked else float(round(num("semi", 0, -12, 12))), linked, round(num("wet", 0, 0, 1), 2)


def speed_name(speed: float, semi: float, linked: bool, wet: float) -> str:
    for s, m, l, w, n in SPEEDS:
        if (speed, semi, wet) == (s, m, w) and (linked == l or speed == 1):
            return n
    out = [f"{speed:g}배"] if speed != 1 else []
    out += [f"반음 {abs(semi):g}개 {'위' if semi > 0 else '아래'}"] if semi else []
    out += ["울림"] if wet else []
    return " ".join(out) or "그대로"


def respeed(src: str, where: Path, name: str, i: dict, ledger: Ledger, opts: tuple, stop=None, say=None) -> tuple[Path, str]:
    speed, semi, linked, wet = opts
    fmt = own_format(i)
    base = paths.cache_dir() / "tools"
    base.mkdir(parents=True, exist_ok=True)
    ir = base / f"hall-{uuid.uuid4().hex[:8]}.wav"
    try:
        extra = []
        if wet:
            hall(ir)
            extra = [str(ir)]
        g = speed_graph(speed, semi, linked, wet, i["rate"])
        was, _ = loud(src, stop=stop)
        now, peak = loud(src, graph=g, extra=extra, stop=stop)
        rate = _rate(fmt, i)
        fix = _gain(was - now if was > -60 and now > -60 else 0.0, peak, rate) if peak > -100 else "anull"
        return write(src, where, name, fmt, {**i, "ch": 2 if wet else i["ch"]}, ledger, graph=g[:-5] + f",{fix},aresample={rate}[out]", extra=extra, stop=stop, say=(lambda x: say(.4 + .6 * x)) if say else None, total=i["dur"] / speed + (TAIL_S if wet else 0))
    finally:
        ir.unlink(missing_ok=True)


# -------------------------------------------------------------------- 들어 보기
def sample(src: str, i: dict, tool: str, o: dict, stop=None):
    """들어 볼 소리(48kHz 두 채널)와, 원래 파일에서의 처음과 끝(초)."""
    import numpy as np
    pull = ["-ar", "48000", "-ac", "2", "-f", "f32le", "-"]
    if tool == "cut":
        a, b, fade = cut_opts(o, i["dur"])
        b = min(b, a + HEAR_MOST_S)
        pre, f = cut_filter(a, b, fade)
        code, raw, _ = run([ff(), *Q, *pre, "-i", src, "-map", "0:a:0", "-af", f, *pull], stop, keep=True)
        x = np.frombuffer(raw[:len(raw) // 8 * 8], "<f4").reshape(-1, 2)
    else:
        speed, semi, linked, wet = speed_opts(o)
        at = float(o.get("at") or 0)
        a = at if 0 <= at < max(0.0, i["dur"] - 1) else 0.0
        b = min(i["dur"], a + HEAR_S * speed)
        base = paths.cache_dir() / "tools"
        base.mkdir(parents=True, exist_ok=True)
        ir = base / f"hall-{uuid.uuid4().hex[:8]}.wav"
        try:
            if wet:
                hall(ir)
            g = speed_graph(speed, semi, linked, wet, i["rate"])
            code, raw, _ = run([ff(), *Q, "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src, *(["-i", str(ir)] if wet else []), "-filter_complex", g, "-map", "[out]", *pull], stop, keep=True)
        finally:
            ir.unlink(missing_ok=True)
        x = np.frombuffer(raw[:len(raw) // 8 * 8], "<f4").reshape(-1, 2).copy()
        c2, raw0, _ = run([ff(), *Q, "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", src, "-map", "0:a:0", *pull], stop, keep=True)
        y = np.frombuffer(raw0[:len(raw0) // 8 * 8], "<f4")
        if len(x) and len(y):                            # 저장할 때처럼 원래 크기로
            body = x[:max(1, int((b - a) / speed * 48000))]
            was, now, top = float(np.sqrt((y ** 2).mean())), float(np.sqrt((body ** 2).mean())), float(np.abs(x).max())
            x *= min(was / now if now > 1e-5 else 1.0, .89 / top if top > 1e-5 else 1.0)
        n = min(len(x), 480)
        if n:
            x[:n] *= np.linspace(0, 1, n, dtype=np.float32)[:, None]
            x[-n:] *= np.linspace(1, 0, n, dtype=np.float32)[:, None]
    if code or not len(x):
        raise Bad(BROKEN)
    return x, a, b


def cut_opts(o: dict, dur: float) -> tuple[float, float, float]:
    """(처음, 끝, 부드럽게). 쓰는 곳마다의 가장 긴 길이를 넘지 않게."""
    try:
        a, b = float(o.get("a", 0)), float(o.get("b", dur))
    except (TypeError, ValueError):
        a, b = 0.0, dur
    if a != a or b != b:
        a, b = 0.0, dur
    most = {"board": BOARD_S, "ring": RING_S}.get(str(o.get("use")), dur)
    a = max(0.0, min(a, max(0.0, dur - .1)))
    b = max(a + .1, min(b, dur, a + most))
    return a, b, {"1": 1.0, "2": 2.0}.get(str(o.get("fade") or "0"), 0.0) if o.get("use") == "ring" else 0.0


# -------------------------------------------------------------------- 화면과 이어지는 쪽
class Tools:
    def __init__(self, core) -> None:
        self.core = core
        self.ledger = Ledger()
        self.files: list[dict] = []                      # 화면에 보일 것과 속의 것({"i": look()}, "path")
        self.job: dict = {}                              # {"tool", "state": run | done | stopped, "n", "of", "pct"}
        self._stop: Optional[threading.Event] = None
        self._hear: Optional[threading.Event] = None
        self._shown = 0.0                                   # 폴더 창을 다시 열 수 있는 때
        self._held = None                                # 들어 보느라 잠깐 멈춰 둔 곡
        self._told = 0.0
        self._loud_task: Optional[asyncio.Task] = None
        self._loud_stop: Optional[threading.Event] = None
        self._look = asyncio.Lock()
        threading.Thread(target=self._begin, daemon=True).start()

    def _begin(self) -> None:
        self.ledger.sweep()
        shutil.rmtree(paths.cache_dir() / "tools", ignore_errors=True)

    # ---- 상태
    @property
    def busy(self) -> bool:
        return self._stop is not None

    def folder(self) -> Path:
        picked = str(self.core.settings.get("tools_dir") or "")
        return Path(picked) if picked and os.path.isdir(picked) else base_folder(str(self.core.settings.get("music_dir") or "")) / fit("{앱} 도구")

    def public(self) -> dict:
        w = self.folder()
        up = {"downloads": "다운로드", "music": "음악", "desktop": "바탕화면", "documents": "문서"}
        home = Path(os.path.expanduser("~"))
        say = lambda p: up.get(p.name.lower(), p.name) if p.parent == home else p.name or str(p)
        return {"files": [self._row(f) for f in self.files], "job": self.job, "where": " › ".join(filter(None, (say(w.parent) if w.parent != w else "", say(w)))),
                "formats": [f for f in FORMATS if f in encoders()] if _can.get("ff") else [], "loud": self._loud_task is not None}

    @staticmethod
    def _row(f: dict) -> dict:
        return {k: v for k, v in f.items() if k not in ("i", "path")}

    def _emit(self, soon: bool = False) -> None:
        """soon: 진행 숫자만 바뀐 것이라 1초에 네 번까지만 알림."""
        now = time.monotonic()
        if soon and now - self._told < .25:
            return
        self._told = now
        self.core.loop.call_soon_threadsafe(lambda: self.core.emit("tools", self.public()))

    def _by(self, id_: str) -> Optional[dict]:
        return next((f for f in self.files if f["id"] == id_), None)

    # ---- 파일 넣고 빼기
    async def add(self, files: list) -> dict:
        if self.busy:
            return {"ok": False, "message": "하던 것이 끝난 뒤에 넣어 주세요."}
        async with self._look:
            await asyncio.to_thread(encoders)
            got, more = await asyncio.to_thread(spread, [p for p in files if isinstance(p, str)][:1000])
            if self.job:
                self.job = {}
                self.files = [f for f in self.files if f.get("state") not in ("ok", "bad")]
                for f in self.files:
                    f.pop("state", None)
            have = {f["path"] for f in self.files}
            new = [p for p in got if p not in have]
            room = MAX_FILES - len(self.files)
            more, new = more or len(new) > room, new[:max(0, room)]
            for p in new:
                self.files.append({"id": uuid.uuid4().hex[:10], "path": p, "name": joined(os.path.splitext(os.path.basename(p))[0]), "artist": "", "fmt": "", "ms": 0, "bytes": 0, "cover": "", "look": True})
            self._emit()
            ids = []
            for f in [f for f in self.files if f.get("look")]:
                await asyncio.to_thread(self._read, f)
                ids.append(f["id"])
                self._emit(soon=True)
            self._emit()
        if not got:
            return {"ok": False, "message": "음악 파일이 없어요."}
        return {"ok": True, "ids": ids, "message": f"한 번에 {MAX_FILES}개까지 넣을 수 있어요. 나머지는 끝난 뒤에 넣어 주세요." if more else ""}

    def _read(self, f: dict) -> None:
        f.pop("look", None)
        try:
            f["bytes"] = os.path.getsize(f["path"])
            i = f["i"] = look(f["path"])
        except (Bad, OSError) as e:
            f["error"] = str(e) if isinstance(e, Bad) else BROKEN
            return
        t = i["tags"]
        title = "" if any(mended(t.get(k, "")) for k in ("title", "artist")) else t.get("title", "").strip()      # 깨진 글자면 파일 이름으로
        f.update(name=joined(title) or f["name"], artist=joined(t.get("artist", "").strip()) if title else "", fmt=label(i, f["path"]), ms=int(i["dur"] * 1000), same=i["same"], lossy=i["lossy"],
                 garbled=any(mended(t.get(k, "")) for k in ("title", "artist", "album")), pic=i["pic"])
        if i["pic"]:
            try:
                f["cover"] = self.core.images._small_of_file(f["path"]) or ""
            except Exception:
                pass

    def drop(self, id: str = "") -> dict:
        """하나 빼기. id가 비면 모두."""
        if self.busy:
            return {"ok": False}
        self.hush()
        self.files = [f for f in self.files if id and f["id"] != id]
        if not self.files:
            self.job = {}
        self._emit()
        return {"ok": True}

    def again(self) -> dict:
        """다 된 화면을 접고 다시 고르기로. 넣은 파일은 그대로."""
        if not self.busy:
            self.job = {}
            for f in self.files:
                for k in ("state", "out", "note", "pct"):
                    f.pop(k, None)
            self._emit()
        return {"ok": True}

    def place(self, path: str = "") -> dict:
        """저장할 곳 바꾸기. 비우면 처음 자리."""
        path = str(path or "")
        if path and not (os.path.isdir(path) and os.access(path, os.W_OK)):
            return {"ok": False, "message": NO_WRITE}
        self.core.settings.update({"tools_dir": path})
        self._emit()
        return {"ok": True}

    # ---- 곡 정보
    def tags(self, id: str) -> dict:
        f = self._by(id)
        if not f or "i" not in f:
            return {"ok": False}
        t = {k: joined(f["i"]["tags"].get(k, "")) for k in ("title", "artist", "album", "date", "track", "genre", "lyrics")}
        fixed = {k: joined(v) for k, x in f["i"]["tags"].items() if k in t and (v := mended(x))}
        fmt = f["i"]["same"] or own_format(f["i"])       # 글을 못 넣는 형식(WMA 등)은 다른 형식으로 새로 만듦
        big = self.core.images.save_file_cover(f["path"], media.extract_cover) if f["i"]["pic"] else ""
        return {"ok": True, "tags": t, "fixed": fixed, "cover": big or "", "pics": bool(FORMATS[fmt][4]), "words": fmt != "wav", "to": "" if fmt == f["i"]["raw"] else LABEL[fmt]}

    def picked(self, path: str) -> dict:
        """커버로 쓸 그림을 고름: 줄인 JPG를 그림 자리에 두고 이름을 돌려줌."""
        d = self.core.images.dir
        d.mkdir(parents=True, exist_ok=True)
        name = f"tool{uuid.uuid4().hex[:16]}.jpg"
        try:
            picture(str(path), d / name)
        except Bad as e:
            return {"ok": False, "message": str(e)}
        self.core.images._prune()
        return {"ok": True, "cover": name}

    # ---- 자르기의 파형
    async def shape(self, id: str) -> dict:
        f = self._by(id)
        if not f or "i" not in f:
            return {"ok": False}
        try:
            raw, step = await asyncio.to_thread(peaks, f["path"], f["i"]["dur"])
        except (Bad, OSError):
            return {"ok": False, "message": BROKEN}
        return {"ok": True, "peaks": base64.b64encode(raw).decode(), "step": step, "seconds": max(f["i"]["dur"], .1) if f["i"]["dur"] else len(raw) * step}

    # ---- 크기 재기: 그 도구를 열면 뒤에서 하나씩
    def measure(self) -> dict:
        if not self._loud_task and not self.busy and any("i" in f and "lufs" not in f and not f.get("error") for f in self.files):
            self._loud_stop = threading.Event()
            self._loud_task = asyncio.create_task(self._measure(self._loud_stop))
        return {"ok": True}

    def _still(self) -> None:
        if self._loud_stop:
            self._loud_stop.set()

    async def _measure(self, stop: threading.Event) -> None:
        try:
            while f := next((f for f in self.files if "i" in f and "lufs" not in f and not f.get("error")), None):
                await asyncio.to_thread(self._weigh, f, stop)
                self._emit(soon=True)
        except Stopped:
            pass
        except Exception as e:
            log.info("measure failed: %s", type(e).__name__)
        finally:
            self._loud_task = self._loud_stop = None
            self._emit()

    @staticmethod
    def _weigh(f: dict, stop=None) -> None:
        a, p = loud(f["path"], stop=stop)
        f.update(lufs=round(a, 1) if a > -60 and f["i"]["dur"] >= .4 else None, peak=round(p, 1) if p > -200 else None)
        if f["lufs"] is not None and f["peak"] is not None:
            f["reach"] = {k: [round(f["lufs"] + (r := reach(f["lufs"], f["peak"], t))[0], 1), r[1]] for k, t in TARGETS.items()}      # 맞출 크기마다: 나올 크기, 거기까지만 되는지

    # ---- 자리 셈
    def _size(self, f: dict, tool: str, o: dict) -> float:
        i = f["i"]
        dur, fmt, k = i["dur"], own_format(i), 0
        if tool == "convert":
            fmt, k = o["fmt"], {"mid": 1, "small": 2}.get(str(o.get("q")), 0)
            if i["same"] == fmt:
                return 0.0
        elif tool == "cut":
            a, b, _ = cut_opts(o, dur)
            dur = b - a
            fmt = {"board": "mp3", "ring": "m4a" if o.get("ring") == "m4r" else "mp3"}.get(str(o.get("use")), fmt)
        elif tool == "tag":
            return float(f["bytes"])
        elif tool == "speed":
            s, _, _, wet = speed_opts(o)
            dur = dur / s + (TAIL_S if wet else 0)
        if fmt in LOSSLESS:
            return dur * _rate(fmt, i) * i["ch"] * (3 if i["bits"] > 16 and not i["lossy"] else 2) * (.7 if fmt == "flac" else 1)
        return dur * KBPS[fmt][k] * 1000 / 8

    def _todo(self, tool: str, o: dict) -> list[dict]:
        ok = [f for f in self.files if "i" in f and not f.get("error")]
        if tool in ("cut", "speed"):
            return [f for f in ok if f["id"] == o.get("id")]
        if tool == "tag":
            want = o.get("edits") if isinstance(o.get("edits"), dict) else {}
            return [f for f in ok if f["id"] in want]
        return ok

    def _checked(self, tool: str, o) -> dict:
        o = dict(o) if isinstance(o, dict) else {}
        if tool not in ("convert", "cut", "loud", "tag", "speed"):
            raise Bad("없는 도구예요.")
        if tool == "convert" and o.get("fmt") not in encoders():
            raise Bad("이 앱으로는 그 형식을 만들 수 없어요.")
        return o

    async def check(self, tool: str, opts=None) -> dict:
        """시작하기 전에: 저장할 곳의 자리가 되는지."""
        try:
            o = self._checked(tool, opts)
            need = sum(self._size(f, tool, o) for f in self._todo(tool, o))
        except Bad as e:
            return {"ok": False, "message": str(e)}
        w = self.folder()
        while not w.exists() and w.parent != w:
            w = w.parent
        try:
            free = (await asyncio.to_thread(shutil.disk_usage, str(w))).free
        except OSError:
            return {"ok": False, "message": NO_WRITE}
        return {"ok": True, "need": int(need), "free": int(free), "room": need == 0 or free >= need + SPARE}

    # ---- 하기
    async def run(self, tool: str, opts=None) -> dict:
        if self.busy:
            return {"ok": False, "message": "하던 것이 끝난 뒤에 해 주세요."}
        try:
            o = self._checked(tool, opts)
        except Bad as e:
            return {"ok": False, "message": str(e)}
        todo = self._todo(tool, o)
        if not todo:
            return {"ok": False, "message": "할 파일이 없어요."}
        c = await self.check(tool, o)
        if not c["ok"] or not c["room"]:
            return {"ok": False, "message": c.get("message") or "저장할 곳이 모자라요. 다른 곳을 골라 주세요."}
        if self.busy:
            return {"ok": False, "message": "하던 것이 끝난 뒤에 해 주세요."}
        self.hush()
        self._still()
        stop = self._stop = threading.Event()
        for f in self.files:
            for k in ("state", "out", "note", "pct"):
                f.pop(k, None)
        for f in todo:
            f["state"] = "wait"
        self.job = {"tool": tool, "state": "run", "n": 0, "of": len(todo), "pct": 0}
        self._emit()
        asyncio.ensure_future(self._go(tool, o, todo, stop))
        return {"ok": True}

    async def _go(self, tool: str, o: dict, todo: list[dict], stop: threading.Event) -> None:
        where, state = self.folder(), "done"
        try:
            for n, f in enumerate(todo):
                if stop.is_set():
                    raise Stopped()
                self.job.update(n=n + 1)
                f.update(state="run", pct=0)
                self._emit()

                def say(x: float, f=f, n=n) -> None:
                    f["pct"] = int(x * 100)
                    self.job["pct"] = int((n + x) / len(todo) * 100)
                    self._emit(soon=True)
                try:
                    got = await asyncio.to_thread(self._one, tool, o, f, where, stop, say)
                    f.update(state="skip" if got is None else "ok", pct=100)
                    if got:
                        f.update(out=got[0].name, note=got[1], out_bytes=got[0].stat().st_size)
                        f["i"]["out"] = str(got[0])
                except Stopped:
                    raise
                except (Bad, OSError) as e:
                    f.update(state="bad", note=str(e) if isinstance(e, Bad) else BROKEN if isinstance(e, FileNotFoundError) else NO_WRITE)
                except Exception as e:
                    log.warning("tool %s: %s", tool, type(e).__name__)
                    f.update(state="bad", note="바꾸지 못했어요.")
        except Stopped:
            state = "stopped"
            for f in todo:
                if f.get("state") in ("wait", "run"):
                    f.pop("state", None)
        finally:
            self._stop = None
            self.job = {**self.job, "state": state, "pct": 100 if state == "done" else self.job.get("pct", 0)}
            self._emit()
            if state == "done" and self.core.loop.is_running():
                self.core.emit("tools_done", {"tool": tool, "ok": sum(f.get("state") == "ok" for f in todo), "bad": sum(f.get("state") == "bad" for f in todo)})

    def _one(self, tool: str, o: dict, f: dict, where: Path, stop: threading.Event, say) -> Optional[tuple[Path, str]]:
        """파일 하나. (저장한 파일, 알릴 말). 할 것이 없으면 None. 작업 스레드에서."""
        src, i, stem = f["path"], {k: v for k, v in f["i"].items() if k != "out"}, os.path.splitext(os.path.basename(f["path"]))[0]
        if not os.path.isfile(src):
            raise Bad("파일이 없어졌어요. 옮겼으면 다시 넣어 주세요.")
        want = i["dur"]
        if tool == "convert":
            fmt = o["fmt"]
            if i["same"] == fmt:
                return None
            dest, err = write(src, where, stem, fmt, i, self.ledger, quality=str(o.get("q") or "best"), copy=i["raw"] == fmt, stop=stop, say=say)
        elif tool == "cut":
            a, b, fade = cut_opts(o, i["dur"])
            use, pre_f = str(o.get("use")), cut_filter(a, b, fade)
            fmt = "mp3" if use == "board" else ("m4a" if o.get("ring") == "m4r" and "m4a" in encoders() else "mp3") if use == "ring" else own_format(i)
            tag = {"board": "사운드보드", "ring": "벨소리"}.get(use, "자른 것")
            dest, err = write(src, where, f"{stem} ({tag})", fmt, i, self.ledger, pre=pre_f[0], af=pre_f[1], cover=False if use in ("board", "ring") else None, ext=".m4r" if use == "ring" and fmt == "m4a" else "", stop=stop, say=say, total=b - a)
            if use == "board" and dest.stat().st_size > BOARD_BYTES:
                dest.unlink(missing_ok=True)
                raise Bad("디스코드가 받는 크기로 만들지 못했어요. 더 짧게 잘라 보세요.")
            want = b - a
        elif tool == "loud":
            if "lufs" not in f:
                self._weigh(f, stop)
            if f["lufs"] is None or f["peak"] is None:
                raise Bad("소리가 거의 없어서 건너뛰었어요.")
            dest, err = level(src, where, f"{stem} (크기 맞춤)", i, self.ledger, (f["lufs"], f["peak"]), TARGETS.get(str(o.get("target")), TARGETS["mid"]), stop, say)
        elif tool == "tag":
            return self._tag(o["edits"][f["id"]], src, i, stem, where, stop, say)
        else:
            opts = speed_opts(o)
            dest, err = respeed(src, where, f"{stem} ({speed_name(*opts)})", i, self.ledger, opts, stop, say)
            want = i["dur"] / opts[0] + (TAIL_S if opts[3] else 0)
        return dest, self._short(dest, want, err, i)

    @staticmethod
    def _short(dest: Path, want: float, err: str, i: dict) -> str:
        """앞부분만 읽힌 파일이면 그렇게 말함(ffmpeg는 오류 없이 끝나기도 함)."""
        try:
            got = look(str(dest))["dur"]
        except Bad:
            return ""
        exact = i["same"] in ("wav", "flac", "m4a", "ogg", "aiff", "opus")
        return f"{int(got // 60)}:{int(got % 60):02d}까지만 읽혔어요. 원래 파일이 덜 받아진 것 같아요." if want and want - got > .3 and (err or exact) and got < want * .98 else ""

    def _tag(self, e: dict, src: str, i: dict, stem: str, where: Path, stop, say) -> tuple[Path, str]:
        e = e if isinstance(e, dict) else {}
        new = e.get("tags") if isinstance(e.get("tags"), dict) else {}
        tags = {**i["tags"], **{k: str(v)[:20000].strip() for k, v in new.items() if k in TAGS}}
        cover = e.get("cover")
        pic = False if cover == "none" else self.core.images.path_of(str(cover)) if cover else None
        if cover and pic is None:
            raise Bad("고른 그림이 없어졌어요. 다시 골라 주세요.")
        fmt = i["same"] or own_format(i)
        dest, _ = write(src, where, stem, fmt, i, self.ledger, tags=tags, cover=pic, copy=i["raw"] == fmt, stop=stop, say=say)      # 소리는 그대로 옮기기만
        return dest, ""

    def stop(self) -> dict:
        if self._stop:
            self._stop.set()
        return {"ok": True}

    # ---- 다 된 것
    def _outs(self) -> list[str]:
        return [p for f in self.files if f.get("state") == "ok" and (p := f.get("i", {}).get("out")) and os.path.isfile(p)]

    def show(self) -> dict:
        """저장한 폴더를 열어 보임. 파일이 하나면 그 파일을 골라서."""
        if time.monotonic() < self._shown:                  # 우다다 눌러도 창은 하나만
            return {"ok": True}
        self._shown = time.monotonic() + 1.5
        got, w = self._outs(), self.folder()
        w = Path(got[0]).parent if got else w
        try:
            if sys.platform == "win32":
                if len(got) == 1:
                    subprocess.Popen(f'explorer /select,"{got[0]}"')
                else:
                    os.startfile(str(w))
            else:
                subprocess.Popen(["open", *(["-R", got[0]] if len(got) == 1 else [str(w)])] if sys.platform == "darwin" else ["xdg-open", str(w)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return {"ok": False, "message": "폴더를 열지 못했어요."}
        return {"ok": True}

    async def queue(self) -> dict:
        got = [p for p in self._outs() if not p.endswith(".m4r")]
        if not got:
            return {"ok": False, "message": "넣을 파일이 없어요."}
        await self.core.add_files(got)
        return {"ok": True, "message": f"대기열에 {len(got)}곡을 넣었어요." if len(got) > 1 else "대기열에 넣었어요."}

    # ---- 들어 보기: 듣던 곡은 잠깐 멈췄다가 이어짐. 이 소리는 늘 내 컴퓨터에서만 남
    async def hear(self, tool: str, opts=None) -> dict:
        self.hush()
        o = dict(opts) if isinstance(opts, dict) else {}
        f = self._by(str(o.get("id")))
        if not f or "i" not in f or tool not in ("cut", "speed"):
            return {"ok": False}
        if self.core.sing.on:
            return {"ok": False, "message": "노래방을 끝낸 뒤에 들어 볼 수 있어요."}
        stop = self._hear = threading.Event()
        self.core.emit("tools_hear", {"state": "load"})
        try:
            x, a, b = await asyncio.to_thread(sample, f["path"], f["i"], tool, o, stop)
        except (Stopped, Bad, OSError) as e:
            if self._hear is stop:
                self._hear = None
                self.core.emit("tools_hear", {"state": "off"})
            return {"ok": isinstance(e, Stopped), "message": str(e) if isinstance(e, Bad) else "" if isinstance(e, Stopped) else BROKEN}
        if stop.is_set():
            return {"ok": True}
        threading.Thread(target=self._play, args=(x, a, b, stop), daemon=True, name="tools-hear").start()
        return {"ok": True}

    def hush(self) -> dict:
        if self._hear:
            self._hear.set()
            self._hear = None
            self.core.emit("tools_hear", {"state": "off"})
        return {"ok": True}

    def _alone(self) -> bool:
        """혼자 듣는 중이라 잠깐 멈춰도 다른 사람에게 영향이 없는지."""
        c = self.core
        return not c.together and not c.party.role and not c.video.on and c.now_player is c.player

    def _play(self, x, a: float, b: float, stop: threading.Event) -> None:
        import numpy as np
        from . import speaker
        c, out, how = self.core, None, "abort"
        p, vol = c.player, float(c.settings.get("volume") or 0)
        try:
            if vol <= 0:
                return c.emit("toast", {"text": "음량이 0이에요. 음량을 올리면 들려요."})
            if self._alone() and p.playing and not p.paused:
                self._held = p.track
                p.pause()
                c.loop.call_soon_threadsafe(c._player_changed)
            end = time.monotonic() + 3
            while True:
                try:
                    out = speaker.Speaker(48000, 1024, 2, known=True)
                    break
                except speaker.Busy:
                    if stop.is_set() or time.monotonic() > end:
                        raise
                    time.sleep(.1)
            out.start()
            c.emit("tools_hear", {"state": "on", "a": a, "b": b, "ms": int(len(x) / 48)})
            y = (x * min(1.0, vol)).astype(np.float32)
            for at in range(0, len(y), 1024):
                if stop.is_set() or self._held is not None and p.playing and not p.paused:       # 그만 듣기, 또는 음악을 다시 틂
                    break
                part = y[at:at + 1024]
                out.write(part if len(part) == 1024 else np.concatenate((part, np.zeros((1024 - len(part), 2), np.float32))))
            else:
                how = "stop"
        except Exception as e:
            log.info("hear failed: %s", type(e).__name__)
            c.emit("toast", {"text": "스피커를 열지 못했어요. 소리가 나는 곳을 확인해 주세요."})
        finally:
            try:
                if out:
                    out.close(how)
            except Exception as e:
                log.info("hear not closed: %s", type(e).__name__)

            def done() -> None:
                if self._hear is stop:
                    self._hear = None
                    c.emit("tools_hear", {"state": "off"})
                if self._hear is None and self._held is not None:       # 이어서 다른 것을 들어 보는 중이면 그것이 끝난 뒤에
                    held, self._held = self._held, None
                    if p.track is held and p.paused:
                        p.resume()
                        c._player_changed()
            try:
                c.loop.call_soon_threadsafe(done)
            except RuntimeError:                          # 앱이 닫히는 중
                pass

    async def close(self) -> None:
        self.stop()
        self.hush()
        self._still()
        for _ in range(40):                              # 반쪽 파일을 치울 때까지 잠깐
            if not self._stop and not self._loud_task:
                break
            await asyncio.sleep(.05)


# -------------------------------------------------------------------- 끌어다 놓은 파일의 길(앱 창에서만)
def dropped(clear: bool = False) -> list[str]:
    """앱 창에 놓은 파일들. 웹 화면은 파일의 자리를 모르고, 창(pywebview)이 따로 받아 둠."""
    try:
        from webview.dom import _dnd_state as box
    except ImportError:
        return []
    got = [p for _, p in box["paths"]]
    box["paths"].clear()
    return [] if clear else list(dict.fromkeys(os.path.normpath(p) for p in got if os.path.exists(p)))


def take_drops() -> None:
    """창에게 놓은 파일의 자리를 받아 두라고 함. 창을 띄우기 전에 한 번."""
    from webview.dom import _dnd_state as box
    box["num_listeners"] = max(1, box["num_listeners"])


def forget() -> None:
    """앱을 지울 때(cleanup.py)."""
    Ledger().forget()
