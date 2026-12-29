"""대기열과 다음 곡 순서: 반복, 섞기, 이전 곡.

섞기를 켜면 대기열 자체를 섞인 순서로 바꿔 둡니다. 그래서 화면의 '다음 곡'이 정말로 나올 순서입니다.
원래 순서는 따로 기억했다가 섞기를 끄면 되돌립니다. 전체 반복과 섞기를 같이 켜면 한 바퀴마다 새로 섞고,
다음 바퀴의 순서도 미리 정해 둡니다.
"""
from __future__ import annotations

import random
import zlib
from typing import Optional

from .media import Track
from .settings import Settings

REPEATS = ("off", "all", "one")
HISTORY = 200


def _has(tracks: list[Track], t: Optional[Track]) -> bool:
    return any(x is t for x in tracks)


def _common(a: list[Track], b: list[Track]) -> list[Track]:
    ids = {id(x) for x in b}
    return [t for t in a if id(t) in ids]


def _without(a: list[Track], b: list[Track]) -> list[Track]:
    ids = {id(x) for x in b}
    return [t for t in a if id(t) not in ids]


def _at(tracks: list[Track], t: Track) -> int:
    return next(i for i, x in enumerate(tracks) if x is t)


class PlayOrder:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.queue: list[Track] = []
        self.index = -1
        self._plain: list[Track] = []            # 섞기 전 순서
        self._again: list[Track] = []            # 섞기 + 전체 반복: 다음 바퀴 순서
        self._by_hand = False                    # 다음 바퀴의 차례를 사람이 고쳤음: 끝 곡이 바로 또 나와도 놓은 자리 그대로
        self._history: list[Track] = []          # 들은 곡(오래된 것부터). 지금 곡은 안 들어감
        self._last: Optional[Track] = None       # 마지막으로 튼 곡
        self._slid = False                       # 틀던 곡을 대기열에서 빼서 다음 곡이 그 자리로 당겨진 상태

    # ---- 상태
    @property
    def current(self) -> Optional[Track]:
        return self.queue[self.index] if 0 <= self.index < len(self.queue) else None

    @property
    def repeat(self) -> str:
        r = self.settings.get("repeat")
        return r if r in REPEATS else "off"

    @property
    def shuffle(self) -> bool:
        return bool(self.settings.get("shuffle"))

    # ---- 껐다 켜도 그대로(resume.py)
    def keep(self) -> dict:
        """차례에 필요한 것을 대기열의 번호로."""
        at = {id(t): i for i, t in enumerate(self.queue)}
        nums = lambda tracks: [at[id(t)] for t in tracks if id(t) in at]
        return {"index": self.index, "plain": nums(self._plain), "again": nums(self._again), "by_hand": self._by_hand, "heard": nums(self._history)}

    def bring(self, tracks: list[Optional[Track]], d: dict) -> None:
        """keep으로 적어 둔 것을 되살림. tracks의 빈칸은 못 읽은 곡. 이상한 번호는 버림."""
        def pick(name: str, once: bool = True) -> list[Track]:
            rows = d.get(name) if isinstance(d.get(name), list) else []
            rows = [i for i in rows if type(i) is int and 0 <= i < len(tracks) and tracks[i]]
            return [tracks[i] for i in (dict.fromkeys(rows) if once else rows)]
        self.queue = [t for t in tracks if t]
        i = d.get("index")
        i = i if type(i) is int and 0 <= i < len(tracks) else -1
        self.index = min(sum(1 for t in tracks[:i] if t), len(self.queue) - 1) if i >= 0 else -1      # 지금 곡을 못 읽었으면 그 다음 곡
        self._plain, self._again = (pick("plain"), pick("again")) if self.shuffle else ([], [])
        self._by_hand, self._history = bool(self._again) and d.get("by_hand") is True, pick("heard", False)[-HISTORY:]
        self._last, self._slid = None, False

    # ---- 다음에 나올 순서
    def _next_round(self) -> list[Track]:
        """섞기 + 전체 반복의 다음 바퀴. 한 번 정하면 대기열이 바뀔 때만 고침. 끝 곡이 바로 또 나오지 않게 함."""
        again = _common(self._again, self.queue)
        new = _without(self.queue, again)
        random.shuffle(new)
        for t in new:
            again.insert(random.randint(0, len(again)), t)
        self._by_hand = self._by_hand and bool(again) and not new
        if len(again) > 1 and again[0] is self.queue[-1] and not self._by_hand:
            again.append(again.pop(0))
        self._again = again
        return again

    def upcoming(self) -> list[int]:
        """앞으로 나올 순서(대기열 번호). 한 곡 반복이면 '다음 곡'을 눌렀을 때 나올 순서."""
        n = len(self.queue)
        rest = list(range(self.index + 1, n))
        if self.repeat == "off" or not n:
            return rest
        if self.shuffle:
            at = {id(t): i for i, t in enumerate(self.queue)}
            return rest + [at[id(t)] for t in self._next_round()]
        return rest + list(range(0, self.index + 1))

    def peek(self) -> Optional[Track]:
        """지금 곡이 저절로 끝나면 나올 곡(순서는 안 바꿈)."""
        if self.current is None:
            return None
        if self.repeat == "one":
            return self.current
        up = self.upcoming()
        return self.queue[up[0]] if up else None

    def find(self, t: Track) -> int:
        return _at(self.queue, t)

    def after(self, auto: bool, was: Optional[Track] = None) -> Optional[int]:
        """다음에 틀 번호. auto: 곡이 저절로 끝남(한 곡 반복이 걸림). 없으면 None. was: 방금 끝난 곡."""
        if self._slid and was is not None and was is not self.current:
            return self.index                    # 공유하던 곡을 대기열에서 뺐음: 그 자리에 온 곡이 다음 곡
        if not self.queue:
            return None
        if auto and self.repeat == "one" and self.current is not None:
            return self.index
        if self.index + 1 < len(self.queue):
            return self.index + 1
        if self.repeat == "off":
            return None
        if self.shuffle:                         # 새 바퀴: 미리 정해 둔 순서로
            self.queue, self._again = self._next_round(), []
        return 0

    def before(self) -> Optional[int]:
        """이전 곡 번호: 정말로 들었던 곡. 들은 곡이 없으면 앞 번호."""
        while self._history and (not _has(self.queue, self._history[-1]) or self._history[-1] is self.current):
            self._history.pop()
        if self._history:
            return _at(self.queue, self._history[-1])
        return self.index - 1 if self.index > 0 else None

    def go(self, i: int, back: bool = False) -> None:
        """i번을 지금 곡으로. back: '이전 곡'으로 돌아감(기록에서 하나 뺌)."""
        t = self.queue[i]
        if back:
            if self._history and self._history[-1] is t:
                self._history.pop()
            self._last = t
            if self.shuffle and self.current is not None:       # 지금 곡 바로 앞으로: 다시 '다음 곡'을 누르면 돌아오게
                cur = self.current
                self.queue.pop(i)
                self.queue.insert(_at(self.queue, cur), t)
        self.index = _at(self.queue, t)
        self._slid = False
        self.heard(t)

    def heard(self, t: Track) -> None:
        if self._last is not None and self._last is not t:
            self._history = (self._history + [self._last])[-HISTORY:]
        self._last = t

    # ---- 대기열 바꾸기
    def pick(self, i: int) -> int:
        """사람이 고른 곡의 번호. 섞는 중이면 지금 곡 바로 뒤로 옮겨서, 건너뛴 곡들이 빠지지 않고 이어서 나오게 함."""
        if not self.shuffle or i == self.index:
            return i
        cur, t = self.current, self.queue.pop(i)
        self.index = _at(self.queue, cur) if cur is not None else -1
        self.queue.insert(self.index + 1, t)
        return self.index + 1

    def add(self, tracks: list[Track], play: Optional[Track] = None, behind: bool = False) -> int:
        """곡 넣기. 먼저 틀 곡의 번호를 돌려줌. 섞는 중이면 앞으로 나올 곡 사이에 섞어 넣음. behind: 섞는 중에도 맨 뒤에."""
        if not self.shuffle:
            self.queue.extend(tracks)
            return len(self.queue) - len(tracks)
        self._keep_plain()
        self._plain.extend(tracks)
        lo = len(self.queue) if behind else self.index + 1
        for t in random.sample(tracks, len(tracks)):
            self.queue.insert(random.randint(lo, len(self.queue)), t)
        return _at(self.queue, play) if play is not None else lo

    def remove(self, i: int) -> None:
        t = self.queue.pop(i)
        if i == self.index:
            self._slid = i < len(self.queue)
        self._plain = [x for x in self._plain if x is not t]
        if i < self.index:
            self.index -= 1
        self.index = min(self.index, len(self.queue) - 1)

    def key(self) -> str:
        """지금 차례의 이름. 곡이 끝나거나 늘거나 자리가 바뀌면 달라짐: 화면이 옛 차례를 보고 옮기려 한 것을 알아봄."""
        return f"{zlib.crc32('|'.join([*(t.id for t in self.queue), str(self.index), *map(str, self.upcoming())]).encode()):08x}"

    def reorder(self, a: int, b: int) -> Optional[Track]:
        """'다음 곡' 목록(upcoming)의 a번째 곡을 옮김. b는 그 곡을 뺀 목록에서 놓을 자리라, 놓은 곳에 그대로 보임.
        옮긴 곡을 돌려주고, 못 옮기면 None(지금 곡, 없는 자리)."""
        up, cur = self.upcoming(), self.current
        if not (0 <= a < len(up) and 0 <= b < len(up)) or up[a] == self.index:
            return None
        rest, t = len(self.queue) - self.index - 1, self.queue[up[a]]
        if self.shuffle and self.repeat != "off":          # 이번 바퀴의 남은 곡 뒤에 다음 바퀴(모든 곡)가 이어져서, 한 곡이 두 번 있을 수 있음
            if cur is None and a < rest <= b:              # 아직 아무것도 안 틀었으면 '이번에는 안 나옴'으로 둘 자리가 없음
                return None
            self._mix_round(t, a, b, rest)
        else:                                              # 전체 반복이면 목록은 대기열을 지금 곡 뒤부터 한 바퀴 돈 것
            left = [self.queue[i] for i in up[:a] + up[a + 1:]]
            if b and left[b - 1] is cur:                   # 한 바퀴의 끝은 늘 지금 곡: 그 앞까지만
                b -= 1
            before = left[b - 1] if b else cur
            self.queue = _without(self.queue, [t])
            self.queue.insert(_at(self.queue, before) + 1 if before is not None else 0, t)
        self.index = _at(self.queue, cur) if cur is not None else -1
        return t

    def _mix_round(self, t: Track, a: int, b: int, rest: int) -> None:
        head, now, again = self.queue[:self.index + 1], self.queue[self.index + 1:], list(self._again)
        here = a < rest
        if b < rest:                                       # 이번 바퀴 안에 놓음. 다음 바퀴의 자리는 그대로
            if not here:
                b -= any(x is t for x in now[:b])          # 같은 곡이 이번 바퀴에도 있으면 그것이 이리로 옴
            now = _without(now, [t])
            now.insert(b, t)
            head = _without(head, [t])
        else:                                              # 다음 바퀴 안에 놓음. 이번 바퀴에 있던 곡이면 이번에는 안 나옴
            to = b - (rest - here)
            if here:
                to -= any(x is t for x in again[:to])
                now, head = _without(now, [t]), [t] + head
            again = _without(again, [t])
            again.insert(to, t)
            self._by_hand = True
        self.queue, self._again = head + now, again

    def play_next(self, i: int) -> bool:
        """i번을 지금 곡 바로 뒤로. 지금 곡이면 그대로."""
        cur = self.current
        if not 0 <= i < len(self.queue) or i == self.index:
            return False
        t = self.queue.pop(i)
        at = _at(self.queue, cur) + 1 if cur is not None else 0
        self.queue.insert(at, t)
        self.index = at - 1 if cur is not None else -1
        self._again = []
        return True

    def next_many(self, ids: list[str]) -> int:
        """고른 곡들을 준 차례 그대로 지금 곡 바로 뒤로. 지금 곡은 빼고. 옮긴 곡 수."""
        cur, by = self.current, {t.id: t for t in self.queue}
        put = [by[i] for i in dict.fromkeys(ids) if i in by and by[i] is not cur]
        if put:
            rest = _without(self.queue, put)
            at = _at(rest, cur) + 1 if cur is not None else 0
            self.queue = rest[:at] + put + rest[at:]
            self.index = at - 1 if cur is not None else -1
            self._again = []
        return len(put)

    def put_back(self, was: list[Track], gone: list[Track], ahead: list[Track]) -> int:
        """뺐던 곡(gone)을 되돌림. was: 빼기 전의 차례, ahead: 그때 아직 안 나온 곡. 앞에 있던 곡 바로 뒤로, 그사이 지나간 자리면 지금 곡 바로 뒤로."""
        put = [t for t in gone if not _has(self.queue, t)]
        for t in put:
            before = next((x for x in reversed(was[:_at(was, t)]) if _has(self.queue, x)), None)
            at = _at(self.queue, before) + 1 if before is not None else 0
            if _has(ahead, t):
                at = max(at, self.index + 1)
            self.queue.insert(at, t)
            if at <= self.index:
                self.index += 1
            if self._plain:
                self._plain.append(t)
        return len(put)

    def clear(self) -> int:
        """지금 곡만 남기고 비움. 뺀 곡 수."""
        cur, n = None if self._slid else self.current, len(self.queue)
        self.queue = [cur] if cur is not None else []
        self.index = 0 if cur is not None else -1
        self._plain, self._again, self._slid = list(self.queue) if self.shuffle else [], [], False
        return n - len(self.queue)

    def drop(self, gone) -> bool:
        """gone(곡)이 참인 곡을 뺌. 지금 곡은 안 뺌."""
        cur = self.current
        keep = [t for t in self.queue if t is cur or not gone(t)]
        if len(keep) == len(self.queue):
            return False
        self.queue = keep
        self.index = _at(keep, cur) if cur is not None else min(self.index, len(keep) - 1)
        self._plain = _common(self._plain, keep)
        self._again = _common(self._again, keep)
        return True

    def _keep_plain(self) -> None:
        if not self._plain:
            self._plain = list(self.queue)

    def set_shuffle(self, on: bool) -> None:
        """켜면 아직 안 들은 곡을 지금 곡 뒤에 섞어 두고, 끄면 원래 순서로. 지금 곡은 그대로."""
        if on == self.shuffle:
            return
        self.settings.update({"shuffle": on})
        cur = self.current
        if on:
            self._plain, self._again = list(self.queue), []
            head = _common(self.queue[:max(0, self.index)], self._history) + ([cur] if cur is not None else [])
            rest = _without(self.queue, head)
            random.shuffle(rest)
            rest.sort(key=lambda t: t.auto)          # 직접 넣은 곡이 연관 곡보다 먼저
            self.queue = head + rest
        else:
            plain = _common(self._plain, self.queue)
            self.queue = plain + _without(self.queue, plain)
            self._plain, self._again = [], []
        if cur is not None:
            self.index = _at(self.queue, cur)
