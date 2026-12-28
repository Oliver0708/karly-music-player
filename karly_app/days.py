"""내 기록: 날마다 들은 시간과, 그날 들은 링크 곡의 횟수.

추천곡의 횟수(plays.json)에는 날짜가 없어서 최근 며칠을 셀 수 없습니다. 그래서 날짜별 기록은 0.1.9부터 days.json에 따로 둡니다.
여기에는 들은 날 40일까지만 있고, 올해와 지난 해는 years.py가 끝난 날을 옮겨 적어 둔 것으로 셉니다.
plays.json은 그대로 쓰므로 0.1.8로 돌아가도 추천곡과 장르가 그대로입니다(0.1.8은 days.json을 읽지도 고치지도 않음).
한 번으로 세는 기준은 plays.py와 같고, 내 PC 파일은 경로가 남지 않게 시간만 더합니다. 어디에도 보내지 않고, 앱을 지울 때 같이 지워집니다.
"""
from __future__ import annotations

import json
import logging
import os
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Optional

from . import paths
from .library import is_url
from .media import Track
from .plays import song_id
from .titles import credits, joined, key, singer

log = logging.getLogger("karly.days")
DAYS, SONGS = 40, 1000              # 들은 날과 곡을 이만큼까지만 둠. 넘치면 오늘에서 먼 날, 적게 들은 곡부터 버림
SAVE_MS = 5 * 60_000                # 한 곡을 세지 않아도 이만큼 들으면 저장(긴 곡을 듣다 꺼져도 시간이 남게)
TOP, TOP_SINGERS, PER_SINGER = 50, 20, 30       # 화면에 보이는 수
CARD_SONGS, LAST_UNTIL, LAST_FIRST = 3, 9, 7    # 카드를 만들 수 있는 곡 수, 지난달 카드를 만들 수 있는 날(들은 날 40일이 지난달을 다 담는 동안), 지난달을 먼저 고르는 날


def today() -> date:
    """이 컴퓨터의 시계로 오늘."""
    return date.today()


def _day(text) -> Optional[date]:
    try:
        return date.fromisoformat(text) if isinstance(text, str) and len(text) == 10 else None
    except ValueError:
        return None


def _count(v) -> int:
    return max(0, int(v)) if isinstance(v, (int, float)) and v == v and abs(v) < 1e12 else 0


class Days:
    def __init__(self, years=None) -> None:
        self.years = years                                  # 끝난 날을 옮겨 적는 곳(years.py). 없으면 올해를 못 셈
        self.path: Path = paths.data_dir() / "days.json"
        self.since = today()                                # 세기 시작한 날
        self.days: dict[date, dict] = {}                    # 날 → {"ms": 들은 시간, "songs": {곡: 횟수}}
        self.songs: dict[str, dict] = {}                    # 곡 → 제목, 가수… who: 가수별로 모을 때 쓰는 이름
        self._unsaved = 0.0
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            for r in d["songs"]:
                if isinstance(r, dict) and is_url(r.get("url")):
                    self._put(r)
            for text, r in d["days"].items():
                day = _day(text)
                if day and isinstance(r, dict):
                    songs = r.get("songs") if isinstance(r.get("songs"), dict) else {}
                    self.days[day] = {"ms": _count(r.get("ms")), "songs": Counter({k: _count(n) for k, n in songs.items() if k in self.songs and _count(n)})}
            self.since = _day(d.get("since")) or self.since
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as e:
            log.warning("days.json not readable: %s", type(e).__name__)
            self.days, self.songs = {}, {}
            try:                                            # 깨진 파일은 덮어쓰지 않고 옆에 남겨 둠
                os.replace(self.path, self.path.with_suffix(".broken"))
            except OSError:
                pass
        if years:
            years.keep(self, today())

    def _put(self, r: dict) -> str:
        k = song_id(r["url"])
        self.songs[k] = {"url": r["url"], "title": joined(str(r.get("title") or "제목 없음"))[:200], "artist": joined(str(r.get("artist") or ""))[:200],
                         "duration_ms": _count(r.get("duration_ms")), "thumb": r["thumb"] if is_url(r.get("thumb")) else "", "who": str(r.get("who") or "")[:200]}
        return k

    def save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"since": self.since.isoformat(), "days": {d.isoformat(): {"ms": int(r["ms"]), "songs": r["songs"]} for d, r in self.days.items()},
                                       "songs": list(self.songs.values())}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
            self._unsaved = 0.0
            return True
        except OSError as e:
            log.warning("days not saved: %s", e)
            return False

    def close(self) -> None:
        """앱을 끌 때: 아직 안 적은 시간이 있으면 적음."""
        if self._unsaved:
            self.save()
        if self.years and self.years.unsaved:
            self.years.save()

    def today_ms(self) -> int:
        """오늘 들은 시간. 왼쪽 메뉴에 보임."""
        return int((self.days.get(today()) or {}).get("ms", 0))

    # ---- 세기
    def _today(self) -> dict:
        now = today()
        if now not in self.days:
            if self.years:                                  # 아래에서 옛날을 버리기 전에
                self.years.keep(self, now)
            self.days[now] = {"ms": 0, "songs": Counter()}
            while len(self.days) > DAYS:                    # 시계가 잠깐 틀려서 생긴 먼 날도 이렇게 빠짐
                del self.days[max(self.days, key=lambda d: abs((d - now).days))]
            self._forget_unused()
        return self.days[now]

    def hear(self, ms: float) -> None:
        """정말 소리가 나간 시간(빠르게 들어도 흐른 시간 그대로). 1초마다 불림."""
        self._today()["ms"] += ms
        self._unsaved += ms
        if self._unsaved >= SAVE_MS and not self.save():
            self._unsaved = 1.0                             # 디스크가 꽉 찼을 때 1초마다 다시 써 보지 않게

    def add(self, t: Track) -> None:
        """링크 곡 하나를 한 번 들음."""
        day = self._today()                                 # 날이 바뀌며 안 쓰는 곡을 버린 다음에 넣어야 함
        k = self._put({"url": t.page_url, "title": t.title, "artist": t.artist, "duration_ms": t.duration_ms, "thumb": t.thumb,
                       "who": t.artist if t.album else singer(t.title, t.artist)})      # 앨범까지 아는 곡은 적힌 가수가 맞음
        day["songs"][k] += 1
        if len(self.songs) > SONGS:
            total, last = Counter(), {}
            for d in sorted(self.days):
                for x, n in self.days[d]["songs"].items():
                    total[x] += n
                    last[x] = d
            self._drop(min((x for x in self.songs if x != k), key=lambda x: (total[x], last.get(x, date.min))))
        self.save()

    def _drop(self, k: str) -> None:
        self.songs.pop(k, None)
        for r in self.days.values():
            r["songs"].pop(k, None)

    def _forget_unused(self) -> None:
        used = {k for r in self.days.values() for k in r["songs"]}
        self.songs = {k: s for k, s in self.songs.items() if k in used}

    def remove(self, url: str) -> bool:
        """기록에서 곡을 뺌(들은 시간은 그대로). 저장이 안 되면 그대로 두고 거짓."""
        k, y = song_id(url), self.years
        old_year = bool(y and k in y.songs)
        if k not in self.songs and not old_year:
            return True
        old = dict(self.songs), {d: Counter(r["songs"]) for d, r in self.days.items()}, (dict(y.songs), {m: Counter(c) for m, c in y.months.items()}) if old_year else None
        self._drop(k)
        if old_year:
            y.remove(k)
        if self.save():
            if not old_year or y.save():
                return True
        self.songs = old[0]
        for d, songs in old[1].items():
            self.days[d]["songs"] = songs
        if old_year:
            y.songs, y.months = old[2]
        self.save()
        return False

    # ---- 화면
    def _between(self, start: date, end: date) -> tuple[list, Counter, list[str]]:
        """그 사이의 날들, 곡마다 들은 횟수, 많이 들은 곡부터(같으면 나중에 들은 것부터)."""
        rows = [(d, r) for d, r in sorted(self.days.items()) if start <= d <= end]
        count, last = Counter(), {}
        for d, r in rows:
            for k, n in r["songs"].items():
                count[k] += n
                last[k] = d
        return rows, count, sorted(count, key=lambda k: (count[k], last[k]), reverse=True)

    def cards(self) -> dict:
        """'이번 달 내 음악' 그림에 넣을 것: 이번 달과, 다 남아 있는 동안의 지난달. 곡이 적은 달은 없음. pick: 먼저 고를 것."""
        now, months = today(), []
        first = now.replace(day=1)
        spans = [(first, now)]
        if now.day <= LAST_UNTIL:
            end = first - timedelta(days=1)
            spans.append((end.replace(day=1), end))
        since = min(self.since, now, *self.days)
        for start, end in spans:
            rows, count, order = self._between(start, end)
            if len(order) < CARD_SONGS:
                continue
            start, by_day = max(start, since), {d: int(r["ms"]) for d, r in rows}
            ms = sum(by_day.values())
            named = sum(n * self.songs[k]["duration_ms"] for k, n in count.items())
            months.append({"month": end.month, "first": start.day, "days": [by_day.get(start + timedelta(days=i), 0) for i in range((end - start).days + 1)], "ms": ms, "plays": sum(count.values()), "count": len(count),
                           "files": ms > 1_800_000 and named < ms / 2, "last": end < first, "songs": [{**self.songs[k], "n": count[k]} for k in order[:TOP]]})
        pick = next((i for i, m in enumerate(months) if m["last"] and now.day <= LAST_FIRST), 0)
        return {"months": months, "pick": pick}

    def public(self, span: str = "7") -> dict:
        """span: "7", "30"(오늘까지 그만큼의 날), "year"(올해) 또는 지난 한 해("2026")."""
        now = today()
        span = str(now.year) if span == "year" else span
        began = [d for d in (min(self.since, now, *self.days), self.years.first() if self.years else None) if d]
        since = min(began)
        lost = [0, 0]
        if len(span) == 4 and self.years:
            year = int(span)
            start = date(year, 1, 1)
            ms, count, by_month, last, songs, lost = self.years.rows(self, year)
            month = Counter()
            for d, v in ms.items():
                month[d.month] += v
            order = sorted(count, key=lambda k: (count[k], last[k]), reverse=True)
            bars = [{"at": f"{year}-{m:02}-01", "ms": month[m], "n": by_month[m], "off": (year, m) > (now.year, now.month) or (year, m) < (since.year, since.month)} for m in range(1, 13)]
            total = sum(ms.values())
            all_years = sorted({d.year for d in (*self.years.days, *self.days) if d <= now} | {now.year})
        else:
            start = now - timedelta(days=int(span) - 1)
            rows, count, order = self._between(start, now)
            by_day = dict(rows)
            songs, total, all_years = self.songs, int(sum(r["ms"] for _, r in rows)), []
            bars = [{"at": d.isoformat(), "ms": int(by_day[d]["ms"]) if d in by_day else 0, "n": sum(by_day[d]["songs"].values()) if d in by_day else 0, "off": d < since} for d in (start + timedelta(days=i) for i in range(int(span)))]
        song = {k: {**{x: v for x, v in songs[k].items() if x != "who"}, "n": count[k]} for k in order}
        singers: dict[str, dict] = {}
        who = credits(songs)
        for k in order:
            name = who[k]
            if key(name):
                s = singers.setdefault(key(name), {"name": name, "n": 0, "songs": []})
                s["n"] += count[k]
                s["songs"].append(song[k])
        return {"span": span, "card": span == "30" and bool(self.cards()["months"]), "from": start.isoformat(), "since": since.isoformat() if since > start else "", "today": now.isoformat(), "years": all_years, "bars": bars,
                "ms": total, "plays": sum(count.values()) + lost[1], "count": len(count) + lost[0], "songs": [song[k] for k in order[:TOP]],
                "singers": [{**s, "count": len(s["songs"]), "songs": s["songs"][:PER_SINGER]} for s in sorted(singers.values(), key=lambda s: -s["n"])[:TOP_SINGERS]]}
