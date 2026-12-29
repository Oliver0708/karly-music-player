// 하늘 테마(sky.js): 하루의 모든 분에 글씨가 읽히는지, 시계와 고르기, 끄면 남는 것이 없는지 (브라우저 없이)
const vm = require("vm"), assert = require("assert"), page = require("./page.js");
const els = {}, vars = {}; let ticks = [], stopped = [], drawn = 0, clock = 0;
const g2d = () => new Proxy({}, {get: (o, k) => k in o ? o[k] : k === "createLinearGradient" ? () => ({addColorStop(p, c) { assert(p >= 0 && p <= 1 && /^(#[0-9a-f]{6}|rgba\(\d+,\d+,\d+,[\d.]+\))$/.test(c), `${p} ${c}`); }}) : k === "getImageData" ? () => ({data: []}) : () => {}, set: (o, k, v) => { if (k === "fillStyle" && typeof v === "string") assert(/^#[0-9a-f]{6}$/.test(v), v); o[k] = v; return true; }});
function mk() {
  const cls = new Set();
  return {hidden: false, textContent: "", value: "", dataset: {}, style: {setProperty() {}, removeProperty() {}}, children: [], width: 0, height: 0,
    classList: {add: (c) => cls.add(c), remove: (...cs) => cs.forEach((c) => cls.delete(c)), contains: (c) => cls.has(c), toggle: (c, on) => { on = on ?? !cls.has(c); on ? cls.add(c) : cls.delete(c); return on; }},
    append(...x) { this.children.push(...x); }, prepend() {}, replaceChildren() {}, remove() {}, on: {}, addEventListener(k, f) { this.on[k] = f; }, setAttribute(k, v) { this[k] = v; }, getAttribute() { return null; }, removeAttribute() {}, querySelector: () => mk(), querySelectorAll: () => [], focus() {}, scrollTo() {}, contains: () => false, getContext() { drawn++; return g2d(); }};
}
const root = mk(); root.style = {setProperty: (k, v) => { vars[k] = v; }, removeProperty: (k) => { delete vars[k]; }};
const document = {hidden: false, getElementById: (id) => els[id] ??= mk(), createElement: mk, createElementNS: mk, createTextNode: (t) => t, addEventListener() {}, querySelectorAll: () => [], querySelector: () => mk(), body: mk(), documentElement: root};
class Day extends Date { getHours() { return Math.floor(clock / 60); } getMinutes() { return clock % 60; } }
const ctx = {document, Date: Day, location: {search: "", host: "x"}, URLSearchParams, WebSocket: function () {}, setTimeout: () => 0, setInterval: (f, ms) => { ticks.push([f, ms]); return ticks.length; }, clearInterval: (n) => stopped.push(n), clearTimeout() {}, fetch: async () => ({json: async () => ({ok: true})}),
  window: {innerWidth: 1200, innerHeight: 750, devicePixelRatio: 1, addEventListener() {}, matchMedia: () => ({matches: false, addEventListener() {}})}, addEventListener() {}, console, navigator: {}};
vm.createContext(ctx); vm.runInContext(["motion.js", "sky.js", "app.js", "video.js"].map(page).join("\n") + "\n;globalThis.T={S,SKY,contrast,lum,mix,rgb,applyLook,renderSkies,ACTIONS,LOOK_VARS,LOOK_START};", ctx); drawn = 0;      // 켜질 때 이모지 칸이 글자 폭을 재려고 쓰는 것은 안 셈
const T = ctx.T, {S, SKY} = T, sent = [];

assert.equal(SKY.SKIES.length, 10); assert.equal(new Set(SKY.SKIES.map((k) => k.id)).size, 10); SKY.SKIES.forEach((k, i) => assert(!i || k.m > SKY.SKIES[i - 1].m, "시각 차례"));
// 정한 시각에는 그 하늘 그대로
for (const k of SKY.SKIES) { const x = SKY.at(k.m % 1440); assert.deepEqual([...x.c], [...k.c], k.id); assert.equal(!!x.day, !!k.day); assert.equal(SKY.near(k.m % 1440).id, k.id); }

// 글씨 대비: 열 하늘과 하루의 1440분, 포인트 색마다. 글씨 뒤에 올 수 있는 색 전부(하늘, 빛, 건물, 불, 별) 위에, 그리고 그 위에 비치는 판이 한 겹(넓은 곳은 두 겹) 깔린 것까지
const on = (v) => { if (v[0] === "#") return [v, 1]; const m = /^rgba\((\d+),(\d+),(\d+),([\d.]+)\)$/.exec(v); return ["#" + m.slice(1, 4).map((x) => (+x).toString(16).padStart(2, "0")).join(""), +m[4]]; };
const TEXT = ["--strong", "--text", "--sub", "--muted", "--dim", "--accent-text", "--link", "--head", "--bad-text"], low = {}, note = (k, v, why) => { if (!(low[k]?.[0] <= v)) low[k] = [v, why]; };
function check(k, pt, why) {
  const v = SKY.vars(k, pt), base = SKY.under(k), one = [], panels = ["--side", "--aside", "--card", "--card2", "--hover", "--field", "--btn"].map((n) => on(v[n]));
  for (const c of base) for (const [p, t] of panels) one.push(T.mix(c, p, t));
  const two = SKY.under(k, true).flatMap((c) => panels.map(([p, t]) => T.mix(c, p, t))), l1 = two.map(T.lum), all = [...base, ...one]; for (const c of [Math.min(...l1), Math.max(...l1)].map((v) => two[l1.indexOf(v)])) for (const [p, t] of panels) all.push(T.mix(c, p, t));
  const ls = all.map(T.lum), lo = Math.min(...ls), hi = Math.max(...ls), worst = (c) => { const l = T.lum(c); return l > hi ? (l + .05) / (hi + .05) : l < lo ? (lo + .05) / (l + .05) : 1; };
  for (const n of TEXT) note(n, worst(v[n]), why);
  note("흐린 가사", Math.min(...base.map((c) => T.contrast(T.mix(c, v["--strong"], +v["--ly"]), c))), why); note("얼굴 글자", T.contrast(v["--field-line"], v["--text"]), why);
  note("막대와 버튼", worst(v["--accent"]), why); note("버튼 글씨", T.contrast(v["--accent"], v["--accent-ink"]), why); note("딱지", T.contrast(v["--tag"], v["--tag-ink"]), why); note("창틀 글씨", T.contrast(SKY.bar(k), v["--text"]), why); note("뜬 메뉴", T.contrast(v["--side-solid"], v["--dim"]), why);
}
const points = ["", "#f472b6", "#facc15", "#4ade80", "#6d8bff", "#101010", "#ffffff"];
for (const k of SKY.SKIES) for (const p of points) check(k, p, `${k.id} ${p}`);
let flips = 0, jump = 0, last = SKY.at(1439);
for (let m = 0; m < 1440; m++) { const k = SKY.at(m); for (const p of m % 10 ? [""] : points) check(k, p, `${m}분 ${p}`);
  if (!!k.day !== !!last.day) flips++; else jump = Math.max(jump, ...k.c.flatMap((c, i) => T.rgb(c).map((v, j) => Math.abs(v - T.rgb(last.c[i])[j])))); last = k; }
console.log("가장 낮은 대비", Object.entries(low).map(([k, [v, w]]) => `${k} ${v.toFixed(2)} (${w})`).join(", ")); console.log("글씨 색이 뒤집히는 때", flips, "번, 그 밖에 1분에 바뀌는 가장 큰 색", jump, "/255");
for (const [k, [v, w]] of Object.entries(low)) assert(v >= (k === "막대와 버튼" ? 2.99 : 4.49), `${k} ${v} ${w}`);
assert.equal(flips, 2); assert(jump <= 6, String(jump));

// 고르고, 시계를 켜고, 끄기
ctx.call = async (m, a) => { sent.push([m, a]); return {ok: true}; }; vm.runInContext("call = globalThis.call", ctx);
S.snap = {update: {}, player: {}, app: {bar: true}, settings: {bg_mode: "default", accent: ""}, conn: {}, features: []}; const put = (x) => { Object.assign(S.snap.settings, x); T.applyLook(); };
put({}); assert(els.sky === undefined || !drawn, "안 쓰면 아무것도 안 그림"); assert(!vars["--bg"]);
const ticks0 = ticks.length; put({bg_mode: "sky", sky: "blue"}); assert.equal(drawn, 1); assert(!els.sky.hidden && els.sky.width === 1200 && root.classList.contains("over-image") && root.style.colorScheme === "dark"); const T0 = ticks.length; assert.equal(T0, ticks0, "시계는 꺼짐");
put({}); put({accent: "#f472b6"}); assert.equal(drawn, 1, "같은 하늘은 다시 안 그림"); assert(Object.keys(vars).every((k) => T.LOOK_VARS.includes(k)), "모르는 값을 안 씀");
put({sky: "dawn"}); assert.equal(drawn, 2); assert.equal(root.style.colorScheme, "light");
put({sky: "없는이름"}); assert.equal(drawn, 2, "모르는 이름이면 첫 하늘");
clock = 12 * 60; put({sky_clock: true}); assert.equal(drawn, 3); assert.equal(ticks.length, T0 + 1); assert.equal(ticks[T0][1], 60000);
const tick = ticks[T0][0]; tick(); assert.equal(drawn, 3, "색이 그대로면 안 그림"); clock = 15 * 60; tick(); assert.equal(drawn, 4); document.hidden = true; clock = 23 * 60; tick(); assert.equal(drawn, 4, "안 보이는 동안 쉼"); document.hidden = false; tick(); assert.equal(drawn, 5);
put({}); assert.equal(ticks.length, T0 + 1, "시계는 하나만");
// 창틀 색은 눈에 보일 만큼 달라졌을 때만 알림: 하루 종일 켜 두어도
sent.length = 0; for (clock = 0; clock < 1440; clock++) tick(); const bars = sent.filter(([m]) => m === "window_bar"); console.log("하루에 창틀 색을 알린 수", bars.length); assert(bars.length > 5 && bars.length < 260); assert(bars.every(([, a]) => T.contrast(a.bg, a.fg) >= 4.5));
put({bg_mode: "default"}); assert(els.sky.hidden && els.sky.width === 0 && els.sky.height === 0 && stopped.length === 1 && !vars["--bg"] && !vars["--side-solid"] && !root.classList.contains("over-image") && !root.classList.contains("over-sky"), "끄면 남는 것이 없음"); const n = drawn; tick(); assert.equal(drawn, n);
// 설정의 버튼: 처음 고르면 지금 시각에 가까운 하늘, 하나를 고르면 시계가 멈춤
S.snap.settings.sky = ""; clock = 20 * 60 + 40; sent.length = 0; T.ACTIONS.bg_mode({dataset: {mode: "sky"}}); assert.deepEqual(JSON.parse(JSON.stringify(sent.find(([m]) => m === "set_look")[1])), {changes: {bg_mode: "sky", sky: "lights"}});
S.snap.settings.sky_clock = true; T.renderSkies(S.snap.settings); assert(S.skies.length === 10 && S.skies.every((b) => b["aria-pressed"] === "false") && !els["sky-note"].hidden); S.skies[2].on.click(); assert(S.snap.settings.sky === "noon" && S.snap.settings.sky_clock === false && S.skies[2]["aria-pressed"] === "true" && els["sky-note"].hidden);
assert(T.LOOK_START.bg_mode === "default" && T.LOOK_START.sky_clock === false);
console.log("하늘 테마 시험 통과");
