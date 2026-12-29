"""유튜브 영상 보기: 혼자, 같이(가짜 칼리), 다음 영상 목록, 못 보는 영상, 창이 내려갔을 때, 영상 칸의 주소와 막는 것. (유튜브와 인터넷 필요 없음)"""
import asyncio, os, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import aiohttp
from karly_app import video as vd
from karly_app.core import Core
from karly_app.media import Track
from karly_app.server import UIServer
A, B, C, D, E = ("aaaaaaaaaa1", "bbbbbbbbb-_", "ccccccccccc", "ddddddddddd", "eeeeeeeeeee")
V = lambda i, ms=200000, **k: {"id": i, "title": f"영상 {i[0]}", "artist": "올린이", "ms": ms, **k}
vd.BEGIN_S, vd.NEXT_S = .6, .5


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
async def until(f, s=4):
    end = time.monotonic() + s
    while not f() and time.monotonic() < end: await asyncio.sleep(.01)
    return f()
near = lambda a, b, by=150: abs(a - b) <= by


async def make(me="1", feats=("party", "party_video", "rooms", "party_ask")):
    c = Core(asyncio.get_running_loop()); sent = c.sent = []; c.toasts = []; c.plays_ = []
    async def send(m): sent.append(m); return True
    c.gate.send = send; c.me = {"user_id": me, "name": f"사람{me}"}; c.features = list(feats); c.party._online = True; c.settings.values["lyrics"] = False
    async def hear(m): m["kind"] == "toast" and c.toasts.append(m["data"]["text"])
    c.subscribers.add(hear); c.access.__class__.open = property(lambda s: True); c.access.__class__.shut = property(lambda s: False)
    async def fetch(url): return ""
    c.images.fetch = fetch; vd.look = lambda i: {"id": i, "title": f"영상 {i[0]}", "artist": "", "ms": 100000, "embed": i != D, "live": i == E}
    now = time.monotonic() * 1000; c.party.clock.take(now, now + 5000000.0)
    return c
last = lambda c, t: next((m for m in reversed(c.sent) if m["type"] == t), None)
async def said(c, what, ms=0, **k):
    r = await c.video.said(c.video.load, what, ms, **{"jump": c.video.jump, **k}); await asyncio.sleep(.02); return r


async def alone():
    c = await make(); v = c.video; song = Track(title="곡", kind="file", src="/x", duration_ms=9000); c.queue = [song]; c.index = 0; c.player.park(song, 3000)
    check("이상한 것은 안 틂", not (await v.open({"id": "../x"}))["ok"] and not (await v.open({"url": "https://soundcloud.com/a/b"}))["ok"] and not (await v.open(5))["ok"] and not v.on)
    check("링크로도 켬", (await v.open({"url": f"https://youtu.be/{A}", "title": "영상 a", "duration_ms": 200000}))["ok"] and v.on and v.video["id"] == A)
    s = c.snapshot(); check("화면이 받는 것", s["video"]["id"] == A and s["video"]["song"]["title"] == "영상 a" and not s["video"]["ok"] and s["video"]["can"] and not s["video"]["together"], s["video"]); check("재생바가 같은 모양", s["player"]["playing"] and s["player"]["position_ms"] == 0)
    check("묻기 전에는 커버도 안 받음", v.track.cover == ""); await said(c, "at", 100); check("나오기 시작하면 시간표가 감", v.playing and v.begun and near(v.pos(), 100)); check("칼리에는 아무것도 안 감", not c.sent, c.sent)
    await said(c, "at", 5000); check("혼자면 플레이어를 따라감", near(v.pos(), 5000)); await v.said(v.load, "at", 90000, jump=v.jump - 1); check("옛 소식은 안 믿음", near(v.pos(), 5000)); await v.said(v.load - 1, "ended"); check("앞 영상의 소식도", v.playing)
    await c.seek(60000); check("재생바로 옮김", near(v.pos(), 60000)); await c.toggle(); check("멈춤", not v.playing and near(v.pos(), 60000) and c._player_state()["paused"]); await asyncio.sleep(.1); check("멈춘 자리 그대로", near(v.pos(), 60000)); await c.toggle(); check("다시", v.playing)
    await said(c, "pause", 61000); check("유튜브 단추로 멈춤", not v.playing and near(v.pos(), 61000, 5)); await said(c, "play", 61000); check("유튜브 단추로 재생", v.playing); await said(c, "seek", 120000); check("유튜브 막대로 옮김", near(v.pos(), 120000)); await c.prev(); check("이전은 처음으로", near(v.pos(), 0))
    c.set_volume(.3); check("음량", c._player_state()["volume"] == .3); await c.next(); check("다음이 없으면 말해 줌", await until(lambda: "다음에 볼 영상이 없어요." in c.toasts) and v.video["id"] == A)
    # 창이 내려감
    v.show(False); check("창이 내려가면 멈춤", not v.playing); await c.toggle(); check("안 보이는 채로는 안 틂", not v.playing); v.show(True); check("다시 보이면 이어짐", v.playing); await c.toggle(); v.show(False); v.show(True); check("멈춰 둔 것은 그대로", not v.playing); await c.toggle()
    # 다음 영상
    r = await v.add(V(B)); check("넣기: 제목과 길이는 유튜브 것", r["ok"] and v.items[0]["ms"] == 100000); check("같은 것은 한 번만", (await v.add(V(B)))["message"] == "벌써 들어 있어요."); r = await v.add(V(D)); check("퍼가기를 막은 영상은 넣기 전에 말함", not r["ok"] and r["blocked"]); check("생방송은 목록에 못 넣음", "생방송" in (await v.add(V(E)))["message"])
    vd.look = lambda i: (_ for _ in ()).throw(RuntimeError("Video unavailable")); check("지워진 영상", not (await v.add(V(C)))["ok"]); vd.look = lambda i: (_ for _ in ()).throw(OSError("timed out")); check("유튜브가 대답 안 하면 아는 것으로 넣음", (await v.add(V(C)))["ok"] and len(v.items) == 2)
    await v.move(v.items[1]["n"], 0); check("순서", [i["id"] for i in v.items] == [C, B]); await v.move(v.items[0]["n"], 9); check("순서 2", [i["id"] for i in v.items] == [B, C])
    await said(c, "ended", 200000); check("끝나면 5초 셈", v.over and v.at is not None and not v.playing and v.public()["in_ms"] > 0); await v.hold(); check("세던 것을 멈춤", v.at is None); await asyncio.sleep(.7); check("그대로 있음", v.video["id"] == A); await c.next(); check("다음으로", v.video["id"] == B and v.video["ms"] == 100000 and not v.begun and [i["id"] for i in v.items] == [C])
    await said(c, "at", 0); await said(c, "ended", 100000); check("저절로 이어짐", await until(lambda: v.video["id"] == C)); await said(c, "at", 0); await said(c, "ended", 1); check("목록이 비면 기다림", v.over and v.at is None); await c.toggle(); check("다시 누르면 처음부터", v.playing and near(v.pos(), 0)); await said(c, "ended", 1); await v.add(V(A)); check("기다리는 중에 넣으면 이어짐", v.at is not None and await until(lambda: v.video["id"] == A))
    # 못 보는 영상
    v.items = []; [v._put(V(i), "1", {}) for i in (B, C, D, E)]; await said(c, "error", code=150); check("막힌 영상: 말하고 5초 뒤 다음", v.at is not None and "막은" in v.note and v.spot == "blocked"); assert await until(lambda: v.video["id"] == B); await said(c, "error", code=101); assert await until(lambda: v.video["id"] == C)
    await said(c, "error", code=100); check("셋을 이어서 못 열면 멈춤", v.at is None and "세 개" in v.note); await asyncio.sleep(.7); check("혼자 넘어가지 않음", v.video["id"] == C); await c.next(); check("누르면 다음", v.video["id"] == D); await said(c, "at", 10); await said(c, "error", code=5); check("하나라도 나오면 다시 셈", v.at is not None)
    # 음악으로
    await v.close(); check("음악으로 돌아가면 듣던 자리에 멈춰 있음", not v.on and c.player.track is song and near(c.player.position_ms, 3000, 5) and c.snapshot()["player"]["playing"] is False and c.now_track is song and not v.items)
    await v.open(V(A)); await said(c, "at", 0); ran = []; c.player.play = lambda t, ms=0: ran.append(t); await c.play_index(0); check("곡을 틀면 영상은 끝", not v.on and ran == [song]); await v.open(V(A)); n = len(ran); await c._add([Track(title="새 곡", kind="file", src="/y")], False); check("넣어만 두면 영상은 그대로", v.on and len(ran) == n)
    c.together = {"guild_id": "1"}; await v.close(); check("서버에서 재생 중이면 먼저 끝내야 함", "서버 재생" in (await v.open(V(A)))["message"]); c.together = None; await v.open(V(A)); check("영상을 보는 중에는 통화방으로 못 보냄", "영상" in (await c.start_together("1"))["message"])
    c.close_up(); check("더 쓸 수 없게 되면 영상도 끝", not v.on); await c.shutdown()


def link(host, guests):
    """가짜 칼리: 만든 사람의 말을 손님에게, 손님의 부탁을 만든 사람에게. 규칙은 진짜 접속구 시험(다른 폴더)에서 봄."""
    face = lambda c: {"user_id": c.me["user_id"], "name": c.me["name"]}; people = {c.me["user_id"]: face(c) for c in (host, *guests)}
    def wrap(c, to):
        async def send(m):
            c.sent.append(m); k = m["type"]; m = dict(m)
            if k == "party_video" and m["video"]: m["video"] = {**m["video"], "who": people.get(str(m["video"].get("by")), {})}
            if k == "party_next": m["items"] = [{**i, "who": people.get(str(i.get("by")), {})} for i in m["items"]]
            if k in ("party_want", "party_react"): m["who"] = face(c)
            if k in ("party_video", "party_sync", "party_next", "party_song", "party_want", "party_react"):
                for o in to: o.party.on_msg(m)
            return True
        c.gate.send = send
    wrap(host, guests); [wrap(g, [host]) for g in guests]


async def together():
    h, g = await make("1"), await make("2"); link(h, [g]); v, w = h.video, g.video; song = Track(title="내 곡", kind="file", src="/x", duration_ms=9000); g.queue = [song]; g.index = 0
    await v.open(V(A)); await said(h, "at", 30000); h.party.role, h.party.id = "host", "p"; v.begin_party(); g.party._entered({"party_id": "p", "key": "k", "host": {"user_id": "1", "name": "사람1"}}); await v._tell_video()
    check("보던 자리 그대로 같이", w.on and w.video["id"] == A and w.playing and near(w.pos(), v.pos()) and w.public()["follow"] and not w.public()["hosting"], (w.pos(), v.pos())); check("손님의 음악은 쉼", not g.player.playing and g.now_track is w.track); check("누가 넣었는지", w.public()["who"]["name"] == "사람1")
    load = v.load; await said(g, "moving", 30000); check("손님 상태를 알림", last(g, "party_state")["state"] == "ready"); await said(g, "catching", 1000); check("따라오는 중", last(g, "party_state")["state"] == "catching"); check("영상은 다시 안 실음", v.load == load)
    await g.seek(90000); check("손님이 자리를 옮기면 모두", await until(lambda: near(v.pos(), 90000)) and await until(lambda: near(w.pos(), 90000))); await g.toggle(); check("손님이 멈추면 모두", await until(lambda: not v.playing and not w.playing)); await g.toggle(); check("다시 재생", await until(lambda: v.playing and w.playing)); await said(g, "pause", 1); check("손님의 유튜브 단추도", await until(lambda: not v.playing)); await h.toggle(); await until(lambda: w.playing)
    await v.set_free(False); await until(lambda: not w.free); await g.seek(1000); await asyncio.sleep(.1); check("나만 조작: 손님은 못 옮김", v.pos() > 80000 and not w.public()["can"]); await g.toggle(); check("나만 조작: 손님은 자기만 멈춤", v.playing and w.me_paused and await until(lambda: last(g, "party_state")["state"] == "paused")); await g.toggle(); check("다시 들어옴", not w.me_paused and w.playing); await said(g, "seek", 5); check("막대를 옮겨도 돌아옴", v.pos() > 80000)
    g.party.role = "guest"; await v.set_free(True); await until(lambda: w.free)
    r = await g.video.add(V(B)); check("손님이 넣음", r["ok"] and await until(lambda: [i["id"] for i in w.items] == [B]) and v.items[0]["who"]["name"] == "사람2" and w.public()["items"][0]["mine"]); await v.add(V(C)); await until(lambda: len(w.items) == 2); check("남이 넣은 것은 내 것이 아님", not w.public()["items"][1]["mine"] and v.public()["items"][0]["mine"])
    await w.drop(v.items[1]["n"]); await asyncio.sleep(.1); check("남의 것은 못 뺌", len(v.items) == 2); check("지금 영상은 만든 사람 것이라 손님이 못 넘김", not (await w.skip())["ok"]); await g.party._send("want", act="skip", gen=v.wire); await asyncio.sleep(.1); check("억지로 부탁해도", v.video["id"] == A)
    for i in ("f", "g", "h", "i"): await w.add(V(i * 11)); await until(lambda: any(x["id"][0] == i for x in v.items))
    check("한 사람이 다섯 개까지", "5개" in (await w.add(V("j" * 11)))["message"]); await g.party._send("want", act="add", gen=v.wire, video=V("j" * 11)); await asyncio.sleep(.05); check("억지로 넣어도", len(v.items) == 6)
    await h.next(); check("다음 영상: 손님은 시작을 기다림", await until(lambda: w.video["id"] == B) and not w.begun and w.wire == v.wire); check("내 영상은 내가 넘길 수 있음", w.public()["skip"]); check("10초(시험은 0.6초) 안에 안 나오면 모두 시작", not v.begun and await until(lambda: v.playing and w.playing) and near(v.pos(), w.pos())); old = v.wire
    await w.skip(); check("넣은 사람이 넘김", await until(lambda: v.video["id"] == C and w.video["id"] == C)); await g.party._send("want", act="skip", gen=old); await asyncio.sleep(.05); check("지난 영상에 대한 부탁은 안 들음", v.video["id"] == C); await said(h, "at", 0); check("만든 사람이 나오면 시작", await until(lambda: w.playing) and near(v.pos(), w.pos()))
    v.t0 -= 99.0; v._sent = None; check("길이만큼 지나면 끝(만든 사람 창이 내려가 있어도)", await until(lambda: v.over) and await until(lambda: w.over and w.at is not None)); await w.hold(); check("손님도 세는 것을 멈출 수 있음", await until(lambda: v.at is None and w.at is None)); await w.skip(); await until(lambda: v.video["id"] != C); await asyncio.sleep(.1)
    # 못 보는 사람
    await said(g, "error", code=150); check("손님만 못 봄: 넘기지 않고 그 사람에게만", v.video["id"] == w.video["id"] and v.at is None and "다음 영상부터" in w.note and last(g, "party_state")["state"] == "blocked"); await said(h, "error", code=150); check("만든 사람이 못 보면 다음으로", v.at is not None and await until(lambda: w.at is not None))
    # 반응
    got = []; 
    async def hear(m): m["kind"] == "react" and got.append(m["data"])
    h.subscribers.add(hear); await w.party.react(1, 3); check("반응", await until(lambda: got) and got[0] == {"e": 1, "n": 3, "name": "사람2", "id": "2"}, got); check("이상한 반응은 안 보냄", not (await w.party.react(9))["ok"] and not (await w.party.react("0"))["ok"]); [w.party.on_msg({"type": "party_react", "party_id": w.party.id, **x}) for x in ({"e": 99}, {}, {"e": 6})]
    # 끊겼다 돌아옴, 음악으로, 끝
    n = len(h.sent); h.party._back(); await asyncio.sleep(.05); check("돌아오면 시각과 목록을 다시", {"party_next", "party_sync"} <= {m["type"] for m in h.sent[n:]} and "party_video" not in {m["type"] for m in h.sent[n:]}); v._stale = True; h.party._back(); await asyncio.sleep(.05); check("못 알린 것이 있으면 영상부터", last(h, "party_video")["gen"] == v.wire)
    k = len(v.items); await v.close(); check("음악으로: 목록은 방이 끝날 때까지 남음", await until(lambda: not w.on) and g.party.guest and k and len(v.items) == k and "고르는 중" in g.party.note); await v.open(V(A)); await until(lambda: w.on); check("다시 영상으로", w.video["id"] == A and len(w.items) == k)
    g.party._on_song({"gen": g.party.gen + 5, "song": {"title": "곡", "url": ""}}); check("곡이 오면 음악으로", not w.on and g.party.song.title == "곡"); h.party._finish("empty"); check("같이 보기가 끝나도 만든 사람은 이어서 봄", v.on and v.video["id"] == A and not v.public()["together"] and all(i["by"] == "1" for i in v.items))
    g.party._on_song({"gen": 1}); w._got_video({"gen": 9e9, "video": V(A)}); g.party._finish("host_left"); check("손님은 듣던 곡으로", not w.on and not w.items and g.now_track is song); await h.shutdown(); await g.shutdown()
    # 옛 칼리
    o = await make("3", feats=("party",)); await o.video.open(V(A)); r = await o.party.start(["2"]); check("옛 칼리면 혼자 보기만", "새로 넣으면" in r["message"] and o.video.on); await o.shutdown()


async def pages():
    c = await make(); s = UIServer(c); await s.start(); u = f"http://localhost:{s.port}"
    async with aiohttp.ClientSession() as h:
        async with h.get(f"{u}/watch") as r: t = await r.text(); csp = r.headers["Content-Security-Policy"]; check("영상 칸이 열쇠 없이 열림", r.status == 200 and "watch.js" in t and s.key not in t); check("영상 칸의 규칙", "default-src 'none'" in csp and f"frame-ancestors http://127.0.0.1:{s.port}" in csp and "https://www.youtube.com" in csp and "unsafe-inline'; frame-anc" in csp and "connect-src" not in csp, csp); check("유튜브에 어디인지 알림", r.headers["Referrer-Policy"] == "strict-origin-when-cross-origin")
        async with h.get(f"http://127.0.0.1:{s.port}/watch") as r: check("앱과 같은 주소로는 안 열림", r.status == 404)
        keep = type(c.access).open; type(c.access).open = property(lambda s: False)
        async with h.get(f"{u}/watch") as r: check("잠긴 앱에서는 안 열림", r.status == 404)
        type(c.access).open = keep
        for p in ("/", "/events", "/background"):
            async with h.get(u + p) as r: check(f"열쇠가 없으면 {p}는 안 됨", r.status == 403)
        async with h.post(f"{u}/api/snapshot") as r: check("창구도", r.status == 403)
        async with h.get(f"{u}/watch", headers={"Host": f"evil.example:{s.port}"}) as r: check("다른 이름으로는 안 열림", r.status == 403)
        async with h.get(s.url) as r: csp = r.headers["Content-Security-Policy"]; check("앱 화면은 그 칸 하나만 넣을 수 있음", f"frame-src http://localhost:{s.port};" in csp and "youtube" not in csp and "script-src 'self';" in csp)
        k = {"X-Karly-Key": s.key}
        async def api(m, **a):
            async with h.post(f"http://127.0.0.1:{s.port}/api/{m}", json={"args": a}, headers=k) as r: return await r.json()
        check("창구로 켜고 끄기", (await api("video_open", video=V(A)))["ok"] and c.video.on and (await api("video_said", load=c.video.load, what="at", ms=10, jump=c.video.jump))["ok"] and c.video.playing and (await api("video_free", on=False))["ok"] and (await api("video_shown", on=False))["ok"] and not c.video.playing and (await api("video_close"))["ok"] and not c.video.on)
    await s.stop(); await c.shutdown()


async def main():
    await alone(); await together(); await pages(); print("영상 시험 통과")
asyncio.run(main())
