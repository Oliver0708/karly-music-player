"""내가 쓴 채팅 고치기: 글, 카드, 미리보기, 답장 위의 글이 고친 글을 따라가는지, 신청곡, 늦게 온 소식, 옛 접속구. 가짜 접속구, 인터넷 필요 없음.   python tests/test_edit.py"""
import asyncio, os, random, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=None, check_output_settings=lambda **k: None)
from karly_app import speaker; speaker.system = None
from karly_app.core import Core
def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
Y = lambda i: f"https://www.youtube.com/watch?v=v{i:010d}"


async def main():
    core = Core(asyncio.get_running_loop()); r = core.rooms; sent, seen, rings = [], [], []
    async def send(d): sent.append(d); return True
    core.gate.send = send; core.settings.update({"lyrics": False, "presence": False, "chat_sound": "all"}); core.me = {"user_id": "1", "name": "나"}; core.conn = {"state": "online"}; core.guilds = [{"id": "7", "name": "서버"}]; core.chimer.ring = lambda: rings.append(1)
    async def nothing(*a, **k): return ""
    core.images.fetch = nothing; slow = [0.0]
    async def look(u): await asyncio.sleep(slow[0]); return {"title": f"곡 {u[-1]}", "artist": "가수", "thumb": "", "url": u, "duration_ms": 1000}
    core.cards.look = look
    async def peek(link): await asyncio.sleep(slow[0]); return {"title": link, "url": link}
    core.previewer.preview = peek; emit = core.emit
    core.emit = lambda k, d: (seen.append((k, d)), emit(k, d))[1]
    tick = lambda s=.03: asyncio.sleep(s); mid = [0]; mine = lambda i: r._find("7", i)
    async def say(text, uid="1", **d): mid[0] += 1; r.on_msg({"type": "chat", "id": mid[0], "guild_id": "7", "user_id": uid, "name": f"사람{uid}", "text": text, "at": int(time.time()), **d}); await tick(); return mine(mid[0])
    fix = lambda i, n, text, **d: r.on_msg({"type": "chat_edited", "id": i, "edits": n, "text": text, "guild_id": "7", **d})
    rows = lambda: [m["id"] for k, d in seen if k == "room_set" for m in d["messages"]]
    core.features = ["rooms", "chat_marks"]; r.online(); m = await say("하나"); check("옛 접속구에는 안 보냄", not r.public()["edits"] and not (await core.room_edit("7", m["id"], "둘"))["ok"] and not sent)
    core.features.append("chat_edit"); r.online(); check("새 접속구", r.public()["edits"])

    # ---- 보내기
    o = await say("남의 글", "2"); bad = [await core.room_edit("7", *a) for a in ((o["id"], "x"), (999, "x"), (m["id"], "  "), (m["id"], "가" * 501))]; check("남의 글, 없는 글, 빈 글, 긴 글은 안 보내고 까닭을 말함", all(not b["ok"] and b["message"] for b in bad) and not sent, bad)
    check("같은 글이면 보내지 않고 끝", await core.room_edit("7", m["id"], " 하나 ") == {"ok": True, "same": True} and not sent); a = await core.room_edit("7", m["id"], "둘"); check("보냄. 화면은 칼리의 대답이 와야 바뀜", a["ok"] and sent == [{"type": "chat_edit", "id": m["id"], "text": "둘", "guild_id": "7"}] and m["text"] == "하나", sent)

    # ---- 글, 답장
    q = await say("답", "2", reply={"id": m["id"], "user_id": "1", "name": "나", "text": "하나"}); seen.clear(); rings.clear(); fix(m["id"], 1, "둘 <:wow:1234567>"); check("글과 '수정됨', 답장 위의 글도", m["text"].startswith("둘") and m["edits"] == 1 and q["reply"]["text"] == "둘 :wow:" and rows() == [m["id"], q["id"]] and "1234567" in m["emoji_imgs"], (m, q))
    check("소리도 안 나고 새 글로 세지 않음", not rings and not any(k in ("room_msg", "toast") for k, _ in seen)); fix(m["id"], 1, "늦게 온 옛 글"); fix(m["id"], 0, "x"); fix(12345, 1, "모르는 글"); check("늦게 온 옛 소식과 모르는 글은 무시", m["text"].startswith("둘"))
    core.hidden.add(o["id"]); seen.clear(); fix(o["id"], 1, "가린 글을 고침"); check("신고해서 가린 글은 고쳐도 안 보임", o["id"] not in rows())

    # ---- 카드와 미리보기
    fix(m["id"], 2, f"이거 {Y(1)}"); await tick(); check("링크를 넣어 고치면 카드가 생김", m["songs"][0]["title"] == "곡 1" and m["say"] == "이거", m); fix(m["id"], 3, f"저거 {Y(2)}"); await tick(); check("링크를 바꾸면 카드도", m["songs"][0]["title"] == "곡 2" and len(m["songs"]) == 1)
    fix(m["id"], 4, "글만"); await tick(); check("링크를 빼면 카드가 없어짐", "songs" not in m and "say" not in m); fix(m["id"], 5, "https://example.com/a"); await tick(); check("보통 링크는 미리보기", m["preview"]["title"].endswith("/a")); fix(m["id"], 6, "글"); check("링크를 빼면 미리보기도", "preview" not in m)
    slow[0] = .06; fix(m["id"], 7, Y(3)); fix(m["id"], 8, f"{Y(4)} {Y(5)}"); await tick(.2); check("제목을 물어보는 사이에 또 고치면 마지막 글의 카드", [s["title"] for s in m["songs"]] == ["곡 4", "곡 5"], m.get("songs"))
    fix(m["id"], 9, "https://example.com/b"); fix(m["id"], 10, "끝"); await tick(.2); check("늦게 온 미리보기는 버림", "preview" not in m); fix(m["id"], 11, Y(6)); r.on_msg({"type": "chat_deleted", "id": m["id"], "guild_id": "7"}); await tick(.2); check("그 사이 지우면 지운 글 그대로", m["deleted"] and m["text"] == "" and "songs" not in m); fix(m["id"], 12, "살아나라"); check("지운 글은 고친 소식에도 안 살아남", m["text"] == ""); slow[0] = 0
    core.settings.update({"link_previews": False}); m = await say("가"); fix(m["id"], 1, Y(1)); await tick(); check("미리보기를 끄면 고친 글도 링크 그대로", "songs" not in m and m["text"] == Y(1)); core.settings.update({"link_previews": True})

    # ---- 신청곡
    p, w = core.party, core.wishes; p.id, p.role, p.host = "p1", "host", {"user_id": "1", "name": "나"}
    r.on_msg({"type": "chat", "id": 900, "party_id": "p1", "user_id": "2", "name": "사람2", "text": f"신청곡 {Y(1)}", "at": 1}); await tick(); x = r._find("party", 900); check("신청", len(w.open) == 1 and x["wish"]["state"] == "wait")
    r.on_msg({"type": "chat_edited", "id": 900, "edits": 1, "text": f"신청곡 {Y(2)}", "party_id": "p1"}); await tick(); check("신청 글을 고쳐 보내도(다른 앱) 다른 곡이 끼어들지 못함: 신청을 거둔 보통 글", not w.open and "wish" not in x and x["songs"][0]["title"] == "곡 2", x)
    r.on_msg({"type": "chat", "id": 901, "party_id": "p1", "user_id": "1", "name": "나", "text": "내 글", "at": 1}); r._find("party", 901)["wish"] = {"state": "wait"}; check("내가 넣은 신청곡은 못 고침", not (await core.room_edit("party", 901, "x"))["ok"]); r.on_msg({"type": "chat_edited", "id": 901, "edits": 1, "text": "x", "party_id": "p0"}); check("끝난 방의 소식은 무시", r._find("party", 901)["text"] == "내 글")

    # ---- 안 될 때와 끊겼다 붙었을 때
    m = await say("글"); seen.clear(); r.on_msg({"type": "chat_mark_no", "id": m["id"], "reason": "too_fast", "edit": True, "guild_id": "7"}); check("안 되면 고치던 칸을 풀고 까닭을 말함", [k for k, _ in seen] == ["edit_no", "toast"], seen); seen.clear(); r.on_msg({"type": "chat_mark_no", "id": m["id"], "reason": "same", "edit": True, "guild_id": "7"}); check("같은 글이면 조용히", [k for k, _ in seen] == ["edit_no"])
    r.on_msg({"type": "chat_mark_no", "id": m["id"], "reason": "too_old", "edit": True, "guild_id": "7"}); check("오래된 글이면 버튼을 없앰", m["old"]); a, b, c = await say("가"), await say("나"), await say("다", edits=2); check("늦게 들어온 앱도 '수정됨'을 앎", c["edits"] == 2)
    r.on_msg({"type": "chat_state", "guild_id": "7", "old": [], "gone": [], "marks": [], "edited": [{"id": a["id"], "edits": 2, "text": "가!"}, {"id": b["id"], "edits": 1, "text": None}, {"id": c["id"], "edits": 2, "text": "옛"}]}); check("끊긴 사이에 고친 글을 받음. 칼리도 잊은 글은 그렇다고", a["text"] == "가!" and b["text"] == "나" and b["lost"] and c["text"] == "다", (a, b, c)); fix(b["id"], 2, "나!"); check("다시 고치면 표시가 풀림", b["text"] == "나!" and "lost" not in b)

    # ---- 마구: 고치기, 지우기, 이모지, 답장이 뒤섞이고 차례도 바뀌어 와도 마지막 모습이 맞음
    rnd = random.Random(3); slow[0] = .001; ids = [(await say(f"m{i}", str(1 + i % 2)))["id"] for i in range(8)]; true = {i: [0, None, False] for i in ids}; late = []
    for i in range(1500):
        k = rnd.choice(ids); t = true[k]; z = rnd.random()
        if z < .5 and not t[2]:
            t[0] += 1; t[1] = rnd.choice((f"글{i}", Y(i % 9), f"https://example.com/{i}", f"{Y(1)} {i}")); late.append((k, t[0], t[1])); rnd.random() < .7 and rnd.shuffle(late)
            while late and (len(late) > 3 or rnd.random() < .6): fix(*late.pop())
        elif z < .52 and sum(not v[2] for v in true.values()) > 3: t[2] = True; r.on_msg({"type": "chat_deleted", "id": k, "guild_id": "7"})
        elif z < .7: r.on_msg({"type": "chat_marks", "id": k, "guild_id": "7", "v": i, "marks": [{"e": "🔥", "n": 1, "me": False}]})
        elif z < .8: await core.room_edit("7", k, rnd.choice(("", "x", "가" * 600)))
        elif z < .85: await asyncio.sleep(0)
    for x in late: fix(*x)
    await tick(.2)
    wrong = [(k, t, mine(k)) for k, t in true.items() if (mine(k)["text"], bool(mine(k).get("deleted"))) != (("", True) if t[2] else (t[1] or mine(k)["text"], False))]; check("마구 해도(1500번) 마지막 글이 맞음", not wrong, wrong[:2])
    miss = [m for m in map(mine, ids) if not m.get("deleted") and [s["url"] for s in m.get("songs", ())] != [u for _, u in __import__("karly_app.cards", fromlist=["x"]).find(m["text"])] or any(s.get("wait") for s in m.get("songs", ()))]; check("카드도 마지막 글의 것", not miss, miss[:2])
    print("채팅 고치기 시험 통과"); os._exit(0)


asyncio.run(main())
