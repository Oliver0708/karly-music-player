"""플레이리스트의 분위기: 그 목록에서 튼 곡이 나오는 동안만 배경과 포인트 색을 바꿔 보임. 내 화면 설정은 고쳐 쓰지 않고 위에 덮기만 함.

이 PC의 list_looks.json 하나에 50개까지(가장 오래 안 쓴 것부터 빠짐), 사진은 list-….jpg. 칼리로 보내지 않음. 앱을 지울 때 설정 폴더째 없어짐.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path

from . import paths
from .themes import is_hex

log = logging.getLogger("karly.moods")
KEEP = 50
FILE = "list_looks.json"
HOME = re.compile(r"(?:karly|pc)\|[\w.-]{1,60}")      # 어디의 어느 목록


def home_ok(v: object) -> str:
    return v if isinstance(v, str) and HOME.fullmatch(v) else ""


class Moods:
    def __init__(self) -> None:
        self.file: Path = paths.data_dir() / FILE
        self.rows: dict[str, dict] = {}                 # 목록 → {bg: "" | #색 | cover, accent: "" | #색, pic: 사진의 번호(없으면 ""), shade, used}
        try:
            saved = json.loads(self.file.read_text(encoding="utf-8"))
        except OSError:
            saved = {}
        except ValueError:
            log.warning("list_looks.json not readable")
            saved = {}
        for k, v in saved.items() if isinstance(saved, dict) else ():
            if home_ok(k) and isinstance(v, dict):
                pic = re.sub(r"\D", "", str(v.get("pic") or ""))[:24] if self.pic(k).exists() else ""
                bg = v.get("bg") if is_hex(v.get("bg")) or v.get("bg") == "cover" and pic else ""
                row = {"bg": bg, "accent": v["accent"] if is_hex(v.get("accent")) else "", "pic": pic, "own": v.get("own") is True and bool(pic),
                       "shade": v["shade"] if type(v.get("shade")) in (int, float) and 0 <= v["shade"] <= 1 else 0.7, "used": v["used"] if type(v.get("used")) in (int, float) else 0}
                if row["bg"] or row["accent"] or row["own"]:
                    self.rows[k] = row
        keep = {self.pic(k).name for k, r in self.rows.items() if r["pic"]}
        for p in self.file.parent.glob("list-*.jpg"):
            if p.name not in keep:
                p.unlink(missing_ok=True)

    def pic(self, home: str) -> Path:
        return self.file.parent / f"list-{hashlib.sha1(home.encode()).hexdigest()[:16]}.jpg"

    def _save(self) -> None:
        for k in sorted(self.rows, key=lambda k: self.rows[k]["used"])[:-KEEP]:
            self.pic(k).unlink(missing_ok=True)
            del self.rows[k]
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.rows, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.file)

    def _row(self, home: str) -> dict:
        return self.rows.setdefault(home, {"bg": "", "accent": "", "pic": "", "own": False, "shade": 0.7, "used": time.time()})

    def set(self, home: str, bg: object = None, accent: object = None, own: object = None) -> bool:
        """바꿀 것만. 모르는 값이면 아무것도 안 바꿈. 정한 것이 하나도 안 남으면 분위기를 뺌."""
        old = self.rows.get(home)
        has = bool(old and old["pic"])
        if not home_ok(home) or bg is not None and bg != "" and not is_hex(bg) and not (bg == "cover" and has) or accent not in (None, "") and not is_hex(accent) or own is not None and (type(own) is not bool or own and not has):
            return False
        row = self._row(home)
        row.update({k: v for k, v in (("bg", bg), ("accent", accent), ("own", own)) if v is not None}, used=time.time())
        if row["pic"] and row["bg"] != "cover" and not row["own"]:       # 아무 데도 안 쓰는 사진은 안 둠
            self.pic(home).unlink(missing_ok=True)
            row["pic"] = ""
        if not (row["bg"] or row["accent"] or row["own"]):
            self.rows.pop(home)
        self._save()
        return True

    def picture(self, home: str, data: bytes, shade: float, own: bool) -> bool:
        """화면이 줄여서 보낸 JPG 한 장. own이면 내가 고른 사진(커버로도 씀), 아니면 첫 곡의 커버를 배경에 쓰려고 옮겨 둔 것."""
        if not home_ok(home) or data[:3] != b"\xff\xd8\xff" or data[-2:] != b"\xff\xd9" or len(data) > 600_000:
            return False
        p = self.pic(home)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, p)
        finally:
            tmp.unlink(missing_ok=True)
        self._row(home).update(pic=str(time.time_ns()), shade=round(max(0.0, min(1.0, shade)), 2), used=time.time(), **({"own": True} if own else {"own": False, "bg": "cover"}))
        self._save()
        return True

    def drop(self, home: str) -> bool:
        if self.rows.pop(home, None) is None:
            return False
        self.pic(home).unlink(missing_ok=True)
        self._save()
        return True

    def used(self, home: str) -> None:
        """그 목록의 곡이 나옴: 오래 안 쓴 것부터 빼려고. 하루에 한 번만 적음."""
        row = self.rows.get(home)
        if row and time.time() - row["used"] > 86400:
            row["used"] = time.time()
            try:
                self._save()
            except OSError:
                pass

    def public(self) -> dict:
        return {k: {x: y for x, y in r.items() if x != "used"} for k, r in self.rows.items()}
