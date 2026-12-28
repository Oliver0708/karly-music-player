"""윈도우 설치 파일 하나(Karly-Music-Player.exe)와 업데이트용 zip 만들기. 윈도우에 들어 있는 .NET Framework의 csc로 묶어서 따로 까는 도구가 없음.
  python packaging/build_setup.py "packaging/dist/Karly Music Player"        묶은 앱 폴더 옆에 zip과 exe를 만듦(폴더 안에는 지우기 프로그램 _internal/remove.exe를 넣음)
  python packaging/build_setup.py --version-file 파일                         PyInstaller가 앱 실행 파일에 적을 이름과 버전

exe = 작은 설치 프로그램 + zip(업데이트가 받는 것과 똑같은 파일) + 꼬리(zip의 길이, sha256, 표시). 자세한 것은 setup/Work.cs"""
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FILE = "Karly Music Player"
OUT_ZIP, OUT_EXE = "Karly-Music-Player-windows.zip", "Karly-Music-Player.exe"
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
    title = NAMES["name"] + (" 설치" if kind == "setup" else " 지우기")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "info.txt").write_text("".join(f"{k}={v}\n" for k, v in {"kind": kind, "name": NAMES["name"], "short": NAMES["short"], "version": VERSION, **nums}.items()), encoding="utf-8")
        (t / "About.cs").write_text('using System.Reflection;\n[assembly: AssemblyTitle("%s")] [assembly: AssemblyProduct("%s")] [assembly: AssemblyCompany("%s")] [assembly: AssemblyVersion("%s.0")] [assembly: AssemblyFileVersion("%s.0")] [assembly: AssemblyInformationalVersion("%s")]\n'
                                    % (title, NAMES["name"], NAMES["name"], VERSION, VERSION, VERSION), encoding="utf-8")
        icon = ROOT / "karly_app/ui/icon-violet.ico"
        res = {t / "info.txt": "info.txt", ROOT / "karly_app/ui/parts.txt": "parts.txt", ROOT / "THIRD_PARTY.md": "THIRD_PARTY.md", icon: "icon.ico"}
        r = subprocess.run([str(net / "csc.exe"), "/nologo", "/target:winexe", "/optimize+", "/platform:anycpu", "/codepage:65001", "/utf8output", f"/out:{out}", f"/win32icon:{icon}", f"/win32manifest:{HERE / 'setup/setup.manifest'}",
                            f"/lib:{net},{net / 'WPF'}", *(f"/r:{x}.dll" for x in ("PresentationFramework", "PresentationCore", "WindowsBase", "System.Xaml", "System.Core", "System.IO.Compression")),
                            *(f"/resource:{f},{n}" for f, n in res.items()), str(t / "About.cs"), str(HERE / "setup/Work.cs"), str(HERE / "setup/Screens.cs")], capture_output=True)
        print(r.stdout.decode("utf-8", "replace").strip())
        if r.returncode:
            sys.exit(f"{kind}를 묶지 못했어요")


def pack(app: Path, to: Path) -> None:
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(app.rglob("*")):
            if f.is_file():
                z.write(f, f"{FILE}/{f.relative_to(app).as_posix()}")


def join(stub: Path, zip_: Path, to: Path) -> None:
    data = zip_.read_bytes()
    to.write_bytes(stub.read_bytes() + data + struct.pack("<q", len(data)) + hashlib.sha256(data).digest() + b"KARLYPAY")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "--version-file":
        return version_file(Path(sys.argv[2]))
    app = Path(sys.argv[1]).resolve()
    if not (app / f"{FILE}.exe").is_file():
        sys.exit(f"묶은 앱이 없어요: {app}")
    compile_("remove", app / "_internal/remove.exe", {"all": 0})
    zip_, exe = app.parent / OUT_ZIP, app.parent / OUT_EXE
    pack(app, zip_)
    with tempfile.TemporaryDirectory() as t:
        compile_("setup", Path(t) / "setup.exe", sizes(app))
        join(Path(t) / "setup.exe", zip_, exe)
    for f in (zip_, exe):
        print(f.name, f.stat().st_size, hashlib.sha256(f.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
