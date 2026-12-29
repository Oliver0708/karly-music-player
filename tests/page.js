// 화면 파일을 앱이 내보내는 모습(이름을 끼운 것)으로 읽음. karly_app/names.py의 fit과 같은 일
const fs = require("fs"), path = require("path"), UI = path.join(__dirname, "../karly_app/ui"), N = JSON.parse(fs.readFileSync(path.join(UI, "../name.json"), "utf8"));
const c = N.short.charCodeAt(N.short.length - 1), end = c >= 0xAC00 && c <= 0xD7A3 ? (c - 0xAC00) % 28 : 0;
const PAIRS = [["이에요", "예요"], ["으로", "로"], ["을", "를"], ["은", "는"], ["이", "가"], ["과", "와"]];
const read = (f) => fs.readFileSync(path.join(UI, f), "utf8");
module.exports = (f) => (f === "app.js" ? read("emoji.js") + "\n" : "").concat(read(f)).replaceAll("{온전한 이름}", N.name).replaceAll("{슬로건}", N.slogan).replace(/\{앱\}(이에요|예요|으로|로|을|를|은|는|이|가|과|와)?/g, (_, p) => {
  const two = PAIRS.find((x) => x.includes(p)); return N.short + (two ? two[end && !(end === 8 && two[0] === "으로") ? 0 : 1] : ""); });
module.exports.NAME = N;
