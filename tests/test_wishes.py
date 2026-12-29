"""채팅의 곡 카드와 친구 방의 신청곡: 어떤 링크가 곡인지, 묻는 곳이 두 곳뿐인지, 끄면 안 묻는지, 신청과 대답의 규칙. 가짜 접속구, 인터넷 필요 없음.   python tests/test_wishes.py"""
import asyncio, json, os, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=None, check_output_settings=lambda **k: None)
from karly_app import cards, native, speaker, wishes; speaker.system = None
from karly_app.core import Core
from karly_app.media import Track
def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
Y = lambda i: f"https://www.youtube.com/watch?v=v{i:010d}"
# ---- 어떤 링크가 곡인지
same = {Y(1): Y(1), Y(1) + "&list=RDv0000000001&start_radio=1&pp=abc": Y(1), "https://youtu.be/v0000000001?si=xyz&t=30": Y(1), "https://music.youtube.com/watch?v=v0000000001&feature=share": Y(1), "https://www.youtube.com/shorts/v0000000001": Y(1), "https://m.soundcloud.com/some-one/a_song?si=1#t=0:10": "https://soundcloud.com/some-one/a_song"}
check("한 곡의 링크를 같은 주소로", {k: cards.song_url(k) for k in same} == same, {k: cards.song_url(k) for k in same})
no = ["https://www.youtube.com/playlist?list=PL123", "https://www.youtube.com/@someone", "https://soundcloud.com/some/sets/list", "https://soundcloud.com/some", "https://soundcloud.com/discover/x", "https://youtube.com.example.com/watch?v=v0000000001", "https://example.com/?u=https://youtu.be/v0000000001", "http://youtu.be/v0000000001", "", "아무 글"]
check("곡이 아닌 것은 전처럼 링크로", not any(cards.song_url(u) for u in no), [u for u in no if cards.song_url(u)])
check("글에서 찾기: 같은 곡은 한 번, 셋까지", [u for _, u in cards.find(f"이거 {Y(1)}, 또 {Y(1)}&list=a {Y(2)}) {Y(3)} {Y(4)}")] == [Y(1), Y(2), Y(3)])
S = lambda raw, t: [{"raw": raw, "title": t}]
check("카드로 보인 링크를 뺀 나머지", [cards.rest(f"이거 들어 봐 {Y(1)}", S(Y(1), "파도")), cards.rest(Y(1), S(Y(1), "파도")), cards.rest(f"파도 · 바다\n{Y(1)}", S(Y(1), "파도")), cards.rest(f"파도 · 바다\n진짜 좋아\n{Y(1)}", S(Y(1), "파도"))] == ["이거 들어 봐", "", "", "파도 · 바다\n진짜 좋아"])
# ---- 묻는 곳과 대답 읽기
urls, back = [], {}
def get_text(u, *a): urls.append(u); return json.dumps(back)
cards.get_text = get_text
back.update(title="물결", author_name="물결밴드 - Topic", thumbnail_url="https://evil.example/x.jpg"); check("유튜브: 이름만 받고 그림 주소는 안 씀", cards._ask(Y(1)) == {"title": "물결", "artist": "물결밴드", "thumb": ""})
back.update(title="물결 by 물결밴드", author_name="물결밴드", thumbnail_url="https://i1.sndcdn.com/a.jpg"); check("사운드클라우드", cards._ask("https://soundcloud.com/a/b") == {"title": "물결", "artist": "물결밴드", "thumb": "https://i1.sndcdn.com/a.jpg"})
check("묻는 곳은 정해 둔 두 곳뿐", [u.split("/oembed")[0] for u in urls] == ["https://www.youtube.com", "https://soundcloud.com"], urls); back.update(title=""); check("이름이 없으면 카드도 없음", cards._ask(Y(1)) is None)


async def main():
    n = []; c = cards.Cards(lambda u: 1000, lambda u: n.append(u) or time.sleep(.05) or {"title": "가", "artist": "나", "thumb": ""})
    got = await asyncio.gather(*(c.look(Y(1)) for _ in range(5))); check("여럿이 물어도 한 번만", len(n) == 1 and got[0] == {"title": "가", "artist": "나", "thumb": "", "url": Y(1), "duration_ms": 1000}, (n, got[0]))
    def bad(u): n.append(u); raise OSError
    n.clear(); c = cards.Cards(lambda u: 0, bad); r = [await c.look(Y(2)), await c.look(Y(2))]; check("못 물어본 곡은 1분 동안 다시 안 물음", r == [None, None] and len(n) == 1)

    core = Core(asyncio.get_running_loop()); sent, seen = [], []
    async def send(d): sent.append(d); return True
    core.gate.send = send; core.settings.update({"lyrics": False, "presence": False, "even": False, "chat_sound": "off"}); core.rooms.on = core.rooms.marks = True; core.me = {"user_id": "1", "name": "나"}; core.conn = {"state": "online"}
    emit = core.emit
    def heard(k, d): seen.append((k, json.loads(json.dumps(d)) if k in ("toast", "wish") else None)); return emit(k, d)
    core.emit = heard; asked = []; core.cards.ask = lambda u: asked.append(u) or {"title": f"진짜 {u[-1]}", "artist": "가수", "thumb": ""}
    async def fetch(*a): return ""
    core.images.fetch = fetch; played = []
    async def play(i): played.append(core.queue[i].title); core.order.index = i
    core.play_index = play; p, w, mid = core.party, core.wishes, [0]
    async def tick(k=6):
        for _ in range(k): await asyncio.sleep(.02)
    async def say(uid, text, reply=None):
        mid[0] += 1; core.rooms.on_msg({"type": "chat", "id": mid[0], "party_id": p.id, "user_id": uid, "name": f"사람{uid}", "text": text, "at": int(time.time()), **({"reply": {"id": reply, "user_id": "9", "name": "x", "text": ""}} if reply else {})}); await tick(); return core.rooms._find("party", mid[0])
    # 만든 사람
    wishes.GAP_S = .01; p.id, p.role = "p1", "host"; p.host = {"user_id": "1", "name": "나"}; core.queue = [Track(title="지금", kind="web", page_url=Y(90), duration_ms=1000), Track(title="그다음", kind="web", page_url=Y(91))]; core.order.index = 0; core.player.playing = True
    m = await say("2", f"신청곡: 가짜 이름 · 누군가 {Y(1)}"); check("신청: 카드의 이름은 글이 아니라 그 사이트의 것", m["songs"][0]["title"] == "진짜 1" and m["say"] == "" and w.public()[0]["song"]["title"] == "진짜 1" and w.public()[0]["name"] == "사람2", m); check("만든 사람에게 한 번 알림", [d["name"] for k, d in seen if k == "wish"] == ["사람2"])
    check("신청이 아닌 것", not any([(await say(*x)).get("wish") for x in (("2", f"신청곡이 뭐야 {Y(2)}"), ("2", "신청곡 받아요?"), ("1", f"신청곡 {Y(3)}"), ("2", f"이거 {Y(4)}"))])); check("링크만 쓴 신청도 됨", (await say("3", f"신청곡 {Y(5)}"))["wish"] == {"state": "wait"})
    r = await core.wish_answer([], True); await tick(); check("모두 넣기: 지금 곡 다음에 온 차례대로, 보통 대기열은 그 뒤", r["n"] == 2 and [t.title for t in core.queue] == ["지금", "진짜 1", "진짜 5", "그다음"] and not played, [t.title for t in core.queue]); out = [(d.get("reply_to"), d["text"]) for d in sent if d.get("text")]; check("대답은 정해 둔 글, 그 신청에 단 답장", out == [(1, wishes.ANSWERS["yes"]), (6, wishes.ANSWERS["yes"])], (out, sent[:2])); check("대답의 글은 바꾸면 안 됨(버전이 다른 앱끼리)", wishes.ANSWERS == {"yes": "신청곡을 다음 곡으로 넣었어요.", "no": "이 신청곡은 이번에는 못 틀어요."})
    m = await say("2", f"신청곡 {Y(6)}"); await core.wish_answer([m["id"]], True); check("나중에 받은 신청은 앞서 받은 신청 뒤", [t.title for t in core.queue] == ["지금", "진짜 1", "진짜 5", "진짜 6", "그다음"])
    m = await say("2", f"신청곡 {Y(7)}"); core.rooms.on_msg({"type": "chat_deleted", "id": m["id"], "party_id": "p1"}); check("지운 신청은 거둔 것", not w.open and not (await core.wish_answer([m["id"]], True))["ok"], w.open)
    core.player.playing = False; core._done = core._started; m = await say("2", f"신청곡 {Y(8)}"); await core.wish_answer([], True); check("다 듣고 조용하면 바로 틂", played == ["진짜 8"], played); played.clear(); core._started += 1; m = await say("2", f"신청곡 {Y(9)}"); await core.wish_answer([], True); check("잠깐 멈춘 것이면 안 틂", not played, played)
    # 미리보기를 껐을 때
    asked.clear(); core.settings.update({"link_previews": False}); m = await say("2", f"이거 {Y(11)}"); check("끄면 카드도 없고 아무 데도 안 물음", "songs" not in m and not asked, m); m = await say("2", f"신청곡: 적힌 이름 · 가수 {Y(12)}"); check("신청은 글에 적힌 이름으로, 커버 없이", m["songs"][0]["title"] == "적힌 이름" and m["songs"][0]["plain"] and not asked, m); await core.wish_answer([], False); core.settings.update({"link_previews": True})
    core.cards.ask = lambda u: None; tried = []
    async def preview(m, link): tried.append(link)
    core._preview = preview; m = await say("2", f"이거 {Y(13)}"); check("없는 곡이면 카드를 거두고 전처럼 링크로", "songs" not in m and "say" not in m and tried == [Y(13)], (m, tried)); core.cards.ask = lambda u: {"title": f"진짜 {u[-1]}", "artist": "가수", "thumb": ""}
    # 손님
    await tick(); sent.clear(); core.rooms.data.pop("party", None); w.clear(); p.role, p.host = "guest", {"user_id": "7", "name": "방장"}; p._online = True; check("새 접속구와 이어져 있을 때만", w.can and p.public()["wish"]); core.rooms.marks = False; check("답장을 모르는 옛 접속구에서는 단추가 없음", not w.can and not (await core.wish({"title": "가", "url": Y(1)}))["ok"]); core.rooms.marks = True
    r = await core.wish({"title": "가  나\n다", "artist": "라", "url": Y(21) + "&list=x"}); check("보내는 글", r["ok"] and sent[-1]["text"] == f"신청곡: 가 나 다 · 라 {Y(21)}", (r, sent)); check("잇달아 눌러도 한 번", not (await core.wish({"title": "가", "url": Y(21)}))["ok"] and len(sent) == 1); r = await core.wish({"title": "긴" * 200, "artist": "긴" * 200, "url": Y(22)}); check("긴 이름은 잘라도 링크는 온전함", len(sent[-1]["text"]) <= 500 and sent[-1]["text"].endswith(Y(22)))
    p.song = Track(title="지금", kind="web", page_url=Y(23)); r = await core.wish({"title": "가", "url": Y(23)}); check("지금 나오는 곡", r["message"] == "지금 나오는 곡이에요.", r); check("내 PC의 곡", "링크가 있는" in (await core.wish({"title": "가", "path": H + "/a.mp3"}))["message"])
    m = await say("1", f"신청곡: 가 {Y(24)}"); seen.clear(); await say("5", wishes.ANSWERS["yes"], m["id"]); check("다른 손님이 쓴 대답은 대답이 아님", m["wish"]["state"] == "wait"); k = len(core.rooms.data["party"]["messages"]); await say("7", wishes.ANSWERS["yes"], m["id"]); check("만든 사람의 대답: 카드가 바뀌고, 나에게 알리고, 글은 안 남음", m["wish"]["state"] == "yes" and [d["text"] for x, d in seen if x == "toast"] == ["방장님이 신청곡을 받았어요: 진짜 4"] and len(core.rooms.data["party"]["messages"]) == k, (m, seen))
    p.song = Track(title="x", kind="web", page_url=Y(24)); w.look(); a = m["wish"]["state"]; await say("7", wishes.ANSWERS["yes"], m["id"]); b = m["wish"]["state"]; p.song = Track(title="y", kind="web", page_url=Y(25)); w.look(); check("나오면 now, 늦은 대답은 되돌리지 않고, 지나가면 done", (a, b, m["wish"]["state"]) == ("now", "now", "done"), (a, b, m["wish"]))
    m = await say("1", f"신청곡 {Y(26)}"); seen.clear(); p._warm = {"n": Track(title="z", kind="web", page_url=Y(26))}; w.look(); w.look(); check("대답이 없어도 다음 곡이 되면 알아챔, 알림은 한 번", m["wish"]["state"] == "yes" and sum(x == "toast" for x, _ in seen) == 1, (m, seen))
    for i in (31, 32, 33, 34): m = await say("1", f"신청곡 {Y(i)}")
    check("한 사람은 세 곡까지 기다림", not m.get("wish")); check("네 번째는 까닭을 말함", "3곡" in (await core.wish({"title": "가", "url": Y(35)}))["message"])
    # 목록의 곡을 다음에, 곡마다 링크 복사, 붙여넣기
    p.role = ""; p.id = ""; core.queue = [Track(title="지금"), Track(title="뒤")]; core.order.index = 0; r = await core.lib_play([{"title": "새 곡", "url": Y(41)}], "next"); await tick(); check("다음에 재생", r["ok"] and [t.title for t in core.queue] == ["지금", "새 곡", "뒤"], [t.title for t in core.queue])
    r = core.share_link({"title": "새 곡", "artist": "가수", "url": Y(41)}); check("그 곡의 링크", r["ok"] and Y(41) in r["text"] and r["has_link"], r); r = core.share_link({"title": "내 녹음", "path": H + "/a.mp3"}); check("내 PC의 곡은 이름만, 폴더는 안 샘", r["ok"] and "내 녹음" in r["text"] and H not in r["text"] and not r["has_link"], r); check("이상한 것", not core.share_link({"x": 1})["ok"])
    if not native.WIN: r = core.paste_text(); check("붙여넣기: 글은 윈도우에서만 읽음(Mac은 창이 붙여넣음)", r["ok"] and r["text"] == "" and ("done" in r) == native.MAC, r)
    else:
        import subprocess; subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ([string][char]0xAC00 + 'b1')"], check=True, timeout=60); check("윈도우: 복사해 둔 글을 읽음", core.paste_text()["text"].strip() == "가b1", core.paste_text())
    await core.shutdown(); print("모두 통과"); sys.stdout.flush(); os._exit(0)
asyncio.run(main())
