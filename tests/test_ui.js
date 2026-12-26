// 화면 시험(브라우저 없이): 서버 재생이 끝나면 막대가 사라지고 레코드와 버튼이 내 PC 재생을 따라가는지
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const els = {};
function mk() {
  const cls = new Set();
  return {hidden: false, textContent: "", className: "", value: "", dataset: {}, style: {}, children: [], disabled: false,
    classList: {add: (c) => cls.add(c), remove: (c) => cls.delete(c), contains: (c) => cls.has(c), toggle: (c, on) => { on = on ?? !cls.has(c); on ? cls.add(c) : cls.delete(c); return on; }},
    append() {}, replaceChildren() {}, remove() {}, addEventListener() {}, setAttribute(k, v) { this[k] = v; }, getAttribute() { return null; }, removeAttribute() {}, querySelector: () => mk(), querySelectorAll: () => [], focus() {}, scrollTo() {}};
}
const document = {getElementById: (id) => els[id] ??= mk(), createElement: mk, createTextNode: (t) => t, addEventListener() {}, querySelectorAll: () => [], querySelector: () => mk(), body: mk(), documentElement: mk()};
const ctx = {document, location: {search: "", host: "x"}, URLSearchParams, WebSocket: function () {}, setTimeout: () => 0, setInterval: () => 0, clearTimeout() {}, fetch: async () => ({json: async () => ({})}), window: {addEventListener() {}, matchMedia: () => ({matches: false, addEventListener() {}})}, addEventListener() {}, console, navigator: {}};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname, "../karly_app/ui/app.js"), "utf8") + "\n;globalThis.T={S,handle,renderTogether,renderNow};", ctx);
const {S, handle} = ctx.T, spin = () => els.cover.classList.contains("spin");
const track = {id: "1", title: "곡", artist: "가수", duration_ms: 100000, badges: []};
const live = {guild_id: "1", guild_name: "서버", phase: "live", played_ms: 5000, bitrate_k: 96};
S.snap = {queue: [track], index: 0, player: {playing: false, paused: false, position_ms: 0}, together: null, conn: {state: "online"}, me: {}, settings: {}, chat: {messages: [], listeners: [], emojis: []}, guilds: [], update: {}, presence: "off"};
handle({kind: "together", data: live});
assert(!els["together-bar"].hidden && spin(), "공유 중");
handle({kind: "together", data: {}});                                    // 끝나면 파이썬이 빈 값을 보냄
assert(els["together-bar"].hidden, "막대가 사라져야 함");
handle({kind: "player", data: {playing: true, paused: false, position_ms: 5000}});
assert(spin() && els["np-eyebrow"].textContent === "NOW PLAYING", "내 PC 재생이면 레코드가 돎");
handle({kind: "together", data: live});
handle({kind: "tick", data: {player: {playing: true, paused: false, position_ms: 6000}, together: null, presence: "off"}});
assert(els["together-bar"].hidden && els["np-eyebrow"].textContent === "NOW PLAYING", "알림을 놓쳐도 1초 안에 맞춰짐");
console.log("화면 시험 통과");
