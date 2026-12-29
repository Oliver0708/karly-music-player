"""화면을 찍을 때 쓰는 지어낸 서버, 사람, 채팅, 같이 듣기. 칼리에 연결하지 않고 받은 것처럼만 넣음."""
import time

ME = "100000001"
HOME, GAME = "200000001", "200000002"
PEOPLE = {"100000002": "하늘", "100000003": "민들레", "100000004": "이름이 아주아주 긴 친구라서 잘려야 해요", "100000005": "Momo"}


def person(uid, app=True, **more):
    return {"user_id": uid, "name": PEOPLE.get(uid, "나"), "avatar": None, "app": app, **more}


def servers(core) -> None:
    core.features = ["chat", "rooms", "party", "party_ask", "library", "chat_marks"]
    core.me = {"user_id": ME, "name": "나", "avatar": None}
    core.guilds = [{"id": HOME, "name": "주말 음악 모임", "icon": None}, {"id": GAME, "name": "이름이 제법 길어서 한 줄에 다 안 들어가는 게임 서버", "icon": None}]
    core.conn.update(state="online")
    core.settings.update({"rooms_open": HOME})
    core.emit("settings", core.public_settings())
    core.emit("me", {"me": core.me, "guilds": core.guilds, "features": core.features})
    core.emit("conn", core.conn)
    core.rooms.on = core.rooms.marks = core.party._online = True
    core.party.changed()
    core.rooms.on_msg({"type": "rooms", "rooms": [
        {"guild_id": HOME, "people": [person("100000002", party=True), person("100000003"), person("100000004"), person("100000005", False)]},
        {"guild_id": GAME, "people": [person("100000003")]}]})
    say = [("100000002", "이 노래 처음 듣는데 좋다"), (ME, "그치 어제부터 계속 듣는 중"), ("100000003", "나도 링크 줘 https://example.com/song"),
           ("100000004", "길게 쓰면 이렇게 여러 줄로 나뉘어 보여야 하고 옆으로 삐져나가면 안 돼요 " * 2)]
    for i, (uid, text) in enumerate(say):
        chat(core, i + 1, uid, text, guild_id=HOME)
    core.rooms.on_msg({"type": "chat_marks", "id": 1, "v": 1, "guild_id": HOME, "marks": [{"e": "👍", "n": 3, "me": True}, {"e": "❤️", "n": 1, "me": False}]})
    chat(core, 5, ME, "여기 있어", guild_id=HOME, reply={"id": 3, "user_id": "100000003", "name": "민들레", "text": "나도 링크 줘 https://example.com/song"})
    core.rooms.on_msg({"type": "chat_deleted", "id": 2, "guild_id": HOME})
    for i in range(3):
        chat(core, 20 + i, "100000003", "오늘 게임 할 사람", guild_id=GAME)


def chat(core, n, uid, text, **where) -> None:
    core.rooms.on_msg({"type": "chat", "id": n, "user_id": uid, "name": PEOPLE.get(uid, "나"), "avatar": None, "text": text, "at": int(time.time()), **where})


def talk(core) -> None:
    """위로 올려 읽는 사이 새 글이 온 모습."""
    for i in range(24):
        chat(core, 60 + i, "100000003" if i % 3 else ME, f"지난 이야기 {i + 1}", guild_id=HOME)


def host(core) -> None:
    p = core.party
    p.role, p.id, p.host = "host", "p1", person(ME)
    p.members = [{**person("100000002"), "state": "in", "report": "ready"}, {**person("100000004"), "state": "in", "report": "opening"}, {**person("100000003"), "state": "invited"}]
    p.asks["100000005"] = person("100000005")
    core.rooms.changed()
    chat(core, 40, "100000002", "우리끼리 들으니까 좋다", party_id="p1")
    p.changed()


def invited(core) -> None:
    p = core.party
    p.role, p.members = None, []
    p.asks.clear()
    p.asked["100000002"] = PEOPLE["100000002"]
    p.invites["p2"] = {"id": "p2", "from": person("100000002"), "song": "봄비가 내리는 오후", "others": 2, "ttl_s": 60}
    core.rooms.changed()
    p.changed()


def guest(core) -> None:
    p, t = core.party, core.current
    p.invites.clear()
    p.role, p.id, p.host, p.song = "guest", "p2", person("100000002"), t
    p.out = core.player
    p.members = [{**person(ME), "state": "in", "report": "ready"}, {**person("100000003"), "state": "in", "report": "ready"}]
    core.rooms.changed()
    p.changed()
    core._player_changed()
