// 음악 고르기 시험(브라우저 없이, 작은 가짜 화면): 누르면 틀지 않고 할 일이 펼쳐지는지, 목록이 새로 와도 그대로인지
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
let active = null, sent = [], answer = {ok: true};
class Node {
  constructor(tag) { this.tag = this.tagName = tag.toUpperCase(); this.kids = []; this.at = {}; this.on = {}; this.style = {setProperty() {}, removeProperty() {}}; this.dataset = {}; this.hidden = false; this.value = ""; this.text = ""; this.top = null;
    const me = this; this.classList = {list: () => (me.className || "").split(" ").filter(Boolean), contains: (c) => me.classList.list().includes(c), add: (c) => me.classList.toggle(c, true), remove: (c) => me.classList.toggle(c, false),
      toggle: (c, on) => { const l = me.classList.list(), has = l.includes(c); on = on ?? !has; me.className = (on ? (has ? l : [...l, c]) : l.filter((x) => x !== c)).join(" "); return on; }}; this.className = ""; }
  append(...k) { for (const c of k) if (c instanceof Node) { c.remove(); c.up = this; this.kids.push(c); } }
  remove() { if (this.up) { this.up.kids = this.up.kids.filter((x) => x !== this); this.up = null; } }
  replaceChildren(...k) { for (const c of [...this.kids]) c.remove(); this.append(...k); }
  setAttribute(k, v) { this.at[k] = String(v); if (k.startsWith("data-")) this.dataset[k.slice(5)] = String(v); if (k === "value") this.value = v; } getAttribute(k) { return this.at[k] ?? null; } removeAttribute(k) { delete this.at[k]; }
  addEventListener(k, f) { (this.on[k] ||= []).push(f); }
  set textContent(v) { this.replaceChildren(); this.text = String(v); } get textContent() { return this.text + this.kids.map((k) => k.textContent).join(""); }
  fits(sel) { return sel.split(",").some((s) => { s = s.trim(); const m = /^(\w+)?(?:\.([\w-]+))?(?:\[data-(\w+)(?:=([\w-]+))?\])?$/.exec(s); return !!m && (!m[1] || m[1].toUpperCase() === this.tag) && (!m[2] || this.classList.contains(m[2])) && (!m[3] || (m[4] ? this.dataset[m[3]] === m[4] : m[3] in this.dataset)); }); }
  closest(s) { return this.fits(s) ? this : this.up?.closest(s) || null; } querySelectorAll(s) { return this.kids.flatMap((k) => [...(k.fits(s) ? [k] : []), ...k.querySelectorAll(s)]); } querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  contains(n) { return n === this || !!n?.up && this.contains(n.up); } get isConnected() { return this === body || !!this.up?.isConnected; }
  focus() { active = this; } setSelectionRange() {} scrollTo() {} getBoundingClientRect() { return {top: 0, left: 0, right: 0, width: 0, height: 0}; }
  fire(k, e = {}) { const ev = {target: this, detail: 1, preventDefault() {}, ...e}; for (let n = this, up; n; n = up) { up = n.up; for (const f of n.on[k] || []) f(ev); } }
}
const body = new Node("body"), ids = {}, document = {getElementById: (id) => { if (!ids[id]) { ids[id] = new Node(id === "pl-new" ? "input" : "div"); body.append(ids[id]); } return ids[id]; }, createElement: (t) => new Node(t), addEventListener() {}, querySelectorAll: () => [], querySelector: () => new Node("div"), body, documentElement: new Node("html"),
  get activeElement() { return active?.isConnected ? active : body; }};
const ctx = {document, location: {search: "", host: "x"}, URLSearchParams, WebSocket: function () {}, setTimeout: () => 0, setInterval: () => 0, clearTimeout() {}, fetch: async (u, o) => { sent.push([u.split("/").pop(), JSON.parse(o.body).args]); return {json: async () => answer}; },
  window: {innerWidth: 1200, addEventListener() {}, matchMedia: () => ({matches: false})}, console, navigator: {}, confirm: () => true};
vm.createContext(ctx); vm.runInContext(fs.readFileSync(path.join(__dirname, "../karly_app/ui/app.js"), "utf8") + "\n;globalThis.T={S,handle,renderPick,openSong};", ctx);
const {S, handle, renderPick, openSong} = ctx.T, box = document.getElementById("pick-body"), wait = () => new Promise((r) => setImmediate(r));
const song = (i, x = {}) => ({url: `https://www.youtube.com/watch?v=v${String(i).padStart(10, "0")}`, title: `곡 ${i}`, artist: "가수", duration_ms: 1000, ...x});
const library = (x = {}) => ({state: "ok", karly: {favorites: [song(1)], playlists: [{id: "7", title: "겨울", songs: [song(2), song(2)]}], history: [song(5)], genres: ["POP"], picks: {items: [song(9)]}}, pc: {favorites: [{title: "파일", path: "/a.mp3"}], playlists: []}, recent: [song(1), song(2)],
  mine: {top: [song(2, {n: 12}), song(1, {n: 3})], genres: [{name: "케이팝", count: 80, songs: [song(2, {n: 12})]}, {name: "", count: 1, songs: [song(1)]}], finding: 1}, ...x});
S.snap = {library: library(), queue: [], index: -1, player: {}, guilds: [], settings: {}, party: {}, together: null}; S.view = "pick";
const rows = () => box.querySelectorAll("li.song"), acts = () => box.querySelectorAll("button").filter((b) => b.closest(".song-acts")), names = () => acts().map((b) => b.textContent), go = (t) => { S.pickTab = t; S.openPl = S.openGenre = S.openSong = null; renderPick(); }, press = async (n) => { acts().find((b) => b.textContent.includes(n)).fire("click"); await wait(); await wait(); };
const asks = () => sent.filter(([m]) => m.startsWith("lib_"));
(async () => {
  go("recent"); rows()[1].fire("click"); assert.deepEqual(names(), ["지금 재생하기", "대기열에 추가하기", "★ 즐겨찾기", "플레이리스트에 추가하기", "제거"]); assert.equal(asks().length, 0, "누르기만 해서는 아무것도 안 틂");
  assert(!box.textContent.includes("대기열에추가") && !box.querySelectorAll("button").some((b) => b.textContent === "대기열에"), "줄의 '대기열에' 버튼은 없음");
  rows()[1].fire("click", {detail: 2}); assert.equal(acts().length, 5, "두 번 눌러도 펼쳐진 채"); rows()[2].fire("click"); assert.equal(acts().length, 5, "한 번에 한 곡만"); rows()[0].fire("click"); assert(!names().includes("제거"), "칼리의 기록에는 제거가 없음");
  rows()[2].fire("click"); active = acts()[4]; handle({kind: "library", data: library({recent: [song(8), song(1), song(2)]})}); assert(rows()[3].classList.contains("open") && acts().length === 5 && active === acts()[4], "새 곡이 와도 그 곡이 펼쳐진 채, 키보드 자리도 그대로");
  const same = rows()[0]; handle({kind: "library", data: library({recent: [song(8), song(1), song(2)]})}); assert(rows()[0] === same, "바뀐 것이 없으면 다시 안 그림");
  await press("제거"); assert.deepEqual([asks().at(-1)[1].op, asks().at(-1)[1].song.title], ["recent_remove", "곡 2"]); handle({kind: "library", data: library({recent: [song(8), song(1)]})}); assert(acts().length === 0 && S.openSong === null && active === rows()[2].querySelector(".tl-main"), "뺀 뒤에는 그 자리의 곡으로");
  rows()[1].querySelector(".tl-main").fire("keydown", {key: "Enter"}); assert.equal(acts().length, 5, "Enter로도 열림"); await press("대기열에"); assert(asks().at(-1)[1].mode === "queue" && !acts().length); rows()[1].fire("click"); await press("지금 재생"); assert(asks().at(-1)[1].mode === "play" && asks().at(-1)[1].songs.length === 1);
  go("today"); assert.deepEqual(box.querySelectorAll(".plays").map((x) => x.textContent), ["12번", "3번"]); assert(!box.textContent.includes("곡 9"), "칼리의 추천곡은 여기에 안 나옴"); rows()[0].fire("click"); assert(names().includes("☆ 즐겨찾기")); await press("즐겨찾기"); assert.equal(asks().at(-1)[1].op, "fav_add"); await press("플레이리스트에"); assert(!ids["pl-modal"].hidden && S.plSong.title === "곡 2"); await press("제거"); assert.equal(asks().at(-1)[1].op, "top_remove");
  go("fav"); rows()[1].fire("click"); assert.deepEqual(names(), ["지금 재생하기", "대기열에 추가하기", "플레이리스트에 추가하기", "제거"]); await press("제거"); assert.deepEqual([asks().at(-1)[1].op, asks().at(-1)[1].where], ["fav_remove", "pc"]);
  go("pl"); assert(box.kids[0].tag === "FORM", "만드는 칸이 맨 위"); assert.deepEqual(box.querySelectorAll("option").map((o) => o.textContent), ["칼리 봇에도", "이 PC에서만"]); rows()[0].fire("click"); assert.equal(rows().length, 2); rows()[1].fire("click"); assert(!rows()[0].classList.contains("open") && rows()[1].classList.contains("open"), "같은 곡이 두 번 있어도 누른 줄만"); await press("제거"); assert.equal(asks().at(-1)[1].op, "pl_remove");
  go("genre"); assert.deepEqual(rows().map((r) => r.querySelector(".tl-title").textContent), ["케이팝", "아직 모르는 곡"]); assert(box.textContent.includes("80곡") && box.querySelectorAll(".genre").length === 1); rows()[0].fire("click"); assert(rows().length === 1 && box.textContent.includes("80곡 가운데")); rows()[0].fire("click"); await press("제거"); assert.equal(asks().at(-1)[1].op, "genre_remove");
  handle({kind: "library", data: library({mine: {top: [], genres: [], finding: 0}})}); assert(box.textContent.includes("아직 없어요"), "목록이 없어지면 바깥으로"); go("today"); assert(box.textContent.includes("아직 없어요"));
  console.log("음악 고르기 시험 통과");
})().catch((e) => { console.error(e); process.exit(1); });
