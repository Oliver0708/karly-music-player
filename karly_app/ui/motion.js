/* 움직임(연출). 앱이 하는 일은 늘 app.js가 먼저 끝내고, 여기서는 바뀐 그림을 뒤따라 움직이기만 함: 꺼져 있어도 결과가 같음.
   이름마다 따로 켜고 꺼짐. 설정 파일의 motion_off에 이름을 쉼표로 적으면 그것만 꺼지고, 하나에서 오류가 나면 그것만 꺼지고 기록에 한 줄 남음.
   설정의 끄기, 시스템의 '움직임 줄이기', 창이 안 보일 때는 모두 바로 그 자리에. 끝나면 아무것도 안 돎.
   이 안의 이름이 app.js와 겹치지 않게 한 덩어리로 두고 MO만 내놓음. app.js보다 먼저 읽힘(그쪽의 것은 부를 때만 씀) */
const MO = (() => {
const NAMES = ["play", "btn", "vol", "heart", "lyric", "roll", "long", "copy", "badge", "menu", "tab", "room", "say", "win", "queue", "drop", "mix", "edge", "rec", "seek", "speed", "ring", "end", "song", "cover", "wait", "cine", "fold", "tip", "open", "share", "theme", "shape", "top", "toast", "emo"];
const bad = new Set(), live = new Set(), clocks = new Set(), movers = new WeakMap(), clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const calm = window.matchMedia?.("(prefers-reduced-motion:reduce)"), can = typeof Element !== "undefined" && !!Element.prototype.animate;
let who = "";                                                                     // 지금 돌고 있는 움직임의 이름: 뒤에 나는 오류가 누구 것인지 알려고
const U = {sp: 1, z: 100, r: 1, heard: true, deg: 40};                              // 설정의 세밀하게가 정하는 값(tune): 빠르기, 튕김, 모서리, 들은 만큼 새기기, 레코드가 1초에 도는 각도
const zz = (z) => z >= 1 ? 1 : U.z <= 100 ? 1 - (1 - z) * U.z / 100 : z * (1 - .28 * (U.z - 100) / 50);      // 튕기는 정도: 0이면 안 튕기고, 150이 '많이'
const soon = (ms, fn) => after(ms / U.sp, fn);                                    // 움직임의 차례를 맞추는 기다림. 빠르기를 따라감
const level = () => !can || document.hidden || calm?.matches ? 0 : {off: 0, more: 2}[document.documentElement.dataset.motion] ?? 1;      // 0 끔, 1 보통, 2 많이
const off = (id) => bad.has(id) || String(S.snap?.settings?.motion_off || "").split(",").some((x) => x.trim() === id);
const has = (id) => can && !calm?.matches && document.documentElement.dataset.motion !== "off" && !off(id);      // 모양이 있는 것(바늘, 재생바): 창이 잠깐 안 보인다고 모양이 바뀌지 않게
const on = (id) => level() > 0 && !off(id);
const fix = {};                                                                  // 이름 → 오류로 꺼질 때 그림을 바로 돌려놓는 일
function broke(id, e) {
  bad.add(id); try { fix[id]?.(); } catch {} for (const a of [...live]) if (a.who === id) end(a, false); for (const c of [...clocks]) if (c.who === id) { clearTimeout(c.t); clocks.delete(c); }
  try { call("motion_broke", {name: id, text: String(e?.stack || e).slice(0, 400)}); } catch {}
}
function guard(id, fn) { const was = who; who = id; try { fn(); return true; } catch (e) { broke(id, e); return false; } finally { who = was; } }
const play = (id, fn) => on(id) && guard(id, fn);                                 // 켜져 있고 탈 없이 시작했으면 true
function after(ms, fn) { const c = {who, fn, t: 0}; c.t = setTimeout(() => { clocks.delete(c); guard(c.who, fn); }, ms); clocks.add(c); return c; }
function drop(c) { if (c) { clearTimeout(c.t); clocks.delete(c); } }
function end(a, tell = true) { if (!live.delete(a)) return; a.onfinish = a.oncancel = null; a.cancel(); if (tell && a.told) guard(a.who, a.told); }
function settle() { if (disc.l) disc.hold(disc.now()[0]); for (const c of [...clocks]) { drop(c); guard(c.who, c.fn); } for (const a of [...live]) end(a); }      // 하던 움직임을 모두 끝난 모습으로. 끝없이 도는 레코드는 그 각도로 내려놓고, 다시 보일 때 deck이 이어 돌림
function run(node, frames, o) {
  if (!level()) { o.done?.(); return null; }
  const a = node.animate(frames, {easing: o.easing || "linear", fill: "backwards", duration: o.duration / (o.real ? 1 : U.sp), delay: (o.delay || 0) / (o.real ? 1 : U.sp), iterations: o.iterations || 1, ...(o.pseudo ? {pseudoElement: o.pseudo} : {})}); a.who = who; a.sp = o.real ? 1 : U.sp; a.told = o.done || null; live.add(a);
  a.onfinish = () => { if (live.delete(a) && a.told) guard(a.who, a.told); }; a.oncancel = () => live.delete(a); return a;
}
// ---- 스프링. 자리와 빠르기를 식으로 풀어 그림 몇십 장으로 만들고, 그리는 일은 브라우저에 맡김. 도중에 또 부르면 그 순간의 자리와 빠르기에서 이어짐
function spring(x0, v0, x1, r, z) {                                               // r: 한 번 오가는 시간(초), z: 1이면 안 튕김
  const w = 2 * Math.PI / r, d = x0 - x1;
  if (z >= 1) return (t) => { const e = Math.exp(-w * t), b = v0 + w * d; return [x1 + (d + b * t) * e, (v0 - w * b * t) * e]; };
  const a = z * w, q = w * Math.sqrt(1 - z * z), b = (v0 + a * d) / q;
  return (t) => { const e = Math.exp(-a * t), c = Math.cos(q * t), s = Math.sin(q * t); return [x1 + e * (d * c + b * s), e * (v0 * c - (a * v0 + w * w * d) / q * s)]; };
}
function rest(f, x1, eps) { let T = 0; for (let t = 0; t < 2.6; t += 1 / 60) if (Math.abs(f(t)[0] - x1) > eps) T = t; return T + 1 / 60; }
const P = {
  translate: {x: [0, 0], eps: .3, f: (x) => `${x[0].toFixed(2)}px ${x[1].toFixed(2)}px`},
  scale: {x: [1, 1], eps: .002, f: (x) => `${Math.max(0, x[0]).toFixed(4)} ${Math.max(0, x[1]).toFixed(4)}`},
  rotate: {x: [0], eps: .06, f: (x) => x[0].toFixed(3) + "deg"},
  clipPath: {x: [-60, -60], eps: .3, f: (x) => `inset(0px ${x[1].toFixed(2)}px 0px ${x[0].toFixed(2)}px)`},      // [왼쪽, 오른쪽]에서 자를 만큼. -60은 그림자까지 안 자름
  opacity: {x: [1], eps: .01, f: (x) => clamp(x[0], 0, 1).toFixed(3)},
  transform: {x: [1], eps: .002, f: (x) => `scale(${Math.max(0, x[0]).toFixed(4)})`},      // 누르기. 마우스를 올렸을 때 커지는 것(scale)과 안 부딪치게 따로
};
class Mover {
  constructor(node, p, pseudo) { this.pseudo = pseudo; this.node = node; this.p = p; this.d = P[p]; this.x = [...this.d.x]; this.a = null; }
  arr(x) { return Array.isArray(x) ? x : this.d.x.map(() => x); }
  now() { if (!this.a || !live.has(this.a)) return this.x.map((x) => [x, 0]); const t = Math.max(0, ((this.a.currentTime || 0) * this.a.sp - this.wait) / 1000); return this.s.map((f) => f(t)); }
  write() { if (!this.pseudo) this.node.style[this.p] = !this.keep && this.x.every((x, i) => x === this.d.x[i]) ? "" : this.d.f(this.x); }      // keep: 스타일에 다른 값이 적힌 칸이라 늘 적어 둠
  stop() { const a = this.a; this.a = null; if (a) end(a, false); }
  set(x) { this.stop(); this.x = this.arr(x); this.write(); return this; }
  to(x, {r = .4, z = 1, wait = 0, v = 0, done} = {}) {
    if (!level()) { this.set(x); done?.(); return this; }
    const n = this.now(), x1 = this.arr(x), z1 = zz(z); this.stop();
    this.s = n.map(([p, q], i) => spring(p, q + (Array.isArray(v) ? v[i] : v), x1[i], r, z1)); this.x = x1; this.wait = wait; this.write();
    const T = Math.max(...this.s.map((f, i) => rest(f, x1[i], this.d.eps))), k = Math.max(2, Math.ceil(T * 60)), fr = [];
    for (let i = 0; i <= k; i++) fr.push(this.d.f(this.s.map((f) => f(T * i / k)[0]))); fr[k] = this.d.f(x1);
    const a = this.a = run(this.node, {[this.p]: fr}, {duration: T * 1000, delay: wait, pseudo: this.pseudo, done: () => { if (this.a === a) this.a = null; done?.(); }}); return this;
  }
}
function mv(node, p) { let m = movers.get(node); if (!m) movers.set(node, m = {}); return m[p] ||= new Mover(node, p); }
const moved = (node) => { const m = movers.get(node)?.translate; return m ? m.now() : [[0, 0], [0, 0]]; };      // [[가로, 빠르기], [세로, 빠르기]]
function still(node) { const m = movers.get(node); if (m) for (const p of Object.keys(m)) m[p].set(m[p].d.x); }      // 그 칸만 바로 제자리로
document.addEventListener?.("visibilitychange", () => { if (document.hidden) { settle(); clearTimeout(LINE.t); } else { deck(); step(); } }); calm?.addEventListener?.("change", () => { settle(); look(); });

// 그림의 모양처럼 브라우저에 맡길 수 없는 것만: 화면을 그릴 때마다 직접. draw(값), 끝나면 done
function tween(from, to, r, z, draw, done) {
  const f = spring(from[0], from[1], to, r, zz(z)), T = rest(f, to, .004), a = {who, told: done, now: from, cancel() { cancelAnimationFrame(a.id); }}; let t0 = 0; live.add(a);
  const step = (n) => guard(a.who, () => { t0 ||= n; const t = (n - t0) / 1000 * U.sp; if (t >= T) { draw(to); if (live.delete(a)) done?.(); return; } a.now = f(t); draw(a.now[0]); a.id = requestAnimationFrame(step); }); a.id = requestAnimationFrame(step); return a;
}

// ---- 재생 버튼: 삼각형이 갈라져 두 줄이 됨. 끝나면 app.js가 원래 그림을 그대로 넣음
const TRI = [7, 4, 12, 7.08, 12, 16.92, 7, 20, 12, 7.08, 20, 12, 20, 12, 12, 16.92], BAR = [8.7, 5.4, 9.3, 5.4, 9.3, 18.6, 8.7, 18.6, 14.7, 5.4, 15.3, 5.4, 15.3, 18.6, 14.7, 18.6]; let morph = null;
function icon(svg, pause, put) {
  const from = morph && live.has(morph) ? morph.now : [pause ? 0 : 1, 0]; if (morph) end(morph, false);
  const path = svg.querySelector(".mo") || (() => { svg.innerHTML = '<path class="mo"/>'; return svg.firstChild; })();
  const draw = (m) => { const p = TRI.map((x, i) => (x + (BAR[i] - x) * m).toFixed(2)); path.setAttribute("d", `M${p[0]} ${p[1]}L${p[2]} ${p[3]}L${p[4]} ${p[5]}L${p[6]} ${p[7]}zM${p[8]} ${p[9]}L${p[10]} ${p[11]}L${p[12]} ${p[13]}L${p[14]} ${p[15]}z`); };
  draw(from[0]); morph = tween(from, pause ? 1 : 0, .3, .74, draw, put);
}
fix.play = () => { morph = null; $("play-icon").innerHTML = ICONS[S.icon ? "pause" : "play"]; };

// ---- 버튼: 누르는 순간 눌리고 떼면 튕김. 다음과 이전은 툭, 반복은 반 바퀴, 섞기는 두 줄이 교차. 메뉴와 목록의 배경은 미끄러져 따라옴
let held = null; const PRESS = ".player .icon-btn, .play-btn, .heart, .up-next li, .track-list li", pressId = (b) => b.classList.contains("play-btn") ? "play" : "btn", big = (b) => b.tagName === "LI";
const letGo = () => { const b = held; held = null; if (b) play(pressId(b), () => mv(b, "transform").to(1, {r: .36, z: big(b) ? .6 : .4})) || mv(b, "transform").set(1); };
const wire = (type, fn) => document.addEventListener?.(type, fn, {capture: true, passive: true});
wire("pointerdown", (e) => { const b = !e.button && e.target.closest?.(PRESS); if (!b || b.disabled || big(b) && (e.target.closest("button,input,.acts") || b.classList.contains("list-head"))) return; letGo(); if (play(pressId(b), () => mv(b, "transform").to(big(b) ? .985 : .88, {r: .11}))) held = b; });
for (const n of ["pointerup", "pointercancel"]) wire(n, letGo); window.addEventListener("blur", letGo);
wire("click", (e) => {
  const b = e.target.closest?.(".player [data-act], .heart"); if (!b || b.disabled) return; const a = b.dataset.act, svg = b.querySelector("svg");
  if (!e.detail && (a === "toggle" || b.matches(".icon-btn, .heart"))) play(pressId(b), () => mv(b, "transform").to(1, {v: -2.4, r: .36, z: .45}));      // 키보드로 누름
  if (a === "next" || a === "prev") play("btn", () => mv(svg, "translate").to(0, {v: [a === "next" ? 330 : -330, 0], r: .3, z: .42}));
  if (a === "repeat") play("btn", () => { const m = mv(svg, "rotate"), [[x, v]] = m.now(); m.set(x - 180).to(0, {v, r: .5, z: .62}); });
  if (a === "shuffle") play("btn", () => { const p = svg.firstElementChild; p.style.transformOrigin = "12px 12px"; run(p, {transform: Array.from({length: 31}, (_, i) => `scaleY(${spring(-1, 0, 1, .46, zz(.62))(i / 40)[0].toFixed(3)})`)}, {duration: 750}); });
});
// 고른 표시와 마우스를 따라오는 배경: 움직이는 동안만 있는 칸 하나(누르는 것을 안 가로챔). 그동안 진짜 칸의 배경은 숨김(cls)
const marks = new Map(); function slide(to, from, cls, o) {
  const box = to.parentNode, was = marks.get(box), at = was ? {p: was.m.now(), k: was.k.now(), x: was.to.offsetLeft, y: was.to.offsetTop, w: was.to.offsetWidth, h: was.to.offsetHeight} : {p: [[0, 0], [0, 0]], k: [[1, 0], [1, 0]], x: from.offsetLeft, y: from.offsetTop, w: from.offsetWidth, h: from.offsetHeight}; was?.end();
  const i = el("i", {class: `mo-mark ${cls}`, "aria-hidden": "true"}), W = to.offsetWidth || 1, H = to.offsetHeight || 1, m = mv(i, "translate"), k = mv(i, "scale"); i.style.cssText = `left:${to.offsetLeft}px;top:${to.offsetTop}px;width:${W}px;height:${H}px`; box.append(i); to.classList.add("marked");
  const me = {to, m, k, end() { marks.delete(box); m.stop(); k.stop(); i.remove(); to.classList.remove("marked"); }}; marks.set(box, me);
  m.set([at.x + at.w / 2 + at.p[0][0] - to.offsetLeft - W / 2, at.y + at.h / 2 + at.p[1][0] - to.offsetTop - H / 2]).to(0, {v: [at.p[0][1], at.p[1][1]], ...o, done: () => { if (marks.get(box) === me) me.end(); }}); k.set([at.k[0][0] * at.w / W, at.k[1][0] * at.h / H]).to(1, o);
}
const unmark = (cls) => { for (const x of [...marks.values()]) if (x.m.node.classList.contains(cls)) x.end(); };
function navTo(from) {                                             // 고른 메뉴의 배경: 새 메뉴의 것을 옛 자리에서 데려옴
  const b = document.querySelector(".nav-item.active"); if (!b || !from || b === from || !b.offsetParent || !from.offsetParent) return; slide(b, from, "nav", {r: .36, z: .74});
}
let over = null, rolled = 0; wire("scroll", () => { rolled = Date.now(); });
wire("pointerover", (e) => {                                                      // 목록의 줄: 마우스를 따라 배경이 미끄러짐. 굴리는 중에는 안 함
  if (e.pointerType !== "mouse") return; const li = e.target.closest?.(".track-list li:not(.list-head)"), was = over; if (li === was) return; over = li;
  if (!li || !was || was.parentNode !== li.parentNode || held || Q.d || Date.now() - rolled < 200 || li.matches(".current,.lift,.on") || was.matches(".current,.lift")) return;
  play("btn", () => slide(li, was, "row", {r: .24, z: .82}));
});
fix.btn = () => { unmark("nav"); unmark("row"); };

// ---- 레코드: 도는 빠르기가 부드럽게 바뀌고(멈출 때 관성), 바늘의 자리가 곧 곡의 진행. 배속이면 그만큼 빨리 돎. 다른 화면에 있으면 안 돎
const D = {on: false, id: undefined, speed: 1, w: 0, seen: false}, near = (d) => ((d % 360) + 540) % 360 - 180;       // 처음은 40도: 9초에 한 바퀴
const disc = {th: 0, l: null, all: [], w1: 0, w2: 0, T: 0, node: () => $("cover-label"),
  at(t) { const {th, w1, w2, T} = this; if (!this.l) return [th, 0]; if (T && t < T) { const u = t / T, k = 1 - u; return [th + T * (w2 * u + (w1 - w2) * (1 - k ** 3) / 3), w2 + (w1 - w2) * k * k]; } return [th + T * (w2 + (w1 - w2) / 3) + w2 * (t - T), w2]; },
  now() { return this.at(this.l ? (this.l.currentTime || 0) / 1000 : 0); },
  hold(th, clear) { for (const a of this.all) end(a, false); this.all = []; this.l = null; this.th = th % 360; const n = this.node(); if (n) n.style.rotate = clear ? "" : `${this.th.toFixed(2)}deg`; },
  go(w2, T, w1) {
    const n = this.now(); this.hold(n[0]); Object.assign(this, {w1: w1 ?? n[1], w2, T}); if (!level() || !w2 && !T) return; const el0 = this.node(), fin = this.th + T * (w2 + (this.w1 - w2) / 3); this.l = true;
    if (T) { const k = Math.ceil(T * 30), fr = []; for (let i = 0; i <= k; i++) fr.push(`${this.at(T * i / k)[0].toFixed(3)}deg`); this.all.push(run(el0, {rotate: fr}, {duration: T * 1000, real: true})); }
    if (w2) this.all.push(run(el0, {rotate: [`${fin}deg`, `${fin + 360 * Math.sign(w2)}deg`]}, {duration: 360 / Math.abs(w2) * 1000, iterations: Infinity, delay: T * 1000, fill: "none", real: true}));
    this.l = this.all.at(-1); el0.style.rotate = `${fin.toFixed(3)}deg`;
  }};
let armT = []; const groove = () => -3.5 + 14.1 * clamp(LINE.v, 0, 1), px = () => ($("cover").offsetWidth || 280) / 280;
const go = (n, p, x, a, o) => (a ? mv(n, p).to(x, o) : mv(n, p).set(x));
function lift(up, a, o = {}) { const k = px(), q = {r: up ? .2 : .26, z: up ? 1 : .55, ...o}; go($("arm-lift"), "scale", up ? 1.05 : 1, a, q); go($("arm-shade"), "translate", up ? [7 * k, 13 * k] : [2 * k, 3 * k], a, q); }
function turn(d, a, o) { go($("arm-t"), "rotate", d, a, o); go($("arm-s"), "rotate", d, a, o); }
function arm(how) {                                                               // how: play, pause, swap, wait, seek. 없으면 바로 그 자리에
  armT.forEach(drop); armT = []; const a = !!how && on("rec"); if (!a) { lift(!D.on, false); return turn(D.on ? groove() : -13, false); }
  if (how === "seek") { lift(true, true); return turn(groove(), true, {r: .2}); }
  if (how === "pause") { lift(true, true); armT.push(soon(90, () => turn(-13, true, {r: .62, z: .9}))); return; }
  const wait = how === "swap" ? 330 : 0; if (wait) { lift(true, true); turn(-9, true, {r: .34}); }
  armT.push(soon(wait, () => turn(groove(), true, {r: .5, z: .86})), soon(wait + 330, () => lift(false, true)));
}
const plate = () => has("rec") && taste("now_shape") === "record", eyes = () => S.view === "now" && !S.snap?.video?.on && !document.hidden;
function deck(x) {                                                                // app.js가 재생 상태가 바뀔 때마다, 화면을 옮길 때마다 부름
  if (!can || !S.snap) return; const was = {on: D.on, id: D.id, seen: D.seen}; if (x) Object.assign(D, x); D.seen = eyes(); if (D.id !== was.id) ring.fresh();
  const w = D.on ? Math.min(90, U.deg * (off("speed") ? 1 : D.speed)) : 0, show = plate(); $("cover").classList.toggle("deck", show); if (!show) { if (D.w !== null) { armT.forEach(drop); disc.hold(0, true); D.w = null; } return; }
  const lost = w > 0 && !live.has(disc.l), jump = D.w === null || !was.seen || !D.seen || !level() || lost; if (D.w === w && !jump && D.id === was.id) return; if (D.w === w && was.seen === D.seen && D.id === was.id && !lost) return; const w0 = D.w; D.w = w;
  if (!D.seen) return disc.hold(disc.now()[0]);
  guard("rec", () => {
    if (jump) { disc.hold(disc.now()[0]); disc.go(w, 0); return arm(); }
    if (was.on && !D.on && D.last && !D.paused && !D.wait && LINE.v > .97 && on("end")) return void guard("end", finish);
    if (w !== w0) disc.go(w, D.on === was.on ? .8 : w ? 1.1 : 1.7);
    if (D.id !== was.id) { if (D.on) arm("swap"); else if (was.on) arm("pause"); } else if (D.on !== was.on) { if (D.on) dim(1); arm(D.on ? "play" : "pause"); }
  });
}
fix.rec = () => { armT.forEach(drop); armT = []; disc.hold(0, true); D.w = null; $("cover").classList.remove("deck"); };
// ---- 곡의 끝: 대기열의 마지막 곡이 다 나왔을 때만. 바늘이 끝 홈까지 가서 들리고, 레코드가 천천히 서고, 뒤의 빛이 어두워짐
const dim = (l) => { const g = $("glow"), m = mv(g, "opacity"); if (m.x[0] !== l) m.to(l, {r: l === 1 ? .7 : 1.8}); };
function finish() { armT.forEach(drop); turn(groove() + 4.2, true, {r: .62}); disc.go(0, 3.1); armT = [soon(470, () => lift(true, true)), soon(640, () => { turn(-13, true, {r: 1, z: .96}); dim(.45); })]; }
fix.end = () => { mv($("glow"), "opacity").set(1); arm(); };

// ---- 들은 만큼 새겨지는 홈: 고리 하나가 몇 초에 한 번. 굵기는 그때의 소리 크기(player.loud), 없으면 고르게. 건너뛴 곳은 빈 채로
const ring = {n: 0, heard: new Map(), i: -1, w: 0,
  fresh() { LINE.loud = null; ring.heard.clear(); ring.i = -1; ring.n = 0; if (ring.w) ring.clear(); },
  clear() { const c = $("rings"); c.getContext("2d").clearRect(0, 0, c.width, c.width); },
  size() { const c = $("rings"), show = plate() && U.heard && has("ring") && D.seen; if (c.hidden === show) c.hidden = !show; if (!show) return false; const w = Math.round($("cover").offsetWidth * Math.min(2, devicePixelRatio || 1)); if (!w) return false; const n = Math.max(12, Math.round($("cover").offsetWidth * .125));
    if (w !== ring.w || n !== ring.n) { const old = ring.heard, m = ring.n || n; c.width = c.height = ring.w = w; ring.n = n; ring.heard = new Map(); for (const [i, v] of old) ring.heard.set(Math.round(i / m * n), v); ring.i = ring.i < 0 ? -1 : Math.round(ring.i / m * n); for (const [i, v] of ring.heard) ring.draw(i, v); } return true; },
  draw(i, v) { const c = $("rings"), g = c.getContext("2d"), h = c.width / 2, d = Math.min(2, devicePixelRatio || 1); g.strokeStyle = getComputedStyle(c).color; g.globalAlpha = .07 + .5 * v * v; g.lineWidth = 1.1 * d; g.beginPath(); g.arc(h, h, c.width * .4714 - i * c.width * .118 / ring.n, 0, 7); g.stroke(); },
  cut(v, loud) { if (!D.on || !ring.size()) return; const i = Math.floor(clamp(v, 0, .999) * ring.n); if (i === ring.i) return; const a = i > ring.i && i - ring.i < 3 && ring.i >= 0 ? ring.i + 1 : i; ring.i = i; for (let j = a; j <= i; j++) if (!ring.heard.has(j)) { const x = typeof loud === "number" ? clamp(loud, 0, 1) : .55; ring.heard.set(j, x); ring.draw(j, x); } },
};
fix.ring = () => { $("rings").hidden = true; };

// ---- 재생바와 음량 막대: 원래의 막대(input)는 투명하게 위에 그대로 있어서 누르기, 키보드, 화면 읽어 주기가 전과 같고, 그림만 아래에 따로
class Bar {
  constructor(input, bubble) {
    const i = (c) => el("i", {class: c}); this.input = input; this.box = el("div", {class: "bar"}); input.replaceWith(this.box); this.st = el("div", {class: "bar-st", "aria-hidden": "true"}); this.fi = i("bar-fi"); this.fl = el("div", {class: "bar-fl"}, this.fi); this.tr = el("div", {class: "bar-tr"}, this.fl); this.kb = i("bar-kb"); this.ki = el("div", {class: "bar-ki"}, this.kb);
    this.bub = bubble ? el("div", {class: "bar-bub"}) : null; this.kn = el("div", {class: "bar-kn"}, this.ki, this.bub); this.st.append(this.tr, this.kn); this.box.append(this.st, input); this.v = 0; this.held = false;
    if (this.bub) { mv(this.bub, "opacity").keep = mv(this.bub, "scale").keep = true; mv(this.bub, "opacity").set(0); mv(this.bub, "scale").set(.3); } if (window.ResizeObserver) new ResizeObserver(() => { this.W = this.box.clientWidth; this.show(this.v); }).observe(this.box); this.W = this.box.clientWidth;
    input.addEventListener("pointerdown", (e) => { if (!e.button && !input.disabled) play("seek", () => this.grab(e)); }); window.addEventListener("pointermove", (e) => { if (this.held) play("seek", () => this.drag(e)) || this.let(); }, {passive: true}); for (const n of ["pointerup", "pointercancel", "blur"]) window.addEventListener(n, () => { if (this.held) this.let(); });
    input.addEventListener("input", () => { const was = this.v; this.show(input.value / input.max); if (Math.abs(was - this.v) * this.W > 12 && !this.moving) play("seek", () => this.glide((was - this.v) * this.W)); });
  }
  show(v) { this.v = v; if (!this.W) return; const x = 7 + v * (this.W - 14), at = `${x.toFixed(1)}px`; if (this.at === at) return; this.at = at; this.kn.style.translate = at; this.fl.style.translate = `${(x - this.W).toFixed(1)}px`; if (this.bub && this.held) this.say(); }
  say() { const t = cur(); this.bub.textContent = t ? fmt(this.v * t.duration_ms) : ""; }
  glide(d, o = {r: .3, z: .9}) { for (const n of [this.ki, this.fi]) { const m = mv(n, "translate"), at = m.now()[0][0]; m.set([at + d, 0]).to(0, o); } }
  grab(e) { this.held = true; this.moving = false; this.last = [e.clientX, Date.now()]; this.lean = 0; mv(this.kb, "scale").to(1.4, {r: .26, z: .5}); mv(this.tr, "scale").to([1, 1.5], {r: .26, z: .7}); if (this.bub) { this.say(); mv(this.bub, "scale").to(1, {r: .3, z: .52}); mv(this.bub, "opacity").to(1, {r: .14}); if (D.on && plate() && D.seen) play("rec", () => arm("seek")); } }
  drag(e) {
    const r = this.box.getBoundingClientRect(), x = e.clientX - r.left, over = x - clamp(x, 0, this.W), t = Date.now(); this.moving = true; const f = over ? 16 * (1 - 1 / (Math.abs(over) * .03 + 1)) : 0; this.st.style.transformOrigin = over < 0 ? "100% 50%" : "0 50%"; if (f || this.f) mv(this.st, "scale").set([1 + f / this.W, 1 - f / 60]); this.f = f;
    if (this.bub) { const v = (e.clientX - this.last[0]) / Math.max(4, t - this.last[1]); this.lean = this.lean * .6 + clamp(-v * 26, -30, 30) * .4; if (Math.abs(this.lean) > .8) mv(this.bub, "rotate").to(this.lean, {r: .16}); drop(this.lt); this.lt = after(50, () => { this.lean = 0; mv(this.bub, "rotate").to(0, {r: .42, z: .34}); }); if (D.on && plate() && D.seen) { LINE.v = this.v; play("rec", () => turn(groove(), true, {r: .2})); } } this.last = [e.clientX, t];
  }
  let() {
    this.held = this.moving = false; if (!guard("seek", () => { mv(this.kb, "scale").to(1, {r: .34, z: .48}); mv(this.tr, "scale").to(1, {r: .3, z: .7}); if (this.f) mv(this.st, "scale").to(1, {r: .36, z: .4}); this.f = 0; if (this.bub) { mv(this.bub, "scale").to(.3, {r: .24}); mv(this.bub, "opacity").to(0, {r: .16}); } })) return;
    if (this.bub && D.on && plate() && D.seen) play("rec", () => { LINE.v = this.v; armT.forEach(drop); armT = []; lift(false, true); turn(groove(), true, {r: .2}); });
  }
}
const LINE = {v: 0, dur: 0, t: 0, seek: null, vol: null};
function look() {                                                                 // 설정이나 '움직임 줄이기'가 바뀔 때: 모양을 맞춤. 끄면 원래 막대와 원래 레코드
  if (!can || !S.snap) return; const show = has("seek"); if (show && !LINE.seek) guard("seek", () => { LINE.seek = new Bar($("seek"), true); LINE.vol = new Bar($("volume")); });
  for (const b of [LINE.seek, LINE.vol]) if (b) b.box.classList.toggle("drawn", show); if (!level()) settle(); deck(); bars();
}
fix.seek = () => { for (const b of [LINE.seek, LINE.vol]) if (b) { b.held = false; b.box.classList.remove("drawn"); } };
function bars() { const b = LINE.vol, i = $("volume"); if (b && !b.held) b.show(i.value / i.max); }
function line(v, dur, loud) { LINE.v = v; if (loud != null) LINE.loud = loud; LINE.dur = dur; if (!can) return; if (D.w > 0 && D.seen && !live.has(disc.l) && level()) deck(); if (LINE.seek && !S.seeking) LINE.seek.show(v); if (D.on && D.w !== null && D.seen && !armT.some((c) => clocks.has(c)) && !LINE.seek?.held && !mv($("arm-t"), "rotate").a) guard("rec", () => turn(groove(), false)); if (D.seen) guard("ring", () => ring.cut(v, LINE.loud)); step(); }
function step() {                                                                 // 소식은 1초마다 와서 그 사이를 이어 셈. 화면의 점 하나만큼 갈 때만 다시 그리고, 멈춰 있으면 아무것도 안 함
  clearTimeout(LINE.t); const b = LINE.seek; if (!b || !D.on || !LINE.dur || S.seeking || !on("seek") || S.snap?.video?.on) return;
  LINE.t = setTimeout(() => { if (!S.seeking && S.snap) b.show(clamp(songPos() / LINE.dur, 0, 1)); step(); }, clamp(LINE.dur / Math.max(1, b.W || 1) / (devicePixelRatio || 1) / (D.speed || 1), 200, 1000));
}

// ---- 날아가는 커버: 늘 하나뿐. 가로와 세로의 빠르기가 달라 휘어지고, 닿는 순간의 레코드 각도로 돌아서 붙음
const F = {el: null, t: null, hide: null, give: null, old: null, back: null};      // old: 날아온 것이 닿을 때까지 새 커버를 덮고 있는 옛 커버. 못 닿고 끊겨도 반드시 걷어야 함
function flyOff() { drop(F.t); drop(F.give); F.t = F.give = null; F.el?.remove(); if (F.hide) F.hide.style.opacity = ""; F.old?.remove(); F.back?.(); F.el = F.hide = F.old = F.back = null; }
// 돌고 있는 레코드의 라벨은 둘러싼 네모가 45도에서 1.41배까지 커짐: 도는 각도만큼 되돌려 진짜 크기를 셈
const rectOf = (n) => { const r = n.getBoundingClientRect(), t = (parseFloat(getComputedStyle(n).rotate) || 0) * Math.PI / 180; return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width / (Math.abs(Math.cos(t)) + Math.abs(Math.sin(t)))}; };
// 채팅이나 메뉴가 화면을 덮고 있으면(S.peek) 날리지 않음: 그 위로 지나감. 날렸으면 true
function fly(src, from, to, {round, hide, onto, was, ms = 400, land, back}) {      // hide: 닿을 때까지 숨길 칸 / onto: 그대로 있다가, 위에 내려앉으면 살짝 눌리는 칸 / back: 닿았든 끊겼든 되돌릴 것
  flyOff(); F.back = back || null; if (S.peek) { flyOff(); return false; } const w = Math.max(from.w, to.w), X = F.el = el("div", {class: "flyx", "aria-hidden": "true"}), Y = el("div", {class: "flyx"}), C = el("div", {class: "fly"}, typeof src === "string" ? el("img", {src, alt: ""}) : null), dot = el("i"); if (typeof src !== "string") C.style.background = src.bg; C.append(dot); Y.append(C); X.append(Y); document.body.append(X); C.style.width = C.style.height = `${w}px`; C.style.margin = `${-w / 2}px`;
  const sq = `${Math.min(50, 13 * U.r)}%`, r0 = was ? "50%" : sq, r1 = round ? "50%" : sq, slow = ms / 400, due = onto ? ms : ms * 1.12; C.style.borderRadius = r1; run(C, {borderRadius: [r0, r1]}, {duration: 240}); run(dot, {opacity: round ? [0, 0, 1] : [1, 0]}, {duration: round ? ms : 160}); dot.style.opacity = round ? 1 : 0;
  mv(X, "translate").set([from.x, 0]).to([to.x, 0], {r: .33 * slow}); mv(Y, "translate").set([0, from.y]).to([0, to.y], {r: .26 * slow}); mv(C, "scale").set(from.w / w).to(to.w / w, {r: .31 * slow}); mv(C, "rotate").set(was ? near(disc.now()[0]) : 0).to(round && plate() ? near(disc.at((disc.l ? (disc.l.currentTime || 0) / 1000 : 0) + due / 1000 / U.sp)[0]) : 0, {r: .37 * slow});
  if (onto) { run(C, {opacity: [1, 1, 0], offset: [0, .8, 1]}, {duration: ms}); F.give = soon(ms * .8, () => mv(onto, "scale").to(1, {v: -3.2, r: .32, z: .5})); }
  if (hide) { hide.style.opacity = 0; F.hide = hide; } F.t = soon(due, () => { flyOff(); land?.(); }); return true;      // due: 스프링이 1점 안으로 가라앉은 뒤에 진짜 커버로 바꿔야 튀지 않음
}
const coverOf = () => { const i = $("cover-img"); return i.hidden || !i.getAttribute("src") ? {bg: $("cover-label").style.background || "#22202c"} : i.getAttribute("src"); };
// 메뉴를 옮길 때: 지금 곡의 커버가 레코드에서 목록의 그 줄(없으면 재생바의 커버 위)로, 돌아올 때는 거꾸로
const here = (v) => { const li = document.querySelector(`#view-${v} li[data-mark] .sw, #view-${v} li.current .sw`), n = li && inView([li], 1)[0] || $("bar-cover"); return n?.offsetParent ? n : null; };
const flat = (v) => ["now", "queue", "pick", "find", "mine", "library", "tools"].includes(v);
const bare = () => { for (const n of document.querySelectorAll("#cover-label .was")) n.remove(); };
function leave(v, from) { flyOff(); bare(); if (v === from || !on("cover") || !flat(v) || !flat(from) || v !== "now" && from !== "now" || !cur() || S.snap?.video?.on) return null; let x = null; guard("cover", () => { const n = from === "now" ? $("cover-label") : here(from); if (n?.offsetParent) x = {from: rectOf(n), src: coverOf(), round: from === "now" && taste("now_shape") === "record"}; }); return x; }
function arrive(x, v) {
  if (v === "now") { const l = $("cover-label"); if (!l.offsetParent) return; bare(); const kids = [...l.children]; flyOff(); for (const k of kids) k.style.opacity = 0; return fly(x.src, x.from, rectOf(l), {round: taste("now_shape") === "record", hide: l, back: () => { for (const k of kids) k.style.opacity = ""; }, land: () => { play("rec", () => mv(l, "scale").to(1, {v: -.9, r: .26, z: .55})); }}); }
  const n = here(v); if (n) fly(x.src, x.from, rectOf(n), {was: x.round, [n === $("bar-cover") ? "onto" : "hide"]: n});
}
fix.cover = () => { flyOff(); bare(); still($("bar-cover")); for (const k of $("cover-label").children) k.style.opacity = ""; };

// ---- 곡이 바뀔 때: 다음 곡 목록에 있던 커버면 날아가 레코드에 붙고, 색이 번지고, 제목이 낱말씩 들어옴. 이전 곡은 반대쪽에서. 버거운 컴퓨터에서는 다음부터 저절로 가볍게(겹쳐 바꾸기만)
const SONG = {light: false, dir: 1}; wire("click", (e) => { const a = e.target.closest?.("[data-act=prev], [data-act=next]")?.dataset.act; if (a) { SONG.dir = a === "prev" ? -1 : 1; SONG.at = Date.now(); } });
function before(t) {
  if (S.songId === undefined || S.songId === (t?.id ?? null) || !t || !S.songId || S.view !== "now" || S.snap?.video?.on || !on("song")) return null; let x = null;
  guard("song", () => { const card = [...$("up-list").children].find((li) => li.dataset.song && li.dataset.song === coverKey(t))?.querySelector(".sw"), dir = Date.now() - (SONG.at || 0) < 3000 ? SONG.dir : 1;
    x = {dir, title: $("np-title").textContent, artist: $("np-artist").textContent, src: coverOf(), card: dir > 0 && card?.offsetParent ? rectOf(card) : null, up: new Map([...$("up-list").children].filter((li) => li.dataset.song).map((li) => [li.dataset.song, [li.offsetLeft, li.offsetTop]])), box: {t: $("np-title").offsetTop, a: $("np-artist").offsetTop, h: $("np-title").offsetHeight}}; SONG.at = 0; }); return x;
}
function song(x, t) {
  flyOff(); for (const n of document.querySelectorAll("#np-info .was, #cover-label .was")) n.remove(); hush(1300); const h = $("np-title"), p = $("np-artist"), info = $("np-info"), d = x.dir; if (!h.offsetParent) return coverIn(x, t);
  for (const [c, text, top] of [["np-title was", x.title, x.box.t], ["np-artist was", x.artist, x.box.a]]) { const g = el(c.startsWith("np-t") ? "h1" : "p", {class: c, "aria-hidden": "true", text}); g.style.top = `${top}px`; info.append(g); mv(g, "translate").to([-34 * d, 0], {r: .4}); mv(g, "opacity").to(0, {r: .15, done: () => g.remove()}); }
  const parts = SONG.light ? [h] : words(h), late = (i) => 80 + Math.min(i, 7) * 34; [...parts, p].forEach((n, i, all) => { mv(n, "translate").set([38 * d, 0]).to(0, {r: .46, z: .8, wait: late(i)}); mv(n, "opacity").set(0).to(1, {r: .3, wait: late(i), done: i === all.length - 1 ? () => plain(h) : null}); });
  coverIn(x, t); const ups = [...$("up-list").children].filter((li) => li.dataset.song); ups.forEach((li, i) => { const o = x.up.get(li.dataset.song), wait = i * 22, dx = o ? o[0] - li.offsetLeft : 0, dy = o ? o[1] - li.offsetTop : 0; if (o && !dx && !dy) return;
    if (o && !(dx && dy)) return void mv(li, "translate").set([dx, dy]).to(0, {r: .42, z: .84, wait}); mv(li, "translate").set([(o ? dy > 0 ? 1 : -1 : d) * 40, 0]).to(0, {r: .44, z: .9, wait: 60 + wait}); mv(li, "opacity").set(0).to(1, {r: .34, wait: 60 + wait}); });
  const bi = $("bar-img"); if (!bi.hidden) { mv(bi, "scale").set(1.22).to(1, {r: .44}); mv(bi, "opacity").set(0).to(1, {r: .34}); } watch();
}
function coverIn(x, t) {                                                          // 옛 커버를 새 커버 위에 한 장 덮어 두고, 날아온 것이 닿으면(아니면 바로) 걷음
  const l = $("cover-label"); if (!l.offsetParent) return; const old = typeof x.src === "string" ? el("img", {class: "was", src: x.src, alt: ""}) : el("i", {class: "was"}); if (typeof x.src !== "string") old.style.background = x.src.bg; l.append(old);
  const off1 = (r) => mv(old, "opacity").to(0, {r, done: () => old.remove()}), src = t.cover && imgSrc(t.cover); if (x.card && src && !SONG.light && fly(src, x.card, rectOf(l), {round: taste("now_shape") === "record", ms: 500, land: () => { mv(l, "scale").to(1, {v: -1.1, r: .3, z: .5}); }})) { mv(old, "opacity").to(.35, {r: .5}); F.old = old; } else off1(.4);
}
function words(h) { const t = h.textContent, bits = t.split(" "); if (bits.length > 24) return [h]; const out = []; h.replaceChildren(...bits.flatMap((w, i) => { const s = el("span", {class: "word", text: w}); out.push(s); return i ? [" ", s] : [s]; })); return out; }
function plain(h) { if (h.querySelector(".word")) h.textContent = h.textContent; }
function glow() {                                                                 // 뒤의 색: 바뀌기 전 그림을 한 장 떠서 위에 두고 걷음
  const c = $("glow"); if (c.hidden || !c.offsetParent) return; document.querySelector(".glow.was")?.remove(); const o = el("canvas", {class: "glow was", width: c.width, height: c.height, "aria-hidden": "true"}); o.getContext("2d").drawImage(c, 0, 0); c.after(o); mv(o, "opacity").to(0, {r: 1.1, done: () => o.remove()}); if (!SONG.light) { mv(c, "opacity").set(.2).to(1, {r: 1.1}); }
}
function watch() { let n = 0, t0 = 0; const f = (t) => { t0 ||= t; n++; if (t - t0 < 500 && level()) requestAnimationFrame(f); else if (t - t0 >= 500 && t - t0 < 1500 && n < 20) SONG.light = true; }; requestAnimationFrame(f); }      // 0.5초에 스무 장이 안 되면 버거운 것
fix.menu = () => { $("main").classList.remove("hush"); for (const s of document.querySelectorAll(".view")) still(s); };
fix.song = () => { $("main").classList.remove("hush"); flyOff(); for (const n of document.querySelectorAll("#np-info .was, #cover-label .was, .glow.was")) n.remove(); plain($("np-title")); for (const id of ["np-title", "np-artist", "bar-img", "glow", "cover-label"]) still($(id)); for (const li of $("up-list").children) still(li); };
function came(box) { inView(box.querySelectorAll("li"), 14).forEach((li, i) => { mv(li, "opacity").set(0).to(1, {r: .3, wait: i * 14}); }); }

// ---- 영상 볼 때: 틀어 두고 마우스를 가만히 두면 둘레가 어두워지고, 영상의 테두리 색이 밖으로 번짐. 채팅은 안 어두워짐
// 빛(#vd-amb)은 플레이어보다 넓은 칸에 backdrop-filter로 흐리게 한 것. 플레이어 자리는 clip-path로 뚫어서 위에 아무것도 안 그림. 윈도우(크로뮴)에서는 clip-path가 있으면 끝을 흐리는 mask가 무시되어서, 뚫린 모양까지 mask로. 색은 어디서도 안 읽음(화면을 그리는 부분이 바로 번지게 함). 안 되는 곳에서는 썸네일의 한 색(#vd-halo)
const AMB = 120, GLOWS = typeof CSS !== "undefined" && (CSS.supports?.("backdrop-filter", "blur(1px)") || CSS.supports?.("-webkit-backdrop-filter", "blur(1px)"));
const CHROME = /Chrome\//.test(typeof navigator === "undefined" ? "" : navigator.userAgent || "");
const hole4 = (x, y, w, h, q) => `M${x + q} ${y}H${x + w - q}Q${x + w} ${y} ${x + w} ${y + q}V${y + h - q}Q${x + w} ${y + h} ${x + w - q} ${y + h}H${x + q}Q${x} ${y + h} ${x} ${y + h - q}V${y + q}Q${x} ${y} ${x + q} ${y}Z`;
function amb(n, b, [sl, st, sr, sb], full) {
  const l = Math.round(Math.max(sl, b.left - AMB)), t = Math.round(Math.max(st, b.top - AMB)), r = Math.round(Math.min(sr, b.left + b.width + AMB)), d = Math.round(Math.min(sb, b.top + b.height + AMB)), w = r - l, h = d - t, x = b.left - l, y = b.top - t, round = full ? 0 : Math.min(14 * (parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--r")) || 0), b.height / 2);
  const cut = `M0 0H${w}V${h}H0Z ${hole4(x, y, b.width, b.height, round)}`, shape = CHROME ? `url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}"><path fill-rule="evenodd" d="${cut}"/></svg>`)}"),` : "";
  const m = `${shape}linear-gradient(to right,transparent,#000 ${x}px,#000 ${x + b.width}px,transparent),linear-gradient(to bottom,transparent,#000 ${y}px,#000 ${y + b.height}px,transparent)`; Object.assign(n.style, {left: `${l}px`, top: `${t}px`, width: `${w}px`, height: `${h}px`, clipPath: CHROME ? "" : `path(evenodd,"${cut}")`, webkitMaskImage: m, maskImage: m}); n.style.webkitMaskComposite = "source-in"; n.style.maskComposite = "intersect"; n.classList.toggle("full", full);
}
// 전체 화면은 넓어서 다 흐리면 무거움: 영상 옆(위아래)의 빈 띠 두 개만. 띠에는 영상의 가장자리(DIP)까지 넣어야 그 색이 번지고, 그 부분은 가려서 안 보임
const DIP = 100;
function bands(list, b, [sl, st, sr, sb]) {
  const wide = b.left - sl > 1 || sr - b.left - b.width > 1, a0 = wide ? sl : st, a1 = wide ? sr : sb, b0 = wide ? b.left : b.top, b1 = b0 + (wide ? b.width : b.height), dip = Math.min(DIP, (b1 - b0) / 2);
  list.forEach((n, i) => {
    const from = Math.round(i ? b1 - dip : Math.max(a0, b0 - AMB)), to = Math.round(i ? Math.min(a1, b1 + AMB) : b0 + dip), edge = Math.round((i ? b1 : b0) - from), len = to - from, gap = i ? len - edge : edge, m = `linear-gradient(to ${wide ? "right" : "bottom"},${i ? `transparent ${edge}px,#000 ${edge}px,transparent` : `transparent,#000 ${edge}px,transparent ${edge}px`})`;
    Object.assign(n.style, {display: gap > 1 ? "" : "none", left: `${wide ? from : b.left}px`, top: `${wide ? b.top : from}px`, width: `${wide ? len : b.width}px`, height: `${wide ? b.height : len}px`, clipPath: "", webkitMaskImage: m, maskImage: m}); n.classList.toggle("full", true); });
}
const C = {veil: null, halo: null, more: null, tired: {}, rect: null, on: false, awake: true, t: null, key: ""};
function cine(rect, playing, room, full) {                                                    // video.js가 플레이어를 놓을 때마다(1초에 다섯 번) 부름. 바뀐 것이 있을 때만 일함
  const show = !!rect && has("cine"); if (!show && !C.veil) return; C.on = show; C.playing = playing; if (!C.veil) { const mk = (id) => el("div", {id, class: id, "aria-hidden": "true"}); C.veil = mk("vd-veil"); C.halo = mk(GLOWS ? "vd-amb" : "vd-halo"); C.more = GLOWS ? el("div", {class: "vd-amb full", "aria-hidden": "true"}) : null; $("vd-box").before(C.veil); GLOWS ? $("vd-box").after(C.halo, C.more) : $("vd-box").before(C.halo); for (const n of [C.veil, C.halo, C.more].filter(Boolean)) { mv(n, "opacity").keep = true; mv(n, "opacity").set(0); } }
  document.body.classList.toggle("vd-lit", show); if (show) { const a = document.querySelector(".aside")?.getBoundingClientRect(), hole = a?.width && a.left > rect.left ? `${Math.round(a.left)}px ${Math.round(a.top)}px, ${Math.round(a.left)}px ${Math.round(a.bottom)}px, 100% ${Math.round(a.bottom)}px, 100% 100%` : "100% 0, 100% 100%", key = [rect.left, rect.top, rect.width, rect.height, hole, S.tint, room, full, document.documentElement.style.getPropertyValue("--r")].join(); if (key !== C.key) { C.key = key; C.full = !!full; if (GLOWS && full) bands([C.halo, C.more], rect, room); else if (GLOWS) { C.halo.style.display = ""; C.more.style.display = "none"; amb(C.halo, rect, room, false); } else Object.assign(C.halo.style, {left: `${rect.left}px`, top: `${rect.top}px`, width: `${rect.width}px`, height: `${rect.height}px`, color: S.tint || "var(--accent)"}); C.veil.style.clipPath = `polygon(0 0, ${hole}, 0 100%)`; } }
  guard("cine", shade);
}
function shade() { const dark = C.on && C.playing && !C.awake ? (document.documentElement.classList.contains("light") ? .42 : .62) : 0, lit = C.on && C.playing && !C.tired[C.full ? "full" : "win"] ? (GLOWS ? 1 : dark ? .75 : .4) : 0; document.body.classList.toggle("vd-dim", !!dark); for (const [n, x, r] of [[C.veil, dark, dark ? 1.1 : .3], [C.halo, lit, 1.4], [C.more, lit, 1.4]]) { if (!n) continue; const m = mv(n, "opacity"); if (m.x[0] !== x) m.to(x, {r}); } if (lit && GLOWS) feel(); }
// 빛을 켠 채로 1초에 스물네 장을 두 번 이어서 못 그리면 이 컴퓨터에는 버거운 것: 이 크기에서는 앱을 다시 켤 때까지 빛을 안 켬
function feel() {
  if (C.feel || document.hidden) return; let n = 0, t0 = 0, bad = 0; const how = C.full, key = how ? "full" : "win"; C.feel = true;
  const f = (t) => {
    if (!C.on || !C.playing || C.full !== how || document.hidden || !C.halo) { C.feel = false; return; }
    t0 ||= t; n++; if (t - t0 < 1000) return requestAnimationFrame(f);
    bad = n < 24 ? bad + 1 : 0; if (bad > 1) { C.feel = false; C.tired[key] = true; return shade(); }
    if (!bad) { setTimeout(() => { C.feel = false; }, 20000); return; } n = 0; t0 = 0; requestAnimationFrame(f); };
  setTimeout(() => requestAnimationFrame(f), 1500);
}
function wake() { if (!C.on) return; drop(C.t); if (!C.awake) { C.awake = true; play("cine", shade); } C.t = play("cine", () => { C.t = after(2200, () => { C.awake = false; if (C.on) shade(); }); }) ? C.t : null; }
wire("pointermove", wake); wire("keydown", wake); fix.cine = () => { document.body.classList.remove("vd-lit", "vd-dim"); C.key = ""; C.veil?.remove(); C.halo?.remove(); C.more?.remove(); C.veil = C.halo = C.more = null; };

// ---- 음량: 소리 줄기가 하나씩 나오고, 0이면 엑스로
function vol(b, was, l) {
  const w = [["w1", was > 0, l > 0], ["w2", was === 2, l === 2], ["xx", was === 0, l === 0]];
  w.forEach(([c, a, s], i) => { const p = b.querySelector(`.${c}`); if (a === s) return; const o = mv(p, "opacity"), k = mv(p, "scale"); if (!o.a) o.x = [a ? 1 : 0]; if (!k.a) k.x = a ? [1, 1] : [.4, .4];
    const clean = () => { p.style.opacity = p.style.scale = ""; }; o.keep = true; o.to(s ? 1 : 0, {r: s ? .14 : .12, done: clean}); k.to(s ? 1 : .4, {r: .32, z: s ? .42 : 1, wait: s && i === 1 ? 40 : 0, done: clean}); });
  mv(b.querySelector("svg"), "rotate").to(0, {v: l ? 160 : -260, r: .3, z: .35});
}
fix.vol = () => { for (const p of $("mute-btn").querySelectorAll("path")) p.style.opacity = p.style.scale = ""; };

// ---- 하트: 안에서부터 차오르며 톡 튀고 조각이 퍼짐. 빼면 고개를 저음
function heart(b, add) {
  const f = b.querySelector(".f"), svg = b.querySelector("svg"), P0 = f.getAttribute("d"), more = level() === 2; b.querySelectorAll(".bit,.ring").forEach((e) => e.remove());
  const fill = (from, to, r, z) => { const s = spring(from, 0, to, r, zz(z)), T = rest(s, to, .004); run(f, {scale: Array.from({length: 21}, (_, i) => Math.max(0, i === 20 ? to : s(T * i / 20)[0]).toFixed(3))}, {duration: T * 1000}); };
  if (!add) { fill(1, 0, .24, 1); mv(svg, "rotate").to(0, {v: 420, r: .26, z: .22}); return; }
  fill(0, 1, .3, .5); mv(svg, "scale").set(.72).to(1, {v: 9, r: .42, z: .34});
  const ring = el("i", {class: "ring"}); b.append(ring); run(ring, {scale: ["0.3", "1.45"], opacity: [.9, 0]}, {duration: 420, easing: "cubic-bezier(.1,.7,.3,1)", done: () => ring.remove()});
  const n = more ? 16 : 9, col = ["#FF5C7A", "#FFB3C1", "var(--accent)", "#FFD27A"];
  for (let i = 0; i < n; i++) {                                                   // 조각: 튕겨 나갔다가 공기에 느려지고, 무게로 떨어짐
    const h = i % 3 === 0, e = el("i", {class: h ? "bit h" : "bit"}), g = -Math.PI / 2 + (i + Math.random() * .7 - .35) / n * Math.PI * 2, v = (100 + Math.random() * 75) * (more ? 1.25 : 1), T = .62 + Math.random() * .2, fr = {translate: [], scale: [], rotate: [], opacity: []};
    e.style.setProperty("--c", col[i % 4]); if (h) e.innerHTML = `<svg viewBox="0 0 24 24"><path d="${P0}"/></svg>`; b.append(e);
    for (let s = 0; s <= 16; s++) { const t = T * s / 16, d = v * (1 - Math.exp(-4.5 * t)) / 4.5 + 9; fr.translate.push(`${(Math.cos(g) * d).toFixed(1)}px ${(Math.sin(g) * d + 80 * t * t).toFixed(1)}px`); fr.scale.push((Math.min(1, s / 2) * (1 - (s / 16) ** 3)).toFixed(3)); fr.rotate.push((h ? (Math.cos(g) * 70 * t).toFixed(1) : 0) + "deg"); fr.opacity.push(s < 11 ? 1 : (16 - s) / 5); }
    run(e, fr, {duration: T * 1000, done: () => e.remove()});
  }
}
fix.heart = () => { for (const e of document.querySelectorAll(":is(.heart,.heart-i) :is(.bit,.ring)")) e.remove(); };

// ---- 재생 화면의 가사 세 줄: 다음 줄이 올라오며 커지고, 지나간 줄은 위로 물러남. 글은 이미 바뀌어 있음. was: 맨 위에 있던 줄
function lyric(was) {
  const box = $("lyrics"), [a, b, c] = ["ly-prev", "ly-now", "ly-next"].map($); if (!b.offsetParent) return; for (const g of box.querySelectorAll(".ly-gone")) g.remove(); const mid = (p) => p.offsetTop + p.offsetHeight / 2, size = (p) => parseFloat(getComputedStyle(p).fontSize) || 14, k = size(b) / Math.max(1, size(c)), o = {r: .5, z: .92};
  if (!c.offsetParent) { mv(b, "translate").set([0, b.offsetHeight * .7]).to(0, o); mv(b, "opacity").set(0).to(1, {r: .4}); return; }
  if (was) { const g = el("p", {class: "ly-gone", "aria-hidden": "true", text: was}); g.style.top = `${a.offsetTop}px`; box.append(g); mv(g, "translate").to([0, -a.offsetHeight], o); mv(g, "opacity").to(0, {r: .3, done: () => g.remove()}); }
  mv(a, "translate").set([0, mid(b) - mid(a)]).to(0, o); mv(a, "scale").set(k).to(1, {r: .5, z: .86}); mv(b, "translate").set([0, mid(c) - mid(b)]).to(0, {...o, wait: 40}); mv(b, "scale").set(1 / k).to(1, {r: .5, z: .86, wait: 40}); mv(c, "translate").set([0, c.offsetHeight]).to(0, {...o, wait: 80}); mv(c, "opacity").set(0).to(1, {r: .4, wait: 80});
}
fix.lyric = () => { for (const g of document.querySelectorAll(".ly-gone")) g.remove(); for (const id of ["ly-prev", "ly-now", "ly-next"]) still($(id)); };

// ---- 숫자: 바뀐 자리만 굴러감. 글은 처음부터 새 글이고(옛 숫자는 data로만), 끝나면 글자 하나로 돌아감
function roll(node, was, text) {
  const up = (parseInt(text.replace(/\D/g, ""), 10) || 0) >= (parseInt(was.replace(/\D/g, ""), 10) || 0) ? 1 : -1, pad = was.length - text.length, bits = [...text].map((c, i) => { const o = was[i + pad] ?? ""; return c === o ? c : el("span", {class: "roll", "data-was": /\d/.test(o) ? o : ""}, el("i", {text: c})); }), h = node.offsetHeight * .8 || 14;
  node.replaceChildren(...bits); node._roll = text; const now = bits.filter((b) => typeof b !== "string");
  now.forEach((b, i) => { const done = i === now.length - 1 ? () => { if (node._roll === text && node.textContent === text) node.textContent = text; } : null; new Mover(b, "translate", "::before").set(0).to([0, -up * h], {r: .3}); new Mover(b, "opacity", "::before").set(1).to(0, {r: .18}); mv(b.firstChild, "translate").set([0, up * h]).to(0, {r: .32, z: .86, done}); mv(b.firstChild, "opacity").set(0).to(1, {r: .2}); });
}
wire("pointerover", (e) => { if (e.pointerType === "mouse") S.overBar = !!e.target.closest?.(".progress-wrap"); });

// ---- 잘린 제목: 넘칠 때만, 마우스를 올린 동안만 한 번 흘러감
let glide = null, glideT = null; const LONG = ".tl-title, #bar-title";
function unglide() { drop(glideT); glideT = null; const g = glide; glide = null; if (!g) return; const x = g.m.now()[0]; g.m.stop(); if (!g.node.isConnected || g.s.parentNode !== g.node) return; g.done(x); }
wire("pointerover", (e) => {
  if (e.pointerType !== "mouse") return; const row = e.target.closest?.(".track-list li, .up-next li, .pl-song"), t = row?.querySelector(LONG); if (t && t === (glide?.node || glideT?.node)) return; unglide(); if (!t || held || !on("long")) return;
  guard("long", () => { glideT = after(280, () => { glideT = null; if (t.isConnected && t.scrollWidth - t.clientWidth > 3) flow(t); }); glideT.node = t; });
});
document.documentElement?.addEventListener?.("pointerleave", unglide);
function flow(t) {
  const text = t.textContent, d = t.scrollWidth - t.clientWidth + 12, s = el("span", {class: "flow", text}); t.replaceChildren(s); t.classList.add("flowing"); const T = d / 48 * 1000 + 500, back = () => { if (s.parentNode === t) { t.textContent = text; } t.classList.remove("flowing"); };
  const a = run(s, {translate: ["0px 0px", `${-d}px 0px`]}, {duration: T, real: true, easing: "cubic-bezier(.35,0,.6,1)", done: () => { s.style.translate = `${-d}px 0px`; }}), m = {stop: () => a && end(a, false), now: () => [[parseFloat(getComputedStyle(s).translate) || 0, 0]]};
  glide = {node: t, s, m, done: (x) => { if (!play("long", () => mv(s, "translate").set([x[0], 0]).to(0, {r: .5, done: back}))) back(); }};
}
fix.long = () => { glide = null; for (const t of document.querySelectorAll(".flowing")) { const s = t.querySelector(".flow"); if (s) t.textContent = s.textContent; t.classList.remove("flowing"); } };

// ---- 링크 복사: 글자가 '복사했어요'로 굴러 바뀌고 체크가 그려짐 / 안 읽은 수: 톡
function tick() { run($("copied-tick").firstElementChild, {strokeDashoffset: [21, 0]}, {duration: 300, easing: "cubic-bezier(.3,.7,.3,1)"}); }
function relabel(was, b = $("copy-again")) {                                                           // 글자는 이미 바뀌어 있음. 옛 글자를 한 장 위로 보냄
  const s = b.firstElementChild; for (const x of b.querySelectorAll(".bye")) x.remove(); const o = el("span", {class: "bye", "aria-hidden": "true", text: was}); b.append(o);
  mv(o, "translate").to([0, -22], {r: .3}); mv(o, "opacity").to(0, {r: .16, done: () => o.remove()}); mv(s, "translate").set([0, 22]).to(0, {r: .32, z: .82});
}
fix.copy = () => { for (const x of document.querySelectorAll("#copy-again .bye")) x.remove(); };
function pop(node, fresh) { const m = mv(node, "scale"); if (fresh) m.set(.2); m.to(1, {v: 5, r: .3, z: .42}); }

// ---- 메뉴를 옮길 때: 새 화면이 메뉴의 차례 쪽에서 들어오고 보이는 줄이 조금씩 늦게 따라옴. 유튜브 화면은 안 움직임(플레이어의 자리를 재야 해서)
// 다 보이는 화면이면 움직이는 동안 스크롤 막대가 잠깐 나왔다 들어가지 않게
let calmT = null; function hush(ms) { const m = $("main"); if (m.classList.contains("hush")) { drop(calmT); } else if (m.scrollHeight > m.clientHeight + 1) return; m.classList.add("hush"); calmT = soon(ms, () => m.classList.remove("hush")); }
const spot = (v) => [...document.querySelectorAll(".nav-item")].findIndex((b) => b.dataset.view === (v === "lyrics" ? "now" : v));
function inView(nodes, most) { const m = $("main").getBoundingClientRect(), out = []; for (const n of nodes) { if (!n.offsetParent) continue; const r = n.getBoundingClientRect(); if (r.top > m.bottom) break; if (r.bottom > m.top) out.push(n); if (out.length >= most) break; } return out; }
function enter(v, from) {
  const s = $(`view-${v}`); if (!s || s.hidden || v === "lock" || from === "lock" || S.snap?.video?.on && v === "now") return; const d = v === "lyrics" || from === "lyrics" ? (v === "lyrics" ? 1 : -1) : spot(v) >= spot(from) ? 1 : -1;
  hush(700); mv(s, "translate").set([0, d * 22]).to(0, {r: .3}); mv(s, "opacity").set(0).to(1, {r: .2});
  const rows = v === "lyrics" ? [] : inView(s.querySelectorAll(".track-list li, .up-next li"), 14); rows.forEach((li, i) => { const n = d > 0 ? i : rows.length - 1 - i; mv(li, "translate").set([0, d * (4 + n * 3)]).to(0, {r: .34, wait: n * 11}); });
}
// ---- 고르는 단추 줄(.seg): 바탕이 새로 고른 곳으로 미끄러짐. 음악 고르기는 아래의 목록도 그쪽에서 들어옴
wire("click", (e) => {
  const b = e.target.closest?.(".seg button"), seg = b?.parentNode, was = seg?.querySelector(".on"); if (!b || !was || was === b || !on("tab")) return; const x = was.offsetLeft, w = was.offsetWidth, tab = b.dataset.pick;
  requestAnimationFrame(() => play("tab", () => {
    const now = seg.querySelector(".on"); if (!seg.isConnected || !now || now === was) return; const dx = x + w / 2 - now.offsetLeft - now.offsetWidth / 2; slide(now, was, "seg-on", {r: .3, z: .84}); if (!tab) return;
    const box = $("pick-body"), d = Math.sign(-dx) || 1; mv(box, "translate").set([d * 30, 0]).to(0, {r: .32}); mv(box, "opacity").set(0).to(1, {r: .22});
  }));
});
fix.tab = () => { unmark("seg-on"); still($("pick-body")); };

// ---- 서버 채팅을 옮길 때: 그 방이 옆에서 들어옴
function room(was, id) {
  const bar = $("room-bar"), all = [...bar.children], a = all.find((b) => b.dataset.room === was), b = all.find((x) => x.dataset.room === id), d = a && b && all.indexOf(a) > all.indexOf(b) ? -1 : 1, c = S.roomEls.get(id); if (!b) return;
  if (!c || c.root.hidden) return; mv(c.name, "translate").set([d * 22, 0]).to(0, {r: .3}); mv(c.name, "opacity").set(0).to(1, {r: .22}); mv(c.body, "translate").set([d * Math.min(90, c.body.offsetWidth * .35), 0]).to(0, {r: .32, z: .95}); mv(c.body, "opacity").set(0).to(1, {r: .2});
}
fix.room = () => { for (const c of S.roomEls.values()) { still(c.name); still(c.body); } };
// 오른쪽 창의 탭과 목록이 바뀔 때: 새 것이 가는 쪽에서 조금 밀려 들어옴
function page(box, d) { if (!box || box.hidden) return; mv(box, "translate").set([d * 26, 0]).to(0, {r: .3}); mv(box, "opacity").set(0).to(1, {r: .2}); }
const PAGES = ["rooms", "tab-chat", "tab-servers", "tab-friends", "tab-people", "sheet"], tabWas = fix.tab; fix.tab = () => { tabWas(); for (const id of PAGES) still($(id)); };

// ---- 채팅에 글이 올 때: 앞의 글이 한 덩어리로 올라가고, 내 글은 입력 칸 쪽에서. 맨 아래를 보고 있을 때만(그건 app.js가 봄)
function say(log, n, mine) {
  const rows = [...log.querySelectorAll(".msg")], h = n.offsetHeight + (parseFloat(getComputedStyle(log).rowGap) || 0), i = rows.indexOf(n), top = log.scrollTop + log.offsetTop - h;
  for (let k = i - 1; k >= 0 && rows[k].offsetTop + rows[k].offsetHeight > top; k--) { const m = mv(rows[k], "translate"), y = m.now()[1][0]; m.set([0, y + h]).to(0, {r: .32, z: .92}); }
  if (mine) { mv(n, "translate").set([0, 30]).to(0, {r: .38, z: .84}); mv(n, "opacity").set(.4).to(1, {r: .2}); } else { mv(n, "translate").set([0, 8]).to(0, {r: .32}); mv(n, "opacity").set(0).to(1, {r: .3, wait: 40}); }
}

// ---- 작은 창과 펼치는 칸: 누른 단추 쪽에서 나오고 그쪽으로 들어감. 닫힌 것은 닫힌 것(hidden)이고, 사라지는 그림만 잠깐 남음(bye). 유튜브를 보는 중에는 안 함(플레이어가 창을 피해 자리를 재야 해서)
const WINS = ".modal, .more-panel"; let last = null; wire("pointerdown", (e) => { last = e.target.closest?.("button, [role=button]") || null; }); wire("keydown", () => { last = document.activeElement; });
const toBtn = (box, b) => { const r = b?.isConnected && b.offsetParent && !box.contains(b) ? b.getBoundingClientRect() : null; return r ? [r.left + r.width / 2, r.top + r.height / 2] : null; };
function winOn(w) {
  const back = w.classList.contains("bye"), box = w.matches(".modal") ? w.firstElementChild : w; w.classList.remove("bye"); w._d = getComputedStyle(w).display; if (!box) return; if (box !== w) mv(w, "opacity").to(1, {r: .16}); if (!back) for (const p of ["translate", "scale", "opacity"]) still2(box, p);
  const r = box.getBoundingClientRect(), at = w._at = toBtn(w, last), dx = at ? at[0] - r.left - r.width / 2 : 0, dy = at ? at[1] - r.top - r.height / 2 : 0, k = box === w ? .5 : .3; if (!back) { mv(box, "translate").set(at ? [dx * k, dy * k] : [0, 10]); mv(box, "scale").set(at ? .72 : .96); mv(box, "opacity").set(0); if (box !== w) mv(w, "opacity").set(0).to(1, {r: .16}); }
  mv(box, "translate").to(0, {r: .32, z: .88}); mv(box, "scale").to(1, {r: .32, z: .88}); mv(box, "opacity").to(1, {r: .16});
}
const still2 = (n, p) => mv(n, p).set(P[p].x);
function winOff(w) {
  const box = w.matches(".modal") ? w.firstElementChild : w; if (!box || !w._d || w._d === "none") return; w.style.setProperty("--bye", w._d); w.classList.add("bye"); const done = () => { if (!w.classList.contains("bye")) return; w.classList.remove("bye"); for (const p of ["translate", "scale", "opacity"]) { still2(box, p); if (box !== w) still2(w, p); } };
  const r = box.getBoundingClientRect(), at = w._at, k = box === w ? .4 : .24; if (at) mv(box, "translate").to([(at[0] - r.left - r.width / 2) * k, (at[1] - r.top - r.height / 2) * k], {r: .26}); mv(box, "scale").to(at ? .76 : .96, {r: .26}); mv(box, "opacity").to(0, {r: .13, done}); if (box !== w) mv(w, "opacity").to(0, {r: .16});
}
fix.win = () => { for (const w of document.querySelectorAll(WINS)) { w.classList.remove("bye"); still(w); if (w.firstElementChild) still(w.firstElementChild); } };
if (can && typeof MutationObserver !== "undefined") {
  const eye = new MutationObserver((list) => { const seen = new Set(); for (const {target: w, oldValue} of list) { if (seen.has(w) || (oldValue !== null) === w.hidden) continue; seen.add(w); if (!on("win") || S.snap?.video?.on) { w.classList.remove("bye"); continue; } play("win", () => (w.hidden ? winOff(w) : winOn(w))); } });
  const look = () => { for (const w of document.querySelectorAll(WINS)) eye.observe(w, {attributes: true, attributeFilter: ["hidden"], attributeOldValue: true}); }; document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", look) : look();
}

// ---- 목록의 끝에서 더 굴리면 아주 조금 당겨짐. 윈도우에서만(Mac은 스스로 그럼). 스크롤은 막지 않고 그림만
let pull = 0, pullT = null; const WINDOWS = /Win/.test(typeof navigator === "undefined" ? "" : navigator.platform || "");
wire("wheel", (e) => {
  if (!WINDOWS || !on("edge") || !e.target.closest || e.ctrlKey) return; const m = e.target.closest("#main, .chat-log"); if (!m || m.scrollHeight <= m.clientHeight + 1 || S.snap?.video?.on) return; const lo = m.scrollTop <= 0 && e.deltaY < 0, hi = m.scrollTop + m.clientHeight >= m.scrollHeight - 1 && e.deltaY > 0;
  if (!lo && !hi) { if (pull) { pull = 0; drop(pullT); if (pullT?.box) mv(pullT.box, "translate").set(0); } return; }
  play("edge", () => { const box = m.id === "main" ? m.querySelector(".view:not([hidden])") : m.lastElementChild; if (!box || box.id === "view-watch" || m.id !== "main") return; pull = clamp(pull + clamp(e.deltaY, -60, 60) * .06, -8, 8); mv(box, "translate").to([0, -pull], {r: .16}); drop(pullT); pullT = after(80, () => { pull = 0; mv(box, "translate").to(0, {r: .42, z: .9}); }); pullT.box = box; });
});

// ---- 목록의 줄 옮기기. 줄을 새로 그리기 전에 보이던 자리를 적어 두었다가(shot), 새로 그린 줄을 거기에서 제자리로 보냄(land). 보이는 줄만
const seenRows = (list) => { const m = $("main"), a = list.getBoundingClientRect().top - m.getBoundingClientRect().top; return [-a - 60, -a + m.clientHeight + 60]; };      // 목록 안의 자리로 [위, 아래]
function shot(list, key) {
  const old = new Map(); for (const li of list.children) { const k = key(li); if (!k) continue; const [[x, vx], [y, vy]] = moved(li); (old.get(k) || old.set(k, []).get(k)).push({y: li.offsetTop + y, x, vx, vy, li, left: li.offsetLeft, wide: li.offsetWidth}); }
  return old;
}
function land(list, key, old, o) {
  const [top, bottom] = seenRows(list), mine = [...list.children].filter((li) => old.has(key(li))).map((li) => ({li, y: li.offsetTop}));
  for (const {li, y} of mine) {                                                   // 같은 곡이 두 번 있으면 가까운 것끼리
    const from = old.get(key(li)); if (!from.length) continue; const f = from.reduce((a, b) => Math.abs(b.y - y) < Math.abs(a.y - y) ? b : a); from.splice(from.indexOf(f), 1);
    const dy = f.y - y; if (Math.abs(dy) < .5 && Math.abs(f.x + (f.left - li.offsetLeft || 0)) < .5 || (y > bottom || y < top) && (f.y > bottom || f.y < top)) continue;
    o(li, dy, f);
  }
}

// ---- 대기열 끌기: 들어 올린 줄이 마우스를 따라오고, 나머지가 비켜 주고, 놓으면 내려앉음. 어디에 놓일지는 app.js(dropRow)가 정함
const rowKey = (li) => li.querySelector(".q-grip")?.dataset.id || "";
const Q = {why: "", at: 0, d: null, cut: 0,
  start(d) {
    const list = $("queue-list"), rows = [...list.querySelectorAll("li[data-at]")]; for (const li of rows) still(li);
    d.mo = {rows, y0: d.y0 - list.getBoundingClientRect().top, step: rows.length > 1 ? Math.abs(rows[1].offsetTop - rows[0].offsetTop) : 0, h: d.li.offsetHeight, to: d.from, tilt: 0, y: 0}; Q.d = d;
    if (d.from + 1 < rows.length) d.mo.step = rows[d.from + 1].offsetTop - d.li.offsetTop; else if (d.from) d.mo.step = d.li.offsetTop - rows[d.from - 1].offsetTop;
    d.li.classList.add("lift"); d.line.hidden = true; const w = d.li.offsetWidth || 600; d.mo.wide = w; mv(d.li, "scale").to(Math.min(1.03, 1 + 14 / w), {r: .26, z: .55});
  },
  show(d) {
    const m = d.mo, R = m.rows, first = R[0].offsetTop, last = R.at(-1).offsetTop + R.at(-1).offsetHeight, at = d.li.offsetTop, y = clamp(at + d.y - $("queue-list").getBoundingClientRect().top - m.y0, first - 12, last - m.h + 12) - at;
    const most = Math.min(2.2, 600 / m.wide); m.tilt = m.tilt * .7 + clamp((y - m.y) * .12, -most, most) * .3; m.y = y; mv(d.li, "translate").set([0, y]); mv(d.li, "rotate").to(m.tilt, {r: .2}); drop(m.t); const li = d.li; m.t = after(60, () => { m.tilt = 0; mv(li, "rotate").to(0, {r: .36, z: .4}); });
    if (d.to === m.to) return; const a = Math.min(d.from, m.to, d.to), b = Math.max(d.from, m.to, d.to); m.to = d.to;
    for (let n = a; n <= b; n++) if (n !== d.from) { const s = n > d.from && n <= d.to ? -m.step : n < d.from && n >= d.to ? m.step : 0, t = mv(R[n], "translate"); if (t.x[1] !== s) t.to([0, s], {r: .32, z: .72}); }
  },
  end(d, go) {                                                                    // go: 새 차례가 곧 옴. 그때 land가 이어받음. 아니면 모두 제자리로
    drop(d.mo.t); Q.d = null; mv(d.li, "scale").to(1, {r: .32, z: .6}); mv(d.li, "rotate").to(0, {r: .3}); if (go) { const k = d.to > d.from ? 1 : -1, a = d.mo.rows[d.to]; Q.mark(); mv(d.li, "translate").to([0, a.offsetTop + (k > 0 ? a.offsetHeight - d.mo.h : 0) - d.li.offsetTop], {r: .34, z: .66}); return; }
    for (const li of d.mo.rows) if (li !== d.li && mv(li, "translate").x[1]) mv(li, "translate").to(0, {r: .32, z: .8}); mv(d.li, "translate").to(0, {r: .34, z: .66, done: () => d.li.classList.remove("lift")});
  },
  put(d) { Q.d = null; for (const li of d.mo?.rows || []) still(li); d.li.classList.remove("lift"); d.mo = null; },      // 바로 제자리로
  mark(why = "queue") { Q.why = why; Q.at = Date.now(); if (why === "drop" && on(why)) Q.cut = Q.at; },                 // 곧 올 새 차례는 내가 바꾼 것
  shot(list) { const why = Date.now() - Q.at < 3000 ? Q.why : ""; return why && on(why) ? {why, old: shot(list, rowKey)} : null; },
  land(list, k) { Q.why = ""; if (k.why !== "queue") return slip(list, rowKey, k); land(list, rowKey, k.old, (li, dy, f) => { const m = mv(li, "translate"), up = f.li.classList.contains("lift"); m.set([f.x, dy]).to(0, {r: .34, z: up ? .66 : .8, v: [f.vx, f.vy], done: up ? () => li.classList.remove("lift") : null}); if (up) { li.classList.add("lift"); for (const p of ["scale", "rotate"]) { const [[x, v]] = mv(f.li, p).now(); mv(li, p).set(x).to(p === "scale" ? 1 : 0, {r: .32, z: .6, v}); } } }); },
};
// ---- 재생 화면의 다음 곡과 서버 아이콘(d.box, d.lim)을 끌 때: 대기열과 같되 칸이 여러 줄이라, 비켜 주는 곡은 옆 칸이나 다음 줄의 칸으로 감
const G = {d: null,
  start(d) { d.mo = {to: d.from, x: 0, y: 0, tilt: 0}; G.d = d; d.li.classList.add("lift"); mv(d.li, "scale").to(Math.min(d.box ? 1.1 : 1.03, 1 + 12 / (d.li.offsetWidth || 300)), {r: .26, z: .55}); },
  show(d) {
    const m = d.mo, box = d.box || $("up-list"), [lx, ly] = d.lim || [[-1e9, 1e9], [-1e9, 1e9]], x = clamp(d.x - d.x0 + (d.box ? box.scrollLeft - d.left0 : 0), ...lx), y = clamp(d.y - d.y0 + box.scrollTop - d.top0, ...ly), most = Math.min(2.2, 600 / (d.li.offsetWidth || 300)); m.tilt = m.tilt * .7 + clamp((x - m.x) * .1 + (y - m.y) * .06, -most, most) * .3; m.x = x; m.y = y; mv(d.li, "translate").set([x, y]); mv(d.li, "rotate").to(m.tilt, {r: .2}); drop(m.t); const li = d.li; m.t = after(60, () => { m.tilt = 0; mv(li, "rotate").to(0, {r: .36, z: .4}); });
    if (d.to === m.to) return; const a = Math.min(d.from, m.to, d.to), b = Math.max(d.from, m.to, d.to); m.to = d.to;
    for (let n = a; n <= b; n++) if (n !== d.from) { const k = n > d.from && n <= d.to ? n - 1 : n < d.from && n >= d.to ? n + 1 : n, to = [d.cells[k][0] - d.cells[n][0], d.cells[k][1] - d.cells[n][1]], t = mv(d.li2[n], "translate"); if (t.x[0] !== to[0] || t.x[1] !== to[1]) t.to(to, {r: .32, z: .72}); }
  },
  end(d, go) { drop(d.mo.t); G.d = null; mv(d.li, "scale").to(1, {r: .32, z: .6}); mv(d.li, "rotate").to(0, {r: .3}); const c = d.cells; if (go) { if (!d.box) Q.mark(); return void mv(d.li, "translate").to([c[d.to][0] - c[d.from][0], c[d.to][1] - c[d.from][1]], {r: .34, z: .66}); }
    for (const li of d.li2) if (li !== d.li && mv(li, "translate").x.some(Boolean)) mv(li, "translate").to(0, {r: .32, z: .8}); mv(d.li, "translate").to(0, {r: .34, z: .66, done: () => d.li.classList.remove("lift")}); },
  put(d) { G.d = null; for (const li of d.li2 || []) still(li); d.li.classList.remove("lift"); d.mo = null; },
  shot(box, why = Date.now() - Q.at < 3000 && box.offsetParent ? Q.why : "") { if (!["queue", "mix"].includes(why) || !on(why)) return null; const old = new Map(); for (const li of box.children) if (li.dataset.id) { const p = moved(li); (old.get(li.dataset.id) || old.set(li.dataset.id, []).get(li.dataset.id)).push({x: li.offsetLeft + p[0][0], y: li.offsetTop + p[1][0], v: [p[0][1], p[1][1]], li}); } return {why, old}; },
  land(box, k) { Q.why = ""; for (const li of box.children) { const c = li.dataset.id && k.old.get(li.dataset.id); if (!c) continue; const at = [li.offsetLeft, li.offsetTop]; if (!c.length) continue; const f = c.reduce((a, b) => Math.hypot(b.x - at[0], b.y - at[1]) < Math.hypot(a.x - at[0], a.y - at[1]) ? b : a); c.splice(c.indexOf(f), 1); const dx = f.x - at[0], dy = f.y - at[1]; if (Math.abs(dx) + Math.abs(dy) < .5) continue;
    const up = f.li.classList.contains("lift"); if (up) { li.classList.add("lift"); for (const p of ["scale", "rotate"]) { const [[x, v]] = mv(f.li, p).now(); mv(li, p).set(x).to(p === "scale" ? 1 : 0, {r: .32, z: .6, v}); } } mv(li, "translate").set([dx, dy]).to(0, {r: .34, z: up ? .66 : .8, v: f.v, done: up ? () => li.classList.remove("lift") : null}); } },
};

// ---- 곡 빼기, 되돌리기, 섞기: 남은 줄이 새 자리로 미끄러지고, 뺀 줄은 왼쪽으로 빠지고, 돌아온 줄은 왼쪽에서 들어옴
function slip(list, key, k) {
  const drops = k.why === "drop", cards = list.classList.contains("covers"), had = new Set(k.old.keys()), base = drops ? {r: .34, z: .9} : {r: .5, z: .86}; let n = 0; const [top, bottom] = seenRows(list), rows = [...list.children].filter((li) => key(li)); for (const li of rows) if (li.offsetTop + li.offsetHeight > top && li.offsetTop < bottom && !had.has(key(li))) { mv(li, "opacity").set(0).to(1, {r: .3, wait: 50}); if (drops) mv(li, "translate").set([-26, 0]).to(0, {r: .36, z: .85, wait: 40}); }
  land(list, key, k.old, (li, dy, f) => { const far = !drops && (f.y > bottom || f.y < top); if (far) mv(li, "opacity").set(0).to(1, {r: .3}); mv(li, "translate").set([cards ? f.left - li.offsetLeft : 0, far ? clamp(dy, -150, 150) : dy]).to(0, {...base, wait: Math.min(n++, 8) * 9}); });
  if (!drops) return; for (const left of k.old.values()) for (const f of left) { if (f.y > bottom || f.y < top) continue; const g = f.li; for (const a of ["data-at", "data-song"]) g.removeAttribute(a); still(g); g.className = cards ? "song bye-row" : "bye-row"; g.setAttribute("aria-hidden", "true"); g.style.top = `${f.y}px`; if (cards) { g.style.left = `${f.left}px`; g.style.width = `${f.wide}px`; g.style.right = "auto"; } list.append(g); mv(g, "translate").to([-26, 0], {r: .3}); mv(g, "opacity").to(0, {r: .18, done: () => g.remove()}); }
}
const songKey = (li) => li.dataset?.song || "", L = {                              // 음악 고르기의 목록들. 뺐거나 되돌린 바로 뒤에만
  shot(box) { if (Date.now() - (API.gone || 0) > 3000 || !on("drop")) return null; return [...box.querySelectorAll(".track-list")].map((l) => shot(l, songKey)); },
  land(box, olds) { API.gone = 0; const now = [...box.querySelectorAll(".track-list")]; if (now.length === olds.length) now.forEach((l, i) => slip(l, songKey, {why: "drop", old: olds[i]})); },
};
fix.drop = fix.mix = () => { for (const g of document.querySelectorAll(".bye-row")) g.remove(); for (const li of document.querySelectorAll(".track-list li")) still(li); };
document.addEventListener?.("mousedown", (e) => { if (Date.now() - Q.cut < 400 && e.target.closest?.("#queue-list")) e.preventDefault(); }, true);      // 연달아 뺄 때 글이 파랗게 골라지지 않게
// 줄이 움직이는 동안의 누름. 뺀 지 0.4초 안이면 '곧 거기 설 줄'로 보고, 그 밖에는 누른 순간의 줄로 봄(떼기 전에 줄이 지나가도 다른 곡이 안 나오게)
let down = null; wire("pointerdown", (e) => { const li = e.target.closest?.(".track-list li, .up-next li"); down = li ? {t: e.target, li, x: e.clientX, y: e.clientY} : null; });
document.addEventListener?.("click", (e) => {
  if (!e.isTrusted || !e.detail || !e.target.closest) return; const list = e.target.closest("#queue-list, .track-list, .up-next");
  if (list?.id === "queue-list" && Date.now() - Q.cut < 400) { e.preventDefault(); e.stopPropagation(); const y = e.clientY - list.getBoundingClientRect().top, li = [...list.children].find((n) => !n.classList.contains("bye-row") && y >= n.offsetTop && y < n.offsetTop + n.offsetHeight), b = li && [...li.querySelectorAll("button")].at(-1), r = b?.getBoundingClientRect(); if (r && e.clientX > r.left - 6 && e.clientX < r.right + 6) b.click(); return; }
  if (!list || !down || !down.li.isConnected || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 8 || e.target.closest("li") === down.li) return; e.preventDefault(); e.stopPropagation(); (down.t.isConnected ? down.t : down.li).click();
}, true);

// ---- 채팅과 메뉴를 접고 펼 때: 칸 나누기는 한 번에 끝나 있고, 바뀐 만큼 거꾸로 밀어 놓은 뒤 풀어 줌. 연달아 눌러도 보이던 자리에서 이어짐
const moves = () => [document.querySelector(".rec-box"), ...["np-info", "lyrics", "up-next"].map($)];      // 레코드는 바늘까지 든 칸째로
const place = (n) => { const r = n.getBoundingClientRect(); return [r.left, r.top, r.width]; }, folds = () => (S.view === "now" ? moves() : [$(`view-${S.view}`)]).filter((n) => n?.offsetParent);
function folding() { let was = null; if (on("fold") && S.snap && !S.snap.video?.on) guard("fold", () => { flyOff(); was = folds().map((n) => [n, place(n)]); }); return was; }
function folded(was) {
  if (!was) return; play("fold", () => {
    hush(500); const o = {r: .34}; for (const [n] of was) still(n);
    for (const [n, [x, y, w]] of was) { if (!n.offsetParent) continue; const [x1, y1, w1] = place(n), box = n.classList.contains("rec-box"), dx = box || n.id !== "lyrics" ? x - x1 : x + w / 2 - x1 - w1 / 2;
      if (box && w1 && Math.abs(w - w1) > 1) { mv(n, "scale").set(w / w1).to(1, o); mv(n, "translate").set([x + w / 2 - x1 - w1 / 2, y + w / 2 - y1 - w1 / 2]).to(0, o); } else if (Math.abs(dx) > 1 || Math.abs(y - y1) > 1) mv(n, "translate").set([dx, y - y1]).to(0, o); }
  });
}
// 칸(채팅, 메뉴)은 나온 옆에서 밀려 나오고 그 옆으로 다시 들어감. 들어가는 동안에는 접기 전 모습(outs → -out)으로 그려 두고, 다 들어간 뒤에 접은 모습으로 바꿈.
// < 와 > 는 같은 자리에 있는 것이라, 움직이는 동안에는 그 자리에 하나(turner)만 두고 돌림. 무엇으로 닫든(버튼, 어두운 곳, Esc, 다른 화면) applyPanels가 부름
const outs = {}, THIN = {side: 56, aside: 44}, SHADE = 60, paneOf = (n) => document.querySelector(`.${n}`); let turner = null, veil = null;
const dusk = () => veil ||= new Mover($("shell"), "opacity", "::after");
function paneMark(name, from) { if (from && on("fold")) outs[name] = from; else delete outs[name]; }
function paneGo(name, open) {
  const a = paneOf(name), sh = $("shell"), ok = a?.offsetParent && play("fold", () => {
    const slim = window.innerWidth < SLIM, left = name === "side" || sh.classList.contains("chat-left"), W = a.offsetWidth, far = slim ? W + SHADE : W - THIN[name], roll = left && !slim, ride = !roll || name === "aside", o = {r: .34};      // roll: 옆 칸 밑에서 나옴 → 그 칸에 안 겹치게 자름
    const t = mv(a, "translate"), c = mv(a, "clipPath"), lead = ride ? t : c, going = !!lead.a && live.has(lead.a), hid = [ride ? (left ? -far : far) : 0, 0], cut = roll ? (ride ? [far, -SHADE] : [-SHADE, far]) : -SHADE, peek = (open ? S.peek === name : outs[name] === "peek");
    if (name === "aside" && !roll) turnTo(a, open); if (open && !going) { t.set(hid); c.set(cut); if (peek) run(a, {boxShadow: ["0 0 0 #0000", getComputedStyle(a).boxShadow]}, {duration: 220}); }
    const done = () => { if (open) turnOff(); else paneEnd(name); }; if (ride) t.to(open ? 0 : hid, {...o, done}); if (roll) c.to(open ? -SHADE : cut, ride ? o : {...o, done});
    if (peek) { const d = dusk(); if (open && !(d.a && live.has(d.a))) d.set(0); d.to(open ? 1 : 0, {r: .3}); }
    if (!peek) { const m = mv($("main-wrap"), "clipPath"); if (open) m.set(-SHADE); else { if (!going) m.set(left ? [far, -SHADE] : [-SHADE, far]); m.to(-SHADE, o); } }      // 넓은 창에서 접을 때: 넓어진 가운데 칸이 나가는 채팅 밑에 비치지 않게, 칸이 비킨 만큼만 드러남
  });
  if (!ok) paneEnd(name);
}
function paneEnd(name) {
  const a = paneOf(name), shut = !!outs[name]; if (a) still(a); still($("main-wrap")); turnOff(); if (!shut) return; delete outs[name]; if (!S.peek) veil?.stop(); applyPanels(); if (window.innerWidth >= SLIM && name === "aside") play("fold", () => run($("aside-rail"), {opacity: [0, 1]}, {duration: 160}));
}
function paneStop() { for (const n of ["side", "aside"]) { delete outs[n]; const a = paneOf(n); if (a) still(a); } still($("main-wrap")); veil?.set(1); turnOff(); }
function turnTo(a, open) {
  if (!turner) { const b = [...a.querySelectorAll(".fold-btn")].find((x) => x.offsetParent && !x.closest(".rail")), sh = $("shell"); if (!b) return; const r = b.getBoundingClientRect(), s = sh.getBoundingClientRect(), svg = a.querySelector(".rail .fold-btn svg").cloneNode(true);
    turner = el("button", {type: "button", class: "fold-btn fold-ghost", "data-act": "fold_aside", tabindex: "-1", "aria-hidden": "true"}, svg); turner.style.cssText = `left:${r.left - s.left - moved(a)[0][0]}px;top:${r.top - s.top}px`; sh.append(turner); sh.classList.add("fold-turn"); mv(svg, "rotate").set(open ? 0 : 180); }
  mv(turner.firstChild, "rotate").to(open ? 180 : 0, {r: .34});
}
function turnOff() { const t = turner; if (!t) return; if (t.matches?.(":active")) { after(120, turnOff); return; } turner = null; still(t.firstChild); t.remove(); $("shell").classList.remove("fold-turn"); }      // 누르고 있는 동안 치우면 그 누름이 사라짐
fix.fold = () => { paneStop(); for (const n of moves()) if (n) still(n); if (S.snap) applyPanels(true); };

// ---- 카드와 목록을 바꿀 때: 곡마다 커버가 옛 자리에서 새 자리로 가며 크기가 맞춰지고, 글은 따라가며 나타남. 화면에 보이는 줄만. 도중에 또 누르면 보이던 자리에서 이어짐
const songOfRow = (li) => li.dataset.id || li.dataset.sel || li.dataset.group || li.dataset.song, rowsIn = (box) => { const o = box.getBoundingClientRect(), m = $("main").getBoundingClientRect(), t = Math.max(m.top, box.id === "up-list" ? o.top : m.top), b = Math.min(m.bottom, box.id === "up-list" ? o.bottom : m.bottom), out = [];
  for (const li of box.querySelectorAll("li")) { if (!songOfRow(li) || !li.offsetParent) continue; const r = li.getBoundingClientRect(); if (r.top > b) break; if (r.bottom > t) out.push(li); if (out.length >= 40) break; } return out; };
const center = (n) => { const r = n.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2, r.width]; };
function shapes(box) { let was = null; if (on("shape")) guard("shape", () => { was = new Map(); for (const li of rowsIn(box)) { const sw = li.querySelector(".sw"), t = li.querySelector(".tl-main"); if (sw && t) { const k = songOfRow(li), r = t.getBoundingClientRect(); (was.get(k) || was.set(k, []).get(k)).push([center(sw), [r.left, r.top]]); } } }); return was; }
function shaped(box, was) {
  if (!was) return; play("shape", () => { hush(600); rowsIn(box).forEach((li, i) => {
    still(li); const sw = li.querySelector(".sw"), t = li.querySelector(".tl-main"), old = was.get(songOfRow(li))?.shift(), o = {r: .36, z: .9, wait: Math.min(i, 12) * 8}; if (!sw || !t) return;
    const rest = [t, li.querySelector(".tl-dur"), li.querySelector(".ago"), li.querySelector(".rank"), li.querySelector(".row-acts")].filter((n) => n?.offsetParent); for (const n of rest) mv(n, "opacity").set(0).to(1, {r: .3, wait: 90 + o.wait}); if (!old) { mv(sw, "opacity").set(0).to(1, {r: .3, wait: 60 + o.wait}); return; }
    const a = center(sw), r = t.getBoundingClientRect(); mv(sw, "translate").set([old[0][0] - a[0], old[0][1] - a[1]]).to(0, o); if (a[2]) mv(sw, "scale").set(old[0][2] / a[2]).to(1, o); mv(t, "translate").set([(old[1][0] - r.left) * .6, (old[1][1] - r.top) * .6]).to(0, o);
  }); });
}
fix.shape = () => { for (const n of document.querySelectorAll("#up-list :is(.sw,.tl-main,.tl-dur), #pick-body :is(.sw,.tl-main,.tl-dur,.ago,.rank,.row-acts)")) still(n); };
// 맨 위로 올라가기: 멀면 거의 다 가서 미끄러짐. 휠을 굴리거나 누르면 그 자리에서 멈춤
let going = null; const halt = () => { if (going) { const a = going; going = null; end(a, false); } };
function glideTop(m, to) { halt(); const H = m.clientHeight || 600, d = m.scrollTop - to; if (Math.abs(d) < 2) { m.scrollTop = to; return; } const from = to + clamp(d, -H * 1.2, H * 1.2); m.scrollTop = from; going = tween([from, 0], to, .5, 1, (y) => { m.scrollTop = y; }, () => { going = null; }); }
for (const n of ["wheel", "pointerdown", "keydown"]) wire(n, halt); fix.top = () => { going = null; };

// ---- 설명 풍선: 재생바의 버튼들. 잠깐 머물면 나오고, 옆 버튼으로 가면 미끄러져 따라감. 컴퓨터가 그리는 설명은 그동안 치워 두었다가 떠날 때 돌려놓음. 영상을 보는 중에는 컴퓨터의 것 그대로(플레이어를 안 가리게)
const T = {el: null, on: null, t: null, up: false};
function tipBack() { const b = T.on; T.on = null; tipEye?.disconnect(); if (b?.dataset.tip) { if (!b.title) b.title = b.dataset.tip; delete b.dataset.tip; } }
function tipAt(b) {
  if (b === T.on) return; drop(T.t); T.t = null; tipBack(); if (!b) { if (T.up) T.t = after(120, () => { T.up = false; mv(T.el, "opacity").to(0, {r: .16}); }); return; }
  T.on = b; b.dataset.tip = b.title; b.title = ""; tipEye?.observe(b, {attributes: true, attributeFilter: ["title"]});
  const show = () => {
    if (T.on !== b || !b.isConnected) return; if (!T.el) { document.body.append(T.el = el("div", {class: "mo-tip", "aria-hidden": "true"})); mv(T.el, "opacity").keep = mv(T.el, "translate").keep = true; mv(T.el, "opacity").set(0); }
    T.el.textContent = b.dataset.tip; const r = b.getBoundingClientRect(), x = clamp(r.left + r.width / 2 - T.el.offsetWidth / 2, 6, innerWidth - T.el.offsetWidth - 6), y = r.top - T.el.offsetHeight - 7, m = mv(T.el, "translate"); if (T.up) m.to([x, y], {r: .26, z: .84}); else m.set([x, y + 6]).to([x, y], {r: .24}); mv(T.el, "opacity").to(1, {r: .14}); T.up = true;
  }; if (T.up) show(); else T.t = after(420, show);
}
wire("pointerover", (e) => { if (e.pointerType !== "mouse" || !T.on && !on("tip")) return; let b = e.target.closest?.(".player [title], .player [data-tip]"); if (b && (S.snap?.video?.on || !b.dataset.tip && !b.title)) b = null; if (b !== T.on) play("tip", () => tipAt(b || null)) || tipBack(); });
document.documentElement?.addEventListener?.("pointerleave", () => { if (T.on) play("tip", () => tipAt(null)) || tipBack(); });
const tipEye = typeof MutationObserver === "undefined" ? null : new MutationObserver(() => { const b = T.on; if (!b?.title) return; b.dataset.tip = b.title; b.title = ""; if (T.up && T.el) T.el.textContent = b.dataset.tip; });      // 누르면 설명이 바뀌는 버튼(반복, 소리 끄기)
wire("pointerdown", (e) => { if (T.up && !e.target.closest?.("#mute-btn, #shuffle-btn, #repeat-btn")) { T.up = false; drop(T.t); mv(T.el, "opacity").set(0); } });
fix.tip = () => { tipBack(); T.up = false; T.el?.remove(); T.el = null; };

// ---- 앱을 열 때: 첫 화면이 다 그려진 뒤에 레코드가 내려앉고 빛이 번짐. 아무거나 누르면 바로 끝. 트레이나 자동 시작으로 숨어서 열릴 때는 안 함
function opened() {
  if (S.view !== "now" || S.snap?.video?.on || !$("cover").offsetParent) return; play("open", () => {
    hush(900); const c = $("cover"), g = $("glow"), all = [c, g, $("np-info")]; mv(g, "opacity").set(0).to(1, {r: 1.1, wait: 120}); mv(c, "opacity").set(0).to(1, {r: .3}); mv(c, "translate").set([0, -16]).to(0, {r: .44, z: .7}); mv(c, "scale").set(1.06).to(1, {r: .46, z: .74});
    mv(all[2], "opacity").set(0).to(1, {r: .34, wait: 90}); mv(all[2], "translate").set([14, 0]).to(0, {r: .4, wait: 90}); OPEN = () => { OPEN = null; all.forEach(still); }; after(1300, () => { OPEN = null; });
  });
}
let OPEN = null; for (const n of ["pointerdown", "keydown", "wheel"]) wire(n, () => OPEN?.()); fix.open = () => { for (const id of ["cover", "glow", "np-info"]) still($(id)); };

// ---- 통화방으로 송출: 커버가 레코드에서 왼쪽 아래의 송출 칸으로 날아가고, 칼리가 정말 들어갔다고 답하면 그 점에서 고리가 퍼짐. 끝나거나 안 되면 커버가 돌아옴
const X = {at: null}, dotNow = () => [$("tb-dot"), $("sp-dot")].find((n) => n.offsetParent), sending = (p) => ["starting", "queued", "live", "paused"].includes(p);
function share(was, now) {                                                       // was, now: 송출의 단계(app.js의 PHASE). 없으면 ""
  const d = sending(now) ? dotNow() : null, from = X.at; if (d) X.at = rectOf(d); if (was === now || S.snap?.video?.on) return; const seen = S.view === "now" && $("cover-label").offsetParent && cur(), round = taste("now_shape") === "record";
  if (!sending(was) && was !== "finished" && d) play("share", () => { const n = d.closest(".conn-card, .share-pill") || d; if (seen) fly(coverOf(), rectOf($("cover-label")), {...rectOf(d), w: 22}, {round: true, was: round, onto: n.matches(".share-pill") ? n : null}); });
  else if (sending(was) && !sending(now) && from && seen && now !== "karly") play("share", () => { fly(coverOf(), {...from, w: 22}, rectOf($("cover-label")), {round, was: true}); });
  if (now === "live" && was !== "live" && was !== "paused" && d) play("share", () => { const p = rectOf(d), i = el("i", {class: "mo-ring", "aria-hidden": "true"}), s = $("np-eyebrow"); i.style.left = `${p.x}px`; i.style.top = `${p.y}px`; document.body.append(i); run(i, {scale: ["0.4", "2.6"], opacity: [.9, 0]}, {duration: 900, easing: "cubic-bezier(.1,.7,.3,1)", done: () => i.remove()});
    if (s.offsetParent) { mv(s, "translate").set([0, 10]).to(0, {r: .3}); mv(s, "opacity").set(0).to(1, {r: .26}); } });
}
fix.share = () => { for (const i of document.querySelectorAll(".mo-ring")) i.remove(); flyOff(); still($("np-eyebrow")); };

// ---- 테마를 바꿀 때: 누른 자리에서 새 색이 동그랗게 번짐. 바뀌기 전 화면을 찍어 겹치는 일은 브라우저가 함(View Transitions). 윈도우에서만: Mac의 웹 창(WebKit)은 그동안 화면이 하얗게 비는 일이 있었음(시험에서). 거기서는 바로 바뀜
const PICKS = "#view-settings button, #view-settings input[type=checkbox], .modal button"; let hit = null; wire("click", (e) => { const b = e.target.closest?.(PICKS), r = b && !e.detail ? b.getBoundingClientRect() : null; hit = b ? {t: Date.now(), x: r ? r.left + r.width / 2 : e.clientX, y: r ? r.top + r.height / 2 : e.clientY} : null; });
const DYE = ["bg_mode", "bg_color", "sky", "sky_clock", "bg_blur"], wash = {now: null, ok: /Win/.test(typeof navigator === "undefined" ? "" : navigator.platform || "")};
function theme(changes, apply) {                                                 // apply가 색을 입힘. 우리가 맡았으면 true(곧 부름), 아니면 app.js가 바로 부름
  if (!wash.ok || !document.startViewTransition || wash.now || !hit || Date.now() - hit.t > 300 || !DYE.some((k) => k in changes) || S.snap?.video?.on || !on("theme")) return false;
  const {x, y} = hit, far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y)) + 4; let done = false; const put = () => { if (done) return; done = true; clearTimeout(late); wash.now = null; apply(); }, late = setTimeout(put, 400); wash.now = put;
  return guard("theme", () => { const v = document.startViewTransition(put); v.ready.then(() => play("theme", () => run(document.documentElement, {clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${far}px at ${x}px ${y}px)`]}, {duration: 620, easing: "cubic-bezier(.4,0,.25,1)", pseudo: "::view-transition-new(root)"})) || v.skipTransition(), () => {}); v.finished.catch(() => {}); });
}
fix.theme = () => wash.now?.();

fix.queue = () => { Q.why = ""; if (Q.d) Q.put(Q.d); if (G.d) G.put(G.d); };
// ---- 아래에 뜨는 알림: 밑에서 올라오고, 끝나면 밑으로 내려가며 사라짐. 나머지는 빈자리로 미끄러짐. put이 있으면 들어오는 것, 없으면 나가는 것. 영상 창이 붙어 있으면 위에서
function notes(box, put, node) {
  const at = (x) => x.getBoundingClientRect(), rows = [...box.children].filter((x) => x !== node && !x.classList.contains("gone")), was = rows.map((x) => at(x).top), top = document.body.classList.contains("vd-dock"), way = top ? -1 : 1;
  if (put) { put(); mv(node, "translate").set([0, 30 * way]).to(0, {r: .42, z: .74}); mv(node, "opacity").set(0).to(1, {r: .22}); }
  else {
    const b = at(box), n = at(node); node.classList.add("gone"); Object.assign(node.style, {left: `${n.left - b.left}px`, width: `${n.width}px`}, top ? {top: `${n.top - b.top}px`} : {bottom: `${b.bottom - n.bottom + moved(node)[1][0]}px`});
    mv(node, "translate").to([0, 26 * way], {r: .34}); mv(node, "opacity").to(0, {r: .2, done: () => node.remove()});
  }
  rows.forEach((x, i) => { const m = mv(x, "translate"), [[, vx], [y, v]] = m.now(), d = was[i] - (at(x).top - y); if (Math.abs(d) > .5) m.set([0, d]).to(0, {v: [vx, v], r: .38, z: .82}); });
}
fix.toast = () => { for (const x of document.querySelectorAll(".toast")) if (x.classList.contains("gone")) x.remove(); else x.style.cssText = ""; };

const nudge = (node, by) => { const m = mv(node, "translate"), [[x], [y, v]] = m.now(); m.set([x, y + by]).to(0, {v: [0, v], r: .28, z: .86}); };      // 자리가 by만큼 바뀐 줄을 옛 자리에서 데려옴
// ---- 설정 > 세밀하게의 '보기': 작은 무대에서 한 번. 진짜와 같은 스프링. 꺼 둔 움직임도 보여 줌
const SHOWN = (() => {
  const box = (s, css, text = "", tag = "i") => { const n = el(tag, {class: "fs-b", text}); n.style.cssText = css; s.append(n); return n; }, line = (s, css = "") => { const n = el("i", {class: "fs-l"}, el("b"), el("u")); n.style.cssText = css; s.append(n); return n; };
  const icon0 = (s, d, more = "") => { const b = el("i", {class: "fs-i heart"}); b.innerHTML = `<svg viewBox="0 0 24 24">${d}</svg>${more}`; s.append(b); return b; }, round = (s, css = "") => { const n = el("i", {class: "fs-d"}, el("b")); n.style.cssText = css; s.append(n); return n; };
  const press1 = (b, z) => { mv(b, "transform").to(.88, {r: .11}); soon(130, () => mv(b, "transform").to(1, {r: .36, z})); };
  const list = (s, n = 3) => Array.from({length: n}, () => line(s)), put = (n, x, y, o) => mv(n, "translate").set([x, y]).to(0, o), fade = (n, r = .2, wait = 0) => mv(n, "opacity").set(0).to(1, {r, wait});
  const from = (dx, dy, n = 3) => (s) => list(s, n).forEach((x, i) => { put(x, dx, dy, {r: .34, wait: i * 30}); fade(x, .2, i * 30); });
  return {
    play: (s) => { const b = icon0(s, ""), v = b.firstChild; press1(b, .4); icon(v, true, () => {}); soon(900, () => { press1(b, .4); icon(v, false, () => {}); }); },
    seek: (s) => { box(s, "width:150px;height:4px;border-radius:2px;opacity:.35"); const k = box(s, "position:absolute;width:14px;height:14px;border-radius:50%;background:var(--strong)"), m = mv(k, "translate"); m.set([-50, 0]); mv(k, "scale").to(1.35, {r: .2, z: .5}); m.to([44, 0], {r: .7, done: () => mv(k, "scale").to(1, {r: .34, z: .48})}); },
    vol: (s) => { const b = icon0(s, $("mute-btn").querySelector("svg").innerHTML); for (const c of ["w1", "w2"]) b.querySelector(`.${c}`).style.opacity = 0; b.querySelector(".xx").style.opacity = 1; vol(b, 0, 2); },
    heart: (s) => { const b = el("i", {class: "fs-i heart"}); b.innerHTML = HEART; b.setAttribute("aria-pressed", "true"); s.append(b); heart(b, true); },
    btn: (s) => { const a = icon0(s, '<path d="M6 5l9 7-9 7zM18 5v14"/>'); press1(a, .4); mv(a.firstChild, "translate").to(0, {v: [330, 0], r: .3, z: .42}); },
    roll: (s) => { const n = box(s, "background:none;color:var(--text);font-size:20px;font-weight:700", "24곡", "b"); roll(n, "19곡", "24곡"); },
    long: (s) => { const w = box(s, "background:none;color:var(--text);width:120px;overflow:hidden;white-space:nowrap", "", "b"), t = el("span", {text: "이름이 아주아주 긴 노래의 제목 (라이브)"}); t.style.display = "inline-block"; w.append(t); const d = Math.max(20, t.offsetWidth - 120); run(t, {translate: ["0px 0px", `${-d}px 0px`]}, {duration: d / 48 * 1000 + 500, real: true, easing: "cubic-bezier(.35,0,.6,1)"}); },
    copy: (s) => { const b = el("i", {class: "fs-t"}, el("span", {text: "복사했어요"})); s.append(b); relabel("링크 복사", b); },
    tip: (s) => { const t = box(s, "background:var(--card2);color:var(--text);padding:5px 10px;height:auto;width:auto;border-radius:8px;font-size:12px", "다음 곡"); put(t, 0, 6, {r: .26, z: .7}); fade(t, .16); },
    menu: from(0, 22), tab: from(46, 0), room: from(-46, 0),
    win: (s) => { const w = box(s, "width:120px;height:46px;border-radius:10px;opacity:.5"), o = {r: .34, z: .8}; mv(w, "scale").set(.6).to(1, o); put(w, 60, 20, o); }, top: (s) => list(s).forEach((x) => put(x, 0, -46, {r: .5})),
    open: (s) => { const d = round(s), l = line(s); mv(d, "scale").set(.9).to(1, {r: .5, z: .7}); fade(d, .34); put(l, 14, 0, {r: .4, wait: 90}); fade(l, .34, 90); },
    theme: (s) => { const w = box(s, "position:absolute;inset:0;width:auto;height:auto;border-radius:0;opacity:.6"); run(w, {clipPath: ["circle(0px at 50% 50%)", "circle(260px at 50% 50%)"]}, {duration: 620, easing: "cubic-bezier(.4,0,.25,1)", done: () => w.remove()}); },
    toast: (s) => { const t = box(s, "background:#2a2840;color:#fff;padding:7px 14px;width:auto;height:auto;border-radius:8px;font-size:12px", "담았어요"); put(t, 0, 30, {r: .42, z: .74}); fade(t, .22); },
    queue: (s) => { const [a, b, c] = list(s); mv(a, "scale").to(1.05, {r: .2}); mv(a, "translate").to([0, 36], {r: .5, wait: 160, done: () => mv(a, "scale").to(1, {r: .3, z: .6})}); mv(b, "translate").to([0, -18], {r: .3, wait: 260}); mv(c, "translate").to([0, -18], {r: .3, wait: 360}); },
    drop: (s) => { const [a, b, c] = list(s); mv(b, "translate").to([60, 0], {r: .3}); mv(b, "opacity").to(0, {r: .2}); mv(c, "translate").to([0, -18], {r: .34, z: .8, wait: 120}); a.after(b); },
    mix: (s) => list(s).forEach((x, i) => put(x, 0, [36, -18, -18][i], {r: .42, z: .84, wait: i * 22})), edge: (s) => list(s).forEach((x) => { mv(x, "translate").to([0, -9], {r: .2, done: () => mv(x, "translate").to(0, {r: .34, z: .6})}); }),
    shape: (s) => { const a = [0, 1, 2].map((i) => box(s, "position:absolute;width:30px;height:30px;border-radius:6px")); a.forEach((x, i) => { mv(x, "translate").set([-70, (i - 1) * 18]).to([(i - 1) * 40, 0], {r: .5, z: .9, wait: i * 30}); mv(x, "scale").set(.45).to(1, {r: .5, z: .9, wait: i * 30}); }); },
    rec: (s) => { const d = round(s), n = Array.from({length: 61}, (_, i) => `${(90 * i / 30 - 45 * (i / 60) ** 2 * 1.5).toFixed(1)}deg`); run(d, {rotate: n}, {duration: 1600}); const a = box(s, "width:3px;height:44px;border-radius:2px;transform-origin:50% 0;margin-left:-6px;background:var(--sub)"); mv(a, "rotate").set(-22).to(14, {r: .5, z: .86}); },
    speed: (s) => { const d = round(s); run(d, {rotate: ["0deg", "20deg", "70deg", "170deg", "300deg"]}, {duration: 1400}); }, end: (s) => { const d = round(s); run(d, {rotate: ["0deg", "50deg", "78deg", "88deg", "90deg"]}, {duration: 1800}); mv(d, "opacity").to(.45, {r: 1.4, done: () => mv(d, "opacity").to(1, {r: .4})}); },
    song: (s) => { for (const [i, t] of ["다음", "노래의", "제목"].entries()) { const w = box(s, "background:none;color:var(--text);width:auto;height:auto;font-weight:700", t, "b"); put(w, 40, 0, {r: .4, z: .8, wait: i * 45}); fade(w, .26, i * 45); } },
    cover: (s) => { box(s, "position:absolute;left:14px;bottom:10px;width:20px;height:20px;border-radius:5px;opacity:.4"); const c = box(s, "position:absolute;left:14px;bottom:10px;width:20px;height:20px;border-radius:5px"), w = s.clientWidth || 300; mv(c, "translate").set([w * .6, -16]).to(0, {r: .5}); mv(c, "scale").set(2).to(1, {r: .5}); },
    wait: (s) => { const d = round(s); run(d, {opacity: [1, .45, 1, .45, 1]}, {duration: 2000}); }, lyric: (s) => list(s).forEach((x, i) => { put(x, 0, 18, {r: .5, z: .92, wait: i * 40}); if (i === 1) mv(x, "scale").set(.8).to(1.1, {r: .5, z: .86}); }),
    emo: (s) => ["👍", "🎵", "🎉"].forEach((t, i) => { const n = box(s, "position:absolute;background:none;width:auto;height:auto;font-size:24px", t); n.style.left = `calc(50% + ${i * 40 - 54}px)`; mv(n, "scale").set(.3).to(1, {r: .4, z: .45, wait: i * 70}); }),
    say: (s) => { const t = box(s, "background:var(--card2);color:var(--text);width:auto;height:auto;padding:6px 12px;border-radius:12px;font-size:12px", "이 노래 좋다"); put(t, 0, 18, {r: .3, z: .8}); mv(t, "scale").set(.85).to(1, {r: .3, z: .7}); }, badge: (s) => pop(box(s, "width:22px;height:22px;border-radius:11px;color:var(--accent-ink);display:grid;place-items:center;font-size:12px;font-weight:700", "3"), true),
    fold: (s) => { const a = box(s, "width:90px;height:46px;border-radius:8px;opacity:.35"), b = box(s, "width:50px;height:46px;border-radius:8px;opacity:.7"); put(b, 60, 0, {r: .36}); mv(a, "translate").set([28, 0]).to(0, {r: .36}); },
    share: (s) => { const d = box(s, "position:absolute;left:30%;width:10px;height:10px;border-radius:50%"), r = el("i", {class: "mo-ring"}); d.style.background = "var(--ok)"; r.style.cssText = "position:absolute;left:calc(30% + 5px);top:50%"; s.append(r); run(r, {scale: [".4", "2.6"], opacity: [.9, 0]}, {duration: 700, done: () => r.remove()}); mv(d, "translate").set([90, 0]).to(0, {r: .5, z: .8}); },
    cine: (s) => { const v = box(s, "position:absolute;inset:0;width:auto;height:auto;border-radius:0;background:#000"), p = box(s, "width:86px;height:48px;border-radius:6px"); mv(v, "opacity").set(0).to(.7, {r: .8}); p.style.boxShadow = "0 0 40px 4px var(--accent)"; },
  };
})();
function demo(id, stage) { for (const x of stage.querySelectorAll("*")) still(x); stage.replaceChildren(); return level() > 0 && !!SHOWN[id] && !bad.has("demo") && guard("demo", () => SHOWN[id](stage)); }

const tune = (x) => { Object.assign(U, x); if (can && S.snap) guard("rec", () => { ring.w = 0; ring.size(); deck(); }); };      // 새긴 홈은 색이 바뀌었을 수 있으니 다시 그림
const API = {tune, U, zz, demo, notes, nudge, shapes, shaped, glideTop, folding, folded, outs, paneMark, paneGo, paneStop, opened, share, theme, wash, cine, C, before, song, glow, leave, arrive, came, flyOff, SONG, deck, line, bars, look, disc, ring, D, LINE, has, enter, room, page, say, L, gone: 0, tick, relabel, icon, navTo, vol, heart, lyric, roll, pop, tween, NAMES, bad, live, clocks, level, on, off, play, guard, after, drop, run, mv, moved, still, settle, Q, G};
return API;
})();
