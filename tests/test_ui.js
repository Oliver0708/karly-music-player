// 화면 시험(브라우저 없이): 서버 재생이 끝나면 막대가 사라지고 레코드와 버튼이 내 PC 재생을 따라가는지
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const els = {};
function mk() {
  const cls = new Set();
  return {hidden: false, textContent: "", className: "", value: "", dataset: {}, style: {setProperty() {}, removeProperty() {}}, children: [], disabled: false,
    classList: {add: (c) => cls.add(c), remove: (...cs) => cs.forEach((c) => cls.delete(c)), contains: (c) => cls.has(c), toggle: (c, on) => { on = on ?? !cls.has(c); on ? cls.add(c) : cls.delete(c); return on; }, replace: (a, b) => { cls.delete(a); cls.add(b); }},
    append() {}, prepend() {}, replaceChildren() {}, remove() {}, on: {}, addEventListener(k, f) { this.on[k] = f; }, setAttribute(k, v) { this[k] = v; }, getAttribute() { return null; }, removeAttribute() {}, querySelector: () => mk(), querySelectorAll: () => [], focus() {}, scrollTo() {}, contains: () => false};
}
const document = {getElementById: (id) => els[id] ??= mk(), createElement: mk, createTextNode: (t) => t, addEventListener() {}, querySelectorAll: () => [], querySelector: () => mk(), body: mk(), documentElement: mk()};
const ctx = {document, location: {search: "", host: "x"}, URLSearchParams, WebSocket: function () {}, setTimeout: () => 0, setInterval: () => 0, clearTimeout() {}, fetch: async () => ({json: async () => ({})}), window: {innerWidth: 1200, addEventListener() {}, matchMedia: () => ({matches: false, addEventListener() {}})}, addEventListener() {}, console, navigator: {}};
vm.createContext(ctx);
vm.runInContext(require("./page.js")("motion.js") + "\n" + require("./page.js")("app.js") + "\n" + require("./page.js")("video.js") + "\n;globalThis.T={S,lyLines,UP_ROWS,askPresence,sayPresence,handle,renderTogether,renderNow,palette,contrast,shadeFor,panels,nowShape,recordSize,grow,nextShape,hasBars,tickerLine,gateChange,glowPixels,spreadGlow,nextUp,drawNext,lyricAt,songPos,renderMore,emojiCodes,expandEmojis,addEmoji,renderProgress,endSeek,updateLook,renderUpdate,queueParts,canShare,refreshShareState,COVERS,coverKey,coverAsk,wantCover,sendCovers,gotCovers,nowState,renderQueueNow,sizeText,closeTrays,sendRoom,pickSpeed,lockLook,graceText,upSnap,upHeight,splitShape,accentOn,accentVars,accentNow,overImage,coverTint,setTint,noTint,mix,lum,taste,renderSettings,applyLook,renderModes,fitLine,LOOK_VARS,LOOK_START,TASTE,DARK_CELLS,SILVER,lyricRoom,fitAuto,todayText,renderNavNotes,nextSpots,dropSpot,dropRow};", ctx);
const {S, handle} = ctx.T, spin = () => els.cover.classList.contains("spin");
const track = {id: "1", title: "곡", artist: "가수", duration_ms: 100000, badges: []};
const live = {guild_id: "1", guild_name: "서버", phase: "live", played_ms: 5000, bitrate_k: 96};
S.snap = {queue: [track], index: 0, player: {playing: false, paused: false, position_ms: 0}, together: null, conn: {state: "online"}, me: {}, settings: {}, chat: {messages: [], listeners: [], emojis: []}, guilds: [], update: {}, presence: "off"};
handle({kind: "together", data: live});
assert(!els["share-box"].hidden && !els["share-pill"].hidden && spin(), "공유 중");
S.snap.features = ["take_back"]; handle({kind: "together", data: {...live, phase: "queued", queue_pos: 1}});
assert(els["tb-stop"].textContent === "내 차례 빼기", "기다리는 중에는 차례만 뺌"); handle({kind: "together", data: live});
assert(els["tb-stop"].textContent === "서버 재생 끝내기", "보내는 중에는 전처럼"); S.snap.features = []; handle({kind: "together", data: {...live, phase: "queued"}});
assert(els["tb-stop"].textContent === "서버 재생 끝내기", "옛 접속구면 전처럼"); handle({kind: "together", data: live});
handle({kind: "together", data: {}});                                    // 끝나면 파이썬이 빈 값을 보냄
assert(els["share-box"].hidden && els["share-pill"].hidden, "송출 칸이 사라져야 함");
handle({kind: "player", data: {playing: true, paused: false, position_ms: 5000}});
assert(spin() && els["np-eyebrow"].textContent === "NOW PLAYING", "내 PC 재생이면 레코드가 돎");
handle({kind: "together", data: live});
handle({kind: "tick", data: {player: {playing: true, paused: false, position_ms: 6000}, together: null, presence: "off"}});
assert(els["share-box"].hidden && els["np-eyebrow"].textContent === "NOW PLAYING", "알림을 놓쳐도 1초 안에 맞춰짐");

// ---- 배경 색: 어떤 색을 골라도 글씨가 읽히는지(대비 4.5)
const T = ctx.T; let worst = 99;
for (let r = 0; r < 256; r += 51) for (let g = 0; g < 256; g += 51) for (let b = 0; b < 256; b += 51) {
  const bg = "#" + [r, g, b].map((v) => v.toString(16).padStart(2, "0")).join(""), p = T.palette(bg);
  for (const under of ["--bg", "--side", "--card", "--field"]) for (const ink of ["--text", "--sub", "--muted", "--dim", "--accent-text", "--link"]) worst = Math.min(worst, T.contrast(p[ink], p[under]));
  assert(T.contrast(p["--accent"], bg) >= 1.7 && T.contrast(p["--accent"], p["--accent-ink"]) > 4, `${bg} 재생 버튼`);
}
assert(worst >= 4.5, `글씨 대비 ${worst}`);
// 여러 곡 고르기 막대는 배경과 상관없이 늘 어두움: 그 안의 버튼도 제 바탕색이 있어야 밝은 배경에서 흰 글씨가 안 묻힘
{ const css = fs.readFileSync(path.join(__dirname, "../karly_app/ui/app.css"), "utf8"), m = css.match(/\.sel-bar \.btn\.ghost\{background:(#\w{6});color:(#\w{6})/); assert(m && T.contrast(m[2], m[1]) >= 4.5, "고르기 막대의 버튼 글씨"); }
// 사진: 가장 밝은 데(255)와 어두운 데 모두 막을 덮은 뒤 흐린 글씨(#c4c1d0)가 읽힘
for (let v = 0; v <= 255; v += 15) { const a = T.shadeFor(v), c = Math.round(14 * a + v * (1 - a)).toString(16).padStart(2, "0"); assert(T.contrast("#c4c1d0", `#${c}${c}${c}`) >= 4.5, `사진 밝기 ${v}`); }
// ---- 포인트 색: 아무 색이나 골라도 채운 곳은 바탕에서 보이고(3), 글씨와 그 위의 글씨는 읽힘(4.5). 기본, 색 배경, 사진 위 모두
const hexes = []; for (const r of [0, 64, 128, 191, 255]) for (const g of [0, 64, 128, 191, 255]) for (const b of [0, 64, 128, 191, 255]) hexes.push("#" + [r, g, b].map((v) => v.toString(16).padStart(2, "0")).join(""));
const least = (c, cells) => Math.min(...cells.map((b) => T.contrast(c, b)));
for (const pt of hexes) {
  const v = T.accentVars(pt); assert(least(v["--pt"], T.DARK_CELLS) >= 3 && least(v["--pt-text"], T.DARK_CELLS) >= 4.5 && T.contrast(v["--pt-ink"], v["--pt"]) >= 4.5, `어두운 바탕 ${pt}`);
  assert(T.contrast(v["--pt-tag-ink"], v["--pt-tag"]) >= 4.5 && T.contrast(v["--pt-news-ink"], v["--pt-news"]) >= 4.5, `딱지와 소식 ${pt}`);
  const o = T.overImage(pt); assert(T.contrast(o["--accent"], "#515158") >= 3 && T.contrast(o["--accent-text"], "#515158") >= 4.5 && T.contrast(o["--accent-ink"], o["--accent"]) >= 4.5 && T.contrast(o["--tag-ink"], T.mix(pt, "#16161c", 0.74)) >= 4.5, `사진 위 ${pt}`);
  for (const bg of ["#000000", "#ffffff", "#14141c", "#f7dfe7", "#808080", "#3b2f5c", "#ff0000", "#00ff00", "#0000ff", "#777733"]) { const p = T.palette(bg, pt), plain = T.palette(bg);
    for (const under of ["--bg", "--side", "--card", "--field"]) assert(T.contrast(p["--accent"], p[under]) >= 3 && T.contrast(p["--accent-text"], p[under]) >= 4.5, `${bg} 위 ${pt} ${under}`); assert(T.contrast(p["--accent-ink"], p["--accent"]) >= 4.5);
    for (const k in plain) if (!k.startsWith("--accent")) assert(p[k] === plain[k], "포인트 색은 다른 색을 안 건드림"); } }
assert(T.accentVars("#2dd4bf")["--pt"] === "#2dd4bf" && Object.keys(T.accentVars("")).length === 0 && T.overImage("") === T.overImage("") && !("--accent" in T.overImage("")), "잘 보이는 색은 고른 그대로, 안 고르면 아무것도 안 바꿈");
assert(["--pt", "--pt-news-ink", "--accent", "--tag"].every((k) => T.LOOK_VARS.includes(k)), "되돌릴 때 지우는 값");
// 앨범 색: 넓은 빛깔을 따라가고, 흑백과 까만 커버는 은색, 아주 밝거나 어두운 커버도 차분한 밝기
const paint = (...cs) => { const px = new Uint8ClampedArray(64 * 40 * 4); for (let i = 0; i < px.length; i += 4) { const c = cs[Math.floor(i / px.length * cs.length)]; px.set([...c, 255], i); } return px; };
for (const g of [[0, 0, 0], [255, 255, 255], [128, 128, 128], [20, 10, 12], [250, 248, 240]]) assert(T.coverTint(paint(g)) === T.SILVER, `잿빛 ${g}`);
const hueOf = (h) => { const [r, g, b] = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16)); return r >= g && r >= b ? "r" : g >= b ? "g" : "b"; };
assert(hueOf(T.coverTint(paint([200, 30, 30], [200, 30, 30], [30, 30, 200]))) === "r" && hueOf(T.coverTint(paint([200, 30, 30], [30, 30, 200], [30, 30, 200]))) === "b" && hueOf(T.coverTint(paint([0, 0, 0], [0, 0, 0], [0, 0, 0], [20, 90, 40]))) === "g", "넓은 색");
assert(hueOf(T.coverTint(paint([220, 20, 40], [220, 40, 20]))) === "r", "0도를 사이에 둔 빨강");
for (const c of hexes) { const t = T.coverTint(paint([1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16)))); assert(T.lum(t) > 0.2 && T.lum(t) < 0.85, `차분한 밝기 ${c} ${t}`); }
// ---- 커버 색 번짐도 글씨가 읽히는 밝기까지만
const px = new Uint8ClampedArray(64 * 40 * 4).fill(255); T.glowPixels(px, 64, 40); S.glowPx = {data: px, width: 64, height: 40}; T.spreadGlow();
for (let i = 0; i < px.length; i += 4) assert(px[i] <= 56, "번짐이 너무 밝음"); assert(px[3] < 60 && px[(18 * 64 + 27) * 4 + 3] > 200, "가운데가 진하고 구석은 옅음");
// ---- 창 접기: 좁으면 오른쪽부터 저절로 접히고, 접어 둔 건 넓어도 그대로
assert.deepStrictEqual({...T.panels(1200, true, true)}, {side: true, aside: true}); assert.deepStrictEqual({...T.panels(900, true, true)}, {side: true, aside: false});
assert.deepStrictEqual({...T.panels(900, false, true)}, {side: false, aside: true}); assert.deepStrictEqual({...T.panels(560, true, true)}, {side: false, aside: false}); assert.deepStrictEqual({...T.panels(2000, false, false)}, {side: false, aside: false});
// ---- 레코드 크기: 늘 72 이상, 큰 창에서 커지고, 있는 자리를 안 넘음
assert(T.recordSize(false, 340, 40, 100) === 72 && T.recordSize(false, 1954, 900, 200, 1.85) === 518 && T.recordSize(false, 600, 200, 100) === 200 && T.recordSize(true, 340, 500, 120) === 272);
assert(T.grow(676, 724) === 1 && T.grow(5000, 5000) === 2 && T.nowShape(500, 254).tiny && T.nowShape(500, 800).stack);
// ---- 다음 곡: 자리가 없으면 한 줄, 있으면 카드, 곡이 적으면 적게
assert(T.nextShape(600, 30, 9).line && T.nextShape(600, 200, 0).line); assert.strictEqual(T.nextShape(600, 100, 9).count, 2); { const w = T.nextShape(600, 200, 30), l = T.nextShape(600, 400, 30, T.UP_ROWS.list); assert(w.more && !T.nextShape(600, 200, 2).more && l.cols === 1 && l.count > 2 && l.more, "넘치면 전체 보기, 목록은 한 줄에 한 곡"); } assert.strictEqual(T.nextShape(1600, 400, 3).count, 3);
// ---- 플레이어와 다음 곡 사이의 선: 카드가 잘려 보이는 높이는 건너뛰고, 처음 자리에서 시작하면 모양이 안 튐. 위로 끌수록 레코드가 작아지고 아래로 끌수록 커짐
assert.deepStrictEqual([0, 40, 61, 62, 91, 92, 300.4].map(T.upSnap), [32, 32, 32, 92, 92, 92, 300]);
assert(T.upHeight({line: true}, 0) === 32 && T.upHeight({line: false, count: 4, cols: 2}, 144) === 171 && T.upHeight({line: true}, 40) === 52);
for (const [W, H] of [[676, 724], [448, 772], [1300, 1172]]) { const a = {W, H, w: W - 72, inner: H - 56, gap: 22, k: T.grow(W, H), rec: 250, up: 120}, at = (up) => T.splitShape(a, up, H - Math.max(0, up - a.up));
  const first = at(120); assert(first.cap === 250 && first.k === a.k && first.gap === 22 && JSON.stringify(first.shape) === JSON.stringify(T.nowShape(W, H)), "처음 자리"); let last = 1e4;
  for (let up = 32; up < H - 300; up += 7) { const c = at(up).cap; assert(c <= last && c >= 72, `레코드 ${W}x${H} ${up}`); last = c; } }
// ---- 유튜브 4:3 그림만 키움
const yt = {kind: "web", page_url: "https://www.youtube.com/watch?v=x"}; assert(T.hasBars(yt, 480, 360) && T.hasBars(yt, 640, 480) && !T.hasBars(yt, 1280, 720) && !T.hasBars(yt, 600, 600) && !T.hasBars({kind: "file"}, 480, 360));
// ---- 소식 줄: 꺼 두어도 새 버전은 알리고, 닫으면 사라짐
const app = {version: "0.1.2", news: ["가", "나"]}, off = {app, settings: {ticker: false}, update: {}}, up = {...off, update: {available: true, latest: "0.2.0"}};
assert(T.tickerLine(off, false) === null && T.tickerLine(up, false).items[0].includes("0.2.0") && T.tickerLine(up, true) === null && T.tickerLine({...off, settings: {}}, false).items.length === 2);
// ---- 접속 주소: 비우면 그대로, 새 주소에 지문이 없으면 옛 지문은 버림
const g0 = {gate_url: "wss://a/k", pin: "p"}, gc = (a, p) => JSON.stringify(T.gateChange(a, p, g0));
assert(gc("", "") === "{}" && gc("wss://a/k", "") === '{"gate_url":"wss://a/k","pin":"p"}' && gc("wss://b/k", "") === '{"gate_url":"wss://b/k","pin":""}' && gc("", "q") === '{"pin":"q"}');
// ---- 반복과 섞기: 켜지면 표시, 다음 곡은 파이썬이 알려 준 순서 그대로, 옛 모양(next 없음)이면 순서대로
const three = [1, 2, 3].map((i) => ({...track, id: String(i)})), btn = (id) => els[id].classList.contains("on");
handle({kind: "queue", data: {queue: three, index: 1, next: [2, 0, 1], repeat: "all", shuffle: true}});
assert(els["repeat-tag"].textContent === "전체 곡"); assert(btn("repeat-btn") && btn("shuffle-btn") && els["repeat-one"].hidden && els["repeat-btn"]["aria-pressed"] === "true"); assert.deepStrictEqual([...T.nextUp(S.snap)], [2, 0, 1]);
handle({kind: "queue", data: {queue: three, index: 1, next: [2], repeat: "one", shuffle: false}}); T.drawNext(false, 3, 1); assert(els["repeat-tag"].textContent === "지금 곡"); assert(btn("repeat-btn") && !btn("shuffle-btn") && !els["repeat-one"].hidden && els["up-title"].textContent.startsWith("한 곡 반복 중"));
handle({kind: "queue", data: {queue: three, index: 0, next: [1, 2], repeat: "off", shuffle: false}}); T.drawNext(false, 3, 1); assert(els["repeat-tag"].textContent === ""); assert(!btn("repeat-btn") && els["repeat-one"].hidden && els["up-title"].textContent === "다음 곡");
assert.deepStrictEqual([...T.nextUp({queue: three, index: 0})], [1, 2]);
// ---- 연관 재생이 붙인 곡이 다음이면 그렇다고 알림
handle({kind: "queue", data: {queue: [three[0], {...three[1], auto: true}], index: 0, next: [1], repeat: "off", shuffle: false}}); T.drawNext(false, 1, 1); assert(els["up-title"].textContent === "다음 곡 · 연관 재생");
// ---- 가사: 앞, 지금, 다음 줄. 다른 곡의 가사거나 없으면 숨김. 싱크 +는 늦게
const L = [[1000, "가"], [5000, "나"], [9000, ""], [12000, "다"]]; assert.deepStrictEqual([0, 1000, 4999, 5000, 99999].map((p) => T.lyricAt(L, p)), [-1, 0, 0, 1, 3]);
const at = (pos, ly = {}) => { handle({kind: "lyrics", data: {track_id: "1", state: "ok", lines: L, offset_ms: 0, ...ly}}); handle({kind: "player", data: {playing: true, paused: true, position_ms: pos, speed: 1}}); return ["ly-prev", "ly-now", "ly-next"].map((x) => els[x].textContent); };
S.snap.settings.lyrics = true;
assert.deepStrictEqual(at(6000), ["가", "나", "♪"]); assert(!els.lyrics.hidden); assert.deepStrictEqual(at(0), ["", "♪", "가"]); assert.deepStrictEqual(at(6000, {offset_ms: 1500}), ["", "가", "나"]); assert.deepStrictEqual(at(99999), ["♪", "다", ""]);
at(1, {track_id: "다른 곡"}); assert(!els.lyrics.hidden && els["ly-now"].textContent === "", "다른 곡의 가사는 안 보이고 자리만"); at(1); assert(!els.lyrics.hidden); at(1, {state: "none", lines: []}); assert(els.lyrics.hidden, "없으면 숨김"); at(1); S.snap.settings.lyrics = false; at(1); assert(els.lyrics.hidden, "끄면 숨김");
handle({kind: "player", data: {playing: true, paused: false, position_ms: 1000, speed: 2}}); S.posAt -= 500; assert(Math.abs(T.songPos() - 2000) < 60, "1초 사이는 배속만큼 흐른 것으로"); assert(els["more-btn"].classList.contains("on"));
// ---- 곡을 준비하거나 거절당해 다시 찾는 동안: 가사 칸은 답이 올 때까지 있던 대로(없었으면 없는 대로), 알림은 재생 시간 줄 안에, 나올 딱지 자리는 미리
{ const snap = (ly, player = {}, on = true) => ({settings: {lyrics: on}, lyrics: ly, player, together: null}), mine = (state) => ({track_id: "1", state}), other = {track_id: "0", state: "ok"}, R = T.lyricRoom;
  assert(R(snap(mine("ok")), track, false) === "show" && R(snap(mine("loading")), track, true) === "keep" && R(snap(mine("loading")), track, false) === "hide" && R(snap(mine("none")), track, true) === "hide" && R(snap(mine("ok"), {}, false), track, true) === "hide");
  for (const p of [{preparing: true}, {playing: true}]) assert(R(snap(other, p), track, true) === "keep" && R(snap(other, p), track, false) === "hide"); assert(R(snap(other), track, true) === "late" && R(snap(other), null, true) === "hide");
  const html = require("./page.js")("index.html"); assert(/id="bar-title".*id="np-note".*id="bar-artist"/.test(html), "알림이 자리를 밀지 않게 재생바 안에"); }
// ---- 글과 레코드가 가사에 가려지지 않게: 자리가 모자라면 더 낮은 창의 모양으로. 자리가 되면 창 크기대로
{ const m = mk(), v = mk(), info = document.getElementById("np-info"), rest = {id: "rest"}, set = {}, has = (c) => m.classList.contains(c); document.getElementById("player").offsetHeight = 0; m.style.setProperty = () => {}; v.style.setProperty = (k, x) => set[k] = x; v.children = [rest];
  const mainWas = els.main, viewWas = els["view-now"]; els.main = m; els["view-now"] = v; ctx.getComputedStyle = () => ({rowGap: has("short") ? "12px" : "22px", paddingLeft: "36px", paddingRight: "36px", paddingTop: has("short") ? "14px" : "28px", paddingBottom: has("short") ? "10px" : "28px"});
  Object.defineProperty(info, "offsetHeight", {configurable: true, get: () => has("tiny") ? 62 : has("short") ? 104 : has("low") ? 140 : 190}); Object.defineProperty(rest, "offsetHeight", {get: () => has("tiny") ? 170 : has("short") ? 205 : has("low") ? 240 : 290});
  for (const [W, H] of [[644, 544], [644, 480], [644, 390], [900, 650], [1200, 900]]) { m.clientWidth = W; m.clientHeight = H; const a = T.fitAuto(m, v, 5), gap = has("short") ? 12 : 22, room = a.inner - rest.offsetHeight - gap - 32 - gap;
    assert(Math.max(parseFloat(set["--rec"]), info.offsetHeight) <= room, `잘림 ${W}x${H}`); if (H > 800) assert(!has("low") && !has("short")); }
  assert(!has("low")); els.main = mainWas; els["view-now"] = viewWas; delete info.offsetHeight; info.offsetHeight = 0; delete ctx.getComputedStyle; }
// ---- 가사 세 줄: 자리가 되면 세 줄, 레코드를 5분의 4쯤까지만 줄여서, 안 되면 한 줄. 낮지 않은 창은 늘 세 줄, 가사가 없으면 안 정함
{ const m = mk(), one = () => m.classList.contains("ly1"), low = {low: true}, size = (three, single) => () => one() ? single : three; els.lyrics.hidden = false;
  for (const [three, single, shape, want] of [[248, 248, low, false], [190, 242, low, false], [180, 242, low, true], [0, 90, low, true], [0, 0, low, true], [50, 250, {}, false], [250, 250, {low: true, tiny: true}, false]]) { T.lyLines(m, shape, size(three, single)); assert(one() === want, `가사 줄 ${three}/${single}`); } els.lyrics.hidden = true; T.lyLines(m, low, size(1, 250)); assert(!one()); }
// ---- 배속 막대: 끄는 동안은 숫자만, 놓으면 마지막 값 한 번만. 끄는 중에 1초마다 오는 소식이 막대를 되돌리지 않음
{ const keep = [ctx.fetch, ctx.setTimeout, ctx.clearTimeout]; let sent = [], timers = new Map(), id = 0;
  ctx.fetch = async (u, o) => (sent.push([u, JSON.parse(o.body).args.v]), {json: async () => ({ok: true})}); ctx.setTimeout = (f, ms) => (timers.set(++id, [f, ms]), id); ctx.clearTimeout = (i) => timers.delete(i);
  const own = () => [...timers.values()].filter(([f]) => f.name === "applySpeed");
  T.renderMore(); assert(els.speed.value === 2 && els["speed-num"].textContent === "2배" && !els["speed-normal"].disabled);
  for (const v of [1.9, 1.7, 1.45]) T.pickSpeed(v, 600); T.renderMore(); assert(els.speed.value === 1.45 && els["speed-num"].textContent === "1.45배" && !sent.length && own().length === 1, "끄는 동안은 안 보냄");
  T.pickSpeed(1.35, 250); assert(own().length === 1 && own()[0][1] === 250); own()[0][0](); assert.deepStrictEqual(sent, [["/api/set_speed", 1.35]]);
  setImmediate(() => { assert(S.speedPick === null && S.snap.player.speed === 1.35); sent = []; });
  [ctx.fetch, ctx.setTimeout, ctx.clearTimeout] = keep; }
S.speedPick = null; S.snap.player.speed = 1; T.renderMore(); assert(els["speed-num"].textContent === "보통" && els["speed-normal"].disabled);
// ---- 가사의 자리: 공유 중에는 칼리 소식이 올 때마다 새로 재고, 칼리가 소리를 모으는 동안은 안 흐름. 건너뛰는 구간은 그만큼 더 감
const share = (x) => handle({kind: "together", data: {...live, track_id: "1", ...x}}), near = (a, b) => Math.abs(a - b) < 60; S.snap.player.speed = 1;
share({played_ms: 5000, moving: true}); S.posAt -= 900; assert(near(T.songPos(), 5900)); share({played_ms: 5950, moving: true}); assert(near(T.songPos(), 5950), "새 자리에 지난 시간을 또 더하지 않음");
S.posAt -= 900; share({played_ms: 6000, moving: false}); S.posAt -= 900; assert(near(T.songPos(), 6000)); share({played_ms: 6000, phase: "paused", moving: true}); S.posAt -= 900; assert(near(T.songPos(), 6000));
{ const t = S.snap.queue[S.snap.index], keep = t.skips; t.skips = [[6500, 20000], [40000, 41000]]; share({played_ms: 6000, moving: true}); S.posAt -= 1000; assert(near(T.songPos(), 20500), String(T.songPos())); share({played_ms: 3000, moving: true}); S.posAt -= 1000; assert(near(T.songPos(), 4000)); t.skips = keep; }
handle({kind: "together", data: {}}); S.snap.player.speed = 2;
// ---- 채팅 이모지: 입력 칸은 :이름:, 보낼 때만 주소. 모르는 이름, 시각, 이미 주소인 글은 그대로
const em = [{id: "11111", name: "kali", img: "a.webp"}, {id: "22222", name: "kali", img: "b.webp"}, {id: "33333", name: "hi", animated: true, img: "c.gif"}], ex = (t) => T.expandEmojis(t, em);
assert.strictEqual(ex("안녕 :kali: :kali~2::hi:"), "안녕 <:kali:11111> <:kali:22222><a:hi:33333>");
for (const t of ["12:30:45", ":없음:", ":nope:", "<:kali:99999>", "https://a.b/:x:", ":kali~3:"]) assert.strictEqual(ex(t), t);
S.snap.chat.emojis = em; els["chat-input"].value = "ab"; els["chat-input"].selectionStart = els["chat-input"].selectionEnd = 1; T.addEmoji("kali");
assert.strictEqual(els["chat-input"].value, "a:kali: b"); assert(!els["chat-draft"].hidden);
// ---- 이모지 창: 보내졌으면 닫히고 못 보냈으면 그대로. 밖을 누르거나 Esc면 닫히고, 그 창과 입력 줄은 밖이 아님
{ const inTray = {}, inForm = {}, form = {contains: (x) => x === inForm}, tray = {hidden: false, contains: (x) => x === inTray, parentElement: {querySelector: () => form}}, all = document.querySelectorAll;
  document.querySelectorAll = (q) => q === ".emoji-tray" ? [tray] : [];
  for (const at of [inTray, inForm]) { T.closeTrays(at); assert(!tray.hidden); }
  T.closeTrays({}); assert(tray.hidden); tray.hidden = false; T.closeTrays(); assert(tray.hidden); document.querySelectorAll = all; }
// ---- 맨 아래 소식 줄: 마우스를 올려도 안 멈추고, 움직임을 줄인 PC에서는 안 움직임
{ const css = fs.readFileSync(path.join(__dirname, "../karly_app/ui/app.css"), "utf8"), stops = css.split("\n").filter((l) => l.includes("animation-play-state:paused") && l.includes(".tk-move"));
  assert(stops.length === 1 && !/:hover|:focus-within/.test(stops[0])); assert(/prefers-reduced-motion:reduce\)\{\.tk-move\{animation:none/.test(css)); }
// ---- 업데이트 버튼: 최신이면 꺼짐, 새 버전이면 켜짐, 확인하지 못했으면 최신이라고 하지 않음
const ul = (u) => T.updateLook(u, "0.1.7"), updH = (u) => { handle({kind: "update", data: {available: false, required: false, latest: null, download: null, auto: false, reason: "", percent: 0, ...u}}); return els["upd-btn"]; }, upd = (u) => { S.updHot = undefined; return updH(u); };      // updH: 앞의 모습에서 이어짐
S.snap.app = {version: "0.1.7", news: []};
assert(ul({state: "newest"}).on && ul({state: "newest"}).text === "업데이트 확인" && ul({state: "newest"}).ver === "0.1.7" && !ul({state: "newest"}).hot && !ul({state: "off"}).on && !ul({state: "checking"}).on);
const uk = ul({state: "unknown", reason: "인터넷이 안 되는 것 같아요."}); assert(uk.on && !uk.text.includes("최신") && uk.why.includes("인터넷") && !uk.hot);
assert(!upd({state: "newest"}).disabled && els["upd-text"].textContent === "업데이트 확인" && els["upd-ver"].textContent === "0.1.7" && !els["upd-btn"].classList.contains("hot"));
S.updHot = false; assert(updH({state: "new", available: true, latest: "0.2.0", auto: true}).disabled, "바뀐 버튼은 잠깐 안 눌림"); S.updHold = false; assert(!upd({state: "new", available: true, latest: "0.2.0", auto: true}).disabled && els["upd-ver"].hidden && els["upd-text"].textContent === "업데이트 0.2.0" && els["upd-btn"].classList.contains("hot") && els["tk-get"].textContent === "업데이트" && !els["tk-get"].disabled);
upd({state: "new", available: true, latest: "0.2.0"}); assert(els["upd-text"].textContent.includes("받으러 가기") && els["tk-get"].textContent === "받으러 가기");
assert(upd({state: "getting", available: true, percent: 37, auto: true}).disabled && els["upd-text"].textContent === "받는 중 37%" && els["tk-get"].disabled && els["upd-btn"].classList.contains("bar"));
assert(!upd({state: "failed", available: true, reason: "받다가 끊겼어요.", download: "https://x"}).disabled && !els["upd-page"].hidden && els["upd-why"].textContent === "받다가 끊겼어요." && !els["upd-btn"].classList.contains("bar"));
assert(!upd({state: "ready", available: true}).disabled && upd({state: "swapping", available: true}).disabled && upd({state: "testing", available: true}).disabled); upd({state: "newest"}); assert(els["upd-page"].hidden && els["upd-why"].hidden);
// ---- 재생바: 끌다 제자리에 놓아 change가 안 와도 다시 움직임
S.snap.queue = [track]; S.snap.index = 0; S.snap.together = null; S.snap.player = {playing: true, paused: false, position_ms: 50000};
S.seeking = true; els.seek.value = 0; T.renderProgress(); assert.strictEqual(els.seek.value, 0); T.endSeek(); T.renderProgress(); assert.strictEqual(els.seek.value, 500);
// ---- 대기열: 지금 나오는 곡은 안 보이고, 다음 곡은 나올 순서, 지나간 곡은 따로
const five = [0, 1, 2, 3, 4].map((i) => ({...track, id: String(i)})), parts = (q) => JSON.parse(JSON.stringify(T.queueParts({queue: five, ...q})));
assert.deepStrictEqual(parts({index: 2, next: [3, 4]}), {next: [3, 4], past: [0, 1]});
assert.deepStrictEqual(parts({index: 2, next: [3, 4, 0, 1, 2]}), {next: [3, 4, 0, 1], past: []});     // 전체 반복
assert.deepStrictEqual(parts({index: -1, next: [0, 1, 2, 3, 4]}), {next: [0, 1, 2, 3, 4], past: []});
assert.deepStrictEqual(JSON.parse(JSON.stringify(T.queueParts({queue: [track], index: 0, next: []}))), {next: [], past: []});
// ---- 대기열 맨 위 칸: 재생, 멈춤, 준비, 공유를 말로 구분
const ns = (x) => T.nowState({queue: five, index: 1, player: {playing: true, paused: false}, together: null, ...x});
assert(ns({}).on && ns({}).text === "지금 재생 중" && !ns({player: {playing: true, paused: true}}).on && ns({player: {playing: false, preparing: true}}).text.includes("준비") && ns({together: {phase: "live"}}).text.includes("통화방") && !ns({together: {phase: "paused"}}).on && ns({index: -1}) === null);
S.snap.together = null; S.snap.queue = five; S.snap.index = 1; S.snap.player = {playing: true, paused: false}; T.renderQueueNow(); assert(!els["queue-now"].hidden && els["queue-now"].classList.contains("on")); S.snap.player = {playing: true, paused: true}; T.renderNow(); assert(!els["queue-now"].classList.contains("on")); S.snap.index = -1; T.renderQueueNow(); assert(els["queue-now"].hidden); S.snap.index = 1;
// ---- 목록 커버: 같은 영상은 주소 모양이 달라도 한 그림, 내 PC 파일은 경로로
assert(T.coverKey({url: "https://youtu.be/abcdefghijk"}) === "abcdefghijk" && T.coverKey({kind: "web", page_url: "https://www.youtube.com/watch?v=abcdefghijk&t=3"}) === "abcdefghijk" && T.coverKey({kind: "file", src: "/a.mp3"}) === "f:/a.mp3" && T.coverKey({path: "/a.mp3"}) === "f:/a.mp3" && T.coverKey({title: "x"}) === "");
assert(T.sizeText(0) === "0KB" && T.sizeText(12345) === "12KB" && T.sizeText(2_340_000) === "2.3MB" && T.sizeText(45_600_000) === "46MB");
// ---- 잠금 화면: 상태마다 보일 것 하나씩, 3일 동안은 남은 시간
const lk = (state, x = {}) => { const l = T.lockLook({state, message: "", ...x}); return ["login", "update", "again", "out"].filter((k) => l[k]).join(); };
assert.deepStrictEqual(["checking", "setup", "login", "denied", "offline", "update_required", "gate_outdated"].map((s) => lk(s)), ["", "login", "login", "again,out", "again", "update", "again"]);
assert(T.lockLook({state: "denied", message: "까닭"}).text === "까닭" && T.lockLook({state: "x"}).title);
assert(T.graceText({state: "ok"}) === "" && T.graceText({state: "grace", left_h: 71}).includes("2일") && T.graceText({state: "grace", left_h: 5}).includes("5시간") && T.graceText({state: "grace", left_h: 0}));
// ---- 공유 창: 칼리가 안 된다고 하면 버튼이 꺼지고, 되면 켜짐
assert(!T.canShare({ok: false}) && T.canShare({ok: true}) && T.canShare({ok: null}) && !T.canShare(undefined));
(async () => {
  { let ok = true; ctx.call = async () => ({ok}); const tray = document.getElementById("emoji-tray"), c = {input: mk(), tray: mk(), draw() {}, answer() {}, at: {end() {}}}; S.roomEls.set("5", c);
    const old = async () => { els["chat-input"].value = "안녕"; tray.hidden = false; await els["chat-form"].on.submit({preventDefault() {}}); return tray.hidden; };
    const room = async () => { c.input.value = "안녕"; c.tray.hidden = false; await T.sendRoom("5"); return c.tray.hidden; };
    assert(await old() && await room()); ok = false; assert(!await old() && !await room() && c.input.value === "안녕"); S.roomEls.delete("5"); }
  let answer = {ok: false, message: "통화방에 먼저 들어가 주세요."}; ctx.call = async () => answer; vm.runInContext("call = globalThis.call", ctx);
  for (const id of ["share-guild", "share-modal", "share-go", "share-state", "share-kbps"]) document.getElementById(id);
  els["share-guild"].hidden = false; els["share-guild"].value = "1"; els["share-modal"].hidden = false;
  Object.assign(S.snap, {me: {name: "나"}, conn: {state: "online"}, party: {}, together: null});                 // 칼리에게 묻는 것은 물어볼 수 있을 때만
  const p = T.refreshShareState(); assert(els["share-go"].disabled, "확인하는 동안은 꺼 둠"); await p;
  assert(els["share-go"].disabled && els["share-state"].textContent.includes("먼저")); answer = {ok: true}; await T.refreshShareState(true); assert(!els["share-go"].disabled);
  answer = {ok: false, message: "칼리가 다른 음악을 틀고 있어요."}; await T.refreshShareState(true); assert(els["share-go"].disabled);
  els["share-guild"].value = ""; await T.refreshShareState(); assert(els["share-go"].disabled, "서버를 안 고름");
  // 목록 커버: 보이는 것만 한 번씩 묻고, 나중에 온 것도 끼우고, 없으면 색 그대로
  const asks = []; ctx.call = async (m, a) => { if (m === "looking") return {ok: true}; asks.push(a.songs.map((s) => s.key)); return {ok: true, names: {aaaaaaaaaaa: "a.jpg"}}; }; vm.runInContext("call = globalThis.call", ctx); S.coverSeen.clear();
  const yt = (v) => ({url: `https://youtu.be/${v.repeat(11)}`, title: v}), row = () => { const r = mk(); r.pics = []; r.append = (x) => r.pics.push(x.src); return r; }, [ra, rb, rb2, rc] = [row(), row(), row(), row()];
  T.wantCover(ra, yt("a")); T.wantCover(rb, yt("b")); T.wantCover(rb2, yt("b")); T.wantCover(rc, yt("c")); await T.sendCovers(); await T.sendCovers();
  assert.deepStrictEqual(JSON.parse(JSON.stringify(asks)), [["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"]]); assert(ra.pics.length === 1 && ra.pics[0].includes("a.jpg") && !rb.pics.length);
  handle({kind: "covers", data: {bbbbbbbbbbb: "b.jpg"}}); handle({kind: "covers", data: {ccccccccccc: null}}); assert(rb.pics.length === 1 && rb2.pics.length === 1 && !rc.pics.length && !S.coverSeen.size);
  const again = row(); T.wantCover(again, yt("b")); assert(again.pics.length === 1, "받은 것은 또 묻지 않음"); handle({kind: "covers_reset", data: {}}); assert(!T.COVERS.size);
  // ---- 디스코드와 함께 열리기: 처음 한 번 알리고, 답했거나 껐거나 쓸 수 없는 앱이면 안 보임
const tip = (a, st = {}) => { S.snap.app = {version: "0.1.8", news: [], autostart: a}; handle({kind: "settings", data: {...S.snap.settings, discord_start: true, discord_start_told: false, ...st}}); return !els["discord-tip"].hidden; }, line = () => !els["discord-start-row"].hidden;
assert(tip({why: "", mac: false}) && line() && els["s-discord_start"].checked && els["discord-tip-text"].textContent.includes("작업표시줄")); assert(tip({why: "", mac: true}) && els["discord-tip-text"].textContent.includes("백그라운드"));
assert(!tip({why: "", mac: true}, {discord_start_told: true}) && line()); assert(!tip({why: "", mac: true}, {discord_start: false}) && line() && !els["s-discord_start"].checked);
assert(!tip({why: "옮겨 주세요", mac: true}) && line() && !els["discord-start-why"].hidden && els["discord-start-why"].textContent === "옮겨 주세요"); assert(!tip(null) && !line() && els["discord-start-why"].hidden);
// ---- 취향 설정: 모르는 값은 처음 모양, 앨범 색은 새 커버가 읽힐 때까지 앞 색 그대로
{ const set = {}, st = document.documentElement.style; st.setProperty = (k, v) => { set[k] = v; }; st.removeProperty = (k) => { delete set[k]; }; let waits = []; ctx.setTimeout = (f, ms) => { waits.push([f, ms]); return waits.length; }; ctx.clearTimeout = (i) => { if (i) waits[i - 1] = null; };
  const put = (x) => { S.snap.settings = {...S.snap.settings, bg_mode: "default", ...x}; T.applyLook(); };
  put({accent: "", now_shape: "tape", motion: 7}); assert(!("--pt" in set) && !("--accent" in set) && els.main.dataset.shape === "record" && document.documentElement.dataset.motion === "normal", "처음 모양");
  put({accent: "#2dd4bf", now_shape: "cover", motion: "off"}); assert(set["--pt"] === "#2dd4bf" && els.main.dataset.shape === "cover" && document.documentElement.dataset.motion === "off");
  put({accent: "cover"}); T.setTint("#88cc99"); assert(set["--pt"] === "#88cc99"); const seen = []; const was = st.setProperty; st.setProperty = (k, v) => { if (k === "--pt") seen.push(v); was(k, v); };
  S.snap.queue = [{...track, id: "a", cover: ""}, {...track, id: "b", cover: "b.jpg"}]; S.snap.index = 0; T.renderNow(); T.renderNow(); assert(set["--pt"] === "#88cc99" && seen.length === 0 && waits.filter((x) => x && x[1] === 2500).length === 1, "커버를 기다리는 동안 앞 색 그대로, 기다림은 하나");
  S.snap.index = 1; T.renderNow(); T.setTint("#cc8899"); assert(seen.join() === "#cc8899" && !waits.some((x) => x && x[1] === 2500), "커버가 오면 한 번만 바뀜"); T.setTint("#cc8899"); assert(seen.length === 1, "같은 색이면 다시 안 그림");
  S.snap.index = 0; T.renderNow(); waits.filter((x) => x && x[1] === 2500)[0][0](); assert(!("--pt" in set), "커버가 끝내 없으면 처음 색");
  put({...T.LOOK_START}); assert(!Object.keys(set).length, "처음 모양으로 돌리면 남는 값이 없음"); S.snap.index = -1; T.renderNow(); assert(els["bar-title"].textContent === "곡을 골라 주세요"); S.snap.index = 0; T.renderNow(); assert(els["bar-title"].textContent === "곡" && els["bar-artist"].textContent === "가수"); }
// ---- 서버로 송출하는 동안: 재생 화면 위에는 아무것도 안 뜨고, 왼쪽 아래 칸에 상태와 까닭과 버튼이 다 있음. 칸이 접혀 있으면 끊긴 까닭은 알림으로 한 번만
{ const said = [], sh = document.getElementById("shell"), side = document.getElementById("side-list"), base = {guild_id: "1", guild_name: "모임", bitrate_k: 128, played_ms: 0}, go = (x) => handle({kind: "together", data: {...base, ...x}}), txt = (id) => els[id].textContent, btns = () => ["tb-resend", "tb-handoff"].map((i) => !els[i].hidden).join();
  vm.runInContext("toast = globalThis.say", Object.assign(ctx, {say: (t) => said.push(t)})); els.toasts = {children: []}; side.scrollHeight = side.clientHeight = 500; sh.classList.remove("side-rail");
  go({phase: "live"}); assert(txt("tb-title") === "내 PC에서 송출 중" && txt("tb-where") === "모임" && txt("tb-msg") === "" && btns() === "false,true" && txt("tb-how").includes("128kbps") && !sh.classList.contains("side-low"));
  go({phase: "queued", queue_pos: 3}); assert(txt("tb-where") === "모임 · 대기열 3번째" && btns() === "false,false" && txt("tb-stop") === "서버 재생 끝내기"); S.snap.features = ["take_back"]; go({phase: "queued", queue_pos: 1}); assert(txt("tb-stop") === "내 차례 빼기", "기다리는 중에는 차례만 뺌"); go({phase: "live"}); assert(txt("tb-stop") === "서버 재생 끝내기"); S.snap.features = []; go({phase: "paused"}); assert(btns() === "false,true"); go({phase: "live", message: "올리는 중"}); assert(txt("tb-msg") === "올리는 중");
  go({phase: "karly", can_resend: true, message: "이어서 틀고 있어요"}); assert(btns() === "true,false" && txt("tb-msg") === "이어서 틀고 있어요" && !said.length, "칸이 보이면 알림은 없음");
  side.scrollHeight = 700; go({phase: "live", message: "올리는 중"}); assert(sh.classList.contains("side-low") && !said.length, "낮은 창: 단추로 줄이고, 평소 글은 알리지 않음"); go({phase: "error", can_resend: true, reason: "끊겼어요"}); go({phase: "error", can_resend: true, reason: "끊겼어요"}); assert(said.join() === "끊겼어요" && els["share-pill"].title.includes("연결이 끊겼어요"));
  handle({kind: "together", data: {}}); assert(els["share-box"].hidden && els["share-pill"].hidden && !sh.classList.contains("sharing") && !sh.classList.contains("side-low")); go({phase: "error", can_resend: true, reason: "끊겼어요"}); assert(said.length === 2, "다시 공유하다 끊기면 또 알림"); handle({kind: "together", data: {}});
  const html = require("./page.js")("index.html"), box = html.slice(html.indexOf('id="share-box"'), html.indexOf("</details>", html.indexOf('id="share-box"'))); assert(!html.includes('id="together-bar"') && !html.includes('id="party-bar"') && html.indexOf('id="share-box"') < html.indexOf("</nav>")); for (const a of ["resend", "handoff", "stop_together"]) assert(html.split(`data-act="${a}"`).length === 2 && box.includes(`data-act="${a}"`), a); }
// ---- 고른 사람과 같이 듣는 동안도 같은 자리에: 만든 사람과 듣는 사람, 서버 송출에서 넘어갈 때
{ const said = [], sh = document.getElementById("shell"), side = document.getElementById("side-list"), p = (x) => handle({kind: "party", data: {role: "host", online: true, host: {name: "하늘"}, members: [], invites: [], asks: [], note: "", ...x}}), txt = (id) => els[id].textContent, end = () => handle({kind: "party", data: {role: null, online: true}});
  vm.runInContext("toast = globalThis.say", Object.assign(ctx, {say: (t) => said.push(t)})); els.toasts = {children: []}; side.scrollHeight = side.clientHeight = 500; sh.classList.remove("side-rail"); S.snap.party = null;
  p({members: [{user_id: "2", name: "가", state: "invited"}]}); assert(!els["party-box"].hidden && !els["share-pill"].hidden && els["share-box"].hidden && sh.classList.contains("sharing") && txt("pb-title") === "초대를 보냈어요" && !els["pb-more"].hidden && txt("pb-end") === "같이 듣기 끝내기");
  p({members: [{user_id: "2", name: "가", state: "in", report: "ready"}]}); assert(txt("pb-title") === "1명과 같이 듣는 중" && txt("sp-text") === txt("pb-title") && txt("pb-msg") === "");
  p({role: "guest", song: track}); assert(txt("pb-title") === "하늘님과 같이 듣는 중" && els["pb-more"].hidden && txt("pb-end") === "나가기" && txt("pb-how-text").includes("만든 사람"));
  sh.classList.add("side-rail"); p({role: "guest", song: track, note: "곡을 기다리는 중이에요."}); assert(!said.length && txt("pb-msg").includes("기다리는"), "늘 있는 글은 알리지 않음"); p({role: "guest", song: track, me_paused: true}); p({role: "guest", song: track, me_paused: true}); assert(said.length === 1 && said[0].includes("나만 멈췄어요"), "접혀 있으면 한 번 알림"); p({role: "guest", song: track, online: false}); assert(said.length === 2 && els["sp-dot"].className.includes("bad")); sh.classList.remove("side-rail");
  handle({kind: "together", data: {guild_id: "1", guild_name: "모임", phase: "live"}}); assert(!els["party-box"].hidden && !els["share-box"].hidden && txt("sp-text") === txt("pb-title"), "넘어가는 사이 둘 다 있으면 버튼도 둘 다"); end(); assert(els["party-box"].hidden && !els["share-box"].hidden && txt("sp-text") === "내 PC에서 송출 중" && !els["share-pill"].hidden);
  p({}); handle({kind: "together", data: {}}); assert(!els["party-box"].hidden && els["share-box"].hidden && sh.classList.contains("sharing") && txt("sp-text") === "초대를 보냈어요"); end(); assert(els["share-pill"].hidden && !sh.classList.contains("sharing")); S.snap.party = null; }
// ---- 가사를 크게: 넘치는 줄만 줄이고, 보통 크기보다 작아지지는 않음
{ const fits = []; const p = {style: {setProperty: (k, v) => fits.push(v)}, clientWidth: 300, scrollWidth: 0}; S.ls = 1.45; for (const w of [200, 360, 900]) { p.scrollWidth = w; fits.length = 0; T.fitLine(p); assert(w <= 300 ? fits.join() === "1" : fits[1] >= 1 / 1.45 && fits[1] <= 300 / w + 1e-9 || fits[1] === 1 / 1.45, `가사 ${w}`); } S.ls = 1; }
// ---- 재생바는 가운데 칸 밖에 하나만, 단추 순서는 섞기, 이전, 재생, 다음, 반복. 움직임 끄기와 네모 커버에서는 도는 것이 없음
{ const html = require("./page.js")("index.html"), css = fs.readFileSync(path.join(__dirname, "../karly_app/ui/app.css"), "utf8"), bar = html.slice(html.indexOf('id="player"'), html.indexOf("<!-- 맨 아래 소식 줄"));
  assert.deepStrictEqual([...bar.matchAll(/data-act="(\w+)"/g)].map((m) => m[1]), ["fav", "shuffle", "prev", "toggle", "next", "repeat", "mute", "outputs", "open_share", "more"]); for (const id of ["seek", "play-btn", "volume", "repeat-tag"]) assert(html.split(`id="${id}"`).length === 2 && bar.includes(`id="${id}"`), id); assert(html.indexOf('id="player"') > html.indexOf("</aside>"));
  assert(/body\.locked \.player\{display:none\}/.test(css) && /data-motion=off\] :is\(\.label,\.eq i\)\{animation:none!important\}/.test(css) && /data-shape=cover\]\) \.label\{animation:none/.test(css));
  for (const [k, vs] of Object.entries(T.TASTE)) assert.deepStrictEqual([...html.matchAll(new RegExp(`data-set="${k}" data-v="(\\w+)"`, "g"))].map((m) => m[1]).sort(), [...vs].sort(), k); }
{ // 왼쪽 메뉴: 막대는 소리가 날 때만, 작은 글은 있을 때만
  const kept = S.snap; S.snap = {...kept, queue: [track], index: 0, together: null}; handle({kind: "together", data: {}}); handle({kind: "player", data: {playing: true, paused: false, position_ms: 0}}); assert(els["nav-eq"].classList.contains("on") && !els["nav-eq"].hidden, "틀면 막대가 움직임");
  handle({kind: "player", data: {playing: true, paused: true, position_ms: 0}}); assert(!els["nav-eq"].classList.contains("on") && !els["nav-eq"].hidden, "멈추면 막대도 멈춤"); handle({kind: "together", data: live}); assert(els["nav-eq"].classList.contains("on"), "공유 중에도"); handle({kind: "together", data: {...live, phase: "paused"}}); assert(!els["nav-eq"].classList.contains("on"), "공유를 멈추면"); handle({kind: "together", data: {}});
  assert([0, 59000, 60000, 3599000, 3600000, 9000000].map(ctx.T.todayText).join() === ",,오늘 1분,오늘 59분,오늘 1시간,오늘 2시간", "오늘 들은 시간"); handle({kind: "queue", data: {queue: [track, track], index: 0, next: [1]}}); assert(els["nav-queue"].textContent === "1곡", "앞으로 나올 곡만");
  { const q = (index, next) => { handle({kind: "queue", data: {queue: [track, track, track, track, track], index, next}}); return els["nav-queue"].textContent; }; assert(q(2, [3, 4]) === "2곡" && q(2, [3, 4, 0, 1, 2]) === "4곡" && q(3, [4, 2, 0]) === "3곡" && q(3, [4, 2, 0, 1, 4]) === "4곡" && q(-1, [0, 1, 2, 3, 4]) === "5곡" && q(4, []) === "", "전체 반복, 섞기, 아직 안 틈, 끝 곡"); }
  handle({kind: "queue", data: {queue: [], index: -1, next: []}}); assert(els["nav-queue"].textContent === "" && els["nav-eq"].hidden, "비면 안 보임"); handle({kind: "tick", data: {player: S.snap.player, together: null, presence: "off", today_ms: 7300000}}); assert(els["nav-mine"].textContent === "오늘 2시간", "오늘");
  // 업데이트: 알아서 받는 동안에는 말없이, 준비되면 한 줄
  const u = (x) => ctx.T.tickerLine({app: {version: "0.1.9", news: ["소식"]}, settings: {}, update: {available: true, latest: "0.2.0", auto: true, ...x}}, false), l = (x) => ctx.T.updateLook({available: true, latest: "0.2.0", auto: true, ...x}, "0.1.9");
  assert(!u({state: "new", quiet: true}).update, "받는 동안 말없이"); assert(u({state: "ready", later: true}).items[0] === "새 업데이트가 준비됐어요. 앱을 껐다 켜면 적용돼요", "준비되면 한 줄"); assert(u({state: "new"}).items[0].includes("나왔어요"), "꺼 두면 전처럼");
  assert(l({state: "ready", later: true}).text === "지금 다시 켜기" && l({state: "ready", later: true}).on && l({state: "ready", later: true}).why.includes("껐다 켜면") && !l({state: "ready"}).why, "버튼"); S.snap = kept; }
// 업데이트 확인을 누름: 묻는 중 → 답. 두 번 눌러도 한 번만 묻고, 업데이트를 시작하지 않음
{ const kept = S.snap, {setTimeout: st, clearTimeout: ct} = ctx, timers = [], asked = [], toasts = []; let reply; vm.runInContext("setTimeout = globalThis.setTimeout", ctx);
  ctx.setTimeout = (f, ms) => { timers.push([f, ms]); return timers.length; }; ctx.call = (m) => { asked.push(m); return new Promise((ok) => { reply = ok; }); }; ctx.toast = (t) => toasts.push(t); vm.runInContext("call = globalThis.call; toast = globalThis.toast", ctx);
  const text = () => els["upd-text"].textContent, tick = async () => { for (let i = 0; i < 8; i++) await null; }, run = (ms) => { for (const t of timers.filter((x) => x[1] === ms)) { timers.splice(timers.indexOf(t), 1); t[0](); } }, press = () => vm.runInContext('ACTIONS.update_now({})', ctx);
  S.snap = {...kept, app: {...kept.app, version: "0.1.10"}}; updH({state: "newest"}); press(); press(); assert(asked.length === 1 && text() === "확인하는 중" && els["upd-btn"].disabled, "묻는 중");
  reply({ok: true, said: "newest"}); await tick(); assert(text() === "확인하는 중", "적어도 0.6초"); run(600); await tick(); assert(text() === "최신 버전이에요" && els["upd-btn"].disabled && els["upd-ver"].textContent === "0.1.10" && !toasts.length, text()); run(3000); assert(text() === "업데이트 확인" && !els["upd-btn"].disabled, "돌아옴");
  press(); updH({state: "new", available: true, latest: "0.1.11", auto: true}); assert(text() === "업데이트 0.1.11" && els["upd-btn"].disabled, "찾자마자 바뀌고 잠깐 안 눌림"); reply({ok: true, said: "new"}); run(600); await tick(); assert(els["upd-btn"].disabled && toasts.length === 1); run(800); assert(!els["upd-btn"].disabled && asked.length === 2, "그다음 눌림");
  updH({state: "newest"}); press(); reply({ok: true, said: "later", message: "조금 뒤에"}); run(600); await tick(); assert(toasts[1] === "조금 뒤에" && text() === "업데이트 확인", "너무 자주");
  press(); updH({state: "unknown", reason: "인터넷이 안 되는 것 같아요."}); assert(text() === "확인하는 중"); reply({ok: true, said: "unknown"}); run(600); await tick(); assert(text() === "업데이트 다시 확인" && els["upd-why"].textContent.includes("인터넷") && toasts.length === 2, "까닭");
  S.snap = kept; ctx.setTimeout = st; }
// 맨 위 줄을 앱이 그릴 때(frame.py): 화면이 색을 알려 주고, 이름은 한 군데만
{ const sent = [], html = document.documentElement, kept = S.snap; ctx.call = async (m, a) => { if (m === "window_bar") sent.push(a); return {ok: true}; }; vm.runInContext("call = globalThis.call", ctx);
  const tell = async (on, x = {}) => { S.snap = {...kept, app: {...kept.app, bar: on}, settings: {bg_mode: "default", own_bar: true, ...x}}; T.applyLook(); await null; };
  await tell(null); assert(!sent.length && !html.classList.contains("own-bar"), "창이 없으면 말없이"); await tell(false); assert(sent.length === 1 && !html.classList.contains("own-bar"), "꺼 두어도 색은 알려 줌(작은 플레이어와 메뉴)");
  await tell(true); assert(html.classList.contains("own-bar") && JSON.stringify(sent[0]).includes("#0a0a0d") && sent.length === 1, JSON.stringify(sent)); await tell(true); assert(sent.length === 1, "같은 색을 또 안 보냄");
  await tell(true, {bg_mode: "color", bg_color: "#f3efe4"}); const p = T.palette("#f3efe4"); assert(sent.length === 2 && JSON.stringify(sent[1]).includes(p["--side"]) && JSON.stringify(sent[1]).includes(p["--text"]) && T.contrast(p["--text"], p["--side"]) >= 4.5, "밝은 배경: 줄의 글씨도 읽힘");
  await tell(true, {bg_mode: "image", bg_image: "1"}); assert(JSON.stringify(sent[2]).includes("#121217") && html.classList.contains("over-image"), "사진 배경");
  T.handle({kind: "bar", data: {on: false}}); assert(!html.classList.contains("own-bar") && els["own-bar-why"].hidden === false && els["own-bar-row"].hidden === false, "못 그리면 알려 줌"); S.snap = kept; }
// 디스코드 프로필에 보일지는 처음 한 번만 물어봄
{ const sent = [], box = document.getElementById("presence-ask"), kept = S.snap; vm.runInContext("globalThis.call0=call;call=globalThis.fakeCall", Object.assign(ctx, {fakeCall: async (m, a) => { sent.push([m, a.changes]); return {ok: true}; }})); document.hasFocus = () => true; document.getElementById("discord-tip").hidden = true; box.hidden = true; const one = document.querySelector; let modal = {}; document.querySelector = (q) => q.startsWith(".modal") ? modal : one(q);
  const put = (x) => { S.snap = {...kept, video: null, presence: "ask", player: {...kept.player, playing: true}, settings: {...kept.settings, presence: false, presence_asked: false, ...x.settings}, ...x.top}; T.askPresence(); };
  put({top: {presence: "off"}}); assert(box.hidden, "디스코드가 꺼져 있으면"); put({settings: {presence_asked: true}}); assert(box.hidden, "이미 물어봤으면"); put({top: {player: {...kept.player, playing: false}}}); assert(box.hidden, "곡이 안 나오면"); document.hasFocus = () => false; put({}); assert(box.hidden, "창을 안 보고 있으면"); document.hasFocus = () => true;
  put({}); assert(box.hidden, "다른 창이 떠 있으면"); modal = null;
  put({}); assert(!box.hidden && !sent.length, "물어봄. 답하기 전에는 아무것도 안 바뀜"); S.presAsk -= 6000; T.askPresence(); T.askPresence(); assert.deepStrictEqual(JSON.parse(JSON.stringify(sent)), [["save_settings", {presence_asked: true}]], "보였다고 한 번만 적음"); put({settings: {presence_asked: true}, top: {presence: "off"}}); assert(!box.hidden, "답할 때까지는 그대로 보임");
  T.sayPresence(false); assert(box.hidden && sent.at(-1)[1].presence === false); put({}); assert(box.hidden, "답한 뒤에는 다시 안 물음"); vm.runInContext("call=globalThis.call0", ctx); S.snap = kept; S.presAsk = 0; S.presDone = S.presTold = false; document.querySelector = one; }
console.log("화면 시험 통과");
})().catch((e) => { console.error(e); process.exit(1); });
{ // 대기열 순서 바꾸기: 화면의 몇 번째 줄 → 앱에 말할 자리. 숨어 있는 지금 곡(x)은 건너뜀
  const {nextSpots, dropSpot, dropRow} = ctx.T, put = (next, index, from, to) => { const sp = nextSpots({queue: Array(9).fill({}), next, index}), l = [...next], [x] = l.splice(sp[from], 1); l.splice(dropSpot(sp, from, to), 0, x); return l.filter((i) => i !== index).join(""); };
  assert(put([1, 2, 3], 0, 0, 2) === "231" && put([1, 2, 3], 0, 2, 0) === "312" && put([1, 2, 3], 0, 1, 1) === "123");
  for (const next of [[3, 4, 0, 1, 2], [3, 4, 1, 2, 0, 4, 3]]) { const shown = next.filter((i) => i !== 2); for (let a = 0; a < shown.length; a++) for (let b = 0; b < shown.length; b++) { const w = [...shown], [x] = w.splice(a, 1); w.splice(b, 0, x); assert(put(next, 2, a, b) === w.join(""), [next, a, b]); } }
  const rows = [[0, 48], [50, 98], [100, 148]]; assert([-20, 10, 60, 80, 130, 900].map((y) => dropRow(rows, y, 0)).join() === "0,0,0,1,2,2" && [-20, 10, 30, 80, 130].map((y) => dropRow(rows, y, 2)).join() === "0,0,1,2,2");
}
console.log("대기열 순서 바꾸기 시험 통과");
{ // 커버 빛: 어떤 색 커버든 가장 흐린 글이 4.5 이상. 지금도 잘 읽히던 색(주황, 살구, 하늘, 흰색)은 그대로
  const {glowPixels,spreadGlow, contrast} = ctx.T, hex = (c) => "#" + c.map((v) => Math.round(v).toString(16).padStart(2, "0")).join(""), glow = (c) => { const px = new Uint8ClampedArray(16 * 10 * 4); for (let i = 0; i < px.length; i += 4) px.set([...c, 255], i); glowPixels(px, 16, 10); return [...px.slice(280, 283)]; };
  for (let r = 0; r < 256; r += 51) for (let g = 0; g < 256; g += 51) for (let b = 0; b < 256; b += 51) assert(contrast("#a6a3b3", hex(glow([r, g, b]))) >= 4.5, [r, g, b]);
  for (const [c, want] of [[[255, 120, 0], "95,45,0"], [[230, 150, 120], "73,47,38"], [[90, 160, 220], "31,56,77"], [[255, 255, 255], "52,52,52"]]) assert(glow(c).join() === want, [c, glow(c)]);
}
console.log("커버 빛 시험 통과");
