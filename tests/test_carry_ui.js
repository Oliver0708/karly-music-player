// 넘긴 뒤 남은 대기열까지: 넘기는 단추의 글, 이 곡까지만, 닫기 창의 글, 칼리가 이어서 트는 중인 칸
const assert = require("assert");
const {S, handle, sent, node, wait, ACTIONS} = require("./dom.js")("S,handle,ACTIONS");
S.snap = {access: {open: true, state: "ok"}, settings: {}, app: {version: "0"}, player: {}, rooms: {on: false}, guilds: [], conn: {state: "online"}, me: {}, features: ["take_back", "carry_queue"], queue: [], index: -1, update: {}, chat: {messages: []}, party: null};
const go = (x) => handle({kind: "together", data: {guild_id: "1", guild_name: "모임", bitrate_k: 96, phase: "live", ...x}}), txt = (id) => node(id).textContent, calls = (m) => sent.filter(([x]) => x === m).map(([, a]) => JSON.stringify(a)), rest = (x) => handle({kind: "rest", data: x});
(async () => {
  go({carry: {songs: 12, skips: 2}}); assert.equal(txt("tb-handoff"), "칼리에게 13곡 넘기기"); assert(!node("tb-this").hidden && node("tb-handoff").title.includes("2곡은 건너뛰어요") && txt("tb-how").includes("남은 대기열까지"));
  ACTIONS.handoff(); ACTIONS.handoff_this(); assert.deepEqual(calls("handoff").map((x) => x ?? ""), [calls("handoff")[0] ?? "", '{"rest":false}']);
  handle({kind: "confirm_close"}); assert(txt("close-text").includes("이 곡과 남은 12곡을 이어서") && txt("close-text").includes("열 수 없는 2곡은 건너뛰어요") && !node("close-this").hidden); ACTIONS.close_this(); assert.equal(calls("close_app").at(-1), '{"mode":"this"}');
  for (const carry of [null, undefined, {songs: 0, skips: 3}]) { go({carry}); assert.equal(txt("tb-handoff"), "칼리에게 넘기기"); assert(node("tb-this").hidden); handle({kind: "confirm_close"}); assert(txt("close-text").endsWith("닫으면 칼리가 이 곡을 이어서 직접 틀어요.") && node("close-this").hidden); }
  go({phase: "karly", carry: {songs: 3, skips: 0}, can_resend: true}); assert(node("tb-handoff").hidden && node("tb-this").hidden); handle({kind: "together", data: {}});
  rest({guild_id: "1", guild_name: "모임", now: "둘", left: 5, files: 1}); assert(!node("rest-box").hidden && !node("share-pill").hidden); assert.equal(txt("rb-msg"), '지금 "둘" · 남은 5곡'); assert.equal(txt("sp-text"), "칼리가 이어서 트는 중");
  rest({guild_id: "1", guild_name: "모임", now: "끝", left: 0, files: 0}); assert.equal(txt("rb-msg"), '지금 "끝" · 마지막 곡이에요'); rest({guild_id: "1", guild_name: "모임", now: "", left: 2, files: 0}); assert.equal(txt("rb-msg"), "남은 2곡");
  for (const a of ["rest_take", "rest_end", "rest_keep"]) { await ACTIONS[a](); assert.equal(calls(a).length, 1, a); }
  go({carry: null}); rest({}); assert(node("rest-box").hidden && !node("share-box").hidden && txt("sp-text") === "내 PC에서 송출 중"); handle({kind: "together", data: {}}); assert(node("share-pill").hidden);
  await wait(); console.log("이어서 트는 칸 시험 통과");
})().catch((e) => { console.error(e); process.exit(1); });
