"""내 기록의 올해와 지난 해: 날마다 들은 시간과, 달마다 곡별 횟수. years.json 하나.

days.json은 들은 날 40일과 1000곡까지만 두므로 한 해를 셀 수 없습니다. 그래서 끝난 날(그제까지)을 하루에 한 번 여기로 옮겨 적습니다.
날짜가 이미 적혀 있으면 다시 안 적으므로 두 번 세는 일이 없고, 볼 때는 여기 없는 날(어제와 오늘)만 days.json에서 더합니다.
days.json은 고치지 않습니다: 0.2.0으로 돌아갔다가 40일 안에 다시 와도 그 사이의 날이 빠짐없이 들어옵니다.
"""
from __future__ import annotations

import json
import logging
import os
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from . import paths
from .library import is_url
from .media import video_id
from .plays import song_id

log = logging.getLogger("karly.years")
SONGS = 5000                        # 이보다 많은 곡은 옛날에 한두 번 들은 것부터 뺌. 뺀 곡도 그 해의 곡 수와 횟수에는 남음


def _day(text):
    try:
        return date.fromisoformat(text) if isinstance(text, str) and len(text) == 10 else None
    except ValueError:
        return None


def _count(v) -> int:
    return max(0, int(v)) if isinstance(v, (int, float)) and v == v and abs(v) < 1e12 else 0


class Years:
    def __init__(self) -> None:
        self.path: Path = paths.data_dir() / "years.json"
        self._clear()
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            for r in d["songs"]:
                if isinstance(r, dict) and is_url(r.get("url")):
                    self.songs[song_id(r["url"])] = {"url": r["url"], "title": str(r.get("title") or "제목 없음")[:200], "artist": str(r.get("artist") or "")[:200],
                                                     "duration_ms": _count(r.get("duration_ms")), "thumb": r["thumb"] if is_url(r.get("thumb")) else "", "who": str(r.get("who") or "")[:200]}
            self.days = {x: _count(ms) for t, ms in d["days"].items() if (x := _day(t))}
            for m, songs in d["months"].items():
                if _day(f"{m}-01") and isinstance(songs, dict):
                    self.months[m] = Counter({k: _count(n) for k, n in songs.items() if k in self.songs and _count(n)})
            self.gone = {y: [_count(v[0]), _count(v[1])] for y, v in d["gone"].items() if isinstance(y, str)}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as e:
            log.warning("years.json not readable: %s", type(e).__name__)
            self._clear()
            try:
                os.replace(self.path, self.path.with_suffix(".broken"))
            except OSError:
                pass

    def _clear(self) -> None:
        self.days: dict[date, int] = {}              # 날 → 들은 시간
        self.months: dict[str, Counter] = {}         # "2026-12" → 곡마다 횟수
        self.songs: dict[str, dict] = {}
        self.gone: dict[str, list] = {}              # "2026" → [뺀 곡 수, 그 횟수]
        self.unsaved = False

    def save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"days": {d.isoformat(): ms for d, ms in sorted(self.days.items())}, "months": self.months, "songs": list(self.songs.values()), "gone": self.gone},
                                      ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, self.path)
            self.unsaved = False
            return True
        except OSError as e:
            log.warning("years not saved: %s", e)
            self.unsaved = True                      # 다음 날이나 앱을 끌 때 다시 적음. 그 사이에도 days.json에는 남아 있음
            return False

    def keep(self, days, today: date) -> None:
        """끝난 날을 옮겨 적음. 어제는 아직 둠: 시간대가 다른 곳에 가면 어제로 돌아갈 수 있음.
        부르는 곳은 앱을 켤 때와 새 날의 첫 소리(days.py _today: 옛날을 버리기 바로 앞)."""
        new = [d for d in sorted(days.days) if d < today - timedelta(days=1) and d not in self.days]
        for d in new:
            r = days.days[d]
            self.days[d] = int(r["ms"])
            month = self.months.setdefault(d.isoformat()[:7], Counter())
            for k, n in r["songs"].items():
                month[k] += n
                s = days.songs[k]
                self.songs[k] = {**s, "thumb": "" if video_id(s["url"]) else s["thumb"]}      # 유튜브 그림은 번호로 찾음
        if len(self.songs) > SONGS:
            self._trim()
        if new or self.unsaved:
            self.save()

    def _trim(self) -> None:
        total, last = Counter(), {}
        for m in sorted(self.months):
            for k, n in self.months[m].items():
                total[k] += n
                last[k] = m
        for k in sorted(self.songs, key=lambda k: (total[k], last.get(k, "")))[:len(self.songs) - SONGS]:
            del self.songs[k]
            for y in {m[:4] for m in self.months}:
                n = sum(self.months[m].pop(k, 0) for m in self.months if m[:4] == y)
                if n:
                    g = self.gone.setdefault(y, [0, 0])
                    g[0] += 1
                    g[1] += n

    def remove(self, k: str) -> None:
        """기록에서 곡을 뺌. 들은 시간은 그대로."""
        self.songs.pop(k, None)
        for m in self.months.values():
            m.pop(k, None)

    def rows(self, days, year: int):
        """그 해의 (날 → 시간), 곡마다 횟수, 달마다 횟수, 곡 정보, 뺀 것."""
        ms = {d: v for d, v in self.days.items() if d.year == year}
        count, by_month, last = Counter(), Counter(), {}
        for m, songs in sorted(self.months.items()):
            if m[:4] == str(year):
                count.update(songs)
                by_month[int(m[5:])] += sum(songs.values())
                last.update(dict.fromkeys(songs, m))
        for d, r in sorted(days.days.items()):
            if d.year == year and d not in self.days:
                ms[d] = int(r["ms"])
                count.update(r["songs"])
                by_month[d.month] += sum(r["songs"].values())
                last.update(dict.fromkeys(r["songs"], d.isoformat()))
        return ms, count, by_month, last, {**self.songs, **days.songs}, self.gone.get(str(year), [0, 0])

    def first(self):
        return min(self.days, default=None)
