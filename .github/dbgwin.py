# 진짜 PC처럼: 받은 표시(Zone.Identifier)를 붙이고 여러 방법으로 풀어서 켜 봄
import ctypes, glob, json, os, shutil, subprocess, sys, time, winreg
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
Z = Path(sys.argv[1]).absolute(); NAME = "Karly Music Player"; W = Path("C:/try"); W.mkdir(exist_ok=True)
MARK = "[ZoneTransfer]\r\nZoneId=3\r\nReferrerUrl=https://github.com/\r\nHostUrl=https://github.com/x.zip\r\n"
def ps(c, **k): r = subprocess.run(["powershell", "-NoProfile", "-Command", c], capture_output=True, text=True, errors="replace", **k); return (r.stdout + r.stderr).strip()
def mark(p): open(str(p) + ":Zone.Identifier", "w", newline="").write(MARK)
def marked(d): 
    n = 0
    for f in Path(d).rglob("*"):
        try: open(str(f) + ":Zone.Identifier").close(); n += 1
        except OSError: pass
    return n, sum(1 for f in Path(d).rglob("*") if f.is_file())
def titles(pid):
    out = []; u = ctypes.windll.user32
    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def each(h, _):
        q = ctypes.c_ulong(); u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(q))
        if q.value == pid and u.IsWindowVisible(ctypes.c_void_p(h)):
            b = ctypes.create_unicode_buffer(300); u.GetWindowTextW(ctypes.c_void_p(h), b, 300); out.append(b.value)
        return True
    u.EnumWindows(each, None); return out
def run(name, exe, env=None, sec=40):
    env = {**os.environ, **(env or {})}; log = Path(env["LOCALAPPDATA"]) / "Karly/Logs/karly.log"; log.unlink(missing_ok=True)
    try: p = subprocess.Popen([str(exe)], cwd=str(Path(exe).parent), env=env)
    except OSError as e: print("===", name, "못 켬", e, flush=True); return
    t = time.time()
    while time.time() - t < sec and p.poll() is None:
        time.sleep(1); txt = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        if "화면이 떴어요" in txt or any("exception" in x.lower() for x in titles(p.pid)): break
    time.sleep(1); txt = log.read_text(encoding="utf-8", errors="replace") if log.exists() else "(기록 없음)"
    print("===", name, f"{time.time()-t:.0f}초 창 {titles(p.pid)} 떴음 {'화면이 떴어요' in txt} 끝난 값 {p.poll()}"); bad = [x for x in txt.splitlines() if " ERROR " in x or "CRITICAL" in x or "WARNING" in x or "Error" in x]; print("\n".join(bad[-6:]), flush=True)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True); time.sleep(1); ps("Get-Process | ? { $_.Name -like 'Karly*' } | Stop-Process -Force")
print("가장 긴 자리:", max(len(n) for n in __import__("zipfile").ZipFile(Z).namelist()))
print("코드 페이지", ps("[System.Text.Encoding]::Default.CodePage"), "NET", ps("(Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\NET Framework Setup\\NDP\\v4\\Full').Release"))
z = W / Z.name; shutil.copy(Z, z); mark(z)
# 1. 탐색기의 '압축 풀기'
e = W / "탐색기"; e.mkdir(); print(ps(f"$s = New-Object -ComObject Shell.Application; $s.NameSpace('{e}').CopyHere($s.NameSpace('{z}').Items(), 0x14)"))
last = -1
for _ in range(60):
    time.sleep(3); n = sum(1 for _ in e.rglob("*"))
    if n == last and n > 50: break
    last = n
print("탐색기로 푼 뒤 표시:", marked(e)); run("탐색기로 풀고 바로 켬", e / NAME / f"{NAME}.exe")
# 2. 표시 없이 풀고 켬(비교)
c = W / "clean"; __import__('zipfile').ZipFile(Z).extractall(c); print("표시:", marked(c)); run("표시 없이", c / NAME / f"{NAME}.exe")
# 3. 파일마다 표시(반디집)
m = W / "marked"; shutil.copytree(c, m); [mark(f) for f in m.rglob("*") if f.is_file()]; print("표시:", marked(m)); run("파일마다 표시", m / NAME / f"{NAME}.exe")
# 4. 표시된 채 설치
inst = Path(os.environ["LOCALAPPDATA"]) / "Programs" / NAME
print(subprocess.run(["cmd", "/c", "Install.cmd"], cwd=m / NAME, input="\n", capture_output=True, text=True, errors="replace").stdout[-300:]); print("설치 폴더 표시:", marked(inst)); run("표시된 채 설치", inst / f"{NAME}.exe")
# 5. Python.Runtime.dll만 / .NET 아닌 것만
o = W / "one"; shutil.copytree(c, o); [mark(f) for f in o.rglob("Python.Runtime.dll")]; run("Python.Runtime.dll에만 표시", o / NAME / f"{NAME}.exe")
o2 = W / "one2"; shutil.copytree(c, o2); [mark(f) for f in o2.rglob("Microsoft.Web.WebView2*.dll")]; run("WebView2 dll에만 표시", o2 / NAME / f"{NAME}.exe")
o3 = W / "rest"; shutil.copytree(m, o3); [os.remove(str(f) + ":Zone.Identifier") for f in o3.rglob("*.dll") if "Python.Runtime" in f.name or "WebView2" in f.name or "ClrLoader" in f.name or "WebBrowserInterop" in f.name]; print("표시:", marked(o3)); run(".NET 부품만 표시 뗌", o3 / NAME / f"{NAME}.exe")
# 6. 표시 + loadFromRemoteSources
cf = W / "config"; shutil.copytree(m, cf); (cf / NAME / f"{NAME}.exe.config").write_text('<?xml version="1.0"?>\n<configuration><runtime><loadFromRemoteSources enabled="true"/></runtime></configuration>\n'); run("표시 + exe.config", cf / NAME / f"{NAME}.exe")
# 7. 한글과 빈칸이 있는 사용자 이름
u = Path("C:/Users/홍 길동"); [ (u / x).mkdir(parents=True) for x in ("Downloads", "AppData/Local/Temp", "AppData/Roaming/Microsoft/Windows/Start Menu/Programs") ]
env = {"USERPROFILE": str(u), "HOMEPATH": "\\Users\\홍 길동", "LOCALAPPDATA": str(u / "AppData/Local"), "APPDATA": str(u / "AppData/Roaming"), "TEMP": str(u / "AppData/Local/Temp"), "TMP": str(u / "AppData/Local/Temp")}
shutil.copytree(c / NAME, u / "Downloads" / NAME); ke = u / "Downloads" / NAME / f"{NAME}.exe"; run("한글 이름, 다운로드 폴더", ke, env)
r = subprocess.run([str(ke), "--selftest", "C:/try/r.txt"], env={**os.environ, **env}); print("한글 이름 selftest", r.returncode, Path("C:/try/r.txt").read_text(encoding="utf-8")[-1500:])
r = subprocess.run(["cmd", "/c", "Install.cmd"], cwd=u / "Downloads" / NAME, input="\n", capture_output=True, text=True, errors="replace", env={**os.environ, **env}); print("한글 이름 설치:", (r.stdout + r.stderr)[-900:], list((u / "AppData/Roaming/Microsoft/Windows/Start Menu/Programs").iterdir()))
if (u / "AppData/Local/Programs" / NAME).exists(): run("한글 이름, 설치", u / "AppData/Local/Programs" / NAME / f"{NAME}.exe", env)
# 8. 압축을 안 풀고 켠 것처럼 exe만
x = W / "alone"; x.mkdir(); shutil.copy(c / NAME / f"{NAME}.exe", x); run("exe만 있음", x / f"{NAME}.exe", sec=8)
# 9. WebView2가 없는 PC
k = r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
try:
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, k, 0, winreg.KEY_ALL_ACCESS) as h: v = winreg.QueryValueEx(h, "pv")[0]; print("WebView2", v); winreg.SetValueEx(h, "pv", 0, winreg.REG_SZ, "0")
    run("WebView2 없음", c / NAME / f"{NAME}.exe", sec=20)
    subprocess.run([sys.executable, "-c", "1"])
except OSError as e: print("WebView2 키:", e)
