// 채팅 화면 시험(브라우저 없이, 작은 가짜 화면으로): 이모지, 답장, 지우기, 최근 대화로. 글 하나하나에 높이가 있어서 스크롤도 봄
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
let doc, n = 0; const ok = (name, v, d) => { if (!v) { console.log("실패", name, d === undefined ? "" : d); process.exit(1); } n++; console.log("통과", name); };
function fits(e, one) {                                                             // 태그, .이름, #아이디, [속성=값], :not([hidden])
  const m = one.match(/^([a-z]+)?((?:[.#][\w-]+|\[[^\]]+\]|:not\(\[hidden\]\))*)$/i); if (!m) throw new Error("모르는 고르기 " + one);
  if (m[1] && e.tagName !== m[1].toUpperCase()) return false;
  return (m[2].match(/[.#][\w-]+|\[[^\]]+\]|:not\(\[hidden\]\)/g) || []).every((p) => p[0] === "." ? e.classList.contains(p.slice(1)) : p[0] === "#" ? e.id === p.slice(1) : p[0] === ":" ? !e.hidden : ((a) => a[1] === undefined ? e.getAttribute(a[0]) !== null : e.getAttribute(a[0]) === a[1].replace(/"/g, ""))(p.slice(1, -1).split("=")));
}
const match = (e, sel) => sel.split(",").some((s) => { const ps = s.trim().split(/\s+/); if (!fits(e, ps.pop())) return false; let up = e.parentElement; while (ps.length) { const p = ps.pop(); while (up && !fits(up, p)) up = up.parentElement; if (!up) return false; up = up.parentElement; } return true; });
class El {
  constructor(tag) { Object.assign(this, {tagName: tag.toUpperCase(), childNodes: [], parentElement: null, attrs: {}, on: {}, _cls: new Set(), value: "", st: 0, id: "", view: 200}); this.style = {setProperty() {}, removeProperty() {}};
    this.classList = {add: (c) => this._cls.add(c), remove: (c) => this._cls.delete(c), contains: (c) => this._cls.has(c), toggle: (c, on) => { on = on ?? !this._cls.has(c); on ? this._cls.add(c) : this._cls.delete(c); return on; }}; }
  get className() { return [...this._cls].join(" "); } set className(v) { this._cls = new Set(String(v).split(/\s+/).filter(Boolean)); }
  get hidden() { return "hidden" in this.attrs; } set hidden(v) { if (v) this.attrs.hidden = ""; else delete this.attrs.hidden; }
  get disabled() { return "disabled" in this.attrs; } set disabled(v) { if (v) this.attrs.disabled = ""; else delete this.attrs.disabled; }
  setAttribute(k, v) { if (k === "class") this.className = v; else this.attrs[k] = String(v); if (k === "id") this.id = v; } getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; } removeAttribute(k) { delete this.attrs[k]; }
  get dataset() { return new Proxy({}, {get: (_, k) => this.attrs["data-" + k], set: (_, k, v) => { this.attrs["data-" + k] = String(v); return true; }}); }
  get children() { return this.childNodes.filter((c) => c instanceof El); } get firstChild() { return this.childNodes[0] || null; } get nextSibling() { const s = this.parentElement?.childNodes || []; return s[s.indexOf(this) + 1] || null; }
  get textContent() { return this.childNodes.map((c) => c instanceof El ? c.textContent : c).join(""); } set textContent(v) { for (const c of this.children) c.remove(); this.childNodes = v === "" ? [] : [String(v)]; }
  set innerHTML(v) { throw new Error("innerHTML은 쓰지 않음"); }
  insertBefore(c, at) { if (c instanceof El) { c.remove(); c.parentElement = this; } else c = String(c); const i = at ? this.childNodes.indexOf(at) : -1; if (i < 0) this.childNodes.push(c); else this.childNodes.splice(i, 0, c); }
  append(...cs) { for (const c of cs) this.insertBefore(c, null); } replaceChildren(...cs) { this.textContent = ""; this.append(...cs); } replaceWith(x) { const p = this.parentElement; p.insertBefore(x, this); this.remove(); }
  remove() { const p = this.parentElement; if (!p) return; p.childNodes.splice(p.childNodes.indexOf(this), 1); this.parentElement = null; if (this.contains(doc.activeElement)) doc.activeElement = doc.body; p.scrollTop = p.st; }
  contains(x) { while (x && x !== this) x = x.parentElement; return !!x; } closest(s) { let e = this; while (e && !match(e, s)) e = e.parentElement; return e; }
  querySelectorAll(s) { return this.children.flatMap((c) => [...(match(c, s) ? [c] : []), ...c.querySelectorAll(s)]); } querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  addEventListener(k, f) { (this.on[k] ||= []).push(f); }
  fire(k, x = {}) { let stop = false; const e = {target: this, key: "", detail: 1, preventDefault() { e.no = true; }, stopPropagation() { stop = true; }, ...x}; if (k === "click" && this.disabled) return e; for (const f of doc.capture[k] || []) f(e); let at = this; while (at && !stop) { e.currentTarget = at; for (const f of at.on[k] || []) f(e); at = at.parentElement; } if (!stop) for (const f of doc.on[k] || []) f(e); return e; }
  focus() { if (!this.disabled) doc.activeElement = this; } setSelectionRange() {} scrollTo() {} getBoundingClientRect() { return {left: 900, right: 930, top: 300, bottom: 324}; }
  // 자리: 글은 글자 수만큼, 이모지가 있으면 더 높음. 다른 것은 0
  get offsetHeight() { return this._cls.has("msg") ? 40 + Math.floor(this.querySelector(".msg-text").textContent.length / 20) * 20 + (this.querySelector(".marks") ? 28 : 0) : this._cls.has("react-pop") ? 120 : 0; } get offsetWidth() { return 252; }
  get offsetTop() { if (!this._cls.has("msg")) return 50; let y = 50; for (const c of this.parentElement.children) { if (c === this) return y; y += c.offsetHeight; } return y; }
  get clientHeight() { return this.view; } get scrollHeight() { return Math.max(this.view, this.children.reduce((a, c) => a + c.offsetHeight, 0)); }
  get scrollTop() { return this.st; } set scrollTop(v) { const t = Math.max(0, Math.min(v, this.scrollHeight - this.view)), was = this.st; this.st = t; if (t !== was && this._cls.has("chat-log")) this.fire("scroll"); }
}
const ids = {}, html = fs.readFileSync(path.join(__dirname, "../karly_app/ui/index.html"), "utf8");
doc = {on: {}, capture: {}, activeElement: null, body: new El("body"), documentElement: new El("html"), createElement: (t) => new El(t), createElementNS: (_, t) => new El(t), createTextNode: (t) => t,
  getElementById: (id) => ids[id] ??= (() => { const e = new El((html.match(new RegExp(`<(\\w+)[^>]*\\bid="${id}"`)) || [])[1] || "div"); e.id = id; doc.body.append(e); return e; })(),
  addEventListener: (k, f, cap) => ((cap ? doc.capture : doc.on)[k] ||= []).push(f), querySelectorAll: (s) => doc.body.querySelectorAll(s), querySelector: (s) => doc.body.querySelector(s) || new El("i")};
doc.activeElement = doc.body; doc.getElementById("chat-log").className = "chat-log"; doc.getElementById("react-pop").className = "react-pop"; for (const id of ["react-pop", "chat-end", "emoji-tray"]) doc.getElementById(id).hidden = true;
const calls = [], ctx = {document: doc, location: {search: "", host: "x"}, URLSearchParams, WebSocket: function () {}, setTimeout: () => 0, setInterval: () => 0, clearTimeout() {}, fetch: async () => ({json: async () => ({})}), window: {innerWidth: 1200, innerHeight: 800, addEventListener() {}, matchMedia: () => ({matches: false, addEventListener() {}})}, addEventListener() {}, console, navigator: {}, confirm: (t) => { ctx.asked = t; return ctx.yes; }, yes: true};
vm.createContext(ctx); vm.runInContext(fs.readFileSync(path.join(__dirname, "../karly_app/ui/app.js"), "utf8") + "\n;globalThis.T={S,handle,popAt,plain,oldChat};", ctx);
let answer = {ok: true}; const toasts = []; ctx.call = async (m, a) => { calls.push([m, a]); return answer; }; ctx.toast = (t) => toasts.push(t); vm.runInContext("call = globalThis.call; toast = globalThis.toast", ctx);
{ const at = Date.now(); vm.runInContext("Date", ctx).now = () => at; }                 // 시계를 멈춰 둠: 느린 컴퓨터에서는 글 사이가 벌어져 앞 시험의 글이 올라오는 중으로 남음(움직임은 아래에서 시계를 돌려 가며 봄)
const {S, handle, popAt} = ctx.T, settle = () => new Promise((f) => setImmediate(f)), took = () => JSON.parse(JSON.stringify(calls.splice(0)));
const msg = (id, x = {}) => ({id, room: "7", user_id: "2", name: "하늘", text: `글 ${id}`, at: 1, mine: false, emoji_imgs: {}, ...x});
const room = (messages, x = {}) => ({id: "7", name: "서버", img: null, people: [], emojis: [{id: "11111", name: "wow", animated: false, img: "w.webp"}], messages, ...x});
const rooms = (messages, x = {}) => handle({kind: "rooms", data: {on: true, marks: true, muted_until: null, rooms: [room(messages)], ...x}});
S.snap = {queue: [], index: -1, player: {}, together: null, conn: {state: "online"}, me: {name: "나", user_id: "1"}, settings: {rooms_open: "7"}, chat: {messages: [], listeners: [], emojis: []}, guilds: [], features: [], update: {}, party: {supported: true}, app: {version: "x", news: []}, rooms: {rooms: []}};
S.panels = {side: true, aside: true}; const log = () => S.roomEls.get("7").log, end = () => log().nextSibling, row = (id) => log().children.find((e) => e.dataset.mid === String(id)), btns = (id) => row(id).querySelector(".acts")?.querySelectorAll("button").map((b) => b.dataset.k) || [], press = (id, k, x) => row(id).querySelectorAll("button").find((b) => b.dataset.k === k).fire("click", x);
const pop = doc.getElementById("react-pop"), marks = (id) => row(id).querySelectorAll(".mark").map((b) => b.textContent + (b.getAttribute("aria-pressed") === "true" ? "*" : ""));

(async () => {
  // ---- 버튼
  rooms([msg(1), msg(2, {mine: true, name: "나"}), msg(3, {deleted: true, text: ""}), msg(4, {old: true}), msg(5, {mine: true, deleted: true, text: ""})]);
  ok("남의 글은 이모지, 답장, 신고. 내 글은 신고 대신 지우기", btns(1).join() === "emo,reply,report" && btns(2).join() === "emo,reply,drop", [btns(1), btns(2)]);
  ok("지운 글과 오래된 글은 신고만, 내가 지운 글은 버튼이 없음", btns(3).join() === "report" && btns(4).join() === "report" && !btns(5).length && row(3).textContent.includes("지운 메시지예요") && row(5).querySelectorAll("button").length === 0);
  rooms([msg(1), msg(2, {mine: true})], {marks: false}); ok("칼리 쪽이 옛 버전이면 새 버튼이 안 보임", btns(1).join() === "report" && !btns(2).length);
  rooms([msg(1, {marks: [{e: "🔥", n: 1, me: false, name: ""}]}), msg(2, {mine: true})], {muted_until: Date.now() / 1000 + 60}); ok("채팅이 막혔으면 이모지와 답장이 없고, 내 글은 지울 수 있음", btns(1).join() === "report" && btns(2).join() === "drop" && row(1).querySelector(".mark").disabled);
  const evil = "<img src=x onerror=alert(1)>"; rooms([msg(1, {name: evil, text: evil, reply: {id: 9, name: evil, text: evil}, marks: [{e: evil, n: 1, me: false, name: ""}]})]);
  ok("남이 보낸 글자는 글자로만", row(1).textContent.split(evil).length === 6 && !row(1).querySelectorAll("img").length, row(1).textContent);

  // ---- 이모지
  rooms([msg(1, {marks: [{e: "🔥", n: 2, me: false, name: "", img: null}, {e: "<:wow:11111>", n: 1, me: true, name: ":wow:", img: "w.webp"}]}), msg(2)]); took(); const same = row(2);
  ok("몇 명인지와 내 것", marks(1).join() === "🔥2,1*" && row(1).querySelector("img").getAttribute("alt") === ":wow:"); press(1, "m🔥"); press(1, "m<:wow:11111>"); await settle();
  ok("누르면 더하고, 내 것은 뺌", JSON.stringify(took()) === JSON.stringify([["room_react", {room: "7", msg_id: 1, emoji: "🔥", on: true}], ["room_react", {room: "7", msg_id: 1, emoji: "<:wow:11111>", on: false}]]));
  handle({kind: "room_set", data: {room: "7", messages: [msg(1, {marks: [{e: "🔥", n: 3, me: true, name: ""}]})]}}); ok("바뀐 글만 새로 그림", marks(1).join() === "🔥3*" && row(2) === same);
  press(1, "emo"); const faces = pop.querySelectorAll("button"); ok("이모지 창: 자주 쓰는 여섯 개와 서버 이모지", !pop.hidden && faces.length === 7 && row(1).classList.contains("on") && pop.querySelector(".own").children.length === 1);
  faces[6].fire("click"); await settle(); ok("고르면 남기고 닫힘", pop.hidden && !row(1).classList.contains("on") && JSON.stringify(took()) === JSON.stringify([["room_react", {room: "7", msg_id: 1, emoji: "<:wow:11111>", on: true}]]));
  press(1, "emo"); press(1, "emo"); ok("다시 누르면 닫힘", pop.hidden); press(1, "emo"); press(2, "emo"); ok("다른 글을 누르면 그 글로 옮김", !pop.hidden && S.pop.id === 2); doc.body.fire("click"); ok("밖을 누르면 닫힘", pop.hidden); press(1, "emo"); pop.fire("click"); ok("창 안을 누르면 그대로", !pop.hidden); doc.body.fire("keydown", {key: "Escape"}); ok("Esc로 닫힘", pop.hidden);
  press(1, "emo"); handle({kind: "room_msg", data: msg(3)}); ok("새 글이 와도 창은 그대로", !pop.hidden); handle({kind: "room_set", data: {room: "7", messages: [msg(1, {deleted: true, text: ""})]}}); ok("고르는 사이 지워지면 닫힘", pop.hidden);
  const at = popAt({left: 0, right: 40, top: 10, bottom: 34}, 252, 120, 320, 300), low = popAt({left: 290, right: 318, top: 280, bottom: 296}, 252, 120, 320, 300); ok("창 밖으로 안 나감", at.left === 8 && at.top === 40 && low.left + 252 <= 312 && low.top === 154, [at, low]);

  // ---- 답장
  took(); const c = S.roomEls.get("7"); press(2, "reply"); ok("답장을 누르면 누구에게인지 보이고 바로 쓸 수 있음", !c.replying.hidden && c.replying.textContent.includes("하늘님에게 답장") && doc.activeElement === c.input);
  c.input.value = "답이에요"; answer = {ok: false, message: "안 됨"}; await c.root.querySelector("form").on.submit[0]({preventDefault() {}}); await settle(); ok("못 보내면 쓰던 글과 답장이 그대로", c.input.value === "답이에요" && c.reply === 2 && toasts.pop() === "안 됨"); answer = {ok: true}; took();
  await c.root.querySelector("form").on.submit[0]({preventDefault() {}}); await settle(); ok("보내면 답장 표시가 사라짐", JSON.stringify(took()) === JSON.stringify([["room_send", {room: "7", text: "답이에요", reply_to: 2}]]) && c.replying.hidden && c.reply === null);
  press(2, "reply"); handle({kind: "room_set", data: {room: "7", messages: [msg(2, {deleted: true, text: ""})]}}); ok("쓰는 사이 지워지면 그렇다고 보임", c.replying.textContent.includes("지운 메시지예요")); c.input.fire("keydown", {key: "Escape"}); ok("Esc로 답장 그만두기", c.replying.hidden);
  c.input.value = "그냥"; await c.root.querySelector("form").on.submit[0]({preventDefault() {}}); await settle(); ok("보통 글에는 답장이 안 붙음", !("reply_to" in took().at(-1)[1]));
  rooms([msg(1), ...Array.from({length: 30}, (_, i) => msg(100 + i)), msg(200, {reply: {id: 1, name: "하늘", text: "글 1"}}), msg(201, {reply: {gone: "old"}}), msg(202, {reply: {id: 5, gone: "deleted"}}), msg(203, {reply: {id: 77, name: "없음", text: "x"}}), msg(204, {reply: {id: 78, gone: "hidden"}})]);
  ok("없어진 글은 까닭을 말함", row(201).textContent.includes("오래된 메시지예요") && row(202).textContent.includes("지운 메시지예요") && row(204).textContent.includes("가린 메시지예요") && row(201).querySelector(".quote").tagName === "DIV"); press(200, "quote"); ok("답장 위를 누르면 그 글로 감", log().scrollTop === 0 && row(1).classList.contains("flash")); press(203, "quote"); ok("화면에 없는 글이면 말해 줌", toasts.pop().includes("화면에 없어요"));

  // ---- 지우기
  rooms([msg(1, {mine: true, text: "지울 <:wow:11111> 글"})]); took(); ctx.yes = false; press(1, "drop"); await settle(); ok("먼저 묻고, 아니라고 하면 그대로", ctx.asked.includes("지울 :wow: 글") && !took().length); ctx.yes = true; press(1, "drop"); await settle(); ok("지우기", JSON.stringify(took()) === JSON.stringify([["room_delete", {room: "7", msg_id: 1}]]));

  // ---- 최근 대화로
  S.roomEls.get("7").root.remove(); S.roomEls.delete("7"); const many = Array.from({length: 199}, (_, i) => msg(i + 1)); rooms(many.slice()); const L = log(), bottom = () => L.scrollHeight - L.view;
  ok("처음에는 맨 아래, 버튼은 안 보임", L.scrollTop === bottom() && end().hidden); handle({kind: "room_msg", data: msg(500)}); ok("맨 아래면 새 글을 따라감", L.scrollTop === bottom() && end().hidden);
  L.scrollTop = bottom() - 100; ok("조금 올린 것으로는 안 보임", end().hidden); handle({kind: "room_msg", data: msg(501)}); ok("새 글이 오면 끌어내리지 않고 몇 개인지", L.scrollTop < bottom() - 50 && !end().hidden && end().textContent.includes("새 글 1개"), end().textContent);
  { const f = S.roomEls.get("7").at; f.end(); const on = L.on.scroll; L.on.scroll = []; L.scrollTop = 3000; handle({kind: "room_msg", data: msg(502)}); L.on.scroll = on; ok("스크롤 소식보다 새 글이 먼저 와도 안 끌려감", L.scrollTop === 2960 && !end().hidden); f.end(); L.scrollTop = 4000; f.fresh = 1; }
  L.scrollTop = 4000; const spot = L.children.find((e) => e.offsetTop + e.offsetHeight > 50 + L.scrollTop), gap = spot.offsetTop - L.scrollTop, id = spot.dataset.mid; for (let i = 0; i < 20; i++) handle({kind: "room_msg", data: msg(600 + i)});
  ok("오래된 글이 위에서 빠져도 읽던 글이 그 자리에", row(id) === spot && spot.offsetTop - L.scrollTop === gap && L.children.length === 200 && end().textContent.includes("새 글 21개"), [gap, spot.offsetTop - L.scrollTop]);
  handle({kind: "room_set", data: {room: "7", messages: [msg(Number(id) - 5, {marks: [{e: "🔥", n: 1, me: false, name: ""}]})]}}); ok("위쪽 글에 이모지가 붙어 길어져도 그 자리에", spot.offsetTop - L.scrollTop === gap); handle({kind: "room_msg", data: msg(700, {mine: true, name: "나"})}); ok("내 다른 기기에서 보낸 글도 끌어내리지 않음", spot.offsetTop - L.scrollTop === gap && end().textContent.includes("21개"));
  end().fire("click"); ok("누르면 맨 아래로 가고 사라짐", L.scrollTop === bottom() && end().hidden); L.scrollTop = 1000; ok("많이 올리면 새 글이 없어도 보임", !end().hidden && end().textContent === "↓ 최근 대화로"); L.scrollTop = bottom(); ok("손으로 내려도 사라짐", end().hidden);
  L.scrollTop = 1000; S.roomEls.get("7").input.value = "내 글"; await S.roomEls.get("7").root.querySelector("form").on.submit[0]({preventDefault() {}}); await settle(); handle({kind: "room_msg", data: msg(701, {mine: true})}); ok("내가 보내면 맨 아래로", L.scrollTop === bottom() && end().hidden);

  // ---- 키보드
  L.focus(); L.fire("keydown", {key: "ArrowUp"}); ok("위 화살표로 맨 아래 글부터", doc.activeElement === row(701)); L.scrollTop = bottom(); doc.activeElement.fire("keydown", {key: "ArrowUp"}); doc.activeElement.fire("keydown", {key: "ArrowRight"}); ok("오른쪽 화살표로 그 글의 버튼", doc.activeElement.dataset.k === "emo" && doc.activeElement.closest(".msg") === row(700));
  handle({kind: "room_set", data: {room: "7", messages: [msg(700, {marks: [{e: "🎉", n: 1, me: false, name: ""}]})]}}); ok("그 글이 다시 그려져도 고른 버튼 그대로", doc.activeElement.dataset.k === "emo" && row(700).contains(doc.activeElement)); const sp = doc.activeElement.fire("keydown", {key: " "}); took(); ok("스페이스바가 재생으로 안 새고 버튼을 누름", !sp.no);
  press(700, "emo", {detail: 0}); ok("키보드로 열면 창 안으로", pop.contains(doc.activeElement)); doc.body.fire("keydown", {key: "Escape"}); ok("닫으면 그 글로 돌아옴", doc.activeElement === row(700)); doc.body.focus(); const g = doc.body.fire("keydown", {key: " "}); ok("다른 데서는 전처럼 재생", g.no && took().at(-1)[0] === "toggle");

  // ---- 새 글이 아래에서 올라오기: 막 온 글 하나만, 한 번만
  { L.scrollTop = bottom(); let now = Date.now() + 1e6; vm.runInContext("Date", ctx).now = () => now; const F = () => S.roomEls.get("7").at, up = () => L.children.filter((e) => e.classList.contains("came")).map((e) => e.dataset.mid).join(), say = (id, x, after = 1000) => { now += after; handle({kind: "room_msg", data: msg(id, x)}); }, done = (id, k = "animationend", name = "msg-came") => row(id).fire(k, {animationName: name});
    ok("전에 있던 글은 안 움직임", up() === ""); say(710); ok("새 글만 올라옴", up() === "710" && L.scrollTop === bottom(), up()); const n = row(710); handle({kind: "rooms", data: S.snap.rooms}); ok("다시 그려도 그대로", row(710) === n && up() === "710");
    done(710, "animationend", "msg-flash"); ok("다른 움직임이 끝난 것과 안 헷갈림", up() === "710"); done(710); ok("끝나면 표시를 뗌", up() === ""); handle({kind: "rooms", data: S.snap.rooms}); ok("다시 그려도 다시 안 움직임", up() === "");
    handle({kind: "room_set", data: {room: "7", messages: [msg(710, {marks: [{e: "🔥", n: 1, me: false, name: ""}]})]}}); ok("이모지가 붙어도 안 움직임", up() === ""); handle({kind: "room_set", data: {room: "7", messages: [msg(710, {deleted: true, text: ""})]}}); ok("지워져도 안 움직임", up() === "");
    say(711, {mine: true}); ok("내가 보낸 글도 올라옴", up() === "711"); say(712, {}, 60); ok("잇달아 오면 올라오던 글도 제자리에", up() === "" && L.scrollTop === bottom()); for (let i = 0; i < 30; i++) say(720 + i, {}, 100); ok("쏟아지는 동안은 안 움직임", up() === "" && L.scrollTop === bottom()); say(760); ok("잠잠해지면 다시", up() === "760"); done(760, "animationcancel"); ok("도중에 가려져도 표시를 뗌", up() === "");
    L.scrollTop = 1000; say(761); ok("위로 올려 읽는 중이면 안 움직이고 자리도 그대로", up() === "" && L.scrollTop < bottom() - 500 && end().textContent.includes("새 글 1개")); end().fire("click"); ok("최근 대화로를 눌러도 안 움직임", up() === "" && L.scrollTop === bottom());
    L.view = 0; say(762); L.view = 200; handle({kind: "rooms", data: S.snap.rooms}); ok("접어 둔 사이 온 글은 펼 때 안 움직임", row(762) && up() === ""); doc.hidden = true; say(763); doc.hidden = false; handle({kind: "rooms", data: S.snap.rooms}); ok("창이 안 보일 때 온 글도", up() === ""); F().end();
    const css = fs.readFileSync(path.join(__dirname, "../karly_app/ui/app.css"), "utf8"), part = css.slice(css.indexOf("/* ---- 움직임")).split("/* ---- 잠금")[0], moves = [...part.matchAll(/transition:([^;}]+)/g)].map((m) => m[1]);
    ok("움직임은 크기와 투명도만, 계속 도는 것은 없음", moves.length >= 3 && moves.every((t) => /^(scale|opacity) var\(--mo-over\)( ease-out)?$/.test(t)) && !/infinite|width:var|margin/.test(part) && /prefers-reduced-motion:reduce\)\{:root\{--mo:0!important\}/.test(css), moves); }

  // ---- 옛 채팅(칼리 쪽이 옛 버전)
  handle({kind: "rooms", data: {on: false, marks: false, rooms: []}}); const O = doc.getElementById("chat-log"), oe = doc.getElementById("chat-end"); handle({kind: "chat", data: {joined: true, messages: many.slice(), listeners: [], emojis: []}}); ok("옛 채팅에는 신고만", O.children.length === 199 && O.querySelectorAll(".acts")[0].children.length === 1);
  O.scrollTop = 1000; handle({kind: "chat_msg", data: msg(800)}); ok("옛 채팅도 최근 대화로", O.scrollTop === 1000 && !oe.hidden && oe.textContent.includes("새 글 1개")); oe.fire("click"); ok("누르면 맨 아래", O.scrollTop === O.scrollHeight - O.view && oe.hidden);
  console.log(`${n}/${n} 통과`);
})().catch((e) => { console.error(e); process.exit(1); });
