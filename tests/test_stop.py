"""서버 재생이 끝난 까닭을 화면 글로: 새 접속구, 옛 접속구(까닭이 없음), 옛 앱이 모르는 값."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from karly_app.gate import STOP_CAUSES, stop_text


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d); assert ok, d


p = {"cause": "person", "by": "나무", "by_id": "7", "act": "stop"}
check("누른 사람", stop_text(p, "1") == "나무님이 정지를 눌러서 서버 재생이 끝났어요.", stop_text(p, "1"))
check("내가 누름", stop_text(p, "7") == "정지를 눌러서 서버 재생이 끝났어요.")
check("내보냄", "나무님이 칼리를 통화방에서 내보내서" in stop_text({**p, "act": "leave"}))
check("방이 없어짐, 듣는 사람 없음", "통화방이 없어져서" in stop_text({"cause": "room_deleted"}) and "듣는 사람이 없어서" in stop_text({"cause": "empty"}))
old = stop_text({"type": "finished", "reason": "stopped"})
check("옛 접속구라 까닭을 모르면 사람 탓을 하지 않음", old == "통화방에서 재생이 멈춰서 서버 재생이 끝났어요." and "누군가" not in old)
check("모르는 까닭이 와도 됨", stop_text({"cause": "뭐지"}) == old and stop_text({"cause": "person"}) == old and all(v.endswith("끝났어요.") for v in STOP_CAUSES.values()))
print("모두 통과")
