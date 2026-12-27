// 앱의 모든 스크롤 막대. 평소에는 안 보이고, 마우스가 그 목록 위에 있거나 직접 굴리는 동안에만 얇게 나옴.
// 굴리는 일은 그대로 브라우저가 함(휠, 터치패드, 키보드). 여기는 막대를 그리고, 마우스로 잡아 끄는 것만. 이 파일이 안 돌면 원래 막대가 나옴.
"use strict";
const SB = (() => {
  const SKIP = ".ly-box,.vd-slot,[data-nobar]", MIN = 28, STAY = 900, USER = 1200;      // STAY: 굴린 뒤 보이는 시간, USER: 손으로 굴린 것으로 치는 시간
  // 보이는 길이 c, 전체 s, 굴린 만큼 at, 막대가 다닐 길이 t → 막대의 자리와 길이
  function thumb(c, s, at, t) { const len = Math.min(t, Math.max(MIN, t * c / s)); return {len, pos: s > c ? (t - len) * Math.max(0, Math.min(1, at / (s - c))) : 0}; }
  const bars = new Map(), key = (box, x) => { const b = bars.get(box); return b && b[+x]; };
  let mouse = null, last = null, frame = 0, beat = 0, touched = -1e9, hold = null;
  const now = () => performance.now(), can = (box, x) => { const over = x ? box.scrollWidth - box.clientWidth : box.scrollHeight - box.clientHeight; if (over < 3 || !box.clientHeight) return false; const cs = getComputedStyle(box); return /auto|scroll/.test(x ? cs.overflowX : cs.overflowY); };
  function find(node, x) { for (let n = node; n && n.nodeType === 1 && n !== document.documentElement; n = n.parentElement) { if (n.matches(SKIP)) return null; if (can(n, x)) return n; } return null; }
  function make(box, x) {
    const b = document.createElement("div"); b.className = x ? "sbar x" : "sbar"; b.setAttribute("aria-hidden", "true"); b.append(document.createElement("i")); document.body.append(b);
    const it = {box, x, el: b, until: 0, on: false, len: 0, room: 0};
    b.addEventListener("pointerdown", (e) => { if (e.button) return; e.preventDefault(); e.stopPropagation(); hold = {it, id: e.pointerId, from: x ? e.clientX : e.clientY, at: x ? box.scrollLeft : box.scrollTop}; b.classList.add("hold"); try { b.setPointerCapture(e.pointerId); } catch {} });
    b.addEventListener("pointermove", (e) => {
      if (!hold || hold.it !== it || e.pointerId !== hold.id) return; if (!e.buttons) return drop(); const c = x ? box.clientWidth : box.clientHeight, s = x ? box.scrollWidth : box.scrollHeight, free = it.room - it.len; if (free < 1) return;
      const to = hold.at + ((x ? e.clientX : e.clientY) - hold.from) * (s - c) / free; box.scrollTo(x ? {left: to, behavior: "instant"} : {top: to, behavior: "instant"});
    });
    for (const n of ["pointerup", "pointercancel", "lostpointercapture"]) b.addEventListener(n, drop);
    for (const n of ["mousedown", "click", "dblclick", "contextmenu"]) b.addEventListener(n, (e) => { e.preventDefault(); e.stopPropagation(); });
    b.addEventListener("wheel", (e) => { e.preventDefault(); const k = e.deltaMode === 1 ? 32 : e.deltaMode === 2 ? box.clientHeight : 1; box.scrollBy(e.deltaX * k, e.deltaY * k); }, {passive: false});
    if (!bars.has(box)) bars.set(box, [null, null]); bars.get(box)[+x] = it; return it;
  }
  function drop() { if (!hold) return; const {it} = hold; hold = null; it.el.classList.remove("hold"); it.until = now() + STAY; soon(); }
  // 막대 자리. 다른 창에 가려졌거나 영상 위라면 안 보임
  function place(it) {
    const {box, x} = it; if (!box.isConnected || !can(box, x)) return false; const r = box.getBoundingClientRect(); if (r.width < 24 || r.height < 24) return false;
    const cs = getComputedStyle(box), round = Math.min(12, (parseFloat(cs.borderBottomRightRadius) || 0) * .7), pad = 3 + round, room = (x ? box.clientWidth : box.clientHeight) - pad * 2, t = thumb(x ? box.clientWidth : box.clientHeight, x ? box.scrollWidth : box.scrollHeight, x ? box.scrollLeft : box.scrollTop, room);
    if (room < MIN) return false; it.len = t.len; it.room = room;
    const left = x ? r.left + box.clientLeft + pad + t.pos : r.left + box.clientLeft + box.clientWidth - 12, top = x ? r.top + box.clientTop + box.clientHeight - 10 : r.top + box.clientTop + pad + t.pos, w = x ? t.len : 12, h = x ? 10 : t.len;
    if (!hold || hold.it !== it) {
      const under = document.elementsFromPoint(left + w / 2, top + h / 2).find((n) => !n.closest(".sbar")); if (!under || !box.contains(under)) return false;
      for (const f of document.querySelectorAll("iframe")) { const v = f.getBoundingClientRect(); if (v.width && left < v.right && left + w > v.left && top < v.bottom && top + h > v.top) return false; }
    }
    it.el.style.transform = `translate(${Math.round(left)}px,${Math.round(top)}px)`; it.el.style[x ? "width" : "height"] = `${Math.round(t.len)}px`; return true;
  }
  function draw() {
    frame = 0; const t = now(), node = mouse && document.elementFromPoint(mouse.x, mouse.y), own = node && node.closest(".sbar"); let busy = false;
    const over = [0, 1].map((x) => { const at = own && [...bars.values()].flat().find((b) => b && b.el === own); return at ? (at.x === !!x ? at.box : null) : node ? find(node, !!x) : null; });
    over.forEach((box, x) => { if (box && !key(box, !!x)) make(box, !!x); });
    for (const [box, pair] of bars) {
      pair.forEach((it, x) => {
        if (!it) return; const want = over[x] === box || it.until > t || hold && hold.it === it, on = !!want && place(it); if (on !== it.on) { it.on = on; it.el.classList.toggle("on", on); it.gone = t; }
        if (want) busy = true; else if (t - it.gone > 400) { it.el.remove(); pair[x] = null; } else busy = true;
      });
      if (!pair[0] && !pair[1]) bars.delete(box);
    }
    clearTimeout(beat); if (busy && !document.hidden) beat = setTimeout(soon, over[0] || over[1] ? 500 : 150);      // 가만히 있어도 글이 늘거나 창이 바뀔 수 있어 가끔 다시 봄
  }
  function soon() { if (!frame) frame = requestAnimationFrame(draw); }
  function start() {
    document.documentElement.classList.add("own-scroll"); const user = () => { touched = now(); };
    window.addEventListener("pointermove", (e) => { if (e.pointerType === "touch") return; const t = e.target; mouse = {x: e.clientX, y: e.clientY}; if (t !== last || t.closest?.(".sbar")) { last = t; soon(); } }, {passive: true, capture: true});
    document.documentElement.addEventListener("pointerleave", () => { mouse = last = null; soon(); }); window.addEventListener("blur", () => { mouse = last = null; drop(); soon(); });
    for (const n of ["wheel", "keydown", "touchmove"]) window.addEventListener(n, user, {passive: true, capture: true});
    document.addEventListener("scroll", (e) => {
      const box = e.target; if (box.nodeType !== 1 || box.matches(SKIP)) return; const mine = now() - touched < USER;
      for (const x of [false, true]) { let it = key(box, x); if (!it && mine && can(box, x)) it = make(box, x); if (it) { if (mine) it.until = now() + STAY; soon(); } }
    }, {passive: true, capture: true});
    window.addEventListener("resize", soon);
  }
  return {start, thumb, find, bars};
})();
if (typeof module !== "undefined") module.exports = SB; else SB.start();
