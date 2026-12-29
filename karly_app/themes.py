"""내 테마: 배경, 포인트 색, 재생 화면 모양, 앱 아이콘과 세밀하게의 모습을 이름 붙여 저장하고, 짧은 코드로 나눔.

설정 폴더의 themes.json 하나에 12개까지. 사진 배경이면 그 사진을 theme-번호.jpg로 한 장 더 둠. 앱을 지울 때 폴더째 없어짐.
글자 크기, 줄 간격, 움직임, 메뉴 순서는 안 들어감: 그 사람의 눈과 손에 맞춘 것이라 테마가 바꾸면 안 됨.
코드(THEME1-…)는 남이 만든 글이므로 정해진 칸의 숫자만 읽고, 하나라도 이상하면 통째로 버림. 사진은 코드에 안 들어감.
사진까지 나누려면 테마 파일(.marutheme): 같은 코드와 사진 한 장을 담은 것. 이것도 남이 만든 것으로 보고 읽음(open_file).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import unicodedata
from pathlib import Path

from . import paths

log = logging.getLogger("karly.themes")
KEEP = 12
FILE, BACK, DROPPED = "themes.json", "theme-back.jpg", "theme-dropped.jpg"
HEAD = "THEME1-"
ABC = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789"      # 헷갈리는 0 O 1 l I 를 뺀 57자
SHAPE, ICON = ("record", "square", "cover"), ("violet", "pink", "bright")
SKY = ("dawn", "haze", "noon", "late", "blue", "lights", "night", "midnight", "small", "before")      # 하늘은 번호 하나로만. 더할 때는 맨 뒤에(번호가 밀리면 옛 코드가 다른 하늘이 됨)
VINYL, GROOVE, BARS, NB = ("", "accent", "cover"), ("heard", "fine", "wide", "smooth"), ("square", "round", "dots"), ("3", "4", "5")
LOOKS = ("r", "bw", "glow", "vinyl", "groove", "bars", "nb")            # 세밀하게(core.FINE)에서 테마에 들어가는 이름
FINE = (("corner", 10, 20), ("line", 2, 5), ("glow", 10, 15), ("disc", 0, 3), ("groove", 0, 3), ("bars", 0, 2), ("count", 0, 2))      # 코드에 적는 번호: (이름, 처음, 가장 큰)
PLAIN = {k: d for k, d, _ in FINE}
MAX = 200                                                                # 이보다 긴 글은 읽지도 않음
_HEX = re.compile(r"#[0-9a-fA-F]{6}")


class Bad(ValueError):
    pass


def name_ok(s: object, empty: str = "이름 없는 테마") -> str:
    """보이는 글자만, 24자까지. 글 방향을 뒤집거나 안 보이는 글자(Cf 등)는 뺌."""
    s = unicodedata.normalize("NFC", str(s)[:400])
    s = "".join(c for c in s if unicodedata.category(c)[0] in "LNPS" or unicodedata.category(c)[0] == "M" or c == " ")
    return " ".join(s.split())[:24].strip() or empty


def is_hex(c: object) -> bool:
    return isinstance(c, str) and bool(_HEX.fullmatch(c))


# -------------------------------------------------------------------- 모습(look): 설정에서 테마에 드는 것만
def look_of(s) -> dict:
    """지금 설정 → 모습. 고른 배경에 필요한 값만 적어서, 안 쓰는 색이 달라도 같은 모습으로 봄."""
    get, mode = s.get, s.get("bg_mode")
    out: dict = {"bg": mode if mode in ("color", "sky", "image") else "default", "accent": get("accent") if get("accent") == "cover" or is_hex(get("accent")) else "",
                 "shape": get("now_shape") if get("now_shape") in SHAPE else SHAPE[0], "icon": get("app_icon") if get("app_icon") in ICON else ICON[0], "fine": {k: v for k, v in (get("fine") or {}).items() if k in LOOKS}}
    if out["bg"] == "color":
        out["color"] = get("bg_color") if is_hex(get("bg_color")) else "#14141c"
    elif out["bg"] == "sky":
        out.update(sky=get("sky") if get("sky") in SKY else SKY[0], clock=bool(get("sky_clock")))
    elif out["bg"] == "image":
        out.update(shade=round(float(get("bg_shade") or 0.7), 2), blur=bool(get("bg_blur")), pic=str(get("bg_image") or ""))
    return {k: v.lower() if is_hex(v) else v for k, v in out.items()}


def settings_of(look: dict, now: dict) -> dict:
    """모습 → 바꿀 설정. 세밀하게에서 모습이 아닌 것(줄 간격, 빠르기, 도는 속도)은 지금 그대로."""
    ch = {"bg_mode": look["bg"], "accent": look["accent"], "now_shape": look["shape"], "app_icon": look["icon"], "fine": {**{k: v for k, v in (now or {}).items() if k not in LOOKS}, **look["fine"]}}
    if look["bg"] == "color":
        ch["bg_color"] = look["color"]
    elif look["bg"] == "sky":
        ch.update(sky=look["sky"], sky_clock=look["clock"])
    elif look["bg"] == "image":
        ch["bg_blur"] = look["blur"]
    return ch


START = look_of({})


def _tidy(row: object, fine_ok) -> dict:
    """저장된 테마 하나를 읽음. 손으로 고쳤거나 깨진 값은 처음 값으로. 못 쓸 것이면 예외."""
    k = row["look"]
    look = look_of({"bg_mode": k.get("bg"), "bg_color": k.get("color"), "sky": k.get("sky"), "sky_clock": k.get("clock") is True, "accent": k.get("accent"), "now_shape": k.get("shape"), "app_icon": k.get("icon"),
                    "bg_shade": k.get("shade") if isinstance(k.get("shade"), (int, float)) and 0 <= k["shade"] <= 1 else 0.7, "bg_blur": k.get("blur") is True, "bg_image": re.sub(r"\D", "", str(k.get("pic")))[:24], "fine": fine_ok(k.get("fine"))})
    if not re.fullmatch(r"[0-9a-f]{8}", str(row["id"])):
        raise ValueError
    return {"id": row["id"], "name": name_ok(row.get("name")), "look": look, "given": row.get("given") is True}


# -------------------------------------------------------------------- 코드
def _crc(b: bytes) -> int:
    c = 0xFFFF
    for x in b:
        c ^= x << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021 if c & 0x8000 else c << 1) & 0xFFFF
    return c


def _rgb(h: str) -> bytes:
    return bytes.fromhex(h[1:])


def _numbers(fine: dict) -> tuple[dict, str]:
    """세밀하게의 값 → 코드에 적는 번호. 10%와 0.5px 단위로 맞춤."""
    v = fine.get("vinyl", "")
    n = {"corner": round(fine.get("r", 100) / 10), "line": round(fine.get("bw", 1) * 2), "glow": round(fine.get("glow", 100) / 10), "disc": VINYL.index(v) if v in VINYL else 3,
         "groove": GROOVE.index(fine.get("groove", GROOVE[0])), "bars": BARS.index(fine.get("bars", BARS[0])), "count": NB.index(fine.get("nb", NB[0]))}
    return n, v.lower() if n["disc"] == 3 else ""


def make(name: str, look: dict, color: str = "") -> str:
    """모습 → 코드. 사진 배경이면 color(사진과 비슷한 색)를 대신 넣음."""
    sky, ac = look["sky"] if look["bg"] == "sky" else "", look["accent"]
    bg = look["color"] if look["bg"] == "color" else (color if is_hex(color) else "#14141c") if look["bg"] == "image" else ""
    n, disc = _numbers(look["fine"])
    flags = (16 if sky else 1 if bg else 0) | (0 if not ac else 2 if ac == "cover" else 4) | (8 if n != PLAIN else 0)
    body = bytes([flags, SHAPE.index(look["shape"]) | ICON.index(look["icon"]) << 2]) + (bytes([SKY.index(sky) | (16 if look.get("clock") else 0)]) if sky else _rgb(bg) if bg else b"") + (_rgb(ac) if flags & 4 else b"")
    if flags & 8:                                                        # 처음 값 그대로면 안 넣음: 코드가 짧게
        body += bytes([n["corner"] | n["bars"] << 5, n["line"] | n["groove"] << 3 | n["count"] << 5, n["glow"] | n["disc"] << 4]) + (_rgb(disc) if disc else b"")
    nm = name_ok(name).encode()
    body += bytes([len(nm)]) + nm
    v, out = int.from_bytes(b"\x01" + body + _crc(body).to_bytes(2, "big"), "big"), ""      # 맨 앞의 1: 앞쪽 0이 사라지지 않게
    while v:
        v, r = divmod(v, len(ABC))
        out = ABC[r] + out
    return HEAD + out


def read(text: object) -> tuple[str, dict]:
    """코드 → (이름, 모습). 모르는 비트, 범위 밖 번호, 남는 바이트가 하나라도 있으면 통째로 거절."""
    s = "".join(str(text)[:MAX * 2].split())
    if len(s) > MAX or not s.startswith("THEME"):
        raise Bad("테마 코드가 아니에요. THEME으로 시작하는 글을 통째로 붙여넣어 주세요.")
    if not s.startswith(HEAD):
        raise Bad("이 앱보다 새 버전에서 만든 코드예요. 앱을 업데이트한 뒤 다시 넣어 주세요.")
    cut, strange = Bad("코드가 잘렸거나 틀렸어요. 처음부터 끝까지 다시 복사해 주세요."), Bad("코드에 모르는 값이 있어서 쓰지 않았어요.")
    v = 0
    for c in s[len(HEAD):]:
        i = ABC.find(c)
        if i < 0:
            raise cut
        v = v * len(ABC) + i
    raw = v.to_bytes((v.bit_length() + 7) // 8, "big")
    if len(raw) < 6 or raw[0] != 1 or _crc(raw[1:-2]) != int.from_bytes(raw[-2:], "big"):
        raise cut
    b, at = raw[1:-2], 2
    f, k = b[0], b[1]
    if f > 29 or f & 6 == 6 or f & 17 == 17 or k >> 4 or k & 3 > 2 or k >> 2 > 2:
        raise strange

    def take(n: int) -> bytes:
        nonlocal at
        if at + n > len(b):
            raise cut
        at += n
        return b[at - n:at]

    look: dict = {"bg": "default"}
    if f & 16:
        n = take(1)[0]
        if n & 15 >= len(SKY) or n > 31:
            raise strange
        look = {"bg": "sky", "sky": SKY[n & 15], "clock": bool(n & 16)}
    elif f & 1:
        look = {"bg": "color", "color": "#" + take(3).hex()}
    look.update(accent="#" + take(3).hex() if f & 4 else "cover" if f & 2 else "", shape=SHAPE[k & 3], icon=ICON[k >> 2], fine={})
    if f & 8:
        x, y, z = take(3)
        n = {"corner": x & 31, "bars": x >> 5, "line": y & 7, "groove": y >> 3 & 3, "count": y >> 5, "glow": z & 15, "disc": z >> 4}
        if any(n[i] > top for i, _, top in FINE):
            raise strange
        full = {"r": n["corner"] * 10, "bw": n["line"] / 2, "glow": n["glow"] * 10, "vinyl": "#" + take(3).hex() if n["disc"] == 3 else VINYL[n["disc"]], "groove": GROOVE[n["groove"]], "bars": BARS[n["bars"]], "nb": NB[n["count"]]}
        look["fine"] = {i: x for i, x in full.items() if x != {"r": 100, "bw": 1, "glow": 100, "vinyl": "", "groove": GROOVE[0], "bars": BARS[0], "nb": NB[0]}[i]}
    try:
        nm = take(take(1)[0]).decode("utf-8")
    except UnicodeDecodeError:
        raise strange from None
    if at != len(b) or nm != name_ok(nm) or make(nm, look) != s:         # 한 테마는 한 코드로만: 다시 만들어 똑같아야 함
        raise strange
    return nm, look


# -------------------------------------------------------------------- 파일: 표시, 형식 번호, 흐림, 코드의 길이, 사진의 길이, 코드, 사진, 앞의 것 모두의 sha256
# 앱 이름을 안에 안 적음(코드와 같음). 표시의 끝은 PNG처럼: 글로 잘못 옮겨져 줄바꿈이 바뀐 파일을 알아봄
EXT, MARK = ".marutheme", b"\x89THEMEFILE\r\n\x1a\n"
PIC_MAX, SIDE = 2 * 1024 * 1024, 1920                                    # 사진의 크기와 긴 쪽. 화면이 늘 이 안으로 줄여서 만듦(app.js의 useImage)
FILE_MAX = PIC_MAX + 1024
NOT_ONE = "테마 파일이 아니에요. 이름이 .marutheme로 끝나는 파일을 골라 주세요."


def clean_jpg(data: bytes) -> bytes:
    """JPG 한 장의 틀을 처음부터 끝까지 보고, 그리는 데 필요한 토막만 남김. 찍은 곳과 때, 덧붙은 글이나 파일은 빠짐. 풀어 보지는 않음(그 일은 화면이 함)."""
    if len(data) > PIC_MAX or data[:2] != b"\xff\xd8":
        raise ValueError
    out, at, size, scans = [b"\xff\xd8"], 2, None, 0
    while True:
        if data[at:at + 1] != b"\xff" or at + 2 > len(data):
            raise ValueError
        kind = data[at + 1]
        if kind == 0xD9:                                                 # 끝. 그 뒤에 무엇이 더 있으면 안 됨
            if at + 2 != len(data) or not size or not scans:
                raise ValueError
            return b"".join(out) + b"\xff\xd9"
        n = int.from_bytes(data[at + 2:at + 4], "big")
        part = data[at:at + 2 + n]
        if n < 2 or len(part) != 2 + n:
            raise ValueError
        at += 2 + n
        if kind in (0xC0, 0xC1, 0xC2):
            h, w = int.from_bytes(part[5:7], "big"), int.from_bytes(part[7:9], "big")
            if size or n < 11 or part[4] != 8 or not 1 <= w <= SIDE or not 1 <= h <= SIDE or part[9] not in (1, 3) or n != 8 + 3 * part[9]:
                raise ValueError
            size = (w, h)
        elif kind == 0xDA:
            scans += 1
            end = _NEXT.search(data, at)
            if not size or scans > 20 or not end:
                raise ValueError
            part, at = part + data[at:end.start()], end.start()
        elif kind == 0xFE or 0xE0 <= kind <= 0xEF:                       # 덧붙은 글과 정보
            continue
        elif kind not in (0xC4, 0xDB, 0xDD):
            raise ValueError
        out.append(part)


_NEXT = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]", re.S)                    # 그림 속이 끝나고 다음 토막이 시작하는 자리


def make_file(name: str, look: dict, pic: bytes) -> bytes:
    """사진 배경 테마 → 파일."""
    if look["bg"] != "image":
        raise Bad("사진 배경이 아닌 테마는 코드로 나눠 주세요.")
    try:
        pic = clean_jpg(pic)
    except ValueError:
        raise Bad("이 사진은 파일에 담지 못했어요. 배경 사진을 다시 골라 주세요.") from None
    code = make(name, look).encode()
    body = MARK + bytes([1, bool(look["blur"]), len(code)]) + len(pic).to_bytes(4, "big") + code + pic
    return body + hashlib.sha256(body).digest()


def open_file(data: bytes) -> tuple[str, dict, bytes]:
    """파일 → (이름, 모습, 사진). 하나라도 어긋나면 통째로 거절. 사진은 화면이 다시 그린 뒤에만 저장함."""
    if not data.startswith(MARK):
        raise Bad(NOT_ONE)
    if data[len(MARK):len(MARK) + 1] != b"\x01":
        raise Bad("이 앱보다 새 버전에서 만든 파일이에요. 앱을 업데이트한 뒤 다시 열어 주세요.")
    cut = Bad("파일이 깨졌거나 덜 받아졌어요. 친구에게 다시 받아 주세요.")
    at = len(MARK) + 7
    if len(data) > FILE_MAX or len(data) < at + 32 or hashlib.sha256(data[:-32]).digest() != data[-32:]:
        raise cut
    blur, n, m = data[at - 6], data[at - 5], int.from_bytes(data[at - 4:at], "big")
    if blur > 1 or at + n + m + 32 != len(data):
        raise cut
    try:
        name, look = read(data[at:at + n].decode("ascii"))
        look = {"bg": "image", **{i: x for i, x in look.items() if i not in ("bg", "color", "sky", "clock")}, "shade": 0.7, "blur": bool(blur), "pic": ""}
        if make_file(name, look, data[at + n:-32]) != data:              # 코드와 같음: 다시 만들어 한 글자까지 똑같아야 함. 덧붙은 것이 있는 사진도 여기서 걸림
            raise ValueError
    except ValueError:                                                   # Bad도 ValueError
        raise Bad("파일에 모르는 값이 있어서 쓰지 않았어요.") from None
    return name, look, data[at + n:-32]


def file_name(name: str) -> str:
    """저장할 때의 이름. 디스코드가 파일 이름에서 한글을 빼도 이름이 비지 않게 앞에 영어를 둠."""
    s = re.sub(r'[\\/:*?"<>|]+', " ", name_ok(name))
    return "theme-" + re.sub(r"\s+", "-", s.strip(" .")).strip("-") + EXT


# -------------------------------------------------------------------- 저장
class Themes:
    def __init__(self, fine_ok) -> None:
        self.file: Path = paths.data_dir() / FILE
        self.rows: list[dict] = []
        try:
            saved = json.loads(self.file.read_text(encoding="utf-8"))
        except OSError:
            saved = []
        except ValueError:
            log.warning("themes.json not readable")
            saved = []
        for row in saved[:KEEP] if isinstance(saved, list) else []:
            try:
                row = _tidy(row, fine_ok)
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if row["look"]["bg"] != "image" or self.pic(row["id"]).exists():
                self.rows.append(row)
        self._dropped: tuple = ()
        keep = {self.pic(r["id"]).name for r in self.rows}
        for p in self.file.parent.glob("theme-*.jpg"):                   # 되돌리기에 쓰던 것과 주인 없는 사진
            if p.name not in keep:
                p.unlink(missing_ok=True)

    def pic(self, id: str) -> Path:
        return self.file.parent / f"theme-{id}.jpg"

    def get(self, id: str) -> dict | None:
        return next((r for r in self.rows if r["id"] == id), None)

    def _save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.rows, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.file)

    def _free(self, name: str, me: str = "") -> str:
        """같은 이름이 있으면 뒤에 2, 3…"""
        used, out, n = {r["name"] for r in self.rows if r["id"] != me}, name, 2
        while out in used:
            out, n = f"{name[:24 - len(str(n)) - 1].rstrip()} {n}", n + 1
        return out

    def add(self, name: str, look: dict, pic: str | bytes | None = None, given: bool = False) -> dict:
        if len(self.rows) >= KEEP:
            raise Bad(f"테마는 {KEEP}개까지 둘 수 있어요. 안 쓰는 것을 지우고 다시 해 주세요.")
        row = {"id": secrets.token_hex(4), "name": self._free(name_ok(name)), "look": look, "given": given}
        if look["bg"] == "image":
            copy_file(pic, self.pic(row["id"]))                          # 사진 먼저, 값 나중
        self.rows.append(row)
        try:
            self._save()
        except OSError:
            self.rows.pop()
            self.pic(row["id"]).unlink(missing_ok=True)
            raise
        return row

    def rename(self, id: str, name: str) -> None:
        row = self.get(id)
        row["name"] = self._free(name_ok(name, row["name"]), id)
        self._save()

    def drop(self, id: str) -> None:
        row, old = self.get(id), self.file.parent / DROPPED
        at = self.rows.index(row)
        self.rows.remove(row)
        self._save()
        old.unlink(missing_ok=True)
        if self.pic(id).exists():
            os.replace(self.pic(id), old)
        self._dropped = (at, row)

    def undrop(self) -> bool:
        if not self._dropped or len(self.rows) >= KEEP:
            return False
        (at, row), self._dropped, old = self._dropped, (), self.file.parent / DROPPED
        if row["look"]["bg"] == "image":
            if not old.exists():
                return False
            os.replace(old, self.pic(row["id"]))
        self.rows.insert(at, row)
        self._save()
        return True

    def public(self) -> list[dict]:
        return [dict(r) for r in self.rows]


def copy_file(src, dst: Path) -> None:
    """옆에 다 적은 뒤 이름을 바꿈: 도중에 끊기거나 자리가 없어도 전의 것이 남음. src는 파일의 자리나 내용."""
    tmp = dst.with_suffix(".part")
    try:
        if isinstance(src, bytes):
            tmp.write_bytes(src)
        else:
            shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)
