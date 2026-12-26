"""내 PC에서 혼자 듣기: ffmpeg로 풀어서(원래 샘플레이트 그대로, 32bit float) 스피커로 보냄.

장치가 그 샘플레이트를 받으면 하이레스(예: 96kHz)를 그대로 내보내고, 안 받으면 48kHz로 바꿉니다.
곡이 저절로 끝날 때는 다음 곡과 겹치게 할 수 있습니다(plan_fade). 두 곡을 저마다 스피커로 내보내고 크기만 바꿉니다.
소리 장치가 없거나 sounddevice가 없으면 시간만 흐르는 '무음 출력'으로 동작합니다(시험, 서버 PC).
"""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from collections import deque
from typing import Callable, Optional

from .media import AudioError, Track, ffmpeg_input_args, tool
from .timeline import Timeline

log = logging.getLogger("karly.player")
CHANNELS = 2
BLOCK = 2048
HOLD_MS = 3000                  # 겹치기 이만큼 전에 다음 곡을 미리 풀어 놓음
LATE_MS = 500
CUT_MS = 5000                   # 링크 곡이 끝까지 이만큼 넘게 남았는데 오류를 남기고 끝났으면 도중에 끊긴 것
SPEAKER = threading.Lock()      # 스피커를 열고, 켜고, 끊고, 닫는 건 한 번에 하나씩. 두 곡을 동시에 끊으면 Mac에서 서로 기다리다 멈출 수 있음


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


class Voice:
    """스피커로 나가는 곡 하나. 곡이 겹치는 동안에는 둘이 같이 나감(저마다 자기 샘플레이트로)."""

    def __init__(self, track: Track, start_ms: int, gen: int, speed: float = 1.0):
        self.line = Timeline(start_ms, speed, track.skips)       # 배속과 건너뛸 구간: 내보낸 만큼이 곡의 어디인지
        self.track, self.base_ms, self.gen = track, self.line.start_ms, gen
        self.rate = _pick_rate(track.sample_rate or 48000)
        self.frames = 0                          # 내보낸 샘플 수
        self.go = threading.Event()              # 다음 곡은 미리 풀어 놓고 이 신호를 기다림
        self.ready = False                       # 첫 조각과 스피커까지 준비됨
        self.dropped = False                     # 준비했지만 안 쓰게 됨
        self.null = False                        # 소리 장치가 없음
        self.proc: Optional[subprocess.Popen] = None
        self.fade_in = self.fade_out = 0         # 겹치는 길이(샘플)
        self.out_from = 0                        # 작아지기 시작한 자리(샘플)

    @property
    def pos_ms(self) -> int:
        return self.line.at(self.frames * 1000 / self.rate)

    @property
    def left_ms(self) -> float:
        """끝까지 남은 실제 시간(배속과 건너뛸 구간을 셈)."""
        return self.line.length(self.track.duration_ms) - self.frames * 1000 / self.rate

    @property
    def done(self) -> bool:
        return bool(self.fade_out) and self.frames >= self.out_from + self.fade_out

    def gain(self, n: int):
        """이번 조각의 크기. 겹치지 않을 때는 None(원음 그대로)."""
        if not self.fade_out and self.frames >= self.fade_in:
            return None
        import numpy as np
        g = np.ones((n, 1), dtype=np.float32)
        if self.fade_in:
            g *= np.clip((np.arange(n) + self.frames) / self.fade_in, 0.0, 1.0)[:, None]
        if self.fade_out:
            g *= np.clip(1.0 - (np.arange(n) + self.frames - self.out_from) / self.fade_out, 0.0, 1.0)[:, None]
        return g


class LocalPlayer:
    def __init__(self, on_end: Callable[[Track], None], volume: float = 0.7,
                 on_error: Callable[[str], None] = lambda text: None,
                 on_cross: Callable[[Track, Track, int], None] = lambda old, new, gen: None,
                 on_change: Callable[[], None] = lambda: None,
                 on_broken: Optional[Callable[[Track, int, AudioError, int, bool], None]] = None):
        self.on_end = on_end
        self.on_error = on_error
        self.on_cross = on_cross        # 다음 곡과 겹치기 시작함(이때부터 다음 곡이 지금 곡)
        self.on_change = on_change
        self.on_broken = on_broken      # 링크 곡의 음원을 못 열거나 끊김: (곡, 위치, 까닭, gen, 미리 풀던 다음 곡인지)
        self.volume = volume
        self.speed = 1.0
        self.track: Optional[Track] = None
        self.playing = False
        self.paused = False
        self.out_rate = 0
        self._base_ms = 0
        self._threads: list[threading.Thread] = []
        self._gen = 0                   # 사람이 곡이나 위치를 바꿀 때마다 늘어남(옛 스레드 정리). 겹쳐서 넘어갈 때는 그대로
        self._lock = threading.Lock()
        self._procs: set[subprocess.Popen] = set()
        self._voice: Optional[Voice] = None                     # 지금 곡
        self._ended: Optional[Voice] = None                     # 끝까지 튼 곡(위치를 그 끝으로 보여 줌)
        self._tail: Optional[Voice] = None                      # 겹치며 작아지는 앞 곡
        self._plan: Optional[tuple[Track, int]] = None          # (다음 곡, 겹치는 ms)
        self._held: Optional[Voice] = None                      # 미리 풀어 둔 다음 곡
        self.null_output = False
        self.error = ""

    # ---- 위치
    @property
    def position_ms(self) -> int:
        v = self._voice or self._ended
        if not self.track or v is None:
            return self._base_ms
        return v.pos_ms

    @property
    def at_end(self) -> bool:
        """끝까지 튼 채로 멈춰 있음(다시 누르면 처음부터여야 함)."""
        v = self._ended
        return v is not None and v.track.duration_ms > 0 and v.left_ms < 1500

    @property
    def left_ms(self) -> float:
        v = self._voice
        return v.left_ms if v else 0.0

    @property
    def gen(self) -> int:
        return self._gen

    def state(self) -> dict:
        return {"playing": self.playing and not self.paused, "paused": self.paused,
                "position_ms": self.position_ms, "speed": self.speed, "out_rate": self.out_rate, "volume": self.volume,
                "null_output": self.null_output, "error": self.error, "fading": self._tail is not None}

    # ---- 조작
    def play(self, track: Track, start_ms: int = 0, paused: bool = False) -> None:
        self.stop()
        self.track = track
        with self._lock:
            self._gen += 1
            v = Voice(track, start_ms, self._gen, self.speed)
            v.go.set()
            self._take(v)
        self.playing, self.paused, self.error = True, paused, ""
        self._spawn(v)

    def _take(self, v: Voice) -> None:
        """v를 지금 곡으로."""
        self._voice, self._ended, self.track = v, None, v.track
        self._base_ms, self.out_rate, self.null_output = v.base_ms, v.rate, v.null

    def _spawn(self, v: Voice) -> None:
        th = threading.Thread(target=self._run, args=(v,), daemon=True)
        self._threads = [t for t in self._threads if t.is_alive()] + [th]
        th.start()

    def park(self, track: Track, pos_ms: int) -> None:
        """틀지는 않고 자리만 잡아 둠: 재생을 누르면 그 자리부터."""
        self.track, self._ended, self._base_ms = track, None, pos_ms

    def pause(self) -> None:
        if self.playing:
            self.paused = True

    def resume(self) -> None:
        if self.playing:
            self.paused = False

    def seek(self, pos_ms: int) -> None:
        if self.track:
            self.play(self.track, pos_ms, **({"paused": True} if self.paused else {}))

    def set_speed(self, v: float) -> None:
        """배속. 듣는 중이면 지금 자리에서 바로 바뀜(자리 옮기기와 같은 방식)."""
        if v == self.speed:
            return
        self.speed = v
        if self.playing:
            self.seek(self.position_ms)

    def set_volume(self, v: float) -> None:
        self.volume = max(0.0, min(1.0, float(v)))

    def plan_fade(self, now: Track, nxt: Optional[Track], fade_ms: int = 0) -> None:
        """지금 곡(now)이 저절로 끝날 때 nxt와 fade_ms 동안 겹치게 해 둠. nxt가 없으면 그 계획을 없앰.
        곡을 바꾸거나 멈추거나 자리를 옮기면 계획도 없어지므로 다시 불러야 함."""
        with self._lock:
            plan = (nxt, fade_ms) if nxt is not None and fade_ms > 0 and self._voice and self._voice.track is now else None
            old = self._plan
            if (plan is None and old is None) or (plan and old and plan[0] is old[0] and plan[1] == old[1]):
                return                                          # 그대로
            self._plan = plan
            self._drop_held()

    def _drop_held(self) -> None:
        v, self._held = self._held, None
        if v:
            v.dropped = True
            if v.proc and v.proc.poll() is None:
                v.proc.kill()

    def stop(self) -> None:
        """멈추고 위치는 기억(다 같이 듣기가 끝나면 그 자리부터 다시 틀 수 있게)."""
        with self._lock:
            keep = self.position_ms
            self._gen += 1
            self._voice = self._ended = self._tail = self._plan = None
            self._drop_held()
            self.playing = False
            self.paused = False
            self._base_ms, self.error = keep, ""
        self._close()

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
        for p in list(self._procs):
            if p.poll() is None:
                p.kill()

    # ---- 겹치기 (지금 곡의 스레드가 부름)
    def _maybe_cross(self, v: Voice) -> None:
        plan = self._plan
        if plan is None or v is not self._voice:
            return
        nxt, fade_ms = plan
        left = v.left_ms - fade_ms
        if left > HOLD_MS:
            return
        with self._lock:
            if v.gen != self._gen or v is not self._voice or self._plan is not plan:
                return
            if left > 0:
                if self._held is None:                          # 조금 앞서 다음 곡을 풀어 놓기 시작
                    self._held = Voice(nxt, 0, v.gen, self.speed)
                    self._spawn(self._held)
                return
            held, self._plan = self._held, None
            # 준비가 안 됐거나, 스피커를 하나 더 못 열었거나, 이미 겹칠 자리를 한참 지났으면 겹치지 않고 보통대로 넘어감
            if held is None or not held.ready or (held.null and not v.null) or left < -LATE_MS:
                self._drop_held()
                if held is not None and not held.ready:
                    self._broken(held, "겹칠 때까지 열리지 않음", True)
                return
            v.fade_out, v.out_from = max(1, v.rate * fade_ms // 1000), v.frames
            held.fade_in = max(1, held.rate * fade_ms // 1000)
            self._held, self._tail = None, v
            self._take(held)
            held.go.set()
        self.on_cross(v.track, held.track, v.gen)

    def _broken(self, v: Voice, said: str, held: bool = False) -> bool:
        """링크 곡의 음원을 못 씀: 까닭을 기록하고 core에 알림(새 주소로 다시 해 보게)."""
        e = AudioError(said)
        log.warning("음원을 열지 못함%s: %s (%s), 위치 %d초", " (미리 준비하던 다음 곡)" if held else "", e, e.why, v.pos_ms // 1000)
        if v.track.kind != "web" or self.on_broken is None:
            return False
        self.on_broken(v.track, v.pos_ms, e, v.gen, held)
        return True

    # ---- 본체 (스레드)
    def _run(self, v: Voice) -> None:
        def live() -> bool:
            return v.gen == self._gen and not v.dropped

        def fail(text: str) -> None:
            if live() and v is self._voice:
                self.error, self.playing = text, False
        ffmpeg = tool("ffmpeg")
        if not ffmpeg:
            return fail("ffmpeg가 없어요")
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin",
               *ffmpeg_input_args(v.track, v.base_ms / 1000), "-map", "0:a:0", "-vn",
               *(["-af", ",".join(v.line.filters())] if not v.line.plain else []),
               "-ac", str(CHANNELS), "-ar", str(v.rate), "-f", "f32le", "pipe:1"]
        kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **kw)
        except OSError as e:
            return fail(f"재생 실패: {e}")
        self._procs.add(proc)
        v.proc = proc
        said: deque[bytes] = deque(maxlen=20)        # ffmpeg가 남긴 말의 끝부분: 못 열었을 때 까닭을 알려고

        def listen() -> None:
            for part in iter(lambda: proc.stderr.read1(2000), b""):
                said.append(part)
        ear = threading.Thread(target=listen, daemon=True)
        ear.start()

        def last_words() -> str:
            ear.join(1.0)
            return b"".join(said).decode("utf-8", "replace").strip()
        if not live():
            proc.kill()
            self._procs.discard(proc)
            return
        bytes_per_frame = 4 * CHANNELS
        got_any = failed = False
        broken = ""                                  # 링크 곡을 못 열었거나 도중에 끊김: ffmpeg가 남긴 말
        raw, due = b"", 0.0
        out = self._open_output(v)
        try:
            if not v.go.is_set():                    # 겹칠 다음 곡: 첫 조각까지 받아 두고 신호를 기다림
                raw = proc.stdout.read(BLOCK * bytes_per_frame)
                v.ready = bool(raw)
                if not raw and live():
                    self._broken(v, last_words(), True)
                while live() and not v.go.wait(0.02):
                    pass
            if out is not None and live():
                try:
                    with SPEAKER:
                        out.start()
                except Exception as e:
                    out = self._no_speaker(v, e, out)
            while live() and not v.done:
                if self.paused:
                    due = 0.0
                    time.sleep(0.05)
                    continue
                self._maybe_cross(v)
                raw = raw or proc.stdout.read(BLOCK * bytes_per_frame)
                if not raw:
                    if live() and v is self._voice:
                        cut = got_any and v.track.kind == "web" and v.track.duration_ms and v.left_ms > CUT_MS
                        if not got_any or cut:                    # 한 조각도 못 받았거나 도중에 끊김: 곡이 끝난 게 아님
                            words = last_words()
                            if not got_any or words:
                                broken = words or "ffmpeg가 말없이 끝남"
                    break
                got_any = True
                n = len(raw) // bytes_per_frame
                if out is None:                      # 무음 출력: 재생 속도로 시간만 흐름
                    now = time.monotonic()           # 조금씩 늦게 깨어나도 밀리지 않게, 다음에 깰 시각을 이어서 셈
                    due = max(due or now, now - 1.0) + n / v.rate
                    time.sleep(max(0.0, due - now))
                else:
                    import numpy as np
                    a = np.frombuffer(raw[:n * bytes_per_frame], dtype=np.float32).reshape(-1, CHANNELS)
                    g = v.gain(n)
                    if g is not None:
                        a = a * g
                    out.write((a * (self.volume ** 2)).astype(np.float32))   # 귀에 자연스럽게 제곱 곡선
                raw = b""
                with self._lock:
                    v.frames += n
        except Exception as e:
            failed = True
            if live():                               # 이미 넘긴 옛 곡의 오류는 지금 곡에 표시하지 않음
                log.warning("playback error: %s", e)
                if v is self._voice:
                    self.error = f"재생 오류: {type(e).__name__}"
        finally:
            proc.kill() if proc.poll() is None else None
            self._procs.discard(proc)
            if out is not None:
                try:
                    with SPEAKER:
                        if v.go.is_set():
                            out.stop() if live() and not failed else out.abort()   # 끝까지 튼 곡은 남은 소리까지, 넘긴 곡은 바로 끊음
                        out.close()
                except Exception as e:
                    log.info("speaker close: %s", e)
            with self._lock:
                mine = v.gen == self._gen and v is self._voice
                if mine:
                    self.playing, self._voice, self._ended, self._plan = False, None, v, None
                    self._drop_held()
                faded = self._tail is v
                if faded:
                    self._tail = None
            if mine:
                if broken and self._broken(v, broken):
                    pass
                elif broken or self.error:
                    self.error = self.error or "이 파일을 열지 못했어요. 파일이 없어졌거나 깨졌을 수 있어요."
                    log.warning("local playback failed: %s", self.error)
                    self.on_error(self.error)
                else:
                    self.on_end(v.track)
            elif faded:
                self.on_change()

    def _open_output(self, v: Voice):
        """스피커 하나를 열어 둠(소리는 start부터)."""
        try:
            import sounddevice as sd
            with SPEAKER:
                return sd.OutputStream(samplerate=v.rate, channels=CHANNELS, dtype="float32", blocksize=BLOCK)
        except Exception as e:
            return self._no_speaker(v, e)

    def _no_speaker(self, v: Voice, e: Exception, out=None) -> None:
        log.info("no audio output, using silent clock: %s", e)
        if out is not None:
            with SPEAKER:
                out.close()
        v.null = True
        if v is self._voice:
            self.null_output = True
        return None
