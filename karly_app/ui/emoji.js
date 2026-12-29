/* 이모지: 입력 칸 속 그림, 버튼, 고르는 창(채팅과 '이모지 남기기'가 같이 씀), 자주 쓴 것.
   입력 칸에서는 이모지 하나가 글자 하나(U+E000~E3FF). 빈 글꼴(karly-emo.ttf)이 그 글자에 자리를 만들고, 그 위에 그림만 얹음.
   그래서 글씨 쓰기, 한글 조합, 지우기, 고르기, 되돌리기는 모두 진짜 입력 칸이 함. 보낼 때 디스코드 모양(<:이름:번호>)으로 바뀜.
   app.js보다 먼저 읽히고, 그쪽의 것(el, S, imgSrc, roomList…)은 부를 때만 씀 */
const EMO = (() => {
const BASE = 0xE000, MAX = 1024, TK = /[\uE000-\uE3FF]/g, KEEP = 60, FULL = 500;
const byChar = new Map(), byKey = new Map(), solid = new Map();
const keyOf = (e) => e.u || `<${e.animated ? "a" : ""}:${e.name}:${e.id}>`;
function tok(e) { const k = keyOf(e); let c = byKey.get(k); if (!c) { if (byKey.size >= MAX) return `:${e.name}:`; c = String.fromCharCode(BASE + byKey.size); byKey.set(k, c); byChar.set(c, e); } return c; }
const swap = (v, f) => v.replace(TK, (c) => byChar.has(c) ? f(byChar.get(c)) : ""), wire = (v) => swap(v, keyOf), words = (v) => swap(v, (e) => `:${e.name}:`);      // 모르는 자리 글자는 버림
const back = (text, imgs) => String(text || "").replace(/\s*\n\s*/g, " ").replace(/<(a?):(\w{2,32}):(\d{5,25})>/g, (k, a, name, id) => { const img = imgs?.[id]; return byKey.get(k) || (img ? tok({id, name, animated: !!a, img}) : k); });      // 보낸 글을 다시 입력 칸의 모양으로(고치기)
// ---- 그림. 네 귀퉁이가 다 찬 네모 그림(sq)만 모서리를 둥글게. 한 번만 봄
function face(e, cls = "") {
  const i = el("img", {alt: "", draggable: "false", class: cls, src: imgSrc(e.still || e.img)}); i.emo = e; mark(i, e.id);
  i.addEventListener("error", () => { if (e.still && !i.once) { i.once = true; i.src = imgSrc(e.img); } else i.classList.add("late"); }); return i;      // 아직 못 받은 그림은 받은 다음에(fresh)
}
function mark(i, id) {
  const go = () => { let v = solid.get(id); if (v === undefined) { try { const c = document.createElement("canvas"); c.width = c.height = 8; const g = c.getContext("2d"); g.drawImage(i, 0, 0, 8, 8); const a = (x, y) => g.getImageData(x, y, 1, 1).data[3]; v = a(0, 0) > 250 && a(7, 0) > 250 && a(0, 7) > 250 && a(7, 7) > 250; } catch { v = false; } solid.set(id, v); } i.classList.toggle("sq", v); };
  if (i.complete && i.naturalWidth) go(); else i.addEventListener("load", go, {once: true});
}
function fresh() { for (const i of document.querySelectorAll("img.late")) if (i.emo) { i.classList.remove("late"); i.once = false; i.src = `${imgSrc(i.emo.still || i.emo.img)}&g=${S.imgGen || 0}`; } }
const ICON = {smile: {o: ["circle", {cx: 12, cy: 12, r: 8.7}], x: ["path", {d: "M8 13.9a4.5 4.5 0 0 0 8 0"}], k: ["path", {d: "M9.1 9.9h.01M14.9 9.9h.01"}]}, clock: {o: ["circle", {cx: 12, cy: 12, r: 8.7}], x: ["path", {d: "M12 7.4V12l3.1 2"}]}, find: {o: ["circle", {cx: 11, cy: 11, r: 6.2}], x: ["path", {d: "m15.7 15.7 4.3 4.3"}]}, run: {k: ["path", {d: "M1.5.8v8.4L9 5z"}]}};
function svg(n, box = 24) { const make = (t, at) => { const x = document.createElementNS("http://www.w3.org/2000/svg", t); for (const [k, v] of Object.entries(at)) x.setAttribute(k, v); return x; }, s = make("svg", {viewBox: `0 0 ${box} ${box}`, class: "ic", "aria-hidden": "true"}); for (const [k, [t, at]] of Object.entries(ICON[n])) { const g = make("g", {class: k}); g.append(make(t, at)); s.append(g); } return s; }
// ---- 움직임. 이름은 emo: 끄거나 오류가 나면 이것만 꺼지고, 결과는 같음
const lively = () => MO.on("emo"), move = (n, frames, o) => MO.play("emo", () => MO.run(n, frames, {easing: "ease-out", ...o}));
const POP = [.3, 1.14, .95, 1.02, 1].map(String), pop = (n, wait = 0, ms = 420) => move(n, {scale: POP}, {duration: ms, delay: wait});
function born(row) { if (row.querySelector?.(".only")) [...row.querySelectorAll(".only .emoji")].forEach((i, k) => pop(i, k * 70, 520)); }      // 막 온, 이모지만 있는 글
// ---- 자주 쓴 것: 이 컴퓨터의 설정에만. 쓸 때마다 나머지의 점수가 조금씩 줄어듦
const FACES = {"👍": "좋아요", "❤️": "하트", "😂": "웃겨요", "😮": "놀라요", "😢": "슬퍼요", "🎉": "축하해요", "😊": "미소", "😍": "사랑해요", "🥹": "감동", "😎": "멋져요", "🤔": "생각 중", "😴": "졸려요", "😭": "엉엉", "😡": "화나요", "🙏": "부탁해요", "👏": "박수", "💪": "힘내요", "👋": "안녕", "🔥": "불", "✨": "반짝", "🎵": "음악", "🎧": "헤드폰", "☕": "커피", "🍀": "행운"}, QUICKS = Object.keys(FACES).slice(0, 6);
let used = null, usedT = 0;
const readUsed = (text) => String(text || "").split(",").map((x) => x.split(" ")).filter(([k, n]) => k && Number(n) > 0 && (FACES[k] || /^<a?:\w{2,32}:\d{5,25}>$/.test(k))).map(([k, n]) => [k, Number(n)]);
const often = () => used ||= readUsed(S.snap?.settings?.emoji_used);
function use(e) {
  const k = keyOf(e), u = often(); for (const x of u) x[1] *= .97; const at = u.find((x) => x[0] === k); if (at) at[1]++; else u.push([k, 1]); u.sort((a, b) => b[1] - a[1]); u.length = Math.min(u.length, KEEP);
  clearTimeout(usedT); usedT = setTimeout(() => call("save_settings", {changes: {emoji_used: u.map(([x, n]) => `${x} ${n.toFixed(2)}`).join(",")}}), 1200);
}
// ---- 무엇이 있나: 자주 쓴 것, 이 서버, 다른 서버들, 기본. room이 없으면 예전 채팅(서버 하나)
const idOf = (k) => /:(\d+)>$/.exec(k)?.[1] || k;
function servers(room) {
  if (room === null) return [{id: "chat", name: "이 서버", emojis: S.snap?.chat?.emojis || []}];
  const all = roomList().filter((r) => r.id !== "party"), here = all.find((r) => r.id === room); return here ? [here, ...all.filter((r) => r !== here)] : all;
}
const drawable = (r) => (r.emojis || []).filter((e) => imgSrc(e.img)), every = (room) => servers(room).flatMap((r) => drawable(r).map((e) => ({...e, from: r.name})));
function groups(room, react) {
  const own = servers(room), g = [], plain = (list) => list.map((u) => ({u, name: FACES[u], from: "기본"})), all = new Map(every(room).map((e) => [e.id, e]));
  if (react) g.push({id: "q", name: "바로 남기기", items: plain(QUICKS)});
  const rec = often().map(([k]) => FACES[k] ? (!react || QUICKS.includes(k) ? plain([k])[0] : null) : all.get(idOf(k))).filter(Boolean).slice(0, 6); if (rec.length) g.push({id: "u", icon: "clock", name: "자주 쓴 것", items: rec});
  for (const r of own) { const items = drawable(r).map((e) => ({...e, from: r.name})); if (items.length) g.push({id: r.id, room: r, name: r.name, count: items.length, items}); }
  if (!react) g.push({id: "b", icon: "smile", name: "기본", items: plain(Object.keys(FACES))});
  return {g, none: own[0] && own[0].id === room && !(own[0].emojis || []).length};
}
// 다른 서버의 목록은 그 방을 열 때만 오므로, 창을 처음 열 때 나머지 방에도 한 번씩 물어봄. 보고 있는 방이나 안 읽은 수는 안 바뀜
function askOthers() { if (S.snap?.conn?.state !== "online") return; let n = 0; for (const r of roomList()) if (r.id !== "party" && !S.roomAsked.has(r.id)) { S.roomAsked.add(r.id); setTimeout(() => call("room_open", {room: r.id}), 300 * n++); } }
// 한글로 켜 놓고 쳐도 찾음: ㅎ므 → gam
const KEY = "ㄱr ㄲR ㄴs ㄷe ㄸE ㄹf ㅁa ㅂq ㅃQ ㅅt ㅆT ㅇd ㅈw ㅉW ㅊc ㅋz ㅌx ㅍv ㅎg ㅏk ㅐo ㅑi ㅒO ㅓj ㅔp ㅕu ㅖP ㅗh ㅘhk ㅙho ㅚhl ㅛy ㅜn ㅝnj ㅞnp ㅟnl ㅠb ㅡm ㅢml ㅣl ㄳrt ㄵsw ㄶsg ㄺfr ㄻfa ㄼfq ㄽft ㄾfx ㄿfv ㅀfg ㅄqt".split(" ").reduce((m, s) => (m[s[0]] = s.slice(1), m), {}), CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ", JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ", JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ";
const typed = (s) => [...s].map((c) => { const n = c.charCodeAt(0) - 0xAC00; if (n >= 0 && n < 11172) return KEY[CHO[n / 588 | 0]] + KEY[JUNG[(n % 588) / 28 | 0]] + (n % 28 ? KEY[JONG[n % 28]] : ""); return KEY[c] || c; }).join("").toLowerCase();
function search(g, q) {                                                          // 이름의 일부. 앞이 맞는 것 먼저
  const ways = [q, typed(q)], seen = new Set(), name = (e) => e.name.toLowerCase(), hit = g.filter((x) => x.id !== "u").flatMap((x) => x.items).filter((e) => ways.some((s) => name(e).includes(s)) && !seen.has(keyOf(e)) && seen.add(keyOf(e)));
  const rank = (e) => ways.some((s) => name(e).startsWith(s)) ? 0 : 1; return hit.sort((a, b) => rank(a) - rank(b));
}
// ---- 창
let W = null, cells = [], at = -1, turn = 0, win, list, find, tabs, foot, jk, nm, fr;
const later = [], COLS = 6, tall = (n) => 32 + Math.ceil(n / COLS) * 52;
function build() {
  list = el("div", {class: "ew-list", role: "listbox", id: "ew-list", "aria-label": "이모지"}); tabs = el("div", {class: "ew-tabs"}); jk = el("span"); nm = el("b"); fr = el("small");
  find = el("input", {type: "text", placeholder: "이모지 찾기", autocomplete: "off", spellcheck: "false", role: "combobox", "aria-controls": "ew-list", "aria-expanded": "true", "aria-label": "이모지 찾기"}); foot = el("div", {class: "ew-foot", "aria-hidden": "true"}, el("div", {class: "ew-jk"}, jk), el("div", {class: "ew-say"}, nm, fr));
  win = el("div", {class: "ew", id: "ew", role: "dialog", "aria-label": "이모지", hidden: ""}, el("div", {class: "ew-find"}, svg("find"), find), tabs, list, foot); document.body.append(win);
  const over = (e) => { const b = e.target.closest(".ew-grid button"); return b ? cells.findIndex((c) => c.b === b) : -1; };
  list.addEventListener("pointermove", (e) => { const n = over(e); if (n >= 0 && n !== at) pick(n, false); }); list.addEventListener("mousedown", (e) => e.preventDefault()); list.addEventListener("click", (e) => { const n = over(e); if (n >= 0) take(cells[n], true); }); list.addEventListener("scroll", spy, {passive: true});
  find.addEventListener("input", () => draw()); find.addEventListener("keydown", onKey);
  window.addEventListener("keydown", (e) => { if (W && e.key === "Escape" && !e.isComposing) { e.preventDefault(); e.stopPropagation(); close(true); } }, true);
  document.addEventListener("pointerdown", (e) => { if (W && !win.contains(e.target) && !W.inside?.(e.target)) close(); }, true);
}
function onKey(e) {
  if (e.isComposing) return; const side = {ArrowRight: 1, ArrowLeft: -1}[e.key], up = {ArrowDown: 1, ArrowUp: -1}[e.key];
  if (side && (!find.value || at > 0 || find.selectionStart === find.value.length)) { e.preventDefault(); pick(at + side, true); }
  else if (up) { e.preventDefault(); const n = below(up); if (n >= 0) pick(n, true); }
  else if (e.key === "Enter") { e.preventDefault(); take(cells[at], e.shiftKey); }
  else if (e.key === "Tab") { e.preventDefault(); close(true); }
}
function below(v) {                                                              // 바로 위나 아래 줄에서 가로로 가장 가까운 칸
  const c = cells[at]?.b.getBoundingClientRect(); let best = -1, m = 1e9; if (!c) return -1;
  for (let i = at + v; i >= 0 && i < cells.length; i += v) { const r = cells[i].b.getBoundingClientRect(), dy = (r.top - c.top) * v; if (dy < 4) continue; const d = dy * 9 + Math.abs(r.left - c.left); if (d < m) { m = d; best = i; } if (dy > 200) break; } return best;
}
function cell(e) {
  const b = el("button", {type: "button", tabindex: "-1", role: "option", "aria-label": e.name, id: `ew${cells.length}`});
  if (e.u) b.append(el("span", {class: "u", text: e.u})); else { b.append(face(e)); if (e.animated) b.append(el("i", {class: "gif"}, svg("run", 10))); }
  if (W.mine?.has(e.u || e.id)) b.setAttribute("aria-pressed", "true"); cells.push({e, b}); return b;
}
function draw(stay) {                                                            // stay: 새 목록이 와서 다시 그릴 때, 보던 자리 그대로
  const q = find.value.trim().toLowerCase().replace(/^:|:$/g, ""), {g, none} = groups(W.room, !!W.react), me = ++turn, top = list.scrollTop, was = stay && cells[at] ? keyOf(cells[at].e) : null; cells = []; at = -1; later.length = 0; list.replaceChildren(); tabs.replaceChildren();
  if (q) {
    const hit = search(g, q);
    list.append(hit.length ? el("section", {class: "ew-g"}, el("h4", {}, el("span", {text: "찾은 이모지"}), el("small", {text: String(hit.length)})), el("div", {class: "ew-grid"}, ...hit.map(cell))) : el("div", {class: "ew-none"}, el("b", {text: "그런 이모지는 없어요"}), "이름의 일부만 적어도 찾아요."));
  } else {
    if (none) list.append(el("p", {class: "ew-hint", text: "이 서버에는 아직 이모지가 없어요."}));
    for (const x of g) {
      const box = el("div", {class: "ew-grid"}), s = el("section", {class: "ew-g", "data-g": x.id}, el("h4", {}, el("span", {text: x.name}), x.count ? el("small", {text: String(x.count)}) : null), box); s.style.minHeight = `${tall(x.items.length)}px`; list.append(s); later.push(...x.items.map((e) => [box, e]));
      if (x.id !== "q") tabs.append(el("button", {type: "button", tabindex: "-1", title: x.name, "aria-label": `${x.name}로 가기`, "data-g": x.id, onclick: () => { const t = [...list.children].find((n) => n.dataset.g === x.id); list.scrollTo({top: t.offsetTop - list.offsetTop, behavior: lively() ? "smooth" : "auto"}); find.focus(); }}, x.icon ? svg(x.icon) : avatar({img: x.room.img, name: x.name})));
    }
  }
  const more = () => { if (me !== turn || !W) return; for (const [b, e] of later.splice(0, 60)) b.append(cell(e)); if (later.length) setTimeout(more, 16); }; more();      // 처음 보이는 예순 개만 바로, 나머지는 화면을 그린 뒤에
  tabs.hidden = !!q || tabs.children.length < 2; if (stay) list.scrollTop = top; pick(Math.max(0, was ? cells.findIndex((c) => keyOf(c.e) === was) : 0)); spy();
}
function spy() { const y = list.scrollTop + list.offsetTop + 40, s = [...list.children].filter((n) => n.dataset.g && n.offsetTop <= y).pop()?.dataset.g; for (const b of tabs.children) b.classList.toggle("on", b.dataset.g === (s === "q" ? tabs.firstChild.dataset.g : s)); }
function pick(n, see) {                                                          // see: 화살표로 옮김(true, 보이게 굴림), 마우스(false). 없으면 처음
  const was = cells[at]; was?.b.classList.remove("at"); at = Math.max(0, Math.min(cells.length - 1, n)); const c = cells[at]; foot.hidden = !c; if (!c) { at = -1; return find.removeAttribute("aria-activedescendant"); }
  c.b.classList.add("at"); find.setAttribute("aria-activedescendant", c.b.id); if (see) c.b.scrollIntoView({block: "nearest"}); if (was === c) return;
  if (was?.moving) { was.b.querySelector("img").src = imgSrc(was.e.still || was.e.img); was.moving = false; }
  const e = c.e, go = e.animated && lively(); if (go && see !== undefined) { c.b.querySelector("img").src = imgSrc(e.img); c.moving = true; }      // 움직이는 것은 고른 것만 움직임
  const big = e.u ? document.createTextNode(e.u) : face(e); if (go) big.src = imgSrc(e.img); jk.replaceChildren(big); nm.textContent = e.name; fr.textContent = e.from || "";
  if (see === undefined) return; move(jk.parentNode, {translate: ["-22px 0", "0 0"], rotate: ["-120deg", "0deg"]}, {duration: 380, easing: "cubic-bezier(.2,1.2,.4,1)", pseudo: "::before"}); move(jk, {scale: [".86", "1.05", "1"]}, {duration: 240});
}
// 자리: 입력 칸이나 글 묶음의 위에. 글 묶음은 위가 좁으면 아래에. 오른쪽 끝을 맞추고, 창 밖으로는 안 나감. H: 창 높이
function spot(row, x, react, W0, H) {
  const width = Math.min(344, W0 - 16), top = row.top - 8, down = H - row.bottom - 8, up = !react || top >= 240 || top >= down;
  return {width, up, height: Math.max(150, Math.min(468, (up ? top : down) - 8)), left: Math.max(8, Math.min(x - width, W0 - width - 8))};
}
function place({row, x, react}) {
  const p = spot(row, x, !!react, window.innerWidth, window.innerHeight); win.classList.toggle("low", p.height < 300);
  Object.assign(win.style, {maxHeight: `${p.height}px`, width: `${p.width}px`, left: `${p.left}px`, top: p.up ? "" : `${row.bottom + 8}px`, bottom: p.up ? `${window.innerHeight - row.top + 8}px` : "", transformOrigin: `${Math.round(x - 16 - p.left)}px ${p.up ? "100%" : "0%"}`});
}
function open(o) {
  if (!win) build(); if (W) close(); W = o; find.value = ""; o.btn?.setAttribute("aria-expanded", "true"); MO.guard("emo", () => MO.still(win)); win.hidden = false; askOthers(); draw(); place(o); list.scrollTop = 0; spy(); find.focus({preventScroll: true}); if (!lively()) return;
  move(win, {opacity: [0, 1, 1], scale: [".9", "1.012", "1"], translate: ["0 14px", "0 -2px", "0 0"], offset: [0, .6, 1]}, {duration: 300, easing: "cubic-bezier(.2,.8,.3,1)"});
  const end = win.getBoundingClientRect().bottom, x = o.x - 16, y = o.row.top; for (const c of cells.slice(0, 48)) { const q = c.b.getBoundingClientRect(); if (q.top > end) break; pop(c.b.firstChild, 40 + Math.hypot(q.left + 20 - x, q.top + 20 - y) * .42, 360); }      // 버튼에서 가까운 것부터 톡톡
}
function close(back) {
  if (!W) return; const o = W; W = null; turn++; o.btn?.setAttribute("aria-expanded", "false"); o.shut?.(); if (back) o.back?.();
  const hide = () => { if (!W) win.hidden = true; }; if (!move(win, {opacity: [1, 0], scale: ["1", ".95"], translate: ["0 0", "0 8px"]}, {duration: 120, easing: "ease-in", done: hide})) hide();
}
function take(c, keep) {
  if (!c || !W) return; const o = W; if (o.react) { use(c.e); close(true); return o.react(c.e); }
  const from = c.b.firstChild.getBoundingClientRect(); if (!o.put(c.e)) return; use(c.e); if (!keep) close(); if (!c.e.u) MO.play("emo", () => hop(c.e, from, o.box));
}
function hop(e, f, box) {                                                        // 고른 그림이 입력 칸의 제자리로 뛰어 들어감
  const t = [...box.querySelectorAll(".ce-pics img")].find((i) => i.fresh); if (!t) return; t.fresh = false; const r = t.getBoundingClientRect(), i = face(e); i.style.cssText = `position:fixed;z-index:17;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;object-fit:contain;pointer-events:none`; document.body.append(i); t.style.opacity = "0";
  const dx = f.left + f.width / 2 - r.left - r.width / 2, dy = f.top + f.height / 2 - r.top - r.height / 2, k = f.width / r.width, steps = [];
  for (let n = 0; n <= 16; n++) { const p = n / 16, q = 1 - (1 - p) ** 2, s = Math.sin(Math.PI * p); steps.push(`translate(${dx * (1 - q)}px,${dy * (1 - p * p) - 26 * s}px) scale(${k + (1 - k) * p}) rotate(${-14 * s}deg)`); }
  MO.run(i, {transform: steps}, {duration: 320, done: () => { i.remove(); for (const x of box.querySelectorAll(".ce-pics img")) if (x.style.opacity === "0") { x.style.opacity = ""; MO.run(x, {scale: ["1.25 .8", ".92 1.1", "1"]}, {duration: 220, easing: "ease-out"}); } }});
}
// ---- 입력 칸. room(): 그 칸의 서버 번호(예전 채팅은 null)
function field(input, room) {
  const span = el("span"), pics = el("div", {class: "ce-pics", "aria-hidden": "true"}, span), box = el("div", {class: "ce"}), b = el("button", {type: "button", class: "eb", title: "이모지", "aria-label": "이모지", "aria-haspopup": "dialog", "aria-expanded": "false"}, svg("smile")); let old = "", shown = null, n = 0, t = 0;
  input.before?.(box); box.append(input, pics, b);
  const pen = document.createElement("canvas").getContext?.("2d"), wide = (s) => { if (!pen) return 0; pen.font = getComputedStyle(input).font; return pen.measureText(s).width; }, roll = () => { span.style.transform = `translateX(${-input.scrollLeft}px)`; }, soon = () => requestAnimationFrame(roll);
  function paint() {
    const v = input.value; if (v !== old) { old = v; const keep = [...span.children], out = []; for (let i = 0; i < v.length; i++) { const e = byChar.get(v[i]); if (!e) continue; const k = keep.findIndex((x) => x.ch === v[i]), p = k >= 0 ? keep.splice(k, 1)[0] : face(e); if (k < 0) { p.ch = v[i]; p.fresh = true; } p.style.left = `${wide(v.slice(0, i)) + 1}px`; out.push(p); } span.replaceChildren(...out); }
    roll(); soon();
  }
  function show() { const c = getComputedStyle(input), w = input.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight), x = wide(input.value.slice(0, input.selectionEnd)); if (x > input.scrollLeft + w - 2) input.scrollLeft = x - w + 4; else if (x < input.scrollLeft) input.scrollLeft = Math.max(0, x - 12); roll(); }      // 넣은 자리가 늘 보이게
  function put(text, a, z) { input.focus({preventScroll: true}); if (a !== undefined) input.setSelectionRange(a, z); if (!document.execCommand?.("insertText", false, text)) input.setRangeText(text, input.selectionStart, input.selectionEnd, "end"); paint(); show(); }      // execCommand: 되돌리기(Ctrl+Z)가 이어짐
  function tidy() { for (let i = 0; i < 40; i++) { const m = /:(\w{2,32}):/.exec(input.value), e = m && every(room()).find((x) => x.name === m[1]); if (!e) break; const z = input.selectionEnd, L = m[0].length, to = z >= m.index + L ? z - L + 1 : z; put(tok(e), m.index, m.index + L); input.setSelectionRange(to, to); } }      // :이름:을 다 치거나 붙여 넣으면 그림으로
  input.addEventListener("input", (e) => { if (!e.isComposing && input.value.includes(":")) tidy(); paint(); }); input.addEventListener("compositionend", () => setTimeout(() => { tidy(); paint(); })); for (const k of ["scroll", "keydown", "keyup", "pointermove", "select", "blur"]) input.addEventListener(k, soon);
  const copy = (e) => { const s = input.value.slice(input.selectionStart, input.selectionEnd); if (!s.match(TK)) return; e.preventDefault(); e.clipboardData.setData("text/plain", words(s)); if (e.type === "cut") put(""); }; input.addEventListener("copy", copy); input.addEventListener("cut", copy);
  // 버튼: 올릴 때마다 다음 이모지. 올려 두면 0.85초마다 바뀌고 여덟 번이면 멈춤
  const next = () => { const all = every(room()), ids = new Map(all.map((e) => [e.id, e])), L = [...new Set([...often().map(([k]) => ids.get(idOf(k))).filter(Boolean), ...all])].slice(0, 24); if (!L.length) return false; const i = face(L[n++ % L.length], shown ? "pic on" : "pic"); if (shown) shown.replaceWith(i); else { b.append(i); i.getBoundingClientRect(); i.classList.add("on"); } shown = i; return true; };
  b.addEventListener("pointerenter", () => { if (!next() || !lively()) return; let k = 0; clearInterval(t); t = setInterval(() => { if (++k > 7 || W || !b.isConnected) return clearInterval(t); next(); move(shown, {scale: [".6", "1.4", "1.22"], rotate: ["14deg", "-10deg", "-7deg"]}, {duration: 260}); }, 850); });
  b.addEventListener("pointerleave", () => clearInterval(t)); b.addEventListener("focus", next);
  b.addEventListener("click", () => {
    clearInterval(t); if (W?.btn === b) return close(true); const sel = [input.selectionStart, input.selectionEnd], r = box.getBoundingClientRect();
    open({btn: b, box, room: room(), row: r, x: r.right, inside: (n) => box.contains(n), back: () => input.focus(), put: (e) => {
      if (input.disabled) return false; const add = e.u || tok(e); if (wire(input.value).length + keyOf(e).length > FULL) { toast(`${FULL}자까지 보낼 수 있어요.`); return false; }
      if (document.activeElement === input) put(add); else put(add, ...sel); sel[0] = sel[1] = input.selectionEnd; return true; }});
  });
  const c = {paint, box, able: (on) => { b.disabled = !on; if (!on && W?.btn === b) close(); }}; return c;
}
// 새 목록이 왔을 때(다른 서버의 이모지, 새로 받은 그림): 열려 있으면 보던 자리 그대로 다시
let freshT = 0; function changed() { if (!W || find.value) return; clearTimeout(freshT); freshT = setTimeout(() => { if (W && !find.value) draw(true); }, 200); }
// 채팅에서: 이모지만 보낸 글은 몇 개인지. 글이 있으면 0
function only(text) {
  const own = (text.match(/<a?:\w{2,32}:\d{5,25}>/g) || []).length, rest = text.replace(/<a?:\w{2,32}:\d{5,25}>/g, "").replace(/\s/g, ""); if (!rest) return own;
  const all = typeof Intl !== "undefined" && Intl.Segmenter ? [...new Intl.Segmenter("ko", {granularity: "grapheme"}).segment(rest)].map((x) => x.segment) : [...rest]; return all.every((x) => /\p{Extended_Pictographic}|\p{Regional_Indicator}/u.test(x)) ? own + all.length : 0;
}
return {wire, words, back, tok, field, open, close, use, keyOf, idOf, mark, pop, born, groups, search, typed, spot, only, fresh, changed, readUsed, ICON, QUICKS, FACES, get W() { return W; }, get win() { return win; }, get find() { return find; }, cells: () => cells, at: () => at, forget() { used = null; }};
})();
