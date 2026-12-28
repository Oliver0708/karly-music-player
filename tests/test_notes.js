// 아래에 뜨는 알림: 같은 종류는 하나를 같이 쓰고, 셋까지, 단추와 안 된 까닭은 보통 알림에 안 밀림. 섞기를 빠르게 눌러도 마지막 글이 정말 상태
const assert = require("assert"), dom = require("./dom.js"), D = dom("S,toast,ACTIONS,NOTES,NOTE_WAIT"), {S, sent, node, wait, reply, timers, toast} = D; let n = 0; const ok = (name, c, d) => { assert(c, `${name} ${JSON.stringify(d)}`); n++; };
S.snap = {settings: {}, player: {}, queue: [], next: [], index: -1, shuffle: false, repeat: "off"}; const box = node("toasts"), all = () => box.kids.map((x) => x.textContent), clear = () => { for (const x of [...D.NOTES.values()]) x.node.remove(); D.NOTES.clear(); D.NOTE_WAIT.length = 0; };
(async () => {
  toast("3곡을 넣었어요."); const one = box.kids[0]; toast("12곡을 넣었어요."); ok("숫자만 다른 같은 말은 글만 바뀜", box.kids.length === 1 && box.kids[0] === one && all()[0] === "12곡을 넣었어요.", all()); toast("담았어요.", "", null, "fav"); toast("뺐어요.", "되돌리기", () => { S.back = 1; }, "fav"); ok("같은 단추의 알림은 글이 달라도 하나", box.kids.length === 2 && all()[1] === "뺐어요.되돌리기", all());
  toast("셋"); toast("넷"); ok("넷째가 오면 오래된 보통 알림이 나감", all().join() === "뺐어요.되돌리기,셋,넷", all()); toast("저장하지 못했어요."); toast("다섯"); ok("단추와 안 된 까닭은 안 밀림", all().join() === "뺐어요.되돌리기,저장하지 못했어요.,다섯", all()); toast("칼리의 말", "", null, "", true); toast("여섯"); ok("모두 중요하면 보통 알림이 기다림", all().join() === "뺐어요.되돌리기,저장하지 못했어요.,칼리의 말", all());
  box.kids[0].kids[0].fire("click"); ok("되돌리기를 누르면 일하고 닫히고, 기다리던 것이 나옴", S.back === 1 && all().join() === "저장하지 못했어요.,칼리의 말,여섯", all()); clear();
  reply((m) => ({ok: false, message: "칼리가 거절했어요."})); await D.ACTIONS.repeat(); await wait(); await wait(); ok("앱이 준 안 된 까닭도 안 밀림", D.NOTES.get("repeat")?.firm && S.snap.repeat === "off", [...D.NOTES.keys()]); clear(); sent.length = 0;
  reply((m) => ({ok: true})); for (let i = 0; i < 21; i++) { D.ACTIONS.shuffle(); if (i % 5 === 0) await wait(); } for (let i = 0; i < 9; i++) await wait(); const modes = sent.filter((s) => s[0] === "set_mode");
  ok("스물한 번 눌러도 알림 하나, 마지막 글과 앱에 보낸 마지막 값이 누른 수와 같음", box.kids.length === 1 && /섞어서/.test(all()[0]) && S.snap.shuffle === true && modes.at(-1)[1].shuffle === true && modes.length < 21, [all(), modes.length]);
  console.log(`알림 시험 ${n}개 통과`);
})().catch((e) => { console.error(e); process.exit(1); });
