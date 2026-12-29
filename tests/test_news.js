// 맨 아래 소식 줄: 한 줄씩, 읽을 만큼 두고 넘어감. 누르면 모두 보임. node tests/test_news.js
const assert = require("assert"), d = require("./dom.js")("S,TK,setTicker,newsNext,newsSlide,openNews,tickerLine"), {S, TK, node, timers} = d;
const say = (n) => console.log("ok  ", n), run = () => { const at = timers.findLastIndex((t) => t), [f, ms] = timers[at]; timers[at] = null; f(); return ms; }, line = () => node("tk-line").textContent;
const news = ["짧은 소식", "가".repeat(60), "셋째"]; S.snap = {app: {version: "0.2.4", news}, settings: {}, update: {}};
const l = d.tickerLine(S.snap, false); assert.deepStrictEqual([l.items, l.from, l.update], [news, "0.2.4 소식", false]);
const wide = (w, s = w) => { node("tk-view").clientWidth = node("tk-line").clientWidth = w; node("tk-line").scrollWidth = s; };
wide(0); d.setTicker(l.items, l.from); assert(line() === news[0] && !node("tk-view").disabled);
for (let i = 0; i < 5; i++) run(); assert(line() === news[0] && TK.i === 0); say("잠금 화면처럼 폭이 0인 동안에는 첫 줄에서 기다림");
wide(600); run(); const ms = run(); assert(ms === 4500 && line() === news[1], `${ms}`); say("보이면 7초를 채우고 다음 줄");
wide(600, 1160); run(); const long = run(); assert(long >= 10000 && line() === news[2], `${long}`); say("긴 줄은 읽을 만큼 더");
wide(600); d.setTicker(l.items, l.from); assert(line() === news[2]); say("설정이 바뀌어도 처음으로 안 돌아감"); run(); run(); assert(line() === news[0]); say("끝까지 보면 처음부터");
d.setTicker(["새 버전이 나왔어요"], undefined); assert(line() === "새 버전이 나왔어요" && node("tk-view").disabled && node("tk-from").hidden); run(); run(); assert(line() === "새 버전이 나왔어요"); say("새 버전 알림은 그대로 있음");
d.openNews(); assert(!node("news-modal").hidden && node("news-list").children.length === 3 && node("news-title").textContent === "0.2.4에서 달라진 것"); say("누르면 달라진 것 모두");
console.log("시험 통과");
