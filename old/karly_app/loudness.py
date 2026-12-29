"""소리 크기 맞추기: 곡마다 다른 소리 크기를 비슷하게.

곡 하나를 끝까지 재서(ffmpeg의 ebur128) 그 곡 전체에 같은 만큼만 키우거나 줄입니다. 큰 곳과 작은 곳의 차이는 그대로입니다(누르지 않음).
작은 곡은 가장 큰 소리가 넘치지 않는 데까지만 키웁니다. 잰 값은 loudness.json에 적어 두어 다음부터는 첫소리부터 맞습니다.
처음 듣는 곡은 다음 곡이면 미리 재 두고, 바로 누른 곡이면 짐작한 크기로 시작해 재는 대로(몇 초) 천천히 맞춥니다.
통화방으로 보내는 소리는 칼리의 기준으로 따로 맞추므로(encoder.py) 여기서 건드리지 않습니다.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from statistics import median
from typing import Callable, Optional

from . import paths
from .media import Track, ffmpeg_input_args, tool, video_id

log = logging.getLogger("karly.loudness")
TARGET = -16.0              # 칼리와 같은 크기(LUFS). 이보다 크게 잡으면 작은 곡을 거기까지 못 키워서 덜 비슷해짐
ROOM = -1.0                 # 키울 때 가장 큰 소리가 이 위로 안 가게(dB)
LOWEST = -14.0              # 줄이는 데의 끝
GUESS, GUESS_FROM = -5.0, 5     # 처음 듣는 곡: 요즘 곡의 흔한 값. 잰 곡이 이만큼 모이면 그 곡들의 가운데 값
KEEP = 4000                 # 적어 두는 곡 수
LINK_MAX_MS, FILE_MAX_MS = 20 * 60_000, 3 * 3600_000      # 이보다 긴 것은 재지 않음(한 시간짜리 모음을 통째로 더 받지 않게)
MEASURE_S, REST_S = 240, 900    # 재는 시간의 끝, 못 잰 곡을 다시 재 볼 때까지
_I = re.compile(r"\bI:\s+(-?[\d.]+) LUFS")
_PEAK = re.compile(r"\bPeak:\s+(-?[\d.]+|-inf) dBFS")
_TIME = re.compile(r"\btime=(\d+):(\d+):([\d.]+)")
SHORT_MS = 5000              # 알려진 길이보다 이만큼 넘게 덜 읽었으면 도중에 끊긴 것(앞부분만 잰 값은 안 씀)


def name_of(t: Track) -> str:
    """적어 둘 이름. 곡 이름이나 폴더가 파일에 남지 않게 짧은 지문만."""
    had = t.__dict__.get("_loud_name")
    if had and had[0] == (t.page_url, t.src if t.kind == "file" else ""):
        return had[1]
    if t.kind == "web":
        what = video_id(t.page_url) or t.page_url
    elif t.kind == "file":
        try:
            st = os.stat(t.src)
            what = f"{t.src}|{st.st_size}|{int(st.st_mtime)}"
        except OSError:
            what = ""
    else:
        what = ""
    name = hashlib.sha256(what.encode("utf-8", "replace")).hexdigest()[:20] if what else ""
    t.__dict__["_loud_name"] = ((t.page_url, t.src if t.kind == "file" else ""), name)
    return name


def db_for(loud: float, peak: float) -> float:
    """잰 크기와 가장 큰 소리 → 곡 전체에 걸 크기(dB)."""
    if loud < -60:                                          # 소리가 거의 없는 곡
        return 0.0
    db = TARGET - loud
    return round(max(LOWEST, db) if db <= 0 else max(0.0, min(db, ROOM - peak)), 2)


def command(t: Track) -> list[str]:
    return [tool("ffmpeg") or "ffmpeg", "-hide_banner", "-loglevel", "info", "-nostats", "-nostdin", "-threads", "1", *ffmpeg_input_args(t, 0.0), "-map", "0:a:0", "-vn",
            "-af", "aformat=channel_layouts=stereo,ebur128=peak=true:framelog=verbose", "-c:a", "pcm_f32le", "-f", "null", "-"]


class Loudness:
    def __init__(self, on_new: Callable[[], None] = lambda: None) -> None:
        self.on = False
        self.on_new = on_new
        self.path: Path = paths.data_dir() / "loudness.json"
        self.songs: dict[str, tuple[float, float]] = {}
        self._rest: dict[str, float] = {}                   # 못 잰 곡 → 다시 재 볼 때
        self._proc: Optional[subprocess.Popen] = None
        self._job: Optional[tuple] = None                   # 재는 중인 일 (이름,)
        self._closed = False
        self._lock = threading.Lock()
        try:
            for k, v in json.loads(self.path.read_text(encoding="utf-8"))["songs"].items():
                self._put(str(k)[:40], float(v[0]), float(v[1]))
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as e:      # 다시 재면 되는 것이라 그냥 새로 시작
            log.warning("loudness.json not readable: %s", type(e).__name__)
            self.songs.clear()

    def _put(self, name: str, loud: float, peak: float) -> None:
        if not (-100 <= loud <= 20 and -100 <= peak <= 40):
            raise ValueError("소리 크기가 아님")
        self.songs.pop(name, None)
        self.songs[name] = (loud, peak)

    def db(self, t: Track) -> float:
        """이 곡에 걸 크기(dB). 꺼져 있거나 같이 듣는 사람이 보내 주는 소리면 0. 재생 스레드가 조각마다 부르므로 가벼워야 함."""
        if not self.on or not (name := name_of(t)):
            return 0.0
        had = self.songs.get(name)
        if had:
            return db_for(*had)
        if "_loud_guess" not in t.__dict__:                 # 듣는 도중에 짐작이 바뀌지 않게 곡마다 한 번만
            t.__dict__["_loud_guess"] = self.guess()
        return t.__dict__["_loud_guess"]

    def guess(self) -> float:
        songs = list(self.songs.values())[-50:]
        return min(0.0, round(median(db_for(*v) for v in songs), 1)) if len(songs) >= GUESS_FROM else GUESS

    # ---- 재기
    def look(self, *songs: Optional[Track]) -> None:
        """1초마다: 앞에 있는 곡부터, 모르는 곡 하나를 뒤에서 잼. 이제 필요 없는 곡을 재고 있으면 그만둠."""
        want = [t for t in songs if t is not None and self._can(t)] if self.on and not self._closed else []
        with self._lock:
            t = next((t for t in want if (n := name_of(t)) not in self.songs and time.monotonic() >= self._rest.get(n, 0)), None)
            if self._job and t is not None and self._job[0] == name_of(t):
                return
            self._kill()
            if t is None:
                return
            job = self._job = (name_of(t),)
        threading.Thread(target=self._measure, args=(t, job), daemon=True).start()

    @staticmethod
    def _can(t: Track) -> bool:
        return bool(t.src and name_of(t)) and 0 < t.duration_ms <= (LINK_MAX_MS if t.kind == "web" else FILE_MAX_MS)

    def _measure(self, t: Track, job: tuple) -> None:
        got, name, began = None, job[0], time.monotonic()
        try:
            got = self._run(command(t), t.duration_ms, job)
        except Exception as e:
            log.info("소리 크기를 못 잼: %s", type(e).__name__)
        with self._lock:
            if self._job is not job or self._closed:        # 그만두게 했음
                return
            self._job = self._proc = None
            if got:
                try:
                    self._put(name, *got)
                except ValueError:
                    got = None
            if not got:
                self._rest[name] = time.monotonic() + REST_S
                return
        log.info("소리 크기 잼: %.1f LUFS, 가장 큰 소리 %.1f dB, 맞춤 %+.1f dB (%.1f초 걸림)", *got, db_for(*got), time.monotonic() - began)
        self.save()
        self.on_new()

    def _run(self, cmd: list[str], length_ms: int, job: tuple) -> Optional[tuple[float, float]]:
        # 듣는 일이 먼저: 다른 프로그램에 늘 양보하게(윈도우는 낮은 순위, Mac과 리눅스는 nice)
        kw = {"creationflags": 0x08000000 | 0x00004000} if sys.platform == "win32" else {}
        if sys.platform != "win32" and os.path.exists("/usr/bin/nice"):
            cmd = ["/usr/bin/nice", "-n", "10", *cmd]
        with self._lock:
            if self._job is not job or self._closed:
                return None
            proc = self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **kw)
        stop = threading.Timer(MEASURE_S, proc.kill)
        stop.start()
        tail = b""
        try:
            for part in iter(lambda: proc.stderr.read1(4000), b""):
                tail = (tail + part)[-4000:]
            code = proc.wait()
        finally:
            stop.cancel()
            proc.stderr.close()
        text = tail.decode("utf-8", "replace")
        loud, peak, at = _I.findall(text), _PEAK.findall(text), _TIME.findall(text)
        read = (int(at[-1][0]) * 3600 + int(at[-1][1]) * 60 + float(at[-1][2])) * 1000 if at else 0
        if code or not loud or not peak or read < length_ms - SHORT_MS:
            return None
        return float(loud[-1]), -100.0 if peak[-1] == "-inf" else float(peak[-1])

    def _kill(self) -> None:
        self._job, proc, self._proc = None, self._proc, None
        if proc and proc.poll() is None:
            proc.kill()

    def save(self) -> None:
        with self._lock:
            for k in list(self.songs)[:-KEEP]:
                del self.songs[k]
            data = {"v": 1, "songs": {k: list(v) for k, v in self.songs.items()}}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            log.info("loudness.json not saved: %s", type(e).__name__)

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._kill()
