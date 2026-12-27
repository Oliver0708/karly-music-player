// 채팅의 종: 끄고 켜기, 설정과 서로 맞음, 이 서버만 끄기, 보고 있는 방을 앱에 알리기(창이 뒤로 가거나, 오른쪽 창을 접거나, 다른 서버를 고를 때)
const assert = require("assert"), focus = {on: true}, listen = {};
const {S, handle, ctx, sent, node, wait, setRoom, tellLooking, openBell, applyPanels} = require("./dom.js")("S,handle,setRoom,tellLooking,openBell,applyPanels,ACTIONS", {getComputedStyle: () => ({getPropertyValue: () => "1"}), window: {innerWidth: 1300, innerHeight: 800, addEventListener: (k, f) => { (listen[k] ||= []).push(f); }}});
const doc = ctx.document; doc.hasFocus = () => focus.on; doc.createElementNS = (_, t) => doc.createElement(t);
const room = (id) => ({id, name: `서버 ${id}`, img: null, people: [], emojis: [], messages: []}), looks = () => sent.filter(([m]) => m === "looking").map(([, a]) => a.room), last = () => looks().at(-1);
S.snap = {library: {karly: {}, pc: {favorites: [], playlists: []}, recent: [], mine: {top: [], genres: []}}, queue: [], index: -1, player: {}, guilds: [], settings: {chat_sound: "mine", chat_sound_off: "", chat_sound_vol: .4, aside_open: true, side_open: true}, party: {}, together: null, conn: {state: "online"}, access: {state: "ok", open: true}, app: {version: "1"}, update: {state: "newest"}, chat: {messages: [], members: []}, rooms: {on: true, marks: true, rooms: [room("7"), room("8")]}};
S.view = "now"; const bell = (id) => S.roomEls.get(id).bell, save = (changes) => handle({kind: "settings", data: {...S.snap.settings, ...changes}});
(async () => {
  applyPanels(); handle({kind: "rooms", data: S.snap.rooms}); await wait(); assert.equal(last(), "7", "펼쳐진 방을 알림"); const n = looks().length; handle({kind: "rooms", data: S.snap.rooms}); applyPanels(); assert.equal(looks().length, n, "안 바뀌었으면 또 안 알림");
  assert.equal(bell("7").getAttribute("aria-label"), "채팅 알림 소리: 나에게 온 것만"); assert(!bell("7").classList.contains("off"));
  setRoom("8"); assert.equal(last(), "8"); focus.on = false; for (const f of listen.blur) f({}); assert.equal(last(), "", "창이 뒤로 가면"); focus.on = true; for (const f of listen.focus) f({}); assert.equal(last(), "8"); const k = looks().length; for (const f of listen.focus) f({}); assert.equal(looks().length, k + 1, "다시 앞으로 오면 같아도 알림");
  S.snap.settings.aside_open = false; applyPanels(); assert.equal(last(), "", "오른쪽 창을 접으면"); S.snap.settings.aside_open = true; applyPanels(); assert.equal(last(), "8");
  bell("8").fire("click"); assert(!node("bell-panel").hidden && node("bell-here").checked === true && node("bell-name").textContent === "이 서버의 소리"); node("bell-here").checked = false; node("bell-here").fire("change"); await wait(); assert.deepEqual(sent.at(-1), ["save_settings", {changes: {chat_sound_off: "8"}}]);
  save({chat_sound_off: "8"}); assert(bell("8").classList.contains("off") && !bell("7").classList.contains("off") && node("bell-here").checked === false, "그 서버만 빗금"); node("bell-here").checked = true; node("bell-here").fire("change"); await wait(); assert.deepEqual(sent.at(-1)[1].changes, {chat_sound_off: ""});
  save({chat_sound: "off", chat_sound_off: ""}); assert(bell("7").classList.contains("off") && bell("8").classList.contains("off") && node("bell-here").disabled, "끄면 모두 빗금"); bell("8").fire("click"); assert(node("bell-panel").hidden, "다시 누르면 닫힘");
  openBell("8"); setRoom("7"); assert(node("bell-panel").hidden, "다른 서버로 가면 닫힘"); assert.equal(node("chime-old").hidden, true); S.snap.rooms.marks = false; save({}); assert.equal(node("chime-old").hidden, false, "옛 접속구면 한 줄");
  console.log("알림 종 시험 통과");
})().catch((e) => { console.error(e); process.exit(1); });
