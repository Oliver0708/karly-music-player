// 설정 > 내 테마: 설정을 열자마자 저장한 테마가 보이는지(0.2.8까지는 설정을 하나 바꿔야 보였음). node tests/test_themes_ui.js
const assert = require("assert"), vm = require("vm"), D = require("./dom.js")("S,handle,setView"), {S, node} = D; vm.runInContext(require("./page.js")("themes.js"), D.ctx);
const names = () => node("themes").querySelectorAll("b").map((b) => b.textContent).filter(Boolean), look = {bg: "default", accent: "", shape: "record", fine: {}}, T = (id, name) => ({id, name, look});
S.snap = {settings: {theme: "a", chat_side: "right"}, themes: [T("a", "밤"), T("b", "비 오는 날")], conn: {}, features: [], access: null, queue: [], player: {}}; S.view = "now";
D.handle({kind: "themes", data: S.snap.themes}); assert.deepEqual(names(), []); console.log("ok  ", "설정을 안 보는 동안에는 안 그림");
D.setView("settings"); assert.deepEqual(names(), ["처음 모양", "밤", "비 오는 날", "지금 모습 저장"]); console.log("ok  ", "설정을 열자마자 내 테마가 보임");
D.setView("now"); D.handle({kind: "themes", data: [T("c", "새 테마")]}); D.setView("settings"); assert.deepEqual(names(), ["처음 모양", "새 테마", "지금 모습 저장"]); console.log("ok  ", "다른 화면에 있는 동안 바뀐 것도 열면 보임");
for (let i = 0; i < 200; i++) D.setView(i % 3 ? "settings" : "now"); assert.equal(names().length, 3); console.log("ok  ", "빠르게 오가도 한 벌만");
