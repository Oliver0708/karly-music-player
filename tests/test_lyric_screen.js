// 가사 화면: 줄은 곡마다 한 번만, 표시와 자리만 옮김, 눌러서 옮기기, 손으로 내리면 따라가기를 쉼, 없을 때의 네 가지
const assert = require("assert"), {S, handle, setView, LY, ACTIONS, sent, timers, node, wait, Node} = require("./dom.js")("S,handle,setView,LY,ACTIONS", {getComputedStyle: () => ({getPropertyValue: () => "1"})});
const box = node("ly-box"), ol = node("ly-lines"), seek = node("seek"), slid = []; let top = 0, sets = 0;
Object.defineProperty(box, "scrollTop", {get: () => top, set: (v) => { top = Math.round(v); sets++; }}); box.clientHeight = 400; Object.defineProperty(Node.prototype, "offsetTop", {get() { return 100 + ol.kids.indexOf(this) * 50; }}); Node.prototype.offsetHeight = 40;
ol.animate = (k, o) => { const a = {k, o, cancel() { a.off = true; }}; slid.push(a); return a; }; for (const id of ["main", "view-now"]) node(id).clientWidth = 0;
const song = {id: "a", title: "곡", artist: "가수", kind: "web", page_url: "https://youtu.be/v0000000001", duration_ms: 60_000, skips: [[20_000, 25_000]], badges: []}, L = [...Array(12)].map((_, i) => [1000 + i * 4000, `줄 ${i}`]);
S.snap = {queue: [song, {...song, id: "b"}], index: 0, player: {playing: false, position_ms: 0, speed: 1}, settings: {lyrics: true}, party: {}, together: null, guilds: [], conn: {state: "online"}, lyrics: {track_id: "a", state: "ok", lines: L, offset_ms: 0, plain: [], instrumental: false}};
const at = (ms, x = {}) => handle({kind: "player", data: {...S.snap.player, position_ms: ms, playing: false, paused: true, ...x}}), lyr = (x) => handle({kind: "lyrics", data: {track_id: "a", state: "none", lines: [], offset_ms: 0, plain: [], instrumental: false, ...x}});
const now = () => ol.kids.filter((k) => k.classList.contains("now")).map((k) => k.textContent), line = (i) => ol.kids[i].kids[0], note = () => [node("ly-note").hidden ? "" : node("ly-note").textContent, node("ly-again").hidden ? "" : node("ly-again").textContent];
(async () => {
  at(9500); ACTIONS.open_lyrics(); assert(S.view === "lyrics" && ol.kids.length === 12); assert.deepEqual(now(), ["줄 2"]); assert(slid.length === 0 && line(2).getAttribute("aria-current") === "true", "열 때는 바로 그 자리"); assert.deepEqual(note(), ["", ""]);
  const same = [...ol.kids]; at(13_100); assert.deepEqual(now(), ["줄 3"]); assert(ol.kids.every((k, i) => k === same[i]) && line(2).getAttribute("aria-current") === null, "줄을 다시 안 만듦"); assert(slid.length === 1 && slid[0].k[0].transform === "translateY(50px)", "한 줄만큼 미끄러짐");
  let n = sets; at(13_900); at(14_800); assert.equal(sets, n, "같은 줄이면 아무것도 안 함");
  // 눌러서 옮기기: 싱크를 더한 시각, 건너뛸 구간 안이면 끝으로
  line(8).fire("click"); await wait(); assert.deepEqual(sent.pop(), ["seek", {pos_ms: 33_000}]); handle({kind: "lyrics", data: {...S.snap.lyrics, offset_ms: 500}}); line(8).fire("click"); await wait(); assert.deepEqual(sent.pop(), ["seek", {pos_ms: 33_500}]); assert.equal(line(8).dataset.at, "여기부터 듣기 · 0:33"); line(5).fire("click"); await wait(); assert.deepEqual(sent.pop(), ["seek", {pos_ms: 25_000}], "광고 구간이면 끝으로"); assert(ol.kids[0] === same[0], "싱크를 바꿔도 줄은 그대로");
  handle({kind: "lyrics", data: {...S.snap.lyrics, offset_ms: 0}});
  // 손으로 내림
  top = 400; box.fire("scroll"); assert(!node("ly-here").hidden && LY.hold); n = sets; at(18_000); assert(sets === n && now()[0] === "줄 4", "표시는 옮기되 자리는 그대로"); node("ly-here").fire("click"); assert(node("ly-here").hidden && !LY.hold && top === Math.round(300 + 20 - 176));
  top = 0; box.fire("scroll"); timers.findLast((t) => t && t[1] === 5000)[0](); assert(node("ly-here").hidden && top === 144, "5초 뒤에는 다시 따라감");
  // 듣는 손님
  S.snap.party = {role: "guest", song, host: {name: "하늘"}}; at(18_100); assert(line(3).disabled, "손님에게는 안 눌러짐"); n = sent.length; line(3).fire("click"); await wait(); assert.equal(sent.length, n); S.snap.party = {}; at(18_200); assert(!line(3).disabled);
  // 다음 곡
  handle({kind: "queue", data: {queue: S.snap.queue, index: 1}}); assert.deepEqual(note(), ["가사를 찾는 중…", ""]); assert(ol.kids.length === 0 && node("view-lyrics").classList.contains("bare"));
  const b = {track_id: "b"}; lyr({...b, instrumental: true}); assert.deepEqual(note(), ["연주곡이에요", ""]); lyr({...b, plain: ["첫 줄", "", "끝"]}); assert.deepEqual(note(), ["이 곡은 시간이 없는 가사예요", ""]); assert(ol.kids.length === 3 && ol.kids[0].kids[0].tag === "P" && top === 0); top = 90; box.fire("scroll"); assert(node("ly-here").hidden, "시간이 없으면 따라가지 않음"); n = sets; at(20_000); assert.equal(sets, n);
  lyr({...b, plain: ["첫 줄"], fit: "want"}); assert.deepEqual(note(), ["이 영상에 시간을 맞추는 중이에요", ""]); lyr({...b, plain: ["첫 줄"], fit: "unfit"}); assert.deepEqual(note(), ["이 영상에 맞는 시간을 몰라서 글만 보여요", ""]); lyr({...b, fit: "want"}); assert.deepEqual(note(), ["가사를 더 찾는 중이에요", ""]);
  lyr({...b, state: "ok", lines: [[1000, "가"], [2000, "나"]], fit: ""}); assert(ol.kids.length === 2 && note()[0] === "", "글이 있던 자리에 시간 붙은 줄");
  lyr(b); assert.deepEqual(note(), ["이 곡의 가사를 찾지 못했어요", "다시 찾기"]); node("ly-again").fire("click"); await wait(); assert.equal(sent.pop()[0], "find_lyrics_again"); lyr({...b, state: "error"}); assert.deepEqual(note(), ["지금은 가사 서비스에 닿지 않아요", "다시 찾기"]);
  S.snap.settings.lyrics = false; lyr({track_id: null, state: "off"}); assert.deepEqual(note(), ["가사 보기를 꺼 두었어요", "가사 보기 켜기"]); node("ly-again").fire("click"); await wait(); assert.deepEqual(sent.pop(), ["save_settings", {changes: {lyrics: true}}]); S.snap.settings.lyrics = true;
  handle({kind: "queue", data: {queue: [], index: -1}}); assert.deepEqual(note(), ["곡을 틀면 여기에 가사가 나와요", ""]); setView("now"); assert(S.view === "now");
  console.log("가사 화면 시험 통과");
})().catch((e) => { console.error(e); process.exit(1); });
