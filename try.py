"""고친 가사 고르기를 진짜 서비스로. 글은 안 찍음."""
import os, sys, tempfile, time
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from karly_app import lyrics
from karly_app.media import Track
real, n = lyrics.get_json, [0]
def slow(u, timeout=6): n[0] += 1; time.sleep(1.5); return real(u, timeout)
lyrics.get_json = slow
for title, sec in (("10CM - 사랑은 은하수 다방에서 [가사/Lyrics]", 171), ("버스커 버스커(Busker Busker) - 벚꽃 엔딩 [가사/Lyrics]", 261), ("10cm - 봄이 좋냐?? [가사/Lyrics]", 206), ("더 넛츠(The NuTs) - 사랑의 바보 [가사/Lyrics]", 262), ("이무진 - 눈이 오잖아 (Feat.헤이즈) [가사/Lyrics]", 232), ("10CM - 폰서트 [가사/Lyrics]", 198)):
    t = Track(title, "x", kind="web", page_url="https://www.youtube.com/watch?v=abcdefghijk", duration_ms=sec * 1000); n[0] = 0
    try: L = lyrics.look(t)[0]; print("결과", title[:24], len(L), "줄", (L[0][0], L[-1][0]) if L else "", "어긋남" if lyrics.bent(L) else "멀쩡", "물어본 수", n[0])
    except Exception as e: print("결과", title, type(e).__name__, e)
t = Track("10CM - 사랑은 은하수 다방에서", "x", kind="web", duration_ms=171000); print("결과 직접", [(r["id"], r["duration"]) for r in lyrics.by_hand("사랑은 은하수 다방에서", "10CM", t)][:5])
# 2
