"""Karly 노래방 확인 창: 내 목소리가 내 귀에 얼마나 늦게 들리는지 재고, 에코를 넣어 들려줌.
마이크는 버튼을 누른 동안에만 켜짐. 소리는 메모리에만 있고 저장하거나 보내지 않음. 인터넷을 쓰지 않음. 닫으면 임시 폴더까지 지움."""
from __future__ import annotations

import json
import os
import platform
import queue
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
KEY = secrets.token_urlsafe(16)
WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
BUNDLE = "com.karly.karaokecheck"
NAMES = {"fast": "빠른 길", "raw": "빠른 길, 마이크 소리 그대로", "alone": "혼자 쓰는 길", "old": "지금 앱이 쓰는 길"}
BT = re.compile(r"bluetooth|블루투스|airpods|에어팟|buds|버즈|hands-?free|wireless|\bbt\b|wh-\d|wf-\d|le audio", re.I)
SPK = re.compile(r"speaker|스피커|monitor|모니터|display|hdmi|nvidia|tv\b", re.I)
HEAD = re.compile(r"head|헤드|earphone|이어폰|ear ", re.I)


def kind_of(name: str) -> str:
    return "bt" if BT.search(name) else "head" if HEAD.search(name) else "speaker" if SPK.search(name) else "head"


class Hand:
    """소리 장치를 만지는 스레드 하나. 윈도우의 소리 창구(WASAPI)는 연 스레드에서 닫는 게 안전함."""

    def __init__(self):
        self.q: queue.Queue = queue.Queue()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        if WIN:
            import ctypes
            ctypes.windll.ole32.CoInitializeEx(None, 0)
        while True:
            fn, box, done = self.q.get()
            try:
                box.append(fn())
            except Exception as e:
                box.append(e)
            done.set()

    def do(self, fn, wait: float | None = None):
        """시키고 기다림. wait가 0이면 안 기다림."""
        box, done = [], threading.Event()
        self.q.put((fn, box, done))
        if wait != 0 and done.wait(wait) and isinstance(box[0], Exception):
            raise box[0]
        return box[0] if box else None


class Check:
    def __init__(self, sd=None):
        self.sd, self.err = sd, ""
        self.hand = Hand()
        import numpy                                           # 큰 부품은 여기서 먼저 읽어 둠
        assert numpy
        if sd is None:
            def load():
                import sounddevice                             # 읽으면서 장치를 처음 봄
                return sounddevice
            try:
                self.sd = self.hand.do(load, 20)
            except Exception as e:
                self.err = f"소리 부품을 못 열었어요: {type(e).__name__} {e}"
        import voice
        self.voice = voice
        self.live, self.lock, self.job = None, threading.RLock(), False
        self.stop_now = False
        self.s = {"phase": "idle", "step": "", "at": 0, "of": 0, "rows": [], "best": None, "note": "", "dry": True, "echo": 48, "mic_level": 72, "kind": "", "small": None, "level": 0, "guard": 0}
        self.look()

    # ---- 장치
    def look(self) -> None:
        self.hand.do(self._look, 15)

    def _look(self) -> None:
        self.mics, self.outs, self.pick, self.go = [], [], {"mic": None, "out": None}, None
        if not self.sd:
            return
        sd = self.sd
        try:
            sd._terminate(); sd._initialize()                  # 새로 꽂은 것도 보이게
        except Exception:
            pass
        try:
            self.go = self.voice.ways(sd)
            host = self.go[0][1] if self.go else None
            for d in sd.query_devices():
                if host is None or d["hostapi"] == host:
                    if d["max_input_channels"] > 0:
                        self.mics.append({"id": d["index"], "name": d["name"], "kind": "bt" if BT.search(d["name"]) else ""})
                    if d["max_output_channels"] > 0:
                        self.outs.append({"id": d["index"], "name": d["name"], "kind": kind_of(d["name"])})
            h = sd.query_hostapis(host if host is not None else sd.default.hostapi if isinstance(sd.default.hostapi, int) and sd.default.hostapi >= 0 else 0)
            mic, out = h["default_input_device"], h["default_output_device"]
            self.pick["mic"] = mic if any(m["id"] == mic for m in self.mics) else self.mics[0]["id"] if self.mics else None
            self.pick["out"] = out if any(m["id"] == out for m in self.outs) else self.outs[0]["id"] if self.outs else None
        except Exception as e:
            self.err = f"장치를 못 봤어요: {type(e).__name__} {e}"
        self._kind()

    def _name(self, what: str) -> str:
        return next((m["name"] for m in (self.mics if what == "mic" else self.outs) if m["id"] == self.pick[what]), "")

    def _kind(self) -> None:
        self.s["kind"] = next((m["kind"] for m in self.outs if m["id"] == self.pick["out"]), "")

    def _twin(self, what: str) -> int | None:
        """같은 장치의 옛 길(MME) 번호. 이름이 31자에서 잘려 있음."""
        sd, name = self.sd, self._name(what)
        i = [h["name"] for h in sd.query_hostapis()].index("MME")
        side = "max_input_channels" if what == "mic" else "max_output_channels"
        return next((d["index"] for d in sd.query_devices() if d["hostapi"] == i and d[side] > 0 and d["name"].strip() and name.startswith(d["name"].strip()[:31])), None)

    # ---- 재기
    def measure(self) -> None:
        with self.lock:
            if self.job or self.s["phase"] != "idle":
                return
            self.s.update(phase="measure", rows=[], best=None, note="", at=0, of=len(self.go or []))
            self.stop_now = False
            self.job = True
            self.hand.do(self._measure, 0)

    def _measure(self) -> None:
        rows = []
        try:
            for n, (key, host, how) in enumerate(self.go or []):
                if self.stop_now:
                    break
                self.s.update(step=NAMES[key], at=n)
                r = {"key": key, "name": NAMES[key]}
                try:
                    mic, out = (self._twin("mic"), self._twin("out")) if how.get("old") else (self.pick["mic"], self.pick["out"])
                    if mic is None or out is None:
                        raise OSError("같은 장치를 못 찾음")
                    with self.voice.Live(self.sd, mic, out, how, speaker=False) as L:
                        r.update(L.measure(5, 0.45, lambda: self.stop_now))
                        r["silent"] = not bool(L.v.ring.b.any())
                except Exception as e:
                    r["error"] = f"{type(e).__name__}: {e}"[:300]
                rows.append(r)
                self.s["rows"] = list(rows)
                time.sleep(0.25)
            if WIN:
                self.s["small"] = small_period()
        finally:
            good = [r for r in rows if r.get("ms") is not None and r["key"] in ("fast", "raw")]
            best = min(good, key=lambda r: r["ms"] + (3 if r["key"] == "raw" else 0)) if good else None
            self.s["best"] = best
            if not self.stop_now:
                self.s["note"] = self._why(rows) if not best else ""
            self.job = False
            self.s.update(phase="idle", step="")

    def _why(self, rows: list) -> str:
        """왜 못 쟀는지, 다음에 할 것 하나."""
        if not self.pick["mic"] and self.pick["mic"] != 0:
            return "마이크를 못 찾았어요. 마이크를 꽂고 '장치 다시 보기'를 눌러 주세요."
        mine = [r for r in rows if r["key"] in ("fast", "raw")]
        if mine and all(r.get("error") for r in mine) or (mine and all(r.get("silent", True) for r in mine)):
            return ("마이크 소리가 안 들어와요. 윈도우 설정 → 개인 정보 및 보안 → 마이크에서 '데스크톱 앱이 마이크에 액세스하도록 허용'이 켜져 있는지 봐 주세요." if WIN else
                    "마이크 소리가 안 들어와요. 시스템 설정 → 개인정보 보호 및 보안 → 마이크에서 이 창을 켜 주세요.")
        return "'딱' 소리가 마이크에 안 들렸어요. 마이크를 소리 나는 곳에 바짝 대고, 소리를 조금 키워서 다시 재 주세요."

    # ---- 듣기
    def sing(self, on: bool) -> None:
        with self.lock:
            if not on:
                L, self.live = self.live, None
                if L:
                    self.hand.do(L.close, 5)
                if self.s["phase"] == "live":
                    self.s["phase"] = "idle"
                self.s["level"] = 0
                return
            if self.job or self.live:
                return
            best = self.s["best"]
            how = next((h for k, _, h in self.go or [] if k == (best or {}).get("key", "fast")), {})
            self.s["note"] = ""

            def begin():
                L = self.voice.Live(self.sd, self.pick["mic"], self.pick["out"], how, speaker=self.s["kind"] == "speaker")
                self.tune(L)
                return L.__enter__()
            try:
                self.live = self.hand.do(begin, 10)
                if self.live is None:
                    raise OSError("장치가 대답을 안 함")
                self.s["phase"] = "live"
            except Exception as e:
                self.live = None
                self.s["note"] = self._why([{"key": "fast", "error": str(e)}]) + f" ({type(e).__name__})"

    def tune(self, L=None) -> None:
        L = L or self.live
        v = L and L.v
        if v:
            v.dry = 0.95 if self.s["dry"] else 0.0
            v.wet = (self.s["echo"] / 100) ** 1.3 * 1.15
            v.level = (self.s["mic_level"] / 72) ** 2

    def do(self, a: dict) -> None:
        act = a.get("act")
        if act == "measure": self.measure()
        elif act == "stop": self.stop_now = True
        elif act == "sing": self.sing(bool(a.get("on")))
        elif act == "look" and self.s["phase"] == "idle": self.look()
        elif act == "pick" and self.s["phase"] == "idle" and a.get("what") in self.pick:
            if any(m["id"] == a.get("id") for m in (self.mics if a["what"] == "mic" else self.outs)):
                self.pick[a["what"]] = a["id"]
                self.s.update(best=None, rows=[], note="")
                self._kind()
        elif act == "set":
            for k in ("echo", "mic_level"):
                if isinstance(a.get(k), (int, float)): self.s[k] = max(0, min(100, float(a[k])))
            if isinstance(a.get("dry"), bool): self.s["dry"] = a["dry"]
            if a.get("kind") in ("head", "bt", "speaker"):
                self.s["kind"] = a["kind"]
                if self.live: self.live.v.speaker = a["kind"] == "speaker"
            self.tune()

    def state(self) -> dict:
        L = self.live
        if L:
            if not L.alive:
                self.sing(False)
                self.s["note"] = "장치가 빠지거나 바뀌어서 멈췄어요. '장치 다시 보기'를 눌러 주세요."
            else:
                self.s["level"], self.s["guard"] = round(min(1.0, L.v.mic), 3), L.v.guard.hits
        return {**self.s, "mics": self.mics, "outs": self.outs, "pick": self.pick, "err": self.err, "win": WIN, "text": self.text()}

    def text(self) -> str:
        """보내 줄 글. 장치 이름과 숫자뿐."""
        s = self.s
        if not s["rows"]:
            return ""
        out = [f"노래방 확인 창 · {platform.system()} {platform.release()} {platform.version() if WIN else platform.mac_ver()[0]}",
               f"마이크: {self._name('mic')}", f"듣는 곳: {self._name('out')} ({ {'head': '선 있는 헤드셋', 'bt': '블루투스', 'speaker': '스피커'}.get(s['kind'], '?')})"]
        for r in s["rows"]:
            if r.get("error"):
                out.append(f"{r['name']}: 안 됨 ({r['error']})")
            else:
                out.append(f"{r['name']}: " + (f"{r['ms']}ms ({r['from']}~{r['to']})" if r["ms"] is not None else "안 들림") +
                           f", {r['heard']}/{r['of']}번, 장치 말 {r['says_in']}+{r['says_out']}, {r['rate_in']}→{r['rate_out']}, 끊김 {r['gaps']}, 셈 {r['block_us']}us(최대 {r['worst_us']})")
        if s["small"]:
            out.append(f"가장 작은 조각: 스피커 {s['small'][0]}, 마이크 {s['small'][1]}")
        return "\n".join(out)

    def close(self) -> None:
        self.stop_now = True
        self.sing(False)
        until = time.monotonic() + 3
        while self.job and time.monotonic() < until:
            time.sleep(0.05)


# -------------------------------------------------------------------- 윈도우가 받아 주는 가장 작은 조각(더 줄일 수 있는지). 따로 뗀 프로그램에서 물어봄
def small_period():
    f = Path(tempfile.gettempdir()) / f"karly-period-{secrets.token_hex(4)}.txt"
    try:
        subprocess.run([sys.executable, *([] if getattr(sys, "frozen", False) else [__file__]), "--period", str(f)], timeout=20, creationflags=0x08000000)
        d = json.loads(f.read_text(encoding="utf-8"))
        return d if isinstance(d, list) and len(d) == 2 else None
    except Exception:
        return None
    finally:
        f.unlink(missing_ok=True)


def ask_period() -> list:
    import ctypes as C
    from ctypes import wintypes as W
    class G(C.Structure):
        _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", C.c_ubyte * 8)]
    ole = C.OleDLL("ole32")
    def guid(t): g = G(); ole.CLSIDFromString(C.c_wchar_p(t), C.byref(g)); return g
    def call(p, n, *a): return C.WINFUNCTYPE(C.HRESULT, C.c_void_p, *[type(x) for x in a])(C.cast(C.cast(p, C.POINTER(C.c_void_p))[0], C.POINTER(C.c_void_p))[n])(p, *a)
    ref = lambda x: C.cast(C.byref(x), C.c_void_p)
    ole.CoInitializeEx(None, 0)
    en = C.c_void_p()
    ole.CoCreateInstance(C.byref(guid("{BCDE0395-E52F-467C-8E3D-C4579291692E}")), None, 23, C.byref(guid("{A95664D2-9614-4F35-A746-DE8DB63617E6}")), C.byref(en))
    out = []
    for flow in (0, 1):
        try:
            dev, cl, fmt, iid = C.c_void_p(), C.c_void_p(), C.c_void_p(), guid("{7ED4EE07-8E67-4CD4-8C1A-2B7A5987AD42}")
            call(en, 4, C.c_int(flow), C.c_int(0), ref(dev))                        # GetDefaultAudioEndpoint
            call(dev, 3, ref(iid), C.c_uint(23), C.c_void_p(), ref(cl))             # Activate(IAudioClient3)
            call(cl, 8, ref(fmt))                                                   # GetMixFormat
            n = [C.c_uint32() for _ in range(4)]
            call(cl, 18, fmt, *[ref(x) for x in n])                                 # GetSharedModeEnginePeriod: 보통, 단위, 가장 작은, 가장 큰
            out.append(f"{n[2].value}/{n[0].value} ({C.cast(fmt, C.POINTER(C.c_uint32))[1]}Hz)")
        except OSError as e:
            out.append(f"모름({hex(e.winerror & 0xFFFFFFFF) if getattr(e, 'winerror', None) else e})")
    return out


# -------------------------------------------------------------------- 창
def serve(check: Check, page: str, robot: bool = False):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def out(self, code, body, kind="application/json"):
            b = body.encode()
            self.send_response(code)
            for k, v in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(b))), ("Cache-Control", "no-store"),
                         ("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'" + (" 'unsafe-eval'" if robot else "") + "; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(b)

        def ok(self):
            return f"k={KEY}" in self.path.partition("?")[2].split("&") and self.headers.get("Host", "").startswith("127.0.0.1:")

        def do_GET(self):
            if not self.ok(): return self.out(403, "{}")
            p = self.path.partition("?")[0]
            if p == "/": return self.out(200, page, "text/html")
            if p == "/state": return self.out(200, json.dumps(check.state(), ensure_ascii=False))
            self.out(404, "{}")

        def do_POST(self):
            b = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 5000))
            if not self.ok() or self.path.partition("?")[0] != "/do": return self.out(403, "{}")
            try: check.do(json.loads(b))
            except Exception as e: check.s["note"] = f"안 됐어요: {type(e).__name__} {e}"
            self.out(200, json.dumps(check.state(), ensure_ascii=False))

        def log_message(self, *a): pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    s.daemon_threads = True
    s.handle_error = lambda *a: None
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_port}/?k={KEY}"


def places() -> list:
    """Mac이 이 창 때문에 만들 수 있는 자리(이 창의 이름표가 붙은 것만)."""
    lib = Path.home() / "Library"
    return [lib / d / (BUNDLE + x) for d, x in (("WebKit", ""), ("Caches", ""), ("HTTPStorages", ""), ("HTTPStorages", ".binarycookies"), ("Saved Application State", ".savedState"), ("Preferences", ".plist"))]


def sweep(pid: int, tmp: Path) -> None:
    """Mac에서는 창을 닫으면 프로그램이 그 자리에서 끝나 버려 치울 틈이 없음. 그래서 처음에 따로 하나 더 켜 두고, 창이 끝나면 치움.
    치우는 것은 셋뿐: 우리가 만든 이름의 임시 폴더, 이 창에 준 마이크 허락, 이 창의 이름표가 붙은 폴더."""
    while True:
        try:
            os.kill(pid, 0)
        except OSError:
            break
        time.sleep(0.3)
    if tmp.name.startswith("karly-karaoke-") and tmp.parent.resolve() == Path(tempfile.gettempdir()).resolve() and tmp.is_dir() and not tmp.is_symlink():
        shutil.rmtree(tmp, ignore_errors=True)
    if getattr(sys, "frozen", False):
        subprocess.run(["/usr/bin/tccutil", "reset", "Microphone", BUNDLE], capture_output=True)
        t = Path(tempfile.gettempdir()).resolve()                 # Mac이 창마다 만들어 주는 임시 자리(T)와 캐시 자리(C)
        mine = [p for d in (t, t.parent / "C") if d.is_dir() for p in d.iterdir() if p.name == BUNDLE or p.name.endswith("+" + BUNDLE)]
        for p in places() + mine:
            if BUNDLE in p.name and p.exists() and not p.is_symlink():
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink(missing_ok=True)


def main() -> None:
    if "--sweep" in sys.argv:
        i = sys.argv.index("--sweep")
        return sweep(int(sys.argv[i + 1]), Path(sys.argv[i + 2]))
    if "--period" in sys.argv:
        Path(sys.argv[sys.argv.index("--period") + 1]).write_text(json.dumps(ask_period()), encoding="utf-8")
        return
    auto = sys.argv[sys.argv.index("--auto") + 1] if "--auto" in sys.argv else ""
    check = Check()
    srv, url = serve(check, (HERE / "page.html").read_text(encoding="utf-8"), bool(auto))
    import webview
    tmp = tempfile.mkdtemp(prefix="karly-karaoke-")
    if MAC:
        subprocess.Popen([sys.executable, *([] if getattr(sys, "frozen", False) else [__file__]), "--sweep", str(os.getpid()), tmp],
                         start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        tall = min(860, webview.screens[0].height - 90)
    except Exception:
        tall = 700
    w = webview.create_window("Karly 노래방 확인 창", url, width=560, height=max(560, tall), min_size=(460, 560), background_color="#0e0e12")
    w.events.closing += lambda: check.close()

    def robot() -> None:                                    # 묶은 뒤의 시험에서만: 단추를 차례로 눌러 봄
        got = {"start": check.state()}
        try:
            time.sleep(4)
            got["title"] = w.evaluate_js("document.querySelector('h1').textContent + '|' + document.getElementById('go').textContent")
            w.evaluate_js("document.getElementById('go').click()"); time.sleep(1.5)
            for _ in range(80):
                if check.s["phase"] == "idle": break
                time.sleep(0.5)
            got["measured"] = check.state(); time.sleep(1)
            got["shown"] = w.evaluate_js("document.body.innerText")
            w.evaluate_js("document.getElementById('hear').click()"); time.sleep(3)
            got["live"] = check.state()
            if check.live:
                v = check.live.v; got["voice"] = {"calls": v.calls, "us": round(v.took / max(1, v.calls) * 1e6), "worst_us": round(v.worst * 1e6), "gaps": v.ring.gaps, "margin": v.ring.margin}
            w.evaluate_js("document.getElementById('hear').click()"); time.sleep(1)
            got["after"] = check.state()["phase"]
        except Exception as e:
            got["fail"] = f"{type(e).__name__} {e}"
        Path(auto).write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(1)
        w.destroy()

    webview.start(robot if auto else None, private_mode=True, storage_path=tmp)
    check.close()
    srv.shutdown()
    for _ in range(25):                                     # 창의 부품이 파일을 놓을 때까지
        shutil.rmtree(tmp, ignore_errors=True)
        if not os.path.exists(tmp): break
        time.sleep(0.2)


if __name__ == "__main__":
    main()
