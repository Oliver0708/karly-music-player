"""진짜 LRCLIB에서 제목 몇 개로 가사를 찾아 봄. 앱과 같은 코드. 가사의 글은 찍지 않음."""
import os, sys, tempfile, time
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from karly_app import lyrics, net, titles
from karly_app.media import Track
n = [0]; real = lyrics.get_json
def slow(u, timeout=6): n[0] += 1; time.sleep(1); return real(u, timeout)
lyrics.get_json = slow
ROWS = [("이무진 - 잠깐 시간 될까 / Kpop / Lyrics / 가사", "NN Music", 0), ("이무진 - 애상 [가사/Lyrics]", "옹키", 0), ("릴러말즈 (Leellamarz) - 거리에서 (Feat. ASH ISLAND) [거리에서] | Lyrics/가사", "아띠", 0), ("이무진 - 신호등 [가사/Lyrics]", "가사집", 0), ("잔나비 - 주저하는 연인들을 위해 ㅣ 가사", "가사집", 0), ("허각-물론 [가사]", "가사집", 0), ("너드커넥션 - 좋은 밤 좋은 꿈 #가사 #lyrics #kpop", "노래방", 0), ("QWER - 고민중독 / 가사 해석 / 4K", "가사집", 0)]
for title, ch, sec in ROWS:
    t = Track(title, ch, kind="web", page_url="https://www.youtube.com/watch?v=abcdefghijk", duration_ms=0); who, name = titles.guesses(title, ch)[0]; print("\n##", title, "→", (who, name))
    try: rows = lyrics.by_hand(name, who, t)
    except Exception as e: print("  서비스 오류", type(e).__name__, e); continue
    print("  직접 찾기:", len(rows), "개"); [print("   ", r.get("trackName"), "|", r.get("artistName"), "|", round(r.get("duration") or 0), "초 |", "시간 있음" if r.get("syncedLyrics") else "글만") for r in rows[:6]]
    first = next((r for r in rows if r.get("syncedLyrics") and titles.key(name) in titles.key(r.get("trackName") or "")), None)
    if first: t.duration_ms = int(first["duration"] * 1000) + 700
    n[0] = 0; got = lyrics.look(t); print("  앱이 저절로:", len(got[0]), "줄, 글만", len(got[3]), "줄, 물어본 수", n[0])
# 없는 노래: 엉뚱한 가사가 나오지 않는지
for title, ch, sec in [("가나다라 - 없는노래이름입니다 / 가사", "x", 200), ("이무진 - 사랑 / 가사", "x", 211), ("아무개 - 봄 / Lyrics", "x", 187), ("아무개 - 그대라는 사치스러운 밤 / 가사", "x", 201)]:
    n[0] = 0; got = lyrics.look(Track(title, ch, kind="web", duration_ms=sec * 1000)); print("##", title, "→", len(got[0]), "줄, 물어본 수", n[0])
