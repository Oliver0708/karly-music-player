// 대기열 화면: 남은 시간, 여러 곡 고르기, 목록으로 저장
const assert = require("assert"), dom = require("./dom.js"), D = dom("S,handle,setView,leftText,selAct,selStart,paintSel,keepQueue"), {S, sent, node, wait, reply} = D;
const T = (i, more = {}) => ({id: `q${i}`, title: `곡 ${i}`, artist: "", duration_ms: 60000 * i, kind: "web", page_url: `https://youtu.be/v${String(i).padStart(10, "0")}`, ...more});
const queue = [1, 2, 3, 4, 5, 6].map((i) => T(i)), Q = (o = {}) => ({queue, index: 1, next: [2, 3, 4, 5], order: "a", repeat: "off", shuffle: false, ...o});
S.snap = {settings: {}, player: {playing: true, paused: true, position_ms: 60000, speed: 1}, access: {open: true}, conn: {state: "online"}, video: {}, library: {state: "login", karly: {favorites: [], playlists: [], history: [], picks: {items: []}, genres: []}, pc: {favorites: [], playlists: []}, recent: [], mine: {top: [], genres: []}}, party: {members: []}, chat: {messages: []}, rooms: [], together: null, version: "0", ...Q()};
const left = (o = {}) => D.leftText({...S.snap, ...o}); let n = 0; const ok = (name, c, d) => { assert(c, `${name} ${JSON.stringify(d)}`); n++; };
ok("지금 곡의 남은 1분 + 18분", left() === "남은 시간 19분", left()); ok("배속이면 짧음", left({player: {...S.snap.player, speed: 2}}) === "남은 시간 9분", left({player: {...S.snap.player, speed: 2}}));
ok("전체 반복은 한 바퀴", left({repeat: "all", next: [2, 3, 4, 5, 0, 1, 2]}) === "한 바퀴 21분", left({repeat: "all", next: [2, 3, 4, 5, 0, 1, 2]})); ok("한 곡 반복은 끝이 없음", left({repeat: "one"}) === ""); ok("다음 곡이 없으면 안 보임", left({next: []}) === ""); ok("길이를 모르는 곡", left({queue: queue.map((t, i) => (i === 3 ? {...t, duration_ms: 0} : t))}) === "남은 시간 15분 넘게");
const list = node("queue-list"), bar = node("q-sel-bar"); for (const k of ["all", "next", "pl", "remove"]) { const b = new D.Node("button"); b.setAttribute("data-sel", k); bar.append(b); }
D.setView("queue"); D.handle({kind: "queue", data: Q()}); const rows = () => list.querySelectorAll("li").filter((l) => l.dataset.sel), got = () => rows().filter((l) => l.classList.contains("sel")).map((l) => l.dataset.sel);
ok("줄마다 곡의 번호", rows().map((l) => l.dataset.sel).join() === "q3,q4,q5,q6", rows().map((l) => l.dataset.sel)); ok("고르기 전에는 막대 없음", bar.hidden);
(async () => {
  D.selStart(); D.paintSel(); list.fire("click", {target: rows()[0]}); list.fire("click", {target: rows()[2]}); ok("눌러서 고름", got().join() === "q3,q5" && !sent.some((s) => s[0] === "play_index"), got());
  D.handle({kind: "queue", data: Q({index: 2, next: [3, 4, 5], order: "b"})}); ok("곡이 넘어가도 고른 것은 그대로, 지금 곡이 된 것만 빠짐", got().join() === "q5", got()); list.fire("click", {target: rows()[2], shiftKey: true}); reply((m) => ({ok: true, n: 2, message: ""}));
  await D.selAct("next"); ok("보이는 차례로 부탁", JSON.stringify(sent.at(-1)) === '["queue_many",{"op":"next","ids":["q5","q6"]}]' && bar.hidden && S.sel === null, sent.at(-1));
  list.fire("click", {target: rows()[0], ctrlKey: true}); ok("Ctrl로 시작", got().join() === "q4"); await D.selAct("remove"); ok("빼기", sent.at(-1)[1].op === "remove"); const undo = node("toasts").kids.at(-1).kids.at(-1); undo.fire("click"); await wait(); ok("되돌리기", undo.textContent === "되돌리기" && sent.some((s) => s[1].op === "undo"));
  D.keepQueue(); ok("목록으로 저장: 지금 곡부터 다음 곡들", S.plMany.map((s) => s.title).join() === "곡 3,곡 4,곡 5,곡 6" && !node("pl-modal").hidden && /대기열$/.test(node("pl-new").value), S.plMany); console.log(`대기열 시험 ${n}개 통과`);
})().catch((e) => { console.error(e); process.exit(1); });
