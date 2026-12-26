"""곡을 디스코드가 받는 모양(Opus, 48kHz 스테레오, 20ms)으로 흘려보내며 인코딩.

한꺼번에 다 인코딩하지 않고 ffmpeg 출력을 읽는 대로 조각을 내보냅니다.
긴 곡도 바로 시작하고, 메모리를 적게 씁니다. 소리 크기는 칼리가 정한 기준(LUFS)에 맞춥니다.
"""
from __future__ import annotations

import asyncio
import sys
from collections import deque
from typing import AsyncIterator, Optional, Union

from .media import AudioError, Track, ffmpeg_input_args, tool
from .ogg import OggPacketReader, opus_audio_packets
from .timeline import Timeline


CUT_MS = 5000               # 끝까지 이만큼 넘게 남았는데 오류를 남기고 끝났으면 도중에 끊긴 것


def _line(start: Union[float, Timeline]) -> Timeline:
    return start if isinstance(start, Timeline) else Timeline(round(start * 1000))


def sound_filters(track: Track, start: Union[float, Timeline], lufs: Optional[float], fade_in_s: float = 0.0, fade_out_s: float = 0.0) -> str:
    """건너뛰기, 크기 맞추기, 배속, 시작에서 커지기, 끝에서 작아지기. 크기 맞추기가 먼저(작아지는 소리를 다시 키우지 않게).
    start: 시작할 자리(초)나, 배속과 건너뛸 구간까지 정한 Timeline."""
    line = _line(start)
    f = line.filters([f"loudnorm=I={lufs:g}:TP=-1.5:LRA=11"] if lufs is not None else [])
    if fade_in_s > 0:
        f.append(f"afade=t=in:st=0:d={fade_in_s:.3f}:curve=tri")
    left = line.length(track.duration_ms) / 1000
    if 0 < fade_out_s < left:
        f.append(f"afade=t=out:st={left - fade_out_s:.3f}:d={fade_out_s:.3f}:curve=tri")
    return ",".join(f)


async def opus_frames(track: Track, start: Union[float, Timeline], bitrate_k: int, lufs: Optional[float],
                      fade_in_s: float = 0.0, fade_out_s: float = 0.0) -> AsyncIterator[bytes]:
    ffmpeg = tool("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg가 없어요")
    filters = sound_filters(track, start, lufs, fade_in_s, fade_out_s)
    af = ["-af", filters] if filters else []
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", *ffmpeg_input_args(track, _line(start).start_ms / 1000),
           "-map", "0:a:0", "-vn", *af, "-ac", "2", "-ar", "48000", "-c:a", "libopus",
           "-b:a", f"{max(8, min(int(bitrate_k), 384))}k", "-frame_duration", "20", "-application", "audio",
           "-page_duration", "20000", "-f", "ogg", "pipe:1"]
    kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.PIPE, stdin=asyncio.subprocess.DEVNULL, **kw)
    reader = OggPacketReader()
    said: deque[bytes] = deque(maxlen=20)           # ffmpeg가 남긴 말의 끝부분. 안 읽어 두면 많이 쌓였을 때 ffmpeg가 멈춤

    async def listen() -> None:
        while part := await proc.stderr.read(2000):
            said.append(part)
    ear = asyncio.ensure_future(listen())
    sent = 0
    try:
        while True:
            chunk = await proc.stdout.read(8192)
            if not chunk:
                break
            for p in opus_audio_packets(reader.feed(chunk)):
                sent += 1
                yield p
        rc = await proc.wait()
        await asyncio.wait({ear}, timeout=1)
        err = b"".join(said).decode("utf-8", "replace").strip()
        # 받다가 끊기면 ffmpeg는 오류 없이 끝난 척함: 남은 길이를 보고 가려냄
        short = track.kind == "web" and err and track.duration_ms and _line(start).length(track.duration_ms) - sent * 20 > CUT_MS
        if rc != 0 or short:
            raise AudioError(err)
    finally:
        ear.cancel()
        if proc.returncode is None:
            proc.kill()
            try:
                await proc.wait()
            except Exception:
                pass
