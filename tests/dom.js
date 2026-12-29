// 브라우저 없이 화면 코드를 돌리는 작은 가짜 화면. require("./dom.js")("S,handle,…") → 그 이름들과 sent(서버에 부탁한 것), timers, node(id)
const vm = require("vm");
let active = null, sent = [], answer = {ok: true}, timers = [], reply = null;
class Node {
  constructor(tag) { this.tag = this.tagName = tag.toUpperCase(); this.kids = []; this.at = {}; this.on = {}; this.style = {setProperty() {}, removeProperty() {}}; this.dataset = {}; this.hidden = false; this.value = ""; this.text = ""; this.top = null; this.clientWidth = this.scrollWidth = 0;
    const me = this; this.classList = {list: () => (me.className || "").split(" ").filter(Boolean), contains: (c) => me.classList.list().includes(c), add: (c) => me.classList.toggle(c, true), remove: (c) => me.classList.toggle(c, false),
      toggle: (c, on) => { const l = me.classList.list(), has = l.includes(c); on = on ?? !has; me.className = (on ? (has ? l : [...l, c]) : l.filter((x) => x !== c)).join(" "); return on; }}; this.className = ""; }
  append(...k) { for (let c of k) { if (typeof c === "string") { const t = c; c = new Node("#text"); c.text = t; } if (c instanceof Node) { c.remove(); c.up = this; this.kids.push(c); } } }
  get firstChild() { return this.kids[0] || null; } get lastChild() { return this.kids.at(-1) || null; } get children() { return this.kids; } get nextSibling() { return this.up?.kids[this.up.kids.indexOf(this) + 1] || null; }
  insertBefore(n, b) { n.remove(); n.up = this; this.kids.splice(b ? this.kids.indexOf(b) : this.kids.length, 0, n); } scrollIntoView() {}
  prepend(n) { n.remove(); n.up = this; this.kids.unshift(n); }
  remove() { if (this.up) { this.up.kids = this.up.kids.filter((x) => x !== this); this.up = null; } }
  get parentNode() { return this.up || null; } cloneNode() { const n = new Node(this.tag); n.className = this.className; n.text = this.text; n.append(...this.kids.map((k) => k.cloneNode())); return n; } replaceWith(n) { this.after(n); this.remove(); }
  replaceChildren(...k) { this.text = ""; for (const c of [...this.kids]) c.remove(); this.append(...k); }
  setAttribute(k, v) { this.at[k] = String(v); if (k.startsWith("data-")) this.dataset[k.slice(5)] = String(v); if (k === "value") this.value = v; } getAttribute(k) { return this.at[k] ?? null; } removeAttribute(k) { delete this.at[k]; }
  addEventListener(k, f) { (this.on[k] ||= []).push(f); }
  set textContent(v) { this.replaceChildren(); this.text = String(v); } get textContent() { return this.text + this.kids.map((k) => k.textContent).join(""); }
  fits(sel) { return sel.split(",").some((s) => { s = s.trim(); const m = /^(\w+)?(?:\.([\w-]+))?(?:\[data-(\w+)(?:=(?:"([^"]*)"|([\w-]+)))?\])?$/.exec(s); return !!m && (!m[1] || m[1].toUpperCase() === this.tag) && (!m[2] || this.classList.contains(m[2])) && (!m[3] || ((m[4] ?? m[5]) !== undefined ? this.dataset[m[3]] === (m[4] ?? m[5]) : m[3] in this.dataset)); }); }
  closest(s) { return this.fits(s) ? this : this.up?.closest(s) || null; } querySelectorAll(s) { return this.kids.flatMap((k) => [...(k.fits(s) ? [k] : []), ...k.querySelectorAll(s)]); } querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  after(n) { if (!this.up) return; n.remove(); n.up = this.up; this.up.kids.splice(this.up.kids.indexOf(this) + 1, 0, n); }
  contains(n) { return n === this || !!n?.up && this.contains(n.up); } get isConnected() { return this === body || !!this.up?.isConnected; }
  focus() { active = this; } setSelectionRange() {} scrollTo() {} getBoundingClientRect() { return {top: 0, left: 0, right: 0, width: 0, height: 0}; }
  fire(k, e = {}) { const ev = {target: this, detail: 1, preventDefault() {}, stopPropagation() {}, ...e}; for (let n = this, up; n; n = up) { up = n.up; for (const f of n.on[k] || []) f(ev); } }
}
const heard = {};      // 화면 전체에 건 것(키 누르기 같은 것): press로 부름
const body = new Node("body"), ids = {}, document = {getElementById: (id) => { if (!ids[id]) { ids[id] = new Node(id === "pl-new" ? "input" : "div"); body.append(ids[id]); } return ids[id]; }, createElement: (t) => new Node(t), createElementNS: (_, t) => new Node(t), createTextNode: (t) => { const n = new Node("#text"); n.textContent = t; return n; }, addEventListener(k, f) { (heard[k] ||= []).push(f); }, querySelectorAll: () => [], querySelector: () => new Node("div"), body, documentElement: new Node("html"),
  get activeElement() { return active?.isConnected ? active : body; }};
const ctx = {document, requestAnimationFrame: () => 0, getComputedStyle: () => ({}), location: {search: "", host: "x"}, URLSearchParams, WebSocket: function () {}, setTimeout: (f, ms) => { timers.push([f, ms]); return timers.length; }, setInterval: () => 0, clearInterval() {}, clearTimeout(n) { if (n) timers[n - 1] = null; }, fetch: async (u, o) => { const m = u.split("/").pop(), a = JSON.parse(o.body).args; sent.push([m, a]); return {json: async () => reply ? reply(m, a) : answer}; },
  window: {innerWidth: 1200, addEventListener() {}, matchMedia: () => ({matches: false})}, console, navigator: {}};
module.exports = (names, more = {}) => {
  Object.assign(ctx.window, more.window); Object.assign(ctx, {...more, window: ctx.window}); vm.createContext(ctx); vm.runInContext(require("./page.js")("motion.js") + "\n" + require("./page.js")("app.js") + "\n" + require("./page.js")("video.js") + "\n" + require("./page.js")("sing.js") + `\n;globalThis.T={${names}};`, ctx);
  return {...ctx.T, ctx, sent, timers, body, Node, node: (id) => document.getElementById(id), focus: (n) => { active = n; }, focused: () => document.activeElement, reply: (f) => { reply = f; }, press: (key, e = {}) => { const ev = {key, target: document.activeElement, preventDefault() { ev.done = true; }, stopPropagation() {}, ...e}; for (const f of heard.keydown || []) f(ev); return !!ev.done; }, wait: () => new Promise((r) => setImmediate(r))};
};
