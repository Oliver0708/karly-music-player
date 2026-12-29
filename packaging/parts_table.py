"""업데이트가 바뀐 부분만 받게 하는 부품표(….json) 만들기. 읽는 쪽은 karly_app/parts.py. 묶는 자리의 파이썬(numpy가 있음)으로 돌림.
  python packaging/parts_table.py mac "….zip"      ditto로 만든 zip을 다시 써서(앱 실행 파일만 압축하지 않고) 옆에 부품표와, 작은 설치 파일이 받을 ….pack을 둠
윈도우의 zip과 표는 build_setup.py가 이것을 불러서 만듦."""
import hashlib
import json
import lzma
import os
import re
import stat
import struct
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from karly_app import parts                                                                              # noqa: E402

VERSION = re.search(r'^APP_VERSION = "(.*)"$', (ROOT / "karly_app/__init__.py").read_text(encoding="utf-8"), re.M)[1]


def table(zip_: Path, top: str, main: str) -> dict:
    """zip에서 top/ 아래의 파일로 표를 만듦. main은 조각낼 실행 파일."""
    files, cuts = [], {}
    with zipfile.ZipFile(zip_) as z, open(zip_, "rb") as raw:
        for i in z.infolist():
            if not i.filename.startswith(top + "/") or i.filename.endswith("/"):
                continue
            name, data = i.filename[len(top) + 1:], z.read(i)
            raw.seek(i.header_offset)
            head = raw.read(30)
            at = i.header_offset + 30 + sum(struct.unpack("<HH", head[26:30]))
            mode = i.external_attr >> 16
            if not stat.S_IFMT(mode):
                mode = stat.S_IFREG | (stat.S_IMODE(mode) or 0o644)
            files.append([name, len(data), hashlib.sha256(data).hexdigest(), mode, at, i.compress_size, i.compress_type])
            if name == main:
                assert i.compress_type == zipfile.ZIP_STORED, "실행 파일은 압축하지 않고 넣어야 함"
                n, cuts[name] = 0, []
                for size in parts.cut(data):
                    cuts[name].append([size, parts.mark(data[n:n + size])])
                    n += size
    assert main in cuts, main
    return {"v": 1, "version": VERSION, "zip": {"name": zip_.name, "size": zip_.stat().st_size}, "files": files, "cuts": cuts}


def write(t: dict, zip_: Path) -> Path:
    to = zip_.with_suffix(".json")
    to.write_text(json.dumps(t, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    parts.read(to.read_bytes(), VERSION, zip_.name, zip_.stat().st_size)      # 앱이 읽을 수 있는지
    return to


def mac(zip_: Path) -> Path:
    top = f"{zip_.stem}/Karly Music Player.app"
    main = "Contents/MacOS/Karly Music Player"
    tmp = zip_.with_suffix(".tmp")
    with zipfile.ZipFile(zip_) as a, zipfile.ZipFile(tmp, "w") as b:
        for i in a.infolist():
            n = zipfile.ZipInfo(i.filename, i.date_time)
            n.create_system, n.external_attr = 3, i.external_attr
            n.compress_type = zipfile.ZIP_STORED if i.filename == f"{top}/{main}" or i.is_dir() or stat.S_ISLNK(i.external_attr >> 16) else zipfile.ZIP_DEFLATED
            b.writestr(n, a.read(i), compresslevel=9)
    tmp.replace(zip_)
    t, load = table(zip_, top, main), zip_.with_suffix(".pack")
    size = mac_pack(zip_, top, main, load)
    t["setup"] = {"pack": {"name": load.name, "size": load.stat().st_size, "sha256": hashlib.sha256(load.read_bytes()).hexdigest()}, "sizes": size,
                  "parts": (ROOT / "karly_app/ui/parts.txt").read_text(encoding="utf-8"), "licenses": (ROOT / "THIRD_PARTY.md").read_text(encoding="utf-8")}
    return write(t, zip_)


def mac_pack(zip_: Path, top: str, main: str, to: Path) -> dict:
    """머리("KPK2", 목록의 길이, 목록)와, 파일들을 이은 xz 하나(맥에 들어 있는 Compression이 읽는 모양). 링크는 가리키는 곳을 글로 넣음. 화면에 보일 크기를 돌려줌(agree.py의 sizes와 같은 나눔)."""
    size = {"app": 0, "ffmpeg": 0, "rest": 0}
    with zipfile.ZipFile(zip_) as z:
        fs = [(i.filename[len(top) + 1:], i.external_attr >> 16, z.read(i)) for i in z.infolist() if i.filename.startswith(top + "/") and not i.is_dir()]
    fs.sort(key=lambda f: (f[0] != main, "/karly_app/bin/" not in f[0], Path(f[0]).suffix.lower(), f[0]))      # 앱 실행 파일이 맨 앞, 거의 같은 ffmpeg와 ffprobe는 나란히
    rows = "".join(f"{len(d)}\t{hashlib.sha256(d).hexdigest()}\t{m:o}\t{n}\n" for n, m, d in fs).encode("utf-8")
    c = lzma.LZMACompressor(lzma.FORMAT_XZ, check=lzma.CHECK_CRC32, filters=[{"id": lzma.FILTER_LZMA2, "preset": 1 if os.environ.get("KARLY_QUICK") else 9, "dict_size": 64 << 20}])
    with open(to, "wb") as o:
        o.write(b"KPK2" + struct.pack("<I", len(rows)) + rows)
        for n, m, d in fs:
            assert "\t" not in n and "\n" not in n and stat.S_IFMT(m) in (stat.S_IFREG, stat.S_IFLNK), n
            o.write(c.compress(d))
            if not stat.S_ISLNK(m):
                size["ffmpeg" if "/karly_app/bin/" in n else "app" if "/karly_app/" in n or n.startswith("Contents/MacOS/") else "rest"] += len(d)
        o.write(c.flush())
    return {**size, "all": sum(size.values())}


if __name__ == "__main__":
    if sys.argv[1] != "mac":
        sys.exit(__doc__)
    made = mac(Path(sys.argv[2]).resolve())
    for f in (Path(sys.argv[2]).resolve(), made, made.with_suffix(".pack")):
        print(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest())
