"""묶기 직전에 새 버전 확인 주소와 받는 곳을 defaults.json에 적음.  python packaging/set_release.py 계정/저장소
칼리 접속 주소와 지문은 적지 않습니다(집 인터넷 주소라 공개 파일에 넣으면 안 됨). 들어 있으면 멈춥니다."""
import json
import re
import sys
from pathlib import Path

repo = sys.argv[1]
if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
    sys.exit("계정/저장소 모양이 아니에요")
p = Path(__file__).resolve().parent.parent / "karly_app" / "defaults.json"
d = json.loads(p.read_text(encoding="utf-8"))
if d.get("gate_url") or d.get("pin"):
    sys.exit("defaults.json에 칼리 접속 주소나 지문이 들어 있어요. 공개하면 안 되니 비워 주세요.")
if bool(d.get("front")) != bool(d.get("front_pin")) or (d.get("front") and not (re.fullmatch(r"https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev", d["front"]) and re.fullmatch(r"[0-9a-f]{64}", d["front_pin"]))):
    sys.exit("defaults.json의 안내소(front, front_pin)가 이상해요. 안내소는 https://이름.계정.workers.dev, 지문은 64자리예요.")
d["update_url"] = f"https://api.github.com/repos/{repo}/releases/latest"
d["download_url"] = f"https://github.com/{repo}/releases/latest"
p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
