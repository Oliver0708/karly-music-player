"""앱 아이콘 파일: 크기가 다 들어 있고, 묶는 스크립트와 창이 같은 파일을 씀."""
import struct
from pathlib import Path
R = Path(__file__).resolve().parent.parent


def check(n, ok, d=""): print("통과" if ok else "실패", n, "" if ok else d, flush=True); assert ok, d


PICS = ("violet", "pink", "bright"); whole = set()
for name in PICS:
    b = (R / f"karly_app/ui/icon-{name}.ico").read_bytes(); whole.add(b); kind, count = struct.unpack("<HH", b[2:6]); rows = [struct.unpack("<BBBBHHII", b[6 + 16 * i:22 + 16 * i]) for i in range(count)]
    check(f"윈도우 {name}: 16부터 256까지", kind == 1 and [r[0] or 256 for r in rows] == [16, 20, 24, 32, 40, 48, 64, 128, 256], rows)
    check(f"윈도우 {name}: 자리와 길이가 맞음", rows[0][7] == 6 + 16 * count and all(a[7] + a[6] == c[7] for a, c in zip(rows, rows[1:])) and rows[-1][7] + rows[-1][6] == len(b)); bad = []
    for r in rows:
        d, n = b[r[7]:r[7] + r[6]], r[0] or 256
        if n >= 128: ok = d[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", d[16:24]) == (n, n)
        else: ok = struct.unpack("<IiiHH", d[:16]) == (40, n, n * 2, 1, 32) and len(d) == 40 + n * n * 4 + n * ((n + 31) // 32 * 4) and d[40 + (n * (n // 2) + n // 2) * 4 + 3] == 255 and d[43] < 40      # 가운데는 꽉 차고 모서리는 비침
        if not ok: bad.append(n)
    check(f"윈도우 {name}: 그림마다 모양이 맞음", not bad, bad)
check("세 그림이 다 다르고, 설정과 화면이 같은 이름을 씀", len(whole) == 3 and str(PICS) in (R / "karly_app/core.py").read_text(encoding="utf-8").replace("'", '"').replace('("violet"', '("violet"').replace('"', "'") and all(f'data-v="{n}"' in (R / "karly_app/ui/index.html").read_text(encoding="utf-8") for n in PICS))
m = (R / "packaging/icon.icns").read_bytes(); at, got = 8, {}
def size(d):                                          # PNG는 적힌 너비, ARGB는 풀어 본 점의 수
    if d[:4] != b"ARGB": return struct.unpack(">I", d[16:20])[0]
    i, n = 4, 0
    while i < len(d): n, i = (n + d[i] + 1, i + d[i] + 2) if d[i] < 128 else (n + d[i] - 125, i + 2)
    assert i == len(d) and n % 4 == 0; return round((n / 4) ** .5) if int((n / 4) ** .5) ** 2 == n // 4 else -n


while at < len(m): k, n = m[at:at + 4].decode(), struct.unpack(">I", m[at + 4:at + 8])[0]; got[k] = size(m[at + 8:at + n]); at += n
check("Mac: 길이가 맞고 크기가 다 있음", m[:4] == b"icns" and struct.unpack(">I", m[4:8])[0] == len(m) == at and got == {"ic04": 16, "ic05": 32, "ic11": 32, "ic12": 64, "ic07": 128, "ic13": 256, "ic08": 256, "ic14": 512, "ic09": 512, "ic10": 1024}, got)
for name in PICS[1:]:
    m = (R / f"karly_app/ui/dock-{name}.icns").read_bytes(); at, got = 8, []
    while at < len(m): n = struct.unpack(">I", m[at + 4:at + 8])[0]; got.append(size(m[at + 8:at + n])); at += n
    check(f"Mac 독 {name}", m[:4] == b"icns" and struct.unpack(">I", m[4:8])[0] == len(m) == at and got == [128, 256, 512], got)
check("묶을 때 씀", '--icon "$HERE/icon.icns"' in (R / "packaging/build_mac.sh").read_text(encoding="utf-8") and '--icon "$Root\\karly_app\\ui\\icon-violet.ico"' in (R / "packaging/build_windows.ps1").read_text(encoding="utf-8-sig"))
print("모두 통과")
