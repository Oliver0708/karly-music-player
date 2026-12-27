// 음악 공유 창: 하나만 보이고 버튼도 하나, 고른 것을 기억, 안 되는 까닭, 복사, 듣게 될 사람, Tab. 실행: node tests/test_share.js
const assert = require("assert"), html = require("./page.js")("index.html"), box = html.slice(html.indexOf('id="share-modal"'), html.indexOf('id="copied-modal"'));
const T = require("./dom.js")("S,handle,ACTIONS,renderShare,refreshShareState,shareWay,shareTab,sharingAt,roomWhy"), {S, sent, node, Node, ACTIONS} = T, txt = (id) => node(id).textContent;
let n = 0; const ok = (what, x, more) => { n++; assert(x, what + (more === undefined ? "" : ` (${JSON.stringify(more)})`)); };
const shown = () => ["link", "room", "pick"].filter((w, i) => !node(["share-link", "share-together", "share-party"][i]).hidden).join(), button = () => ["link-go", "share-go", "party-go"].filter((x) => !node(x).hidden).join();
const song = (x = {}) => ({id: "1", title: "봄비", artist: "하늘", duration_ms: 200000, page_url: "https://youtu.be/aaaaaaaaaaa", kind: "web", ...x}), P = (id, name, x = {}) => ({user_id: id, name, app: true, voice: true, ...x});
let check = {ok: true, channel_name: "밤 음악방", bitrate_k: 96}, link = {ok: true, text: "https://youtu.be/aaaaaaaaaaa", note: ""}, can = true;
T.reply((m) => m === "check_share" ? check : m === "share_link" ? link : {ok: true}); T.ctx.navigator.clipboard = {writeText: async () => { if (!can) throw 0; }}; T.ctx.document.execCommand = () => false; T.ctx.document.body.append = () => {}; Node.prototype.select = () => {};
const tick = async () => { for (let i = 0; i < 6; i++) await T.wait(); };
(async () => {
  // 화면의 이름표와 코드가 맞는지
  for (const id of ["share-title", "share-cover", "share-img", "share-track", "share-artist", "share-video", "share-ways", "share-link", "share-link-text", "share-link-note", "share-together", "share-guild", "share-guild-id", "share-state", "share-hear", "share-faces", "share-hear-num", "share-hear-who", "share-how", "share-kbps", "share-party", "share-party-text", "party-pick", "party-away", "party-state", "link-go", "link-go-text", "share-go", "party-go", ...["link", "room", "pick"].flatMap((w) => [`way-${w}`, `way-${w}-in`, `way-${w}-name`])]) ok(`화면에 ${id}가 하나`, html.split(`id="${id}"`).length === 2);
  ok("고르는 것은 같은 묶음의 라디오 셋", (box.match(/type="radio" name="share-way"/g) || []).length === 3 && box.includes('role="radiogroup"'));
  node("copy-again").firstElementChild = new Node("span");
  for (const m of ["share-modal", "copied-modal", "leave-modal", "ask-modal"]) node(m).hidden = true;
  S.snap = {queue: [song(), song({id: "2", title: "내 파일", page_url: "", kind: "file"})], index: 0, player: {}, settings: {guild_id: "7"}, features: ["guilds"], guilds: [{id: "7", name: "서버"}], me: {name: "나", user_id: "9"}, conn: {state: "online"}, party: {supported: true}, together: null, app: {version: "0"}, access: {}, presence: {}, update: {}, chat: {messages: [], listeners: [], emojis: []}, rooms: {on: true, rooms: [{id: "7", name: "서버", people: [P("2", "민들레"), P("3", "Momo", {app: false}), P("4", "집", {voice: false})], messages: [], emojis: []}]}};
  const open = async (way) => { S.snap.settings.share_way = way; node("share-guild").hidden = false; node("share-guild").value = "7"; ACTIONS.open_share(); node("share-guild").value = "7"; await tick(); await T.refreshShareState(); await tick(); };
  // 하나만
  await open(undefined); ok("처음에는 통화방에서", T.shareWay() === "room" && shown() === "room" && button() === "share-go" && node("way-room-in").checked, [shown(), button()]);
  ok("틀 수 있음", !node("share-go").disabled && txt("share-go") === "칼리로 재생" && txt("share-state").includes("밤 음악방") && txt("share-kbps") === "이 방은 96kbps");
  ok("듣게 될 사람은 통화방에 있는 사람만", !node("share-hear").hidden && txt("share-hear-num") === "2명이 같이 듣게 돼요" && txt("share-hear-who") === "민들레, Momo", [txt("share-hear-num"), txt("share-hear-who")]);
  await open("link"); ok("링크", shown() === "link" && button() === "link-go" && txt("share-link-text") === link.text && txt("link-go-text") === "링크 복사"); await open("pick"); ok("사람", shown() === "pick" && button() === "party-go" && node("party-go").disabled);
  ok("영상으로 보기는 유튜브 곡에만", !node("share-video").hidden); await open("이상한 값"); ok("모르는 값이면 통화방에서", shown() === "room");
  sent.length = 0; node("share-ways").fire("change", {target: {value: "pick"}}); ok("고르면 바로 바뀌고 기억", shown() === "pick" && sent.some(([m, a]) => m === "set_look" && a.changes.share_way === "pick"), sent);
  // 복사: 창은 그대로, 버튼이 대답. 막히면 글을 보여 주는 창
  await open("link"); await ACTIONS.copy_link(); ok("복사했어요", txt("link-go-text") === "복사했어요" && !node("share-modal").hidden && node("copied-modal").hidden); T.renderShare(); ok("그 사이 다시 그려도 그대로", txt("link-go-text") === "복사했어요");
  T.timers.filter(Boolean).filter(([, ms]) => ms === 1700).at(-1)[0](); ok("조금 뒤 제 이름으로", txt("link-go-text") === "링크 복사");
  can = false; await ACTIONS.copy_link(); ok("복사가 막히면 글을 보여 줌", node("share-modal").hidden && !node("copied-modal").hidden && txt("copied-text") === link.text); can = true; node("copied-modal").hidden = true;
  // 내 PC에만 있는 곡, 그 사이 곡이 바뀜
  await open("link"); link = {ok: true, text: "내 파일 - 하늘", note: "링크가 없어서 곡 이름만 복사해요."}; S.snap.index = 1; T.renderShare(); await tick(); ok("곡이 바뀌면 창도 바뀜", txt("share-track") === "내 파일" && txt("link-go-text") === "곡 이름 복사" && txt("way-link-name") === "곡 이름 복사" && txt("share-link-text") === link.text && txt("share-link-note") === link.note && node("share-video").hidden);
  S.snap.index = -1; T.renderShare(); ok("곡이 없어지면 닫힘", node("share-modal").hidden); S.snap.index = 0;
  // 안 되는 까닭과 버튼의 말
  const bad = async (why, x) => { await open("room"); ok(why, node("share-go").disabled && txt("share-state").includes(x) && node("share-hear").hidden && node("share-how").hidden, txt("share-state")); };
  check = {ok: false, message: "통화방에 먼저 들어가 주세요."}; await bad("통화방에 없음", "먼저 들어가"); check = {ok: false, message: "칼리가 없는 서버예요."}; await bad("칼리가 없음", "없는 서버");
  check = {ok: null, message: "누르면 바로 확인해요."}; await open("room"); ok("옛 접속구면 누를 수 있음", !node("share-go").disabled && node("share-hear").hidden);
  check = {ok: true, channel_name: "방", busy: true}; await open("room"); ok("누가 틀고 있으면 대기열에", txt("share-go") === "대기열에 넣기" && !node("share-go").disabled); check = {ok: true, busy: true, mine: true}; await open("room"); ok("칼리가 내 곡을 잇는 중이면 그대로", txt("share-go") === "칼리로 재생"); check = {ok: true};
  sent.length = 0; S.snap.conn = {state: "offline"}; await bad("끊김", "연결되면"); ok("끊겼으면 묻지도 않음", !sent.some(([m]) => m === "check_share")); S.snap.conn = {state: "online"}; S.snap.me = null; await bad("로그인 전", "로그인하면"); S.snap.me = {name: "나", user_id: "9"};
  S.snap.party = {supported: true, role: "host", members: []}; await bad("사람들과 듣는 중", "같이 듣는 중"); S.snap.party = {supported: true};
  for (const phase of ["starting", "queued", "live", "paused"]) { S.snap.together = {guild_id: "7", phase}; await open("room"); ok(`이미 재생 중(${phase})`, node("share-go").disabled && txt("share-go") === "재생하는 중" && txt("share-hear-num").includes("듣고 있어요"), txt("share-go")); }
  for (const t of [{guild_id: "7", phase: "error"}, {guild_id: "7", phase: "karly"}, {guild_id: "8", phase: "live"}]) { S.snap.together = t; await open("room"); ok(`다시 틀 수 있음(${JSON.stringify(t)})`, !node("share-go").disabled && txt("share-go") === "칼리로 재생"); } S.snap.together = null;
  S.snap.rooms.rooms[0].people = []; await open("room"); ok("혼자", txt("share-hear-num").includes("나 혼자") && node("share-faces").hidden); S.snap.rooms.on = false; await open("room"); ok("사람 목록이 없는 접속구면 안 보임", node("share-hear").hidden && !node("share-go").disabled); S.snap.rooms.on = true;
  // 영상을 보는 동안: 통화방은 없고, 기억한 것은 안 바뀜
  S.snap.video = {on: true, song: song()}; await open("room"); ok("영상: 사람 고르기로", shown() === "pick" && node("way-room").hidden && txt("share-title") === "같이 보기" && txt("way-pick-name") === "고른 사람과" && S.snap.settings.share_way === "room" && node("share-video").hidden); await open("link"); ok("영상: 링크도 됨", shown() === "link"); S.snap.video = null;
  // Tab은 창 안에서만
  const at = (tag, x = {}) => Object.assign(new Node(tag), {offsetParent: {}}, x), L = [at("input", {type: "radio", checked: false}), at("input", {type: "radio", checked: true}), at("button", {disabled: true}), at("button")]; node("share-modal").querySelectorAll = () => L; for (const x of L) T.body.kids.push(x), x.up = T.body;
  let stop = 0; const tab = (from, shiftKey) => { T.focus(from); stop = 0; T.shareTab({shiftKey, preventDefault() { stop = 1; }}); return T.focused(); };
  ok("끝에서 처음으로", tab(L[3], false) === L[1] && stop); ok("처음에서 끝으로", tab(L[1], true) === L[3] && stop); ok("가운데는 그대로 맡김", tab(L[1], false) === L[1] && !stop); ok("밖에 있으면 안으로", tab(T.body, false) === L[1]);
  console.log(`공유 창 시험 ${n}개 통과`);
})().catch((e) => { console.error(e); process.exit(1); });
