"""화면 설정: 배경 색과 사진, 창 접기, 소식 줄 저장. 사진이 앱을 지울 때 같이 지워지는지도 봄. (인터넷 필요 없음)"""
import json, asyncio, os, subprocess, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = H = tempfile.mkdtemp()
os.environ["KARLY_TOKEN_FILE"] = os.path.join(H, "data", "device_token")
import aiohttp
from karly_app import APP_VERSION, cleanup, news, paths
from karly_app.core import Core
from karly_app.server import UIServer
from karly_app.settings import Settings


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d); assert ok


async def main():
    core = Core(asyncio.get_running_loop()); ui = UIServer(core); core.access.state = "ok"; await ui.start()
    base, key = f"http://127.0.0.1:{ui.port}", {"X-Karly-Key": ui.key}
    jpg = Path(H) / "p.jpg"; png = Path(__file__).resolve().parent / "data" / "red900.png"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(png), str(jpg)], check=True)
    pic = paths.data_dir() / "background.jpg"
    async with aiohttp.ClientSession() as h:
        async def api(m, **a):
            async with h.post(f"{base}/api/{m}", json={"args": a}, headers=key) as r: return await r.json()

        async def send(data, q="", hd=key):
            async with h.post(f"{base}/background{q}", data=data, headers=hd) as r: return r.status, await r.json() if r.status == 200 else {}
        check("이 버전 소식이 있음", news.current() and core.snapshot()["app"]["news"] == news.current(APP_VERSION))
        check("처음 값: 이어 듣기, 창 펼침, 기본 배경", core.settings.get("resume_after_share") and core.settings.get("side_open")
              and core.settings.get("aside_open") and core.settings.get("ticker") and core.settings.get("bg_mode") == "default")
        # 광고 구간 건너뛰기: 처음에는 꺼짐. 0.1.7에서 올라오면 한 번만 끄고, 그 뒤에 고른 값은 지킴
        f = paths.data_dir() / "settings.json"; keep = f.read_bytes() if f.exists() else None; f.parent.mkdir(parents=True, exist_ok=True)
        check("광고 건너뛰기는 처음에 꺼짐", core.settings.get("skip_sponsors") is False)
        f.write_text(json.dumps({"skip_sponsors": True, "volume": 0.4, "lyrics": True})); s = Settings(); check("옛 버전에 켜진 채 저장된 것은 끔, 다른 설정은 그대로", s.get("skip_sponsors") is False and s.get("volume") == 0.4 and s.get("lyrics"))
        check("아무것도 안 바꾸고 다시 켜도 꺼져 있음", Settings().get("skip_sponsors") is False); s.update({"volume": 0.5}); check("다른 설정을 바꿔도", Settings().get("skip_sponsors") is False)
        s.update({"skip_sponsors": True}); check("고르면 켜진 채로 남음", Settings().get("skip_sponsors") is True); Settings().update({"skip_sponsors": False}); check("끄면 꺼진 채로 남음", Settings().get("skip_sponsors") is False)
        f.write_bytes(keep) if keep is not None else f.unlink()
        check("사진 없이 사진 배경은 거절", not (await api("set_look", changes={"bg_mode": "image"}))["ok"])
        check("이상한 색은 거절", not (await api("set_look", changes={"bg_mode": "color", "bg_color": "red;}"}))["ok"] and core.settings.get("bg_color") == "")
        await api("set_look", changes={"side_open": False, "bg_mode": "color", "bg_color": "#aabbcc", "gate_url": "wss://x"})
        s = Settings()
        check("선의 자리: 처음에는 0", core.settings.get("up_split") == 0)
        for v, want in ((0.4321, 0.4321), (7, 1.0), (-1, 0.0), (0.5, 0.5)):
            await api("set_look", changes={"up_split": v})
            check(f"선의 자리 {v}", core.settings.get("up_split") == want and Settings().get("up_split") == want)
        check("창 접기와 색을 기억하고 다른 설정은 못 바꿈", s.get("side_open") is False and s.get("bg_color") == "#aabbcc" and s.get("gate_url") == "")
        # 취향: 처음 값, 저장, 이상한 값은 거절하고 그대로
        first = {"accent": "", "now_shape": "record", "motion": "normal", "title_size": "m", "lyric_size": "m", "app_icon": "violet"}
        check("취향의 처음 값", all(core.settings.get(k) == v for k, v in first.items()))
        for k, v in (("accent", "#2dd4bf"), ("accent", "cover"), ("now_shape", "square"), ("now_shape", "cover"), ("motion", "off"), ("motion", "more"), ("title_size", "xl"), ("lyric_size", "s"), ("app_icon", "pink"), ("app_icon", "bright")):
            check(f"{k} {v}: 저장하고 다시 켜도 남음", (await api("set_look", changes={k: v}))["ok"] and Settings().get(k) == v and core.public_settings()[k] == v)
        for k, v in (("accent", "red"), ("accent", "#12345"), ("accent", "#2dd4bf;x"), ("accent", None), ("now_shape", "tape"), ("motion", 3), ("title_size", ""), ("lyric_size", "xxl"), ("app_icon", "../x"), ("app_icon", "gold")):
            old = core.settings.get(k); check(f"{k} {v!r}: 거절하고 그대로", not (await api("set_look", changes={k: v}))["ok"] and Settings().get(k) == old)
        n = []; core.window_ops["icon"] = lambda: n.append(core.settings.get("app_icon")); await api("set_look", changes={"app_icon": "pink"}); await api("set_look", changes={"app_icon": "pink", "motion": "off"}); await api("set_look", changes={"motion": "more"}); check("아이콘은 바뀔 때만 창에 알리고, 그때는 이미 저장됨", n == ["pink"], n)
        check("채팅 안내는 처음에 보이고, 끄면 꺼진 채로 남음", core.settings.get("chat_tip") is True and (await api("set_look", changes={"chat_tip": False}))["ok"] and Settings().get("chat_tip") is False); await api("set_look", changes={"chat_tip": True})
        await api("set_look", changes=first); check("처음 모양으로", all(Settings().get(k) == v for k, v in first.items()))
        check("키가 없으면 사진을 못 넣음", (await send(jpg.read_bytes(), hd={}))[0] == 403 and not pic.exists())
        check("사진이 아니거나 잘린 것은 거절", not (await send(b"hello"))[1]["ok"] and not (await send(jpg.read_bytes()[:-50]))[1]["ok"] and not pic.exists())
        check("2MB가 넘으면 거절", (await send(b"\xff\xd8\xff" + b"0" * 3_000_000))[0] == 413)
        r = (await send(jpg.read_bytes(), "?shade=7"))[1]
        check("사진 배경", r["ok"] and pic.exists() and core.settings.get("bg_mode") == "image" and core.settings.get("bg_shade") == 1.0)
        async with h.get(f"{base}/background?k={ui.key}") as r: check("화면이 사진을 읽음", r.status == 200 and await r.read() == jpg.read_bytes())
        check("shade가 이상해도 괜찮음", (await send(jpg.read_bytes(), "?shade=nan"))[1]["ok"] and core.settings.get("bg_shade") == 0.7)
        await api("set_look", changes={"bg_mode": "default"}); check("기본으로 바꿔도 사진은 남아 다시 고를 수 있음", pic.exists() and (await api("set_look", changes={"bg_mode": "image"}))["ok"])
        await api("clear_background")
        async with h.get(f"{base}/background?k={ui.key}") as r: check("사진 빼기", r.status == 404 and not pic.exists() and core.settings.get("bg_mode") == "default")
        await send(jpg.read_bytes())
    await ui.stop()
    for n in ("plays.json", "plays.broken", "plays.tmp", "recent.json", "access.json"): (paths.data_dir() / n).write_text("{}")      # 들은 곡과 장르도 같이 지워져야 함
    await asyncio.to_thread(cleanup.wipe, False)
    check("앱을 지우면 배경 사진도 지워짐", not pic.exists() and not paths.data_dir().exists())
    print("모두 통과")
asyncio.run(main())
