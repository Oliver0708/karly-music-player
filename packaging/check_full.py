"""영상의 전체 화면(karly_app/full.py)을 진짜 창에서 거듭 켜고 꺼 봄. 배포 전 검사로만 씀. 앱이 그리는 제목 줄과 원래 제목 줄 둘 다.
  python packaging/check_full.py "앱 실행 파일"
앱 설정은 임시 폴더에 둠. 하나라도 안 되면 1."""
import json, os, subprocess, sys, tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
bad = []
for own in (True, False):
    home = Path(tempfile.mkdtemp())
    (home / "data").mkdir()
    (home / "data/settings.json").write_text(json.dumps({"discord_start": False, "auto_update": False, "close_to": "quit", "own_bar": own}))
    try:
        code = subprocess.run([sys.argv[1], "--full-test"], env={**os.environ, "KARLY_HOME": str(home)}, timeout=150).returncode
    except subprocess.TimeoutExpired:
        code = "시간 넘김"
    log = (home / "logs/karly.log").read_text(encoding="utf-8", errors="replace")
    print("==", "앱이 그리는 줄" if own else "원래 줄", code)
    print("\n".join(x for x in log.splitlines() if any(k in x for k in ("전체 화면", "제목 줄", "ERROR", "Traceback"))), flush=True)
    if code != 0 or "전체 화면 결과: GOOD" not in log or "Traceback" in log:
        bad.append(own)
sys.exit(1 if bad else 0)
