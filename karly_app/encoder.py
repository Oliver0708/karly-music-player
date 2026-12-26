"""곡을 디스코드가 받는 모양(Opus, 48kHz 스테레오, 20ms)으로 흘려보내며 인코딩.

한꺼번에 다 인코딩하지 않고 ffmpeg 출력을 읽는 대로 조각을 내보냅니다.
긴 곡도 바로 시작하고, 메모리를 적게 씁니다. 소리 크기는 칼리가 정한 기준(LUFS)에 맞춥니다.
"""
from __future__ import annotations

import asyncio
import sys
from typing import AsyncIterator, Optional

from .media import Track, ffmpeg_input_args, tool
from .ogg import OggPacketReader, opus_audio_packets


def sound_filters(track: Track, start_s: float, lufs: Optional[float], fade_in_s: float = 0.0, fade_out_s: float = 0.0) -> str:
    """크기 맞추기, 시작에서 커지기, 끝에서 작아지기. 크기 맞추기가 먼저(작아지는 소리를 다시 키우지 않게)."""
    f = [f"loudnorm=I={lufs:g}:TP=-1.5:LRA=11"] if lufs is not None else []
    if fade_in_s > 0:
        f.append(f"afade=t=in:st=0:d={fade_in_s:.3f}:curve=tri")
    left = track.duration_ms / 1000 - start_s
    if 0 < fade_out_s < left:
        f.append(f"afade=t=out:st={left - fade_out_s:.3f}:d={fade_out_s:.3f}:curve=tri")
    return ",".join(f)


async def opus_frames(track: Track, start_s: float, bitrate_k: int, lufs: Optional[float],
                      fade_in_s: float = 0.0, fade_out_s: float = 0.0) -> AsyncIterator[bytes]:
    ffmpeg = tool("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg가 없어요")
    filters = sound_filters(track, start_s, lufs, fade_in_s, fade_out_s)
    af = ["-af", filters] if filters else []
    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", *ffmpeg_input_args(track, start_s),
           "-map", "0:a:0", "-vn", *af, "-ac", "2", "-ar", "48000", "-c:a", "libopus",
           "-b:a", f"{max(8, min(int(bitrate_k), 384))}k", "-frame_duration", "20", "-application", "audio",
           "-page_duration", "20000", "-f", "ogg", "pipe:1"]
    kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.PIPE, stdin=asyncio.subprocess.DEVNULL, **kw)
    reader = OggPacketReader()
    try:
        while True:
            chunk = await proc.stdout.read(8192)
            if not chunk:
                break
            for p in opus_audio_packets(reader.feed(chunk)):
                yield p
        rc = await proc.wait()
        if rc != 0:
            err = (await proc.stderr.read()).decode("utf-8", "replace").strip()
            raise RuntimeError(f"ffmpeg 오류: {err[-300:]}")
    finally:
        if proc.returncode is None:
            proc.kill()
            try:
                await proc.wait()
            except Exception:
                pass
