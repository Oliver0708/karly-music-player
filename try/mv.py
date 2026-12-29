import sys,time; sys.path.insert(0,"."); sys.stdout.reconfigure(encoding="utf-8")
from concurrent.futures import ThreadPoolExecutor
from karly_app import mv, search, video
S=[("IU","Good Day",233),("아이유","밤편지",253),("아이유","좋은 날",233),("NewJeans","Ditto",185),("NewJeans","Hype Boy",179),("BTS","Dynamite",199),("BTS","봄날",274),("BLACKPINK","뚜두뚜두 (DDU-DU DDU-DU)",209),("10CM","폰서트",230),("잔나비","주저하는 연인들을 위해",265),("태연","I",206),("aespa","Supernova",179),("IVE","LOVE DIVE",177),("SEVENTEEN","손오공",200),("폴킴","모든 날, 모든 순간",242),("BIGBANG","뱅뱅뱅",220),("YOASOBI","夜に駆ける",258),("Official髭男dism","Pretender",326),("米津玄師","Lemon",255),("Ado","うっせぇわ",203),("The Weeknd","Blinding Lights",200),("Ed Sheeran","Shape of You",233),("Billie Eilish","bad guy",194),("Queen","Bohemian Rhapsody",354),("Coldplay","Viva La Vida",242),("Dua Lipa","Levitating",203),("Lauv","I Like Me Better",197),("이무진","신호등",231),("데이식스","한 페이지가 될 수 있게",204),("악동뮤지션","어떻게 이별까지 사랑하겠어, 널 사랑하는 거지",290),("(여자)아이들","TOMBOY",174),("LE SSERAFIM","ANTIFRAGILE",184),("김광석","서른 즈음에",275),("이문세","붉은 노을",240),("DAY6","예뻤어",276)]
def one(s):
    song={"title":s[1],"artist":s[0],"ms":s[2]*1000}; t=time.time()
    try: top,rows=mv.find(song)
    except Exception as e: return s,None,str(e)[:90],time.time()-t
    return s,top,rows,time.time()-t
with ThreadPoolExecutor(4) as p:
    for s,top,rows,took in p.map(one,S):
        if top is None: print("안 됨",s,rows); continue
        print("바로" if top>=mv.SURE else "물음" if top>=mv.MAYBE else "그대로",round(top,1),f"{took:.1f}초",s[:2],"|",[(r["kind"],r["title"][:48],r["artist"][:18],r["ms"]//1000) for r in rows[:2]],flush=True)
