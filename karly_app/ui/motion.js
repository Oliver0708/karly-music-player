/* 움직임(연출). 앱이 하는 일은 늘 app.js가 먼저 끝내고, 여기서는 바뀐 그림을 뒤따라 움직이기만 함: 꺼져 있어도 결과가 같음.
   이름마다 따로 켜고 꺼짐. 설정 파일의 motion_off에 이름을 쉼표로 적으면 그것만 꺼지고, 하나에서 오류가 나면 그것만 꺼지고 기록에 한 줄 남음.
   설정의 끄기, 시스템의 '움직임 줄이기', 창이 안 보일 때는 모두 바로 그 자리에. 끝나면 아무것도 안 돎.
   이 안의 이름이 app.js와 겹치지 않게 한 덩어리로 두고 MO만 내놓음. app.js보다 먼저 읽힘(그쪽의 것은 부를 때만 씀) */
const MO = (() => {
const NAMES = ["play", "btn", "vol", "heart", "lyric", "roll", "long", "copy", "badge", "menu", "tab", "room", "say", "win", "queue", "drop", "mix", "edge", "rec", "seek", "speed", "ring", "end", "song", "cover", "wait", "cine"];
const bad = new Set(), live = new Set(), clocks = new Set(), movers = new WeakMap(), clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const calm = window.matchMedia?.("(prefers-reduced-motion:reduce)"), can = typeof Element !== "undefined" && !!Element.prototype.animate;
let who = "";                                                                     // 지금 돌고 있는 움직임의 이름: 뒤에 나는 오류가 누구 것인지 알려고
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
function settle() { for (const c of [...clocks]) { drop(c); guard(c.who, c.fn); } for (const a of [...live]) end(a); }      // 하던 움직임을 모두 끝난 모습으로
function run(node, frames, o) {
  if (!level()) { o.done?.(); return null; }
  const a = node.animate(frames, {easing: o.easing || "linear", fill: "backwards", duration: o.duration, delay: o.delay || 0, iterations: o.iterations || 1, ...(o.pseudo ? {pseudoElement: o.pseudo} : {})}); a.who = who; a.told = o.done || null; live.add(a);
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
  opacity: {x: [1], eps: .01, f: (x) => clamp(x[0], 0, 1).toFixed(3)},
  transform: {x: [1], eps: .002, f: (x) => `scale(${Math.max(0, x[0]).toFixed(4)})`},      // 누르기. 마우스를 올렸을 때 커지는 것(scale)과 안 부딪치게 따로
};
class Mover {
  constructor(node, p, pseudo) { this.pseudo = pseudo; this.node = node; this.p = p; this.d = P[p]; this.x = [...this.d.x]; this.a = null; }
  arr(x) { return Array.isArray(x) ? x : this.d.x.map(() => x); }
  now() { if (!this.a || !live.has(this.a)) return this.x.map((x) => [x, 0]); const t = Math.max(0, ((this.a.currentTime || 0) - this.wait) / 1000); return this.s.map((f) => f(t)); }
  write() { if (!this.pseudo) this.node.style[this.p] = !this.keep && this.x.every((x, i) => x === this.d.x[i]) ? "" : this.d.f(this.x); }      // keep: 스타일에 다른 값이 적힌 칸이라 늘 적어 둠
  stop() { const a = this.a; this.a = null; if (a) end(a, false); }
  set(x) { this.stop(); this.x = this.arr(x); this.write(); return this; }
  to(x, {r = .4, z = 1, wait = 0, v = 0, done} = {}) {
    if (!level()) { this.set(x); done?.(); return this; }
    const n = this.now(), x1 = this.arr(x), zz = z < 1 && level() === 2 ? z * .72 : z; this.stop();
    this.s = n.map(([p, q], i) => spring(p, q + (Array.isArray(v) ? v[i] : v), x1[i], r, zz)); this.x = x1; this.wait = wait; this.write();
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
  const f = spring(from[0], from[1], to, r, z < 1 && level() === 2 ? z * .72 : z), T = rest(f, to, .004), a = {who, told: done, now: from, cancel() { cancelAnimationFrame(a.id); }}; let t0 = 0; live.add(a);
  const step = (n) => guard(a.who, () => { t0 ||= n; const t = (n - t0) / 1000; if (t >= T) { draw(to); if (live.delete(a)) done?.(); return; } a.now = f(t); draw(a.now[0]); a.id = requestAnimationFrame(step); }); a.id = requestAnimationFrame(step); return a;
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
  if (a === "shuffle") play("btn", () => { const p = svg.firstElementChild; p.style.transformOrigin = "12px 12px"; run(p, {transform: Array.from({length: 31}, (_, i) => `scaleY(${spring(-1, 0, 1, .46, level() === 2 ? .45 : .62)(i / 40)[0].toFixed(3)})`)}, {duration: 750}); });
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
const DEG = 40, D = {on: false, id: undefined, speed: 1, w: 0, seen: false}, near = (d) => ((d % 360) + 540) % 360 - 180;       // 40도: 9초에 한 바퀴
const disc = {th: 0, l: null, all: [], w1: 0, w2: 0, T: 0, node: () => document.querySelector("#cover .disc"),
  at(t) { const {th, w1, w2, T} = this; if (!this.l) return [th, 0]; if (T && t < T) { const u = t / T, k = 1 - u; return [th + T * (w2 * u + (w1 - w2) * (1 - k ** 3) / 3), w2 + (w1 - w2) * k * k]; } return [th + T * (w2 + (w1 - w2) / 3) + w2 * (t - T), w2]; },
  now() { return this.at(this.l ? (this.l.currentTime || 0) / 1000 : 0); },
  hold(th, clear) { for (const a of this.all) end(a, false); this.all = []; this.l = null; this.th = th % 360; const n = this.node(); if (n) n.style.rotate = clear ? "" : `${this.th.toFixed(2)}deg`; },
  go(w2, T, w1) {
    const n = this.now(); this.hold(n[0]); Object.assign(this, {w1: w1 ?? n[1], w2, T}); if (!level() || !w2 && !T) return; const el0 = this.node(), fin = this.th + T * (w2 + (this.w1 - w2) / 3); this.l = true;
    if (T) { const k = Math.ceil(T * 30), fr = []; for (let i = 0; i <= k; i++) fr.push(`${this.at(T * i / k)[0].toFixed(3)}deg`); this.all.push(run(el0, {rotate: fr}, {duration: T * 1000})); }
    if (w2) this.all.push(run(el0, {rotate: [`${fin}deg`, `${fin + 360 * Math.sign(w2)}deg`]}, {duration: 360 / Math.abs(w2) * 1000, iterations: Infinity, delay: T * 1000, fill: "none"}));
    this.l = this.all.at(-1); el0.style.rotate = `${fin.toFixed(3)}deg`;
  }};
let armT = []; const groove = () => -3.5 + 14.1 * clamp(LINE.v, 0, 1), px = () => ($("cover").offsetWidth || 280) / 280;
const go = (n, p, x, a, o) => (a ? mv(n, p).to(x, o) : mv(n, p).set(x));
function lift(up, a, o = {}) { const k = px(), q = {r: up ? .2 : .26, z: up ? 1 : .55, ...o}; go($("arm-lift"), "scale", up ? 1.05 : 1, a, q); go($("arm-shade"), "translate", up ? [7 * k, 13 * k] : [2 * k, 3 * k], a, q); }
function turn(d, a, o) { go($("arm-t"), "rotate", d, a, o); go($("arm-s"), "rotate", d, a, o); }
function arm(how) {                                                               // how: play, pause, swap, wait, seek. 없으면 바로 그 자리에
  armT.forEach(drop); armT = []; const a = !!how && on("rec"); if (!a) { lift(!D.on, false); return turn(D.on ? groove() : -13, false); }
  if (how === "seek") { lift(true, true); return turn(groove(), true, {r: .2}); }
  if (how === "pause") { lift(true, true); armT.push(after(90, () => turn(-13, true, {r: .62, z: .9}))); return; }
  const wait = how === "swap" ? 330 : 0; if (wait) { lift(true, true); turn(-9, true, {r: .34}); }
  armT.push(after(wait, () => turn(groove(), true, {r: .5, z: .86})), after(wait + 330, () => lift(false, true)));
}
const plate = () => has("rec") && taste("now_shape") === "record", eyes = () => S.view === "now" && !S.snap?.video?.on && !document.hidden;
function deck(x) {                                                                // app.js가 재생 상태가 바뀔 때마다, 화면을 옮길 때마다 부름
  if (!can || !S.snap) return; const was = {on: D.on, id: D.id, seen: D.seen}; if (x) Object.assign(D, x); D.seen = eyes(); if (D.id !== was.id) ring.fresh();
  const w = D.on ? DEG * (off("speed") ? 1 : D.speed) : 0, show = plate(); $("cover").classList.toggle("deck", show); if (!show) { if (D.w !== null) { armT.forEach(drop); disc.hold(0, true); D.w = null; } return; }
  const jump = D.w === null || !was.seen || !D.seen || !level(); if (D.w === w && !jump && D.id === was.id) return; if (D.w === w && was.seen === D.seen && D.id === was.id && (!w || disc.l)) return; const w0 = D.w; D.w = w;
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
function finish() { armT.forEach(drop); turn(groove() + 4.2, true, {r: .62}); disc.go(0, 3.1); armT = [after(470, () => lift(true, true)), after(640, () => { turn(-13, true, {r: 1, z: .96}); dim(.45); })]; }
fix.end = () => { mv($("glow"), "opacity").set(1); arm(); };

// ---- 들은 만큼 새겨지는 홈: 고리 하나가 몇 초에 한 번. 굵기는 그때의 소리 크기(player.loud), 없으면 고르게. 건너뛴 곳은 빈 채로
const ring = {n: 0, heard: new Map(), i: -1, w: 0,
  fresh() { LINE.loud = null; ring.heard.clear(); ring.i = -1; ring.n = 0; if (ring.w) ring.clear(); },
  clear() { const c = $("rings"); c.getContext("2d").clearRect(0, 0, c.width, c.width); },
  size() { const c = $("rings"), show = plate() && has("ring") && D.seen; if (c.hidden === show) c.hidden = !show; if (!show) return false; const w = Math.round($("cover").offsetWidth * Math.min(2, devicePixelRatio || 1)); if (!w) return false; const n = Math.max(12, Math.round($("cover").offsetWidth * .125));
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
  show(v) { this.v = v; if (!this.W) return; const x = 8 + v * (this.W - 16), at = `${x.toFixed(1)}px`; if (this.at === at) return; this.at = at; this.kn.style.translate = at; this.fl.style.translate = `${(x - this.W).toFixed(1)}px`; if (this.bub && this.held) this.say(); }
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
function line(v, dur, loud) { LINE.v = v; if (loud != null) LINE.loud = loud; LINE.dur = dur; if (!can) return; if (LINE.seek && !S.seeking) LINE.seek.show(v); if (D.on && D.w !== null && D.seen && !armT.some((c) => clocks.has(c)) && !LINE.seek?.held && !mv($("arm-t"), "rotate").a) guard("rec", () => turn(groove(), false)); if (D.seen) guard("ring", () => ring.cut(v, LINE.loud)); step(); }
function step() {                                                                 // 소식은 1초마다 와서 그 사이를 이어 셈. 화면의 점 하나만큼 갈 때만 다시 그리고, 멈춰 있으면 아무것도 안 함
  clearTimeout(LINE.t); const b = LINE.seek; if (!b || !D.on || !LINE.dur || S.seeking || !on("seek") || S.snap?.video?.on) return;
  LINE.t = setTimeout(() => { if (!S.seeking && S.snap) b.show(clamp(songPos() / LINE.dur, 0, 1)); step(); }, clamp(LINE.dur / Math.max(1, b.W || 1) / (devicePixelRatio || 1) / (D.speed || 1), 200, 1000));
}

// ---- 날아가는 커버: 늘 하나뿐. 가로와 세로의 빠르기가 달라 휘어지고, 닿는 순간의 레코드 각도로 돌아서 붙음
const F = {el: null, t: null, hide: null};
function flyOff() { drop(F.t); F.t = null; F.el?.remove(); if (F.hide) F.hide.style.opacity = ""; F.el = F.hide = null; }
const rectOf = (n) => { const r = n.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width}; };
function fly(src, from, to, {round, hide, was, ms = 400, land}) {
  flyOff(); const w = Math.max(from.w, to.w), X = F.el = el("div", {class: "flyx", "aria-hidden": "true"}), Y = el("div", {class: "flyx"}), C = el("div", {class: "fly"}, typeof src === "string" ? el("img", {src, alt: ""}) : null), dot = el("i"); if (typeof src !== "string") C.style.background = src.bg; C.append(dot); Y.append(C); X.append(Y); document.body.append(X); C.style.width = C.style.height = `${w}px`; C.style.margin = `${-w / 2}px`;
  const r0 = was ? "50%" : "13%", r1 = round ? "50%" : "13%", slow = ms / 400; C.style.borderRadius = r1; run(C, {borderRadius: [r0, r1]}, {duration: 240}); run(dot, {opacity: round ? [0, 0, 1] : [1, 0]}, {duration: round ? ms : 160}); dot.style.opacity = round ? 1 : 0;
  mv(X, "translate").set([from.x, 0]).to([to.x, 0], {r: .37 * slow}); mv(Y, "translate").set([0, from.y]).to([0, to.y], {r: .28 * slow}); mv(C, "scale").set(from.w / w).to(to.w / w, {r: .35 * slow}); mv(C, "rotate").set(was ? near(disc.now()[0]) : 0).to(round && plate() ? near(disc.at((disc.l ? (disc.l.currentTime || 0) / 1000 : 0) + ms / 1000)[0]) : 0, {r: .37 * slow});
  if (hide) { hide.style.opacity = 0; F.hide = hide; } F.t = after(ms, () => { flyOff(); land?.(); });
}
const coverOf = () => { const i = $("cover-img"); return i.hidden || !i.getAttribute("src") ? {bg: $("cover-label").style.background || "#22202c"} : i.getAttribute("src"); };
// 메뉴를 옮길 때: 지금 곡의 커버가 레코드에서 목록의 그 줄(없으면 재생바)로, 돌아올 때는 거꾸로
const here = (v) => { const li = document.querySelector(`#view-${v} li[data-mark] .sw, #view-${v} li.current .sw`), n = li && inView([li], 1)[0] || $("bar-cover"); return n?.offsetParent ? n : null; };
const flat = (v) => ["now", "queue", "pick", "find", "mine", "library"].includes(v);
function leave(v, from) { flyOff(); if (v === from || !on("cover") || !flat(v) || !flat(from) || v !== "now" && from !== "now" || !cur() || S.snap?.video?.on) return null; let x = null; guard("cover", () => { const n = from === "now" ? $("cover-label") : here(from); if (n?.offsetParent) x = {from: rectOf(n), src: coverOf(), round: from === "now" && taste("now_shape") === "record"}; }); return x; }
function arrive(x, v) {
  if (v === "now") { const l = $("cover-label"); if (!l.offsetParent) return; const kids = [...l.children]; for (const k of kids) k.style.opacity = 0; const back = l.style.background; F.back = () => { for (const k of kids) k.style.opacity = ""; }; return fly(x.src, x.from, rectOf(l), {round: taste("now_shape") === "record", hide: l, land: () => { F.back(); play("rec", () => mv(l, "scale").to(1, {v: -.9, r: .26, z: .55})); }}); }
  const n = here(v); if (n) fly(x.src, x.from, rectOf(n), {was: x.round, hide: n});
}
fix.cover = () => { flyOff(); for (const k of $("cover-label").children) k.style.opacity = ""; };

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
  const off1 = (r) => mv(old, "opacity").to(0, {r, done: () => old.remove()}), src = t.cover && imgSrc(t.cover); if (x.card && src && !SONG.light) { mv(old, "opacity").to(.35, {r: .5}); fly(src, x.card, rectOf(l), {round: taste("now_shape") === "record", ms: 500, land: () => { old.remove(); mv(l, "scale").to(1, {v: -1.1, r: .3, z: .5}); }}); F.old = old; } else off1(.4);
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

// ---- 영상 볼 때: 틀어 두고 마우스를 가만히 두면 둘레가 어두워지고, 플레이어 밖으로 썸네일 색의 빛이 번짐. 막과 빛은 플레이어의 아래 층이라 플레이어를 안 가리고, 누르는 것도 안 막음. 채팅은 안 어두워짐
const C = {veil: null, halo: null, rect: null, on: false, awake: true, t: null, key: ""};
function cine(rect, playing) {                                                    // video.js가 플레이어를 놓을 때마다(1초에 다섯 번) 부름. 바뀐 것이 있을 때만 일함
  const show = !!rect && has("cine"); if (!show && !C.veil) return; C.on = show; C.playing = playing; if (!C.veil) { const mk = (id) => el("div", {id, "aria-hidden": "true"}); C.veil = mk("vd-veil"); C.halo = mk("vd-halo"); $("vd-box").before(C.veil, C.halo); for (const n of [C.veil, C.halo]) { mv(n, "opacity").keep = true; mv(n, "opacity").set(0); } }
  if (show) { const a = document.querySelector(".aside")?.getBoundingClientRect(), hole = a?.width ? `${Math.round(a.left)}px ${Math.round(a.top)}px, ${Math.round(a.left)}px ${Math.round(a.bottom)}px, 100% ${Math.round(a.bottom)}px, 100% 100%` : "100% 0, 100% 100%", key = [rect.left, rect.top, rect.width, rect.height, hole, S.tint].join(); if (key !== C.key) { C.key = key; Object.assign(C.halo.style, {left: `${rect.left}px`, top: `${rect.top}px`, width: `${rect.width}px`, height: `${rect.height}px`, color: S.tint || "var(--accent)"}); C.veil.style.clipPath = `polygon(0 0, ${hole}, 0 100%)`; } }
  guard("cine", shade);
}
function shade() { const dark = C.on && C.playing && !C.awake ? .62 : 0, lit = C.on && C.playing ? (dark ? .75 : .4) : 0; for (const [n, x, r] of [[C.veil, dark, dark ? 1.1 : .3], [C.halo, lit, 1.4]]) { const m = mv(n, "opacity"); if (m.x[0] !== x) m.to(x, {r}); } }
function wake() { if (!C.on) return; drop(C.t); if (!C.awake) { C.awake = true; play("cine", shade); } C.t = play("cine", () => { C.t = after(2200, () => { C.awake = false; if (C.on) shade(); }); }) ? C.t : null; }
wire("pointermove", wake); wire("keydown", wake); fix.cine = () => { C.veil?.remove(); C.halo?.remove(); C.veil = C.halo = null; };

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
  const fill = (from, to, r, z) => { const s = spring(from, 0, to, r, z < 1 && more ? z * .72 : z), T = rest(s, to, .004); run(f, {scale: Array.from({length: 21}, (_, i) => Math.max(0, i === 20 ? to : s(T * i / 20)[0]).toFixed(3))}, {duration: T * 1000}); };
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
fix.heart = () => { for (const e of document.querySelectorAll(".heart :is(.bit,.ring)")) e.remove(); };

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
  const a = run(s, {translate: ["0px 0px", `${-d}px 0px`]}, {duration: T, easing: "cubic-bezier(.35,0,.6,1)", done: () => { s.style.translate = `${-d}px 0px`; }}), m = {stop: () => a && end(a, false), now: () => [[parseFloat(getComputedStyle(s).translate) || 0, 0]]};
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
let calmT = null; function hush(ms) { const m = $("main"); if (m.classList.contains("hush")) { drop(calmT); } else if (m.scrollHeight > m.clientHeight + 1) return; m.classList.add("hush"); calmT = after(ms, () => m.classList.remove("hush")); }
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

// ---- 서버 채팅을 옮길 때: 고른 표시가 미끄러지고, 그 방이 옆에서 들어옴
function room(was, id) {
  const bar = $("room-bar"), all = [...bar.children], a = all.find((b) => b.dataset.room === was), b = all.find((x) => x.dataset.room === id), d = a && b && all.indexOf(a) > all.indexOf(b) ? -1 : 1, c = S.roomEls.get(id); if (!b) return;
  if (a) slide(b, a, "ring", {r: .3, z: .8});
  if (!c || c.root.hidden) return; mv(c.name, "translate").set([d * 22, 0]).to(0, {r: .3}); mv(c.name, "opacity").set(0).to(1, {r: .22}); mv(c.body, "translate").set([d * Math.min(90, c.body.offsetWidth * .35), 0]).to(0, {r: .32, z: .95}); mv(c.body, "opacity").set(0).to(1, {r: .2});
}
fix.room = () => unmark("ring");

// ---- 채팅에 글이 올 때: 앞의 글이 한 덩어리로 올라가고, 내 글은 입력 칸 쪽에서. 맨 아래를 보고 있을 때만(그건 app.js가 봄)
function say(log, n, mine) {
  const rows = [...log.querySelectorAll(".msg")], h = n.offsetHeight + (parseFloat(getComputedStyle(log).rowGap) || 0), i = rows.indexOf(n), top = log.scrollTop + log.offsetTop - h;
  for (let k = i - 1; k >= 0 && rows[k].offsetTop + rows[k].offsetHeight > top; k--) { const m = mv(rows[k], "translate"), y = m.now()[1][0]; m.set([0, y + h]).to(0, {r: .32, z: .92}); }
  if (mine) { mv(n, "translate").set([0, 30]).to(0, {r: .38, z: .84}); mv(n, "opacity").set(.4).to(1, {r: .2}); } else { mv(n, "translate").set([0, 8]).to(0, {r: .32}); mv(n, "opacity").set(0).to(1, {r: .3, wait: 40}); }
}

// ---- 작은 창과 펼치는 칸: 누른 단추 쪽에서 나오고 그쪽으로 들어감. 닫힌 것은 닫힌 것(hidden)이고, 사라지는 그림만 잠깐 남음(bye). 유튜브를 보는 중에는 안 함(플레이어가 창을 피해 자리를 재야 해서)
const WINS = ".modal, .more-panel, #recent-menu"; let last = null; wire("pointerdown", (e) => { last = e.target.closest?.("button, [role=button]") || null; }); wire("keydown", () => { last = document.activeElement; });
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
  const old = new Map(); for (const li of list.children) { const k = key(li); if (!k) continue; const [[x, vx], [y, vy]] = moved(li); (old.get(k) || old.set(k, []).get(k)).push({y: li.offsetTop + y, x, vx, vy, li}); }
  return old;
}
function land(list, key, old, o) {
  const [top, bottom] = seenRows(list), mine = [...list.children].filter((li) => old.has(key(li))).map((li) => ({li, y: li.offsetTop}));
  for (const {li, y} of mine) {                                                   // 같은 곡이 두 번 있으면 가까운 것끼리
    const from = old.get(key(li)); if (!from.length) continue; const f = from.reduce((a, b) => Math.abs(b.y - y) < Math.abs(a.y - y) ? b : a); from.splice(from.indexOf(f), 1);
    const dy = f.y - y; if (Math.abs(dy) < .5 && Math.abs(f.x) < .5 || (y > bottom || y < top) && (f.y > bottom || f.y < top)) continue;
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
// ---- 재생 화면의 다음 곡을 끌 때: 대기열과 같되 칸이 여러 줄이라, 비켜 주는 곡은 옆 칸이나 다음 줄의 칸으로 감
const G = {d: null,
  start(d) { d.mo = {to: d.from, x: 0, y: 0, tilt: 0}; G.d = d; d.li.classList.add("lift"); mv(d.li, "scale").to(Math.min(1.03, 1 + 12 / (d.li.offsetWidth || 300)), {r: .26, z: .55}); },
  show(d) {
    const m = d.mo, x = d.x - d.x0, y = d.y - d.y0 + $("up-list").scrollTop - d.top0, most = Math.min(2.2, 600 / (d.li.offsetWidth || 300)); m.tilt = m.tilt * .7 + clamp((x - m.x) * .1 + (y - m.y) * .06, -most, most) * .3; m.x = x; m.y = y; mv(d.li, "translate").set([x, y]); mv(d.li, "rotate").to(m.tilt, {r: .2}); drop(m.t); const li = d.li; m.t = after(60, () => { m.tilt = 0; mv(li, "rotate").to(0, {r: .36, z: .4}); });
    if (d.to === m.to) return; const a = Math.min(d.from, m.to, d.to), b = Math.max(d.from, m.to, d.to); m.to = d.to;
    for (let n = a; n <= b; n++) if (n !== d.from) { const k = n > d.from && n <= d.to ? n - 1 : n < d.from && n >= d.to ? n + 1 : n, to = [d.cells[k][0] - d.cells[n][0], d.cells[k][1] - d.cells[n][1]], t = mv(d.li2[n], "translate"); if (t.x[0] !== to[0] || t.x[1] !== to[1]) t.to(to, {r: .32, z: .72}); }
  },
  end(d, go) { drop(d.mo.t); G.d = null; mv(d.li, "scale").to(1, {r: .32, z: .6}); mv(d.li, "rotate").to(0, {r: .3}); const c = d.cells; if (go) { Q.mark(); return void mv(d.li, "translate").to([c[d.to][0] - c[d.from][0], c[d.to][1] - c[d.from][1]], {r: .34, z: .66}); }
    for (const li of d.li2) if (li !== d.li && mv(li, "translate").x.some(Boolean)) mv(li, "translate").to(0, {r: .32, z: .8}); mv(d.li, "translate").to(0, {r: .34, z: .66, done: () => d.li.classList.remove("lift")}); },
  put(d) { G.d = null; for (const li of d.li2 || []) still(li); d.li.classList.remove("lift"); d.mo = null; },
  shot(box) { const why = Date.now() - Q.at < 3000 && box.offsetParent ? Q.why : ""; if (!["queue", "mix"].includes(why) || !on(why)) return null; const old = new Map(); for (const li of box.children) if (li.dataset.id) { const p = moved(li); (old.get(li.dataset.id) || old.set(li.dataset.id, []).get(li.dataset.id)).push({x: li.offsetLeft + p[0][0], y: li.offsetTop + p[1][0], v: [p[0][1], p[1][1]], li}); } return {why, old}; },
  land(box, k) { Q.why = ""; for (const li of box.children) { const c = li.dataset.id && k.old.get(li.dataset.id); if (!c) continue; const at = [li.offsetLeft, li.offsetTop]; if (!c.length) continue; const f = c.reduce((a, b) => Math.hypot(b.x - at[0], b.y - at[1]) < Math.hypot(a.x - at[0], a.y - at[1]) ? b : a); c.splice(c.indexOf(f), 1); const dx = f.x - at[0], dy = f.y - at[1]; if (Math.abs(dx) + Math.abs(dy) < .5) continue;
    const up = f.li.classList.contains("lift"); if (up) { li.classList.add("lift"); for (const p of ["scale", "rotate"]) { const [[x, v]] = mv(f.li, p).now(); mv(li, p).set(x).to(p === "scale" ? 1 : 0, {r: .32, z: .6, v}); } } mv(li, "translate").set([dx, dy]).to(0, {r: .34, z: up ? .66 : .8, v: f.v, done: up ? () => li.classList.remove("lift") : null}); } },
};

// ---- 곡 빼기, 되돌리기, 섞기: 남은 줄이 새 자리로 미끄러지고, 뺀 줄은 왼쪽으로 빠지고, 돌아온 줄은 왼쪽에서 들어옴
function slip(list, key, k) {
  const drops = k.why === "drop", had = new Set(k.old.keys()), base = drops ? {r: .34, z: .9} : {r: .5, z: .86}; let n = 0; const [top, bottom] = seenRows(list), rows = [...list.children].filter((li) => key(li)); for (const li of rows) if (li.offsetTop + li.offsetHeight > top && li.offsetTop < bottom && !had.has(key(li))) { mv(li, "opacity").set(0).to(1, {r: .3, wait: 50}); if (drops) mv(li, "translate").set([-26, 0]).to(0, {r: .36, z: .85, wait: 40}); }
  land(list, key, k.old, (li, dy, f) => { const far = !drops && (f.y > bottom || f.y < top); if (far) mv(li, "opacity").set(0).to(1, {r: .3}); mv(li, "translate").set([0, far ? clamp(dy, -150, 150) : dy]).to(0, {...base, wait: Math.min(n++, 8) * 9}); });
  if (!drops) return; for (const left of k.old.values()) for (const f of left) { if (f.y > bottom || f.y < top) continue; const g = f.li; for (const a of ["data-at", "data-song"]) g.removeAttribute(a); still(g); g.className = "bye-row"; g.setAttribute("aria-hidden", "true"); g.style.top = `${f.y}px`; list.append(g); mv(g, "translate").to([-26, 0], {r: .3}); mv(g, "opacity").to(0, {r: .18, done: () => g.remove()}); }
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

fix.queue = () => { Q.why = ""; if (Q.d) Q.put(Q.d); if (G.d) G.put(G.d); };
const API = {cine, C, before, song, glow, leave, arrive, came, flyOff, SONG, deck, line, bars, look, disc, ring, D, LINE, has, enter, room, say, L, gone: 0, tick, relabel, icon, navTo, vol, heart, lyric, roll, pop, tween, NAMES, bad, live, clocks, level, on, off, play, guard, after, drop, run, mv, moved, still, settle, Q, G};
return API;
})();
