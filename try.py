"""많이 듣는 노래들의 가사가 서로 얼마나 맞는지 모아 봄. 글은 안 찍고 줄마다 시각과 글의 지문만."""
import base64, hashlib, json, os, sys, tempfile, time, zlib, urllib.parse
from concurrent.futures import ThreadPoolExecutor
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from karly_app import lyrics, titles
S = """10CM|사랑은 은하수 다방에서;10CM|봄이 좋냐??;10CM|폰서트;10CM|스토커;10CM|그라데이션;10CM|안아줘요;버스커 버스커|벚꽃 엔딩;버스커 버스커|여수 밤바다;아이유|밤편지;아이유|좋은 날;아이유|Blueming;아이유|에잇;아이유|LILAC;이무진|신호등;이무진|눈이 오잖아;악뮤|어떻게 이별까지 사랑하겠어, 널 사랑하는 거지;악뮤|오랜 날 오랜 밤;잔나비|주저하는 연인들을 위해;잔나비|뜨거운 여름밤은 가고 남은 건 볼품없지만;혁오|TOMBOY;혁오|위잉위잉;폴킴|모든 날, 모든 순간;폴킴|비;멜로망스|선물;멜로망스|사랑인가 봐;볼빨간사춘기|우주를 줄게;볼빨간사춘기|여행;볼빨간사춘기|나의 사춘기에게;임창정|소주 한 잔;임영웅|사랑은 늘 도망가;박효신|야생화;박효신|눈의 꽃;성시경|너의 모든 순간;성시경|거리에서;윤종신|좋니;적재|별 보러 가자;데이식스|한 페이지가 될 수 있게;DAY6|예뻤어;DAY6|HAPPY;QWER|고민중독;QWER|내 이름 맑음;뉴진스|Ditto;NewJeans|Hype Boy;NewJeans|Attention;IVE|LOVE DIVE;IVE|I AM;에스파|Supernova;aespa|Next Level;BTS|Dynamite;BTS|봄날;BTS|Butter;BLACKPINK|뚜두뚜두;BLACKPINK|How You Like That;빅뱅|BANG BANG BANG;BIGBANG|거짓말;지코|아무노래;창모|METEOR;로꼬|시간이 들겠지;비비|밤양갱;태연|사계;태연|그대라는 시;더 넛츠|사랑의 바보;김광석|서른 즈음에;이문세|소녀;장범준|흔들리는 꽃들 속에서 네 샴푸향이 느껴진거야;장범준|노래방에서;너드커넥션|좋은 밤 좋은 꿈;허각|물론;허각|Hello;에일리|첫눈처럼 너에게 가겠다;크러쉬|Beautiful;헤이즈|비도 오고 그래서;케이윌|이러지마 제발;다비치|8282;씨스타|Touch My Body;트와이스|TT;TWICE|FANCY;레드벨벳|빨간 맛;Ed Sheeran|Shape of You;Adele|Hello;Coldplay|Viva La Vida;The Weeknd|Blinding Lights;Billie Eilish|bad guy;Imagine Dragons|Believer;YOASOBI|アイドル;YOASOBI|夜に駆ける;米津玄師|Lemon;Ado|うっせぇわ""".split(";")
def go(row):
    who, name = row.split("|"); seen = {}
    for q in ({"track_name": name, "artist_name": who}, {"q": f"{who} {name}"}):
        try:
            for x in lyrics.get_json(lyrics.API + "search?" + urllib.parse.urlencode(q)): seen[x["id"]] = x
        except Exception as e: print("오류", row, type(e).__name__)
        time.sleep(.3)
    out = []
    for x in seen.values():
        L = lyrics.parse(x.get("syncedLyrics") or "")
        if L: out.append([x["id"], x.get("trackName"), x.get("artistName"), x.get("duration"), [[a, hashlib.md5(titles.key(w).encode()).hexdigest()[:6] if w else "", w.count(" / ")] for a, w in L]])
    return row, out
with ThreadPoolExecutor(3) as ex: got = list(ex.map(go, S))
t = base64.b64encode(zlib.compress(json.dumps(got, ensure_ascii=False).encode(), 9)).decode()
print("자료길이", len(t)); [print("Z:" + t[i:i + 6000]) for i in range(0, len(t), 6000)]
from karly_app.net import *  # noqa
for u in ("https://itunes.apple.com/search?" + urllib.parse.urlencode({"term": "10CM 사랑은 은하수 다방에서", "country": "KR", "entity": "song", "limit": 5}),):
    r = lyrics.get_json(u); ids = [str(x["trackId"]) for x in r["results"]]
    for x in r["results"]: print("KR", x["trackId"], x["trackName"], "|", x["artistName"], x["trackTimeMillis"])
    for x in lyrics.get_json("https://itunes.apple.com/lookup?id=" + ",".join(ids) + "&country=US")["results"]: print("US", x["trackId"], x["trackName"], "|", x["artistName"], x["trackTimeMillis"])
    for x in lyrics.get_json("https://itunes.apple.com/lookup?id=" + ",".join(ids) + "&country=KR&lang=en_us")["results"]: print("KR-en", x["trackId"], x["trackName"], "|", x["artistName"])
