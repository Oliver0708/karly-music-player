"""앱 아이콘 만들기: 레코드 판과 소리 막대, 색 세 가지. 모양을 숫자로 적어 두고 작은 크기는 따로 그림(홈을 줄이고 막대를 점에 딱 맞춤).
   python packaging/make_icon.py            → packaging/icon.icns(Mac 앱), karly_app/ui/icon-이름.ico(윈도우), karly_app/ui/dock-이름.icns(Mac 독)
   python packaging/make_icon.py 폴더       → 그 폴더에 크기마다 PNG도(눈으로 볼 때)
고칠 때만 돌리면 됩니다. 앱을 묶을 때는 만들어 둔 파일을 씁니다. 처음 그림은 violet.
"""
import struct
import sys
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
rgb = lambda s: np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)], float)
DARK, PINK, VIOLET = (rgb("2A2540"), rgb("0F0E16")), (rgb("FF9CCB"), rgb("8B6CF6")), (rgb("C4A9FF"), rgb("6E63F2"))
COLORS = {"violet": (DARK, VIOLET), "pink": (DARK, PINK), "bright": (PINK, PINK)}      # (바탕, 가운데). 설정 app_icon의 이름

# 512칸 기준: 판의 반지름, 홈의 반지름들과 굵기, 빛, 가운데의 반지름, 막대(x, 너비, 높이)와 끝이 둥근지
BIG = dict(disc=212, rings=(194, 174, 154), ring=5, shine=True, label=132, bars=[(256 + x * 1.082, 23, 2 * h * 1.082 + 23) for x, h in ((-54, 24), (-18, 60), (18, 42), (54, 24))], soft=True)


def small(n, disc, rings, label, w, gap, tall):
    """작은 크기는 점 단위로 적음. 막대는 점 하나도 안 걸치게 가운데에 놓음."""
    s, wide = 512 / n, len(tall) * w + (len(tall) - 1) * gap
    return dict(disc=disc * s, rings=[r * s for r in rings], ring=.7 * s, shine=n >= 32, label=label * s, soft=n >= 40,
                bars=[((n / 2 - wide / 2 + w / 2 + i * (w + gap)) * s, w * s, h * s) for i, h in enumerate(tall)])


SMALL = {
    16: small(16, 7.6, (), 5.9, 2, 1, (4, 8, 6)),
    20: small(20, 9.2, (), 7, 2, 1, (4, 10, 6)),
    24: small(24, 10.8, (), 8.4, 2, 2, (4, 10, 8, 4)),
    32: small(32, 13.8, (11.9,), 10, 2, 2, (4, 12, 8, 4)),
    40: small(40, 17, (15.2, 13.2), 11.2, 2, 2, (6, 14, 10, 6)),
    48: small(48, 20.2, (18.2, 15.8), 13, 2, 2, (6, 16, 12, 6)),
    64: small(64, 26.6, (24.2, 21.8, 19.4), 16.6, 3, 2, (9, 19, 13, 9)),
}


def rounded(x, y, cx, cy, w, h, r):
    qx, qy = np.abs(x - cx) - (w - r), np.abs(y - cy) - (h - r)
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) <= r


def draw(n, d, color, box=(0, 512, 112), scale=1.0, shadow=False):
    """n점 그림(RGBA). box: 바탕의 왼쪽, 오른쪽, 모서리. scale: 그림 안에서 차지하는 크기(Mac은 둘레를 비움)."""
    fine = 4 if n >= 256 else 8                      # 한 점을 가로세로 이만큼 나눠 그림(가장자리를 매끈하게)
    m = n * fine
    at = ((np.arange(m) + .5) * 512 / m - 256) / scale + 256
    x, y = np.meshgrid(at, at)
    lo, hi, r = box
    far = np.hypot(x - 256, y - 256)
    mean = lambda a: a.reshape(n, fine, n, fine, -1).mean((1, 3))
    fade = lambda pair, a, b: (lambda t: pair[0] * (1 - t) + pair[1] * t)(np.clip((x + y - 2 * a) / (2 * (b - a)), 0, 1)[..., None])
    img = fade(color[0], lo, hi)

    def put(where, ink, share=1.0):
        img[where] = img[where] * (1 - share) + (ink[where] if getattr(ink, "ndim", 1) == 3 else ink) * share
    put(far <= d["disc"], rgb("0A0A10"))
    for q in d["rings"]:
        put(np.abs(far - q) <= d["ring"] / 2, rgb("FFFFFF"), .13)
    if d["shine"]:                                   # 판에 비친 빛 두 줄기
        turn = np.degrees(np.arctan2(y - 256, x - 256)) % 180
        put((far <= d["disc"]) & (turn >= 49.4) & (turn <= 73), rgb("FFFFFF"), .10)
    put(far <= d["label"], fade(color[1], 256 - d["label"], 256 + d["label"]))
    for bx, w, h in d["bars"]:
        put(rounded(x, y, bx, 256, w / 2, h / 2, w / 2 if d["soft"] else 0), rgb("FFFFFF"))
    inside = rounded(x, y, (lo + hi) / 2, (lo + hi) / 2, (hi - lo) / 2, (hi - lo) / 2, r).astype(float)[..., None]
    a_box = mean(inside)[..., 0]
    out = np.divide(mean(img * inside), a_box[..., None], out=np.zeros((n, n, 3)), where=a_box[..., None] > 0)
    alpha = a_box
    if shadow:                                       # Mac 아이콘이 다 가진 옅은 그림자
        s = np.roll(a_box, max(1, round(n * .012)), 0)
        w = max(1, round(n * .016))
        core = np.exp(-(np.arange(-2 * w, 2 * w + 1) / w) ** 2 / 2)
        core /= core.sum()
        for ax in (0, 1):
            s = np.apply_along_axis(lambda v: np.convolve(v, core, "same"), ax, s)
        alpha = a_box + s * .28 * (1 - a_box)
        out = out * np.divide(a_box, alpha, out=np.zeros_like(alpha), where=alpha > 0)[..., None]
    return np.dstack([out, alpha * 255]).round().clip(0, 255).astype(np.uint8)


def png(img):
    h, w = img.shape[:2]
    raw = b"".join(b"\0" + row.tobytes() for row in img)
    part = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) + part(b"IDAT", zlib.compress(raw, 9)) + part(b"IEND", b"")


def bmp(img):
    """ico 안의 작은 그림: 윈도우의 옛 창 부품도 읽는 모양."""
    n = img.shape[0]
    mask = np.packbits(img[::-1, :, 3] == 0, axis=1)
    mask = np.pad(mask, ((0, 0), (0, -mask.shape[1] % 4)))
    return struct.pack("<IiiHHIIiiII", 40, n, n * 2, 1, 32, 0, n * n * 4 + mask.size, 0, 0, 0, 0) + img[::-1][..., [2, 1, 0, 3]].tobytes() + mask.tobytes()


def ico(imgs):
    out, body, at = struct.pack("<HHH", 0, 1, len(imgs)), b"", 6 + 16 * len(imgs)
    for img in imgs:
        n = img.shape[0]
        data = png(img) if n >= 128 else bmp(img)
        out += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), at + len(body))
        body += data
    return out + body


def argb(img):
    """icns 안의 16점, 32점: PNG로 넣으면 앱 아이콘에서 깨지는 macOS가 있어서 iconutil과 같은 모양으로(A, R, G, B 순서, 되풀이는 줄임)."""
    out = b"ARGB"
    for c in (3, 0, 1, 2):
        v, i, plain = img[..., c].tobytes(), 0, b""
        while i < len(v):
            n = 1
            while i + n < len(v) and n < 130 and v[i + n] == v[i]:
                n += 1
            if n < 3:
                plain, i = plain + v[i:i + 1], i + 1
            if plain and (n >= 3 or len(plain) == 128 or i == len(v)):
                out, plain = out + bytes([len(plain) - 1]) + plain, b""
            if n >= 3:
                out, i = out + bytes([n + 125, v[i]]), i + n
    return out


def icns(at, only=None):
    kinds = {"ic04": 16, "ic05": 32, "ic11": 32, "ic12": 64, "ic07": 128, "ic13": 256, "ic08": 256, "ic14": 512, "ic09": 512, "ic10": 1024}
    body = b"".join(k.encode() + struct.pack(">I", 8 + len(d)) + d for k, d in ((k, (argb if k in ("ic04", "ic05") else png)(at(n))) for k, n in kinds.items() if not only or k in only))
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


def win(n, name):
    return draw(n, SMALL.get(n) or BIG, COLORS[name])


def mac(n, name):
    """Mac 아이콘의 정해진 틀: 1024점 가운데 824점만 채움. 16점은 너무 작아서 틀보다 조금 크게."""
    if n == 16:
        return draw(n, SMALL[16], COLORS[name], (32, 480, 100))
    return draw(n, SMALL[32] if n == 32 else BIG, COLORS[name], (0, 512, 115), 824 / 1024, n >= 64)


if __name__ == "__main__":
    ui = HERE.parent / "karly_app" / "ui"
    for name in COLORS:
        (ui / f"icon-{name}.ico").write_bytes(ico([win(n, name) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)]))
        if name == "violet":                         # 앱에 박히는 그림. 나머지는 켜져 있는 동안 독에만
            (HERE / "icon.icns").write_bytes(icns(lambda n: mac(n, name)))
        else:
            (ui / f"dock-{name}.icns").write_bytes(icns(lambda n: mac(n, name), ("ic07", "ic13", "ic14")))
        if sys.argv[1:]:
            to = Path(sys.argv[1])
            to.mkdir(parents=True, exist_ok=True)
            for n in (16, 20, 24, 32, 40, 48, 64, 128, 256):
                (to / f"{name}{n}.png").write_bytes(png(win(n, name)))
            for n in (16, 32, 64, 128, 256, 512):
                (to / f"mac-{name}{n}.png").write_bytes(png(mac(n, name)))
