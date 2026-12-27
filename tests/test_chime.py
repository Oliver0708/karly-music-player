"""채팅 알림 소리: 언제 울리는지, 몰려올 때, 음악을 방해하지 않는지, 보내는 소리에 안 섞이는지, 스피커가 없거나 바뀔 때. (가짜 스피커)"""
import asyncio, os, subprocess, sys, tempfile, threading, time, types
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp(); os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "tok")
import numpy as np
streams, fail, slow, bad = [], [False], [0.0], []


class Out:
    def __init__(self, samplerate, channels, dtype, blocksize, device=None):
        if fail[0]: raise OSError("스피커가 없음")
        time.sleep(slow[0]); self.rate, self.got, self.closed, self.busy, self.t = samplerate, [], False, False, 0.0; streams.append(self)
    latency = 0
    def start(self): pass
    def write(self, a):
        if self.closed: bad.append("닫은 뒤에 넘김"); raise RuntimeError
        now = time.monotonic(); self.busy = True; self.got.append(np.array(a)); self.t = max(self.t, now) + len(a) / self.rate; time.sleep(max(0, self.t - time.monotonic() - .04)); self.busy = False      # 진짜 스피커처럼 자기 시계로: sleep이 조금씩 늦는 컴퓨터(Mac)에서도 밀리지 않게
    def stop(self): bad.append("넘기는 중에 끊음") if self.busy else None
    abort = stop
    def close(self): self.stop(); self.closed = True
sys.modules["sounddevice"] = types.SimpleNamespace(OutputStream=Out, check_output_settings=lambda **k: None, _terminate=lambda: None, _initialize=lambda: None, query_devices=lambda: [])
from karly_app import chime, encoder, speaker
speaker.system = None
from karly_app.chime import Bell, Chimer, tone, wants
from karly_app.core import Core
from karly_app.media import Track
from karly_app.player import LocalPlayer


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok
def until(f, s=5):
    end = time.time() + s
    while not f() and time.time() < end: time.sleep(.02)
    return f()
M = lambda room="g", uid="2", **k: {"room": room, "user_id": uid, **k}
R = {"id": 5, "user_id": "1"}

a = tone(); check("소리: 0.6초, 앞뒤가 0, 가장 큰 곳 1", len(a) == 28800 and abs(a[0]) < 1e-3 and abs(a[-1]) < 1e-3 and abs(np.abs(a).max() - 1) < 1e-6)
f = np.abs(np.fft.rfft(a, 1 << 17)) ** 2; hz = np.fft.rfftfreq(1 << 17, 1 / 48000); check("낮은 소리: 800Hz 위로는 거의 없음", 320 < hz[f.argmax()] < 450 and f[hz > 800].sum() / f.sum() < .02, f[hz > 800].sum() / f.sum())
for n, m, k, want in (("서버의 보통 글", M(), {}, 0), ("내 글에 단 답장", M(reply=R), {}, 1), ("남의 글에 단 답장", M(reply={**R, "user_id": "3"}), {}, 0), ("누구 글인지 모르는 답장", M(reply={"gone": "old"}), {}, 0), ("고른 사람끼리", M("party"), {}, 1), ("거기에 내가 쓴 글", M("party", "1"), {}, 0),
                      ("보고 있는 방", M(reply=R), {"looking": "g"}, 0), ("다른 방을 보는 중", M(reply=R), {"looking": "h"}, 1), ("끈 서버", M(reply=R), {"off": ["g"]}, 0), ("고른 사람끼리의 방을 끔", M("party"), {"off": ["party"]}, 0), ("모두", M(), {"mode": "all"}, 1), ("모두인데 내 글", M(uid="1"), {"mode": "all"}, 0), ("모두인데 끈 서버", M(), {"mode": "all", "off": ["g"]}, 0),
                      ("끄기", M("party"), {"mode": "off"}, 0), ("이상한 값", M("party"), {"mode": "x"}, 0), ("내가 누구인지 아직 모름", M(reply={"id": 1, "user_id": ""}), {"me": ""}, 0), ("숫자로 온 번호", M(uid=2, reply={"user_id": 1}), {}, 1)):
    check(f"언제: {n}", wants(m, **{"mode": "mine", "me": "1", **k}) == bool(want))
b = Bell(); check("몰려오면 한 번", [b.hit(t) for t in (0, 1, 2, 3, 9, 9.5)] == [True, False, False, False, True, False]); b = Bell(); check("1분 내내 쏟아지면 세 번", sum(b.hit(t * .2) for t in range(300)) == 3)

core = types.SimpleNamespace(settings={"chat_sound": "mine", "chat_sound_vol": .4, "chat_sound_off": ""}, me={"user_id": "1"}); c = Chimer(core)
c.got(M("party")); check("울림: 음악이 없어도, 견본과 같은 크기로", until(lambda: streams and streams[-1].closed) and abs(np.abs(np.concatenate(streams[-1].got)).max() - 10 ** (-13 / 20)) < .002 and .55 < sum(map(len, streams[-1].got)) / 48000 < .65)
free = lambda: until(lambda: not c._busy.locked())
c.got(M("party")); time.sleep(.1); check("바로 뒤의 글에는 안 울림", len(streams) == 1); core.settings["chat_sound_vol"] = 0; check("크기 0이면 스피커도 안 엶", not c.ring() and len(streams) == 1); core.settings["chat_sound_vol"] = 1
c.ring(); check("앞의 소리가 나는 중이면 겹치지 않음", not c.ring()); free(); check("가장 크게 해도 찢어지지 않음", len(streams) == 2 and .5 < np.abs(np.concatenate(streams[-1].got)).max() <= 1); core.settings["chat_sound_vol"] = .4
free(); fail[0] = True; c.ring(); check("스피커가 없어도 조용히 넘어감", free() and len(streams) == 2); fail[0] = False
slow[0] = 1.1; c.ring(); check("장치가 한참 뒤에 열리면 안 울리고 닫음", free() and streams[-1].closed and not streams[-1].got); slow[0] = 0

# 음악이 나오는 동안 (알림이 3초를 거의 다 덮으므로, 음악이 비켜 주면 1초도 못 나옴. 느린 컴퓨터가 잠깐 멎는 것은 봐줌)
wav = tempfile.mkdtemp() + "/a.wav"; subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=f=220:r=48000:d=8", "-ac", "2", wav], check=True)
async def frames(): return [x async for x in encoder.opus_frames(Track(title="a", src=wav, kind="file", duration_ms=8000), 0.0, 96, -16)]
sent = lambda: asyncio.run(frames()); before = sent(); check("견줄 소리가 있음", len(before) > 300)
ends, errs = [], []; p = LocalPlayer(ends.append, on_error=errs.append); n0 = len(streams); p.play(Track(title="a", src=wav, kind="file", duration_ms=8000)); until(lambda: len(streams) > n0 and streams[n0].got); music = streams[n0]; rang = 0
t0, m0 = time.time(), sum(map(len, music.got))
during = []; th = threading.Thread(target=lambda: during.append(sent())); th.start()
while time.time() - t0 < 3: rang += bool(c.ring()); time.sleep(.05)
played = (sum(map(len, music.got)) - m0) / 48000; check("울리는 동안 음악이 안 끊기고 같은 스피커로 이어짐", rang >= 4 and not music.closed and played > 1.8 and not errs and not p.error and not ends, (rang, played, errs))
th.join(20); check("울려도 보내는 소리는 한 바이트도 안 다름", during and during[0] == before)
whole = np.concatenate(music.got); check("음악의 스피커에 알림 소리가 안 섞임", np.abs(whole).max() <= np.abs(whole[:48000]).max() * 1.02); p.stop(); free(); until(lambda: music.closed)

# PortAudio가 아직 모르는 새 장치
class Fake:
    def devices(self): return [speaker.Device("새것", "새 이어폰", 1)]
    def default(self): return 1
    def table(self): return (1,)
    def index(self, sd, d, table): return None
speaker.system, n = Fake(), len(streams); hold = object(); speaker._open.add(hold); speaker._fresh = 0.0
c.ring(); check("새 장치면 음악에게 비켜 달라고 하지 않고 건너뜀", free() and len(streams) == n and speaker._fresh == 0.0)
speaker._open.discard(hold); speaker._fresh = time.monotonic() + .3; c.ring(); check("음악이 새 장치를 기다리는 중이면 끼어들지 않음", free() and len(streams) == n and speaker._fresh > time.monotonic()); speaker.system, speaker._fresh = None, 0.0


async def app():
    k = Core(asyncio.get_running_loop()); k.me = {"user_id": "1"}; k.rooms.on = True; rung = []; k.chimer.ring = lambda: rung.append(1) or True; k.party.id = "p"
    say = lambda **d: k.rooms.on_msg({"type": "chat", "id": len(rung) + 100, "guild_id": "7", "user_id": "2", "text": "글", **d})
    def fresh(): k.chimer.bell = Bell(); rung.clear()
    say(); check("앱: 서버의 보통 글에는 안 울림", not rung); say(reply={"id": 1, "user_id": "1"}); check("앱: 내 글에 단 답장", len(rung) == 1); fresh(); k.looking("7"); say(reply={"id": 1, "user_id": "1"}); check("앱: 보고 있는 방이면 안 울림", not rung); k.looking(""); say(reply={"id": 1, "user_id": "1"}); check("앱: 창을 내리면 울림", len(rung) == 1); fresh()
    r = await k.save_settings({"chat_sound": "all", "chat_sound_off": "7,party"}); say(); check("앱: 끈 서버", r["ok"] and not rung); await k.save_settings({"chat_sound_off": ""}); say(); check("앱: 모두로 하면 울림", len(rung) == 1); fresh()
    k.rooms.on_msg({"type": "chat_marks", "guild_id": "7", "id": 100, "marks": [{"e": "👍", "n": 1}], "v": 2}); k.rooms.on_msg({"type": "chat_deleted", "guild_id": "7", "id": 100}); check("앱: 이모지와 지운 글에는 안 울림", not rung)
    check("앱: 이상한 값은 거절", not (await k.save_settings({"chat_sound": "loud"}))["ok"] and not (await k.save_settings({"chat_sound_off": '"<'}))["ok"]); await k.save_settings({"chat_sound_vol": 7}); check("앱: 크기는 0부터 1까지", k.settings.get("chat_sound_vol") == 1.0); k.presence.shutdown()
asyncio.run(app()); check("닫은 뒤에 넘기거나 넘기는 중에 끊은 일이 없음", not bad, bad)
print("모두 통과", flush=True); os._exit(0)
