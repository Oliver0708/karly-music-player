"""내 PC에서 혼자 듣기: ffmpeg로 풀어서(원래 샘플레이트 그대로, 32bit float) 스피커로 보냄.

장치가 그 샘플레이트를 받으면 하이레스(예: 96kHz)를 그대로 내보내고, 안 받으면 48kHz로 바꿉니다.
소리 장치가 없거나 sounddevice가 없으면 시간만 흐르는 '무음 출력'으로 동작합니다(시험, 서버 PC).
"""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from typing import Callable, Optional

from .media import Track, ffmpeg_input_args, tool

log = logging.getLogger("karly.player")
CHANNELS = 2
BLOCK = 2048


def _pick_rate(want: int) -> int:
    try:
        import sounddevice as sd
        for rate in [r for r in (want, 48000, 44100) if r]:
            try:
                sd.check_output_settings(samplerate=rate, channels=CHANNELS, dtype="float32")
                return rate
            except Exception:
                continue
    except Exception:
        pass
    return want or 48000


class LocalPlayer:
    def __init__(self, on_end: Callable[[Track], None], volume: float = 0.7,
                 on_error: Callable[[str], None] = lambda text: None):
        self.on_end = on_end
        self.on_error = on_error
        self.volume = volume
        self.track: Optional[Track] = None
        self.playing = False
        self.paused = False
        self.out_rate = 0
        self._base_ms = 0
        self._threads: list[threading.Thread] = []
        self._frames = 0                # 지금 곡에서 내보낸 샘플 수 (위치 계산)
        self._gen = 0                   # 곡이나 위치가 바뀔 때마다 늘어남(옛 스레드 정리)
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self.null_output = False
        self.error = ""

    # ---- 위치
    @property
    def position_ms(self) -> int:
        if not self.track or not self.out_rate:
            return self._base_ms
        return self._base_ms + int(self._frames * 1000 / self.out_rate)

    def state(self) -> dict:
        return {"playing": self.playing and not self.paused, "paused": self.paused,
                "position_ms": self.position_ms, "out_rate": self.out_rate, "volume": self.volume,
                "null_output": self.null_output, "error": self.error}

    # ---- 조작
    def play(self, track: Track, start_ms: int = 0) -> None:
        self.stop()
        self.track = track
        self._base_ms = max(0, int(start_ms))
        self._frames = 0
        self.playing, self.paused, self.error = True, False, ""
        self.out_rate = _pick_rate(track.sample_rate or 48000)
        with self._lock:
            self._gen += 1
            gen = self._gen
        th = threading.Thread(target=self._run, args=(track, gen), daemon=True)
        self._threads = [t for t in self._threads if t.is_alive()] + [th]
        th.start()

    def pause(self) -> None:
        if self.playing:
            self.paused = True

    def resume(self) -> None:
        if self.playing:
            self.paused = False

    def seek(self, pos_ms: int) -> None:
        if self.track:
            was_paused = self.paused
            self.play(self.track, pos_ms)
            self.paused = was_paused

    def set_volume(self, v: float) -> None:
        self.volume = max(0.0, min(1.0, float(v)))

    def stop(self) -> None:
        """멈추고 위치는 기억(다 같이 듣기가 끝나면 그 자리부터 다시 틀 수 있게)."""
        keep = self.position_ms
        with self._lock:
            self._gen += 1
        self.playing = False
        self.paused = False
        self._close()
        self._base_ms, self._frames, self.error = keep, 0, ""

    def quit(self, timeout: float = 2.0) -> bool:
        """앱을 끌 때: 멈추고 재생 스레드가 스피커를 다 닫을 때까지 기다림.
        소리를 쓰는 중에 프로그램이 끝나면 '예기치 않게 종료'가 뜸."""
        self.stop()
        until = time.monotonic() + timeout
        for t in self._threads:
            if t is not threading.current_thread():
                t.join(max(0.0, until - time.monotonic()))
        return not any(t.is_alive() for t in self._threads)

    def _close(self) -> None:
        """ffmpeg만 끊음. 스피커는 그걸 쓰는 재생 스레드가 직접 닫음: 소리를 쓰는 도중에
        다른 스레드가 닫으면 PortAudio가 -9986 오류를 냄."""
        p, self._proc = self._proc, None
        if p and p.poll() is None:
            p.kill()

    # ---- 본체 (스레드)
    def _run(self, track: Track, gen: int) -> None:
        ffmpeg = tool("ffmpeg")
        if not ffmpeg:
            self.error, self.playing = "ffmpeg가 없어요", False
            return
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
               *ffmpeg_input_args(track, self._base_ms / 1000), "-map", "0:a:0", "-vn",
               "-ac", str(CHANNELS), "-ar", str(self.out_rate), "-f", "f32le", "pipe:1"]
        kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, **kw)
        except OSError as e:
            self.error, self.playing = f"재생 실패: {e}", False
            return
        if gen != self._gen:
            proc.kill()
            return
        self._proc = proc
        bytes_per_frame = 4 * CHANNELS
        out = self._open_output()
        got_any = False
        try:
            while gen == self._gen:
                if self.paused:
                    time.sleep(0.05)
                    continue
                raw = proc.stdout.read(BLOCK * bytes_per_frame)
                if not raw:
                    if not got_any and gen == self._gen:       # 한 조각도 못 받음: 곡이 끝난 게 아니라 못 연 것
                        self.error = "음원을 열지 못했어요. 잠시 뒤 다시 눌러 주세요."
                    break
                got_any = True
                n = len(raw) // bytes_per_frame
                if out is None:                      # 무음 출력: 재생 속도로 시간만 흐름
                    time.sleep(n / self.out_rate)
                else:
                    import numpy as np
                    a = np.frombuffer(raw[:n * bytes_per_frame], dtype=np.float32).reshape(-1, CHANNELS)
                    out.write((a * (self.volume ** 2)).astype(np.float32))   # 귀에 자연스럽게 제곱 곡선
                if gen == self._gen:
                    self._frames += n
        except Exception as e:
            if gen == self._gen:                         # 이미 넘긴 옛 곡의 오류는 지금 곡에 표시하지 않음
                log.warning("playback error: %s", e)
                self.error = f"재생 오류: {type(e).__name__}"
        finally:
            proc.kill() if proc.poll() is None else None
            if out is not None:
                try:
                    out.stop() if gen == self._gen else out.abort()   # 끝까지 튼 곡은 남은 소리까지, 넘긴 곡은 바로 끊음
                    out.close()
                except Exception as e:
                    log.info("speaker close: %s", e)
            if gen == self._gen:
                self._close()
                self.playing = False
                if self.error:
                    log.warning("local playback failed: %s", self.error)
                    self.on_error(self.error)
                else:
                    self.on_end(track)

    def _open_output(self):
        try:
            import sounddevice as sd
            s = sd.OutputStream(samplerate=self.out_rate, channels=CHANNELS, dtype="float32", blocksize=BLOCK)
            s.start()
            self.null_output = False
            return s
        except Exception as e:
            log.info("no audio output, using silent clock: %s", e)
            self.null_output = True
            return None
