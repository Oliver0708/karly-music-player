// 움직임(ui/motion.js): 켜고 끔, 하나만 끔, 오류가 나면 그것만 꺼짐, 창이 숨으면 끝남, 켜나 끄나 하는 일이 같음
const assert = require("assert"), dom = require("./dom.js"); let raf = [], anims = [], motion = "normal", reduce = false, clock = 0, angle = 0;
class Element {} ; const run = (kid) => { for (const a of anims.splice(0)) if (!a.dead) { a.dead = true; a.onfinish?.(); } };
const more = {Element, requestAnimationFrame: (f) => raf.push(f), cancelAnimationFrame(n) { raf[n - 1] = null; }, performance: {now: () => clock}, getComputedStyle: () => ({rotate: `${angle}deg`, display: "block", fontSize: "14px", rowGap: "0", getPropertyValue: () => "1"}), devicePixelRatio: 1,
  window: {matchMedia: () => ({get matches() { return reduce; }, addEventListener() {}})}};
Element.prototype.animate = () => {};
const D = dom("S,MO,handle,countTo,setView,placeOf,renderNow", more), {S, MO, Node, ctx, sent, timers, node} = D, doc = ctx.document; doc.documentElement ||= new Node("html"); doc.documentElement.dataset.motion = "normal";
Node.prototype.animate = function (fr, o) { const a = {node: this, fr, o, currentTime: 0, cancel() { this.dead = true; }}; anims.push(a); return a; };
const add = Node.prototype.append; Node.prototype.append = function (...k) { add.apply(this, k.filter((c) => c != null).map((c) => (typeof c === "string" ? doc.createTextNode(c) : c))); };
Object.defineProperties(Node.prototype, {offsetTop: {get() { return this.up ? this.up.kids.indexOf(this) * 50 : 0; }}, offsetHeight: {get() { return 48; }}, offsetWidth: {get() { return 600; }}, offsetLeft: {get() { return 0; }}, offsetParent: {get() { return this.up; }}, clientHeight: {get() { return 600; }}, scrollHeight: {get() { return 600; }}});
S.snap = {settings: {motion_off: ""}, queue: [], next: [], player: {}, order: 1}; const set = (m, off = "") => { doc.documentElement.dataset.motion = m; S.snap.settings.motion_off = off; };
let n = 0; const ok = (name, c) => { assert(c, name); n++; };

ok("이름이 서른여섯, 서로 다름", MO.NAMES.length === 36 && new Set(MO.NAMES).size === 36);
ok("켜짐", MO.NAMES.every((x) => MO.on(x)) && MO.level() === 1); set("more"); ok("많이", MO.level() === 2); set("off"); ok("끄면 모두 꺼짐", MO.NAMES.every((x) => !MO.on(x) && !MO.has(x))); set("normal", " heart, btn"); ok("이름으로 하나만", !MO.on("heart") && !MO.on("btn") && MO.on("play") && !MO.has("heart"));
set("normal"); reduce = true; ok("움직임 줄이기가 이김", MO.NAMES.every((x) => !MO.on(x))); reduce = false; doc.hidden = true; ok("창이 숨으면 안 움직이되 모양은 그대로", !MO.on("rec") && MO.has("rec")); doc.hidden = false;

// 스프링: 도중에 불러도 그 자리에서 이어지고 끝에는 정확히 그 값
const b = new Node("div"), m = MO.mv(b, "translate"); m.to([100, 0], {r: .4}); const a1 = anims.at(-1); ok("처음과 끝", a1.fr.translate[0] === "0.00px 0.00px" && a1.fr.translate.at(-1) === "100.00px 0.00px" && b.style.translate === "100.00px 0.00px"); a1.currentTime = 100; const [[x, v]] = m.now(); ok("도중의 자리와 빠르기", x > 5 && x < 95 && v > 0);
m.to(0); const a2 = anims.at(-1); ok("이어서 감", a1.dead && Math.abs(parseFloat(a2.fr.translate[0]) - x) < .01 && a2.fr.translate.at(-1) === "0.00px 0.00px" && b.style.translate === ""); run(); ok("끝나면 아무것도 안 남음", MO.live.size === 0);
let done = 0; m.to([50, 0], {done: () => done++}); MO.after(500, () => done++); MO.settle(); ok("바로 끝내기: 끝에 할 일은 다 함", done === 2 && MO.live.size === 0 && MO.clocks.size === 0); set("off"); m.to([9, 0], {done: () => done++}); ok("꺼져 있으면 바로 그 자리에", done === 3 && b.style.translate === "9.00px 0.00px" && MO.live.size === 0); m.set(0); set("normal");

// 숫자: 글은 처음부터 새 글
const t = new Node("span"); t.textContent = "1:59"; D.countTo(t, "2:00", true); ok("숫자", t.textContent === "2:00" && t.kids.length > 1); run(); run(); ok("끝나면 글자만", t.textContent === "2:00" && !t.kids.length); set("off"); D.countTo(t, "2:01", true); ok("꺼도 같음", t.textContent === "2:01"); set("normal");

// 오류 하나: 그것만 꺼지고 앱은 계속, 기록에 한 줄
sent.length = 0; ok("오류를 삼킴", MO.play("vol", () => { throw Error("시험"); }) === false); ok("그것만 꺼짐", !MO.on("vol") && !MO.has("vol") && MO.on("play") && sent.filter((s) => s[0] === "motion_broke").length === 1 && sent.at(-1)[1].name === "vol"); ok("뒤에 난 오류도", (() => { MO.play("badge", () => MO.after(10, () => { throw Error("뒤"); })); timers.at(-1)[0](); return !MO.on("badge") && MO.on("copy"); })());

// 대기열을 끄는 그림: 비켜 주는 줄은 끌던 줄의 높이만큼, 놓으면 모두 제자리
const list = node("queue-list"), row = (i) => { const li = new Node("li"); li.dataset.at = String(i); const g = new Node("button"); g.className = "q-grip"; g.dataset.id = `s${i}`; li.append(g); return li; }; list.replaceChildren(...[0, 1, 2, 3, 4].map(row)); const R = [...list.kids], d = {li: R[1], from: 1, to: 1, y0: 60, y: 60, line: new Node("div")};
MO.play("queue", () => MO.Q.start(d)); d.to = 3; d.y = 160; MO.play("queue", () => MO.Q.show(d)); ok("비켜 줌", R[2].style.translate === "0.00px -50.00px" && R[3].style.translate === "0.00px -50.00px" && !R[4].style.translate && !R[0].style.translate && R[1].classList.contains("lift")); d.to = 0; MO.play("queue", () => MO.Q.show(d)); ok("돌아가며 반대로", !R[2].style.translate && !R[3].style.translate && R[0].style.translate === "0.00px 50.00px");
MO.play("queue", () => MO.Q.end(d, false)); run(); MO.settle(); ok("그만두면 제자리", R.every((li) => !li.style.translate && !li.classList.contains("lift")) && MO.live.size === 0);
MO.play("queue", () => MO.Q.start(d)); d.to = 4; d.y = 300; MO.play("queue", () => MO.Q.show(d)); MO.play("queue", () => { throw Error("끄는 중"); }); ok("끄는 중에 오류가 나도 줄이 안 남아 있음", R.every((li) => !li.style.translate && !li.classList.contains("lift")) && !MO.on("queue")); MO.settle();
// 커버가 재생바로 갈 때: 거기 있던 작은 커버는 그대로 있다가 살짝 눌림. 목록의 줄로 갈 때와 도중에 그만둘 때도 남는 것 없음
{ const bar = node("bar-cover"), at = {x: 5, y: 5, w: 160}, body = doc.body, flying = () => body.kids.filter((k) => k.classList.contains("flyx")).length, due = () => { for (const [i, t] of timers.entries()) if (t) { timers[i] = null; t[0](); } }; S.view = "find"; timers.length = 0;
  MO.play("cover", () => MO.arrive({src: "a.jpg", from: at, round: true}, "find")); ok("날아가는 동안 작은 커버가 보임", flying() === 1 && bar.style.opacity !== 0 && !MO.bad.has("cover")); due(); const push = anims.at(-1); ok("닿으면 눌렸다 돌아옴", !flying() && push.node === bar && push.fr.scale.some((x) => parseFloat(x) < .96) && push.fr.scale.at(-1) === "1.0000 1.0000" && !bar.style.scale); run(); ok("끝나면 남는 것 없음", !MO.live.size);
  MO.play("cover", () => MO.arrive({src: "a.jpg", from: at, round: true}, "find")); MO.flyOff(); const c = anims.length; due(); ok("도중에 다른 화면으로 가면 안 눌림", !flying() && anims.length === c); MO.settle(); }
// 곡이 바뀔 때 새 커버를 덮은 옛 커버: 날아오던 것이 못 닿아도, 화면을 옮겨도, 다른 화면에서 곡을 또 바꿔도 안 남음(0.2.3에서는 남았다가 되살아났음)
{ const l = node("cover-label"), all = doc.querySelectorAll, was = () => l.kids.filter((k) => k.classList.contains("was")); if (!l.up) doc.body.append(l); doc.querySelectorAll = (s) => s.includes("#cover-label .was") ? was() : all.call(doc, s);
  const x = () => ({dir: 1, title: "앞 곡", artist: "", src: "old.jpg", card: {x: 9, y: 9, w: 40}, up: new Map(), box: {t: 0, a: 0, h: 0}}), go = () => { S.view = "now"; MO.SONG.light = false; MO.play("song", () => MO.song(x(), {id: "n", cover: "new.jpg"})); };
  go(); ok("날아오는 동안에는 덮고 있음", was().length === 1 && !MO.bad.has("song")); MO.flyOff(); ok("도중에 끊겨도 걷힘", !was().length);
  go(); MO.leave("queue", "now"); ok("다른 화면으로 가면 걷힘", !was().length); go(); const kid = was()[0]; MO.play("cover", () => MO.arrive({src: "new.jpg", from: {x: 5, y: 5, w: 40}, round: true}, "now")); ok("돌아올 때 되살아나지 않음", !l.kids.includes(kid)); MO.settle();
  const kin = new Node("img"); l.append(kin); MO.play("cover", () => MO.arrive({src: "new.jpg", from: {x: 5, y: 5, w: 40}, round: true}, "now")); ok("날아오는 동안 아래 그림은 숨음", kin.style.opacity === 0); go(); ok("돌아오다가 곡이 바뀌어도 커버가 숨은 채로 안 남음", kin.style.opacity === ""); MO.settle();
  const flying = () => doc.body.kids.some((k) => k.classList.contains("flyx")); MO.flyOff(); S.peek = "aside"; go(); ok("채팅이 덮고 있으면 안 날리고 겹쳐 바꾸기만", !flying() && was().length === 1 && !MO.bad.has("song")); MO.settle(); ok("그래도 옛 커버는 걷힘", !was().length);
  MO.play("cover", () => MO.arrive({src: "new.jpg", from: {x: 5, y: 5, w: 40}, round: true}, "now")); ok("탭을 옮길 때도", !flying() && kin.style.opacity === "" && l.style.opacity !== 0 && !MO.bad.has("cover")); S.peek = null; kin.remove(); MO.settle();
  const late = new Node("img"); late.className = "was"; l.append(late); S.view = "queue"; S.songId = "a"; const t = {id: "b", title: "대기열에서 튼 곡", artist: "", kind: "file"}; const q = S.snap.queue; S.snap.queue = [t]; S.snap.index = 0; D.renderNow(); S.snap.queue = q; S.snap.index = -1; S.songId = undefined; ok("대기열에서 바로 튼 곡에도 안 남음", !was().length); doc.querySelectorAll = all; MO.settle(); anims.length = 0; }
// 레코드: 창이 잠깐 가려졌다 다시 보이면 이어서 돎(그 사이에 바뀐 것이 하나도 없어도). 브라우저가 멈춰 버려도 다음 소식에 다시
{ const label = node("cover-label"), turning = () => anims.filter((a) => a.o.iterations === Infinity && !a.dead && a.node === label).length; S.view = "now"; S.snap.settings.now_shape = "record"; anims.length = 0; MO.deck({on: true, id: "a", speed: 1}); ok("틀면 돎", turning() === 1 && !MO.bad.has("rec"));
  for (let i = 0; i < 5; i++) { anims.filter((a) => !a.dead).at(-1).currentTime = 700; doc.hidden = true; MO.settle(); ok("가려지면 안 돎", turning() === 0); const th = parseFloat(label.style.rotate); doc.hidden = false; MO.deck(); ok("다시 보이면 그 각도에서 이어 돎", turning() === 1 && Math.abs(parseFloat(label.style.rotate) - th) < .01); }
  const a = anims.filter((a) => !a.dead && a.o.iterations === Infinity)[0]; a.dead = true; a.oncancel(); MO.line(.3, 200000); ok("멈춰 버려도 1초 안에 다시", turning() === 1); MO.line(.31, 200000); ok("하나만 돎", turning() === 1); MO.deck({on: false}); run(); ok("멈추면 안 돎", turning() === 0); MO.settle(); }
// 돌아간 라벨의 둘러싼 네모는 진짜보다 큼: 날아가는 커버는 라벨의 진짜 크기로 앉음
for (angle of [0, 30, 45, 80, 200, 315]) { const l = node("cover-label"), t = angle * Math.PI / 180, box = 164 * (Math.abs(Math.cos(t)) + Math.abs(Math.sin(t))); l.getBoundingClientRect = () => ({left: 0, top: 0, width: box, height: box}); if (!l.up) doc.body.append(l); S.view = "now"; MO.play("cover", () => MO.arrive({src: "a.jpg", from: {x: 5, y: 5, w: 40}, round: false}, "now"));
  const c = doc.body.kids.at(-1).kids[0].kids[0], end = parseFloat(c.style.width) * parseFloat(c.style.scale || 1); ok(`판이 ${angle}도일 때 커버가 앉는 크기`, c.classList.contains("fly") && Math.abs(end - 164) < .5); MO.flyOff(); MO.settle(); } angle = 0;
console.log(`움직임 시험 ${n}개 통과`);
