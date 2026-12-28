"""윈도우 설치 파일과 업데이트용 파일 만들기. 윈도우에 들어 있는 .NET Framework의 csc로 묶어서 따로 까는 도구가 없음.
  python packaging/build_setup.py "packaging/dist/Karly Music Player"        묶은 앱 폴더 옆에 아래 다섯을 만듦(폴더 안에는 지우기 프로그램 _internal/remove.exe를 넣음)
  python packaging/build_setup.py --version-file 파일                         PyInstaller가 앱 실행 파일에 적을 이름과 버전

  Karly-Music-Player.exe           친구들이 받는 작은 설치 파일. 켜면 가장 새 버전의 .pack을 받아서 깖. 버전이 안 들어 있어서, 소스가 그대로면 버전이 바뀌어도 한 글자도 안 바뀜
                                   (엣지는 처음 보는 파일을 막아서, 같은 파일이 오래 쓰여야 덜 막음. 안에 넣는 글은 setup/small의 것으로 묶고, 보일 글은 부품표에서 받음. 달라지면 build.yml이 멈춤)
  Karly-Music-Player-full.exe      다 들어 있는 설치 파일(작은 것이 안 될 때) = 설치 프로그램 + .pack + 꼬리(길이, sha256, 표시)
  Karly-Music-Player-windows.pack  처음 깔 때 받는 것: 앱 파일을 이어 한 번에 LZMA로 묶음(FFmpeg 둘이 거의 같아서 zip의 절반)
  Karly-Music-Player-windows.zip   앱의 업데이트가 받는 것. 0.2.2까지는 통째로, 그 뒤로는 바뀐 자리만
  Karly-Music-Player-windows.json  부품표(parts_table.py). 작은 설치 파일도 여기서 가장 새 버전과 .pack의 sha256을 읽음
시험으로 빨리 묶을 때만 KARLY_QUICK=1(덜 줄임)"""
import hashlib
import json
import lzma
import os
import re
import struct
import subprocess
import sys
import tempfile
import uuid
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FILE = "Karly Music Player"
OUT_ZIP, OUT_PACK, OUT_EXE, OUT_FULL = "Karly-Music-Player-windows.zip", "Karly-Music-Player-windows.pack", "Karly-Music-Player.exe", "Karly-Music-Player-full.exe"
sys.path.insert(0, str(HERE))
import parts_table                                                                                       # noqa: E402

NAMES = json.loads((ROOT / "karly_app/name.json").read_text(encoding="utf-8"))
VERSION = re.search(r'^APP_VERSION = "(.*)"$', (ROOT / "karly_app/__init__.py").read_text(encoding="utf-8"), re.M)[1]


def version_file(to: Path) -> None:
    n = tuple(int(x) for x in VERSION.split(".")) + (0,)
    rows = {"CompanyName": NAMES["name"], "FileDescription": NAMES["name"], "FileVersion": VERSION, "ProductName": NAMES["name"], "ProductVersion": VERSION, "OriginalFilename": f"{FILE}.exe"}
    to.write_text(f"VSVersionInfo(ffi=FixedFileInfo(filevers={n}, prodvers={n}, mask=0x3f, flags=0, OS=0x40004, fileType=1, subtype=0, date=(0, 0)), kids=["
                  f"StringFileInfo([StringTable('041204b0', [{', '.join(f'StringStruct({k!r}, {v!r})' for k, v in rows.items())}])]), VarFileInfo([VarStruct('Translation', [1042, 1200])])])\n", encoding="utf-8")


def sizes(app: Path) -> dict:
    """동의 화면에 보일 크기. 진짜 폴더에서 잼."""
    s = {"app": 0, "ffmpeg": 0, "rest": 0}
    for f in app.rglob("*"):
        if f.is_file():
            n = f.relative_to(app).as_posix()
            s["ffmpeg" if n.startswith("_internal/karly_app/bin/") else "app" if "/" not in n or n.startswith("_internal/karly_app/") or n.endswith("/remove.exe") else "rest"] += f.stat().st_size
    return {**s, "all": sum(s.values())}


def compile_(kind: str, out: Path, nums: dict) -> None:
    net = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319"
    title, version = NAMES["name"] + (" 지우기" if kind == "remove" else " 설치"), VERSION if kind == "setup" else "1.0.0"      # 나머지 둘은 앱의 버전이 바뀌어도 그대로여야 함
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "info.txt").write_text("".join(f"{k}={v}\n" for k, v in {"kind": kind, "name": NAMES["name"], "short": NAMES["short"], "slogan": NAMES["slogan"], "before": "|".join(NAMES["before"]), **({"version": VERSION} if kind == "setup" else {}), **nums}.items()), encoding="utf-8")
        (t / "About.cs").write_text('using System.Reflection;\n[assembly: AssemblyTitle("%s")] [assembly: AssemblyProduct("%s")] [assembly: AssemblyCompany("%s")] [assembly: AssemblyVersion("%s.0")] [assembly: AssemblyFileVersion("%s.0")] [assembly: AssemblyInformationalVersion("%s")]\n'
                                    % (title, NAMES["name"], NAMES["name"], version, version, version), encoding="utf-8")
        icon = ROOT / "karly_app/ui/icon-violet.ico"
        keep = HERE / "setup/small"
        res = {t / "info.txt": "info.txt", (keep if kind == "small" else ROOT / "karly_app/ui") / "parts.txt": "parts.txt", (keep if kind == "small" else ROOT) / "THIRD_PARTY.md": "THIRD_PARTY.md", HERE / "setup/slides.txt": "slides.txt", icon: "icon.ico"}
        r = subprocess.run([str(net / "csc.exe"), "/nologo", "/target:winexe", "/optimize+", "/platform:anycpu", "/codepage:65001", "/utf8output", f"/out:{out}", f"/win32icon:{icon}", f"/win32manifest:{HERE / 'setup/setup.manifest'}",
                            f"/lib:{net},{net / 'WPF'}", *(f"/r:{x}.dll" for x in ("PresentationFramework", "PresentationCore", "WindowsBase", "System.Xaml", "System.Core", "System.Web.Extensions")),
                            *(f"/resource:{f},{n}" for f, n in res.items()), str(t / "About.cs"), *(str(HERE / f"setup/{n}.cs") for n in ("Lzma", "Work", "Get", "Stage", "Screens"))], capture_output=True)
        print(r.stdout.decode("utf-8", "replace").strip())
        if r.returncode:
            sys.exit(f"{kind}를 묶지 못했어요")
        steady(out)


def steady(exe: Path) -> None:
    """같은 소스면 늘 같은 파일이 되게: csc가 넣는 묶은 때와 아무렇게나 고른 번호(MVID)를 내용에서 셈한 것으로 바꿈."""
    b = bytearray(exe.read_bytes())
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    meta = b.index(b"BSJB")
    at = meta + 16 + struct.unpack_from("<I", b, meta + 12)[0] + 4
    for _ in range(struct.unpack_from("<H", b, at - 2)[0]):
        off, _size = struct.unpack_from("<II", b, at)
        end = b.index(b"\0", at + 8)
        if b[at + 8:end] == b"#GUID":
            mvid = meta + off
        at = at + 8 + (end - at - 8) // 4 * 4 + 4
    was = str(uuid.UUID(bytes_le=bytes(b[mvid:mvid + 16]))).upper().encode()
    b[pe + 8:pe + 12] = b[pe + 88:pe + 92] = bytes(4)
    b[mvid:mvid + 16] = bytes(16)
    b = bytearray(bytes(b).replace(was, b"0" * 8 + b"-0000-0000-0000-" + b"0" * 12))
    new = uuid.UUID(bytes_le=hashlib.sha256(b).digest()[:16])
    b[mvid:mvid + 16] = new.bytes_le
    exe.write_bytes(bytes(b).replace(b"0" * 8 + b"-0000-0000-0000-" + b"0" * 12, str(new).upper().encode()))


def pack_zip(app: Path, to: Path) -> None:
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(app.rglob("*")):
            if f.is_file():                                  # 실행 파일은 압축하지 않음: 업데이트가 그 안의 한 도막만 받을 수 있게
                z.write(f, f"{FILE}/{f.relative_to(app).as_posix()}", zipfile.ZIP_STORED if f == app / f"{FILE}.exe" else None)


def pack_all(app: Path, to: Path) -> None:
    """머리("KPK1", 목록의 길이, 목록)와, 파일들을 이은 LZMA 하나. 앱 실행 파일이 맨 앞, 거의 같은 ffmpeg와 ffprobe는 나란히."""
    fs = sorted((f for f in app.rglob("*") if f.is_file()), key=lambda f: (f != app / f"{FILE}.exe", f.name not in ("ffmpeg.exe", "ffprobe.exe"), f.suffix.lower(), f.relative_to(app).as_posix()))
    rows = "".join(f"{f.stat().st_size}\t{hashlib.sha256(f.read_bytes()).hexdigest()}\t{f.relative_to(app).as_posix()}\n" for f in fs).encode("utf-8")
    c = lzma.LZMACompressor(lzma.FORMAT_ALONE, filters=[{"id": lzma.FILTER_LZMA1, "preset": 1 if os.environ.get("KARLY_QUICK") else 9, "dict_size": 128 << 20}])
    with open(to, "wb") as o:
        o.write(b"KPK1" + struct.pack("<I", len(rows)) + rows)
        for f in fs:
            o.write(c.compress(f.read_bytes()))
        o.write(c.flush())


def join(stub: Path, load: Path, to: Path) -> None:
    data = load.read_bytes()
    to.write_bytes(stub.read_bytes() + data + struct.pack("<q", len(data)) + hashlib.sha256(data).digest() + b"KARLYPAY")


def repo() -> str:
    """작은 설치 파일이 받을 저장소: set_release.py가 defaults.json에 적은 것."""
    m = re.fullmatch(r"https://api\.github\.com/repos/([\w.-]+/[\w.-]+)/releases/latest", json.loads((ROOT / "karly_app/defaults.json").read_text(encoding="utf-8")).get("update_url", ""))
    return m[1] if m else ""


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "--version-file":
        return version_file(Path(sys.argv[2]))
    app = Path(sys.argv[1]).resolve()
    if not (app / f"{FILE}.exe").is_file():
        sys.exit(f"묶은 앱이 없어요: {app}")
    compile_("remove", app / "_internal/remove.exe", {})
    zip_, load, exe, full = (app.parent / n for n in (OUT_ZIP, OUT_PACK, OUT_EXE, OUT_FULL))
    size = sizes(app)
    pack_zip(app, zip_)
    pack_all(app, load)
    t = parts_table.table(zip_, FILE, f"{FILE}.exe")
    t["setup"] = {"pack": {"name": load.name, "size": load.stat().st_size, "sha256": hashlib.sha256(load.read_bytes()).hexdigest()}, "sizes": size,
                  "parts": (ROOT / "karly_app/ui/parts.txt").read_text(encoding="utf-8"), "licenses": (ROOT / "THIRD_PARTY.md").read_text(encoding="utf-8")}
    table = parts_table.write(t, zip_)
    with tempfile.TemporaryDirectory() as d:
        compile_("setup", Path(d) / "setup.exe", size)
        join(Path(d) / "setup.exe", load, full)
        exe.unlink(missing_ok=True)
        if repo():
            compile_("small", exe, {"repo": repo()})
            compile_("small", Path(d) / exe.name, {"repo": repo()})      # 파일 이름도 안에 적혀서 같은 이름으로
            if (Path(d) / exe.name).read_bytes() != exe.read_bytes():
                sys.exit("작은 설치 파일이 묶을 때마다 달라져요")
        else:
            print("받을 저장소가 안 적혀 있어서 작은 설치 파일은 안 만들어요(set_release.py를 먼저)")
    for f in (exe, full, load, zip_, table):
        if f.exists():
            print(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
