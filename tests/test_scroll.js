// 스크롤 막대: 자리 셈, 두 화면이 모두 쓰는지, 옛 막대 모양이 남지 않았는지. 그리기와 끌기는 진짜 창에서 봄
"use strict";
const assert = require("assert"), fs = require("fs"), path = require("path"), ui = path.join(__dirname, "../karly_app/ui"), SB = require(path.join(ui, "scroll.js")), read = (n) => fs.readFileSync(path.join(ui, n), "utf8");
{ const t = SB.thumb(100, 400, 0, 94); assert(t.len === 28 && t.pos === 0, "아주 작아지지 않음"); assert.strictEqual(SB.thumb(100, 400, 300, 94).pos, 66); assert.strictEqual(SB.thumb(100, 400, 999, 94).pos, 66, "끝을 안 넘음"); assert.strictEqual(SB.thumb(100, 400, -50, 94).pos, 0, "당겨져도 안 넘음"); assert.strictEqual(SB.thumb(300, 400, 50, 294).len, 220.5); assert.strictEqual(SB.thumb(100, 100, 0, 94).pos, 0); }
for (const n of ["index.html", "mini.html"]) assert(read(n).includes("/ui/scroll.css") && read(n).includes("/ui/scroll.js"), n);
for (const n of ["app.css", "mini.html"]) assert(!/::-webkit-scrollbar/.test(read(n)), n + ": 막대 모양은 scroll.css 한 곳에서만");
assert(!/position:sticky[^}]*\}/.test((read("app.css").match(/[^}]*\.conn-card\{[^}]*\}/g) || []).join("")), "연결 칸이 메뉴 위에 겹치지 않음");
console.log("스크롤 막대 시험 통과");
