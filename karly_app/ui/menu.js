"use strict";
// 우클릭 메뉴. 새로 정한 일은 없음: 그 자리에 이미 있는 버튼(곡 줄의 버튼, 채팅 글의 버튼)을 그대로 세로로 펼쳐 보임. 그래서 우클릭을 안 써도 다 할 수 있음.
// 글 칸에서는 Mac은 Mac의 메뉴를 그대로 두고, 윈도우는 앱 창에 그런 메뉴가 없어서 여기서 잘라내기, 복사, 붙여넣기, 모두 선택을 보여 줌.
const MENU = (() => {
  const ICON = {next: "M5 6h9M5 12h9M5 18h5M17 11v9M13.500 16.500 17 20l3.500-3.500", copy: "M9 9h11v11H9zM15 9V4H4v11h5", flag: "M6 21V4h11l-2.500 4L17 12H6", open: "M13 5h6v6M19 5l-9 9M17 14v5H5V7h5", cut: "M8 8l12 10M8 16 20 6M8.500 6.500a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0M8.500 17.500a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0", paste: "M8 5H5v15h14V5h-3M9 3h6v4H9z", all: "M5 5h14v14H5zM9 9h6v6H9z", play: ROW_ICON.play, x: "m7 7 10 10M17 7 7 17", lines: "M5 7h14M5 12h10M5 17h12"};
  let box = null, from = null, at = null;
  const icon = (x) => typeof x === "string" ? lineIcon(ICON[x] || ROW_ICON[x]) : x?.cloneNode(true);
  function close(back) {
    if (!box) return; const b = box, f = from; box = from = null; b.remove(); at?.classList.remove("ctx"); at = null;
    if (back && f?.isConnected) f.focus({preventScroll: true});
  }
  // items: {text, icon, go, bad: 지우는 일, keep: 글 칸의 초점을 안 뺏음}. null은 틈
  function open(items, x, y, spot, byKey) {
    close(); items = items.filter((i, n, all) => i || n && all[n - 1] && all.slice(n + 1).some(Boolean)); if (!items.some(Boolean)) return false;
    openMore(false); openOut(false); openBell(null); EMO.close(); from = document.activeElement; at = spot || null; at?.classList.add("ctx");
    const run = (i) => { const f = from; close(); if (i.keep && f) f.focus({preventScroll: true}); i.go(); };
    box = el("div", {class: "ctx-menu", role: "menu", "aria-label": "할 일"}, ...items.map((i) => i ? el("button", {type: "button", role: "menuitem", tabindex: "-1", class: i.bad ? "bad" : "", onclick: (e) => { e.stopPropagation(); run(i); }}, i.icon ? icon(i.icon) : null, el("span", {text: i.text}), i.beta ? el("small", {text: "베타"}) : null) : el("hr")));
    box.addEventListener("contextmenu", (e) => { e.preventDefault(); e.stopPropagation(); }); if (items.some((i) => i?.keep)) box.addEventListener("pointerdown", (e) => e.preventDefault());
    document.body.append(box); const w = box.offsetWidth, h = box.offsetHeight, W = window.innerWidth, H = window.innerHeight;
    box.style.left = `${Math.max(8, x + w > W - 8 ? Math.min(x, W - 8) - w : x)}px`; box.style.top = `${Math.max(8, Math.min(y, H - 8 - h))}px`; box.style.maxHeight = `${H - 16}px`;
    if (byKey) box.querySelector("button").focus({preventScroll: true}); return true;
  }
  // 그 자리의 버튼을 그대로 메뉴의 줄로. 누르면 그 버튼을 누른 것
  const same = (b) => ({text: (b.title || b.textContent).replace(/ \(베타\)$/, ""), icon: b.querySelector("svg"), beta: b.classList.contains("beta"), bad: b.classList.contains("danger-ghost"), go: () => b.click()});
  const drop = (l, ...ids) => l.filter((i) => !ids.includes(i.id));
  function songItems(song, opts = {}) {                       // 곡 줄을 눌렀을 때 펼쳐지는 버튼들(app.js songActs)
    const l = [...songActs({song, key: "", opts}).children].map((b) => ({...same(b), id: b.dataset.fk.split("|").pop()})), at = l.findIndex((i) => i.id === "queue");
    if (!guest()) l.splice(at, 0, {id: "next", text: "다음에 재생", icon: "next", go: async () => { if (song.chart && !song.url && !await chartFind(song, true)) return; playSongs([song], "next", opts.home); }}); return l;
  }
  const put = (l) => { const last = l.filter((i) => ["remove", "stop"].includes(i.id)); return [...l.filter((i) => !last.includes(i)), null, ...last]; };
  const web = (song) => song.url ? {text: "브라우저에서 열기", icon: "open", go: () => call("open_url", {url: song.url})} : null;
  function queueItems(li) {                                   // 대기열의 줄: 재생, 다음에, 빼기는 그 줄의 것
    const s = S.snap, i = li.at, t = s.queue[i], first = nextUp(s).find((n) => n !== s.index) === i; if (!t) return [];
    return [guest() ? null : {text: "지금 재생", icon: "play", go: () => call("play_index", {i})}, first || guest() ? null : {text: "다음에 재생", icon: "next", go: () => call("play_next", {i}).then(() => toast("다음 곡으로 옮겼어요."))}, ...drop(songItems(songOf(t)), "play", "next", "queue"), null, {text: "대기열에서 빼기", icon: "x", bad: true, go: () => dropOne(i)}].filter((x, n) => x || n > 1);
  }
  const nowItems = () => { const t = cur(); if (!t || t.kind === "stream") return []; return [...drop(songItems(songOf(t)), "play", "next", "queue", "wish"), S.snap.settings?.lyrics && S.view !== "lyrics" ? {text: "가사 크게 보기", icon: "lines", go: () => ACTIONS.open_lyrics()} : null]; };
  function chatItems(n) {
    const id = n.dataset.mid, m = roomList().flatMap((r) => r.messages).find((x) => String(x.id) === id) || S.snap.chat?.messages.find((x) => String(x.id) === id); if (!m) return [];
    const acts = [...n.querySelectorAll(".acts button")].map((b) => ({...same(b), k: b.dataset.k, bad: ["drop", "report"].includes(b.dataset.k), ...(b.dataset.k === "report" ? {icon: "flag"} : {})})), pick = (k) => acts.filter((a) => a.k === k);
    const text = m.deleted ? "" : plain(m.text), url = !m.deleted && !m.songs && (m.text || "").match(/https:\/\/[^\s<>"']{4,500}/)?.[0];
    return [...pick("reply"), ...pick("emo"), ...pick("edit"), text ? {text: "글 복사", icon: "copy", go: async () => { if (await copyText(text)) toast("글을 복사했어요.", "", null, "copy"); }} : null, url ? {text: "링크 복사", icon: "link", go: async () => { if (await copyText(url)) toast("링크를 복사했어요.", "", null, "copy"); }} : null, null, ...pick("drop"), ...pick("report")].filter((x, i, a) => x || i === a.length - pick("drop").length - pick("report").length - 1);
  }
  function fieldItems(f) {                                    // 글 칸
    const some = f.selectionStart !== f.selectionEnd, does = (c) => () => { f.focus({preventScroll: true}); document.execCommand(c); };
    return [some ? {text: "잘라내기", icon: "cut", keep: true, go: does("cut")} : null, some ? {text: "복사", icon: "copy", keep: true, go: does("copy")} : null,
      {text: "붙여넣기", icon: "paste", keep: true, go: async () => { f.focus({preventScroll: true}); const r = await call("paste_text"); if (r.done) return; if (!r.text) return toast("붙여넣을 글이 없어요."); f.focus({preventScroll: true}); const v = f.tagName === "TEXTAREA" ? r.text : r.text.replace(/\s*[\r\n]+\s*/g, " ").trim(); if (!document.execCommand("insertText", false, v)) { f.setRangeText(v, f.selectionStart, f.selectionEnd, "end"); f.dispatchEvent(new Event("input", {bubbles: true})); } }},
      f.value ? {text: "모두 선택", icon: "all", keep: true, go: () => { f.focus({preventScroll: true}); f.select(); }} : null].filter(Boolean);
  }
  const NOW = "#cover, #np-info, #pl-song-btn, #queue-now li, #lyrics";
  function look(t) {                                          // 무엇 위에서 눌렀는지: [할 일들, 표시할 줄]
    const q = (s) => t.closest?.(s); let n;
    if (n = q(".song-card")) return n.song?.title ? [[...put(songItems(n.song)), web(n.song)], n] : [[], null];
    if (n = q(".chat-log .msg")) return [chatItems(n), n];
    if (S.sel) return [[], null];                             // 여러 곡을 고르는 중에는 아래의 막대가 할 일을 맡음
    if (n = q("li.song")) return n.row ? [put(songItems(n.row.song, n.row.opts)), n] : [[], null];
    if (n = q("#lib-list li")) { const f = n.file; return f ? [[{text: "지금 재생", icon: "play", go: () => putFile(f.path, true)}, {text: "대기열에 추가", icon: "queue", go: () => putFile(f.path, false).then(() => toast("대기열에 넣었어요."))}, S.snap.app?.tools ? {text: "도구로 열기", icon: "tool", go: () => TOOLS.openWith([f.path])} : null], n] : [[], null]; }
    if (n = q("#queue-wish li")) return n.wish ? [[...put(songItems(n.wish)), web(n.wish)], n] : [[], null];
    if (n = q("#queue-list li, #up-list li")) { if (n.at !== undefined) return [queueItems(n), n]; if (n.sug) return [put(songItems(n.sug)), n]; const t = n.classList.contains("theirs") && n.song; return t ? [drop(songItems(songOf(t)), "play", "next", "wish"), n] : [[], null]; }
    if (n = q(NOW)) return [nowItems(), n.closest("li")];
    return [[], null];
  }
  const typed = (t) => t.closest?.("textarea, input:not([type=range], [type=checkbox], [type=radio], [type=file], [type=color])");
  document.addEventListener("contextmenu", (e) => {
    if (e.defaultPrevented) return; const f = typed(e.target);
    if (f && !S.snap?.app?.paste) return close();             // 붙여넣기를 못 하는 컴퓨터: 있던 메뉴 그대로
    e.preventDefault(); if (f) { f.focus({preventScroll: true}); return void open(fieldItems(f), e.clientX, e.clientY, null, !e.button); }
    if (!S.snap || e.target.closest?.(".modal, #first-page")) return close();
    const [items, spot] = look(e.target), byKey = e.button !== 2, r = byKey && (spot || e.target).getBoundingClientRect(); if (!open(items, byKey ? r.left + 24 : e.clientX, byKey ? r.top + Math.min(r.height, 40) : e.clientY, spot, byKey)) close();
  });
  document.addEventListener("pointerdown", (e) => { if (box && !box.contains(e.target)) close(); }, true);
  document.addEventListener("wheel", (e) => { if (box && !box.contains(e.target)) close(); }, {capture: true, passive: true}); window.addEventListener("resize", () => close()); window.addEventListener("blur", () => close());
  document.addEventListener("keydown", (e) => {
    if (!box) return; const all = [...box.querySelectorAll("button")], i = all.indexOf(document.activeElement), step = {ArrowDown: 1, ArrowUp: -1}[e.key];
    if (step) { e.preventDefault(); e.stopPropagation(); all[(i < 0 ? (step > 0 ? 0 : all.length - 1) : i + step + all.length) % all.length].focus(); }
    else if (e.key === "Escape" || e.key === "Tab") { e.preventDefault(); e.stopPropagation(); close(true); } else if (e.key === " " && i >= 0) { e.preventDefault(); e.stopPropagation(); all[i].click(); }
  }, true);
  return {close, open, look, get box() { return box; },
    card(card, e) { const r = card.getBoundingClientRect(), key = !e.detail; open([...put(songItems(card.song)), web(card.song)], key ? r.left + 24 : e.clientX, key ? r.bottom : e.clientY, card, key); }};
})();
hideMenu = MENU.close;
