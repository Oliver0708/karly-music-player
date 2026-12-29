"""앱 이름: 글에 끼우는 규칙, 그리고 바꾸면 안 되는 이름이 그대로인지(바뀌면 옛 앱이 업데이트를 못 받거나 로그인과 설정을 잃음)"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import karly_app
from karly_app import autostart, names, paths, swap, updater

R = Path(__file__).resolve().parent.parent


def check(name, ok, why=""):
    print("통과" if ok else "실패", name, "" if ok else why, flush=True)
    if not ok:
        sys.exit(1)


T = "{앱}를 {앱}을 {앱}가 {앱}이 {앱}는 {앱}은 {앱}로 {앱}으로 {앱}와 {앱}예요 {앱}이에요. {앱}에서 {앱}도 {앱}의 {앱} 앱"
check("받침이 없는 이름", names.fit(T, "나무") == "나무를 나무를 나무가 나무가 나무는 나무는 나무로 나무로 나무와 나무예요 나무예요. 나무에서 나무도 나무의 나무 앱", names.fit(T, "나무"))
check("받침이 있는 이름", names.fit(T, "노랑") == "노랑을 노랑을 노랑이 노랑이 노랑은 노랑은 노랑으로 노랑으로 노랑과 노랑이에요 노랑이에요. 노랑에서 노랑도 노랑의 노랑 앱", names.fit(T, "노랑"))
check("ㄹ 받침은 '로'", names.fit("{앱}로 {앱}를", "달") == "달로 달을")
check("영어 이름은 지금까지처럼", names.fit(T, "Karly").startswith("Karly를 Karly를 Karly가"))
check("컴퓨터가 찾는 이름은 그대로", karly_app.FILE_NAME == "Karly Music Player" and karly_app.KEYCHAIN_SERVICE == "Karly Music Player" and karly_app.KEYCHAIN_ACCOUNT == "device-token"
      and autostart.LABEL == "com.karly.player.discord" and autostart.MUTEX.endswith("KarlyMusicPlayer") and "Karly Music Player.exe" in swap.OURS)
check("폴더는 그대로", all("karly" in str(p).lower() for p in (paths.data_dir(), paths.cache_dir(), paths.log_dir())) or bool(__import__("os").getenv("KARLY_HOME")))
check("묶는 스크립트의 이름과 앱 번호는 그대로", '--name "Karly Music Player"' in (R / "packaging/build_mac.sh").read_text(encoding="utf-8") and "com.karly.player" in (R / "packaging/build_mac.sh").read_text(encoding="utf-8")
      and '--name "Karly Music Player"' in (R / "packaging/build_windows.ps1").read_text(encoding="utf-8-sig"))
left = [f"{f.name}:{i}" for f in [*(R / "karly_app/ui").glob("*.js"), *(R / "karly_app/ui").glob("*.html")] for i, l in enumerate(f.read_text(encoding="utf-8").splitlines(), 1) if "Karly" in l.replace("X-Karly-Key", "")]
check("화면 글에 이름을 바로 적은 곳이 없음", not left, left)
from karly_app.server import UIServer
out = "".join(UIServer._page(n) for n in ("index.html", "mini.html", "app.js", "mini.js"))
check("내보낸 화면에는 빈칸이 안 남음", "{앱" not in out and "{온전한" not in out and f"<title>{names.NAME}</title>" in out, re.findall(r".{20}\{[앱온].{20}", out)[:3])
