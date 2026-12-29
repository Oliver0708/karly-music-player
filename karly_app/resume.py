"""앱을 껐다 켜도 대기열과 듣던 자리가 그대로 있게.

설정 폴더에 두 파일만 둠: queue.json(대기열과 차례)은 대기열이 바뀔 때, place.json(지금 곡과 자리)은 듣는 동안 10초마다와 끌 때.
다 쓴 다음에 이름을 바꾸므로 도중에 꺼져도 반쪽이 남지 않고, 못 읽는 파일이면 빈 대기열로 켜짐. '모두 지우고 닫기'가 폴더째 지움.
다시 켜면 멈춘 채로 자리만 잡아 둠: 재생을 누르기 전에는 소리도, 들은 기록도, 디스코드 상태도, 비슷한 곡 찾기도 없음.
새 버전으로 바꾸느라 앱이 스스로 닫혔을 때만, 혼자 듣던 곡을 새 앱이 이어서 틂.
음원 주소는 몇 시간이면 못 쓰게 되므로 적지 않고 틀 때 새로 찾음. 신청한 친구의 이름도 적지 않음(그 방은 이미 끝났음).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Optional

from . import paths
from .media import Track
from .moods import home_ok
from .timeline import speed_of
from .titles import joined

log = logging.getLogger("karly.resume")
KEEP = 5000                  # 적어 두는 곡 수. 더 길면 지금 곡에 가까운 쪽부터
EVERY_S = 10.0               # 듣는 동안 자리를 적는 틈
GO_S = 900                   # 새 버전으로 바꾸려고 닫은 지 이보다 오래됐으면 스스로 틀지 않음
WAIT_S = 60.0                # 새로 켠 뒤 칼리의 확인을 이만큼까지 기다렸다 이어서 틂
END_MS = 1500                # 끝에서 이만큼도 안 남은 자리면 처음부터


def _num(v: Any, most: int = 10 ** 9) -> int:
    return max(0, min(most, int(v))) if type(v) in (int, float) and v == v and abs(v) < 1e15 else 0


def row_of(t: Track) -> Optional[dict]:
    """적어 둘 것. 링크 곡은 페이지 주소, 내 PC 곡은 파일의 자리."""
    r: dict = {"id": t.id, "title": t.title, "artist": t.artist, "album": t.album, "ms": t.duration_ms, "fmt": t.fmt, "hires": t.hires, "rate": t.sample_rate}
    if t.kind == "web" and t.page_url:
        r.update(url=t.page_url, thumb=t.thumb)
    elif t.kind == "file" and t.src:
        r.update(path=t.src)
    else:
        return None
    return {k: v for k, v in {**r, "auto": t.auto, "home": t.home, "cover": t.cover}.items() if v}


def track_from(r: Any) -> Optional[Track]:
    """적어 둔 줄 → 곡. 이상한 줄은 그 줄만 버림. 모르는 링크를 열어도 되는지는 틀 때 media._door가 정함."""
    if not isinstance(r, dict):
        return None
    text = lambda k, n=200: joined(r[k])[:n] if isinstance(r.get(k), str) else ""
    t = Track(title=text("title", 300) or "제목 없음", artist=text("artist"), album=text("album"), duration_ms=_num(r.get("ms")),
              fmt=text("fmt", 60), hires=r.get("hires") is True, sample_rate=_num(r.get("rate"), 800_000), auto=r.get("auto") is True, home=home_ok(r.get("home")), cover=text("cover", 100))
    url, path = r.get("url"), r.get("path")
    if isinstance(url, str) and re.fullmatch(r"https?://\S{1,2000}", url):
        t.kind, t.page_url, t.thumb = "web", url, r["thumb"] if str(r.get("thumb") or "").startswith("https://") else ""
    elif isinstance(path, str) and os.path.isabs(path) and "\0" not in path:
        t.src = path
    else:
        return None
    if isinstance(r.get("id"), str) and re.fullmatch(r"[0-9a-f]{12}", r["id"]):
        t.id = r["id"]                                       # 칼리가 이어서 틀던 곡을 알아볼 이름이라 그대로
    return t


def write(path: Path, data: dict) -> None:
    """다 쓰고 디스크에 닿은 다음에 이름을 바꿈: 전기가 나가도 옛것이나 새것 가운데 하나가 온전히 남음."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, separators=(",", ":")))     # 깨진 글자가 든 파일 이름도 그대로 돌아오게 \u로 적음
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read(path: Path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as e:
        log.warning("%s을 읽지 못함: %s", path.name, type(e).__name__)
        return {}


class Resume:
    def __init__(self, core):
        self.core = core
        self.still: Optional[Track] = None       # 되살린 채 아직 안 튼 곡
        self.quiet = False                       # 디스코드가 켜져서 같이 열린 앱(main.py): 스스로 틀지 않음
        self._on = False                         # 앱을 켠 뒤부터(core.start) 끌 때까지만 적음
        self._dirty = False
        self._job: Optional[asyncio.Future] = None
        self._place: tuple = ()                  # 마지막으로 적은 곡과 자리
        self._place_at = 0.0
        self._go: Optional[tuple] = None         # 이어서 틀 것: (배속, 이때까지, 그때의 _prep_gen)
        self._woke = False

    @staticmethod
    def _files() -> tuple[Path, Path]:
        return paths.data_dir() / "queue.json", paths.data_dir() / "place.json"

    # ---------------------------------------------------------------- 켤 때
    def load(self) -> None:
        """무엇이 잘못돼도 앱은 켜짐."""
        self._on = True
        try:
            if not self.core.queue:
                self._load()
        except Exception as e:
            log.warning("대기열을 되살리지 못함: %s", type(e).__name__)
            self.core.order.bring([], {})
            self.still = self._go = None

    def _load(self) -> None:
        core, (book, mark) = self.core, self._files()
        d, p = read(book), read(mark)
        rows = d.get("songs")
        if not isinstance(rows, list):
            return
        seen: set[str] = set()
        tracks: list[Optional[Track]] = []
        for t in map(track_from, rows[:KEEP]):
            if t:
                if t.id in seen:                             # 같은 이름이 둘이면 화면이 헷갈림
                    t.id = Track(title="").id
                seen.add(t.id)
                if t.cover and not core.images.path_of(t.cover):
                    t.cover = ""                             # 캐시를 비웠음: 보이거나 나올 때 다시 받음
            tracks.append(t)
        core.order.bring(tracks, d)
        i = next((i for i, t in enumerate(core.queue) if t.id == p.get("id")), None)
        if i is not None:
            core.order.index = i
        t = core.current
        if t:
            core.order.heard(t)
            self._rest(t, _num(p.get("pos")) if i is not None else 0)
            if i is not None:
                core.plays.recall(t, p.get("plays"))         # 이미 한 번으로 센 곡을 이어 들어도 또 세지 않게
                core.taste.recall(t, p.get("taste"))
            ago = time.time() - p["go"] if type(p.get("go")) in (int, float) else None
            if ago is not None:
                write(mark, {k: v for k, v in p.items() if k != "go"})      # 한 번만: 이 곡 때문에 앱이 꺼져도 되풀이하지 않게
                if -60 < ago < GO_S and i is not None and not self.quiet:
                    self._go = (speed_of(p.get("speed")) or 1.0, time.monotonic() + WAIT_S, self._gen())
        core._rel_tried = core._rel_at()                     # 틀기 전에는 비슷한 곡도 안 찾음(sounded에서 풂)
        log.info("대기열을 되살림: %d곡", len(core.queue))

    def _gen(self) -> int:
        return getattr(self.core, "_prep_gen", 0)            # 사람이 무엇이든 틀거나 멈추면 늘어남

    def _rest(self, t: Track, pos: int) -> None:
        """멈춘 채로 자리만."""
        self.still = self.core._picked = t                   # 켜자마자 '다음'을 눌러도 싫어서 넘긴 것으로 안 배움
        self.core.player.park(t, 0 if t.duration_ms and pos > t.duration_ms - END_MS else pos)

    # ---------------------------------------------------------------- 켜져 있는 동안
    def changed(self) -> None:
        self._dirty = True

    @property
    def resting(self) -> bool:
        core = self.core
        return self.still is not None and self.still is core.current and not core.player.playing and not core.preparing and not core.together

    def move(self, pos: int) -> bool:
        """되살린 채 안 튼 곡의 재생바를 옮김: 자리만 바뀜. 그런 때가 아니면 거짓."""
        if not self.resting:
            return False
        self._rest(self.still, _num(pos))
        return True

    def sounded(self, t: Track) -> None:
        """무엇이든 정말 나오기 시작함: 이제 보통 때와 같음."""
        if self.still is None:
            return
        core, self.still, self._go = self.core, None, None
        core._rel_tried = (None, None)
        core._plan_related()
        if core._lyric_track is t and core.lyrics["fit"] == "want" and core._fitting is None:
            core._fitting = asyncio.ensure_future(core._fit_lyrics())

    def follow(self, it: Optional[dict]) -> None:
        """앱을 끈 뒤 칼리가 이어서 트는 중: 되살린 자리도 칼리가 트는 곡으로. 이미 나온 곡을 또 듣지 않게."""
        core = self.core
        row = next((r for r in [(it or {}).get("now"), *((it or {}).get("songs") or ())] if isinstance(r, dict)), None)
        i = next((i for i, t in enumerate(core.queue) if row and t.id == row.get("n")), None)
        if i is None or i == core.index or not self.resting or core.video.on or core.sing.on or core.party.role:
            return
        core.order.go(i)
        self._rest(core.current, 0)
        self._go = None
        core._queue_changed()
        core._want_lyrics()
        core._player_changed()

    def tick(self) -> None:
        """1초마다."""
        try:
            self._save()
            if self.core.access.shut:
                return
            if not self._woke:                               # 칼리가 확인한 뒤에: 멈춰 있는 곡의 가사와 커버
                self._woke = True
                if self.resting:
                    self.core._want_lyrics()
                    if not self.still.cover:
                        asyncio.ensure_future(self.core._load_covers([self.still]))
            self._carry_on()
        except Exception as e:
            log.warning("대기열 적기 오류: %s", type(e).__name__)

    def _carry_on(self) -> None:
        """새 버전으로 바꾼 뒤: 듣던 곡을 그 자리부터. 그사이 사람이 무엇이든 했으면 안 함."""
        if self._go is None:
            return
        core, (speed, until, gen) = self.core, self._go
        self._go = None
        if time.monotonic() < until and gen == self._gen() and self.resting and not (core.party.role or core.video.on or core.sing.on):
            core._apply_speed(speed)
            log.info("새 버전으로 바꾸기 전에 듣던 곡을 이어서 틂")
            asyncio.ensure_future(core._play_local(self.still, core.player.position_ms))

    # ---------------------------------------------------------------- 적기
    def _book(self) -> dict:
        """대기열. 못 적는 곡은 빈 줄로 두어 차례의 번호가 안 밀리게."""
        o = self.core.order
        if len(o.queue) <= KEEP:
            return {"v": 1, "songs": [row_of(t) for t in o.queue], **o.keep()}
        at = max(0, min(o.index - KEEP // 5, len(o.queue) - KEEP))
        return {"v": 1, "songs": [row_of(t) for t in o.queue[at:at + KEEP]], "index": o.index - at if o.index >= 0 else -1}

    def _spot(self) -> tuple[str, int]:
        core = self.core
        t, run = core.current, core.together.get("run") if core.together else None
        if not t:
            return "", 0
        if run and run.track is t:
            return t.id, int(run.played_ms)
        p = core.player
        return t.id, int(p.position_ms) if p.track is t and not p.at_end else 0

    def _mark(self, spot: tuple[str, int]) -> dict:
        core, t = self.core, self.core.current
        return {"id": spot[0], "pos": spot[1], "plays": core.plays.recalled(t), "taste": core.taste.recalled(t)}

    def _save(self) -> None:
        if not self._on or self._job and not self._job.done():
            return
        core, (book, mark), todo, now = self.core, self._files(), [], time.monotonic()
        spot = self._spot()
        if self._dirty:
            self._dirty = False
            todo.append((book, self._book()))
        moving = core.together or core.player.playing and not core.player.paused
        if spot != self._place and (not moving or self._place[:1] != spot[:1] or now - self._place_at >= EVERY_S):
            self._place, self._place_at = spot, now
            todo.append((mark, self._mark(spot)))
        if todo:
            self._job = core.loop.run_in_executor(None, self._write, todo)

    def _write(self, todo: list) -> None:
        for path, data in todo:
            for left in (2, 1, 0):
                try:
                    write(path, data)
                    break
                except (OSError, ValueError) as e:           # 디스크가 꽉 찼거나, 윈도우에서 백신이 막 만든 파일을 붙잡음
                    if left:
                        time.sleep(0.1)
                        continue
                    log.info("%s을 적지 못함: %s", path.name, type(e).__name__)
                    self._dirty = self._dirty or path.name == "queue.json"      # 다음에 또 해 봄

    async def close(self) -> None:
        """앱을 끌 때 맨 먼저: 무엇을 닫기 전의 모습 그대로. 두 번 불려도 한 번만(모두 지운 뒤에 다시 생기지 않게)."""
        if not self._on:
            return
        self._on, core, p = False, self.core, self.core.player
        try:
            mark = self._mark(self._spot())
            alone = not (core.together or core.party.guest or core.video.on or core.sing.on)
            if core.update.get("state") == "swapping" and alone and (core.preparing or p.playing and not p.paused or self._go):
                mark.update(go=int(time.time()), speed=p.speed)
            todo = list(zip(self._files(), (self._book(), mark)))
            if self._job:
                await asyncio.wait({self._job}, timeout=2)
            await asyncio.to_thread(self._write, todo)
        except Exception as e:
            log.warning("끄면서 대기열을 적지 못함: %s", type(e).__name__)
