// 이모지(ui/emoji.js): 입력 칸의 글자 하나 ↔ 보내는 글, 찾기, 자주 쓴 것, 무엇이 보이는지
const assert = require("assert"), dom = require("./dom.js"), D = dom("S,EMO,expandEmojis,roomList"), {S, EMO, sent, timers} = D; let n = 0; const ok = (name, c, d) => { assert(c, `${name} ${JSON.stringify(d)}`); n++; };
const em = (i, name, more = {}) => ({id: String(10000 + i), name, animated: false, img: `${name}.webp`, ...more}), here = [em(1, "gam_music"), em(2, "gam_best"), em(3, "toast_joy", {animated: true, img: "t.gif", still: "t.webp"})], other = [em(4, "cat_gam"), em(5, "gone", {img: null})];
S.snap = {settings: {emoji_used: "🔥 3.50,<:cat_gam:10004> 2.00,없는것 5,<:left:19999> 9,👍 0.5"}, conn: {state: "online"}, chat: {emojis: here}, rooms: {rooms: [{id: "party", name: "고른 사람", emojis: [], messages: []}, {id: "7", name: "주말 모임", emojis: here, messages: []}, {id: "8", name: "게임방", emojis: other, messages: []}, {id: "9", name: "빈 방", emojis: [], messages: []}]}};
// ---- 글자 하나로 쓰고, 보낼 때만 디스코드 모양으로
const a = EMO.tok(here[0]), b = EMO.tok(here[2]); ok("이모지 하나는 글자 하나, 같은 것은 같은 글자", a.length === 1 && a !== b && EMO.tok({...here[0]}) === a);
ok("보내는 글", EMO.wire(`안녕 ${a}!${b}`) === "안녕 <:gam_music:10001>!<a:toast_joy:10003>"); ok("복사하는 글", EMO.words(`${a}${b}`) === ":gam_music::toast_joy:"); ok("모르는 자리 글자는 버림", EMO.wire("가\uE3FF나") === "가나"); ok("채팅이 보내는 길에서도", D.expandEmojis(`${a} :gam_best: :none:`, here) === "<:gam_music:10001> <:gam_best:10002> :none:");
// ---- 찾기
ok("한글로 켜 놓고 친 것", EMO.typed("ㅎ므") === "gam" && EMO.typed("gam_ㅠㄷㄴㅅ") === "gam_best" && EMO.typed("앵") === "dod"); const find = (q, react) => EMO.search(EMO.groups("7", react).g, q).map((e) => e.name).join();
ok("앞이 맞는 것 먼저, 다른 서버 것도", find("gam") === "gam_music,gam_best,cat_gam", find("gam")); ok("한글로도 같은 것", find("ㅎ므") === find("gam")); ok("기본 이모지는 한글 이름으로", find("박수") === "박수"); ok("없으면 없음", find("zzzz") === "");
// ---- 묶음: 자주 쓴 것, 이 서버, 다른 서버, 기본
let g = EMO.groups("7"); ok("차례", g.g.map((x) => x.id).join() === "u,7,8,b" && !g.none, g.g.map((x) => x.id)); ok("자주 쓴 것: 점수 차례, 지금 없는 것과 모르는 글은 안 보임", g.g[0].items.map((e) => e.name).join() === "불,cat_gam,좋아요", g.g[0].items.map((e) => e.name)); ok("그림이 없는 이모지는 안 보임", g.g[2].items.length === 1 && g.g[2].items[0].from === "게임방");
g = EMO.groups("7", true); ok("남기기: 바로 남기기 여섯이 맨 위, 다른 기본 이모지는 없음", g.g[0].id === "q" && g.g[0].items.length === 6 && !g.g.some((x) => x.id === "b") && !g.g[1].items.some((e) => e.u === "🔥")); g = EMO.groups("9"); ok("이모지 없는 서버도 다른 서버와 기본은 보임", g.none && g.g.map((x) => x.id).join() === "u,7,8,b"); ok("고른 사람끼리의 방", !EMO.groups("party").none); ok("옛 채팅", EMO.groups(null).g.map((x) => x.id).join() === "u,chat,b");
// ---- 쓰면 점수가 오르고, 조금 뒤 한 번만 저장
EMO.use(here[1]); EMO.use({u: "👍", name: "좋아요"}); const save = timers.filter(Boolean).pop(); save[0](); const last = sent.filter(([m]) => m === "save_settings").pop()[1].changes.emoji_used; ok("저장하는 글", /^<:left:19999> 8\.47,🔥 3\.29,<:cat_gam:10004> 1\.88,👍 1\.47,<:gam_best:10002> 0\.97$/.test(last), last); ok("다시 읽어도 같음", EMO.readUsed(last).length === 5);
for (let i = 0; i < 90; i++) EMO.use(em(100 + i, `x${i}`)); timers.filter(Boolean).pop()[0](); ok("60개까지, 설정이 받는 길이 안", (() => { const t = sent.filter(([m]) => m === "save_settings").pop()[1].changes.emoji_used; return t.split(",").length === 60 && t.length < 6000; })());
// ---- 이모지만 보낸 글
for (const [t, want] of [["<:a1:10001>", 1], ["<:a1:10001> <a:b1:10002>\n<:a1:10001>", 3], ["👍", 1], ["❤️🎉 <:a1:10001>", 3], ["👨‍👩‍👧", 1], ["🇰🇷", 1], ["좋아 👍", 0], ["12", 0], ["", 0]]) ok(`이모지만 ${t}`, EMO.only(t) === want, [t, EMO.only(t)]);
console.log(`이모지 시험 ${n}개 통과`);
