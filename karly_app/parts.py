"""업데이트에서 바뀐 부분만 받기. 릴리스마다 zip 옆에 '….json'(부품표)이 있음: 앱 파일 하나하나의 크기와 sha256, 그리고 그 파일이 zip의
몇 번째 글자부터 있는지. 쓰던 앱에 똑같은 파일이 있으면 그것을 쓰고, 없는 것만 zip에서 그 자리만 받음(HTTP Range).

앱 실행 파일은 버전마다 다르지만 안의 대부분은 같아서 더 잘게 나눔: 내용에 따라 자르므로(cut) 가운데가 늘거나 줄어도 나머지 조각은 그대로임.
그래서 zip 안에 실행 파일은 압축하지 않고 넣어 둠(어차피 안이 이미 압축돼 있음).

부품표의 sha256은 GitHub이 알려 준 것과 맞아야 하고, 다 만든 파일은 하나하나 부품표의 sha256과 맞아야 함. 하나라도 이상하면 Cannot을 던지고, updater.py가
지금까지처럼 zip을 통째로 받음. 부품표는 packaging/parts_table.py가 만듦."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import zlib
from pathlib import Path, PurePosixPath
from typing import Callable, Optional

import numpy as np

LEAST, MOST, BITS = 2048, 65536, 13            # 조각의 가장 짧은 길이, 가장 긴 길이, 평균(2의 BITS승)쯤
JOIN = 32 * 1024                               # 이보다 가까운 두 자리는 한 번에 받음
MAX_TABLE = 4 * 1024 * 1024
_GEAR = np.array([int.from_bytes(hashlib.sha256(b"karly%d" % n).digest()[:4], "little") for n in range(256)], dtype=np.uint32)


class Cannot(Exception):
    """바뀐 부분만 받을 수 없음: 통째로 받아야 함."""


def cut(data: bytes) -> list[int]:
    """조각들의 길이. 자르는 자리는 바로 앞 32글자의 내용으로만 정해져서, 앞이 밀려도 같은 자리에서 잘림."""
    raw, spots, step = np.frombuffer(data, dtype=np.uint8), [], 1 << 20
    for at in range(0, len(raw), step):
        from_ = max(0, at - 31)
        h = _GEAR[raw[from_:at + step]]
        for w in (1, 2, 4, 8, 16):
            more = h.copy()
            more[w:] += h[:-w] << np.uint32(w)
            h = more
        hit = np.flatnonzero(h[at - from_:] >> np.uint32(32 - BITS) == 0) + at + 1
        spots += hit.tolist()
    out, last = [], 0
    for s in [*spots, len(raw)]:
        while s - last > MOST:
            out.append(MOST)
            last += MOST
        if s - last >= LEAST or (s == len(raw) and s > last):
            out.append(s - last)
            last = s
    return out


def mark(piece: bytes) -> str:
    """조각의 이름. 겹치지 않을 만큼만 짧게: 진짜인지는 파일 전체의 sha256이 봄."""
    return hashlib.sha256(piece).hexdigest()[:16]


# -------------------------------------------------------------------- 부품표 읽기
def read(data: bytes, version: str, zip_name: str, zip_size: int) -> dict:
    """부품표가 이 릴리스의 것이고 모양이 맞는지. 이름이 앱 폴더 밖을 가리키면 안 됨."""
    try:
        t = json.loads(data)
        if t["v"] != 1 or t["version"] != version or t["zip"] != {"name": zip_name, "size": zip_size}:
            raise Cannot("부품표가 이 버전의 것이 아님")
        seen = set()
        for name, size, sha, mode, at, length, how in t["files"]:
            p = PurePosixPath(name)
            if p.is_absolute() or ".." in p.parts or not p.parts or re.search(r'[\\:*?"<>|\0]', name) or name.lower() in seen and os.name == "nt":
                raise Cannot(f"부품표의 이름이 이상함: {name!r}")
            seen.add(name.lower())
            if not (0 <= size <= 1 << 30 and re.fullmatch("[0-9a-f]{64}", sha) and 0 <= at and 0 <= length and at + length <= zip_size and how in (0, 8) and (how or length == size)):
                raise Cannot(f"부품표의 숫자가 이상함: {name!r}")
            if stat.S_IFMT(mode) not in (stat.S_IFREG, stat.S_IFLNK):
                raise Cannot(f"부품표에 이상한 파일이 있음: {name!r}")
        for name, pieces in t["cuts"].items():
            f = next(x for x in t["files"] if x[0] == name)
            if f[6] != 0 or sum(n for n, _ in pieces) != f[1] or any(not 0 < n <= MOST for n, _ in pieces):
                raise Cannot("부품표의 조각이 안 맞음")
        return t
    except Cannot:
        raise
    except Exception as e:
        raise Cannot(f"부품표를 읽지 못함: {type(e).__name__}") from None


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def plan(t: dict, old: Path) -> dict:
    """쓰던 앱(old)에 있는 것과 받을 것. {"same": 그대로 쓸 파일, "own": 실행 파일에서 다시 쓸 조각 {이름: (자리, 길이)}, "get": [(zip의 자리, 길이)]}"""
    same, get, own = set(), [], {}
    for name, size, sha, mode, at, length, _ in t["files"]:
        p = old / name
        if stat.S_ISREG(mode) and p.is_file() and not p.is_symlink() and p.stat().st_size == size and _sha(p) == sha:
            same.add(name)
        elif name in t["cuts"]:
            have: dict = {}
            if p.is_file() and not p.is_symlink() and p.stat().st_size < 1 << 28:
                data, n = p.read_bytes(), 0
                for size_ in cut(data):
                    have.setdefault(mark(data[n:n + size_]), (n, size_))
                    n += size_
            own[name] = have
            for n, m in t["cuts"][name]:
                if have.get(m, (0, -1))[1] != n:
                    get.append((at, n))
                at += n
        elif length:
            get.append((at, length))
    out: list = []
    for at, n in sorted(get):
        if out and at - (out[-1][0] + out[-1][1]) <= JOIN:
            out[-1][1] = max(out[-1][1], at + n - out[-1][0])
        else:
            out.append([at, n])
    return {"same": same, "own": own, "get": [tuple(x) for x in out]}


class _Got:
    """받아 둔 자리들이 이어서 적힌 파일에서, zip의 어느 자리를 읽음."""
    def __init__(self, path: Path, spots: list) -> None:
        self.f, self.where, n = open(path, "rb"), [], 0
        for at, size in spots:
            self.where.append((at, size, n))
            n += size

    def read(self, at: int, size: int) -> bytes:
        for a, n, here in self.where:
            if a <= at and at + size <= a + n:
                self.f.seek(here + at - a)
                return self.f.read(size)
        raise Cannot("받지 않은 자리")


def build(t: dict, old: Path, p: dict, got: Path, to: Path, stop: Callable[[], bool] = lambda: False) -> Path:
    """새 앱을 to에 만듦. 파일마다 sha256이 맞아야 함. to는 비어 있어야 함."""
    parts = _Got(got, p["get"])
    try:
        for name, size, sha, mode, at, length, how in t["files"]:
            if stop():
                raise Cannot("멈춤")
            new = to / name
            new.parent.mkdir(parents=True, exist_ok=True)
            if name in p["same"]:
                shutil.copyfile(old / name, new)
                if _sha(new) != sha:                         # 견준 뒤에 바뀌었거나 덜 옮겨짐
                    raise Cannot(f"옮긴 파일이 다름: {name}")
            else:
                if name in p["own"]:
                    data = _join(t["cuts"][name], p["own"][name], (old / name), parts, at)
                else:
                    data = parts.read(at, length) if length else b""
                    if how:
                        z = zlib.decompressobj(-15)
                        data = z.decompress(data, size + 1)
                if len(data) != size or hashlib.sha256(data).hexdigest() != sha:
                    raise Cannot(f"만든 파일이 다름: {name}")
                if stat.S_ISLNK(mode):
                    aim = data.decode("utf-8")
                    there = os.path.normpath(os.path.join(os.path.dirname(name), aim))
                    if os.path.isabs(aim) or there == ".." or there.startswith(".." + os.sep):
                        raise Cannot(f"바깥을 가리키는 링크: {name}")
                    os.symlink(aim, new)
                    continue
                new.write_bytes(data)
            if os.name != "nt":
                os.chmod(new, stat.S_IMODE(mode) & 0o755 | 0o600)
    finally:
        parts.f.close()
    return to


def _join(pieces: list, have: dict, old: Path, parts: _Got, at: int) -> bytes:
    data, out = old.read_bytes() if have else b"", []
    for n, m in pieces:
        a, size = have.get(m, (0, -1))
        out.append(data[a:a + n] if size == n else parts.read(at, n))
        at += n
    return b"".join(out)


def total(spots: Optional[list]) -> int:
    return sum(n for _, n in spots or [])
