"""처음 켤 때의 동의(agree.py)와 앱까지 지우기(winapp.py): 쓰던 사람에게는 묻지 않고, 지우는 것은 이번에 생긴 것뿐.  python tests/test_agree.py"""
import asyncio, json, os, re, sys, tempfile, types, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
T = Path(tempfile.mkdtemp()); os.environ["KARLY_HOME"], os.environ["KARLY_TOKEN_FILE"] = str(T / "home"), str(T / "token")
from karly_app import FILE_NAME, agree, cleanup, login_page, paths, swap, winapp
from karly_app.core import Core
from karly_app.server import FIRST_OK, METHODS, UIServer


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


# ---- 누구에게 묻나
f = agree.First(True); check("설정 폴더가 없으면 물음", f.on and set(f.mine) == set(paths.all_dirs())); check("물을 필요가 없는 켜기(업데이트 확인, 디스코드가 켬, 설치 파일에서 동의함)에는 안 물음", not agree.First(False).on)
paths.log_dir().mkdir(parents=True); f = agree.First(True); check("전부터 있던 폴더는 지울 것에 안 들어감", f.on and paths.log_dir() not in f.mine)
(paths.cache_dir() / "x").mkdir(parents=True); cleanup.finish(1, f.mine); check("이번에 생긴 것만 지움", not paths.cache_dir().exists() and paths.log_dir().exists())
paths.data_dir().mkdir(parents=True); f = agree.First(True); check("쓰던 사람(설정 폴더가 있음)에게는 안 묻고, 지울 것도 없음", not f.on and f.mine == [] and f.public() is None)
paths.data_dir().rmdir()
app = T / "앱"; [((app / n).parent.mkdir(parents=True, exist_ok=True), (app / n).write_bytes(b"x" * k)) for n, k in ((f"{FILE_NAME}.exe", 5), ("_internal/karly_app/bin/ffmpeg.exe", 70), ("_internal/karly_app/ui/app.js", 3), ("_internal/python313.dll", 20))]
check("크기를 나눠 잼", agree.sizes(app) == {"app": 8, "ffmpeg": 70, "rest": 20, "all": 98}, agree.sizes(app))
check("소스로 켠 앱은 묻지도, 휴지통으로 옮기지도, 폴더를 지우지도 않음", not agree.ask_now() and not agree.can_trash() and not agree.trash() and winapp.remover() is None and not winapp.remove_self() and not winapp.agreed())


# ---- 동의하기 전의 창구
async def main():
    first = agree.First(True); core = Core(asyncio.get_running_loop()); core.first, opened, did = first, [], []; core.browser = opened.append
    async def agreed(): first.on = False; core.settings.save(); did.append("agreed")
    core.window_ops = {"agreed": agreed, "quit": lambda: did.append("quit")}
    server = UIServer(core); await server.start()
    async def ask(m, **args):
        def go(): return json.load(urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{server.port}/api/{m}", json.dumps({"args": args}).encode(), {"X-Karly-Key": server.key, "Content-Type": "application/json"})))
        return await asyncio.to_thread(go)
    try:
        check("묻는 동안 설정을 안 적음", not paths.data_dir().exists() and (await ask("snapshot"))["first"] is not None)
        no = [m for m in sorted(METHODS - FIRST_OK) + ["wipe", "open_url", "pick"] if not (await ask(m)).get("locked")]; check("동의하기 전에는 로그인도 설정도 안 됨", not no, no)
        await ask("refuse"); check("동의 안 함: 위로곡을 열고, 아직 아무것도 안 지움", first.no and first.on and opened == [login_page.RICK] and not did)
        await ask("agree_back"); check("마음이 바뀌면 되돌아감", not first.no)
        await ask("first_close"); await asyncio.sleep(0.3); check("닫기", did == ["quit"]); did.clear()
        await ask("agree"); snap = await ask("snapshot"); check("동의하면 보통 때처럼, 다음에는 안 물음", did == ["agreed"] and snap["first"] is None and not agree.First(True).on)
        opened.clear(); await ask("refuse"); await ask("agree"); await ask("first_close"); await asyncio.sleep(0.3); check("동의한 뒤에는 거절도 닫기도 아무 일 없음", not opened and not first.no and did == ["agreed"])
    finally:
        await server.stop(); core.presence.shutdown()
asyncio.run(main())

# ---- 윈도우의 앱 목록 (가짜 레지스트리)
reg = {}
class Key:
    def __init__(s, *a): pass
    def __enter__(s): return s
    def __exit__(s, *a): pass
def ask(k, n):
    if n not in reg: raise FileNotFoundError
    return reg[n], 1
real, sys.modules["winreg"] = sys.modules.get("winreg"), types.SimpleNamespace(HKEY_CURRENT_USER=0, REG_SZ=1, REG_DWORD=4, OpenKey=Key, CreateKey=Key, QueryValueEx=ask, SetValueEx=lambda k, n, _, t, v: reg.__setitem__(n, v))
home = os.environ.pop("KARLY_HOME"); was = os.environ.get("LOCALAPPDATA"); os.environ["LOCALAPPDATA"] = str(T / "Local"); keep = winapp.WIN, swap.app_root; winapp.WIN = True
root = winapp.place(); (root / "_internal").mkdir(parents=True); swap.app_root = lambda exe=None: root
winapp.register(); check("지우기 프로그램이 없으면 목록에 안 적음", not reg and not winapp.agreed())
(root / "_internal/remove.exe").write_text("x"); winapp.register(); check("설치된 자리면 목록에 적음", reg["InstallLocation"] == str(root) and "remove.exe\" --remove" in reg["UninstallString"] and winapp.agreed())
swap.app_root = lambda exe=None: T / "받은 폴더"; check("다른 자리에서 켠 앱은 그 폴더를 지우지 않음", winapp.remover() is None and not winapp.agreed())
winapp.WIN, swap.app_root = keep; os.environ["KARLY_HOME"] = home
if was is None: del os.environ["LOCALAPPDATA"]
else: os.environ["LOCALAPPDATA"] = was
if real: sys.modules["winreg"] = real
else: del sys.modules["winreg"]

# ---- 설치 프로그램(C#)이 앱과 같은 이름을 쓰는지
work, screens = ((ROOT / "packaging/setup" / n).read_text(encoding="utf-8") for n in ("Work.cs", "Screens.cs"))
check("폴더, 목록, 신호의 이름이 앱과 같음", f'File = "{FILE_NAME}"' in work and winapp.KEY in work and swap.NEW in work and swap.OLD in work and f'"{swap.SETUP}"' in work and "KarlyMusicPlayerWatchStop" in work and login_page.RICK in screens)
ours = set(re.findall(r'"([^"]+)"', re.search(r"Ours = .*?\{(.*?)\}", work, re.S)[1])) | {f"{FILE_NAME}.exe"}
check("'우리 파일' 목록이 업데이트와 같음", ours == (swap.OURS - {FILE_NAME}) | ({".exe"} & ours), ours ^ swap.OURS)
html = (ROOT / "karly_app/ui/index.html").read_text(encoding="utf-8"); same = ("화면과 대기열, 칼리와 다 같이 듣기", "음악 파일을 읽고, 통화방에 보낼 소리를 만들어요", "유튜브와 사운드클라우드에서 고른 노래를 가져와요", "앱이 돌아가는 바탕이에요")
check("Mac과 윈도우의 설명이 같음", all(x in html and x in screens for x in same)); check("부품 설명의 줄마다 이름, 라이선스, 하는 일", all(len(x.split("|")) == 3 for x in (ROOT / "karly_app/ui/parts.txt").read_text(encoding="utf-8").strip().split("\n")))
print("모두 통과")
