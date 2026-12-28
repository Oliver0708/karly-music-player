"""업데이트가 바뀐 부분만 받게 하는 부품표(….json) 만들기. 읽는 쪽은 karly_app/parts.py. 묶는 자리의 파이썬(numpy가 있음)으로 돌림.
  python packaging/parts_table.py mac "….zip"      ditto로 만든 zip을 다시 써서(앱 실행 파일만 압축하지 않고) 옆에 부품표를 둠
윈도우의 zip과 표는 build_setup.py가 이것을 불러서 만듦."""
import hashlib
import json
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
    return write(table(zip_, top, main), zip_)


if __name__ == "__main__":
    if sys.argv[1] != "mac":
        sys.exit(__doc__)
    made = mac(Path(sys.argv[2]).resolve())
    print(made.name, made.stat().st_size)
