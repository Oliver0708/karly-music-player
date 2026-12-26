// 화면 시험(브라우저 없이): 서버 재생이 끝나면 막대가 사라지고 레코드와 버튼이 내 PC 재생을 따라가는지
const fs = require("fs"), path = require("path"), vm = require("vm"), assert = require("assert");
const els = {};
function mk() {
  const cls = new Set();
  return {hidden: false, textContent: "", className: "", value: "", dataset: {}, style: {setProperty() {}, removeProperty() {}}, children: [], disabled: false,
    classList: {add: (c) => cls.add(c), remove: (c) => cls.delete(c), contains: (c) => cls.has(c), toggle: (c, on) => { on = on ?? !cls.has(c); on ? cls.add(c) : cls.delete(c); return on; }},
    append() {}, replaceChildren() {}, remove() {}, on: {}, addEventListener(k, f) { this.on[k] = f; }, setAttribute(k, v) { this[k] = v; }, getAttribute() { return null; }, removeAttribute() {}, querySelector: () => mk(), querySelectorAll: () => [], focus() {}, scrollTo() {}};
}
const document = {getElementById: (id) => els[id] ??= mk(), createElement: mk, createTextNode: (t) => t, addEventListener() {}, querySelectorAll: () => [], querySelector: () => mk(), body: mk(), documentElement: mk()};
const ctx = {document, location: {search: "", host: "x"}, URLSearchParams, WebSocket: function () {}, setTimeout: () => 0, setInterval: () => 0, clearTimeout() {}, fetch: async () => ({json: async () => ({})}), window: {innerWidth: 1200, addEventListener() {}, matchMedia: () => ({matches: false, addEventListener() {}})}, addEventListener() {}, console, navigator: {}};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(__dirname, "../karly_app/ui/app.js"), "utf8") + "\n;globalThis.T={S,handle,renderTogether,renderNow,palette,contrast,shadeFor,panels,nowShape,recordSize,grow,nextShape,hasBars,tickerLine,gateChange,glowPixels,nextUp,drawNext,lyricAt,songPos,renderMore,emojiCodes,expandEmojis,addEmoji,renderProgress,endSeek,updateLook,renderUpdate,queueParts,canShare,refreshShareState,COVERS,coverKey,coverAsk,wantCover,sendCovers,gotCovers,nowState,renderQueueNow,sizeText,closeTrays,sendRoom,pickSpeed,lockLook,graceText,upSnap,upHeight,splitShape,lyricRoom,fitAuto};", ctx);
const {S, handle} = ctx.T, spin = () => els.cover.classList.contains("spin");
const track = {id: "1", title: "곡", artist: "가수", duration_ms: 100000, badges: []};
const live = {guild_id: "1", guild_name: "서버", phase: "live", played_ms: 5000, bitrate_k: 96};
S.snap = {queue: [track], index: 0, player: {playing: false, paused: false, position_ms: 0}, together: null, conn: {state: "online"}, me: {}, settings: {}, chat: {messages: [], listeners: [], emojis: []}, guilds: [], update: {}, presence: "off"};
handle({kind: "together", data: live});
assert(!els["together-bar"].hidden && spin(), "공유 중");
S.snap.features = ["take_back"]; handle({kind: "together", data: {...live, phase: "queued", queue_pos: 1}});
assert(els["tb-stop"].textContent === "내 차례 빼기", "기다리는 중에는 차례만 뺌"); handle({kind: "together", data: live});
assert(els["tb-stop"].textContent === "서버 재생 끝내기", "보내는 중에는 전처럼"); S.snap.features = []; handle({kind: "together", data: {...live, phase: "queued"}});
assert(els["tb-stop"].textContent === "서버 재생 끝내기", "옛 접속구면 전처럼"); handle({kind: "together", data: live});
handle({kind: "together", data: {}});                                    // 끝나면 파이썬이 빈 값을 보냄
assert(els["together-bar"].hidden, "막대가 사라져야 함");
handle({kind: "player", data: {playing: true, paused: false, position_ms: 5000}});
assert(spin() && els["np-eyebrow"].textContent === "NOW PLAYING", "내 PC 재생이면 레코드가 돎");
handle({kind: "together", data: live});
handle({kind: "tick", data: {player: {playing: true, paused: false, position_ms: 6000}, together: null, presence: "off"}});
assert(els["together-bar"].hidden && els["np-eyebrow"].textContent === "NOW PLAYING", "알림을 놓쳐도 1초 안에 맞춰짐");

// ---- 배경 색: 어떤 색을 골라도 글씨가 읽히는지(대비 4.5)
const T = ctx.T; let worst = 99;
for (let r = 0; r < 256; r += 51) for (let g = 0; g < 256; g += 51) for (let b = 0; b < 256; b += 51) {
  const bg = "#" + [r, g, b].map((v) => v.toString(16).padStart(2, "0")).join(""), p = T.palette(bg);
  for (const under of ["--bg", "--side", "--card", "--field"]) for (const ink of ["--text", "--sub", "--muted", "--dim", "--accent-text", "--link"]) worst = Math.min(worst, T.contrast(p[ink], p[under]));
  assert(T.contrast(p["--accent"], bg) >= 1.7 && T.contrast(p["--accent"], p["--accent-ink"]) > 4, `${bg} 재생 버튼`);
}
assert(worst >= 4.5, `글씨 대비 ${worst}`);
// 사진: 가장 밝은 데(255)와 어두운 데 모두 막을 덮은 뒤 흐린 글씨(#c4c1d0)가 읽힘
for (let v = 0; v <= 255; v += 15) { const a = T.shadeFor(v), c = Math.round(14 * a + v * (1 - a)).toString(16).padStart(2, "0"); assert(T.contrast("#c4c1d0", `#${c}${c}${c}`) >= 4.5, `사진 밝기 ${v}`); }
// ---- 커버 색 번짐도 글씨가 읽히는 밝기까지만
const px = new Uint8ClampedArray(64 * 40 * 4).fill(255); T.glowPixels(px, 64, 40);
for (let i = 0; i < px.length; i += 4) assert(px[i] <= 56, "번짐이 너무 밝음"); assert(px[3] < 60 && px[(18 * 64 + 27) * 4 + 3] > 200, "가운데가 진하고 구석은 옅음");
// ---- 창 접기: 좁으면 오른쪽부터 저절로 접히고, 접어 둔 건 넓어도 그대로
assert.deepStrictEqual({...T.panels(1200, true, true)}, {side: true, aside: true}); assert.deepStrictEqual({...T.panels(900, true, true)}, {side: true, aside: false});
assert.deepStrictEqual({...T.panels(900, false, true)}, {side: false, aside: true}); assert.deepStrictEqual({...T.panels(560, true, true)}, {side: false, aside: false}); assert.deepStrictEqual({...T.panels(2000, false, false)}, {side: false, aside: false});
// ---- 레코드 크기: 늘 72 이상, 큰 창에서 커지고, 있는 자리를 안 넘음
assert(T.recordSize(false, 340, 40, 100) === 72 && T.recordSize(false, 1954, 900, 200, 1.85) === 518 && T.recordSize(false, 600, 200, 100) === 200 && T.recordSize(true, 340, 500, 120) === 272);
assert(T.grow(676, 724) === 1 && T.grow(5000, 5000) === 2 && T.nowShape(500, 364, true).tiny && T.nowShape(500, 800).stack);
// ---- 다음 곡: 자리가 없으면 한 줄, 있으면 카드, 곡이 적으면 적게
assert(T.nextShape(600, 30, 9).line && T.nextShape(600, 200, 0).line); assert.strictEqual(T.nextShape(600, 100, 9).count, 2); assert.strictEqual(T.nextShape(1600, 400, 3).count, 3);
// ---- 플레이어와 다음 곡 사이의 선: 카드가 잘려 보이는 높이는 건너뛰고, 처음 자리에서 시작하면 모양이 안 튐. 위로 끌수록 레코드가 작아지고 아래로 끌수록 커짐
assert.deepStrictEqual([0, 40, 61, 62, 91, 92, 300.4].map(T.upSnap), [32, 32, 32, 92, 92, 92, 300]);
assert(T.upHeight({line: true}, 0) === 32 && T.upHeight({line: false, count: 4, cols: 2}, 144) === 171 && T.upHeight({line: true}, 40) === 52);
for (const [W, H] of [[676, 724], [448, 772], [1300, 1172]]) for (const share of [false, true]) { const a = {W, H, w: W - 72, inner: H - 56, gap: 22, k: T.grow(W, H), rec: 250, up: 120}, at = (up) => T.splitShape(a, up, H - Math.max(0, up - a.up), share);
  const first = at(120); assert(first.cap === 250 && first.k === a.k && first.gap === 22 && JSON.stringify(first.shape) === JSON.stringify(T.nowShape(W, H, share)), "처음 자리"); let last = 1e4;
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
assert(btn("repeat-btn") && btn("shuffle-btn") && els["repeat-one"].hidden && els["repeat-btn"]["aria-pressed"] === "true"); assert.deepStrictEqual([...T.nextUp(S.snap)], [2, 0, 1]);
handle({kind: "queue", data: {queue: three, index: 1, next: [2], repeat: "one", shuffle: false}}); T.drawNext(false, 3, 1); assert(btn("repeat-btn") && !btn("shuffle-btn") && !els["repeat-one"].hidden && els["up-title"].textContent.startsWith("한 곡 반복 중"));
handle({kind: "queue", data: {queue: three, index: 0, next: [1, 2], repeat: "off", shuffle: false}}); T.drawNext(false, 3, 1); assert(!btn("repeat-btn") && els["repeat-one"].hidden && els["up-title"].textContent === "다음 곡");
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
  const html = fs.readFileSync(path.join(__dirname, "../karly_app/ui/index.html"), "utf8"); assert(/<div class="times">.*id="np-note".*<\/div>/.test(html), "알림이 자리를 밀지 않게 재생 시간 줄 안에"); }
// ---- 공유 막대가 떠 있어도 글과 레코드가 가사에 가려지지 않게: 자리가 모자라면 더 낮은 창의 모양으로. 자리가 되면 창 크기대로
{ const m = mk(), v = mk(), info = document.getElementById("np-info"), bar = {offsetHeight: 153}, rest = {id: "rest"}, set = {}, has = (c) => m.classList.contains(c); document.getElementById("player").offsetHeight = 0; m.style.setProperty = () => {}; v.style.setProperty = (k, x) => set[k] = x; v.children = [rest];
  const mainWas = els.main, viewWas = els["view-now"]; els.main = m; els["view-now"] = v; ctx.getComputedStyle = () => ({rowGap: has("short") ? "12px" : "22px", paddingLeft: "36px", paddingRight: "36px", paddingTop: has("short") ? "14px" : "28px", paddingBottom: has("short") ? "10px" : "28px"});
  Object.defineProperty(info, "offsetHeight", {configurable: true, get: () => has("tiny") ? 62 : has("short") ? 104 : has("low") ? 140 : 190}); Object.defineProperty(rest, "offsetHeight", {get: () => has("tiny") ? 170 : has("short") ? 205 : has("low") ? 240 : 290});
  for (const [W, H, b] of [[644, 654, bar], [644, 600, bar], [644, 480, bar], [644, 480, null], [900, 760, bar], [1200, 900, null]]) { m.clientWidth = W; m.clientHeight = H; const a = T.fitAuto(m, v, b, 5), gap = has("short") ? 12 : 22, room = a.inner - rest.offsetHeight - gap - 32 - gap - (b ? b.offsetHeight + gap : 0);
    assert(Math.max(parseFloat(set["--rec"]), info.offsetHeight) <= room, `잘림 ${W}x${H}`); if (!b && H > 800) assert(!has("low") && !has("short")); }
  assert(!has("low")); els.main = mainWas; els["view-now"] = viewWas; delete info.offsetHeight; info.offsetHeight = 0; delete ctx.getComputedStyle; }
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
const ul = (u) => T.updateLook(u, "0.1.7"), upd = (u) => { handle({kind: "update", data: {available: false, required: false, latest: null, download: null, auto: false, reason: "", percent: 0, ...u}}); return els["upd-btn"]; };
S.snap.app = {version: "0.1.7", news: []};
assert(!ul({state: "newest"}).on && ul({state: "newest"}).text === "최신 버전 0.1.7" && !ul({state: "off"}).on && !ul({state: "checking"}).on);
const uk = ul({state: "unknown", reason: "인터넷이 안 되는 것 같아요."}); assert(uk.on && !uk.text.includes("최신") && uk.why.includes("인터넷") && !uk.hot);
assert(upd({state: "newest"}).disabled && els["upd-text"].textContent === "최신 버전 0.1.7" && !els["upd-btn"].classList.contains("hot"));
assert(!upd({state: "new", available: true, latest: "0.2.0", auto: true}).disabled && els["upd-text"].textContent === "업데이트 0.2.0" && els["upd-btn"].classList.contains("hot") && els["tk-get"].textContent === "업데이트" && !els["tk-get"].disabled);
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
const lk = (state, addr, x = {}) => { const l = T.lockLook({state, message: "", ...x}, addr); return ["gate", "login", "update", "again", "out", "addr"].filter((k) => l[k]).join(); };
assert.deepStrictEqual(["checking", "setup", "login", "denied", "offline", "update_required", "gate_outdated"].map((s) => lk(s)), ["", "gate", "login,addr", "again,out,addr", "again,addr", "update,addr", "again,addr"]);
assert(lk("login", true) === "gate" && lk("denied", true) === "gate,out" && T.lockLook({state: "denied", message: "까닭"}).text === "까닭" && T.lockLook({state: "x"}).title);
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
  const p = T.refreshShareState(); assert(els["share-go"].disabled, "확인하는 동안은 꺼 둠"); await p;
  assert(els["share-go"].disabled && els["share-state"].textContent.includes("먼저")); answer = {ok: true}; await T.refreshShareState(true); assert(!els["share-go"].disabled);
  answer = {ok: false, message: "칼리가 다른 음악을 틀고 있어요."}; await T.refreshShareState(true); assert(els["share-go"].disabled);
  els["share-guild"].value = ""; await T.refreshShareState(); assert(els["share-go"].disabled, "서버를 안 고름");
  // 목록 커버: 보이는 것만 한 번씩 묻고, 나중에 온 것도 끼우고, 없으면 색 그대로
  const asks = []; ctx.call = async (m, a) => { asks.push(a.songs.map((s) => s.key)); return {ok: true, names: {aaaaaaaaaaa: "a.jpg"}}; }; vm.runInContext("call = globalThis.call", ctx); S.coverSeen.clear();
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
console.log("화면 시험 통과");
})().catch((e) => { console.error(e); process.exit(1); });
