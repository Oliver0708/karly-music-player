// 디스코드에서 연결하기 창: 갈래마다 글과 단추, 다른 칼리일 때 기본은 그대로 두기, 닫으면 앱에 알림, 닫은 뒤에 늦게 온 것, 잠금 화면의 단추
const assert = require("assert");
const {S, handle, ctx, sent, node, wait, ACTIONS, connectLook, renderLock} = require("./dom.js")("S,handle,ACTIONS,connectLook,renderLock");
S.snap = {access: {open: false, state: "setup"}, settings: {gate_url: "", gate_before: {}}, app: {version: "0"}, player: {}, rooms: {on: false}, guilds: [], features: [], queue: [], index: -1, update: {}, chat: {messages: []}};
const all = ctx.document.querySelectorAll; ctx.document.querySelectorAll = (q) => q === ".modal" ? [node("connect-modal")] : all.call(ctx.document, q);
const calls = (m) => sent.filter(([x]) => x === m).map(([, a]) => a), modal = node("connect-modal"), btns = () => node("cn-row").children.map((b) => b.textContent), say = (step, kind = "", more = {}) => handle({kind: "connect", data: {step, kind, nums: [], text: "", ...more}});
(async () => {
  modal.hidden = true;
  for (const [st, on] of [["setup", 1], ["offline", 1], ["login", 0], ["denied", 0], ["checking", 0]]) { S.snap.access = {open: false, state: st}; renderLock(); assert.equal(node("lock-connect").hidden, !on, st); }
  S.snap.settings.gate_before = {url: "wss://x.example:1/karly", pin: ""}; for (const [st, on] of [["login", 1], ["offline", 1], ["denied", 1], ["setup", 0]]) { S.snap.access = {open: false, state: st}; renderLock(); assert.equal(node("lock-undo").hidden, !on, st); }
  say("wait"); assert(modal.hidden, "누르지 않았는데 뜨지 않음");
  ACTIONS.connect(); assert.equal(calls("connect_open").length, 1); say("wait"); assert(!modal.hidden && modal.classList.contains("waiting")); assert.deepEqual(btns(), ["그만두기", "직접 붙여넣기"]);
  say("pick", "", {nums: ["12", "47", "80"]}); assert(!node("cn-nums").hidden && !modal.classList.contains("waiting")); node("cn-nums").children[1].fire("click"); assert.deepEqual({...calls("connect_pick").at(-1)}, {num: "47"}); assert.deepEqual(btns(), ["여기 없어요"]); node("cn-row").children[0].fire("click"); assert.deepEqual({...calls("connect_pick").at(-1)}, {num: ""});
  say("check"); assert(node("cn-nums").hidden && !btns().length);
  say("ask", "moved"); assert.deepEqual(btns(), ["새 주소로 잇기", "그대로 두기"]); say("ask", "other"); assert.deepEqual(btns(), ["그대로 두기", "바꾸기"], "다른 곳이면 기본은 그대로 두기"); node("cn-row").children[1].fire("click"); assert.equal(calls("connect_go").length, 1);
  for (const [step, kind] of [["done", "same"], ["done", "new"], ["done", "moved"], ["done", "other"], ["bad", "late"], ["bad", "wrong"], ["bad", "reach"], ["bad", "port"], ["bad", "save"]]) { const l = connectLook({step, kind, text: "까닭"}); assert(l && l.title && l.btns.length && !/undefined|null/.test(l.title + l.text), `${step} ${kind}`); }
  assert(connectLook({step: "bad", kind: "reach", text: "까닭"}).text.includes("까닭")); assert.equal(connectLook({step: "off", kind: ""}), null);
  say("done", "same"); const n = calls("connect_close").length; node("cn-row").children[0].fire("click"); assert(modal.hidden && calls("connect_close").length === n + 1, "닫으면 앱에 알림"); say("pick", "", {nums: ["1"]}); assert(modal.hidden, "닫은 뒤에 온 것은 안 뜸"); ACTIONS.close_modal(); assert.equal(calls("connect_close").length, n + 1, "두 번 안 알림");
  ACTIONS.connect(); say("bad", "port"); node("cn-row").children[0].fire("click"); assert(modal.hidden && !node("lock-gate").hidden, "붙여넣기 칸이 나옴");
  await wait(); console.log("연결 창 시험 통과");
})().catch((e) => { console.error(e); process.exit(1); });
