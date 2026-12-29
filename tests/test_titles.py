"""제목에서 가수와 곡 이름 가려내기: 한국 가사 채널에서 흔한 모양의 제목들. --old 파일: 그 titles.py의 답을 옆에 같이 보임."""
import importlib.util, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from karly_app import titles

# (제목, 채널, 가수, 곡). 곡이 여럿이면 |로: 가장 앞의 짐작이 그 가운데 하나면 맞음
ROWS = """
이무진 - 잠깐 시간 될까 / Kpop / Lyrics / 가사;NN Music;이무진;잠깐 시간 될까
이무진 - 애상 [가사/Lyrics];옹키;이무진;애상
릴러말즈 (Leellamarz) - 거리에서 (Feat. ASH ISLAND) [거리에서] | Lyrics/가사;아띠;릴러말즈;거리에서
아이유(IU) - 밤편지 / 가사;가사창고;아이유;밤편지
[가사/Lyrics] 볼빨간사춘기 - 나의 사춘기에게;오늘의가사;볼빨간사춘기;나의 사춘기에게
멜로망스 - 선물 [가사해석];가사방;멜로망스;선물
10CM - 폰서트 | 가사 | Lyrics | K-POP;하루한곡;10CM;폰서트
잔나비 - 주저하는 연인들을 위해 ㅣ 가사;소리창고;잔나비;주저하는 연인들을 위해
폴킴 - 모든 날, 모든 순간 / 한글가사 / Lyric Video;가사장인;폴킴;모든 날, 모든 순간
악뮤 (AKMU) - 어떻게 이별까지 사랑하겠어, 널 사랑하는 거지 [가사];가사채널;악뮤;어떻게 이별까지 사랑하겠어, 널 사랑하는 거지
너드커넥션 - 좋은 밤 좋은 꿈 #가사 #lyrics #kpop;노래방;너드커넥션;좋은 밤 좋은 꿈
허각-물론 [가사];가사모음집;허각;물론
다비치-너에게 못했던 내 마지막 말은 (Lyrics);멜로디;다비치;너에게 못했던 내 마지막 말은
데이식스 - 한 페이지가 될 수 있게 · 가사 · 고음질;밤의노래;데이식스;한 페이지가 될 수 있게
DAY6 (데이식스) - 예뻤어 (You Were Beautiful) (Color Coded Lyrics Han/Rom/Eng/가사);JeffLyrics;DAY6;예뻤어
태연 (TAEYEON) - 사계 (Four Seasons) (Han|Rom|Eng) Color Coded Lyrics/한국어 가사;Lyric Heart;태연;사계
NewJeans (뉴진스) - Hype Boy [Color Coded Lyrics Han|Rom|Eng|가사];Jaeguchi;NewJeans;Hype Boy
aespa 에스파 'Supernova' Lyrics (에스파 Supernova 가사) (Color Coded Lyrics);SHADOWBYYOONGI;aespa 에스파;Supernova
QWER - 고민중독 / 가사 해석 / 4K;가사맛집;QWER;고민중독
[Playlist] 비 오는 날 듣는 노래 모음;플리장인;플리장인;비 오는 날 듣는 노래 모음
성시경 - 너의 모든 순간 (별에서 온 그대 OST) [가사];드라마OST;성시경;너의 모든 순간
거미 - You Are My Everything (태양의 후예 OST) / Lyrics;OST TV;거미;You Are My Everything
에일리 - 첫눈처럼 너에게 가겠다 (도깨비 OST Part 9) | 가사;드라마가사;에일리;첫눈처럼 너에게 가겠다
임영웅 - 사랑은 늘 도망가 / 신사와 아가씨 OST;트로트가사;임영웅;사랑은 늘 도망가 / 신사와 아가씨 OST|사랑은 늘 도망가
윤하 - 사건의 지평선 [1시간 반복 / 가사];한시간;윤하;사건의 지평선
비비 (BIBI) - 밤양갱 | 1시간 반복재생 | 가사;무한반복;비비;밤양갱
AKMU - Love Lee / 가사 / 영상;가사채널;AKMU;Love Lee
Ado - 新時代 / 가사 / 발음 / 해석;일본노래;Ado;新時代
요네즈 켄시 - Lemon [가사/발음/번역];일본노래번역;요네즈 켄시;Lemon
YOASOBI - 夜に駆ける 歌詞;歌詞動画;YOASOBI;夜に駆ける
[MV] IU(아이유) _ Through the Night(밤편지);1theK (원더케이);IU;Through the Night
BTS (방탄소년단) 'Dynamite' Official MV;HYBE LABELS;BTS;Dynamite
[MV] SISTAR(씨스타)_Touch my body(터치 마이 바디);STARSHIP;SISTAR;Touch my body
[MV] K.will(케이윌)_ Please don't...(이러지마 제발);1theK (원더케이);K.will;Please don't...
숀 (SHAUN) - Way Back Home 뮤직비디오 Music Video | TEO;Teo Video;숀;Way Back Home
[M/V] Lim Young Woong - Love Always Run Away :: Young Lady and Gentleman OST Part.2;모스트콘텐츠;Lim Young Woong;Love Always Run Away
[MV] 해를 품은 달 The Moon That Embraces The Sun OST Part.2 - 린 Lyn - 시간을 거슬러 Back In Time;RIAK OFFICIAL;린 Lyn;시간을 거슬러 Back In Time
my_song_file;누구;누구;my_song_file
로이킴 - 봄봄봄 MV;CJ ENM;로이킴;봄봄봄
Crush - 가끔 (Sometimes) 가사;노래가사;Crush;가끔
헤이즈 (Heize) - 비도 오고 그래서 (You, Clouds, Rain) (Feat. 신용재) / 가사;가사집;헤이즈;비도 오고 그래서
장범준 - 흔들리는 꽃들 속에서 네 샴푸향이 느껴진거야 [멜로가 체질 OST] - 가사;가사집;장범준;흔들리는 꽃들 속에서 네 샴푸향이 느껴진거야
박재범 - GANADARA (Feat. 아이유) | Lyrics | KOR/ENG;가사집;박재범;GANADARA
가사 | 적재 - 별 보러 가자;가사집;적재;별 보러 가자
Lauv - Paris in the Rain (가사/해석/lyrics);팝송가사;Lauv;Paris in the Rain
The Kid LAROI, Justin Bieber - Stay (Lyrics);7clouds;The Kid LAROI, Justin Bieber;Stay
Coldplay - Yellow, 한글 가사;팝송;Coldplay;Yellow
Fly Me to the Moon / In Other Words;Frank Sinatra - Topic;Frank Sinatra;Fly Me to the Moon / In Other Words
Tyler, The Creator - EARFQUAKE;Tyler, The Creator;Tyler, The Creator;EARFQUAKE
Lyrics;어떤 가수 - Topic;어떤 가수;Lyrics
Official;Joe Jackson - Topic;Joe Jackson;Official
CIX - K-Pop;CIX;CIX;K-Pop
Stray Kids - Playlist (Audio);Stray Kids;Stray Kids;Playlist
프로미스나인 - #menow;fromis_9;프로미스나인;#menow
aespa - Song #1 [가사];가사집;aespa;Song #1
가사;빈지노 - Topic;빈지노;가사
빈지노 - Aqua Man / Dali, Van, Picasso;BEENZINO;빈지노;Aqua Man / Dali, Van, Picasso
AC/DC - Back In Black (Official 4K Video);acdcVEVO;AC/DC;Back In Black
R.E.M. - Losing My Religion (Official HD Video);remhq;R.E.M.;Losing My Religion
Queen - Don't Stop Me Now (Official Video);Queen Official;Queen;Don't Stop Me Now
YOASOBI「アイドル」 Official Music Video;Ayase / YOASOBI;YOASOBI;アイドル
밤편지;IU - Topic;IU;밤편지
Music;Madonna - Topic;Madonna;Music
Video Games;Lana Del Rey - Topic;Lana Del Rey;Video Games
한페이지가 될 수 있게 (Time of Our Life);DAY6 - Topic;DAY6;한페이지가 될 수 있게
이무진 (LEE MU JIN) - 신호등 (Traffic light) | [가사/LYRICS] | 고음질;뮤직박스;이무진;신호등
스탠딩 에그 - 오래된 노래 가사;가사집;스탠딩 에그;오래된 노래
버스커 버스커 - 벚꽃 엔딩, 가사, 고음질;봄노래;버스커 버스커;벚꽃 엔딩
권진아 - 운이 좋았지 [가사/lyrics/kpop];가사집;권진아;운이 좋았지
노을 - 늦은 밤 너의 집 앞 골목길에서 / 노래방 / 가사;가사집;노을;늦은 밤 너의 집 앞 골목길에서|늦은 밤 너의 집 앞 골목길에서 / 노래방
""".strip().splitlines()

old = None
if "--old" in sys.argv:
    spec = importlib.util.spec_from_file_location("old_titles", sys.argv[sys.argv.index("--old") + 1]); old = importlib.util.module_from_spec(spec); spec.loader.exec_module(old)


def right(mod, title, ch, who, name) -> tuple[bool, tuple]:
    got = (mod.guesses(title, ch) or [("", "")])[0]
    k = mod.key
    return k(got[0]) == k(who) and any(k(mod.outside(got[1]) or got[1]) == k(n) for n in name.split("|")), got


bad = before = broke = 0
for row in ROWS:
    title, ch, who, name = row.split(";")
    ok, got = right(titles, title, ch, who, name)
    bad += not ok
    if old:
        was, had = right(old, title, ch, who, name); before += was; broke += was and not ok
        if had != got or not ok: print("맞음" if ok else "틀림", "| 전에", "맞음" if was else "틀림", "|", title, "\n      전:", had, "\n      새:", got)
    elif not ok: print("틀림", title, got)
if old: print(f"{len(ROWS)}개 가운데 전에 맞은 것 {before}, 지금 {len(ROWS) - bad}, 되던 것이 안 됨 {broke}")
assert not bad; assert not broke
# 두 번 해도 같고, 이상한 글에도 멈추지 않음
for row in ROWS: t = titles.clean(row.split(";")[0]); assert titles.clean(t) == t, (t, titles.clean(t))
for t in ("", " ", "/", "///|||", "#", "# # #", "[]", "(가사)", "가사 / Lyrics / Kpop", "a" * 5000, "/ " * 3000, "( " * 3000, "가사 | " * 1500, "\u0000", "♡"): titles.guesses(t, "x"); titles.clean(t)
print(f"제목 시험 {len(ROWS)}개 통과")
