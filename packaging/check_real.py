"""공개된 릴리스에서 작은 설치 파일이 정말 받아서 깔리는지(가짜 GitHub 없이). 빌드 컴퓨터에서만.   python packaging/check_real.py "받은 파일이 있는 폴더" 버전
폴더에는 친구들이 받는 작은 파일과, 견줄 부품표와 짐이 있음."""
import importlib
import json
import plistlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
MAC = sys.platform == "darwin"
C = importlib.import_module("check_small_mac" if MAC else "check_small")
want = sys.argv[2]


class Real:
    """진짜 릴리스. 견줄 부품표와 짐의 크기만 앎. 아무것도 흉내 내지 않음."""
    def __init__(self, dist, table, pack):
        self.real = {n: (Path(dist) / n).read_bytes() for n in (table, pack)}
        self.version, self.asked = json.loads(self.real[table])["version"], []

    def reset(self):
        pass

    def close(self):
        pass


C.Hub = Real
check = C.check
if MAC:
    done = C.wiped

    def wiped():
        got = plistlib.loads((C.APP / "Contents/Info.plist").read_bytes())["CFBundleShortVersionString"]
        check(f"깔린 앱의 버전이 {want}", got == want, got)
        return done()
    C.wiped = wiped
else:
    clean = C.clean

    def wiped(*a):
        if not a and C.HERE.exe.exists():
            got = C.value(C.LIST, "DisplayVersion")
            check(f"깔린 앱의 버전이 {want}", got == want, got)
        return clean(*a)
    C.clean = wiped
sys.argv = [sys.argv[0], sys.argv[1], "fresh"]
sys.exit(C.main())
