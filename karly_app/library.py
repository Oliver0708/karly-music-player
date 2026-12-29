"""즐겨찾기, 플레이리스트, 최근 재생, 추천곡.

칼리와 같이 쓰는 목록(디스코드에서 보는 것과 같은 것)은 칼리 접속구에 부탁만 하고, 마지막으로 받은 모습을 캐시에 둡니다.
내 PC 파일이 든 목록은 이 PC에만 둡니다(mylists.json). 로그인하지 않았거나 칼리 쪽이 옛 버전이면 링크 곡도 이 PC에 담습니다.
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from pathlib import Path
from typing import Optional

from . import paths
from .media import Track, video_id
from .titles import joined

log = logging.getLogger("karly.library")
PC_LISTS, PC_SONGS = 50, 200
KEEP_FAVS = 500            # 이 PC의 즐겨찾기. 하트는 가볍게 많이 누르므로 플레이리스트보다 넉넉히(0.2.0부터 500곡을 읽을 줄 앎)
REMOTE_KEYS = ("favorites", "playlists", "history", "history_guild", "picks", "genres", "can_edit_picks")
EMPTY = {"favorites": [], "playlists": [], "history": [], "history_guild": "", "picks": {"items": [], "note": ""}, "genres": [], "can_edit_picks": False}


def is_url(u) -> bool:
    return isinstance(u, str) and u.startswith("https://") and len(u) <= 500 and not any(c.isspace() for c in u)


def clean_song(s: dict) -> Optional[dict]:
    """화면이나 저장 파일에서 온 곡. 링크 곡은 url, 내 PC 곡은 path."""
    if not isinstance(s, dict):
        return None
    out = {"title": joined(str(s.get("title") or "제목 없음"))[:200], "artist": joined(str(s.get("artist") or ""))[:200]}
    try:
        out["duration_ms"] = max(0, int(s.get("duration_ms") or 0))
    except (TypeError, ValueError):
        out["duration_ms"] = 0
    if is_url(s.get("url")):
        return {**out, "url": s["url"]}
    if isinstance(s.get("path"), str) and os.path.isabs(s["path"]):
        return {**out, "path": s["path"]}
    return None


def same(a: dict, b: dict) -> bool:
    if a.get("path") or b.get("path"):
        return a.get("path") == b.get("path")
    x, y = video_id(a.get("url") or ""), video_id(b.get("url") or "")
    return x == y if x and y else a.get("url") == b.get("url")


def track_of(s: dict) -> Track:
    """링크 곡 → 대기열 곡. 음원 주소와 자세한 정보는 틀기 직전에 찾음."""
    vid = video_id(s["url"])
    return Track(title=s["title"], artist=s.get("artist", ""), duration_ms=s.get("duration_ms", 0), kind="web",
                 page_url=f"https://www.youtube.com/watch?v={vid}" if vid else s["url"],
                 thumb=f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else "")


class PCLists:
    """이 PC에만 있는 즐겨찾기와 플레이리스트."""

    def __init__(self) -> None:
        self.path: Path = paths.data_dir() / "mylists.json"
        self.favorites: list[dict] = []
        self.playlists: list[dict] = []
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.favorites = self._songs(d.get("favorites"), KEEP_FAVS)
            self.playlists = [{"id": str(p["id"]), "title": joined(str(p.get("title") or "이름 없음"))[:100], "songs": self._songs(p.get("songs"))}
                              for p in d.get("playlists") or [] if isinstance(p, dict) and p.get("id")][:PC_LISTS]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError, AttributeError) as e:
            log.warning("mylists.json not readable: %s", type(e).__name__)
            try:                                            # 깨진 파일은 덮어쓰지 않고 옆에 남겨 둠
                os.replace(self.path, self.path.with_suffix(".broken"))
            except OSError:
                pass

    @staticmethod
    def _songs(rows, most: int = PC_SONGS) -> list[dict]:
        return [s for s in (clean_song(r) for r in rows or []) if s][:most]

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"favorites": self.favorites, "playlists": self.playlists}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def _get(self, pl: str) -> dict:
        p = next((p for p in self.playlists if p["id"] == str(pl)), None)
        if p is None:
            raise ValueError("그 플레이리스트가 없어요.")
        return p

    @staticmethod
    def _put(songs: list[dict], song: dict, where: str, most: int = PC_SONGS) -> None:
        if any(same(s, song) for s in songs):
            raise ValueError(f"이미 {where}에 있어요.")
        if len(songs) >= most:
            raise ValueError(f"{where}에는 {most}곡까지 담을 수 있어요.")
        songs.append(song)

    def add_many(self, songs: list[dict], pl: str = "") -> tuple[int, int, int]:
        """여러 곡을 즐겨찾기나 플레이리스트에. 저장은 한 번. (담은 수, 이미 있던 수, 자리가 없던 수)"""
        have = self._get(pl)["songs"] if pl else self.favorites
        new = []
        for s in songs:
            if not any(same(x, s) for x in have) and not any(same(x, s) for x in new):
                new.append(s)
        put = new[:max(0, (PC_SONGS if pl else KEEP_FAVS) - len(have))]
        have.extend(put)
        if put:
            self._save()
        return len(put), len(songs) - len(new), len(new) - len(put)

    def take_out(self, songs: list[dict], pl: str = "") -> list[tuple[int, dict]]:
        """여러 곡을 즐겨찾기나 플레이리스트에서 뺌. 저장은 한 번. 뺀 곡과 있던 자리를 돌려줌(put_back으로 되돌림)."""
        have = self._get(pl)["songs"] if pl else self.favorites
        gone = [(i, x) for i, x in enumerate(have) if any(same(x, s) for s in songs)]
        if gone:
            have[:] = [x for x in have if not any(x is g for _, g in gone)]
            self._save()
        return gone

    def put_back(self, gone: list[tuple[int, dict]], pl: str = "") -> int:
        """take_out으로 뺀 곡을 있던 자리에. 그사이 다시 담은 곡은 그대로 두고, 자리가 없으면 못 넣음. 못 넣은 수를 돌려줌."""
        have, left = self._get(pl)["songs"] if pl else self.favorites, 0
        now = list(have)
        for i, s in gone:
            if any(same(x, s) for x in now):
                continue
            if len(have) >= (PC_SONGS if pl else KEEP_FAVS):
                left += 1
            else:
                have.insert(min(i, len(have)), s)
        self._save()
        return left

    def act(self, op: str, d: dict) -> Optional[str]:
        """고치고 저장. 안 되는 까닭은 ValueError. 만든 플레이리스트의 번호를 돌려줌."""
        song = clean_song(d.get("song") or {})
        if op in ("fav_add", "pl_add", "fav_remove", "pl_remove") and not song:
            raise ValueError("담을 수 없는 곡이에요.")
        made = None
        if op == "fav_add":
            self._put(self.favorites, song, "즐겨찾기", KEEP_FAVS)
        elif op == "fav_remove":
            self.favorites = [s for s in self.favorites if not same(s, song)]
        elif op in ("pl_create", "pl_edit"):
            title = "".join(c for c in joined(str(d.get("title") or "")) if c.isprintable()).strip()[:100]
            if not title:
                raise ValueError("플레이리스트 이름을 넣어 주세요.")
            if op == "pl_edit":
                self._get(d.get("pl"))["title"] = title
            elif len(self.playlists) >= PC_LISTS:
                raise ValueError(f"플레이리스트는 {PC_LISTS}개까지예요.")
            else:
                made = uuid.uuid4().hex[:12]
                self.playlists.append({"id": made, "title": title, "songs": []})
        elif op == "pl_delete":
            self.playlists.remove(self._get(d.get("pl")))
        elif op == "pl_add":
            self._put(self._get(d.get("pl"))["songs"], song, "이 플레이리스트")
        elif op == "pl_remove":
            p = self._get(d.get("pl"))
            p["songs"] = [s for s in p["songs"] if not same(s, song)]
        else:
            raise ValueError("이 PC의 목록에는 할 수 없는 일이에요.")
        self._save()
        return made


class RemoteCopy:
    """칼리에게서 마지막으로 받은 목록. 칼리가 꺼져 있어도 보이고 틀 수 있게."""

    def __init__(self) -> None:
        self.path: Path = paths.cache_dir() / "library.json"
        self.data = dict(EMPTY)
        self.have = False
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.take(d, save=False)
            self.have = True
        except (OSError, ValueError, AttributeError, TypeError):
            pass

    def take(self, d: dict, save: bool = True) -> None:
        for k in REMOTE_KEYS:
            if k in d and isinstance(d[k], type(EMPTY[k])):
                self.data[k] = d[k]
        self.have = True
        if save:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
                os.replace(tmp, self.path)
            except OSError as e:
                log.info("library copy not saved: %s", e)

    def forget(self) -> None:
        """로그아웃: 다른 사람이 로그인해도 앞사람 목록이 안 보이게."""
        self.data, self.have = dict(EMPTY), False
        self.path.unlink(missing_ok=True)
