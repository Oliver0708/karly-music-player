"""검색 화면: 찾은 곡의 차례, 한쪽이나 둘 다 안 될 때, 잇달아 찾을 때 마지막 것만, 잠겼을 때. 유튜브 자리에는 가짜를 씀."""
import asyncio, json, os, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
from karly_app import core as kcore, search
from karly_app.core import Core
from karly_app.server import LOCKED_OK, METHODS


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
E = lambda i, title, who="누구", dur=200, **k: {"id": f"v{i:010d}", "title": title, "channel": who, "duration": dur, **k}
ROWS = [E(1, "밤편지 커버", "노래하는 사람"), E(2, "밤편지 1시간", dur=3600), E(3, "아이유 밤편지 Official MV", "1theK"), E(4, "밤편지 라이브 방송", live_status="is_live"), E(5, "밤편지", "IU - Topic"),
        E(6, "[Deleted video]"), E(7, None), E(5, "밤편지", "IU - Topic"), E(8, "밤편지 첫 공개", live_status="is_upcoming")]
SONGS = [{"id": "v0000000005", "title": "밤편지"}, {"id": "v0000000009", "title": "밤편지 (Inst.)"}]
asked, real = [], search.flat
def fake(rows, songs, slow=0.0):
    def flat(what, limit, **more):
        asked.append(what); time.sleep(slow); got = songs if "music.youtube" in what else rows
        if isinstance(got, Exception): raise got
        return [e for e in got if search.VIDEO_ID.match(e["id"])][:limit]
    search.flat = flat


def order():
    fake(ROWS, SONGS); r = search.find_many("아이유 밤편지"); names = [s["title"] for s in r]
    check("원곡이 위, 커버와 한 시간짜리는 아래", names[:2] == ["밤편지", "아이유 밤편지 Official MV"] and names.index("밤편지 커버") > 1 and names[-1] == "밤편지 1시간", names)
    check("맨 위는 대기열 칸이 고르는 곡과 같음", r[0]["url"] == search.find_song("아이유 밤편지")); check("방송, 지운 영상, 이름 없는 것, 겹친 것은 빠짐", len(r) == 5 and len({s["url"] for s in r}) == 5, names)
    check("채널 이름의 ' - Topic'은 뗌", r[0]["artist"] == "IU" and r[0]["duration_ms"] == 200_000); check("유튜브 뮤직에만 있는 곡도 보임", "밤편지 (Inst.)" in names)
    check("커버를 찾으면 커버가 위", search.find_many("밤편지 커버")[0]["title"] == "밤편지 커버")
    fake(ROWS, OSError("x")); check("유튜브 뮤직만 안 되면 유튜브 결과", len(search.find_many("밤편지")) == 4); fake(OSError("x"), SONGS); r = search.find_many("밤편지"); check("유튜브만 안 되면 유튜브 뮤직 결과", [s["title"] for s in r][0] == "밤편지" and r[0]["artist"] == "" and r[0]["duration_ms"] == 0)
    fake([], []); check("없으면 빈 목록", search.find_many("ㅁㄴㅇ") == [])
    for a, b in ((OSError("x"), OSError("y")), (OSError("x"), [])):
        fake(a, b)
        try: search.find_many("밤"); bad = False
        except OSError: bad = True
        check("답이 없으면 없는 곡이라 하지 않고 안 된다고 함", bad)
    was = search.FIND_WAIT_S, search.SONGS_WAIT_S; search.FIND_WAIT_S = search.SONGS_WAIT_S = 0.2; fake(ROWS, SONGS, slow=1.5); at = time.monotonic()
    try: search.find_many("밤"); bad = False
    except TimeoutError: bad = True
    check("끝없이 기다리지 않음", bad and time.monotonic() - at < 1); search.FIND_WAIT_S, search.SONGS_WAIT_S = was


async def app():
    core = Core(asyncio.get_running_loop()); check("잠긴 동안에는 못 씀", {"find_songs", "listened"} <= METHODS and not {"find_songs", "listened"} & LOCKED_OK)
    check("빈 말", not (await core.find_songs("  "))["ok"] and not (await core.find_songs(None))["ok"]); running, most, lock, seen = [0], [0], threading.Lock(), []
    def slow(q):
        with lock: running[0] += 1; most[0] = max(most[0], running[0]); seen.append(q)
        time.sleep(0.15)
        with lock: running[0] -= 1
        if q == "끊김": raise OSError("x")
        return [] if q == "없음" else [{"title": q}]
    search.find_many = slow
    got = await asyncio.gather(*(core.find_songs(f"말 {i}") for i in range(12)))
    check("잇달아 물어도 한 번에 둘까지, 사이의 것은 안 물음", most[0] == 2 and seen == ["말 0", "말 1", "말 11"], (most, seen)); check("마지막 것은 답이 옴", got[-1] == {"ok": True, "songs": [{"title": "말 11"}]} and all(g.get("old") for g in got[2:-1]))
    n = len(seen); r = await core.find_songs("  말   11 "); check("방금 찾은 말은 또 안 물음", r["songs"][0]["title"] == "말 11" and len(seen) == n)
    r = await core.find_songs("끊김"); check("안 되면 까닭을 말함", not r["ok"] and "대답하지 않아요" in r["message"]); await core.find_songs("끊김"); check("안 됐던 것은 다시 물음", seen.count("끊김") == 2)
    await core.find_songs("없음"); await core.find_songs("없음"); check("못 찾은 것도 기억하지 않음", seen.count("없음") == 2); await core.find_songs("가" * 900); check("아주 긴 글은 잘라서", len(seen[-1]) == 200)
    core._found = {str(i): (time.monotonic(), []) for i in range(kcore.FIND_KEEP)}; await core.find_songs("새 말"); check("기억하는 수가 안 늘어남", len(core._found) == kcore.FIND_KEEP and "새 말" in core._found and "0" not in core._found)
    core._found["새 말"] = (time.monotonic() - kcore.FIND_KEEP_S - 1, []); await core.find_songs("새 말"); check("오래된 답은 새로 찾음", seen.count("새 말") == 2)
    print("검색 시험 통과", flush=True); os._exit(0)

order(); asyncio.run(app())
