"""윈도우에서 인터넷으로 받은 앱 켜기(winready.py): '받은 파일' 표시 떼기와, 창을 못 띄울 때 하는 말. 표시는 이름이 ':Zone.Identifier'로 끝나는 가짜 파일로 봄.
python tests/test_winready.py"""
import os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["KARLY_HOME"] = tempfile.mkdtemp()
from karly_app import FILE_NAME, winready as W


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok


EXE = f"{FILE_NAME}.exe"; T = Path(tempfile.mkdtemp()) / "다운로드 폴더"
FILES = [EXE, "Install.cmd", "install_windows.ps1", "THIRD_PARTY.md", "내 문서.docx", "_internal/python313.dll", "_internal/karly_app/bin/ffmpeg.exe",
         "_internal/pythonnet/runtime/Python.Runtime.dll", "_internal/webview/lib/Microsoft.Web.WebView2.Core.dll", "_internal/clr_loader/ffi/dlls/amd64/ClrLoader.dll"]


def folder(name, marks):
    for f in FILES: p = T / name / f; p.parent.mkdir(parents=True, exist_ok=True); p.write_text("x"); f in marks and Path(str(p) + W.MARK).write_text("[ZoneTransfer]\nZoneId=3")
    return T / name


def left(d): return sorted(f for f in FILES if W._marked(str(d / f)))


d = folder("a", FILES); check("표시를 떼면 창 부품을 열 수 있음", W.unmark(d) is True)
check("우리 파일만: 옆에 있던 남의 파일과 실행 파일의 표시는 그대로", left(d) == sorted([EXE, "내 문서.docx"]), left(d)); check("파일은 그대로", all((d / f).read_text() == "x" for f in FILES))
for one in FILES[-3:]: d = folder("b" + one[10:14], [one]); check(f"하나에만 있어도 뗌: {Path(one).name}", W.unmark(d) and not left(d))
d = folder("c", ["_internal/python313.dll"]); check("창 부품에 없으면 앱 폴더를 다 뒤지지 않음(켤 때마다 느려지지 않게)", W.unmark(d) and left(d) == ["_internal/python313.dll"])
d = folder("d", FILES); real = os.remove
def no(p): raise PermissionError(p)
os.remove = no; check("못 떼는 폴더면 멈추지 않고 안 됐다고 답함", W.unmark(d) is False); os.remove = real
check("윈도우가 아닌 곳의 빈 폴더도 괜찮음", W.unmark(T / "없음") is True)


def boom(): raise RuntimeError("Failed to resolve Python.Runtime.Loader.Initialize")


W.unmark, keep = (lambda root=None: False), W.unmark; W._net = lambda: 533509
t, page = W.trouble(boom); check("표시를 못 뗐으면 설치 파일로 설치하라고 말함", "Karly-Music-Player.exe" in t and "시작 메뉴" in t and not page, t)
W._net = lambda: 394802; t, page = W.trouble(boom); check(".NET이 옛것이면 받는 곳을 열어 줌", ".NET Framework 4.8" in t and page == W.NET_PAGE)
W._net = lambda: 533509; W.unmark = lambda root=None: True; t, page = W.trouble(boom); check("까닭을 모르면 다시 풀고 설치, 기록의 자리", "karly.log" in t and not page)
t, page = W.trouble(lambda: "mshtml"); check("WebView2가 없으면 옛 창으로 열지 않고 받는 곳을 열어 줌", "WebView2" in t and page == W.VIEW_PAGE)
check("다 있으면 아무 말도 안 함", W.trouble(lambda: "edgechromium") is None and W.ready.__defaults__ == (False,))
check("받는 곳은 Microsoft의 https만", all(p.startswith("https://") and p.split("/")[2].endswith(".microsoft.com") for p in (W.NET_PAGE, W.VIEW_PAGE)))
W._load = boom; check("디스코드 때문에 켜졌을 때는 묻지 않고 끝남", W.ready(True) is False)
print("모두 통과")
