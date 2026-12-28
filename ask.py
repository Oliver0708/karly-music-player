import json,sys,time,urllib.parse,urllib.request
S=[("이무진","눈이 오잖아"),("이무진","신호등"),("버스커 버스커","첫사랑"),("버스커 버스커","벚꽃 엔딩"),("버스커 버스커","여수 밤바다"),("경서","나의 X에게"),("원필","행운을 빌어 줘"),("QWER","내 이름 맑음"),("아이유","밤편지"),("10CM","사랑은 은하수 다방에서"),("규현","광화문에서"),("버즈","My Love"),("잔나비","주저하는 연인들을 위해"),("넬","기억을 걷는 시간"),("임영웅","사랑은 늘 도망가")]
def ask(**q):
    u="https://itunes.apple.com/"+q.pop("_p","search")+"?"+urllib.parse.urlencode(q)
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=20) as r: return json.load(r).get("results",[])
        except Exception as e: err=e; time.sleep(15)
    return [{"artistName":repr(err)}]
for a,t in S:
    for name,q in (("US",dict(country="US")),("US ko",dict(country="US",lang="ko_kr")),("KR",dict(country="KR")),("JP",dict(country="JP")),("GB",dict(country="GB"))):
        r=ask(term=f"{a} {t}",media="music",entity="song",limit=5,**q); print(f"## {a} - {t} [{name}] {len(r)}")
        for x in r[:4]: print("   ",x.get("artistName"),"|",x.get("trackName"),"|",x.get("primaryGenreName"),"|",x.get("trackTimeMillis"),"|",x.get("artistId"))
        time.sleep(2.5)
    r=ask(term=a,entity="musicArtist",limit=3,country="US"); print("   가수:",[(x.get("artistName"),x.get("primaryGenreName")) for x in r]); time.sleep(2.5)
    sys.stdout.flush()
