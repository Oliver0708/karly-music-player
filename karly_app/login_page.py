"""디스코드에서 앱으로 돌아올 때 브라우저에 나오는 화면(로그인 승인, 앱 연결하기). 앱과 같은 색과 레코드 모양.

이 화면을 준 뒤 PC 안 서버는 바로 닫히므로 그림, 글꼴, 스타일을 모두 이 안에 넣습니다(밖에서 받아 오는 것 없음, 누르는 링크만 있음).
주소창에 남은 일회용 로그인 코드는 화면이 뜨자마자 지웁니다.
"""
from __future__ import annotations

import json
import secrets

from aiohttp import web

from .names import SHORT, fit

RICK = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"       # 장난: 취소했거나 옛 창을 누른 사람에게
SONG = f'<a href="{RICK}" rel="noreferrer">{{}}</a>'
EXTRA = {"cancel": SONG.format("위로곡 한 곡 듣고 가기"), "old": SONG.format("여기까지 온 김에 한 곡 듣기")}

PAGES = {     # 종류: (제목, 설명, 가운데 표시, 색, 레코드가 도는지)
    "ok": ("디스코드 승인이 끝났어요", "이 창은 닫고 {앱}로 돌아가세요.<br>로그인은 {앱}가 마저 할게요.",
           '<path d="M5 12.5l4.5 4.5L19 7.5"/>', "#3BD67F", True),
    "cancel": ("로그인을 취소했어요", "다시 하려면 {앱}에서<br>로그인 버튼을 한 번 더 눌러 주세요.",
               '<path d="M7 7l10 10M17 7L7 17"/>', "#A6A3B3", False),
    "old": ("예전에 열린 로그인 창이에요", "이 창은 닫고, 가장 나중에 열린 창에서<br>승인해 주세요.",
            '<path d="M12 6.5V12l3.5 2.5"/><circle cx="12" cy="12" r="8.5"/>', "#FFD27A", False),
    "link": ("{앱}로 돌아가 주세요", "이 창은 닫아도 돼요.<br>디스코드에 나온 숫자를 {앱}에서 골라 주세요.",
             '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7L12 6.3M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>', "#A78BFA", False),
}
LINK_BAD = {     # 주소를 앱에 건네지 못했을 때 위의 제목과 설명을 바꿈
    "400": ("주소가 들어 있지 않아요", "디스코드에서 '앱 연결하기'를 눌러 나온 버튼으로 다시 열어 주세요."),
    "409": ("이미 하나를 받았어요", "{앱}로 돌아가 이어서 해 주세요."),
    "x": ("{앱}에 건네지 못했어요", "{앱}에서 '디스코드에서 연결하기'를 다시 누른 뒤, 디스코드의 버튼을 다시 눌러 주세요."),
}
# 주소는 #뒤에 있어서 어느 서버로도 안 감. 먼저 읽고, 주소창과 방문 기록에서 지운 뒤, 이 PC의 앱에만 건넴
LINK_SEND = """const link=location.hash.slice(1),bad=%s;setTimeout(()=>fetch("/connect",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({link})}).then(r=>r.ok?0:bad[r.status]||bad.x,()=>bad.x).then(b=>{if(b){document.querySelector("h1").textContent=b[0];document.querySelector("p").textContent=b[1]}}));"""

HTML = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><title>{title} · {name}</title><link rel="icon" href="data:,">
<style nonce="{nonce}">
*{{box-sizing:border-box}}
body{{margin:0;min-height:100vh;display:grid;place-items:center;padding:32px 20px;color:#ECEAF2;background:radial-gradient(700px 480px at 50% 30%,#2A2140,#0E0E12 72%) #0E0E12;font:16px/1.6 "Noto Sans KR","Apple SD Gothic Neo","Malgun Gothic",system-ui,sans-serif;text-align:center}}
main{{display:flex;flex-direction:column;align-items:center}}
.record{{position:relative;width:216px;height:216px;margin-bottom:34px;border-radius:50%;box-shadow:0 24px 60px #000000a6}}
.disc{{position:absolute;inset:0;border-radius:50%;background:repeating-radial-gradient(circle,#101014 0 2px,#1d1d23 2.5px 4px)}}
.shine{{position:absolute;inset:0;border-radius:50%;background:conic-gradient(from 20deg,transparent 0 8%,#ffffff24 13%,transparent 18% 58%,#ffffff1a 63%,transparent 68%)}}
.spin .shine{{animation:turn 9s linear infinite}}
.label{{position:absolute;inset:0;margin:auto;width:104px;height:104px;border-radius:50%;display:grid;place-items:center;background:linear-gradient(140deg,#A78BFA,#5865F2);box-shadow:0 0 0 4px #08080b}}
.mark{{width:60px;height:60px;border-radius:50%;display:grid;place-items:center;background:#0E0E12;color:{color}}}
.mark svg{{width:32px;height:32px;fill:none;stroke:currentColor;stroke-width:2.6;stroke-linecap:round;stroke-linejoin:round}}
.brand{{margin:0 0 6px;color:#A78BFA;font-size:14px;font-weight:700}}
h1{{margin:0 0 10px;font-size:26px;line-height:1.35;font-weight:800;word-break:keep-all}}
p{{margin:0;color:#C9C6D4;word-break:keep-all}}
a{{display:inline-flex;align-items:center;min-height:46px;margin-top:26px;padding:0 22px;border-radius:23px;background:#A78BFA;color:#120A2A;font-weight:700;text-decoration:none}}
a:hover{{background:#BBA5FC}}a:focus-visible{{outline:3px solid #ECEAF2;outline-offset:3px}}
@keyframes turn{{to{{transform:rotate(1turn)}}}}
@media (prefers-reduced-motion:reduce){{.spin .shine{{animation:none}}}}
</style></head><body><main>
<div class="record{spin}" aria-hidden="true"><div class="disc"></div><div class="shine"></div><div class="label"><div class="mark"><svg viewBox="0 0 24 24">{icon}</svg></div></div></div>
<div class="brand">{name}</div><h1>{title}</h1><p>{text}</p>{extra}
</main><script nonce="{nonce}">{first}try{{history.replaceState(null,"",location.pathname)}}catch(e){{}}</script></body></html>"""


def connect_page() -> web.Response:
    """'앱 연결하기'로 열린 창: 주소를 앱에 건네고 돌아가라고 함."""
    bad = {k: [fit(a), fit(b)] for k, (a, b) in LINK_BAD.items()}
    return page("link", first=LINK_SEND % json.dumps(bad, ensure_ascii=False), more="connect-src 'self'; ")


def page(kind: str, status: int = 200, first: str = "", more: str = "") -> web.Response:
    title, text, icon, color, spin = PAGES[kind]
    nonce = secrets.token_urlsafe(12)
    html = HTML.format(title=fit(title), text=fit(text), first=first, name=SHORT, extra=EXTRA.get(kind, ""), icon=icon, color=color, spin=" spin" if spin else "", nonce=nonce)
    return web.Response(text=html, content_type="text/html", charset="utf-8", status=status, headers={
        "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": f"default-src 'none'; {more}img-src data:; style-src 'nonce-{nonce}'; "
                                   f"script-src 'nonce-{nonce}'; base-uri 'none'; frame-ancestors 'none'"})
