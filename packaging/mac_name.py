"""묶은 Mac 앱에 보이는 이름 붙이기: 독, 메뉴 막대, Finder에 name.json의 이름이 보이게. 파일 이름(Karly Music Player.app)과 번들 번호는 그대로.
  python packaging/mac_name.py "packaging/dist/Karly Music Player.app"
Finder는 파일 이름과 CFBundleDisplayName이 같을 때만 언어별 이름(InfoPlist.strings)을 보여 주므로, Info.plist에는 파일 이름을 두고 언어마다 새 이름을 둠.
언어 폴더가 생기면 파일 고르는 창 같은 Mac의 창도 그 언어로 나옴."""
import json
import plistlib
import subprocess
import sys
from pathlib import Path

LANGS = ("ko", "en", "ja")


def main(app: Path) -> None:
    name = json.loads((Path(__file__).resolve().parent.parent / "karly_app/name.json").read_text(encoding="utf-8"))["name"]
    info, res = app / "Contents/Info.plist", app / "Contents/Resources"
    d = plistlib.loads(info.read_bytes())
    d.update({"CFBundleName": name, "CFBundleDisplayName": app.stem, "LSHasLocalizedDisplayName": True, "CFBundleDevelopmentRegion": "en", "CFBundleLocalizations": list(LANGS)})
    info.write_bytes(plistlib.dumps(d))
    for x in LANGS:
        (res / f"{x}.lproj").mkdir(exist_ok=True)
        (res / f"{x}.lproj/InfoPlist.strings").write_bytes(plistlib.dumps({"CFBundleName": name, "CFBundleDisplayName": name}, fmt=plistlib.FMT_BINARY))
    subprocess.run(["codesign", "--force", "--deep", "--all-architectures", "--sign", "-", str(app)], check=True)      # Info.plist를 고쳤으니 서명을 다시(묶기 도구가 하는 것과 같은 임시 서명)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    print("보이는 이름:", name)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
