import json,sys,time,urllib.parse,urllib.request
def ask(p="search",**q):
    u="https://itunes.apple.com/"+p+"?"+urllib.parse.urlencode(q)
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"}),timeout=20) as r: return json.load(r).get("results",[])
        except Exception as e: err=e; time.sleep(12)
    return [{"artistName":repr(err)}]
def art(a,g=""):
    r=ask(term=a,entity="musicArtist",limit=4,country="US",**({"attribute":"artistTerm"} if g else {})); print(f"가수 {a} {g}:",[(x.get("artistName"),x.get("primaryGenreName"),x.get("artistId")) for x in r]); time.sleep(2); return r
print("## 가수가 아닌 이름")
for a in ("침착맨","과나","때껄룩","피식대학","장삐쭈","워크맨","딩고 뮤직","빅헤드","김철수밴드아닌데","호롱불 가사채널","Chronos","나의 X에게","첫사랑","벚꽃 엔딩","내 이름 맑음","게임을 즐기려고"): art(a)
print("## 가수")
A=[("버즈","My Love"),("이무진","눈이 오잖아"),("원필","행운을 빌어 줘"),("데이식스","한 페이지가 될 수 있게"),("너드커넥션","그대만 있다면"),("숀","Way Back Home"),("엠씨더맥스","어디에도"),("윤하","사건의 지평선"),("박효신","야생화"),("폴킴","모든 날, 모든 순간"),("장범준","흔들리는 꽃들 속에서 네 샴푸향이 느껴진거야"),("요네즈 켄시","Lemon"),("YOASOBI","아이돌"),("에스파","Whiplash"),("비","깡"),("다비치","안녕이라고 말하지마")]
for a,t in A:
    r=art(a); 
    if not r: continue
    s=ask("lookup",id=r[0].get("artistId"),entity="song",limit=50,country="US"); s=[x for x in s if x.get("wrapperType")=="track"]; from collections import Counter
    print("   노래",len(s),Counter(x.get("primaryGenreName") for x in s).most_common(4),[(x["trackName"],x.get("trackTimeMillis")) for x in s[:4]]); time.sleep(2)
    s=ask(term=f"{a} {t}",media="music",entity="song",limit=10,country="US"); print("   같이 찾기",[(x.get("artistId")==r[0].get("artistId"),x.get("trackName"),x.get("primaryGenreName")) for x in s[:4]]); time.sleep(2); sys.stdout.flush()
