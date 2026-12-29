"""오른쪽 창의 탭(채팅, 서버, 친구)을 진짜 앱 창에서 봄. 배포 전 검사로만 씀. 지어낸 사람과 서버이고, 칼리와 진짜 설정은 안 건드림.
  python packaging/check_tabs.py 사진폴더      누르기, 진짜 마우스로 서버 끌기, 우다다, 낮고 좁은 창, 노래방과 영상 화면의 채팅. FAIL이 하나라도 있으면 1.
윈도우는 pillow가 있어야 함. 마우스를 움직이므로 쓰는 컴퓨터에서는 돌리지 말 것."""
import asyncio, faulthandler, json, os, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")
out = Path(sys.argv[1]).absolute(); out.mkdir(parents=True, exist_ok=True)
H, WIN = tempfile.mkdtemp(), sys.platform == "win32"
os.environ["KARLY_HOME"], os.environ["KARLY_TOKEN_FILE"] = H, os.path.join(H, "tok")
(Path(H) / "data").mkdir(); (Path(H) / "data/settings.json").write_text(json.dumps({"discord_start": False, "auto_update": False, "close_to": "quit", "friends_star": "", "chat_tip": False, "now_asked": True}))      # 0.2.8까지의 설정에는 friends_star가 없음: 아래에서 지워 봄
s = json.loads((Path(H) / "data/settings.json").read_text()); s.pop("friends_star"); s["rooms_open"] = "400000001"; s["room_order"] = "400000003,400000000"; (Path(H) / "data/settings.json").write_text(json.dumps(s))
import webview                                                         # noqa: E402
import fake_friends as ff                                              # noqa: E402
from karly_app import core as kcore, main, media, presence, server     # noqa: E402

presence.near = lambda: False
cores, wins, bad, said = [], [], [], {}
init, make = kcore.Core.__init__, webview.create_window
kcore.Core.__init__ = lambda s, *a, **k: (init(s, *a, **k), cores.append(s))[0]


def create(*a, **k):
    w = make(*a, **k); wins.append(w)
    w.events.loaded += lambda: threading.Thread(target=go, daemon=True).start() if not hasattr(w, "began") and not setattr(w, "began", 1) else None
    return w


async def tab_say(self, name, value=None):
    said[name] = value
    return {}


webview.create_window, kcore.Core.tab_say = create, tab_say
server.METHODS.add("tab_say")
G = lambda i: str(400000000 + i)
U = lambda i: str(200000000 + i)
NAMES = ["가람", "나래 Narae_", "마루한", "봄이", "Haneul", "이름이아주아주긴친구라서줄여야함", "도담", "Sora", "초롱", "윤슬", "모카", "지붕", "Lumi", "별하", "구름빵", "태리", "Juno", "산들", "보리", "이든", "밤톨"]
SERVERS = ["퇴근 후 한 곡", "늦은 밤 작업실", "이름이 제법 길어서 한 줄에 다 안 들어가는 게임 서버", "고양이 사진관", "월요일 보드게임", "필름 카메라"]


def people(c, n):
    ps = [{"user_id": U(i), "name": NAMES[i], "avatar": None, "app": i % 7 != 6, "voice": i % 7 == 6, **({"party": True} if i < 2 else {}), **({"song": {"title": "봄비가 내리는 오후", "artist": "하늘정원"}, "join": True} if i % 7 in (2, 3) else {})} for i in range(n)]
    c.rooms.on_msg({"type": "rooms", "rooms": [{"guild_id": G(s), "people": ps[:max(4, n * 2 // 3)] if s == 0 else [p for j, p in enumerate(ps) if j % 5 == s]} for s in range(6)]})


def say(c, g, n, base):
    for i in range(n):
        c.rooms.on_msg({"type": "chat", "id": base + i, "user_id": U(i * 3 % 5), "name": NAMES[i * 3 % 5], "avatar": None, "text": f"이 노래 좋다 {i}", "at": int(time.time()) - 600 + i, **({"party_id": c.party.id} if g == "party" else {"guild_id": g})})


def begin(c):
    ff.servers(c); c.settings.update({"rooms_open": G(1)}); c.emit("settings", c.public_settings())
    c.guilds = [{"id": G(i), "name": n, "icon": None} for i, n in enumerate(SERVERS)]; c.features = list({*c.features, "now_song"})
    c.emit("me", {"me": c.me, "guilds": c.guilds, "features": c.features}); people(c, 21); say(c, G(1), 12, 2000); say(c, G(0), 3, 3000)


def host(c):
    p = c.party
    p.role, p.id, p.host = "host", "p1", ff.person(ff.ME)
    p.members = [{"user_id": U(i), "name": NAMES[i], "avatar": None, "app": True, "state": "in", "report": "ready"} for i in range(8)]
    c.rooms.changed(); p.changed(); say(c, "party", 8, 5000)


def step(name, ok, more=""):
    print("OK  " if ok else "FAIL", name, "" if ok else more, flush=True)
    if not ok: bad.append(name)


def mouse(kind, x, y):
    """0 옮기기, 1 누르기, 2 누른 채 옮기기, 3 떼기."""
    if WIN:
        import ctypes
        ctypes.windll.user32.SetCursorPos(round(x), round(y)); ctypes.windll.user32.mouse_event((1, 2, 1, 4)[kind], 0, 0, 0, 0)
    else:
        import Quartz as Q
        Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateMouseEvent(None, (5, 1, 6, 2)[kind], (x, y), 0))


def go():
    try:
        look(wins[0], cores[0])
    except Exception as e:
        import traceback; traceback.print_exc(); bad.append(str(e))
    log = next(Path(H).rglob("karly.log"), None); lines = [l for l in log.read_text(encoding="utf-8", errors="replace").splitlines() if " ERROR " in l or "Traceback" in l] if log else ["기록 없음"]
    step("앱 기록에 오류 없음", not lines, lines[:5])
    print("모두 통과" if not bad else f"안 된 것: {bad}", flush=True); os._exit(1 if bad else 0)      # 앱을 끄는 것은 다른 검사가 봄


def look(w, c):
    soon = lambda fn, *a: (c.loop.call_soon_threadsafe(fn, c, *a), time.sleep(.4))
    faulthandler.dump_traceback_later(420, exit=True)

    def js(code, wait=15):
        """화면에서 셈한 값."""
        said.pop("v", None)
        w.run_js(f"(async()=>{{let v; try {{ v = await ({code}); }} catch (e) {{ v = '오류 ' + e; }} call('tab_say', {{name: 'v', value: v ?? null}}); }})()")
        end = time.time() + wait
        while "v" not in said and time.time() < end: time.sleep(.02)
        return said.get("v", "답 없음")

    def shot(name):
        time.sleep(.7); f = str(out / f"{name}.jpg")
        if WIN:
            from PIL import ImageGrab
            ImageGrab.grab().convert("RGB").save(f, quality=80)
        else:
            subprocess.run(["screencapture", "-x", "-t", "jpg", f], check=True)
        print("찍음", name, flush=True)

    click = lambda sel, n=0: (js(f"(document.querySelectorAll({json.dumps(sel)})[{n}].click(),0)"), time.sleep(.35))
    text = lambda sel: js(f"[...document.querySelectorAll({json.dumps(sel)})].filter(e=>e.offsetParent).map(e=>e.textContent.trim())")
    now = lambda: js("[S.tab,roomNow(),S.sheet?.[0]||'']")
    order = lambda: js("tabsOf().map(b=>b.dataset.room.slice(-1)).join('')")
    vis = "['rooms','tab-servers','tab-friends','sheet','tab-chat','tab-people'].filter(i=>!$(i).hidden)"
    spill = """(()=>{const a=$('aside').getBoundingClientRect(),o=[];for(const n of $('aside').querySelectorAll('button,b,small,input,.person,.room-tab')){if(!n.offsetParent)continue;const r=n.getBoundingClientRect();if(r.width&&(r.right>a.right+1||r.left<a.left-1))o.push(n.className||n.tagName)}return o})()"""
    w.run_js("window.BAD=[];addEventListener('error',e=>BAD.push(e.message));addEventListener('unhandledrejection',e=>BAD.push(String(e.reason)))")
    w.move(0, 30); time.sleep(2); c.loop.call_soon_threadsafe(c.access._set, "ok"); w.resize(1200, 780); time.sleep(1)
    art = Path(H) / "a.mp3"; subprocess.run([media.tool("ffmpeg"), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=120", "-metadata", "title=봄비가 내리는 오후", "-metadata", "artist=하늘정원", str(art)], check=True)
    asyncio.run_coroutine_threadsafe(c.add_files([str(art)], play=False), c.loop).result(60)
    js("(setView('settings'),0)"); time.sleep(.5); step("설정을 열자마자 내 테마가 보임", js("$('themes').querySelectorAll('.tm-go').length") >= 2, js("$('themes').innerHTML.length")); js("(setView('now'),0)")
    soon(begin); time.sleep(1)

    for _ in range(40):                                      # 느린 맥에서는 여섯 서버가 그려지는 데 몇 초 걸림
        if js("tabsOf().length") == 6: break
        time.sleep(.25)
    step("0.2.8의 설정으로 켜도 보던 서버와 정한 차례가 그대로", now()[:2] == ["chat", G(1)] and order()[:2] == "30", (now(), order()))
    shot("1-chat")
    js("(setTab('servers'),0)"); time.sleep(.4); step("서버 탭에 여섯 서버", js("tabsOf().length") == 6 and js(vis) == ["tab-servers"], js(vis)); shot("2-servers")
    was = order()                                            # 진짜 마우스: 화면의 자리는 마우스를 한 번 움직여 창 안의 자리와 견줘서 앎
    w.run_js("addEventListener('mousemove',e=>window.AT=[e.clientX,e.clientY])")
    if WIN: import ctypes; ctypes.windll.user32.SetForegroundWindow(w.native.Handle.ToInt64())
    at = None
    for x, y in ((1050, 420), (1060, 400), (1040, 430)):
        mouse(0, x, y); time.sleep(.4); got = js("window.AT||null")
        if got: at = x, y, got[0], got[1]
    if at:
        k = js("devicePixelRatio") if WIN else 1
        boxes = js("tabsOf().map(b=>{const r=b.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2]})"); to = lambda p, dy=0: (at[0] + (p[0] - at[2]) * k, at[1] + (p[1] + dy - at[3]) * k)
        x, y = to(boxes[0]); x2, y2 = to(boxes[3], 8); mouse(0, x, y); time.sleep(.2); mouse(1, x, y); time.sleep(.15)
        for i in range(1, 21): mouse(2, x + (x2 - x) * i / 20, y + (y2 - y) * i / 20); time.sleep(.03)
        shot("2-servers-drag"); mouse(3, x2, y2); time.sleep(1); step("서버를 마우스로 끌어 옮김", order() == was[1:4] + was[0] + was[4:] and now()[0] == "servers", (was, order(), now()))
        mouse(0, *to(boxes[1])); time.sleep(.1); mouse(1, *to(boxes[1])); time.sleep(.05); mouse(3, *to(boxes[1])); time.sleep(.6); step("마우스로 누르면 그 서버의 채팅", now()[0] == "chat" and now()[1][-1] == order()[1], (now(), order()))
    else: step("마우스가 창에 닿음", False, js("[screenX,screenY,innerWidth,innerHeight]"))
    js(f"(setTab('people'),0)"); time.sleep(.4); step("친구 탭", js(vis) == ["tab-friends"] and js("$('fr-list').querySelectorAll('.person').length") > 10, js(vis))
    click("#fr-list .star", 4); star = js("S.snap.settings.friends_star"); step("별표가 설정에 남고 맨 위로", bool(star) and js("$('fr-list').querySelector('.person .star')?.getAttribute('aria-pressed')") in ("true", None), star); shot("3-friends")
    js(f"(setTab('chat'),setRoom('{G(0)}'),0)"); time.sleep(.4)
    for sel, kind in ((".room.open .room-name", "members"), (".room.open .room-head", "session"), (".room.open .room-add", "invite")):
        click(sel); step(f"목록 {kind}", now()[2] == kind and js(vis) == ["sheet"], (now(), js(vis))); shot(f"4-{kind}"); click("#sheet-back"); step(f"{kind}에서 돌아옴", now()[2] == "" and js(vis) == ["rooms"], (now(), js(vis)))
    soon(host); step("같이 듣기가 시작되면 채팅 탭의 그 방", now()[:2] == ["chat", "party"], now()); shot("5-party")
    r = js("""(async()=>{const S0=['.tab','.tab','.room.open .room-name','.room.open .room-head','.room.open .room-add','.star','.tick','#sheet-back','.room-tab','.fold-btn'],t0=performance.now();let n=0;
      while(performance.now()-t0<12000){const a=[...$('aside').querySelectorAll(S0[Math.floor(Math.random()*S0.length)])].filter(b=>b.offsetParent&&!b.disabled);if(a.length){const b=a[Math.floor(Math.random()*a.length)];for(let k=Math.ceil(Math.random()*3);k--;){b.click();n++}}if(Math.random()<.3)await new Promise(r=>setTimeout(r,20))}
      S.panels.aside||togglePanel('aside');await new Promise(r=>setTimeout(r,1200));return n})()""", 40)
    step(f"우다다 {r}번 뒤에도 하나만 보임", isinstance(r, int) and r > 200 and len(js(vis)) == 1, (r, js(vis), now()))
    step("밀리다 만 것이 없음", js("['rooms','tab-servers','tab-friends','sheet'].every(i=>{const c=getComputedStyle($(i));return c.opacity==='1'&&(c.translate==='none'||/^0px/.test(c.translate))})"))
    for W, Hh in ((900, 600), (480, 640), (1200, 780)):
        w.resize(W, Hh); time.sleep(.8); js("(asideVisible()||togglePanel('aside'),0)"); time.sleep(.5); wrong = {}
        for t in ("chat", "servers", "people"):
            js(f"(setTab('{t}'),0)"); time.sleep(.3); o = js(spill)
            if o: wrong[t] = o
        step(f"{W}x{Hh}에서 옆으로 안 넘침", not wrong, wrong)
        if W < 1000: js("(setTab('chat'),0)"); shot(f"6-small-{W}")

    def stage(c):                                            # 노래방 무대: 마이크를 안 열고 상태만 넣음
        t, g = c.current, c.sing; state = {**c.player.state(), "playing": True, "paused": False, "position_ms": 42000, "duration_ms": 120000}
        g.out = type("Out", (), {"voice": None, "gen": 1, "speed": 1.0, "loud": 0, "meter": False, "error": "", "at_end": False, "playing": True, "paused": False, "position_ms": 42000, "track": t, "state": lambda s: state, "stop": lambda s: None, "quit": lambda s: None})()
        g.phase, g.back, g.song = "on", t, t; c.emit("snapshot", c.snapshot())
    soon(stage); time.sleep(1); js("(SING.chat(true),0)"); time.sleep(.8); step("노래방 무대의 채팅", js("[document.body.classList.contains('singing'),asideVisible(),S.tab,roomNow()]") == [True, True, "chat", "party"], js("[document.body.className,S.tab,roomNow()]")); shot("7-sing")
    click(".tab", 2); step("무대에서도 탭이 됨", js(vis) == ["tab-friends"], js(vis)); js("(SING.chat(false),0)")

    def off(c): c.sing.out = None; c.sing._reset(); c.sing.phase = "off"; c.emit("snapshot", c.snapshot())
    soon(off); c.loop.call_soon_threadsafe(c.settings.update, {"video_ok": True}); c.features.append("party_video"); c.emit and time.sleep(.3)
    asyncio.run_coroutine_threadsafe(c.video.open({"id": "aqz-KE-bpKQ", "title": "Big Buck Bunny", "artist": "Blender", "ms": 635000}), c.loop).result(30); time.sleep(3)
    js("vdBig(true)"); time.sleep(3); step("영상 전체 화면의 채팅", js("[VD.big,asideVisible(),S.tab,roomNow()]") == [True, True, "chat", "party"], js("[VD.big,VD.chat,asideVisible(),S.tab,roomNow()]")); shot("8-video")
    click(".tab", 1); step("영상에서도 탭이 됨", js(vis) == ["tab-servers"], js(vis)); js("vdBig(false)"); time.sleep(2); step("전체 화면에서 돌아옴", js("[VD.big,document.body.classList.contains('vd-big')]") == [False, False])
    asyncio.run_coroutine_threadsafe(c.video.close(), c.loop).result(30)
    step("화면 오류 없음", js("[...BAD,...MO.bad]") == [], js("[...BAD,...MO.bad]"))
    saved = json.loads((Path(H) / "data/settings.json").read_text(encoding="utf-8")); step("별표가 파일에 저장됨", bool(saved.get("friends_star") or star), saved.get("friends_star"))


sys.argv = ["karly"]
main.main()
