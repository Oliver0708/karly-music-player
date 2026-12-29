"use strict";
// 앱 화면. {앱}은 server.py가 이름으로 바꿔서 내보냄. 남이 쓴 글(채팅, 곡 이름, 서버 이름)은 모두 textContent로만 넣어요(innerHTML 안 씀).
const KEY = new URLSearchParams(location.search).get("k") || "";
let hideMenu = () => {};      // 우클릭 메뉴 닫기(menu.js가 넣음)
const S = {snap: null, view: "now", tab: "chat", lib: [], seeking: false, updateDismissed: false};
const $ = (id) => document.getElementById(id);

async function call(method, args = {}) {
  const r = await fetch(`/api/${method}`, {method: "POST", headers: {"Content-Type": "application/json", "X-Karly-Key": KEY},
    body: JSON.stringify({args})});
  try { const got = await r.json(); if (got?.ok === false && got.message) { FAILED.add(got.message); if (FAILED.size > 40) FAILED.delete(FAILED.values().next().value); } return got; } catch { return {ok: false}; }
}
function el(tag, props = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (v !== undefined && v !== null) e.setAttribute(k, v);
  }
  for (const c of kids) if (c != null) e.append(c);
  return e;
}
// 꾸밈 글자(♡, ୨, 𓆩 같은 것)는 늘 보통 굵기로. 윈도우에는 이런 글자의 굵은 글꼴이 없어서, 굵은 이름 안에서는 네모로 나옴.
// 서버, 사람, 곡 이름이 어디에 나오든 되게, 화면에 새로 들어온 글에서 그 글자만 .deco로 감쌈. 겹쳐 붙는 표시는 앞 글자와 떼지 않음
const DECO = "[^\\u0000-\\u052F\\u1100-\\u11FF\\u1E00-\\u1FFF\\u2000-\\u206F\\u20A0-\\u20BF\\u2190-\\u2193\\u203A\\u2605\\u2606\\u266A\\u2715\\u3000-\\u30FF\\u3130-\\u318F\\u31F0-\\u31FF\\u3400-\\u9FFF\\uA960-\\uA97F\\uAC00-\\uD7FF\\uF900-\\uFAFF\\uFF00-\\uFFEF\\p{RI}]";
const DECO_RE = new RegExp(`(?:\\P{M}(?=(?=\\p{M})${DECO}))?${DECO}[\\p{M}\\u200D]*(?:${DECO}[\\p{M}\\u200D]*)*`, "gu");
function splitDeco(text) {
  const out = []; let at = 0;
  for (const m of String(text).matchAll(DECO_RE)) { if (m.index > at) out.push([text.slice(at, m.index), false]); out.push([m[0], true]); at = m.index + m[0].length; }
  if (at < text.length) out.push([text.slice(at), false]); return out;
}
function dressText(node) {
  const up = node.parentNode; if (!up || up.className === "deco" || ["SCRIPT", "STYLE", "TITLE", "OPTION", "TEXTAREA"].includes(up.nodeName) || up.namespaceURI?.endsWith("svg")) return;
  const parts = splitDeco(node.data); if (!parts.some((x) => x[1])) return;
  node.replaceWith(...parts.map(([s, d]) => d ? el("span", {class: "deco", text: s}) : document.createTextNode(s)));
}
document.addEventListener("visibilitychange", () => document.documentElement.classList.toggle("away", document.hidden));
if (window.MutationObserver) new MutationObserver((list) => {
  for (const m of list) if (m.type === "characterData") dressText(m.target); else for (const n of m.addedNodes) {
    if (n.nodeType === 3) dressText(n); else if (n.nodeType === 1 && n.className !== "deco") { const w = document.createTreeWalker(n, 4), all = []; while (w.nextNode()) all.push(w.currentNode); all.forEach(dressText); }
  }
}).observe(document.body, {subtree: true, childList: true, characterData: true});
// 그림이 없을 때 보일 첫 글자: 꾸밈 글자는 건너뜀
function initial(name) { const s = splitDeco(name || "").filter((x) => !x[1]).map((x) => x[0]).join(""); return s.match(/[\p{L}\p{N}]/u)?.[0] || [...(name || "?")][0]; }
const fmt = (ms) => { ms = Math.max(0, ms | 0); const s = Math.floor(ms / 1000); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
function hue(str) { let h = 0; for (const c of String(str || "")) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
function swatch(t) { const h = hue((t.title || "") + (t.artist || "")); return `linear-gradient(140deg,hsl(${h} 45% 40%),hsl(${(h + 40) % 360} 50% 10%))`; }
// ---- 아래에 뜨는 알림. 같은 종류(kind, 없으면 숫자만 다른 같은 글)는 하나를 같이 쓰고 글만 바뀜. 한꺼번에 셋까지, 넘치면 오래된 것부터 내려감.
// 단추가 있거나 안 된 까닭을 말하는 것(firm)은 보통 알림에 안 밀림: 자리가 없으면 보통 알림이 기다렸다가 나옴
const NOTES = new Map(), NOTE_WAIT = [], NOTE_MAX = 3, FAILED = new Set(), HEARD = {rows: new Map(), t: 0, at: 0};
function toast(text, label, fn, kind, firm) {      // label, fn: 되돌리기 같은 버튼. 누를 시간을 주려고 더 오래 떠 있음
  if (!text) return; const n = {key: kind || String(text).replace(/\d+/g, "#"), text, label, fn, firm: !!label || !!firm || FAILED.has(text) || /못했어요|못해요/.test(text)}, old = NOTES.get(n.key); hearNote(n.key, text);
  if (old) return fillNote(Object.assign(old, n)); const w = NOTE_WAIT.findIndex((x) => x.key === n.key); if (w >= 0) { NOTE_WAIT[w] = n; return; }
  if (NOTES.size >= NOTE_MAX) { const all = [...NOTES.values()], out = all.find((x) => !x.firm) || (n.firm ? all[0] : null); if (!out) { NOTE_WAIT.push(n); if (NOTE_WAIT.length > NOTE_MAX) NOTE_WAIT.shift(); return; } endNote(out, n); }
  else showNote(n);
}
function fillNote(n) {
  const t = n.node; if (t.textContent !== n.text + (n.label || "")) { t.textContent = n.text; if (n.label) t.append(el("button", {class: "toast-btn", text: n.label, onclick: () => { endNote(n); n.fn(); }})); }
  clearTimeout(n.t); n.t = setTimeout(() => endNote(n), n.label ? 9000 : n.firm ? 6000 : 4200);
}
function showNote(n) { n.node = el("div", {class: "toast"}); fillNote(n); NOTES.set(n.key, n); const put = () => $("toasts").append(n.node); if (!MO.play("toast", () => MO.notes($("toasts"), put, n.node))) if (!n.node.isConnected) put(); }
function endNote(n, next) {
  if (NOTES.get(n.key) !== n) return; clearTimeout(n.t); NOTES.delete(n.key); if (!MO.play("toast", () => MO.notes($("toasts"), null, n.node))) n.node.remove();
  next ||= NOTE_WAIT.shift(); if (next) showNote(next);
}
// 화면 읽는 프로그램에는 잠잠해진 뒤 마지막 글만(잇달아 눌러도 스무 번 읽지 않게). 계속 이어지면 2초마다
function hearNote(key, text) {
  HEARD.rows.delete(key); HEARD.rows.set(key, text); HEARD.at ||= Date.now(); clearTimeout(HEARD.t);
  HEARD.t = setTimeout(() => { const all = [...HEARD.rows.values()].join(" "), box = $("said"); HEARD.rows.clear(); HEARD.at = 0; box.textContent = ""; setTimeout(() => { box.textContent = all; }, 60); }, Math.max(0, Math.min(600, HEARD.at + 2000 - Date.now())));
}
function imgSrc(name) { return name ? `/img/${encodeURIComponent(name)}?k=${encodeURIComponent(KEY)}` : null; }
function avatar(p, cls = "av") {
  const box = el("span", {class: cls}); const src = imgSrc(p.img);
  if (src) { const i = el("img", {src, alt: ""}); i.onerror = () => { i.remove(); box.textContent = initial(p.name); }; box.append(i); }
  else box.textContent = initial(p.name);
  return box;
}

// ---------------- 이벤트
function connect() {
  const ws = new WebSocket(`ws://${location.host}/events?k=${encodeURIComponent(KEY)}`);
  ws.onmessage = (ev) => { handle(JSON.parse(ev.data)); checkAsk(); };
  ws.onclose = () => setTimeout(connect, 1000);
}
function handle({kind, data}) {
  const s = S.snap;
  if (kind === "snapshot") { const first = !S.snap; kept(data.settings); S.snap = data; renderAll(); if (first) MO.opened(); return; }
  if (!s) return;
  switch (kind) {
    case "video": s.video = data; VD.at = Date.now(); markPos(); renderVideo(); renderNow(); renderMore(); renderParty(); break;
    case "react": vdFloat(data); break;
    case "sing": s.sing = data; markPos(); renderNow(); break;
    case "sing_level": SING.level(data.level); break;
    case "tick": { if (watching()) { s.video.pos_ms = data.player.position_ms - (data.player.lead_ms || 0); if (s.video.in_ms !== null) s.video.in_ms = Math.max(0, s.video.in_ms - (Date.now() - VD.at)); VD.at = Date.now(); vdLine(); } const was = !!s.together; Object.assign(s, {player: data.player, together: data.together, presence: data.presence, today_ms: data.today_ms ?? s.today_ms}); markPos(); renderNavNotes();
      if (was !== !!s.together) { renderTogether(); renderNow(); } else renderProgress(); renderConn(); break; }
    case "queue": Object.assign(s, data); S.songMo = MO.before(cur()); renderQueue(); renderNow(); renderModes(); break;
    case "player": { const vol = s.player?.volume; s.player = data; if (vol !== data.volume) vdLine(); } markPos(); renderNow(); renderMore(); break;
    case "mp3": S.mp3 = data; renderMore(); break;
    case "library": { const same = JSON.stringify(data) === JSON.stringify(s.library); s.library = data; if (!same) { renderPick(); renderFind(); } if (S.view === "mine") loadMine(); } renderMore(); paintHearts(); if (!$("pl-modal").hidden) renderPlChoices(); if (s.queue && nextUp(s).length < SUG) fitNow(); break;
    case "lyrics": s.lyrics = data; renderLyrics(); renderMore(); SING.draw(); break;
    case "rooms": s.rooms = data; if (!data.on) S.roomAsked.clear(); renderRooms(); SING.draw(); break;
    case "room": { const r = roomOf(data.id); if (r) { Object.assign(r, data); renderRooms(); if (data.emojis?.length) EMO.changed(); } break; }
    case "room_msg": takeRoomMsg(data); break;
    case "room_set": { const r = roomOf(data.room); if (r) { const by = new Map(data.messages.map((m) => [m.id, m])); r.messages = r.messages.map((m) => by.get(m.id) || m); renderRooms(); } break; }
    case "edit_no": { const c = S.roomEls.get(data.room); if (c?.edit?.id === data.id) c.edit.sent = 0; break; }
    case "wish": wishCame(data); break;
    case "party": { const was0 = s.party?.role, was = theirNext(), list = JSON.stringify(theirList()), on = guest(), ask = !!s.party?.wish; s.party = data; if (on !== guest()) S.pastOpen = false; if (data.role && !was0) setTab("chat"); renderWishes(); if (ask !== !!data.wish) { renderPick(); renderFind(); renderQueue(); } if (was?.id !== theirNext()?.id || was?.cover !== theirNext()?.cover || list !== JSON.stringify(theirList()) || on !== guest()) renderQueue(); } if (!data.role) { S.partyShut = false; delete S.unread.party; } renderParty(); renderNow(); renderRooms(); renderMore(); renderConn(); SING.draw(); break;
    case "together": s.together = data && data.guild_id ? data : null; markPos();   // 끝나면 빈 값이 옴: 있다고 보면 막대가 안 사라짐
      renderTogether(); renderNow(); renderConn(); break;
    case "rest": s.rest = data?.guild_id ? data : null; renderRest(); break;
    case "conn": s.conn = data; renderConn(); break;
    case "access": s.access = data; renderLock(); renderConn(); break;
    case "me": Object.assign(s, data); renderConn(); renderGuilds(); renderSettings(); break;
    case "chat": s.chat = data; renderChat(); renderPeople(); break;
    case "chat_msg": if (!asideVisible()) { $("rail-chat-dot").hidden = false; S.oldNew = (S.oldNew || 0) + 1; renderSlim(); } s.chat.messages.push(data); if (s.chat.messages.length > 200) s.chat.messages.shift(); oldChat.came(data); renderChat(); break;
    case "chat_preview": { const m = s.chat.messages.find((x) => x.id === data.id) || roomList().flatMap((r) => r.messages).find((x) => x.id === data.id); if (m) { m.preview = data.preview; renderChat(); renderRooms(); } break; }
    case "bulk": if (S.selBusy) { S.selBusy = `${data.out ? "빼는" : "담는"} 중… ${data.done}/${data.total}`; paintSel(); } break;
    case "covers": gotCovers(data); break;
    case "tools": s.tools = data; TOOLS.paint(); break;
    case "tools_hear": TOOLS.heard(data); break;
    case "tools_done": TOOLS.done(data); break;
    case "confirm_tools": ask({title: "도구가 파일을 만드는 중이에요.", text: "지금 끄면 만들던 파일은 저장되지 않아요. 다 된 파일은 그대로 있어요.", yes: "그만두고 끄기", there: () => true, back: () => document.body, go: () => call("close_app", {mode: "tools"})}); break;
    case "moods": s.moods = data; moodCheck(true); if (S.view === "pick") renderPick(); renderNow(); break;
    case "themes": s.themes = data; drawThemes(); break;
    case "taste": s.taste = data; renderLearn(); if (S.view === "pick" && S.pickTab === "today") renderPick(); break;
    case "covers_reset": COVERS.clear(); S.coverAsked.clear(); renderPick(); renderFind(); renderMine(); if (S.view === "library") renderLib(); break;
    case "images": S.imgGen = (S.imgGen || 0) + 1; EMO.fresh(); renderChat(); renderPeople(); renderConn(); renderRooms(); renderInvites(); break;
    case "update": s.update = data; renderUpdate(); break;
    case "outputs": if (!$("out-panel").hidden) loadOut(); break;
    case "beside": s.app.beside = data; renderBeside(); break;
    case "bar": s.app.bar = data.on; applyLook(); renderSettings(); break;
    case "settings": { const was = s.settings || {}; s.settings = kept(data); if (was.recent_view !== data.recent_view || was.pick_cards !== data.pick_cards) renderPick(); } applyLook(); if (S.view === "fine") FINER.draw(); renderSettings(); renderMore(); renderConn(); renderUpdate(); if (s.video) { s.video.ok = !!data.video_ok; renderVideo(); } S.upStay = true; try { renderNow(); } finally { S.upStay = false; } break;
    case "busy": s.busy = data.text; $("busy-line").textContent = data.text || ""; findNote(); renderNow(); break;
    case "unopened": songFailed(data); break;
    case "toast": toast(data.text, "", null, "", true); break;
    case "confirm_update": document.querySelector("#update-modal [data-act=update_go]").textContent = s.together ? "넘기고 바꾸기" : "끝내고 바꾸기"; $("update-text").textContent = !s.together && s.party?.role === "host" ? "지금 고른 사람들과 같이 듣는 중이에요. 바꾸려면 앱을 껐다 켜야 해서, 같이 듣기가 끝나요. 나중에 하려면 메뉴의 버튼을 다시 눌러요." : `지금 ${s.together?.guild_name || "통화방"}에 송출 중이에요. 바꾸려면 앱을 껐다 켜야 해서, 칼리가 ${carryText(s.together)} 나중에 하려면 메뉴의 버튼을 다시 눌러요.`; show("update-modal"); break;
    case "ask_close": askLeave(); break;
    case "confirm_close": $("close-text").textContent = `지금 ${s.together?.guild_name || "통화방"}에 송출 중이에요. 닫으면 칼리가 ${carryText(s.together)}`; $("close-this").hidden = !s.together?.carry?.songs; show("close-modal"); break;
  }
}

// ---------------- 그리기
function renderAll() { markPos(); renderPick(); renderMore(); applyLook(); renderModes(); renderNow(); renderQueue(); renderTogether(); renderRest(); renderConn(); renderChat(); renderPeople(); renderSettings(); renderUpdate(); renderGuilds(); renderRooms(); renderVideo(); renderParty(); renderLock(); renderFirst(); }
// 지금 들리는 곡. 다른 사람이 만든 같이 듣기를 듣는 동안에는 그 곡
const guest = () => S.snap?.party?.role === "guest";
function cur() { const s = S.snap; if (s?.video?.on) return s.video.song; if (["opening", "on"].includes(s?.sing?.phase)) return s.sing.song; return guest() ? s.party.song : s && s.index >= 0 ? s.queue[s.index] : null; }

function renderNow() {
  if (moodHome() || S.moodKey && S.moodKey !== "null") moodCheck();
  const t = cur(), s = S.snap, mo = S.songMo || MO.before(t); S.songMo = null;                                 // 곡이 정말 바뀔 때만 있음(id로 봄: 거절된 곡을 다시 찾는 것은 아님)
  const bare = !t && !s.queue?.length; $("cover").classList.toggle("idle", !t); $("np-start").hidden = !!t; $("up-next").classList.toggle("bare", bare);
  $("np-title").textContent = t ? t.title : "무엇부터 들을까요?";
  $("np-artist").textContent = t ? [t.artist, t.album].filter(Boolean).join(" · ") || (t.kind === "web" ? "링크로 추가한 곡" : t.kind === "stream" ? "같이 듣는 사람의 PC에 있는 곡" : "내 PC 파일")
                                 : "곡을 고르면 레코드가 돌기 시작해요.";
  $("bar-title").textContent = t ? t.title : "곡을 골라 주세요"; $("bar-artist").textContent = t ? t.artist || "" : ""; $("pl-song-btn").setAttribute("aria-label", t ? `지금 듣는 곡 보기: ${t.title}` : "지금 듣는 곡 보기");
  $("cover-label").style.background = $("bar-cover").style.background = t ? swatch(t) : ""; if (t && !imgSrc(t.cover)) coverInk($("pl-song-btn"), null, t);
  const ci = $("cover-img"), bi = $("bar-img"), csrc = t && imgSrc(t.cover);
  if (csrc) { if (ci.getAttribute("src") !== csrc) { ci.onerror = () => { ci.hidden = bi.hidden = true; S.glow = false; noTint(); showGlow(); }; ci.onload = () => { for (const i of [ci, bi]) i.classList.toggle("bars", hasBars(t, ci.naturalWidth, ci.naturalHeight)); coverInk($("pl-song-btn"), ci); drawGlow(ci); }; ci.src = bi.src = csrc; ci.hidden = bi.hidden = false; } }
  else { ci.hidden = bi.hidden = true; ci.removeAttribute("src"); bi.removeAttribute("src"); S.glow = false; noTint(); }
  showGlow();
  const b = $("np-badges"); b.replaceChildren();
  if (S.songId !== t?.id) { for (const n of document.querySelectorAll("#cover-label .was")) n.remove();      // 앞 곡의 커버를 덮어 둔 것. 움직임이 어떻게 끝났든, 어느 화면에서 바꿨든 새 곡에는 안 남음
    S.songAt = S.songId === undefined ? 0 : Date.now(); S.songId = t?.id ?? null; }      // 막 바뀐 곡이면 준비한다는 소식이 곧 옴
  const soon = t && !s.together && t.kind === "web" && (s.player.preparing || Date.now() - S.songAt < 600 || (s.player.playing && !t.fmt));
  const later = (text, extra = "") => { if (soon) b.append(el("span", {class: `badge later${extra}`, "aria-hidden": "true", text})); };      // 열고 나면 나올 딱지의 자리를 미리 비워 둠
  if (t) {
    if (t.hires) b.append(el("span", {class: "badge hires", text: "Hi-Res"}));
    if (t.fmt) b.append(el("span", {class: "badge fmt", text: t.fmt})); else later("OPUS · 128kbps");
    const tg = s.together;
    if (tg) b.append(el("span", {class: "badge", text: s.settings.hear_while_sharing ? "통화방과 내 PC에서 재생 중" : "통화방에서 재생 중"}));
    else if (s.player.playing && s.player.fading) b.append(el("span", {class: "badge", text: "앞 곡과 겹치는 중"}));
    else if (s.player.playing) b.append(el("span", {class: "badge", text: s.player.null_output ? "소리 장치가 없어 소리 없이 재생 중" :
      (t.hires && s.player.out_rate && s.player.out_rate < (t.sample_rate || 0) ? `장치가 ${s.player.out_rate / 1000}kHz까지라 바꿔서 재생 중` : t.kind === "stream" ? "같이 듣는 사람이 보내 주는 소리" : (s.player.speed || 1) !== 1 ? "내 PC에서 재생 중" : s.settings.even ? "소리 크기 맞춤" : "원음 그대로 재생 중")}));
    else later((s.player.speed || 1) !== 1 ? "내 PC에서 재생 중" : s.settings.even ? "소리 크기 맞춤" : "원음 그대로 재생 중");
  }
  if (t && (s.player.speed || 1) !== 1) b.append(el("span", {class: "badge fmt", text: `${s.player.speed}배속${s.player.keep_pitch === false ? " · 음정도 같이" : ""}`}));
  if (t && t.skips?.length && s.settings.skip_sponsors) b.append(el("span", {class: "badge extra", text: `광고 구간 ${t.skips.length}곳 건너뜀`}));
  else if (t && s.settings.skip_sponsors) later("광고 구간 1곳 건너뜀", " extra");
  $("np-eyebrow").textContent = s.party?.role ? waitText(s.party) || "고른 사람과 같이 듣는 중" : t && !s.together && moodName() || "";      // 통화방 송출은 아래 딱지가 말함
  for (const a of ["prev", "next", "shuffle", "repeat"]) document.querySelector(`.controls [data-act=${a}]`).disabled = watching() ? a === "shuffle" || a === "repeat" || (a === "next" ? !s.video.items.some((i) => !i.bad) || !s.video.skip && s.video.in_ms === null : !s.video.can) : guest();   // 곡은 만든 사람만 바꿈
  const playing = s.together ? ["live", "starting", "queued"].includes(s.together.phase) : (s.player.playing && !s.player.paused);
  const sounding = !!(s.together ? s.together.phase === "live" : playing); $("cover").classList.toggle("spin", sounding); MO.deck({on: sounding, id: t?.id ?? null, speed: s.together ? 1 : s.player.speed || 1, paused: !!s.player.paused, wait: !!s.player.preparing, last: !nextUp(s).length && !s.together && !s.player.error && !guest()}); $("nav-eq").hidden = !t; $("nav-eq").classList.toggle("on", sounding || nowMark(s).state === "on");
  $("play-btn").classList.toggle("preparing", !s.together && !!s.player.preparing);
  playIcon(playing);
  $("play-btn").setAttribute("aria-label", playing ? "일시정지" : "재생");
  $("np-note").textContent = $("np-note").title = waitText(s.party) || s.busy || (s.together ? "" : s.player.error) || "";
  $("out-btn").disabled = !s.app?.outputs || !!watching(); $("out-btn").title = watching() ? "영상 소리는 컴퓨터의 기본 장치로 나와요" : "출력 장치 고르기";
  if (!S.volTouched) $("volume").value = Math.round((s.player.volume ?? 0.7) * 100);
  $("vol-num").textContent = `${$("volume").value}%`; drawVol(); MO.bars(); drawHeart(t);
  $("np-title").title = t ? t.title : "";
  renderProgress(); renderQueueNow();
  renderNext(); markPlaying(); if (typeof SING !== "undefined") SING.draw(); if (!$("share-modal").hidden) renderShare(); if (mo) MO.play("song", () => MO.song(mo, t));
}
// 바뀐 숫자만 굴러감. 시간은 재생바에 마우스를 둔 동안만(매초 구르면 듣는 내내 일을 함)
function countTo(node, text, roll) { const was = node.textContent; if (was === text) return; if (!(roll && was && MO.play("roll", () => MO.roll(node, was, text)))) node.textContent = text; }
// 막대를 끌다 제자리에 놓거나 창 밖에서 놓으면 change가 안 옴. 그대로 두면 막대가 멈춘 채라 손을 떼면 늘 풀어 줌
function endSeek() { S.seeking = false; clearTimeout(S.seekT); }
function renderProgress() {
  const s = S.snap, t = cur(); if (!s) return;
  const pos = s.together ? (s.together.played_ms || 0) : (s.player.position_ms || 0);
  const dur = t ? t.duration_ms : 0;
  countTo($("t-pos"), fmt(pos), S.overBar && !S.seeking); $("t-dur").textContent = watching()?.live ? "생방송" : fmt(dur);
  if (!S.seeking) $("seek").value = dur ? Math.min(1000, Math.round(pos / dur * 1000)) : 0;
  $("seek").disabled = !dur || (watching() ? !s.video.can : guest()); MO.line(dur ? pos / dur : 0, dur, s.player.loud);
  renderLyrics(); if (S.view === "queue") drawLeft();
}
// ---- 가사: 앞, 지금, 다음 줄. 위치는 1초마다 오므로 그 사이는 흐른 시간으로 셈
function markPos() { S.posAt = Date.now(); }
function songPos() {
  const s = S.snap, tg = s.together, on = tg ? tg.phase === "live" && tg.moving !== false : s.player.playing && !s.player.paused;   // moving: 칼리가 소리를 모으는 중이면 아직 안 흐름
  const from = tg ? tg.played_ms || 0 : s.player.position_ms || 0;
  return on ? from + skipped(from, Math.min(1500, Date.now() - (S.posAt || Date.now())) * (s.player.speed || 1)) : from;
}
// 듣는 시간 ms가 흐르면 곡 안에서는 얼마나 가는지: 건너뛰는 광고 구간만큼 더 감
function skipped(from, ms) { let to = from + ms; for (const [a, b] of cur()?.skips || []) { if (a < from) continue; if (to < a) break; to += b - a; } return to - from; }
function lyricAt(lines, pos) { let lo = 0, hi = lines.length; while (lo < hi) { const m = (lo + hi) >> 1; if (lines[m][0] <= pos) lo = m + 1; else hi = m; } return lo - 1; }
// 가사 칸: show 보임, hide 없앰, keep 답이 올 때까지 빈 채로 자리만 지킴(곡을 다시 찾는 동안 커졌다 작아졌다 하지 않게), late 잠깐 기다려 보고 없앰
function lyricRoom(s, t, open) {
  const ly = s?.lyrics; if (!t || !ly || !s.settings.lyrics) return "hide";
  if (ly.track_id === t.id) return ly.state === "ok" ? "show" : ly.state === "loading" && open ? "keep" : "hide";
  return !open ? "hide" : s.together || s.player.preparing || s.player.playing ? "keep" : "late";
}
function fitLine(p) { const big = S.ls * (S.lk || 1); p.style.setProperty("--fit", 1); if (big > 1 && p.scrollWidth > p.clientWidth) p.style.setProperty("--fit", Math.max(1 / big, Math.floor(p.clientWidth / p.scrollWidth * 100) / 100)); }
function fitLyrics() { for (const id of ["ly-prev", "ly-now", "ly-next"]) fitLine($(id)); }
function renderLyrics() {
  const s = S.snap, ly = s?.lyrics, t = cur(), box = $("lyrics"); clearTimeout(S.lyricT); if (S.view === "lyrics") return bigLyrics();
  const room = lyricRoom(s, t, !box.hidden), show = room === "show" || room === "keep"; if (room !== "late") { clearTimeout(S.lyricLate); S.lyricLate = 0; }
  if (room === "late") { S.lyricLate ||= setTimeout(() => { S.lyricLate = 0; if (lyricRoom(S.snap, cur(), true) === "late") { $("lyrics").hidden = true; fitNow(); } }, 600); return; }
  if (box.hidden === show) { box.hidden = !show; fitNow(); }
  if (!show) return;
  if (room === "keep") { for (const id of ["ly-prev", "ly-now", "ly-next"]) $(id).textContent = ""; return; }
  const pos = songPos() - (ly.offset_ms || 0), i = lyricAt(ly.lines, pos), put = (id, line) => { const x = line ? line[1] || "♪" : ""; if ($(id).textContent !== x) { $(id).textContent = x; fitLine($(id)); } };
  const step = S.lyAt === `${t.id}|${i - 1}`, was = step && $("ly-prev").textContent; S.lyAt = `${t.id}|${i}`;
  put("ly-prev", ly.lines[i - 1]); put("ly-now", ly.lines[i] || (ly.lines.length ? [0, "♪"] : null)); put("ly-next", ly.lines[i + 1]);
  if (step) MO.play("lyric", () => MO.lyric(was));
  nextLine(t, ly, pos, i);
}
// 다음 줄이 곧 나올 때만 그 시각에 한 번 다시 그림
function nextLine(t, ly, pos, i) {
  const s = S.snap, playing = s.together ? s.together.phase === "live" : s.player.playing && !s.player.paused, nxt = ly.lines[i + 1];
  const cut = nxt ? (t.skips || []).reduce((n, [a, b]) => a >= pos + (ly.offset_ms || 0) && b <= nxt[0] + (ly.offset_ms || 0) ? n + b - a : n, 0) : 0;      // 그 사이에 건너뛸 구간은 안 기다림
  const wait = nxt ? (nxt[0] - pos - cut) / (s.player.speed || 1) : 1e9;
  if (playing && wait < 1100) S.lyricT = setTimeout(renderLyrics, Math.max(20, wait + 10));
}
// ---- 가사 화면. 줄은 곡마다 한 번만 만들고, 바뀔 때는 앞줄과 새 줄의 표시와 자리만 바꿈
const LY = {key: "", li: [], i: -2, top: 0, hold: 0};                               // hold: 손으로 올리거나 내린 뒤 따라가기를 쉬는 시계
const slides = () => parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--mo")) > 0;      // 움직임을 껐거나 시스템이 줄였으면 0
function lySay(text, again) { $("ly-note").textContent = text; $("ly-note").hidden = !text; $("ly-again").textContent = again || ""; $("ly-again").hidden = !again; }
function bigLyrics() {
  const s = S.snap, ly = s.lyrics || {state: "off"}, t = cur(), mine = !!t && ly.track_id === t.id, state = !t ? "empty" : !s.settings.lyrics ? "off" : mine ? ly.state : "loading";
  $("ly-title").textContent = t ? t.title : ""; $("ly-artist").textContent = t?.artist || ""; $("ly-cover").style.background = t ? swatch(t) : "";
  const im = $("ly-img"), src = t && imgSrc(t.cover); if ((im.getAttribute("src") || "") !== (src || "")) { im.hidden = !src; if (src) { im.onerror = () => { im.hidden = true; }; im.onload = () => im.classList.toggle("bars", hasBars(t, im.naturalWidth, im.naturalHeight)); im.src = src; } else im.removeAttribute("src"); }
  const lines = state === "ok" ? ly.lines : [], plain = state === "none" ? ly.plain || [] : [], n = lines.length || plain.length;
  $("ly-find").hidden = !["ok", "none"].includes(state); $("ly-find").textContent = n ? "다른 가사 찾기" : "직접 찾기"; $("ly-sync-btn").hidden = !lines.length; if (!lines.length) lySync(false); $("ly-sync-num").textContent = `싱크 ${secs(ly.offset_ms || 0)}`;
  $("view-lyrics").classList.toggle("bare", !n);                                       // 가사가 없으면 커버를 크게
  lySay({empty: "곡을 틀면 여기에 가사가 나와요", off: "가사 보기를 꺼 두었어요", loading: "가사를 찾는 중…", error: "지금은 가사 서비스에 닿지 않아요"}[state] || (lines.length ? ly.bent && !ly.picked ? "뒤로 갈수록 시간이 어긋날 수 있는 가사예요" : "" : plain.length ? {want: "이 영상에 시간을 맞추는 중이에요", unfit: "이 영상에 맞는 시간을 몰라서 글만 보여요"}[ly.fit] || "이 곡은 시간이 없는 가사예요" : ly.instrumental ? "연주곡이에요" : ly.fit === "want" ? "가사를 더 찾는 중이에요" : "이 곡의 가사를 찾지 못했어요"),
    state === "off" ? "가사 보기 켜기" : state === "error" || state === "none" && !plain.length && !ly.instrumental && ly.fit !== "want" ? "다시 찾기" : "");
  const key = n ? [t.id, n, lines[0], lines[n - 1], plain[0]].join("|") : "";
  if (LY.key !== key) { LY.key = key; LY.i = -2; lyFollow(true);
    LY.li = lines.length ? lines.map(([ms, x]) => el("li", {}, el("button", {class: "ly-line", text: x || "♪", "data-ms": String(ms)}))) : plain.map((x) => el("li", {}, el("p", {class: "ly-line", text: x || "\u00a0"})));
    $("ly-lines").replaceChildren(...LY.li); $("ly-lines").classList.toggle("plain", !!plain.length); LY.shift = LY.lock = null; }
  if (!lines.length) { if (plain.length && LY.i === -2) { LY.i = -1; $("ly-box").scrollTop = 0; } return; }
  const shift = ly.offset_ms || 0, lock = $("seek").disabled;
  if (LY.shift !== shift) { LY.shift = shift; LY.li.forEach((li, k) => { li.firstChild.dataset.at = `여기부터 듣기 · ${fmt(lyMs(lines[k][0]))}`; }); }
  if (LY.lock !== lock) { LY.lock = lock; for (const li of LY.li) li.firstChild.disabled = lock; }      // 듣는 손님은 자리를 못 옮김: 눌러지지 않는 글로
  const pos = songPos() - shift, i = lyricAt(lines, pos);
  if (LY.i !== i) { const was = LY.li[LY.i], now = LY.li[i], first = LY.i === -2; was?.classList.remove("now"); was?.firstChild.removeAttribute("aria-current"); now?.classList.add("now"); now?.firstChild.setAttribute("aria-current", "true"); LY.i = i; if (!LY.hold) lyGo(first); }
  nextLine(t, ly, pos, i);
}
// 그 줄이 나오는 곡의 시각. 건너뛰는 구간 안이면 구간 끝으로
function lyMs(ms) { let at = Math.max(0, ms + (S.snap.lyrics?.offset_ms || 0)); for (const [a, b] of cur()?.skips || []) if (at >= a && at < b) at = b; return Math.min(at, Math.max(0, (cur()?.duration_ms || at) - 500)); }
// 지금 줄을 가운데보다 조금 위로. 자리는 한 번에 옮기고 눈에 보이는 것만 미끄러지게 함(transform 하나)
function lyGo(jump) {
  const box = $("ly-box"), ol = $("ly-lines"), li = LY.li[Math.max(0, LY.i)]; if (!li || !box.clientHeight) return;
  const from = box.scrollTop; box.scrollTop = Math.max(0, li.offsetTop + li.offsetHeight / 2 - box.clientHeight * .44); LY.top = box.scrollTop;
  const d = LY.top - from; LY.slide?.cancel(); LY.slide = null;
  if (d && !jump && Math.abs(d) < box.clientHeight * 1.5 && ol.animate && slides()) LY.slide = ol.animate([{transform: `translateY(${d}px)`}, {transform: "none"}], {duration: 350, easing: "cubic-bezier(.3,.7,.3,1)"});
}
function lyFollow(on) { clearTimeout(LY.hold); LY.hold = on ? 0 : setTimeout(() => { lyFollow(true); lyGo(); }, 5000); $("ly-here").hidden = on; }
function lySync(on) { $("ly-sync").hidden = !on; $("ly-sync-btn").setAttribute("aria-expanded", String(on)); }
$("ly-box").addEventListener("scroll", () => { if (S.view === "lyrics" && LY.i >= -1 && !$("ly-lines").classList.contains("plain") && Math.abs($("ly-box").scrollTop - LY.top) > 2) { LY.slide?.cancel(); LY.top = $("ly-box").scrollTop; lyFollow(false); } });
$("ly-lines").addEventListener("click", (e) => { const b = e.target.closest("button.ly-line"); if (!b || b.disabled) return; lyFollow(true); call("seek", {pos_ms: lyMs(Number(b.dataset.ms))}); });
$("ly-here").addEventListener("click", () => { lyFollow(true); lyGo(); });
$("ly-again").addEventListener("click", () => (S.snap.settings.lyrics ? call("find_lyrics_again") : call("save_settings", {changes: {lyrics: true}})));
$("lyrics").addEventListener("keydown", (e) => { if (e.key === "Enter") ACTIONS.open_lyrics(); });
// ---- 가사 직접 찾기: 처음에는 앱이 짐작한 이름으로 한 번 찾아 두고, 고쳐서 다시 찾음. 고르면 그 곡은 늘 그 가사
const LF = {n: 0, of: null};
async function lyricFind(title = "", artist = "") {
  const n = ++LF.n; $("lf-go").disabled = true; $("lf-note").textContent = "찾는 중…"; $("lf-list").replaceChildren(); $("lf-auto").hidden = !S.snap.lyrics?.picked;
  const r = await call("lyric_search", {title, artist}); if (n !== LF.n) return; $("lf-go").disabled = false; if (!title && r.title) { $("lf-title").value = r.title; $("lf-artist").value = r.artist || ""; }
  if (!r.ok) { $("lf-note").textContent = r.message || "지금은 찾지 못했어요."; return; } LF.of = r.track_id;
  $("lf-note").textContent = r.rows.length ? `이 곡은 ${fmt(r.ms)}이에요. 길이가 가까운 것이 맞을 때가 많아요.` : "찾은 가사가 없어요. 가수를 비우거나 이름을 짧게 해서 다시 찾아 보세요.";
  $("lf-list").replaceChildren(...r.rows.map((x) => { const b = el("button", {type: "button", class: x.on ? "on" : "", "aria-pressed": String(x.on)}, el("span", {class: "lf-main"}, el("b", {text: x.title}), el("small", {text: [x.artist, x.album].filter(Boolean).join(" · ")}), el("small", {class: "lf-first", text: x.first})), el("span", {class: "lf-side"}, el("span", {class: r.ms && Math.abs(x.ms - r.ms) <= 3000 ? "near" : "", text: x.ms ? fmt(x.ms) : ""}), el("small", {text: !x.timed ? "글만" : x.bent ? "어긋날 수 있음" : "시간 있음"})));
    b.addEventListener("click", async () => { const got = await call("lyric_pick", {track_id: LF.of, id: x.id}); if (!got.ok) { $("lf-note").textContent = got.message || "고르지 못했어요."; return; } $("lf-modal").hidden = true; toast(x.timed ? "이 곡은 이 가사로 보여 줄게요." : "시간이 없는 가사예요. 크게 보기에서 볼 수 있어요."); }); return el("li", {}, b); }));
}
$("lf-form").addEventListener("submit", (e) => { e.preventDefault(); const t = $("lf-title").value.trim(); if (!t) { $("lf-note").textContent = "곡 이름을 적어 주세요."; $("lf-title").focus(); return; } lyricFind(t, $("lf-artist").value.trim()); });
// ---- 곡 메뉴
const MORE_CHECKS = ["related", "lyrics", "skip_sponsors", "even", "keep_pitch"];
const LYRIC_NOTE = {ok: "앞, 지금, 다음 줄이 보여요", none: "이 곡은 시간이 맞는 가사를 찾지 못했어요", plain: "시간이 없는 가사만 있어요. 크게 보기에서 볼 수 있어요", loading: "가사를 찾는 중…", error: "지금은 가사 서비스에 닿지 않아요", off: "앞, 지금, 다음 줄이 보여요", want: "글을 먼저 보여 줄게요. 이 영상에 시간을 맞추는 중이에요", more: "가사를 더 찾는 중이에요", unfit: "이 영상에 맞는 시간을 몰라서 글만 있어요. 크게 보기에서 볼 수 있어요"};
const lyricNote = (ly) => LYRIC_NOTE[ly.state !== "none" ? ly.state : ly.plain?.length ? {want: "want", unfit: "unfit"}[ly.fit] || "plain" : ly.fit === "want" ? "more" : "none"] || "";
function secs(ms) { return `${ms > 0 ? "+" : ""}${Math.round(ms / 100) / 10}초`; }
// 재생 화면의 하트. 누르면 곡 메뉴의 '즐겨찾기에 담기'와 같은 일을 함
function drawHeart(t) {
  const song = t && songOf(t), fav = !!song && favWhere(song).length > 0, same = S.heartKey === coverKey(song || {}), at = $(S.view === "now" ? "np-heart" : "bar-heart"); S.heartKey = coverKey(song || {});
  for (const h of [$("np-heart"), $("bar-heart")]) { h.hidden = !t || t.kind === "stream"; const was = setHeart(h, fav); if (same && was !== fav && !h.hidden && h === at) MO.play("heart", () => MO.heart(h, fav)); }
}
// 하트 단추 하나를 맞추고, 그 전에 차 있었는지 돌려줌
function setHeart(h, fav) { const was = h.getAttribute("aria-pressed") === "true"; h.setAttribute("aria-pressed", String(fav)); h.title = fav ? "즐겨찾기에서 빼기" : "즐겨찾기에 담기"; h.setAttribute("aria-label", h.title); return was; }
const HEART = $("np-heart").innerHTML || "";
// 목록의 곡 줄에 있는 하트. 빈 하트는 줄 위에 마우스가 있을 때만 보이고, 담은 곡의 하트는 늘 보임
function rowHeart(song) {
  const b = el("button", {class: "heart row-heart"}); b.innerHTML = HEART; b.song = song; setHeart(b, favWhere(song).length > 0);
  b.addEventListener("click", async (e) => { e.stopPropagation(); if (song.chart && !song.url && !await chartFind(song, false)) return; toggleFav(song); }); return b;
}
// 하트 옆의 '링크 복사'. 줄 위에 마우스가 있을 때만 보임. 내 PC에만 있는 곡은 링크가 없어서 없음(우클릭 메뉴에서 곡 이름을 복사)
function rowLink(song) {
  if (song.path || !song.url && !song.chart) return null;
  const b = el("button", {class: "heart row-link", title: "링크 복사", "aria-label": `${song.title || "이 곡"} 링크 복사`, onclick: async (e) => { e.stopPropagation(); if (song.chart && !song.url && !await chartFind(song, false)) return; if (await copySong(song)) { b.classList.add("done"); clearTimeout(b.t); b.t = setTimeout(() => b.classList.remove("done"), 1600); } }});
  b.append(lineIcon(ROW_ICON.link), lineIcon("m5 12.5 4.500 4.500L19 7.500")); return b;
}
// 곡 하나의 링크를 복사. 글의 모양은 음악 공유의 '링크 복사'와 같음(앱이 정함)
async function copySong(song) {
  const r = await call("share_link", {song}); if (!r.ok) { toast(r.message); return false; }
  if (await copyText(r.text)) { toast(r.has_link ? "링크를 복사했어요." : "곡 이름을 복사했어요.", "", null, "copy"); return true; }
  $("copied-text").textContent = r.text; $("copied-note").textContent = r.note || "디스코드 채팅창에 붙여넣으면 돼요."; show("copied-modal"); saidCopied(false); return false;
}
// 목록이 새로 온 뒤: 줄의 하트를 맞추고, 방금 누른 것만 움직임. 줄이 새로 그려졌어도 누른 곡으로 찾음. 펼친 줄은 아래 버튼에 하트가 있어서(has-heart) 그것이 움직임
function paintHearts() {
  const at = S.heartAt; let hit = false;
  for (const b of document.querySelectorAll(".row-heart")) { const fav = favWhere(b.song).length > 0; setHeart(b, fav); if (at && !hit && at.was !== fav && coverKey(b.song) === at.key && b.offsetWidth) { hit = true; const row = S.openRow, h = row?.li.contains(b) && row.li.classList.contains("has-heart") && row.acts?.querySelector(".heart-i") || b; MO.play("heart", () => MO.heart(h, fav)); } }
  if (hit) S.heartAt = null;
}
function heartText(fav, text) { const i = el("span", {class: "heart-i" + (fav ? " on" : ""), "aria-hidden": "true"}); i.innerHTML = HEART; return [i, el("span", {text})]; }
// 음량 옆의 스피커: 크기에 따라 0(엑스), 1, 2. 누르면 소리를 끄고, 다시 누르면 끄기 전 크기로
function drawVol() {
  const v = Number($("volume").value), l = v < 1 ? 0 : v < 50 ? 1 : 2, b = $("mute-btn"), was = b.dataset.l; if (v > 0) S.volBack = v; if (was === String(l)) return; b.dataset.l = l;
  b.title = l ? "소리 끄기" : "소리 켜기"; b.setAttribute("aria-label", b.title); b.setAttribute("aria-pressed", String(!l)); if (was) MO.play("vol", () => MO.vol(b, Number(was), l));
}
function setVol(v) { S.volTouched = true; $("volume").value = v; $("vol-num").textContent = `${v}%`; drawVol(); MO.bars(); call("set_volume", {v: v / 100}); }
// 재생 버튼의 그림. 같은 상태면 다시 안 그림
const ICONS = {pause: '<path d="M9 5v14M15 5v14"/>', play: '<path d="m7 4 13 8-13 8z"/>'};
function playIcon(on) {
  const was = S.icon; if (was === on) return; S.icon = on; const put = () => { if (S.icon === on) $("play-icon").innerHTML = ICONS[on ? "pause" : "play"]; };
  if (was === undefined || !MO.play("play", () => MO.icon($("play-icon"), on, put))) put();
}
function renderMore() {
  const s = S.snap; if (!s?.settings) return;
  const v = s.player.speed || 1, ly = s.lyrics || {state: "off"}, t = cur();
  const song = t && songOf(t), fav = !!song && favWhere(song).length > 0; $("fav-btn").disabled = !t || t.kind === "stream"; if (S.favIc !== fav) $("fav-ic").replaceChildren(heartText(S.favIc = fav, "")[0]); $("fav-t").textContent = fav ? "담았어요" : "즐겨찾기"; $("fav-btn").title = fav ? "즐겨찾기에서 빼기" : "즐겨찾기에 담기"; $("fav-btn").setAttribute("aria-label", $("fav-btn").title);
  $("fav-btn").classList.toggle("on", fav); $("fav-btn").setAttribute("aria-pressed", String(fav)); $("stop-btn").hidden = !t?.auto || t.kind !== "web" || guest(); drawHeart(t);
  $("more-tool").hidden = !(s.app?.tools && t?.kind === "file" && t.src); $("watch-btn").hidden = !!watching() || !ytId(t?.page_url); $("mp3-btn").hidden = watching() ? !S.mp3?.busy : !(s.app?.mp3 && s.settings.mp3 && t && t.kind === "web") && !S.mp3?.busy; $("mp3-t").textContent = S.mp3?.busy ? "그만두기" : "MP3"; $("mp3-btn").classList.toggle("on", !!S.mp3?.busy); $("mp3-btn").title = S.mp3?.busy ? "MP3로 저장하기 그만두기" : "MP3로 저장"; $("mp3-btn").setAttribute("aria-label", $("mp3-btn").title); $("mp3-say").hidden = !S.mp3?.busy; $("mp3-say").textContent = S.mp3?.busy ? S.mp3.text : ""; $("mp3-row").hidden = !s.app?.mp3;
  $("more-btn").classList.toggle("on", v !== 1 || !!s.settings.related);
  for (const k of MORE_CHECKS) $(`m-${k}`).checked = !!s.settings[k];
  $("more-lyrics").textContent = t && s.settings.lyrics ? lyricNote(ly) : LYRIC_NOTE.off; $("more-ly-find").hidden = !t || !s.settings.lyrics || !["ok", "none"].includes(ly.state); $("more-ly-own").textContent = ly.picked ? "직접 고른 가사예요" : "";
  $("more-sync").hidden = !(s.settings.lyrics && ly.state === "ok"); $("sync-num").textContent = `싱크 ${secs(ly.offset_ms || 0)}`;
  $("more-ly-sum").textContent = !s.settings.lyrics ? "꺼 둠" : [ly.state === "ok" && ly.offset_ms ? `싱크 ${secs(ly.offset_ms)}` : "", ly.picked ? "직접 고른 가사" : ""].filter(Boolean).join(", ");
  showSpeed(S.speedPick ?? v); $("m-keep_pitch").disabled = guest(); if (guest()) $("m-keep_pitch").checked = s.player.keep_pitch !== false; $("more-so-sum").textContent = soundSum();      // 같이 듣기의 빠르기와 음정은 만든 사람이 정함
}
// 닫아 둔 '소리와 배속' 칸이 말해 주는 것: 처음과 다르게 해 둔 것만
function soundSum() {
  const s = S.snap, v = S.speedPick ?? (s.player.speed || 1), set = s.settings;
  return [v !== 1 ? `${v}배` : "", (guest() ? s.player.keep_pitch : set.keep_pitch) === false ? "음정 따라감" : "", set.even ? "크기 맞춤" : "", set.skip_sponsors ? "광고 넘김" : ""].filter(Boolean).join(", ");
}
// 곡 메뉴의 두 칸. 한 번에 하나만 펼쳐서 메뉴가 길어지지 않게. 연 칸은 메뉴를 닫을 때까지만
function morePart(name) {
  S.part = S.part === name ? "" : name || "";
  for (const h of document.querySelectorAll(".more-head[data-part]")) { const on = h.dataset.part === S.part; h.setAttribute("aria-expanded", String(on)); $(`more-${h.dataset.part}`).hidden = !on; }
  if (S.part) $(`more-${S.part}`).scrollIntoView?.({block: "nearest"});
}
// ---- 배속 막대. 끄는 동안에는 숫자만 바뀌고, 놓거나 잠깐 멈추면 그때 한 번만 소리에 걸림(소리는 바꿀 때마다 그 자리에서 다시 시작하므로)
function showSpeed(v) {
  const text = v === 1 ? "보통" : `${v}배`;
  if (Number($("speed").value) !== v) $("speed").value = v;
  $("speed").setAttribute("aria-valuetext", text); $("speed-num").textContent = text; $("speed").disabled = guest(); $("speed-normal").disabled = v === 1 || guest();
}
function pickSpeed(v, wait) { S.speedPick = v; showSpeed(v); clearTimeout(S.speedT); S.speedT = setTimeout(applySpeed, wait); }
async function applySpeed() {
  const v = S.speedPick; if (v == null) return;
  try {
    const r = v === (S.snap.player.speed || 1) ? {ok: true} : await call("set_speed", {v});
    if (r.ok) S.snap.player.speed = v; else toast(r.message);
  } finally { if (S.speedPick === v) S.speedPick = null; }      // 그 사이 또 움직였으면 그 값이 이어서 걸림
  renderNow(); renderMore();
}
function openMore(on) {
  const p = $("more-panel"), b = $("more-btn"); if (on === !p.hidden) return;
  if (on) { openOut(false); S.snap?.app?.outputs && call("outputs").then((r) => { if (r.ok) $("more-out-name").textContent = outName(r); }); $("more-out").hidden = !S.snap?.app?.outputs; }
  S.part = ""; morePart(""); p.hidden = !on; b.setAttribute("aria-expanded", String(on)); if (on) hang(p, b);
}
function hang(p, b) {                       // 버튼에 붙여 펼침
  const r = b.getBoundingClientRect(), st = p.style,
    up = r.top > window.innerHeight / 2;     // 버튼이 위쪽 구석에 있으면 아래로 펼침
  st.right = `${Math.max(8, Math.min(window.innerWidth - r.right, window.innerWidth - p.offsetWidth - 8))}px`; st.bottom = up ? `${window.innerHeight - r.top + 8}px` : "auto"; st.top = up ? "auto" : `${r.bottom + 6}px`;
  st.maxHeight = `${Math.max(120, up ? r.top - 16 : window.innerHeight - r.bottom - 14)}px`;
}
// 창의 X를 눌렀을 때. 떴다고 바로 알려야 앱이 기다림(안 알리면 2초 뒤에 그냥 닫힘)
const STAY = {tray: ["작업표시줄에 남기기", "노래가 계속 나와요. 시계 옆 아이콘을 누르면 다시 열려요."], dock: ["앱은 켜 두기", "노래가 계속 나와요. 독의 아이콘을 누르면 다시 열려요."]};
function askLeave() {
  const [name, how] = STAY[S.snap.app?.stay] || STAY.tray; ACTIONS.close_modal(); EMO.close(); openMore(false); openOut(false);
  $("leave-where").textContent = name; $("leave-how").textContent = how; $("leave-keep").checked = false; show("leave-modal"); call("close_app", {mode: "asked"}); $("leave-tray").focus();
}
// ---- 출력 장치. 열 때마다 새로 물어보고, 열어 둔 동안에는 2초마다(꽂으면 바로 보이게)
const outName = (r) => r.devices.find((d) => d.id === r.now)?.name || "";
function openOut(on) {
  const p = $("out-panel"), b = $("out-btn"); if (on === !p.hidden) return;
  clearInterval(S.outT); if (on) { openMore(false); $("out-list").replaceChildren(); S.outKey = ""; }
  p.hidden = !on; b.setAttribute("aria-expanded", String(on)); if (!on) return;
  hang(p, b.offsetWidth ? b : $("more-btn")); loadOut(true); S.outT = setInterval(loadOut, 2000);
}
async function loadOut(first) { const r = await call("outputs"); if (!$("out-panel").hidden) drawOut(r, first === true); }
function drawOut(r, first) {
  const key = JSON.stringify(r); if (S.outKey === key) return; S.outKey = key;
  const note = $("out-note"); note.hidden = r.ok && r.devices.length > 0 && !r.missing; note.textContent = !r.ok ? r.message || "소리 장치를 볼 수 없어요." : !r.devices.length ? "소리가 나갈 장치가 없어요. 꽂으면 여기에 보여요." : "고른 장치가 빠져 있어서 기본 장치로 나와요. 다시 꽂으면 돌아가요."; if (!r.ok) return $("out-list").replaceChildren();
  const box = $("out-list"), had = box.contains(document.activeElement) ? document.activeElement.dataset.id : null;
  const row = (id, name, small, on, off) => el("button", {type: "button", role: "radio", "aria-checked": String(on), "data-id": id, disabled: off || null, onclick: async () => { const x = await call("set_output", {id}); if (x.ok) drawOut(x); else { toast(x.message); loadOut(); } }}, el("span", {text: name}, small ? el("small", {text: small}) : null), el("i", {"aria-hidden": "true"}));
  box.replaceChildren(row("", "컴퓨터 기본 설정", r.default, !r.chosen), ...r.devices.map((d) => row(d.id, d.name, "", r.chosen === d.id)), r.missing ? row(r.chosen, r.missing, "지금은 빠져 있어요", true, true) : "");
  const at = first ? box.querySelector("[aria-checked=true]") : had !== null && box.querySelector(`[data-id="${CSS.escape(had)}"]`); if (at) at.focus();
}
// ---- 음악 고르기. 칼리와 같이 쓰는 목록(디스코드와 같음)과 이 PC에만 있는 목록을 같이 보여 줌
const ytId = (u) => (/(?:youtube\.com\/(?:watch\?(?:[^#\s]*&)?v=|shorts\/|live\/|embed\/)|youtu\.be\/)([\w-]{11})(?![\w-])/.exec(u || "") || [])[1] || "";
function sameSong(a, b) { if (a.path || b.path) return a.path === b.path; const x = ytId(a.url), y = ytId(b.url); return x && y ? x === y : a.url === b.url; }
function songOf(t) { const s = {title: t.title, artist: t.artist, duration_ms: t.duration_ms}; return t.kind === "web" ? {...s, url: t.page_url} : {...s, path: t.src}; }
const lib = () => S.snap?.library || {state: "login", karly: {favorites: [], playlists: [], history: [], picks: {items: []}, genres: []}, pc: {favorites: [], playlists: []}, recent: [], mine: {top: [], genres: [], finding: 0}};
const FAVS = new WeakMap(), favKeys = (list) => { let s = FAVS.get(list); if (!s) FAVS.set(list, s = new Set(list.map(coverKey))); return s; };      // 줄마다 묻는 것이라 한 번만 셈
function favWhere(song) { const l = lib(), key = coverKey(song); return key ? ["karly", "pc"].filter((w) => l[w].favorites && favKeys(l[w].favorites).has(key)) : []; }
function allLists() { const l = lib(); return [...(l.karly.playlists || []).map((p) => ({...p, where: "karly"})), ...l.pc.playlists.map((p) => ({...p, where: "pc"}))]; }
const LIB_NOTE = {login: "로그인하면 디스코드에서 담아 둔 목록이 여기에도 보여요. 지금 담는 곡은 이 PC에만 남아요.", old: "칼리 쪽을 새로 넣으면 디스코드의 목록이 여기에도 보여요. 지금 담는 곡은 이 PC에만 남아요.",
  offline: "칼리에 연결되지 않아서 마지막으로 본 목록이에요. 틀 수는 있고, 고치는 건 연결된 뒤에 할 수 있어요.", loading: "칼리에게서 목록을 받는 중…", ok: ""};
async function act(op, args, done) { if (/remove|del/.test(op)) MO.gone = Date.now(); const r = await call("lib_act", {op, ...args}); toast(r.ok ? done : r.message); return r; }
// 우다다 누름: 방금 한 그 일을 또 부르면 true(안 함). 누르는 것이 이어지는 동안은 계속 안 하고, ms쯤 쉬었다 누르면 다시 함
const MASH = new Map(); function mashed(key, ms = 600) { const now = Date.now(), was = MASH.get(key) || 0; if (MASH.size > 60) MASH.clear(); MASH.set(key, now); return now - was < ms; }
const putFile = async (path, play) => mashed(`${play}|${path}`) ? undefined : call("add_files", play ? {files: [path], play: true} : {files: [path]});
async function playSongs(songs, mode, home = "") { if (mashed(`${mode}|${songs.length}|${songs[0]?.url || songs[0]?.path || songs[0]?.title}`)) return; const r = await call("lib_play", {songs, mode, home}); toast(r.ok ? (mode === "next" ? "다음 곡으로 넣었어요." : mode === "queue" ? `${r.added}곡을 대기열에 넣었어요.` : "") + (r.missing ? ` ${r.missing}곡은 파일이 없어졌어요.` : "") : r.message); }
// 곡을 누르면 바로 틀지 않고 그 줄 아래에 할 일을 펼침(한 번에 한 곡). S.openSong은 펼친 줄의 이름이라, 목록이 새로 와도 그대로 펼쳐짐
function onEnter(node, label, fk, fn) {
  for (const [k, v] of Object.entries({role: "button", tabindex: "0", "aria-label": label})) node.setAttribute(k, v);
  node.dataset.fk = fk; node.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === node) { e.preventDefault(); fn(); } });      // 스페이스는 어디서나 재생과 멈춤
}
// 어디에 담을지는 앱이 정함(core.py _add_fav): 칼리에 자리가 있으면 칼리, 아니면 이 PC. 하트는 담긴 것을 보고 나서 참
const HEARTS = new Set(), FAV_MAX = 20;
async function toggleFav(song) {
  if (mashed("fav", 350)) return;                                                  // 뺀 줄이 없어지면 다음 곡의 하트가 그 자리로 옴: 우다다 눌러서 줄줄이 빠지지 않게
  const key = coverKey(song); if (HEARTS.has(key)) return; HEARTS.add(key);      // 대답이 오기 전에 또 누른 것
  const on = favWhere(song), say = (text, label, fn) => toast(text, label, fn, "fav"), add = async (more) => { const r = await call("lib_act", {op: "fav_add", song, ...more}); if (r.busy) return; say(!r.ok ? r.message : r.full ? `칼리에는 ${FAV_MAX}곡까지라, 이제부터는 이 PC에 담아요.` : r.where === "karly" ? "즐겨찾기에 담았어요. 디스코드에서도 보여요." : "즐겨찾기에 담았어요."); };
  S.heartAt = {key, was: on.length > 0};
  try {
    if (!on.length) return await add();
    MO.gone = Date.now(); for (const where of on) { const r = await call("lib_act", {op: "fav_remove", where, song}); if (!r.ok) return say(r.message); }
    say("즐겨찾기에서 뺐어요.", "되돌리기", () => add(on.includes("karly") ? {} : {where: "pc"}));
  } finally { HEARTS.delete(key); }
}
async function moveFav(song, to) { MO.gone = Date.now(); const r = await call("lib_act", {op: "fav_move", where: to, song}); toast(!r.ok ? r.message : to === "karly" ? "이제 디스코드에서도 보여요." : "이 PC로 옮겼어요. 디스코드에서는 안 보여요.", "", null, "fav"); }
function openPlModal(song, many) { S.plSong = song; S.plMany = many?.length > 1 || many?.some(unmet) ? many : null; $("pl-new").value = ""; renderPlChoices(); show("pl-modal"); }
// 들은 곡의 장르를 직접 옮기는 창. s: 장르 목록의 곡(own이면 이미 직접 옮긴 것), now: 지금 있는 목록
async function moveGenre(s, to, back, all) {
  const song = {title: s.title, artist: s.artist, url: s.url}, r = await call("lib_act", {op: "genre_move", song, genre: to, ...(all ? {all: true} : {})}); if (!r.ok) return toast(r.message || "옮기지 못했어요.");
  if (all) return toast(to ? `${r.who} 노래 ${r.n}곡을 '${to}'로 옮겼어요. 앞으로 듣는 곡도 여기로 가요.` : `${r.who} 노래를 다시 알아서 나눠요.`, "되돌리기", async () => { const u = await call("lib_act", {op: "genre_move", song, genre: "", undo: true}); toast(u.ok ? "되돌렸어요." : "되돌리지 못했어요."); });
  toast((to ? `'${to}'로 옮겼어요.` : "알아서 나누기로 되돌렸어요.") + (r.along ? ` 같은 가수나 채널의 ${r.along}곡도 같이 갔어요.` : ""), back === undefined ? "" : "되돌리기", () => moveGenre(s, back));
}
function openGenreModal(s, now) {
  const has = lib().mine.genres.filter((g) => g.name), n = (name) => has.find((g) => g.name === name)?.count || 0, names = [...new Set([...has.map((g) => g.name), ...(lib().mine.names || [])])], was = s.own ? now : "";
  $("genre-song").textContent = [s.title, s.artist].filter(Boolean).join(" · "); const all = $("genre-who"), go = (to) => { hide("genre-modal"); moveGenre(s, to, was, !to && !s.own ? true : all.checked); };
  all.checked = false; $("genre-who-row").hidden = !s.who; $("genre-who-text").textContent = `${s.who} 노래 모두 (${s.who_n}곡)`;
  const say = () => { $("genre-note").textContent = all.checked ? "앞으로 듣는 이 가수의 노래도 고른 장르로 가요." : s.by_who ? `${s.who} 노래는 지금 모두 '${now}'로 가요. 이 곡만 따로 옮길 수도 있어요.` : "이 곡만 옮기고, 앱을 껐다 켜도 그대로예요."; for (const b of $("genre-choices").querySelectorAll("button")) b.disabled = b.classList.contains("on") && (!all.checked || !!s.by_who); }; all.onchange = say;
  $("genre-choices").replaceChildren(...names.map((name) => el("button", {class: "pl-choice" + (name === now ? " on" : ""), disabled: name === now ? "" : null, onclick: () => go(name)}, el("span", {text: name}), el("small", {text: name === now ? "지금" : n(name) ? `${n(name)}곡` : ""}))));
  say(); $("genre-back").hidden = !s.own && !s.by_who; $("genre-back").textContent = s.own ? "알아서 나누기로 되돌리기" : `${s.who} 노래를 알아서 나누기로 되돌리기`; $("genre-back").onclick = () => go(""); show("genre-modal");
}
// 펼친 줄의 버튼: 한 줄로. 글이 있는 것은 앞의 둘뿐이고 나머지는 아이콘(이름은 마우스를 올리면 뜨고, 읽어 주는 기능에도 감). 좁으면 앞의 둘도 아이콘
const ROW_ICON = {tool: "M4 9h16v10.500H4zM9 9V6.500A1.500 1.500 0 0 1 10.500 5h3A1.500 1.500 0 0 1 15 6.500V9M4 13.500h16", play: "m8 5 11 7-11 7z", queue: "M4 6h16M4 12h9M4 18h9M18 11v8M14 15h8", watch: "M3 5h18v12H3zM8 21h8M10.500 8.500l4 2.500-4 2.500z", pl: "M4 5h16v14H4zM12 9v6M9 12h6", move: "M4 4h7l9 9-7 7-9-9zM8.500 8.500v.01", stop: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M5.800 5.800l12.400 12.400", shift: "M4 8h15M15 4l4 4-4 4M20 16H5M9 12l-4 4 4 4", link: "M10 14a4 4 0 0 0 5.700 0l3.300-3.300a4 4 0 0 0-5.700-5.700l-1 1M14 10a4 4 0 0 0-5.700 0L5 13.300A4 4 0 0 0 10.700 19l1-1", wish: "M9.500 17.500V6l8.500-2v7M9.500 17.500a2.500 2.500 0 1 1-5 0 2.500 2.500 0 0 1 5 0M18 14v6M15 17h6",
  remove: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"};
function lineIcon(d) { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", d); s.append(p); return s; }
const crossIcon = () => lineIcon("m7 7 10 10M17 7 7 17");
function songActs(row) {
  const {song, key, opts} = row, fav = favWhere(song).length > 0, b = (id, text, cls, fn, more = {}) => { const x = el("button", {class: `btn small ${cls} ${["play", "wish", "queue"].includes(id) ? "worded" : "act-ic"}`, title: text, "aria-label": text, "data-fk": `${key}|${id}`, onclick: song.chart && !song.url ? async () => { if (await chartFind(song, ["play", "wish", "queue"].includes(id))) fn(); } : fn, ...more}); if (ROW_ICON[id]) x.append(lineIcon(ROW_ICON[id])); x.append(el("span", {text})); return x; };
  const heart = opts.fav === false ? null : b("fav", fav ? "즐겨찾기에서 빼기" : "즐겨찾기에 담기", "ghost", () => toggleFav(song), {"aria-pressed": String(fav)}); if (heart) { heart.replaceChildren(...heartText(fav, "즐겨찾기")); }
  return el("div", {class: `song-acts ${[opts.move, opts.stop, opts.shift, opts.remove].filter(Boolean).length > 1 ? "many" : ""}`, role: "group", "aria-label": `${song.title}에 할 일`},
    canWish() && !song.path ? b("wish", "신청하기", "", () => { openSong(null); askWish(song); }) : b("play", "지금 재생", "", () => { openSong(null); playSongs([song], "play", opts.home); }), b("queue", "대기열에 추가", "ghost", () => { openSong(null); playSongs([song], "queue", opts.home); }), heart,
    ytId(song.url) ? b("watch", watching() ? "다음 영상에 넣기" : "영상으로 보기", "ghost beta", () => { openSong(null); watchSong(song); }, {"aria-label": `${watching() ? "다음 영상에 넣기" : "영상으로 보기"} (베타)`, title: `${watching() ? "다음 영상에 넣기" : "영상으로 보기"} (베타)`}) : null,
    b("pl", "플레이리스트에 추가", "ghost", () => openPlModal(song)), b("link", song.path ? "곡 이름 복사" : "링크 복사", "ghost", () => copySong(song)), song.path && S.snap.app?.tools ? b("tool", "도구로 열기", "ghost", () => { openSong(null); TOOLS.openWith([song.path]); }) : null, opts.move ? b("move", "장르 옮기기", "ghost", opts.move) : null, opts.stop && song.url ? b("stop", "이런 곡은 그만", "ghost", opts.stop) : null, opts.shift ? b("shift", opts.shift.text, "ghost", opts.shift.go) : null, opts.remove ? b("remove", "제거", "danger-ghost", opts.remove) : null);
}
function showActs(row, on) { row.li.classList.toggle("open", on); row.li.classList.toggle("has-heart", on && row.opts.fav !== false); row.main.setAttribute("aria-expanded", String(on)); row.acts?.remove(); row.acts = on ? songActs(row) : null; if (on && row.opts.card) row.li.after(row.acts); else if (on) row.li.append(row.acts); }      // 커버로 볼 때는 그 줄 아래에 넓게
function openSong(row) {
  const was = S.openRow; S.openRow = row; S.openSong = row ? row.key : null;
  if (was) { const held = was.acts?.contains(document.activeElement); showActs(was, false); if (held) was.main.focus({preventScroll: true}); }
  if (row) { showActs(row, true); (row.opts.card ? row.acts : row.li).scrollIntoView?.({block: "nearest"}); }
}
function songRow(s, key, opts) {
  const {title, artist = "", duration_ms = 0, url, path, thumb, chart} = s, song = chart ? s : {title, artist, duration_ms, ...(path ? {path} : {url})};
  const badges = [opts.plays && s.n ? el("span", {class: "plays", text: `${s.n}번`, title: `${s.n}번 들었어요`}) : null, opts.where === "pc" ? el("span", {class: "badge", text: "이 PC에서만"}) : null].filter(Boolean);
  const li = trackRow({...song, thumb, ...(chart ? {url: "", duration_ms: 0} : {})}, 0, false, () => {}, badges.length ? el("span", {class: "row-acts"}, ...badges) : null), row = {li, main: li.querySelector(".tl-main"), key, song, opts};
  li.classList.add("song"); li.row = row; li.querySelector(".tl-main").after(...[rowLink(song), rowHeart(song)].filter(Boolean)); if (chart) { li.dataset.song = coverKey(song); li.prepend(el("span", {class: "rank", text: String(opts.rank)})); }
  const flip = () => { if (opts.sel && S.sel) return togglePick(li); openSong(S.openRow === row ? null : row); };
  if (opts.sel) { li.dataset.sel = key; li.selSong = song; li.prepend(el("span", {class: "sel-tick", "aria-hidden": "true"})); }
  li.addEventListener("click", (e) => { if (opts.sel && !e.target.closest(".song-acts") && (S.sel || e.ctrlKey || e.metaKey || e.shiftKey)) return togglePick(li, e.shiftKey); if (e.detail < 2 && !e.target.closest(".song-acts")) flip(); });      // 두 번 눌러도 펼쳐진 채
  onEnter(row.main, [title, artist, opts.plays && s.n ? `${s.n}번 들음` : ""].filter(Boolean).join(", "), key, flip); row.main.setAttribute("aria-expanded", "false");
  if (opts.why) li.querySelector(".tl-sub").textContent = [artist, opts.why].filter(Boolean).join(" · ");
  if (opts.at) { const sp = el("span", {class: "ago", title: new Date(opts.at).toLocaleString()}), say = () => { const t = agoText(opts.at, opts.card); if (sp.textContent !== t) sp.textContent = t; }; say(); sp.say = say; li.append(sp); }
  if (S.openSong === key) { S.openRow = row; showActs(row, true); }
  return li;
}
// id: 목록 이름. optsOf(곡): {where, remove, fav, plays}. 같은 곡이 두 번 있어도 줄마다 이름이 다름
function songList(id, songs, empty, optsOf = () => ({}), more = {}) {
  const seen = {}, cards = more.card && songs.length;
  const ol = el("ol", {class: cards ? "track-list covers" : "track-list"}, ...(songs.length ? songs.map((s) => { const k = `${id}|${s.chart ? `c:${s.chart}` : coverKey(s)}`, n = seen[k] = (seen[k] || 0) + 1; return songRow(s, `${k}|${n}`, {...more, ...optsOf(s)}); }) : [el("li", {class: "muted", text: empty})]));
  const r = S.openRow; if (cards && r?.acts && ol.contains(r.li)) r.li.after(r.acts); return ol;      // 카드로 볼 때 펼친 곡의 버튼은 그 줄 아래에 넓게
}
// 누르면 열리는 목록 한 줄(플레이리스트, 장르)
function groupRow(fk, title, sub, first, open, extra) {
  const li = trackRow({title, artist: sub, duration_ms: 0, url: first?.url, path: first?.path, thumb: first?.thumb}, 0, false, () => {}, extra); li.classList.add("song"); delete li.dataset.song; li.dataset.group = fk;      // 첫 곡의 그림을 빌렸을 뿐 그 곡은 아님
  li.addEventListener("click", open); onEnter(li.querySelector(".tl-main"), `${title}, ${sub}`, fk, open); return li;
}
function playAll(songs, home) { return songs.length ? el("div", {class: "row pick-acts"}, el("button", {class: "btn small", text: "모두 재생", onclick: () => playSongs(songs, "play", home)}), el("button", {class: "btn ghost small", text: "모두 대기열에", onclick: () => playSongs(songs, "queue", home)})) : null; }
function backTo(clear, draw = renderPick) { return el("button", {class: "btn ghost small", text: "← 목록", "data-fk": "back", onclick: () => { clear(); draw(); $("main").scrollTop = 0; }}); }
// 들은 때. 적혀 있지 않거나 앞날이면(PC 시계가 바뀐 것) 짐작하지 않고 0
function heardAt(s) { const at = Number(s.at) || 0; return at > 0 && at * 1000 < Date.now() + 120000 ? at * 1000 : 0; }
const dayStart = (ms) => { const d = new Date(ms); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); };
const daysAgo = (ms) => Math.max(0, Math.round((dayStart(Date.now()) - dayStart(ms)) / 86400000));
function dateText(ms) { const d = new Date(ms); return `${d.getFullYear() === new Date().getFullYear() ? "" : `${d.getFullYear()}년 `}${d.getMonth() + 1}월 ${d.getDate()}일`; }
function dayName(ms) { const n = daysAgo(ms); return n === 0 ? "오늘" : n === 1 ? "어제" : `${dateText(ms)} ${"일월화수목금토"[new Date(ms).getDay()]}요일`; }
// 날짜 제목이 있는 목록에서는 어제부터 시각, 제목이 없는 커버에서는 날짜
function agoText(ms, card) {
  const m = Math.max(0, Math.floor((Date.now() - ms) / 60000)), d = new Date(ms), h = d.getHours();
  if (daysAgo(ms) === 0 || m < 60) return m < 1 ? "방금" : m < 60 ? `${m}분 전` : `${Math.floor(m / 60)}시간 전`;
  return card ? (daysAgo(ms) === 1 ? "어제" : dateText(ms)) : `${h < 12 ? "오전" : "오후"} ${h % 12 || 12}:${String(d.getMinutes()).padStart(2, "0")}`;
}
// ---- 음악 고르기와 대기열에서 여러 곡 고르기: 선택 버튼, Ctrl+A(Mac은 Cmd+A), Ctrl나 Shift를 누른 채 누르기. S.sel은 고른 줄의 이름들(대기열은 곡의 번호), 고르는 중이 아니면 null
S.sel = null; S.selAt = ""; S.selBase = null; S.selBusy = ""; S.selRun = 0;      // selAt: Shift로 이을 첫 곡, selBase: 그 곡을 눌렀을 때까지 골라 둔 곡들, selRun: 몇 번째 고르기인지(끝난 일이 그 뒤에 새로 고른 것을 풀지 않게)
const SEL_AT = {pick: ["pick-body", "sel-bar", "sel-btn", "sel-n"], queue: ["queue-list", "q-sel-bar", "q-sel-btn", "q-sel-n"]}, selAt = () => SEL_AT[S.view === "queue" ? "queue" : "pick"].map($);
const selRows = () => [...selAt()[0].querySelectorAll("li")].filter((li) => li.dataset.sel), selOn = () => (S.view === "queue" && !guest() || S.view === "pick" && !!$("pick-body").querySelector("li[data-sel]")) && !!S.snap && !locked();
const canDrop = (li) => S.view === "queue" || !!li.row?.opts.remove;
// range: Shift를 누른 채. 그냥 눌러서 펼쳐 둔 곡이 있으면 그 곡부터 이어짐
function selStart(range) { if (S.sel) return; const at = range && S.openRow?.li.dataset.sel || ""; if (S.openRow) openSong(null); S.sel = new Set(at ? [at] : []); S.selAt = at; S.selBase = new Set(S.sel); S.selRun++; }
function selEnd(run = S.selRun) { if (!S.sel || run !== S.selRun) return; S.sel = null; S.selAt = ""; paintSel(); }
function togglePick(li, range) {
  selStart(range); const rows = selRows(), at = rows.findIndex((x) => x.dataset.sel === S.selAt), i = rows.indexOf(li), key = li.dataset.sel;
  if (range && at >= 0) S.sel = new Set([...S.selBase || [], ...rows.slice(Math.min(at, i), Math.max(at, i) + 1).map((x) => x.dataset.sel)]);      // 앞서 Shift로 이은 것은 버리고 첫 곡부터 다시. 하나씩 고른 곡은 그대로
  else { if (!S.sel.delete(key)) S.sel.add(key); S.selAt = key; S.selBase = new Set(S.sel); }
  paintSel();
}
function selAll() { selStart(); const rows = selRows(), all = rows.every((x) => S.sel.has(x.dataset.sel)); S.sel = new Set(all && rows.length ? [] : rows.map((x) => x.dataset.sel)); S.selAt = ""; paintSel(); }
document.addEventListener("mousedown", (e) => { if (!e.shiftKey || e.button || !selOn() || !e.target.closest("li[data-sel]")) return; e.preventDefault(); document.activeElement?.blur?.(); });      // Shift로 누를 때 사이의 글이 파랗게 골라지지 않게
function paintSel() {
  const on = !!S.sel && selOn(), rows = on ? selRows() : [], [box, bar, btn, say] = selAt(), pick = S.view === "pick"; box.classList.toggle("selecting", on);
  if (on) { const have = new Set(rows.map((x) => x.dataset.sel)); for (const k of [...S.sel]) if (!have.has(k)) S.sel.delete(k); }      // 목록에서 없어진 곡
  for (const li of selRows()) { const mine = on && S.sel.has(li.dataset.sel), m = li.querySelector(".tl-main"); li.classList.toggle("sel", mine); if (on) m.setAttribute("aria-pressed", String(mine)); else m.removeAttribute("aria-pressed"); if (S.view === "queue") for (const [k, v] of [["role", "button"], ["tabindex", "0"]]) on ? m.setAttribute(k, v) : m.removeAttribute(k); }
  const n = on ? S.sel.size : 0; bar.hidden = !on; btn.textContent = on ? "선택 끝내기" : "선택"; btn.setAttribute("aria-pressed", String(on)); btn.hidden = btn.disabled = !on && !selRows().length;
  if (!on) return;
  say.textContent = S.selBusy || (n ? `${n}곡 골랐어요` : "곡을 눌러서 골라요"); const out = rows.filter(canDrop);
  for (const b of bar.querySelectorAll("[data-sel]")) { const k = b.dataset.sel; b.disabled = k !== "end" && !!S.selBusy || (k === "end" ? false : k === "all" ? !rows.length : k === "remove" ? !out.some((li) => S.sel.has(li.dataset.sel)) : !n); if (k === "all") b.textContent = n && n === rows.length ? "모두 풀기" : "모두 고르기"; if (k === "remove") b.hidden = !out.length; if (k === "fav") b.hidden = pick && S.pickTab === "fav"; }
}
// 목록에서 빼기(한 곡이든 여러 곡이든). 어느 목록이든 되돌릴 수 있음
const OUT = {recent: ["recent_remove", "최근 목록에서 뺐어요."], fav: ["fav_remove", "즐겨찾기에서 뺐어요."], pl: ["pl_remove", "이 플레이리스트에서 뺐어요."], today: ["top_remove", "추천곡에서 뺐어요. 또 들으면 1번부터 다시 세요."], genre: ["genre_remove", "장르 목록에서 뺐어요."]};
async function dropSongs(songs) {
  const [op, said] = OUT[S.pickTab] || [], run = S.sel ? S.selRun : 0, ref = op === "pl_remove" ? {where: S.openPl.where, pl: S.openPl.id} : {}; if (!op || !songs.length || S.dropping) return;
  S.dropping = true; if (run) { S.selBusy = "빼는 중…"; paintSel(); } MO.gone = Date.now(); let r = {};
  try { r = await call("lib_bulk", {op, songs, ...ref}); } finally { S.dropping = false; if (run) S.selBusy = ""; }
  if (r.ok) { if (S.openRow && songs.some((s) => coverKey(s) === coverKey(S.openRow.song))) openSong(null); if (run) selEnd(run); } paintSel();      // 새 목록이 오기 전에 또 눌러도 할 일이 없게
  if (!r.ok) return toast(r.message); if (r.n === 0) return; const n = r.n ?? songs.length;
  toast((songs.length > 1 ? `${n}곡을 ` : "") + said + (r.left ? ` ${r.left}곡은 못 뺐어요. ${r.why || ""}` : ""), "되돌리기", async () => { MO.gone = Date.now(); toast((await call("lib_undo", {no: r.undo})).message); }, "gone");      // 되돌리기는 마지막에 뺀 것 하나뿐이라 알림도 하나
}
// 인기차트의 곡은 고른 다음에야 유튜브에서 찾음(unmet: 아직 안 찾은 곡). 여러 곡이면 하나씩, 찾는 대로 each에 넘김. 취소를 누르거나 세 번 이어서 안 되면 멈춤
const unmet = (s) => !!s.chart && !s.url;
async function meet(songs, each) {
  const found = []; let no = 0, row = 0, why = ""; S.selStop = false;
  try {
    for (const [i, s] of songs.entries()) {
      if (unmet(s)) { S.selBusy = `유튜브에서 찾는 중… ${i + 1}/${songs.length}`; paintSel(); let r = {}; try { r = await call("chart_song", {id: s.chart}); } catch {} if (r.ok) { row = 0; chartGot(s, r.song); } else { no++; why = r.message || ""; if (++row > 2) { no += songs.slice(i + 1).filter(unmet).length; found.push(...songs.slice(i + 1).filter((x) => !unmet(x))); break; } } }
      if (S.selStop) break; if (!unmet(s)) { found.push(s); await each?.(s); }
    }
  } finally { S.selBusy = ""; paintSel(); }
  return {found, no, why, stopped: S.selStop};
}
async function queueSongs(songs, home) {
  const run = S.selRun; let n = 0;
  if (songs.some(unmet)) {
    const r = await meet(songs, async (s) => { if ((await call("lib_play", {songs: [s], mode: "queue"})).ok) n++; }); selEnd(run);      // 찾는 대로 하나씩: 다 찾을 때까지 기다리지 않게
    return toast(r.stopped ? n ? `${n}곡까지 대기열에 넣고 멈췄어요.` : "그만뒀어요." : !n ? r.why || "유튜브에서 찾지 못했어요." : `${n}곡을 대기열에 넣었어요.${r.no ? ` ${r.no}곡은 유튜브에서 찾지 못했어요.` : ""}`);
  }
  S.selBusy = "넣는 중…"; paintSel(); let r = {}; try { r = await call("lib_play", {songs, mode: "queue", home: home || ""}); } finally { S.selBusy = ""; paintSel(); }
  toast(r.ok ? `${r.added}곡을 대기열에 넣었어요.${r.missing ? ` ${r.missing}곡은 파일이 없어졌어요.` : ""}` : r.message); if (r.ok) selEnd(run);
}
// 고른 곡을 한 번에 담기. 칼리의 목록에는 한 곡씩 천천히 보내므로 몇 곡째인지 보여 줌
async function addMany(args, songs, name) {
  const run = S.selRun; let no = 0; if (S.selBusy) return;
  if (songs.some(unmet)) { const m = await meet(songs); if (m.stopped) return toast("그만뒀어요."); if (!m.found.length) return toast(m.why || "유튜브에서 찾지 못했어요."); songs = m.found; no = m.no; }
  S.selBusy = "담는 중…"; paintSel(); let r;
  try { r = await call("lib_bulk", {...args, songs}); } finally { S.selBusy = ""; paintSel(); }
  toast((r.added ? `${name}: ${r.message}` : r.message) + (no ? ` ${no}곡은 유튜브에서 찾지 못했어요.` : "")); if (r.ok) selEnd(run);
}
async function selAct(k) {
  if (k === "end") { S.selStop = true; return selEnd(); } if (k === "all") return selAll();
  const rows = selRows().filter((li) => S.sel?.has(li.dataset.sel)); if (!rows.length || S.selBusy) return;
  if (S.view === "queue") return k === "pl" ? openPlModal(rows[0].selSong, rows.map((li) => li.selSong)) : queueMany(k, rows.map((li) => li.dataset.sel));
  if (k === "remove") return dropSongs(rows.filter(canDrop).map((li) => li.selSong));
  const seen = new Set(), songs = rows.map((li) => li.selSong).filter((s) => { const x = coverKey(s); return !seen.has(x) && seen.add(x); });      // 같은 곡이 두 번 있어도 한 번만, 보이는 차례대로
  if (k === "queue") return queueSongs(songs, rows[0].row.opts.home); if (k === "fav") return addMany({op: "fav_add"}, songs, "즐겨찾기"); if (k === "pl") return openPlModal(songs[0], songs);
}
// Delete 키(Mac은 지우기 키가 Backspace로 옴): 고르는 중이면 아래 막대의 제거(대기열은 빼기), 한 곡을 펼쳐 두었으면 그 곡의 제거를 누른 것. 그 버튼이 없거나 못 누를 때는 아무 일도 없음
const isMac = /Mac/.test(navigator.platform || ""), delKey = (e) => (e.key === "Delete" || isMac && e.key === "Backspace") && !e.ctrlKey && !e.metaKey && !e.altKey && !e.shiftKey;
function pressDrop() {
  const b = S.sel ? selAt()[1].querySelector("[data-sel=remove]") : S.view === "pick" && S.openRow?.opts.remove ? S.openRow.acts?.querySelector(".danger-ghost") : null;
  if (b && !b.hidden && !b.disabled) b.click();
}
async function queueMany(op, ids) {                                                 // 대기열에서 고른 곡을 한 번에: 지금 곡 바로 다음에(보이는 차례대로), 빼기(되돌릴 수 있음)
  selEnd(); if (op === "remove") MO.Q.mark("drop"); else MO.Q.mark(); const r = await call("queue_many", {op, ids}); if (!r.ok) return r.message && toast(r.message);
  if (op === "next") return toast(`${r.n}곡을 지금 곡 다음으로 옮겼어요.`);
  if (op === "remove") toast(`${r.n}곡을 대기열에서 뺐어요.`, "되돌리기", async () => { MO.Q.mark(); const u = await call("queue_many", {op: "undo", ids: []}); toast(u.ok ? "되돌렸어요." : "되돌리지 못했어요."); });
}
// 대기열을 플레이리스트로: 지금 곡과 앞으로 나올 곡을 보이는 차례대로. 이름은 날짜로 채워 두고 고치게
function keepQueue() {
  const s = S.snap, ids = [...new Set([...(s.index >= 0 ? [s.index] : []), ...queueParts(s).next])], songs = ids.map((i) => songOf(s.queue[i])); if (!songs.length) return toast("저장할 곡이 없어요.");
  openPlModal(songs[0], songs); const d = new Date(), box = $("pl-new"); box.value = `${d.getMonth() + 1}월 ${d.getDate()}일 대기열`; box.focus(); box.select?.();
}
// ---- 오늘의 추천: 탭을 열 때 앱에 물어봄(앱이 하루에 한 번만 만듦). 다시 고르기는 1분에 한 번
const TODAY = {day: "", songs: [], busy: false, message: "", empty: false};
async function loadToday(again) {
  if (TODAY.busy) return; TODAY.busy = true; TODAY.day = new Date().toDateString(); if (again) renderPick();
  let r = {}; try { r = await call("today", again ? {again: true} : {}); } catch {}
  Object.assign(TODAY, {busy: false, songs: r.songs || [], empty: !!r.empty, message: r.ok ? "" : r.message || "지금은 추천을 받지 못했어요."}); if (again && !r.ok) toast(TODAY.message); renderPick();
}
// 이런 곡은 그만: 곡 하나만인지, 그 가수의 곡 모두인지 고르게 함. 추천과 연관 재생에서만 빠지고, 내가 고르거나 내 목록에 있으면 그대로 나옴
async function openStop(song, who) {
  const s = {title: song.title, artist: song.artist || "", url: song.url, duration_ms: song.duration_ms || 0}; if (who === undefined) who = (await call("taste_act", {op: "who", song: s})).who;
  const stop = async (op) => {
    hide("stop-modal"); const row = op === "stop_song" ? {url: s.url, title: s.title, artist: s.artist} : {singer: who}, r = await call("taste_act", {op, song: s, name: who || ""}); if (!r.ok) return toast(r.message || "저장하지 못했어요.");
    const t = cur(); if (t?.auto && (op === "stop_song" ? sameSong(songOf(t), s) : coverKey(songOf(t)) === coverKey(s))) call("next");
    toast(op === "stop_song" ? "이 곡은 추천에서 안 나와요." : `${who}의 곡은 추천에서 안 나와요.`, "되돌리기", () => call("taste_act", {op: "unstop", song: row}));
  };
  $("stop-song").textContent = [s.title, who || s.artist].filter(Boolean).join(" · "); $("stop-one").onclick = () => stop("stop_song"); $("stop-all").hidden = !who; $("stop-all").textContent = `${who}의 곡 모두`; $("stop-all").onclick = () => stop("stop_singer"); show("stop-modal"); $("stop-one").focus();
}
// 설정 > 소리와 재생의 '내 취향'
function renderLearn() {
  const s = S.snap, x = s?.taste; if (!x) return; const box = $("stops"); $("stops-row").hidden = !x.stops.length;
  box.replaceChildren(...x.stops.map((r) => { const name = r.singer || [r.title, r.artist].filter(Boolean).join(" · "); return el("button", {class: "chip-btn stop-chip", "aria-label": `${name} 풀기`, title: "누르면 다시 나와요", onclick: () => call("taste_act", {op: "unstop", song: r})}, el("span", {text: name}), crossIcon()); }));
}
const PICKS = {
  fav(box, l) {
    const up = l.karly.favorites || [], has = favKeys(up), mine = l.pc.favorites.filter((s) => !has.has(coverKey(s))), rows = [...up, ...mine], signed = !["login", "old"].includes(l.state);      // 같은 곡이 양쪽에 있으면 위쪽에 한 번만
    if (!rows.length) return box.append(blank("heart", "좋아하는 곡을 모아 두세요", "듣는 곡이나 목록에 있는 곡의 하트를 누르면 여기에 담겨요.", lead("검색하기", {"data-view": "find"}), lead("최근에 들은 곡", {"data-pick": "recent"}, true)));
    const list = (id, songs, to, text) => songList(id, songs, "", (s) => ({fav: false, shift: signed && l.state === "ok" && !(to === "karly" && !s.url) ? {text, go: () => moveFav(s, to)} : null, remove: () => toggleFav(s)}), pickLook());
    box.append(playAll(rows));
    if (up.length) box.append(el("h3", {class: "pick-h", text: `디스코드에서도 보이는 곡 (${FAV_MAX}곡 중 ${up.length}곡)`}), list("fav", up, "pc", "이 PC로 옮기기"));
    if (mine.length) box.append(signed ? el("h3", {class: "pick-h", text: "이 PC에만 있는 곡"}) : "", list("favpc", mine, "karly", "디스코드에서도 보기"));
  },
  pl(box, l) {
    const p = S.openPl && allLists().find((x) => x.where === S.openPl.where && x.id === S.openPl.id);
    if (!p) {
      S.openPl = null; const lists = allLists();
      box.append(newListForm(l), el("ol", {class: asCards() && lists.length ? "track-list covers" : "track-list"}, ...(lists.length ? lists.map((x) => groupRow(`pl|${x.where}|${x.id}`, x.title, [`${x.songs.length}곡`, x.desc].filter(Boolean).join(" · "), x.songs[0],
        () => { S.openPl = {where: x.where, id: x.id}; S.moodSee = ""; renderPick(); $("main").scrollTop = 0; }, x.where === "pc" ? el("span", {class: "row-acts"}, el("span", {class: "badge", text: "이 PC에서만"})) : null)) : [el("li", {class: "muted", text: "아직 없어요."})]))); return;
    }
    const ref = {where: p.where, pl: p.id}, home = `${p.where}|${p.id}`, mood = typeof MOODS !== "undefined" ? MOODS : null, pic = mood?.cover(home), all = playAll(p.songs, home), name = el("input", {type: "text", value: p.title, maxlength: "100", "aria-label": "플레이리스트 이름", "data-fk": "pl-name"});
    box.append(el("div", {class: "row pick-acts"}, backTo(() => { S.openPl = null; S.moodSee = ""; moodCheck(true); }), name,
      el("button", {class: "btn ghost small", text: "이름 저장", onclick: () => act("pl_edit", {...ref, title: name.value}, "이름을 바꿨어요.")}),
      el("button", {class: "btn danger-ghost small", text: "지우기", onclick: () => ask({title: `'${p.title}' 플레이리스트를 지울까요?`, text: `${p.where === "karly" ? "디스코드에서도 없어져요. " : ""}되돌릴 수 없어요.`, yes: "지우기",
        there: () => allLists().some((x) => x.where === p.where && x.id === p.id), back: () => $("pick-body").querySelector(".danger-ghost"), go: () => act("pl_delete", ref, "플레이리스트를 지웠어요.")})})),
      p.desc ? el("p", {class: "muted small", text: p.desc}) : "", pic ? el("img", {class: "pl-cover", src: pic, alt: ""}) : "", (mood && (all || el("div", {class: "row pick-acts"}))?.append(mood.button(p)), all || ""), mood ? mood.card(p) : "", songList(`pl|${p.where}|${p.id}`, p.songs, "아직 곡이 없어요.", (s) => ({home, remove: () => dropSongs([s])}), pickLook()));
  },
  recent(box, l) {
    const karly = S.recentFrom === "karly", card = asCards(), g = (S.snap.guilds || []).find((x) => x.id === l.karly.history_guild), seen = new Set();
    const songs = ((karly ? l.karly.history : l.recent) || []).filter((s) => { const k = coverKey(s); return !seen.has(k) && seen.add(k); });      // 같은 곡은 가장 나중 것 하나만
    const from = (v, text) => el("button", {class: (v === "karly") === karly ? "on" : "", "aria-pressed": String((v === "karly") === karly), text, "data-fk": `from|${v}`, onclick: () => { S.recentFrom = v; S.openSong = null; selEnd(); renderPick(); }});
    box.append(el("div", {class: "seg recent-from", role: "group", "aria-label": "누가 튼 곡"}, from("mine", "내가 들은 곡"), from("karly", "칼리가 튼 곡")));
    if (karly && songs.length) box.append(el("p", {class: "muted small", text: `${g ? g.name : "서버"}에서 튼 곡이에요. 나중에 튼 곡부터 보여요.`}));
    const opts = (s) => ({at: heardAt(s), ...(karly ? {} : {remove: () => dropSongs([s])})}), id = karly ? "history" : "recent";      // 칼리의 기록은 앱에서 못 지움
    const ol = songList(id, songs, karly ? "아직 없어요. 칼리가 통화방에서 튼 곡이 여기에 보여요." : "아직 없어요. 유튜브 같은 링크 곡을 들으면 여기에 보여요.", opts, pickLook()); box.append(ol); if (!songs.length || card) return;
    // 날짜마다 제목. 언제 들었는지 모르는 곡(칼리의 기록에는 시간이 없음)은 제목도 시간도 없이 맨 아래에
    const rows = [...ol.querySelectorAll("li.song")].map((li, i) => ({li, at: heardAt(songs[i])})), known = rows.filter((r) => r.at), rest = rows.filter((r) => !r.at); let day = "";
    ol.replaceChildren();
    for (const r of known) { const d = dayName(r.at); if (d !== day) ol.append(el("li", {class: "list-head", text: d})); day = d; ol.append(r.li); }
    if (known.length && rest.length) ol.append(el("li", {class: "list-head", text: "언제 들었는지 적혀 있지 않은 곡"}));
    ol.append(...rest.map((r) => r.li));
  },
  // 내가 많이 들은 곡
  today(box, l) {
    const top = l.mine.top, T = TODAY; if (S.snap?.settings?.learn !== false) {
      if (T.day !== new Date().toDateString()) loadToday(); const songs = T.songs.filter((s) => !(S.snap.taste?.stops || []).some((x) => x.singer ? x.singer === s.who : sameSong(x, s)));
      box.append(el("h3", {class: "pick-h", text: "오늘의 추천"}), el("p", {class: "muted small", text: T.empty ? "곡에 하트를 누르거나 몇 곡 들으면, 비슷한 곡을 골라서 여기에 보여요." : "하트를 누른 곡과 끝까지 들은 곡을 보고 골라요. 이 PC 안에서만 배워요."}));
      if (songs.length) box.append(el("div", {class: "row pick-acts"}, el("button", {class: "btn small", text: "모두 재생", onclick: () => playSongs(songs, "play")}), el("button", {class: "btn ghost small", text: T.busy ? "고르는 중…" : "다시 고르기", disabled: T.busy ? "" : null, "data-fk": "today-again", onclick: () => loadToday(true)})), songList("daily", songs, "", (s) => ({why: s.why, stop: () => openStop(s, s.who)}), pickLook()));
      else if (T.busy) box.append(ghostRows(5, asCards())); else if (T.message) box.append(el("div", {class: "row pick-acts"}, el("span", {class: "muted small", text: T.message}), el("button", {class: "btn ghost small", text: "다시 해 보기", "data-fk": "today-again", onclick: () => loadToday(true)})));
      box.append(el("h3", {class: "pick-h", text: "많이 들은 곡"}));
    }
    if (top.length) box.append(el("p", {class: "muted small", text: "많이 들은 곡부터 보여요. 30초 넘게 들으면 한 번으로 세요."}), playAll(top));
    box.append(songList("top", top, "아직 없어요. 유튜브 같은 링크 곡을 30초 넘게 들으면 한 번으로 세고, 많이 들은 곡부터 여기에 보여요.", (s) => ({plays: true, remove: () => dropSongs([s])}), pickLook()));
  },
  // 들은 곡을 장르별로 나눈 목록. 아래에는 칼리가 골라 주는 장르
  genre(box, l) {
    const title = (g) => g.name || "아직 모르는 곡", g = S.openGenre != null && l.mine.genres.find((x) => x.name === S.openGenre);
    if (g) {
      box.append(el("div", {class: "row pick-acts"}, backTo(() => { S.openGenre = null; }), el("h3", {class: "pick-h grow", text: title(g)})), g.count > g.songs.length ? el("p", {class: "muted small", text: `${g.count}곡 가운데 많이 들은 ${g.songs.length}곡이에요.`}) : "",
        playAll(g.songs), songList(`genre|${g.name}`, g.songs, "", (s) => ({plays: true, move: () => openGenreModal(s, g.name), remove: () => dropSongs([s])}), pickLook())); return;
    }
    S.openGenre = null;
    box.append(el("h3", {class: "pick-h", text: "내가 들은 곡으로 만든 목록"}), el("p", {class: "muted small", text: `장르는 애플의 곡 검색에서 찾고, 곡 이름과 가수만 보내요. 잘못 들어간 곡은 눌러서 옮길 수 있어요.${l.mine.finding ? ` 하나씩 찾는 중이고 ${l.mine.finding}곡 남았어요.` : ""}`}),
      el("ol", {class: asCards() && l.mine.genres.length ? "track-list covers" : "track-list"}, ...(l.mine.genres.length ? l.mine.genres.map((x) => groupRow(`genre|${x.name}`, title(x), `${x.count}곡`, x.songs[0], () => { S.openGenre = x.name; renderPick(); $("main").scrollTop = 0; }))
        : [el("li", {class: "muted", text: "아직 없어요. 링크 곡을 들으면 장르별로 나눠서 여기에 만들어 둬요."})])));
    const names = l.karly.genres || []; if (!names.length) return;
    box.append(el("h3", {class: "pick-h", text: "칼리가 골라 주는 장르"}), el("div", {class: "genres"}, ...names.map((n) => el("button", {class: "genre", text: n, disabled: l.state === "ok" ? null : "", onclick: async () => { if (mashed("genre", 1200)) return; toast("칼리가 곡을 고르는 중이에요."); const r = await call("lib_genre", {name: n}); toast(r.ok ? `${n} ${r.added}곡을 넣었어요.` : r.message); }}))));
  },
  // 애플뮤직에서 많이 듣는 곡. 받는 간격과 안 될 때 보여 줄 것은 charts.py가 정함
  chart(box) {
    const c = CHART, r = c.list[c.cc], cc = (v, text) => el("button", {class: c.cc === v ? "on" : "", "aria-pressed": String(c.cc === v), text, "data-fk": `cc|${v}`, onclick: () => { c.cc = v; S.openSong = null; renderPick(); loadChart(); }});
    const [, m, d] = (r?.day || "").split("-").map(Number), again = () => el("button", {class: "btn ghost small chart-again", text: c.busy ? "받는 중…" : "다시 받기", disabled: c.busy ? "" : null, "data-fk": "chart-again", onclick: () => loadChart(true)});
    box.append(el("div", {class: "seg recent-from", role: "group", "aria-label": "나라"}, cc("kr", "한국"), cc("us", "미국"), cc("jp", "일본")));
    if (!r) return box.append(el("p", {class: "muted small", text: c.busy ? "인기차트를 받는 중이에요…" : "지금은 인기차트를 받지 못했어요. 인터넷을 확인하고 다시 받아 주세요."}), c.busy ? ghostRows(8, asCards()) : again());
    box.append(el("p", {class: "muted small", text: r.old ? `지금은 새 목록을 못 받아서 ${m}월 ${d}일 목록이에요.` : `애플뮤직에서 많이 듣는 곡 · ${m}월 ${d}일`}), r.old ? again() : "", songList(`chart|${c.cc}`, r.songs.map((x) => c.found[x.id] || {chart: x.id, title: x.title, artist: x.artist, duration_ms: 0}), "", (s) => ({rank: r.songs.findIndex((x) => x.id === s.chart) + 1}), pickLook()));
  },
};
const CHART = S.chart = {cc: "kr", list: {}, found: {}, busy: 0, n: 0};                // found: 누른 곡과 유튜브의 곡. 표시를 맞추려고 기억함
async function loadChart(again) {
  const c = CHART, cc = c.cc, n = ++c.n; c.busy = n; if (!c.list[cc] || again) renderPick();
  let r = {}; try { r = await call("chart", {cc, again: !!again}); } catch {}
  const first = r.ok && !c.list[cc]; if (r.ok) c.list[cc] = r; if (n !== c.n) return;                                     // 그 사이 다른 나라를 누름
  c.busy = 0; if (S.pickTab === "chart") { renderPick(); if (first) MO.play("wait", () => MO.came($("pick-body"))); }
}
// 기다리는 동안 목록이 설 자리만 먼저. 반짝이거나 도는 것 없음
// 결과가 들어올 모양을 먼저 깔아 둠. 답이 0.4초 안에 오면 안 보임(css). 반짝이지 않음: 기다리는 내내 일을 시켜서
function ghostRows(n, cards) { return el("ol", {class: `track-list ghosts ${cards ? "covers" : ""}`, "aria-hidden": "true"}, ...Array.from({length: n}, (_, i) => el("li", {style: `opacity:${(1 - i * .1).toFixed(2)}`}, el("span", {class: "sw"}), el("span", {class: "tl-main"}, el("i", {style: `width:${38 + i * 17 % 34}%`}), el("i", {style: `width:${18 + i * 11 % 17}%`})), el("i", {class: "tl-len"})))); }
// 텅 비었거나 안 될 때: 작은 그림, 한마디, 바로 누를 버튼. 버튼은 있는 화면으로 가기만 함
const ART = {
  queue: '<svg viewBox="0 0 132 84"><g class="far"><rect x="14" y="60" width="104" height="18" rx="6"/><rect x="14" y="34" width="104" height="18" rx="6"/></g><g class="near"><rect x="6" y="6" width="120" height="22" rx="7"/><circle cx="19" cy="17" r="5"/><path d="M32 14h38M32 20h22"/></g></svg>',
  heart: '<svg viewBox="0 0 132 84"><g class="far"><rect x="16" y="16" width="52" height="52" rx="8" transform="rotate(-9 42 42)"/><rect x="64" y="16" width="52" height="52" rx="8" transform="rotate(9 90 42)"/></g><g class="near"><rect x="38" y="12" width="56" height="56" rx="9"/><path d="M66 53s-14-8.4-16.6-16.6C47.6 30 51.7 26 56.4 26c3.7 0 7.5 2.2 9.6 5.6C68.1 28.2 71.9 26 75.6 26c4.7 0 8.8 4 7 10.4C80 44.6 66 53 66 53z"/></g></svg>',
  cable: '<svg viewBox="0 0 132 84"><g class="far"><path d="M4 58c18 0 18-26 36-26M128 26c-18 0-18 26-36 26"/></g><g class="near"><rect x="36" y="22" width="20" height="20" rx="6"/><path d="M56 27h6M56 37h6"/><rect x="76" y="42" width="20" height="20" rx="6"/></g><g class="hot"><path d="M66 22l3-8M74 27l8-5M57 57l-7 5"/></g></svg>',
  look: '<svg viewBox="0 0 132 84"><g class="far"><rect x="10" y="14" width="78" height="14" rx="5"/><rect x="10" y="35" width="60" height="14" rx="5"/><rect x="10" y="56" width="70" height="14" rx="5"/></g><g class="near"><circle cx="84" cy="40" r="20"/><path d="M98.5 54.5l15 15M78 40h12"/></g></svg>'};
const lead = (text, to, ghost) => el("button", {type: "button", class: ghost ? "btn ghost" : "btn", text, ...to});
function blank(art, title, text, ...buttons) { const b = el("div", {class: "blank"}); b.innerHTML = ART[art]; b.append(el("b", {text: title}), el("p", {text}), ...(buttons.length ? [el("div", {class: "row"}, ...buttons)] : [])); return b; }
// 차트의 곡은 고른 다음에야 유튜브에서 찾음. 찾는 동안 그 줄에 '여는 중' 표시
function chartGot(song, got) { const id = song.chart; Object.assign(song, got); CHART.found[id] = song; for (const li of $("pick-body").querySelectorAll("li.song")) if (li.dataset.song === `c:${id}`) { li.dataset.song = coverKey(song); if (li.selSong !== song) Object.assign(li.selSong, got); } markPlaying(); }
async function chartFind(song, wait) {
  const id = song.chart; if (CHART.finding) return false;
  CHART.finding = id; CHART.wait = wait ? `c:${id}` : ""; if (wait) openSong(null); markPlaying(); toast("유튜브에서 곡을 찾는 중이에요.");
  let r = {}; try { r = await call("chart_song", {id}); } catch {} CHART.finding = CHART.wait = "";
  if (!r.ok) { markPlaying(); toast(r.message || "지금은 찾지 못했어요."); return false; }
  chartGot(song, r.song); return true;
}
function newListForm(l) {
  const name = el("input", {type: "text", maxlength: "100", placeholder: "새 플레이리스트 이름", "aria-label": "새 플레이리스트 이름", "data-fk": "new-name", oninput: () => { S.newName = name.value; }});
  const where = el("select", {"aria-label": "어디에 둘지", "data-fk": "new-where", onchange: () => { S.newWhere = where.value; }}, ...(l.state === "ok" ? [el("option", {value: "karly", text: "칼리 봇에도"})] : []), el("option", {value: "pc", text: "이 PC에서만"}));
  name.value = S.newName || ""; if (l.state === "ok") where.value = S.newWhere || "karly";
  return el("form", {class: "add-row pick-acts", onsubmit: async (e) => { e.preventDefault(); if ((await act("pl_create", {title: name.value, where: where.value}, "만들었어요.")).ok) { S.newName = ""; const i = $("pick-body").querySelector("[data-fk=new-name]"); if (i) i.value = ""; } }}, name, where, el("button", {class: "btn", type: "submit", text: "만들기", "data-fk": "new-go"}));
}
// 카드로 볼지 목록으로 볼지는 자리마다 따로 기억함: 최근은 recent_view, 나머지는 pick_cards에 카드로 볼 자리만 적음. 플레이리스트와 장르는 바깥(목록들)과 안(곡들)이 다른 자리
const lookAt = () => S.pickTab === "pl" && S.openPl ? "pl_in" : S.pickTab === "genre" && S.openGenre != null ? "genre_in" : S.pickTab, cardsAt = () => String(S.snap.settings?.pick_cards || "").split(",").filter(Boolean);
const asCards = () => lookAt() === "recent" ? S.snap.settings?.recent_view === "covers" : cardsAt().includes(lookAt()), pickLook = () => ({sel: true, card: asCards()});
function setCards(on) {
  if (asCards() === on) return; const at = lookAt(), was = MO.shapes($("pick-body")), ch = at === "recent" ? {recent_view: on ? "covers" : "list"} : {pick_cards: [...cardsAt().filter((x) => x !== at), ...(on ? [at] : [])].join()};
  Object.assign(S.snap.settings, ch); renderPick(); $("main").scrollTop = 0; MO.shaped($("pick-body"), was); saveLook(ch);
}
function renderPick() {
  if (S.view !== "pick" || !S.snap) return;
  const l = lib(), tab = S.pickTab ||= firstTab();
  for (const b of document.querySelectorAll("[data-pick]")) b.classList.toggle("on", b.dataset.pick === tab);
  if (S.pickSeen !== tab) { S.pickSeen = tab; const bar = $("pick-tabs"), on = bar.querySelector(".on"); if (on && bar.scrollWidth > bar.clientWidth) bar.scrollLeft = on.offsetLeft - bar.offsetLeft - (bar.clientWidth - on.offsetWidth) / 2; }      // 좁은 창에서도 고른 탭이 보이게
  S.pickDay = dayStart(Date.now()); $("pick-note").textContent = tab === "chart" ? "" : LIB_NOTE[l.state] || ""; redraw($("pick-body"), (box) => PICKS[tab](box, l));
  const look = asCards() ? "covers" : "list"; for (const b of $("pick-look").querySelectorAll("[data-look]")) { b.classList.toggle("on", b.dataset.look === look); b.setAttribute("aria-pressed", String(b.dataset.look === look)); }
  const place = [lookAt(), S.openPl?.where, S.openPl?.id, S.openGenre, tab === "chart" ? CHART.cc : "", tab === "recent" ? S.recentFrom : ""].join("|"); if (S.selPlace !== place || S.sel && !selOn()) { S.selPlace = place; S.sel = null; } paintSel();      // 다른 목록으로 가면 고르기는 끝
}
// 목록을 다시 그려도 펼친 곡, 보던 자리, 쓰던 글과 키보드 자리는 그대로
function redraw(box, draw) {
  const main = $("main"), f = box.contains(document.activeElement) ? document.activeElement : null, fk = f?.dataset.fk, text = f?.tagName === "INPUT" ? [f.value, f.selectionStart, f.selectionEnd] : null;
  const at = S.openRow?.li.isConnected ? S.openRow.li.getBoundingClientRect().top : null, nth = f ? [...box.querySelectorAll("li.song")].indexOf(f.closest(".song-acts") && S.openRow ? S.openRow.li : f.closest("li.song")) : -1;
  const mo = MO.L.shot(box); S.openRow = null; box.replaceChildren(); draw(box); markPlaying(); if (mo) MO.play("drop", () => MO.L.land(box, mo));
  if (!S.openRow) S.openSong = null; else if (at !== null) main.scrollTop += S.openRow.li.getBoundingClientRect().top - at;
  if (!f) return;
  const rows = box.querySelectorAll("li.song"), to = (fk && [...box.querySelectorAll("[data-fk]")].find((x) => x.dataset.fk === fk)) || (nth >= 0 && rows[Math.min(nth, rows.length - 1)]?.querySelector(".tl-main"));      // 뺀 곡에 있었으면 그 자리의 다음 곡으로
  if (!to) return;
  to.focus({preventScroll: true}); if (text && to.dataset.fk === fk) { to.value = text[0]; to.setSelectionRange(text[1], text[2]); }
}
// ---- 검색. 찾은 곡을 보여 주기만 하고, 곡을 누르면 음악 고르기와 같은 할 일이 펼쳐짐
const FIND_MS = 800;                                                               // 글자마다 묻지 않고, 이만큼 멈추면 찾음(Enter는 바로)
const isLinks = (q) => !!q && q.split(/\s+/).every((x) => /^https?:\/\/\S+$/.test(x));
const FIND = S.find = {q: "", state: "", songs: [], message: "", n: 0, wait: 0};     // q: 마지막에 찾은 말, state: 빈 글 | busy | ok | error, n: 마지막에 물은 것의 번호
const findText = () => $("find-input").value.trim().replace(/\s+/g, " ");
function findNote() {
  const f = FIND, q = f.q.length > 60 ? `${f.q.slice(0, 60)}…` : f.q;
  $("find-note").textContent = isLinks(findText()) ? S.snap?.busy || "링크예요. Enter나 찾기를 누르면 대기열에 넣어요." : f.state === "busy" ? `'${q}' 찾는 중…` : f.state === "error" ? ""
    : f.state !== "ok" ? "유튜브와 유튜브 뮤직에서 찾아요. 링크를 붙여넣으면 대기열에 넣을 수 있어요." : f.songs.length ? `'${q}' 검색 결과예요. 곡을 누르면 무엇을 할지 골라요.` : "";
}
function renderFind() {
  if (S.view !== "find" || !S.snap) return;
  findNote(); $("find-body").setAttribute("aria-busy", String(FIND.state === "busy"));
  redraw($("find-body"), (box) => { if (FIND.songs.length) box.append(songList("find", FIND.songs, "")); else if (FIND.state === "busy") box.append(ghostRows(8)); else if (FIND.state) {
    const no = FIND.state === "error", quiet = no && /대답하지 않/.test(FIND.message), b = no ? blank("cable", quiet ? "유튜브가 대답하지 않아요" : "지금은 찾지 못했어요", quiet ? "인터넷이 되는지 보고 다시 눌러 주세요. 듣던 노래는 그대로 나와요." : FIND.message, lead("다시 찾기", {"data-fk": "again", onclick: () => goFind(FIND.q)}))
      : blank("look", "맞는 곡을 못 찾았어요", "가수 이름만 적거나 띄어쓰기를 바꿔 보세요. 링크를 붙여넣어도 돼요."); b.setAttribute("role", "status"); box.append(b); } });
}
function typedFind() {
  const f = FIND, q = findText(); clearTimeout(f.wait);
  if (!q && f.state) { f.n++; Object.assign(f, {q: "", state: "", songs: []}); return renderFind(); }      // 지우면 처음으로. 오던 답도 버림
  findNote(); if (q.length > 1 && !isLinks(q) && q !== f.q) f.wait = setTimeout(() => goFind(q), FIND_MS);
}
async function goFind(q) {
  const f = FIND; clearTimeout(f.wait); if (!q || (q === f.q && f.state !== "error")) return;               // 같은 말은 또 안 물음. 안 됐던 것만 다시
  const n = ++f.n; Object.assign(f, {q, state: "busy"}); S.openSong = S.openRow = null; renderFind();
  let r = {}; try { r = await call("find_songs", {q}); } catch {}
  if (n !== f.n) return;                                                             // 그 사이 다른 말로 찾았거나 지움: 늦게 온 답은 버림
  Object.assign(f, r.ok ? {state: "ok", songs: r.songs || []} : {state: "error", songs: [], message: r.message || "잠시 뒤에 다시 눌러 주세요."});
  renderFind(); if (r.ok) { $("main").scrollTop = 0; MO.play("wait", () => MO.came($("find-body"))); }
}
// 링크나 검색어 하나를 바로 대기열에(대기열의 칸과 검색 칸의 링크)
async function addWeb(input) {
  const q = input.value.trim(); if (!q) return;
  const r = await call("add_web", {query: q}); if (!r.ok) return toast(r.message);
  if (input.value.trim() === q) input.value = ""; toast(r.added ? `${r.added}곡을 넣었어요.${r.failed ? ` ${r.failed}개는 열지 못했어요.` : ""}` : `넣었어요: ${r.track.title}`);
}
// ---- 내 기록. 이 PC에만 있고 어디에도 안 보냄(days.py)
const DAY = (iso) => { const [y, m, d] = iso.split("-").map(Number); return {m, d, name: "일월화수목금토"[new Date(y, m - 1, d).getDay()]}; };
function listenedText(ms) { const m = Math.floor(ms / 60000), h = Math.floor(m / 60); return !ms ? "0분" : !m ? "1분 안 됨" : h ? `${h}시간${m % 60 ? ` ${m % 60}분` : ""}` : `${m}분`; }
const MINE = {full: "", seen: "", since: 0, at: -1};                                          // full: 모두 보기(songs | singers), seen: 마지막에 그린 기간(움직임은 기간이 바뀔 때 한 번만), at: 가리키는 막대
const mineSpan = () => (S.mineSpan ||= "7") === "year" && S.mineYear ? String(S.mineYear) : S.mineSpan, num = (n) => n.toLocaleString("ko-KR");
async function loadMine() {
  const ask = mineSpan(), n = S.mineN = (S.mineN || 0) + 1; let r = {}; try { r = await call("listened", {span: ask}); } catch {}
  if (n === S.mineN && r.ok) { S.mine = {...r, ask}; renderMine(); seeAgain("mine"); }
}
function renderMine() {
  if (S.view !== "mine" || !S.snap) return;
  const span = mineSpan(), r = S.mine?.ask === span ? S.mine : null;
  for (const b of document.querySelectorAll("[data-span]")) { const on = b.dataset.span === S.mineSpan; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }
  const side = $("mine-side"), held = side.contains(document.activeElement) ? document.activeElement.dataset.fk : ""; side.replaceChildren(...(r ? mineSide(r) : []));
  if (held) { const all = [...side.querySelectorAll("button")].filter((b) => !b.disabled); (all.find((b) => b.dataset.fk === held) || all[0])?.focus(); }      // 끝 해라 꺼졌으면 반대쪽 버튼으로
  if (r && MINE.seen !== span) { MINE.seen = span; MINE.since = Date.now(); }
  redraw($("mine-body"), (box) => { if (r) drawMine(box, r); });
}
const mineFresh = () => Date.now() - MINE.since < 150 ? " fresh" : "";                 // 저장해 둔 것을 보이자마자 새 답이 와도 움직임이 끊기지 않게
// 탭 오른쪽: 올해면 지난 해로 넘기기(기록이 있는 해만), 30일이면 이번 달 카드
function mineSide(r) {
  if (r.bars.length !== 12) return r.card ? [el("button", {class: "btn ghost small", text: "이번 달 카드 만들기", "data-fk": "card", onclick: openCard})] : [];
  const i = r.years.indexOf(+r.span), go = (d, text, name) => el("button", {class: "chip-btn", text, "aria-label": name, "data-fk": `year${d}`, disabled: r.years[i + d] ? null : "", onclick: () => { S.mineYear = r.years[i + d]; S.openSinger = S.openSong = null; MINE.full = ""; loadMine(); }});
  return r.years.length > 1 ? [go(-1, "‹", "지난 해"), el("b", {text: `${r.span}년`}), go(1, "›", "다음 해")] : [];
}
function sinceText(r) {
  const d = DAY(r.since || r.from); if (r.since) return `${d.m}월 ${d.d}일부터 세기 시작했어요`;
  return r.bars.length !== 12 ? `${d.m}월 ${d.d}일 ${d.name}요일부터 오늘까지` : r.span === r.today.slice(0, 4) ? "1월 1일부터 오늘까지" : "한 해 동안";
}
// 날마다(올해는 달마다) 들은 시간. 올리거나 화살표로 옮기면 say(그 막대), 벗어나면 say(null)
function mineBars(r, say) {
  const n = r.bars.length, top = Math.max(1, ...r.bars.map((b) => b.ms)), now = r.bars.findIndex((b) => b.at.slice(0, n === 12 ? 7 : 10) === r.today.slice(0, n === 12 ? 7 : 10));
  const short = (b, i) => { const d = DAY(b.at); return n === 12 ? `${d.m}월` : i === now ? "오늘" : n === 7 ? d.name : (n - 1 - i) % 7 ? "" : `${d.m}.${d.d}`; };
  const long = (b, i) => { const d = DAY(b.at); return n === 12 ? `${d.m}월` : i === now ? "오늘" : `${d.m}월 ${d.d}일 ${d.name}요일`; };
  const cols = r.bars.map((b, i) => el("span", {class: "mb" + (b.off ? " off" : b.ms ? "" : " none") + (i === now ? " now" : ""), style: `--h:${b.ms ? Math.max(.035, b.ms / top) : 0};--i:${i}`, onpointerenter: () => { if (!b.off) pick(i); }}, el("i"), el("small", {text: short(b, i)})));
  const pick = (i) => { MINE.at = i; cols.forEach((c, j) => c.classList.toggle("at", j === i)); box.classList.toggle("picking", i >= 0); say(i < 0 ? null : r.bars[i], i < 0 ? "" : long(r.bars[i], i)); };
  const box = el("div", {class: "mbars" + (n === 30 ? " many" : "") + mineFresh(), role: "img", tabindex: "0", "data-fk": "bars", "aria-label": r.bars.map((b, i) => b.ms ? `${long(b, i)} ${listenedText(b.ms)}` : "").filter(Boolean).join(", ") || "아직 들은 시간이 없어요",
    onpointerleave: () => pick(-1), onblur: () => pick(-1), onkeydown: (e) => {
      const d = {ArrowLeft: -1, ArrowRight: 1}[e.key]; if (!d) return; e.preventDefault(); e.stopPropagation(); let i = MINE.at >= 0 ? MINE.at : d > 0 ? -1 : now < 0 ? n : now + 1;      // 처음 왼쪽을 누르면 오늘부터
      do i += d; while (r.bars[i]?.off); if (r.bars[i]) pick(i);
    }}, ...cols);
  MINE.at = -1; return box;
}
const mineDrop = (s) => ({plays: s.n > 1, remove: () => act("days_remove", {song: s}, "내 기록에서 뺐어요. 들은 시간은 그대로예요.")});
function singerRow(x) { const li = groupRow(`singer|${x.name}`, x.name, `${num(x.n)}번 · ${num(x.count)}곡`, x.songs[0], () => { S.openSinger = x.name; renderMine(); $("main").scrollTop = 0; }); li.classList.add("singer"); return li; }
function ranked(ol, on) { if (on) ol.querySelectorAll("li").forEach((li, i) => li.prepend(el("span", {class: "rank", text: String(i + 1)}))); return ol; }
function bigArt(s, cls) { const sw = el("span", {class: `sw ${cls}`.trim(), style: `background:${swatch(s)}`}); if (s.cover) putCover(sw, {...s, kind: "web", page_url: s.url}, s.cover); else wantCover(sw, {...s, kind: "web", page_url: s.url}); return sw; }
function drawMine(box, r) {
  const tied = !r.songs.length || r.songs[0].n < 2, one = S.openSinger && r.singers.find((x) => x.name === S.openSinger), full = MINE.full;      // tied: 모두 한 번씩이라 순위가 아님
  const page = (name, clear, ...rest) => box.append(el("div", {class: "row pick-acts"}, backTo(clear, renderMine), el("h3", {class: "pick-h grow", text: name})), ...rest.filter(Boolean));
  const open = (what, text) => el("button", {class: "btn ghost small", text, "data-fk": `full|${what}`, onclick: () => { MINE.full = what; renderMine(); $("main").scrollTop = 0; }});
  if (one) return page(one.name, () => { S.openSinger = null; }, playAll(one.songs), songList(`mine|${r.ask}|${one.name}`, one.songs, "", mineDrop));
  S.openSinger = null; MINE.full = full === "songs" && r.songs.length || full === "singers" && r.singers.length ? full : "";
  if (MINE.full === "songs") return page(tied ? "들은 곡" : "많이 들은 곡", () => { MINE.full = ""; }, playAll(r.songs), ranked(songList(`mine|${r.ask}|all`, r.songs, "", mineDrop), !tied));
  if (MINE.full === "singers") return page(tied ? "들은 가수" : "많이 들은 가수", () => { MINE.full = ""; }, ranked(el("ol", {class: "track-list"}, ...r.singers.map(singerRow)), !tied));
  if (!r.ms && !r.songs.length) return box.append(el("div", {class: "m-none"}, el("span", {class: "m-disc"}), el("b", {text: "아직 들은 것이 없어요"}), el("p", {class: "muted", text: "음악을 틀면 들은 시간과 곡이 여기에 모여요."})));
  const year = r.bars.length === 12 ? r.span === r.today.slice(0, 4) ? "올해" : `${r.span}년` : "", top = r.songs[0], star = year && r.singers[0], rest = r.songs.slice(tied ? 0 : 1, 6);
  if (!tied) box.append(el("div", {class: "m-hero" + mineFresh() + (star ? " two" : ""), "data-top": coverKey(top)}, el("span", {class: "m-sleeve", "aria-hidden": "true"}, el("span", {class: "m-disc"}, bigArt(top, "")), bigArt(top, "m-cover")),
    el("div", {class: "m-first"}, el("small", {class: "m-tag", text: year ? `${year}의 곡` : "가장 많이 들은 곡"}), el("b", {class: "m-title", text: top.title, title: top.title}), el("span", {class: "m-sub", text: [top.artist, `${num(top.n)}번`].filter(Boolean).join(" · ")}),
      el("div", {class: "row m-acts"}, el("button", {class: "btn small", text: "재생", "aria-label": `${top.title} 재생`, "data-fk": "top|play", onclick: () => playSongs([top], "play")}), el("button", {class: "btn ghost small", text: "대기열에", "aria-label": `${top.title} 대기열에 넣기`, "data-fk": "top|queue", onclick: () => playSongs([top], "queue")})),
      star ? el("button", {class: "m-star", "data-fk": "top|singer", onclick: () => { S.openSinger = star.name; renderMine(); $("main").scrollTop = 0; }}, bigArt(star.songs[0], ""), el("span", {}, el("small", {class: "m-tag", text: `${year}의 가수`}), el("b", {text: star.name}), el("small", {class: "muted", text: `${num(star.n)}번 · ${num(star.count)}곡`}))) : null)));
  const time = el("b", {class: "m-time"}), sub = el("span", {class: "m-sub"}), say = (b, name) => { time.textContent = listenedText(b ? b.ms : r.ms); sub.textContent = b ? `${name} · ${num(b.n)}번` : `${num(r.plays)}번 · ${num(r.count)}곡`; }; say(null);
  box.append(el("div", {class: "m-line"}, el("div", {class: "m-say"}, time, sub, el("small", {class: "muted", text: sinceText(r)})), mineBars(r, say)));
  if (!top) box.append(el("p", {class: "muted", text: "링크 곡을 30초 넘게 들으면 많이 들은 곡도 여기에 모여요."}));
  if (rest.length) { const ol = songList(`mine|${r.ask}`, rest, "", (s) => ({...mineDrop(s), card: true})); ol.classList.add("covers", "m-covers"); box.append(el("h3", {class: "pick-h", text: tied ? "들은 곡" : "그다음으로 많이 들은 곡"}), ol); }
  if (!tied || r.songs.length > 6) box.append(open("songs", r.songs.length > 6 ? `곡 ${r.songs.length}개 모두 보기` : "목록으로 보기"));
  if (r.singers.length) box.append(el("h3", {class: "pick-h", text: tied ? "들은 가수" : "많이 들은 가수"}), el("ol", {class: "track-list m-singers"}, ...r.singers.slice(0, 5).map(singerRow)), r.singers.length > 5 ? open("singers", "가수 더 보기") : "");
  box.append(el("p", {class: "muted small m-foot", text: "30초 넘게 들으면 한 번으로 세요. 내 PC 파일은 시간만 더하고 이름은 안 적어요. 이 기록은 이 PC에만 있고 아무에게도 안 보여요."}));
}
// ---- 이번 달 내 음악 카드. 고를 때마다 새로 그리고, 저장은 자리를 골라서. 뺀 곡은 카드에서만 빠지고 기록은 그대로
const CARD = {months: [], at: 0, out: new Set(), n: 0, canvas: null};
async function openCard() {
  const r = await call("card"); if (!r.ok) return toast("조금 더 들으면 만들 수 있어요.");
  Object.assign(CARD, {months: r.months, at: r.pick, canvas: null}); CARD.out.clear(); $("card-covers").checked = $("card-time").checked = true; $("card-name").checked = false;
  $("card-name-row").hidden = !S.snap.conn?.me?.name; $("card-pic").replaceChildren(); show("card-modal"); $("card-save").focus({preventScroll: true}); showCard();
}
function showCard() {
  const c = CARD, m = c.months[c.at], left = m.songs.filter((s) => !c.out.has(s.url)), five = left.slice(0, 5), off = m.songs.filter((s) => c.out.has(s.url));
  $("card-months").hidden = c.months.length < 2; $("card-months").replaceChildren(...c.months.map((x, i) => el("button", {class: i === c.at ? "on" : "", "aria-pressed": String(i === c.at), text: `${x.month}월`, onclick: () => { c.at = i; showCard(); }})));
  $("card-files").hidden = !m.files || !$("card-time").checked; const song = (s, on) => el("button", {class: "chip-btn card-song" + (on ? "" : " off"), "aria-pressed": String(on), text: s.title, title: on ? "누르면 카드에서 빼요" : "누르면 다시 넣어요", onclick: () => { if (on) c.out.add(s.url); else c.out.delete(s.url); showCard(); }});
  const held = $("card-songs").contains(document.activeElement); $("card-songs").replaceChildren(...five.map((s) => song(s, true)), ...off.map((s) => song(s, false))); if (held) $("card-songs").querySelector("button")?.focus();
  drawCardNow(m, left, five);
}
async function drawCardNow(m, left, five) {
  const n = ++CARD.n, who = {}; for (const s of left) if (s.who) who[s.who] = (who[s.who] || 0) + s.n;      // 뺀 곡의 가수는 안 세서, 숨기고 싶은 가수가 아래에 남지 않게
  const singer = Object.entries(who).sort((a, b) => b[1] - a[1])[0]?.[0] || "", pt = accentNow(S.snap.settings), accent = pt ? accentOn(pt, ["#0e0e14"]).text : "#a78bfa", family = getComputedStyle(document.body).fontFamily;
  $("card-save").disabled = !five.length; CARD.canvas = null;
  try {
    if (document.fonts?.load) await Promise.race([Promise.all([500, 600, 700, 800].map((w) => document.fonts.load(`${w} 40px ${family}`, "가A1"))), new Promise((r) => setTimeout(r, 1500))]);
    const c = await drawCard({month: `${m.month}월`, name: $("card-name").checked ? S.snap.conn?.me?.name || "" : "", time: $("card-time").checked ? listenedText(m.ms) : "", plays: m.plays, count: m.count, first: m.first, days: m.days, app: "{온전한 이름}", singer,
      songs: five.map((s) => ({title: s.title, artist: s.artist, n: s.n, color: `hsl(${hue(s.title + (s.artist || ""))} 45% 28%)`, img: $("card-covers").checked ? imgSrc(s.cover) : ""}))}, accent, family);
    if (n !== CARD.n) return; CARD.canvas = c; c.setAttribute("role", "img"); c.setAttribute("aria-label", `${m.month}월 내 음악 그림: ${five.map((s) => s.title).join(", ")}`); $("card-pic").replaceChildren(c);
  } catch { if (n === CARD.n) { $("card-pic").replaceChildren(el("p", {class: "muted", text: "그림을 만들지 못했어요."})); $("card-save").disabled = true; } }
}
async function saveCard() {
  const c = CARD, b = $("card-save"); if (!c.canvas || b.disabled) return; b.disabled = true;
  try {
    const blob = await new Promise((ok) => c.canvas.toBlob(ok, "image/png")), r = await (await fetch(`/card?month=${c.months[c.at].month}&k=${encodeURIComponent(KEY)}`, {method: "POST", body: blob})).json();
    if (r.ok) { hide("card-modal"); toast(r.message); } else if (!r.stopped) toast(r.message);
  } catch { toast("저장하지 못했어요."); } finally { b.disabled = false; }
}
for (const id of ["card-covers", "card-time", "card-name"]) $(id).addEventListener("change", showCard);
$("card-save").addEventListener("click", saveCard);
setInterval(() => {      // 보고 있는 동안 '10분 전'이 따라가게. 날짜가 바뀌면 제목까지 새로
  if (S.view !== "pick" || S.pickTab !== "recent" || document.hidden || !S.snap || locked()) return;
  if (S.pickDay !== dayStart(Date.now())) renderPick(); else for (const x of $("pick-body").querySelectorAll(".ago")) x.say();
}, 30000);
setInterval(() => { if (S.view === "mine" && !document.hidden && S.snap && !locked()) loadMine(); }, 60000);      // 보고 있는 동안 들은 시간과 날짜가 따라가게
// 지금 듣는 곡을 플레이리스트에 담는 창
function renderPlChoices() {
  const song = S.plSong; if (!song) return; const l = lib(), file = S.plMany ? S.plMany.every((x) => x.path) : !!song.path;
  const many = S.plMany; $("pl-song").textContent = many?.length > 1 ? `${song.title} 외 ${many.length - 1}곡` : [song.title, song.artist].filter(Boolean).join(" · ");
  const rows = allLists().filter((p) => !file || p.where === "pc"), put = (op, args, name) => act(op, {...args, song}, `${name}에 담았어요.`).then((r) => { if (r.ok) hide("pl-modal"); });
  $("pl-choices").replaceChildren(...rows.map((p) => el("button", {class: "pl-choice", onclick: () => { if (!many) return put("pl_add", {where: p.where, pl: p.id}, `'${p.title}'`); hide("pl-modal"); addMany({op: "pl_add", where: p.where, pl: p.id}, many, `'${p.title}'`); }}, el("span", {text: p.title}), el("small", {text: `${p.songs.length}곡${p.where === "pc" ? " · 이 PC에서만" : ""}`}))),
    ...(l.karly.can_edit_picks && l.state === "ok" && !file && !many ? [el("button", {class: "pl-choice", onclick: () => put("pick_add", {where: "karly"}, "디스코드의 오늘의 추천곡")}, el("span", {text: "디스코드의 오늘의 추천곡"}), el("small", {text: "모두에게 보여요"}))] : []),
    ...(rows.length ? [] : [el("p", {class: "muted small", text: file ? "내 PC 파일은 '이 PC에서만' 플레이리스트에 담을 수 있어요." : "아직 플레이리스트가 없어요. 아래에서 만들어 주세요."})]));
  const w = $("pl-new-where"), only = file || l.state !== "ok"; if (only) w.value = "pc"; else if (w.disabled) w.value = "karly"; w.disabled = only;
}
// ---- 목록의 작은 커버: 화면에 보이는 줄만 물어보고, 오면 끼움. 없으면 색으로 그린 그대로
const COVERS = new Map();                                                          // 곡 → 받아 둔 그림 이름
function coverKey(t) { const u = t.url || (t.page_url && t.kind === "web" ? t.page_url : ""), p = t.path || (t.kind === "file" ? t.src : ""); return u ? ytId(u) || u : p ? `f:${p}` : t.chart ? `c:${t.chart}` : ""; }
function coverAsk(t) { return {key: coverKey(t), title: "", url: t.url || (t.kind === "web" ? t.page_url : undefined), path: t.path || (t.kind === "file" ? t.src : undefined), thumb: t.thumb, chart: t.chart}; }
S.coverSeen = new Set(); S.coverAsked = new Set();
const coverEye = window.IntersectionObserver ? new IntersectionObserver((all) => { for (const x of all) if (x.isIntersecting) S.coverSeen.add(x.target); else S.coverSeen.delete(x.target); askCovers(); }, {rootMargin: "150px"}) : null;
// 커버 뒤에 나와 있는 레코드의 가운데 색: 커버를 한 점으로 줄인 색. 아직 없으면 곡 이름으로 정한 색
const INKS = new Map();
function coverInk(host, im, t) {
  let c = im && INKS.get(im.src); if (im?.complete && im.naturalWidth && !c) try { const k = el("canvas", {width: 1, height: 1}), g = k.getContext("2d"); g.drawImage(im, 0, 0, 1, 1); const d = g.getImageData(0, 0, 1, 1).data; if (INKS.size > 400) INKS.clear(); INKS.set(im.src, c = `rgb(${d[0]},${d[1]},${d[2]})`); } catch {}
  if (c || t) host.style.setProperty("--lb", c || `hsl(${hue((t.title || "") + (t.artist || ""))} 45% 40%)`);
}
function putCover(sw, t, name, failed) {
  const i = el("img", {src: imgSrc(name), alt: ""}); i.onerror = () => { i.remove(); failed?.(); }; i.onload = () => { i.classList.toggle("bars", hasBars(t, i.naturalWidth, i.naturalHeight)); if (sw.parentNode?.parentNode?.id === "up-list") coverInk(sw.parentNode, i); }; sw.append(i);
}
function wantCover(sw, t) {
  const key = coverKey(t); if (!key) return;
  if (COVERS.has(key)) return putCover(sw, t, COVERS.get(key), () => COVERS.delete(key));
  sw.want = t; if (coverEye) coverEye.observe(sw); else { S.coverSeen.add(sw); askCovers(); }
}
function doneCover(sw) { S.coverSeen.delete(sw); coverEye?.unobserve(sw); }
function askCovers() { clearTimeout(S.coverT); S.coverT = setTimeout(sendCovers, 120); }     // 빠르게 넘기는 동안은 묻지 않음
async function sendCovers() {
  const songs = new Map();
  for (const sw of [...S.coverSeen]) {
    const key = coverKey(sw.want);
    if (sw.isConnected === false) doneCover(sw); else if (COVERS.has(key)) { doneCover(sw); wantCover(sw, sw.want); } else if (!S.coverAsked.has(key)) songs.set(key, coverAsk(sw.want));
  }
  if (!songs.size) return;
  const ask = [...songs.values()].slice(0, 60); for (const s of ask) S.coverAsked.add(s.key);
  let r = {}; try { r = await call("covers", {songs: ask}); } catch {}
  if (r.ok) gotCovers(r.names); else for (const s of ask) S.coverAsked.delete(s.key);
  if (songs.size > ask.length) askCovers();
}
function gotCovers(names) {
  for (const [key, name] of Object.entries(names || {})) {
    S.coverAsked.delete(key); if (name) COVERS.set(key, name);
    for (const sw of [...S.coverSeen]) if (coverKey(sw.want) === key) { doneCover(sw); if (name && sw.isConnected !== false) wantCover(sw, sw.want); }
  }
  renderQueueNow();
}
function trackRow(t, i, active, onPlay, extra) {
  const li = el("li", {class: active ? "current" : ""}), key = coverKey(t); if (key) li.dataset.song = key;
  const sw = el("span", {class: "sw"}); sw.style.background = swatch(t);
  if (t.cover) putCover(sw, t, t.cover, () => wantCover(sw, t)); else wantCover(sw, t);
  li.append(sw, el("div", {class: "tl-main", onclick: onPlay}, el("span", {class: "tl-title", text: t.title || t.name}),
    el("span", {class: "tl-sub", text: [t.artist, t.kind === "web" ? "" : t.fmt || t.folder].filter(Boolean).join(" · ")})),
    el("span", {class: "tl-dur", text: t.duration_ms ? fmt(t.duration_ms) : ""}));
  if (extra) li.append(extra);
  return li;
}
// ---- 목록에서 지금 나오는 곡: 커버 위의 막대와 포인트 색 제목. 목록을 새로 그리지 않고 표시만 옮김(보던 자리, 펼친 줄, 고르던 것이 그대로이게).
// 줄마다 곡의 이름표(data-song)가 있고, 같은 노래의 다른 주소는 다른 곡으로 봄. wait 여는 중, on 나오는 중, still 멈춤, fail 못 열었음
const MARKED = ["pick-body", "find-body", "mine-body", "lib-list"], FAIL_MS = 5000;
function nowMark(s) {
  const t = cur(), key = t ? coverKey(t) : ""; if (!key) return {key: "", state: ""};
  const p = s.player, tg = guest() ? null : s.together, state = tg ? (tg.phase === "live" || tg.phase === "karly" && tg.moving !== false ? "on" : tg.phase === "paused" ? "still" : ["starting", "queued", "karly"].includes(tg.phase) ? "wait" : "")
    : p.preparing ? "wait" : p.playing ? (p.paused ? "still" : "on") : p.error ? "fail" : p.paused ? "still" : "";
  return {key: state ? key : "", state};
}
function markRow(li, state) {
  if ((li.dataset.mark || "") === state) return; const main = li.querySelector(".tl-main"); let eq = li.querySelector(".nav-bars"), no = li.querySelector(".tl-fail");
  if (state) li.dataset.mark = state; else delete li.dataset.mark;
  if (state && state !== "fail") { if (!eq) { eq = el("span", {class: "nav-bars", "aria-hidden": "true"}, el("b"), el("b"), el("b"), el("b"), el("b")); li.querySelector(".sw").append(eq); } eq.classList.toggle("on", state === "on"); main.setAttribute("aria-current", "true"); }
  else { eq?.remove(); main.removeAttribute("aria-current"); }
  if (state === "fail" && !no) main.append(el("span", {class: "tl-fail", text: "못 열었어요"})); else if (state !== "fail") no?.remove();
}
function markPlaying() {                                                          // 부르는 곳: renderNow의 끝, 목록을 새로 그린 바로 뒤. 1초마다 오는 재생 자리에는 안 부름
  if (!S.snap) return; const {key, state} = nowMark(S.snap), fail = S.failed;
  for (const id of MARKED) for (const li of $(id).querySelectorAll("li[data-song]")) { const k = li.dataset.song; markRow(li, k === key ? state : k === CHART.wait ? "wait" : k === fail ? "fail" : ""); }
  const hero = $("mine-body").querySelector(".m-hero"); hero?.classList.toggle("spin", state === "on" && hero.dataset.top === key);      // 내 기록의 1위 곡이 나오는 동안 레코드가 돎
}
function songFailed(song) { S.failed = coverKey(song); clearTimeout(S.failT); S.failT = setTimeout(() => { S.failed = ""; markPlaying(); }, FAIL_MS); markPlaying(); }      // 못 열어서 저절로 다음 곡으로 넘어간 곡
// 대기열 화면: 지금 나오는 곡은 맨 위에 따로. 앞으로 나올 곡은 정말 나올 순서대로, 이미 지나간 곡은 아래에 따로
function queueParts(s) {
  const next = nextUp(s).filter((i) => i !== s.index), left = new Set(next);
  return {next, past: s.queue.map((_, i) => i).filter((i) => i !== s.index && !left.has(i))};
}
// 다 듣는 데 남은 시간: 지금 곡의 남은 부분과 다음 곡들. 배속이면 그만큼 짧음. 길이를 모르는 곡이 있으면 '넘게'
function leftText(s) {
  const l = theirList(), repeat = l ? l.repeat : s.repeat; if (guest() && !l || repeat === "one") return "";
  const next = l ? l.songs : [...new Set(queueParts(s).next)].map((i) => s.queue[i]), t = l ? cur() : s.index >= 0 ? s.queue[s.index] : null; if (!next.length) return "";
  const all = repeat === "all", ms = next.reduce((n, x) => n + (x.duration_ms || 0), 0) + (t ? Math.max(0, (t.duration_ms || 0) - (all ? 0 : songPos())) : 0);
  return ms ? `${all ? "한 바퀴" : "남은 시간"} ${listenedText(ms / (s.player.speed || 1))}${l?.more || next.some((x) => !x.duration_ms) ? " 넘게" : ""}` : "";
}
function drawLeft() { const n = $("queue-list").querySelector(".q-left"), text = n && leftText(S.snap); if (n && n.textContent !== text) n.textContent = text; }
function upCount(s) { return new Set(queueParts(s).next).size; }                 // 앞으로 나올 곡 수. 섞어서 되풀이하면 다음 바퀴의 같은 곡이 목록에 또 있음
// 친구가 튼 곡의 소리가 안 나는 까닭(party.py의 wait). 나고 있으면 빈 글
const hostName = () => S.snap?.party?.host?.name || "만든 사람";
function waitText(p) { return !guest() ? "" : {me: "나만 멈췄어요", host: `${hostName()}님이 잠깐 멈췄어요`, open: "같은 곡을 여는 중…", join: "자리를 맞추는 중…", over: "다음 곡을 기다리는 중", cant: "이 곡은 못 들어요. 다음 곡부터 같이 들어요"}[p?.wait] || ""; }
const theirNext = () => (guest() && S.snap.party.next) || null;
// 친구의 대기열: 보기만 함. 친구의 앱이나 칼리가 옛것이면 다음 곡 하나만 앎(theirNext). own: 친구 PC에만 있는 곡이 이어서 몇 곡인지
const theirList = () => (guest() && S.snap.party.list) || null;
const theirSongs = () => theirList()?.songs || [theirNext()].filter(Boolean);
const theirCount = () => theirSongs().reduce((n, t) => n + (t.own || 1), theirList()?.more || 0);
// 대기열 맨 위 칸. 1초마다 불리므로 바뀐 것이 있을 때만 다시 그림
function nowState(s) {
  const t = guest() ? cur() : s.index >= 0 ? s.queue[s.index] : null; if (!t) return null;
  if (guest()) return {text: waitText(s.party) || `지금 재생 중 · ${hostName()}님과 같이`, on: !s.party.wait && s.player.playing && !s.player.paused};
  if (s.together) return s.together.phase === "live" ? {text: "지금 재생 중 · 통화방", on: true} : {text: `지금 곡 · ${PHASE[s.together.phase] || "준비 중"}`, on: false};
  if (s.player.preparing) return {text: "지금 곡 · 음원을 준비하는 중", on: false};
  return s.player.playing && !s.player.paused ? {text: "지금 재생 중", on: true} : {text: "지금 곡 · 멈춰 있음", on: false};
}
function renderQueueNow() {
  const s = S.snap; if (!s) return;
  const box = $("queue-now"), st = nowState(s), t = cur(); box.hidden = !st; if (!st) { S.queueNowKey = ""; return; }
  const key = [t.id, t.title, t.artist, t.duration_ms, t.cover, t.fmt, COVERS.get(coverKey(t)), st.text].join("|"); if (S.queueNowKey === key) return; S.queueNowKey = key;
  box.classList.toggle("on", st.on);
  box.replaceChildren(el("div", {class: "qn-head"}, el("span", {class: "eq", "aria-hidden": "true"}, el("i"), el("i"), el("i"), el("i"), el("i")), el("b", {text: st.text})),
    el("ol", {class: "track-list"}, trackRow(t, s.index, true, () => setView("now"))));
}
// 왼쪽 메뉴 오른쪽 끝의 작은 글: 앞으로 나올 곡 몇 곡(지금 곡과 지나간 곡은 안 셈), 오늘 들은 시간. 없으면 안 보임
function todayText(ms) { const m = Math.floor((ms || 0) / 60000); return !m ? "" : m < 60 ? `오늘 ${m}분` : `오늘 ${Math.floor(m / 60)}시간`; }
function renderNavNotes() {
  const s = S.snap, put = (id, text) => { if ($(id).textContent !== text) countTo($(id), text, true); };
  const n = theirList() ? theirCount() : s.queue ? upCount(s) : 0; const w = wishes().length; $("nav-queue").classList.toggle("wish", w > 0); put("nav-queue", w ? `신청 ${w}` : n ? `${n}곡` : ""); put("nav-mine", todayText(s.today_ms));
}
const PC_ICON = "M4.5 5.5h15v10h-15zM9 19h6M12 15.5V19";
function theirRow(t) {
  const li = trackRow(t.own ? {title: `${hostName()}님 PC에 있는 곡${t.own > 1 ? ` ${t.own}곡` : ""}`, artist: "나올 때 제목이 보여요", duration_ms: t.duration_ms, kind: "web"} : t, 0, false, null);
  li.classList.add("theirs"); if (t.own) { li.classList.add("pc"); li.querySelector(".sw").append(lineIcon(PC_ICON)); }
  if (t.by) li.querySelector(".tl-main").after(el("span", {class: "badge by", text: t.mine ? "내 신청곡" : `${t.by}님 신청`, title: t.mine ? "내가 신청한 곡" : `${t.by}님이 신청한 곡`}));
  li.song = t.own || !t.page_url ? null : t; return li;
}
function renderQueue() {
  renderNavNotes();
  const s = S.snap, list = $("queue-list"), {next, past} = queueParts(s);
  if (S.qd?.on) { if (S.qd.order === s.order) { S.qd.late = true; renderQueueNow(); renderNext(); return; } dragEnd(false); toast("그사이 대기열이 바뀌어서 끌던 곡은 그대로 뒀어요."); }      // 끄는 동안에는 줄을 새로 안 만듦. 차례가 바뀌었으면 그만둠
  const f = document.activeElement, held = f && f.classList?.contains("q-grip") && list.contains(f) ? {id: f.dataset.id, n: S.qRow ?? [...list.querySelectorAll(".q-grip")].indexOf(f)} : null; S.qRow = null; const onPast = !!f?.classList?.contains("past-btn") && list.contains(f);
  const mo = MO.Q.shot(list); list.replaceChildren(); renderQueueNow();
  if (s.index >= 0 && next.length && !guest()) list.append(el("li", {class: "list-head muted small"}, el("span", {text: "다음 곡"}), el("span", {class: "q-left", title: "지금 곡의 남은 부분까지 더한 시간이에요"})));
  if (guest()) {                                                                  // 다음 곡은 만든 사람이 정함. 내 대기열은 나간 뒤에 이어짐
    const l = theirList(), songs = theirSongs(), head = (text, ...more) => el("li", {class: "list-head muted small"}, el("span", {text}), ...more);
    list.append(head(l?.repeat === "one" ? "한 곡 반복 중 · 넘기면 나올 곡" : "다음 곡", l ? el("span", {class: "q-left", title: "지금 곡의 남은 부분까지 더한 시간이에요"}) : null), ...(songs.length ? songs.map(theirRow) : [el("li", {class: "muted", text: l ? "다음에 나올 곡이 없어요." : `${hostName()}님이 고르면 여기에 보여요.`})]));
    if (l?.more) list.append(el("li", {class: "muted", text: `그 뒤에 ${l.more}곡이 더 있어요.`}));
    if (canWish()) list.append(el("li", {class: "wish-tip"}, el("span", {text: "듣고 싶은 곡이 있으면 신청해 보세요."}), el("button", {class: "btn ghost small", type: "button", text: "곡 신청하기", onclick: () => setView("find")})));
    if (next.length && !l) list.append(head("내 대기열 · 나가면 이어져요"));
  }
  if (!next.length && !guest()) list.append(s.index >= 0 || s.queue.length ? el("li", {class: "muted", text: s.index >= 0 ? "다음에 나올 곡이 없어요." : "대기열이 비어 있어요."}) : el("li", {class: "blank-li"}, blank("queue", "아직 고른 곡이 없어요", "여기에 넣은 차례대로 이어서 나와요. 링크는 여러 개를 한 번에 붙여넣어도 돼요.", lead("음악 고르기", {"data-view": "pick"}))));
  const add = (i, first, at) => { const t = s.queue[i], li = trackRow(t, i, false, () => call("play_index", {i}),
    el("span", {class: "row-acts"}, t.by ? el("span", {class: "badge by", text: `${t.by}님 신청`, title: `${t.by}님이 신청한 곡`}) : t.auto && i > s.index ? el("span", {class: "badge", text: "연관"}) : null, rowLink(songOf(t)),
      first ? el("span", {class: "btn ghost small unseen", "aria-hidden": "true", text: "다음에"}) : el("button", {class: "btn ghost small", text: "다음에", title: "지금 곡 바로 다음에 재생", onclick: () => call("play_next", {i}).then(() => toast("다음 곡으로 옮겼어요."))}),
      el("button", {class: "icon-btn small x-ic", "aria-label": "빼기", title: "빼기", onclick: () => dropOne(i)}, crossIcon())));
    li.at = i; if (at >= 0) { li.dataset.at = at; li.prepend(gripOf(t, at, spots)); } if (!guest()) { li.dataset.sel = t.id; li.selSong = songOf(t); li.prepend(el("span", {class: "sel-tick", "aria-hidden": "true"})); } list.append(li); };
  const spots = nextSpots(s), at = spots.length > 1; if (!theirList()) next.forEach((i, n) => add(i, n === 0, at ? spots[n] : -1));
  if (held) { const g = [...list.querySelectorAll(".q-grip")], own = g.map((b, n) => [b, Math.abs(n - held.n)]).filter(([b]) => b.dataset.id === held.id).sort((x, y) => x[1] - y[1])[0]; (own?.[0] || g[Math.min(held.n, g.length - 1)])?.focus({preventScroll: true}); }      // 그 곡의 손잡이를 따라감(두 번 나오면 가까운 쪽)
  const fold = theirList() ? next : past;                                         // 친구의 대기열이 보이는 동안에는 내 대기열을 접어 둠
  if (fold.length) {                                                              // 지나간 곡은 한 줄로 접어 둠. 펼친 것은 앱을 켠 동안만 기억
    const open = !!S.pastOpen, b = el("button", {class: "past-btn", type: "button", "aria-expanded": String(open), onclick: () => { S.pastOpen = !S.pastOpen; renderQueue(); }}); b.innerHTML = `<span>${theirList() ? `내 대기열 ${fold.length} · 나가면 이어져요` : `지나간 곡 ${fold.length}`}</span>` + '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 9.5 6 6 6-6"/></svg>';
    list.append(el("li", {class: "list-head past-head"}, b)); if (open) fold.forEach((i, n) => add(i, !!theirList() && !n, theirList() && at ? spots[n] : -1)); if (onPast) b.focus({preventScroll: true});
  } else S.pastOpen = false;
  if (mo) MO.play(mo.why, () => MO.Q.land(list, mo));
  $("queue-clear").hidden = !!theirList() || s.queue.length < (s.index >= 0 ? 2 : 1); $("queue-keep").hidden = guest() || !s.queue.length; if (S.view === "queue") paintSel(); drawLeft();
  renderNext();
}
// ---- 대기열 순서 바꾸기: 곡을 끌어서 놓거나, 왼쪽 손잡이에서 위아래 화살표. 자리는 '다음에 나올 순서'(s.next)의 몇 번째인지로 말함: 섞는 중에도 보이는 자리에 그대로 놓이게.
// 보내는 말에는 보고 있던 차례의 이름(s.order)이 같이 가서, 그사이 곡이 바뀌었으면 앱이 옮기지 않음. 지금 곡과 지나간 곡은 못 옮김
function nextSpots(s) { return nextUp(s).map((i, n) => (i === s.index ? -1 : n)).filter((n) => n >= 0); }
// spots: 화면에 보이는 줄들의 자리. from번째 줄을 빼고 난 뒤 to번째 줄이 되게 하려면 앱에 말할 자리. 숨어 있는 지금 곡은 건너뜀
function dropSpot(spots, from, to) { const a = spots[from], left = spots.filter((_, n) => n !== from).map((x) => (x > a ? x - 1 : x)); return to ? left[to - 1] + 1 : 0; }
// 손을 놓을 줄. tops: 줄마다 [위, 아래], y: 마우스. 줄의 가운데를 넘으면 그 다음 자리
function dropRow(rows, y, from) { let to = 0; for (const [n, [top, bottom]] of rows.entries()) if (n !== from && y > (top + bottom) / 2) to++; return to; }
async function moveNext(spots, from, to) {
  if (from === to || to < 0 || to >= spots.length) return true;
  const r = await call("reorder", {a: spots[from], b: dropSpot(spots, from, to), order: S.snap.order}); if (!r.ok && r.message) toast(r.message); return !!r.ok;
}
const GRIP = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01"/></svg>';
function gripOf(t, at, spots) {
  const n = spots.indexOf(at), b = el("button", {class: "q-grip", type: "button", "data-at": at, "data-id": t.id, title: "끌어서 순서 바꾸기 (위아래 화살표로도 돼요)", "aria-label": `${t.title}, 다음 곡 ${spots.length}곡 중 ${n + 1}번째. 위아래 화살표로 순서 바꾸기`});
  b.innerHTML = GRIP; return b;
}
function dragStart(d) {
  const list = $("queue-list"), at = list.getBoundingClientRect().top; d.on = true; for (const li of list.children) MO.still(li); d.order = S.snap.order; d.spots = nextSpots(S.snap); d.from = d.to = d.spots.indexOf(Number(d.li.dataset.at));
  d.rows = [...list.querySelectorAll("li[data-at]")].map((li) => { const r = li.getBoundingClientRect(); return [r.top - at, r.bottom - at]; });
  d.line = el("div", {class: "q-line", "aria-hidden": "true"}); list.append(d.line); d.li.classList.add("drag"); document.documentElement.classList.add("dragging-row");
  try { list.setPointerCapture(d.id); } catch {}
  MO.play("queue", () => MO.Q.start(d));
}
function dragShow(d) {                                                           // 화면을 그릴 때마다 한 번. 위아래 끝에 가까우면 목록을 굴림
  d.frame = 0; if (S.qd !== d || !d.on) return;
  const main = $("main"), box = main.getBoundingClientRect(), edge = 56, over = d.y < box.top + edge ? d.y - box.top - edge : d.y > box.bottom - edge ? d.y - box.bottom + edge : 0, was = main.scrollTop;
  if (over) main.scrollTop += Math.max(-18, Math.min(18, over / 3));
  d.to = dropRow(d.rows, d.y - $("queue-list").getBoundingClientRect().top, d.from);
  if (!d.mo || !MO.play("queue", () => MO.Q.show(d))) dropLine(d);
  if (over && main.scrollTop !== was) d.frame = requestAnimationFrame(() => dragShow(d));
}
// 한 곡 빼기. 연관 재생이 넣은 곡이면 앱이 취향으로도 배움(core.py remove): 그렇다고 말하고 되돌릴 수 있게
async function dropOne(i) {
  MO.Q.mark("drop"); const r = await call("remove", {i}); if (!r?.learned) return;
  toast("이 곡은 한동안 이어서 틀지 않을게요.", "되돌리기", async () => { MO.Q.mark(); const u = await call("queue_many", {op: "undo", ids: []}); if (!u.ok) toast("그사이 대기열이 바뀌어서 되돌리지 못했어요."); }, "drop");
}
function dropLine(d) {                                                           // 움직임이 꺼져 있으면 줄은 그대로 두고 놓을 자리에 선만
  const n = d.to + (d.to > d.from ? 1 : 0), y = n < d.rows.length ? d.rows[n][0] - 1 : d.rows[n - 1][1] + 1; d.line.style.transform = `translateY(${y}px)`; d.line.hidden = d.to === d.from;
}
function dragEnd(drop) {
  const d = S.qd; if (!d) return; S.qd = null; if (d.frame) cancelAnimationFrame(d.frame); if (!d.on) return;
  d.line.remove(); document.documentElement.classList.remove("dragging-row"); S.qClick = performance.now();
  const go = drop && d.to !== d.from; if (d.mo && !MO.play("queue", () => MO.Q.end(d, go))) MO.Q.put(d); if (!go) d.li.classList.remove("drag"); else moveNext(d.spots, d.from, d.to).then((ok) => { if (!ok) renderQueue(); });      // 놓으면 새 차례가 올 때까지 흐린 채로
  if (d.late && !go) renderQueue();
}
{ const list = $("queue-list"); let busy = "";
  const pickable = (e) => { const li = e.target.closest("li[data-sel]"); return li && selOn() && (S.sel || (e.ctrlKey || e.metaKey || e.shiftKey) && !e.target.closest("button")) ? li : null; };
  list.addEventListener("click", (e) => { const li = pickable(e); if (!li || S.qClick && performance.now() - S.qClick < 80) return; e.preventDefault(); e.stopPropagation(); togglePick(li, e.shiftKey); }, true);      // 고르는 동안은 누르면 틀지 않고 고름
  list.addEventListener("keydown", (e) => { if (e.key !== "Enter" || !S.sel || !e.target.classList.contains("tl-main")) return; e.preventDefault(); togglePick(e.target.closest("li")); });
  list.addEventListener("pointerdown", (e) => {
    const li = e.target.closest("li[data-at]"), grip = e.target.closest(".q-grip"); if (e.button || !li || S.qd || S.sel || (!grip && (e.pointerType !== "mouse" || e.target.closest("button")))) return;      // 손가락은 손잡이로만: 나머지는 화면을 굴리는 데 씀
    S.qd = {li, id: e.pointerId, x: e.clientX, y0: e.clientY, y: e.clientY, on: false};
  });
  window.addEventListener("pointermove", (e) => {
    const d = S.qd; if (!d || e.pointerId !== d.id) return; if (!e.buttons) return dragEnd(false); d.y = e.clientY;
    if (!d.on) { if (Math.hypot(e.clientX - d.x, d.y - d.y0) < 6) return; if (!d.li.isConnected) { S.qd = null; return; } dragStart(d); }
    if (!d.frame) d.frame = requestAnimationFrame(() => dragShow(d));
  });
  window.addEventListener("pointerup", (e) => { const d = S.qd; if (!d || e.pointerId !== d.id) return; if (d.on) { d.y = e.clientY; if (d.frame) cancelAnimationFrame(d.frame); d.frame = 0; const at = $("main").scrollTop; dragShow(d); $("main").scrollTop = at; } dragEnd(true); });
  for (const ev of ["pointercancel", "blur"]) window.addEventListener(ev, () => dragEnd(false));
  window.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.qd?.on) { e.preventDefault(); e.stopPropagation(); dragEnd(false); } }, true);
  $("main").addEventListener("scroll", () => { const d = S.qd; if (d?.on && !d.frame) d.frame = requestAnimationFrame(() => dragShow(d)); }, {passive: true});
  list.addEventListener("click", (e) => { if (S.qClick && performance.now() - S.qClick < 80) { e.preventDefault(); e.stopPropagation(); } S.qClick = 0; }, true);      // 끌고 놓은 것은 누른 것이 아님
  list.addEventListener("dragstart", (e) => e.preventDefault());                 // 커버 그림이 따로 끌려 나가지 않게
  list.addEventListener("keydown", async (e) => {
    const b = e.target.closest(".q-grip"), step = {ArrowUp: -1, ArrowDown: 1}[e.key]; if (!b || !step) return; e.preventDefault();
    if (busy === S.snap.order) return; const spots = nextSpots(S.snap), from = spots.indexOf(Number(b.dataset.at)), to = from + step; if (from < 0 || to < 0 || to >= spots.length) return;
    busy = S.snap.order; S.qRow = to; MO.Q.mark(); if (!await moveNext(spots, from, to)) { busy = ""; S.qRow = null; }          // 누르고 있어도 한 칸씩: 새 차례가 온 다음에 또
    document.activeElement?.closest?.(".q-grip")?.scrollIntoView({block: "nearest"});
  });
}
// ---- 재생 화면의 다음 곡도 끌어서 순서를 바꿈(카드와 목록 모두). 하는 일은 대기열과 같음(moveNext). 손가락으로는 화면을 굴려야 해서 마우스만
function upCell(cells, x, y) { let to = 0, best = Infinity; cells.forEach(([l, t, w, h], n) => { const d = Math.hypot(Math.max(0, l - x, x - l - w), Math.max(0, t - y, y - t - h) * 1.5) + Math.hypot(l + w / 2 - x, t + h / 2 - y) / 1e3; if (d < best) { best = d; to = n; } }); return to; }      // 마우스가 있는 칸, 틈이면 가까운 칸
function upStart(d) {
  const box = $("up-list"); d.on = true; d.order = S.snap.order; d.spots = nextSpots(S.snap); d.li2 = [...box.querySelectorAll("li[data-at]")]; for (const li of d.li2) MO.still(li); d.from = d.to = d.li2.indexOf(d.li); d.cells = d.li2.map((li) => [li.offsetLeft, li.offsetTop, li.offsetWidth, li.offsetHeight]);
  d.top0 = box.scrollTop; d.li.classList.add("drag"); document.documentElement.classList.add("dragging-row"); try { box.setPointerCapture(d.id); } catch {} MO.play("queue", () => MO.G.start(d));
}
function upShow(d) {
  d.frame = 0; if (S.ud !== d || !d.on) return; const box = $("up-list"), r = box.getBoundingClientRect(), was = box.scrollTop, over = d.y < r.top + 20 ? d.y - r.top - 20 : d.y > r.bottom - 20 ? d.y - r.bottom + 20 : 0; if (over && box.scrollHeight > box.clientHeight + 1) box.scrollTop += Math.max(-12, Math.min(12, over / 3));
  d.to = upCell(d.cells, d.x - r.left + box.scrollLeft, d.y - r.top + box.scrollTop); if (!d.mo || !MO.play("queue", () => MO.G.show(d))) d.li2.forEach((li, n) => li.classList.toggle("aim", n === d.to && n !== d.from));
  if (box.scrollTop !== was) d.frame = requestAnimationFrame(() => upShow(d));
}
function upEnd(drop) {
  const d = S.ud; if (!d) return; S.ud = null; if (d.frame) cancelAnimationFrame(d.frame); if (!d.on) return; document.documentElement.classList.remove("dragging-row"); for (const li of d.li2) li.classList.remove("aim"); S.qClick = performance.now();
  const go = drop && d.to !== d.from; if (d.mo && !MO.play("queue", () => MO.G.end(d, go))) MO.G.put(d); if (go) moveNext(d.spots, d.from, d.to).then((ok) => { if (!ok) renderNext(); }); else { d.li.classList.remove("drag"); if (d.late) renderNext(); }
}
{ const box = $("up-list");
  box.addEventListener("pointerdown", (e) => { const li = e.target.closest("li[data-at]"); if (!li || e.button || e.pointerType !== "mouse" || S.ud || S.qd) return; S.ud = {li, id: e.pointerId, x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY, on: false}; });
  window.addEventListener("pointermove", (e) => { const d = S.ud; if (!d || e.pointerId !== d.id) return; if (!e.buttons) return upEnd(false); d.x = e.clientX; d.y = e.clientY; if (!d.on) { if (Math.hypot(d.x - d.x0, d.y - d.y0) < 6) return; if (!d.li.isConnected) { S.ud = null; return; } upStart(d); } if (!d.frame) d.frame = requestAnimationFrame(() => upShow(d)); });
  window.addEventListener("pointerup", (e) => { const d = S.ud; if (!d || e.pointerId !== d.id) return; if (d.on) { if (d.frame) cancelAnimationFrame(d.frame); d.x = e.clientX; d.y = e.clientY; upShow(d); } upEnd(true); });
  for (const ev of ["pointercancel", "blur"]) window.addEventListener(ev, () => upEnd(false));
  window.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.ud?.on) { e.preventDefault(); e.stopPropagation(); upEnd(false); } }, true);
  box.addEventListener("click", (e) => { if (S.qClick && performance.now() - S.qClick < 80) { e.preventDefault(); e.stopPropagation(); } S.qClick = 0; }, true); box.addEventListener("dragstart", (e) => e.preventDefault());
}
// 반복과 섞기 버튼. 누르는 순서는 칼리 음악봇과 같게 끔, 한 곡, 전체
const REPEAT = {off: ["반복 꺼짐", "one"], one: ["한 곡 반복 중", "all"], all: ["전체 반복 중", "off"]};
function renderModes() {
  const s = S.snap, [label, next] = REPEAT[s.repeat] || REPEAT.off, r = $("repeat-btn"), f = $("shuffle-btn");
  r.classList.toggle("on", next !== "one"); r.setAttribute("aria-pressed", String(next !== "one")); r.title = label; r.setAttribute("aria-label", label); $("repeat-one").hidden = s.repeat !== "one"; $("repeat-tag").textContent = {one: "지금 곡", all: "전체 곡"}[s.repeat] || "";
  const mix = s.shuffle ? "섞어서 재생 켜짐" : "섞어서 재생 꺼짐";
  f.classList.toggle("on", !!s.shuffle); f.setAttribute("aria-pressed", String(!!s.shuffle)); f.title = mix; f.setAttribute("aria-label", mix);
}
// 다음에 정말 나올 순서(대기열 번호). 전체 반복이면 한 바퀴 돌아 처음 곡부터 이어짐
function nextUp(s) { return Array.isArray(s.next) ? s.next.filter((i) => s.queue[i]) : s.queue.map((_, i) => i).slice(s.index + 1); }
// 다음 곡이 네 곡보다 적으면 남는 자리에 즐겨찾기와 최근에서 고른 곡을 보여 줌. 누르면 대기열에 들어감. 이미 가진 목록에서만 고르므로 어디에도 묻지 않음.
// 곡이 바뀔 때만 새로 고름(보는 동안 자리가 바뀌면 잘못 누름). 같이 듣는 손님, 통화방 송출 중의 내 PC 파일, 그만 듣기로 한 곡은 뺌
const SUG = 4;
function sugAll(s) {
  if (guest() || !s.queue?.length) return []; const t = cur(), l = lib(), seed = t ? coverKey(t) : "", key = `${s.order && t ? t.id : ""}|${seed}`; if (S.sugKey === key && S.sug.length >= SUG * 2) return S.sug;
  const stops = s.taste?.stops || [], seen = new Set(seed ? [seed] : []), rank = (list, from) => list.map((x) => ({...x, from})).sort((a, b) => hue(coverKey(a) + seed) - hue(coverKey(b) + seed));
  const favs = rank([...(l.karly.favorites || []), ...l.pc.favorites], "fav"), old = rank((l.recent || []).slice(0, 60), "recent"), all = [];
  for (let i = 0; i < Math.max(favs.length, old.length) && all.length < 24; i++) for (const x of [favs[i], old[i]]) { const k = x && coverKey(x); if (!k || seen.has(k) || x.stream || stops.some((y) => y.singer ? y.singer === x.artist : sameSong(y, x))) continue; seen.add(k); all.push(x); }
  S.sugKey = key; return S.sug = all;
}
function sugNow(s) {
  const room = SUG - nextUp(s).length; if (room <= 0 || partOff("next")) return []; const have = favKeys(s.queue);
  return sugAll(s).filter((x) => !have.has(coverKey(x)) && !(s.together && x.path)).slice(0, room);
}
const PLUS = "M12 5.5v13M5.5 12h13";
function sugRow(x) {
  const add = async () => { if (li.dataset.busy) return; li.dataset.busy = "1"; await playSongs([x], "queue"); delete li.dataset.busy; };
  const b = el("button", {class: "add", type: "button", title: "대기열에 넣기", "aria-label": `${x.title}, 대기열에 넣기`, onclick: add}), li = trackRow({...x, kind: x.path ? "file" : "web"}, 0, false, add, b); li.sug = {title: x.title, artist: x.artist, duration_ms: x.duration_ms, ...(x.path ? {path: x.path} : {url: x.url})}; b.append(lineIcon(PLUS)); li.querySelector(".tl-dur").remove(); return li;
}
// 다음 곡: 플레이어 아래. 몇 곡을 어떤 모양으로 보일지는 fitNow가 남는 자리를 보고 정함
function renderNext() { if (!S.upStay) S.upKey = null; fitNow(); }      // upStay: 설정만 바뀐 것이라 곡은 그대로. 다시 만들면 움직이던 줄이 끊김
function drawNext(line, count, cols) {
  const s = S.snap; if (!s) return;
  S.drawn = [line, cols]; const theirs = theirSongs(), them = theirs.length > 0, rest = them ? theirs : nextUp(s), total = them ? theirCount() : upCount(s), sug = sugNow(s), tight = $("main").classList.contains("split") && $("up-next").clientHeight < upCards() + UP_FOOT, key = `${line}|${UP_LINE}|${count}|${cols}|${tight}|${sug.map(coverKey)}|${!!s.settings?.related}|${them ? JSON.stringify(theirs) : ""}`; if (S.upKey === key) return; S.upKey = key;
  $("up-next").classList.toggle("line", line); $("up-next").classList.toggle("only", line && UP_LINE < 72); $("up-next").classList.toggle("own", guest() && !them); $("up-next").classList.toggle("list", upLook() === "list"); for (const b of $("up-look").children) { const on = b.dataset.to === upLook(); b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); } $("up-list").style.setProperty("--up-cols", cols);
  const box = $("up-list"), at = box.scrollTop;                                  // 곡이 바뀌어 다시 그려도 보던 자리 그대로
  if (S.ud?.on) { if (S.ud.order === s.order) { S.ud.late = true; S.upKey = null; return; } upEnd(false); }                    // 끄는 동안에는 새로 안 만듦. 차례가 바뀌었으면 그만둠
  const mo = MO.G.shot(box), spots = guest() ? [] : rest.map((i, n) => (i === s.index ? -1 : n)); box.replaceChildren(...rest.slice(0, count).map((i, n) => { if (them) return theirRow(i); const li = trackRow(s.queue[i], 0, false, () => call("play_index", {i})); li.at = i; if (!line && rest.length > 1 && spots[n] >= 0) { li.dataset.at = spots[n]; li.dataset.id = s.queue[i].id; } return li; }), ...sug.slice(0, Math.max(0, count - rest.length)).map(sugRow));
  for (const [n, li] of [...box.children].entries()) coverInk(li, li.querySelector(".sw img"), n < rest.length ? them ? rest[n].own ? null : rest[n] : s.queue[rest[n]] : sug[n - rest.length]);
  $("up-title").textContent = them ? (theirList()?.repeat === "one" ? "한 곡 반복 중" : "다음 곡") : guest() ? "내 대기열 · 나가면 이어져요" : s.repeat === "one" && s.index >= 0 ? (line ? "한 곡 반복 중" : "한 곡 반복 중 · 다음을 누르면 나올 곡") : !rest.length ? "다음 곡이 없어요" : s.queue[rest[0]]?.auto ? "다음 곡 · 연관 재생" : "다음 곡";
  const froms = new Set(sug.map((x) => x.from)), where = froms.size > 1 ? "즐겨찾기와 최근에서" : froms.has("fav") ? "즐겨찾기에서" : "최근에서"; $("up-next").classList.toggle("sug", !!sug.length && rest.length < count);
  $("up-why").hidden = !sug.length || rest.length >= count; $("up-why").textContent = rest.length ? `남는 자리는 ${where} 골랐어요` : `${where} 골랐어요`; $("up-rel").hidden = guest() || !!s.settings?.related || rest.length >= SUG || !s.queue.length; $("up-none").hidden = guest() || rest.length > 0 || sug.length > 0;
  box.scrollTop = at;
  const left = rest.length - Math.min(count, rest.length); $("up-more").hidden = !line || !left; $("up-more").textContent = `${Math.max(1, total - Math.min(count, total))}곡 더`; const all = $("up-all"); all.hidden = true; const over = left || box.scrollHeight > box.clientHeight + 1; all.hidden = line || !over || tight; if (!line && over && tight) { $("up-more").hidden = false; $("up-more").textContent = "전체 보기"; } if (!all.hidden) { box.scrollTop = at; all.textContent = `전체 보기 · ${total}곡`; } if (mo) MO.play(mo.why, () => MO.G.land(box, mo));
}
// 넘기면 칼리가 어디까지 트는지. 접속구가 옛것이거나 남은 곡이 없으면 이 곡까지만
const carryText = (tg) => { const c = tg?.carry; return c?.songs ? `이 곡과 남은 ${c.songs}곡을 이어서 직접 틀어요.${c.skips ? ` 칼리가 열 수 없는 ${c.skips}곡은 건너뛰어요.` : ""}` : "이 곡을 이어서 직접 틀어요."; };
function renderRest() {
  const r = S.snap.rest, box = $("rest-box"); box.hidden = !r; if (!r) return showLive("rest", null);
  const more = [r.now && `지금 "${r.now}"`, r.left ? `남은 ${r.left}곡` : "마지막 곡이에요"].filter(Boolean).join(" · ");
  $("rb-where").textContent = $("rb-where").title = r.guild_name; $("rb-msg").textContent = more;
  showLive("rest", {text: "칼리가 이어서 트는 중", full: `${r.guild_name} · 칼리가 이어서 트는 중`, dot: "dot warn"});
}
const PHASE = {starting: "송출 준비 중", queued: "칼리 대기열에서 차례를 기다리는 중", live: "내 PC에서 송출 중", paused: "일시정지",
  karly: "칼리가 직접 재생 중", finished: "곡이 끝났어요", denied: "칼리가 받지 않았어요", error: "연결이 끊겼어요"};
function renderTogether() {
  const tg = S.snap.together, on = !!tg && Object.keys(tg).length > 0, box = $("share-box"), put = (id, x) => { if ($(id).textContent !== x) $(id).textContent = x; };
  const was = S.tgWas, now = S.tgWas = on ? tg.phase || "error" : "", told = () => { if (was !== undefined) MO.share(was, now); };
  box.hidden = !on; if (!on) { $("tb-more").open = false; showLive("together", null); return told(); }
  const title = PHASE[tg.phase] || "다 같이 듣기", dot = "dot " + ({live: "live", paused: "warn", queued: "warn", starting: "warn", karly: "warn"}[tg.phase] || "bad"), say = tg.reason || tg.message || "";
  const live = ["live", "paused"].includes(tg.phase), c = tg.carry?.songs || 0;
  put("tb-title", title); $("tb-dot").className = dot;
  put("tb-where", `${tg.guild_name || "서버"}${tg.phase === "queued" && tg.queue_pos ? ` · 대기열 ${tg.queue_pos}번째` : ""}`); $("tb-where").title = tg.guild_name || "";
  put("tb-msg", say);
  put("tb-how", `소리는 내 PC에서 만들고 칼리는 통화방에 그대로 전달해요${tg.bitrate_k ? ` (${tg.bitrate_k}kbps)` : ""}. ${S.snap.settings?.hear_while_sharing ? "" : "통화방에서 나오니까 내 PC 소리는 꺼 둬요. "}앱을 끄거나 PC가 잠들면 칼리가 같은 자리부터 ${c ? "남은 대기열까지 " : ""}이어서 틀어요.`);
  put("tb-handoff", c ? `칼리에게 ${c + 1}곡 넘기기` : "칼리에게 넘기기"); $("tb-this").hidden = !live || !c; $("tb-handoff").title = c && tg.carry.skips ? `칼리가 열 수 없는 ${tg.carry.skips}곡은 건너뛰어요` : "";
  put("tb-stop", tg.phase === "queued" && S.snap.features?.includes("take_back") ? "내 차례 빼기" : "서버 재생 끝내기");     // 기다리는 중에는 나오던 음악을 멈추지 않음
  $("tb-resend").hidden = !tg.can_resend; $("tb-handoff").hidden = !live;
  showLive("together", {text: title, full: `${tg.guild_name || "서버"} · ${title}`, dot, bad: say && (tg.can_resend || ["error", "denied"].includes(tg.phase)) ? say : ""}); told();
}
// 같이 듣는 두 가지(together: 서버로 송출, party: 고른 사람)가 한 단추와 한 자리를 씀. x가 없으면 그쪽은 끝난 것. bad: 알아야 할 까닭. 칸이 접혀 안 보이면 알림으로 한 번
S.live = {}; S.liveSaid = {};
function showLive(kind, x) {
  if (!x && !S.live[kind]) return; if (x) S.live[kind] = x; else { delete S.live[kind]; delete S.liveSaid[kind]; }
  const top = S.live.party || S.live.together || S.live.rest, pill = $("share-pill"); pill.hidden = !top; $("shell").classList.toggle("sharing", !!top);
  renderSlimLive(); if (!top) { openShareBox(false); return fitSide(); }
  if ($("sp-text").textContent !== top.text) $("sp-text").textContent = top.text; $("sp-dot").className = top.dot; pill.title = top.full; pill.setAttribute("aria-label", `${top.full}. 눌러서 버튼 보기`);
  fitSide(); if (!x) return;
  if (x.bad && x.bad !== S.liveSaid[kind] && boxTucked()) toast(x.bad); S.liveSaid[kind] = x.bad;
}
// 그 칸(live-box)은 왼쪽 아래 카드 안에 있음. 메뉴를 접었거나(side-rail) 창이 낮으면 연결 줄부터 빼고(side-tight), 그래도 안 들어가면(side-low) 단추 하나로 줄이고, 누르면 옆에 띄움
function boxTucked() { const c = $("shell").classList; return !S.boxOpen && (c.contains("side-rail") || c.contains("side-low")); }
function fitSide() {
  const sh = $("shell"), side = $("side-list"); if (!sh.classList.contains("sharing") || sh.classList.contains("side-rail")) { sh.classList.remove("side-tight", "side-low"); if (!sh.classList.contains("sharing")) return; }
  else if (!S.boxOpen && !$("tb-more").open && !$("pb-how").open) { const over = () => side.scrollHeight > side.clientHeight + 1 || $("conn-card").scrollHeight > $("conn-card").clientHeight + 1; sh.classList.remove("side-tight", "side-low"); if (over()) { sh.classList.add("side-tight"); if (over()) sh.classList.replace("side-tight", "side-low"); } }      // 펼쳐서 읽는 동안에는 안 바꿈
  if (S.boxOpen && !sh.classList.contains("side-rail") && !sh.classList.contains("side-low")) openShareBox(false);
}
function openShareBox(on) {
  if (!!S.boxOpen === on) return; S.boxOpen = on; const box = $("live-box"), pill = $("share-pill"), st = box.style;
  box.classList.toggle("float", on); pill.setAttribute("aria-expanded", String(on)); if (!on) { st.left = st.bottom = st.maxHeight = ""; fitSide(); return; }
  for (const t of [...$("toasts").children]) if (Object.values(S.liveSaid).some((x) => x && t.textContent === x)) t.remove();                       // 같은 까닭이 칸에 나오니 알림은 치움(좁은 창에서 버튼을 가림)
  openMore(false); const r = pill.getBoundingClientRect(), rail = $("shell").classList.contains("side-rail"), low = window.innerHeight - (rail ? r.bottom : r.top - 8);      // 접은 메뉴면 오른쪽 옆에, 낮은 창이면 단추 위에
  st.left = `${rail ? r.right + 10 : r.left}px`; st.bottom = `${Math.max(low, $("player").offsetHeight + 8)}px`; st.maxHeight = `${window.innerHeight - Math.max(low, $("player").offsetHeight + 8) - 8}px`;
}
function renderConn() {
  renderSlim();
  const s = S.snap; if (!s) return;
  const st = s.conn.state, me = s.me || {};
  const titles = {online: "칼리에 연결됨", connecting: "칼리에 연결하는 중", offline: "칼리에 연결할 수 없어요", login: "로그인이 필요해요", denied: "쓸 수 없는 계정이에요",
    off: "아직 로그인하기 전이에요", update_required: "새 버전이 필요해요", gate_outdated: "칼리 쪽이 옛 버전이에요"};
  $("conn-title").textContent = titles[st] || "칼리 연결";
  $("conn-card").title = titles[st] || "";
  $("set-conn").textContent = titles[st] || "칼리 연결"; $("set-dot").className = "dot " + (st === "online" ? "ok" : st === "connecting" ? "warn" : "bad");
  const meBox = $("conn-me"), meKey = `${me.name || ""}|${me.img || ""}|${S.imgGen || 0}`;     // 1초마다 새로 그리면 그림이 깜빡임
  if (meBox.dataset.key !== meKey) meBox.replaceChildren();
  if (me.name && meBox.dataset.key !== meKey) meBox.append(avatar(me, "av"), el("span", {text: me.name}));
  meBox.dataset.key = meKey;
  const line = $("conn-line"); line.replaceChildren();
  const tg = s.together;
  if (s.party?.role || tg) {}                                                    // 같이 듣는 칸(live-box)이 대신 보여 줌
  else if (st === "online") line.append(el("span", {class: "dot ok"}), document.createTextNode("칼리 대기 중"));
  else line.append(el("span", {class: "dot " + (st === "connecting" ? "warn" : "bad")}), document.createTextNode(graceText(s.access) || s.conn.message || ""));
  const pres = {on: "디스코드 프로필에 듣는 곡 표시 중", no_discord: "디스코드 앱이 꺼져 있어 상태를 못 띄워요", no_answer: "디스코드와 이어지지 않아 상태를 못 띄워요",
    no_id: "", off: ""};
  $("conn-presence").textContent = pres[s.presence] || ""; $("conn-presence").title = s.presence === "no_answer" ? "디스코드를 껐다 켜면 이어질 때가 많아요. 관리자 권한으로 켠 디스코드에는 이어지지 않아요." : ""; $("conn-presence").hidden = !pres[s.presence];      // 앱 ID가 없는 것은 쓰는 사람의 탓이 아니라서 말하지 않음
  askPresence();
}
// 디스코드 프로필에 듣는 곡을 보일지 처음 한 번만 물어봄. 창을 보고 있고 다른 창이 안 떠 있을 때. 5초 넘게 보였으면 물어본 것으로 적어서, 답 없이 앱을 꺼도 다시 안 물음(안 보이는 채로)
function askPresence() {
  const s = S.snap, box = $("presence-ask"), set = s.settings || {}; if (S.presAsk && set.presence) S.presAsk = 0;
  if (!S.presAsk) { if (!box.hidden) box.hidden = true; if (S.presDone || set.presence_asked || s.presence !== "ask" || !s.player?.playing || document.hidden || !document.hasFocus() || document.body.classList.contains("locked") || document.querySelector(".modal:not([hidden])") || watching() || !$("discord-tip").hidden) return; S.presAsk = Date.now(); }
  box.hidden = false; if (!S.presTold && Date.now() - S.presAsk > 5000) { S.presTold = true; call("save_settings", {changes: {presence_asked: true}}); }
}
async function sayPresence(on) { S.presAsk = 0; S.presDone = true; $("presence-ask").hidden = true; const r = await call("save_settings", {changes: {presence: on}}); if (!r.ok) toast(r.message); else if (on) toast("디스코드 프로필에 듣는 곡이 보여요. 설정에서 언제든 꺼요."); }
// ---- 잠금 화면: 칼리가 확인해야 열림. 어느 화면을 보일지만 여기서 정하고, 막는 것은 앱(server.py)과 칼리가 함
const LOCK = {checking: ["칼리에게 확인하는 중이에요", "잠깐이면 돼요."],
  setup: ["디스코드로 로그인해 주세요", "로그인만 하면 저절로 연결돼요. 칼리가 허가한 서버에 있는 사람만 쓸 수 있고, 처음 한 번만 하면 돼요."],
  login: ["디스코드로 로그인해 주세요", "칼리가 허가한 서버에 있는 사람만 쓸 수 있어요. 한 번 로그인하면 다음부터는 저절로 열려요."],
  denied: ["이 계정으로는 쓸 수 없어요", ""], offline: ["지금은 확인할 수 없어요", "칼리에 연결할 수 없어요. 연결되면 저절로 열려요."],
  update_required: ["새 버전이 필요해요", "칼리가 이 버전을 더는 받지 않아요. 새 버전으로 바꿔 주세요."], gate_outdated: ["칼리 쪽이 옛 버전이에요", "칼리 관리자에게 알려 주세요."]};
const locked = () => !!S.snap?.access && !S.snap.access.open;
function graceText(a) { if (a?.state !== "grace") return ""; const h = a.left_h | 0, d = Math.floor(h / 24);
  return `혼자 듣기만 돼요. ${d ? `${d}일${h % 24 ? ` ${h % 24}시간` : ""}` : h ? `${h}시간` : "1시간"} 안에 칼리와 연결되면 그대로 이어져요.`; }
function lockLook(a) {
  const [title, text] = LOCK[a.state] || LOCK.offline, st = a.state;
  return {title, text: a.message || text, login: st === "login" || st === "setup", update: st === "update_required", again: ["denied", "offline", "gate_outdated"].includes(st),
    out: st === "denied"};
}
function renderLock() {
  renderSlim(); renderBeside();
  const on = locked(), a = S.snap?.access, was = S.locked;                       // was: 처음에는 없음
  document.body.classList.toggle("locked", S.locked = on);
  if (!on) { if (was !== false) { $("login-err").textContent = ""; if (was === undefined || S.view === "lock") setView(S.view === "lock" ? "now" : S.view); } return; }
  if (S.lockState !== a.state) { S.lockState = a.state; $("login-err").textContent = ""; }
  const l = lockLook(a);
  $("lock-name").hidden = !["checking", "login", "setup"].includes(a.state); $("lock-title").textContent = l.title; $("lock-text").textContent = l.text;
  for (const [id, show] of [["lock-undo", !!S.snap.settings?.gate_before?.url && ["login", "denied", "offline"].includes(a.state)], ["lock-login", l.login], ["lock-pair", a.state === "login"], ["lock-update", l.update], ["lock-again", l.again], ["lock-out", l.out]]) $(id).hidden = !show;
  if (!was) { ACTIONS.close_modal(); EMO.close(); openMore(false); openOut(false); openShareBox(false); S.peek = null; if (S.view !== "settings") setView("lock"); }
}
// 처음 켤 때의 물음(agree.py)과, '모두 지우고 닫기'가 앱까지 어떻게 치우는지
const WIPE_APP = {folder: "앱이 닫히면 앱 폴더와 시작 메뉴의 이름까지 지워요.", trash: "앱은 휴지통으로 옮겨요.", "": "앱 파일은 받은 자리에 남으니 직접 지워 주세요."};
const mb = (n) => `${Math.round((n || 0) / 1e6)}MB`;
function firstPage(id) { for (const p of ["first-ask", "first-parts", "first-no"]) $(p).hidden = p !== id; }
function renderFirst() {
  const f = S.snap.first, box = $("first"), was = !box.hidden;
  document.querySelectorAll(".wipe-app").forEach((e) => (e.textContent = WIPE_APP[S.snap.app?.wipe] ?? WIPE_APP[""]));
  box.hidden = !f; $("shell").inert = !!f;
  if (!f) return;
  for (const k of ["app", "ffmpeg", "rest"]) $(`first-${k}`).textContent = mb(f[k]);
  $("first-note").textContent = `모두 ${mb(f.all)}예요. 디스코드를 켜면 {앱}도 작게 열려요(설정에서 끌 수 있어요). 지울 때는 설정의 "모두 지우고 닫기" 하나면 남김없이 지워져요.`;
  $("first-no-text").textContent = `창을 닫으면 켜면서 생긴 것을 모두 지${f.trash ? "우고, 앱은 휴지통으로 옮겨요." : "워요. 앱 파일은 직접 지워 주세요."}\n대신 위로곡 한 곡을 브라우저에 틀어 뒀어요.`;
  if (was) return;
  $("first-rings").replaceChildren(...Array.from({length: 20}, (_, i) => { const c = document.createElementNS("http://www.w3.org/2000/svg", "circle"); for (const [k, v] of [["cx", 256], ["cy", 256], ["r", 104 + i * 7.2]]) c.setAttribute(k, v); return c; }));
  firstPage("first-ask");
}
// 업데이트 버튼에 보일 것. on: 누를 수 있음, hot: 새 버전이 있음, why: 버튼 아래 한 줄, page: 직접 받기도 보여 줌
const UPD_ICON = {down: "M12 4v11M7 10.5l5 5 5-5M5 20h14", check: "m5 12.5 4.5 4.5L19 7.5", again: "M20 11a8 8 0 1 0-2.3 6.2M20 5v6h-6"};
// ask: 방금 "업데이트 확인"을 누름. checking(묻는 중, 적어도 0.6초), newest(없다는 답, 3초)
function updateLook(u, version, ask) {
  const v = u.latest ? ` ${u.latest}` : "", off = (text, icon = "again", x = {}) => ({text, icon, on: false, ...x}), on = (text, icon, x = {}) => ({text, icon, on: true, ...x});
  if (ask === "checking" && !u.available) return off("확인하는 중");
  switch (u.state) {
    case "checking": return off("업데이트 확인 중");
    case "newest": return ask === "newest" ? off("최신 버전이에요", "check", {ver: version}) : on("업데이트 확인", "again", {ver: version});
    case "unknown": return on("업데이트 다시 확인", "again", {why: u.reason});
    case "new": return on(u.auto ? `업데이트${v}` : `새 버전${v} 받으러 가기`, "down", {hot: true});
    case "getting": return off(`받는 중 ${u.percent | 0}%`, "down", {hot: true, percent: u.percent | 0, why: "받는 동안 음악은 계속 나와요. 다 받으면 앱이 꺼졌다 켜져요."});
    case "testing": return off("새 버전 확인하는 중", "again", {hot: true, percent: 100, why: "곧 앱이 꺼졌다 켜져요."});
    case "ready": return on("지금 다시 켜기", "again", {hot: true, why: u.later ? "새 업데이트가 준비됐어요. 앱을 껐다 켜면 적용돼요." : ""});
    case "swapping": return off("바꾸고 다시 켜는 중", "again", {hot: true, percent: 100});
    case "failed": return on(u.available ? "업데이트 다시 하기" : "업데이트 다시 확인", "again", {why: u.reason, page: true});
    default: return off(`버전 ${version}`, "check");
  }
}
function renderUpdate() {
  const u = S.snap.update, l = updateLook(u, S.snap.app.version, S.updAsk), b = $("upd-btn");
  if (l.hot && S.updHot === false) { S.updHold = true; setTimeout(() => { S.updHold = false; renderUpdate(); }, 800); }      // 확인을 두 번 누른 사람이 모르고 업데이트를 시작하지 않게, 바뀐 버튼은 잠깐 안 눌림
  S.updHot = !!l.hot; if (!l.hot) S.updHold = false; b.disabled = !l.on || !!S.updHold; b.classList.toggle("hot", !!l.hot); b.classList.toggle("bar", l.percent != null); b.style.setProperty("--p", `${l.percent ?? 0}%`);
  $("upd-ver").textContent = l.ver || ""; $("upd-ver").hidden = !l.ver; $("upd-text").textContent = l.text; $("upd-icon").setAttribute("d", UPD_ICON[l.icon]);
  $("upd").title = [l.text, l.ver && `지금 버전 ${l.ver}`, l.why].filter(Boolean).join(". "); b.setAttribute("aria-label", l.ver ? `${l.text}. 지금 버전 ${l.ver}` : l.text);
  $("upd-why").textContent = l.why || ""; $("upd-why").hidden = !l.why; $("upd-page").hidden = !l.page || !u.download;
  $("tk-get").textContent = $("required-go").textContent = u.state === "ready" ? "지금 다시 켜기" : u.auto ? "업데이트" : "받으러 가기"; $("tk-get").disabled = $("required-go").disabled = u.available && !l.on;
  const line = tickerLine(S.snap, S.updateDismissed);
  $("ticker").hidden = !line; $("ticker").classList.toggle("new", !!line?.update); $("tk-get").hidden = !line?.update;
  if (line) setTicker(line.items, line.from);
  if (u.required && !locked() && !S.requiredShown) { S.requiredShown = true; show("required-modal"); }
}
async function askUpdate() {
  if (S.updAsk === "checking") return; clearTimeout(S.updT); S.updAsk = "checking"; renderUpdate();
  const [r] = await Promise.all([call("update_now"), new Promise((ok) => setTimeout(ok, 600))]), u = S.snap.update, small = $("shell").classList.contains("side-rail"); S.updAsk = "";
  if (r.message) toast(r.message);
  else if (u.available) toast("새 버전이 있어요. 업데이트를 누르면 바꿔요.");
  else if (r.said === "newest") { S.updAsk = "newest"; S.updT = setTimeout(() => { S.updAsk = ""; renderUpdate(); }, 3000); if (small) toast("최신 버전이에요."); }
  else if (small && u.reason) toast(u.reason);
  renderUpdate();
}
function renderGuilds() {
  const s = S.snap, sel = $("share-guild"); sel.replaceChildren();
  const hasList = s.features.includes("guilds") && s.guilds.length;
  sel.hidden = !hasList; $("share-guild-id").hidden = !!hasList;
  for (const g of s.guilds) sel.append(el("option", {value: g.id, text: g.name}));
  if (s.settings.guild_id) { sel.value = s.settings.guild_id; $("share-guild-id").value = s.settings.guild_id; }
}
function renderTextInto(box, m) {
  // 링크와 서버 이모지만 바꾸고 나머지는 글자 그대로
  const re = /(https:\/\/[^\s<>"']{4,500})|<(a?):(\w{2,32}):(\d{5,25})>/g; let last = 0, x;
  const text = m.songs ? m.say || "" : m.text || "";                              // 카드로 보인 링크는 글에서 뺌(rooms.py _say)
  while ((x = re.exec(text))) {
    if (x.index > last) box.append(text.slice(last, x.index));
    if (x[1]) { const url = x[1]; box.append(el("a", {href: "#", text: url, onclick: (e) => { e.preventDefault(); call("open_url", {url}); }})); }
    else { const name = (m.emoji_imgs || {})[x[4]]; const src = imgSrc(name);
      if (src) { const i = el("img", {class: "emoji", src, alt: `:${x[3]}:`, title: `:${x[3]}:`}); i.onerror = () => i.replaceWith(`:${x[3]}:`); box.append(i); }
      else box.append(`:${x[3]}:`); }
    last = re.lastIndex;
  }
  if (last < text.length) box.append(text.slice(last));
  for (const i of box.querySelectorAll("img.emoji")) EMO.mark(i, i.src); const n = m.deleted ? 0 : EMO.only(text); if (n && n < 13) box.classList.add("only", n === 1 ? "n1" : n < 4 ? "n3" : "n12");      // 이모지만 보낸 글은 크게
}
// 입력 칸에는 :이름:으로 짧게 보이고, 보낼 때만 디스코드 주소로 바꿈. 같은 이름이 또 있으면 :이름~2:
function emojiCodes(emojis) {
  const seen = {}, map = new Map();
  for (const e of emojis || []) { const n = seen[e.name] = (seen[e.name] || 0) + 1; map.set(n > 1 ? `${e.name}~${n}` : e.name, e); }
  return map;
}
function expandEmojis(text, emojis) {                                             // 입력 칸의 그림 자리(emoji.js)를 먼저 풀고, 다 못 바꾼 :이름:도
  const map = emojiCodes(emojis);
  return EMO.wire(text).replace(/<a?:\w{2,32}:\d{5,25}>|:(\w{2,32}(?:~\d+)?):/g, (all, code) => { const e = code && map.get(code); return e ? `<${e.animated ? "a" : ""}:${e.name}:${e.id}>` : all; });
}
// 채팅 글 칸: 맨 아래에 있으면 새 글을 따라가고, 위로 올려 읽는 중이면 그 자리에 둠. 많이 올렸거나 새 글이 왔으면 '최근 대화로'가 보임
// 같은 사람이 5분 안에 이어서 쓴 글은 한 덩어리: 얼굴, 이름, 때는 첫 글에만. 답장은 인용한 줄이 있어서 새로 시작
const RUN_S = 300;
function chatRun(was, m) { return !!was && !m.reply && !!m.user_id && was.user_id === m.user_id && !!was.mine === !!m.mine && (m.at || 0) - (was.at || 0) < RUN_S; }
const NEAR_PX = 40, FAR_PX = 160, CALM_MS = 250;
function chatLog(log, btn, input) {
  const gap = () => log.scrollHeight - log.scrollTop - log.clientHeight;
  const f = {follow: true, fresh: 0, last: 0, heard: 0, born: null,                 // last: 맨 아래로 내렸을 때의 자리, born: 막 와서 올라올 글
    paint() { const show = !f.follow && (f.fresh > 0 || gap() > (btn.hidden ? FAR_PX : FAR_PX - 40)); btn.textContent = `↓ 최근 대화로${f.fresh ? ` · 새 글 ${f.fresh > 99 ? "99+" : f.fresh}개` : ""}`; btn.hidden = !show; },
    end() { f.follow = true; f.fresh = 0; log.scrollTop = log.scrollHeight; f.last = log.scrollTop; f.paint(); },
    row(id) { return [...log.children].find((n) => n.dataset?.mid === String(id)); },
    see(n, middle) {                                                                            // 그 글이 보이게. 이미 다 보이면 그대로
      const top = n.offsetTop - log.offsetTop, room = log.clientHeight - n.offsetHeight;
      if (middle) log.scrollTop = top - Math.max(8, room / 2); else if (top < log.scrollTop) log.scrollTop = top - 8; else if (top - room > log.scrollTop) log.scrollTop = Math.min(top - 8, top - room + 8);
      f.follow = gap() < NEAR_PX; f.paint(); },
    go(id, byKey) { const n = f.row(id); if (!n) return false; f.see(n, true); n.classList.add("flash"); setTimeout(() => n.classList.remove("flash"), 1700); if (byKey) n.focus({preventScroll: true}); return true; },
    // 방금 온 글 하나만 아래에서 올라옴(app.css의 .came). 안 보이는 칸이나 위로 올려 읽는 중이면 안 움직이고, 잇달아 쏟아지면 올라오던 것도 바로 제자리에
    came(m) {                                                                                   // 그리기 전에 부름. 내가 여기서 보낸 글은 보내는 쪽이 end()로 맨 아래로
      if (!f.follow && !m.mine) f.fresh++;
      const now = Date.now(), rush = Math.abs(now - f.heard) < CALM_MS; f.heard = now; f.born = !rush && f.follow && log.clientHeight && !document.hidden ? m.id : null;
      if (rush) for (const n of log.querySelectorAll(".came")) n.classList.remove("came"); },
    // 바뀐 글만 새로 만듦(누르던 버튼과 고른 자리가 안 사라지게). 읽던 글은 같은 높이에 있게(오래된 글이 위에서 빠져도)
    draw(items, look, make, empty) {
      if (f.follow && log.clientHeight && log.scrollTop < f.last && gap() >= NEAR_PX) f.follow = false;      // 방금 올렸는데 스크롤 소식보다 새 글이 먼저 온 때
      const born = f.born; f.born = null;
      const old = f.nodes, now = document.activeElement, held = now && now !== log && log.contains(now) ? {id: now.closest(".msg")?.dataset.mid, k: now.dataset.k} : null, ids = new Set(items.map((m) => String(m.id)));
      const at = f.follow ? null : [...log.children].find((n) => ids.has(n.dataset?.mid) && n.offsetTop + n.offsetHeight > log.offsetTop + log.scrollTop), id = at?.dataset.mid, off = at ? at.offsetTop - log.scrollTop : 0;
      f.nodes = new Map(items.map((m) => { const key = JSON.stringify(m) + look(m), was = old.get(m.id); return [m.id, was?.key === key ? was : {key, node: make(m)}]; }));
      if (!items.length && empty) f.nodes.set("", old.get("")?.key === empty ? old.get("") : {key: empty, node: el("p", {class: "muted small", text: empty})});
      const keep = new Set([...f.nodes.values()].map((x) => x.node)); for (const n of [...log.children]) if (!keep.has(n)) n.remove();
      let next = log.firstChild; for (const n of keep) { if (n === next) next = next.nextSibling; else log.insertBefore(n, next); }
      items.forEach((m, n) => f.nodes.get(m.id).node.classList.toggle("run", chatRun(items[n - 1], m)));
      if (held && !log.contains(document.activeElement)) { const n = held.id && f.row(held.id); ((n && [...n.querySelectorAll("button")].find((b) => b.dataset.k === held.k && !b.disabled)) || n || log).focus({preventScroll: true}); }
      if (f.follow) { f.end(); if (born !== null) { if (f.row(born)) EMO.born(f.row(born)); const n = f.row(born), mine = items.find((m) => m.id === born)?.mine; if (n && !MO.play("say", () => MO.say(log, n, mine))) n.classList.add("came"); } return; }       // 자리를 잡은 다음에 움직여야 스크롤 높이가 안 흔들림
      const again = id && f.row(id); if (again) log.scrollTop = again.offsetTop - off; f.paint(); }, nodes: new Map()};
  log.addEventListener("scroll", () => { if (!log.clientHeight) return; f.follow = gap() < NEAR_PX; if (f.follow) f.fresh = 0; f.paint(); });
  if (window.ResizeObserver) new ResizeObserver(() => { if (!log.clientHeight) f.last = 0; else if (f.follow) f.end(); }).observe(log);     // 창을 줄이거나 접었다 펴도 맨 아래 그대로
  for (const k of ["animationend", "animationcancel"]) log.addEventListener(k, (e) => { if (e.animationName === "msg-came") e.target.classList.remove("came"); });     // 칸을 접었다 펴도 다시 안 움직이게
  btn.addEventListener("click", () => { const had = document.activeElement === btn; f.end(); if (had) input.focus(); });
  log.addEventListener("keydown", (e) => {                                                     // 마우스 없이: 위아래로 글을, 좌우로 그 글의 버튼을 고름
    const rows = [...log.querySelectorAll(".msg")], row = e.target.closest?.(".msg"), step = {ArrowUp: -1, ArrowDown: 1}[e.key], side = {ArrowLeft: -1, ArrowRight: 1}[e.key];
    if (step && rows.length) { e.preventDefault(); const n = row ? rows[Math.max(0, Math.min(rows.length - 1, rows.indexOf(row) + step))] : rows[rows.length - 1]; n.focus({preventScroll: true}); f.see(n); }
    else if (side && row) { const b = [...row.querySelectorAll("button")].filter((x) => !x.disabled), i = b.indexOf(e.target); if (b.length) { e.preventDefault(); b[i < 0 ? (side > 0 ? 0 : b.length - 1) : (i + side + b.length) % b.length].focus({preventScroll: true}); } }
  });
  return f;
}
const EMO_OLD = EMO.field($("chat-input"), () => null), oldChat = chatLog($("chat-log"), $("chat-end"), $("chat-input"));
const CHAT_TIP = "저장되지 않는 채팅이에요";
// 채팅 위의 한 줄. 늘 같은 안내(tip)에는 x가 붙고, 끄면(설정 chat_tip) 다시 안 나옴. 막힘이나 문제를 알리는 글(say)은 못 끔
function chatLine(box, say, tip) {
  if (S.snap.settings?.chat_tip === false) tip = "";
  const key = say || (tip ? `x ${tip}` : ""); if (box.dataset.line === key) return; box.dataset.line = key;      // 같은 글이면 그대로 두어 x의 초점이 안 사라짐
  if (say || !tip) box.textContent = say || ""; else box.replaceChildren(el("span", {text: tip}), el("button", {type: "button", class: "tip-x", "data-act": "hide_chat_tip", "aria-label": "이 안내 끄기", title: "이 안내 끄기"}, crossIcon()));
}
function renderChat() {
  const c = S.snap.chat, log = $("chat-log");
  const muted = c.muted_until && c.muted_until * 1000 > Date.now();
  chatLine($("chat-head"), !S.snap.me?.name ? "로그인하면 같이 듣는 사람과 채팅할 수 있어요."
    : c.joined ? (muted ? `채팅이 ${new Date(c.muted_until * 1000).toLocaleString()}까지 막혀 있어요. 듣기는 그대로 돼요.` : "")
    : (c.notice || "다 같이 듣기를 시작하면 그 서버 사람들과 채팅할 수 있어요."), CHAT_TIP);
  oldChat.draw(c.messages, () => S.imgGen || 0, (m) => msgNode(m, () => call("report", {msg_id: m.id})));
  $("chat-input").disabled = !c.joined || muted;
  EMO_OLD.able(c.joined && !muted);
}
// 메시지 하나. r은 서버별 방(이모지, 답장, 지우기가 되는 곳)이고, 칼리 쪽이 옛 버전인 채팅이면 없음
const ACT_ICON = {emo: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M8.5 14.5c1.8 2 5.2 2 7 0M9 9.5v.01M15 9.5v.01", reply: "M10 8 5 13l5 5M5 13h9a5 5 0 0 0 5-5V6", edit: "M4 20h4L19 9l-4-4L4 16zM13 7l4 4", drop: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"};
const GONE = {deleted: "지운 메시지예요", old: "오래된 메시지예요", hidden: "신고해서 가린 메시지예요"};
const canEdit = (m, r) => m.mine && !m.wish && !!S.snap.rooms?.edits && canMark(m, r) && !chatMuted();
const canMark = (m, r) => !!r && !!S.snap.rooms?.marks && !m.old && !m.deleted, chatMuted = () => (S.snap.rooms?.muted_until || 0) * 1000 > Date.now();
const plain = (t) => (t || "").replace(/<a?:(\w{2,32}):\d{5,25}>/g, ":$1:").replace(/\s+/g, " ").trim();
function actBtn(k, name, go) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", ACT_ICON[k]); s.append(p);
  return el("button", {type: "button", tabindex: "-1", "data-k": k, title: name, "aria-label": name, onclick: go}, s);
}
async function markMsg(room, id, emoji, on) { const r = await call("room_react", {room, msg_id: id, emoji, on}); if (!r.ok && r.message) toast(r.message); }
function dropMsg(room, m) {
  const t = plain(m.text);
  ask({title: "이 글을 지울까요?", text: "모두의 화면에서 사라져요.", quote: t.length > 80 ? t.slice(0, 80) + "…" : t, yes: "지우기",
    there: () => roomOf(room)?.messages.some((x) => x.id === m.id && !x.deleted), back: () => S.roomEls.get(room)?.at.row(m.id),
    go: async () => { const r = await call("room_delete", {room, msg_id: m.id}); if (!r.ok && r.message) toast(r.message); }});
}
function quoteLine(m, r) {
  const q = m.reply; if (q.gone) return el("div", {class: "quote"}, el("span", {class: "wiped", text: GONE[q.gone] || GONE.old}));
  return el("button", {type: "button", tabindex: "-1", class: "quote", "data-k": "quote", title: "그 글로 가기", onclick: (e) => { if (!S.roomEls.get(r.id)?.at.go(q.id, !e.detail)) toast("그 글은 이제 이 화면에 없어요."); }},
    el("b", {text: q.name || "멤버"}), el("span", {text: q.text || "예전 메시지"}));
}
function markChip(m, r, x) {
  const src = x.img && imgSrc(x.img), face = src ? el("img", {src, alt: x.name}) : el("i", {text: x.name || x.e}); if (src) EMO.mark(face, x.img); if (src) face.onerror = () => face.replaceWith(el("i", {text: x.name}));
  return el("button", {type: "button", tabindex: "-1", class: "mark" + (x.me ? " me" : ""), "data-k": `m${x.e}`, "aria-pressed": String(!!x.me), "aria-label": `${x.name || x.e} ${x.n}명${x.me ? ", 나도 남김" : ""}`, title: x.me ? "다시 누르면 빠져요" : "나도 남기기",
    disabled: canMark(m, r) && !chatMuted() ? null : "", onclick: () => markMsg(r.id, m.id, x.e, !x.me)}, face, String(x.n));
}
function closePop(back) { if (S.pop) EMO.close(back); }
// 이모지 남기기: 채팅의 창과 같은 것(emoji.js)이 그 글의 위나 아래에. 기본 이모지는 칼리가 받는 여섯만
function openPop(m, r, e) {
  if (S.pop?.id === m.id) return closePop(true);
  const b = e.currentTarget, row = b.closest(".msg").getBoundingClientRect(), x = b.closest(".acts").getBoundingClientRect().right, byKey = !e.detail, mine = new Set((m.marks || []).filter((k) => k.me).map((k) => EMO.idOf(k.e))); closePop();
  EMO.open({id: m.id, row, x, room: r.id, mine, react: (k) => { const code = EMO.keyOf(k); markMsg(r.id, m.id, code, !mine.has(EMO.idOf(code))); },
    inside: (n) => n.closest?.("[data-k=emo]")?.closest(".msg")?.dataset.mid === String(m.id), shut: () => { S.pop = null; renderRooms(); }, back: () => { if (byKey) S.roomEls.get(r.id)?.at.row(m.id)?.focus({preventScroll: true}); }});
  S.pop = {id: m.id, room: r.id}; renderRooms();
}
// 이모지를 고르는 사이 그 글이 지워지거나, 방을 접었거나, 채팅이 막히면 닫음
function checkPop() { const w = EMO.W; if (w && w.room !== null && (roomNow() !== w.room || !asideVisible())) return EMO.close(); const p = S.pop; if (!p) return; const r = roomOf(p.room), m = r?.messages.find((x) => x.id === p.id); if (!m || !canMark(m, r) || chatMuted() || roomNow() !== p.room || !asideVisible()) closePop(); }
function msgNode(m, report, r) {
    if (m.line) return el("p", {class: "msg-line", "data-mid": String(m.id), text: m.text});
    const body = el("div", {class: "msg-body"});
    const meta = el("div", {class: "msg-meta"}, el("b", {text: m.name || "?"}), el("span", {text: new Date((m.at || 0) * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"})}));
    const acts = el("div", {class: "acts"}), txt = el("div", {class: "msg-text", title: new Date((m.at || 0) * 1000).toLocaleString([], {dateStyle: "medium", timeStyle: "short"})});
    if (canMark(m, r) && !chatMuted()) acts.append(actBtn("emo", "이모지 남기기", (e) => openPop(m, r, e)), actBtn("reply", "답장", () => startReply(r.id, m.id)));
    if (canEdit(m, r)) acts.append(actBtn("edit", "고치기", () => startEdit(r.id, m.id)));
    if (canMark(m, r) && m.mine) acts.append(actBtn("drop", "지우기", () => dropMsg(r.id, m)));
    if (!m.mine) acts.append(el("button", {type: "button", tabindex: "-1", "data-k": "report", text: "신고", onclick: () => ask({title: "이 메시지를 관리자에게 신고할까요?", text: "내 화면에서는 바로 가려져요.", yes: "신고",
      there: () => (r ? roomOf(r.id)?.messages : S.snap.chat?.messages)?.some((x) => x.id === m.id), back: () => (r ? S.roomEls.get(r.id)?.at : oldChat)?.row(m.id), go: report})}));      // 그사이 지운 글도 신고는 됨
    if (m.deleted) { txt.className = "msg-text wiped"; txt.textContent = GONE.deleted; } else renderTextInto(txt, m);
    const re = !!(m.reply && r && !m.deleted); if (re) body.append(quoteLine(m, r));
    body.append(meta, ...(m.songs && !m.say ? [] : [txt])); if (m.songs) body.append(...m.songs.map((x) => songCard(x, m, r)));
    if (m.edits && !m.deleted) { const n = el("small", {class: "edited", text: "수정됨", title: m.lost ? "연결이 끊긴 사이에 고쳐서, 고친 내용은 받지 못했어요" : null}); (m.songs && !m.say) || txt.classList.contains("only") ? body.append(n) : txt.append(" ", n); }
    if (m.preview) body.append(el("div", {class: "preview", onclick: () => call("open_url", {url: m.preview.url})},
      el("b", {text: m.preview.title}), el("span", {class: "muted", text: [m.preview.site, m.preview.description].filter(Boolean).join(" · ")})));
    if (m.marks?.length) body.append(el("div", {class: "marks"}, ...m.marks.map((x) => markChip(m, r, x))));
    return el("div", {class: "msg" + (re ? " re" : "") + (S.pop && S.pop.id === m.id && r ? " on" : ""), tabindex: "-1", "data-mid": String(m.id)}, avatar(m), body, acts.childNodes?.length ? acts : null);
}

// ---- 채팅 속 곡 카드(rooms.py가 songs를 붙임)와 신청곡
const wishes = () => (S.snap?.party?.role === "host" && S.snap.party.wishes) || [], canWish = () => guest() && !!S.snap.party.wish;
const WISH_SAY = {yes: "곧 나와요", now: "지금 나와요", done: "나왔어요"};
async function askWish(song) { if (mashed(`wish|${song.url}`, 1200)) return false; const r = await call("wish", {song}); toast(r.message, "", null, r.ok ? "wish" : ""); return r.ok; }
// 받거나 거절하면 그 줄이 없어지고 다음 신청이 그 자리로 올라옴: 이어진 누름이 그것까지 받아 버리지 않게
async function answerWish(ids, ok) { if (mashed("answer")) return; const r = await call("wish_answer", {ids, ok}); if (r.message) toast(r.message, "", null, r.ok ? "wish" : ""); }
const cardSong = (x) => ({title: x.title, artist: x.artist, url: x.url, duration_ms: x.duration_ms || 0, thumb: x.thumb});
function songCard(x, m, r) {
  const w = m.wish, song = cardSong(x), host = S.snap.party?.role === "host" && r?.id === "party", site = /soundcloud/.test(x.url) ? "사운드클라우드" : "유튜브", sub = x.wait && !x.title ? site : [x.artist, x.duration_ms ? fmt(x.duration_ms) : ""].filter(Boolean).join(" · ") || site;
  const say = !w ? "" : w.state === "wait" ? (m.mine ? "대답을 기다리는 중" : "") : w.state === "no" ? (m.mine || host ? "이번에는 못 틀어요" : "") : WISH_SAY[w.state] || "";
  const sw = el("span", {class: "sw", style: `background:${swatch(song)}`}); if (!x.plain && (!x.wait || w)) wantCover(sw, {...song, title: "", artist: ""});
  const act = w ? null : canWish() ? ["wish", "신청하기", () => askWish(song)] : ["play", "바로 듣기", () => playSongs([song], "play")];
  const main = el("button", {type: "button", tabindex: "-1", class: "sc-main", "data-k": `c${x.url}`, title: "이 곡에 할 일", "aria-haspopup": "menu", disabled: x.wait && !w ? "" : null, onclick: (e) => MENU.card(card, e)},
    el("span", {class: "sc-art", "aria-hidden": "true"}, el("i"), sw), el("span", {class: "sc-text"}, w ? el("small", {class: "sc-tag", text: say ? `신청곡 · ${say}` : "신청곡"}) : null, el("b", {text: x.title || "곡을 찾는 중…"}), el("small", {text: sub})));
  const card = el("div", {class: "song-card" + (w ? ` wish ${w.state}` : "") + (x.wait && !w ? " load" : "")}, main, act && !x.wait ? el("button", {type: "button", tabindex: "-1", class: `sc-go ${act[0]}`, "data-k": `g${x.url}`, title: act[1], "aria-label": `${x.title}, ${act[1]}`, onclick: act[2]}, lineIcon(ROW_ICON[act[0]])) : null,
    w?.state === "wait" && host ? el("div", {class: "sc-acts"}, el("button", {type: "button", tabindex: "-1", class: "btn small", "data-k": "yes", text: "다음에 틀기", onclick: () => answerWish([m.id], true)}), el("button", {type: "button", tabindex: "-1", class: "btn ghost small", "data-k": "no", text: "거절", onclick: () => answerWish([m.id], false)})) : null);
  card.song = song; return card;
}
// 만든 사람에게: 신청이 왔을 때의 알림. 그 방이나 대기열을 보고 있으면 거기 이미 보임
const wishSeen = () => S.view === "queue" || chatSeen() && roomNow() === "party";
function wishNote() { const n = NOTES.get("wish"); if (n?.label && wishSeen()) endNote(n); }                // 알림을 안 누르고 그리로 갔으면 거둠
function wishCame(d) {
  if (wishSeen()) return;
  if (d.n > 1) toast(`신청곡이 ${d.n}곡 와 있어요.`, "보기", () => setView("queue"), "wish"); else toast(`${d.name}님의 신청곡: ${d.title}`, "다음에 틀기", () => answerWish([d.id], true), "wish");
}
// 대기열 맨 위의 신청곡. 받으면 아래 '다음 곡'의 맨 앞으로 감
function renderWishes() {
  const list = wishes(), box = $("queue-wish"), key = JSON.stringify([list, S.imgGen]); renderNavNotes(); if (S.wishKey === key) return; S.wishKey = key; box.hidden = !list.length;
  box.replaceChildren(...(!list.length ? [] : [el("li", {class: "list-head muted small"}, el("span", {text: `신청곡 ${list.length}`}), list.length > 1 ? el("span", {class: "wl-all"}, el("button", {class: "btn ghost small", type: "button", text: "모두 거절", onclick: () => answerWish([], false)}), el("button", {class: "btn ghost small", type: "button", text: "모두 넣기", onclick: () => answerWish([], true)})) : null)]), ...list.map((x) => {
    const li = trackRow(x.song.plain ? {title: x.song.title, duration_ms: x.song.duration_ms, artist: x.song.artist} : {...x.song, kind: "web", page_url: x.song.url}, 0, false, null, el("span", {class: "row-acts"}, el("button", {class: "btn small", type: "button", text: "다음에 틀기", onclick: () => answerWish([x.id], true)}), el("button", {class: "icon-btn small x-ic", type: "button", "aria-label": `${x.song.title} 거절`, title: "거절", onclick: () => answerWish([x.id], false)}, crossIcon())));
    li.querySelector(".tl-sub").textContent = [`${x.name}님 신청`, x.song.artist].filter(Boolean).join(" · "); li.wish = x.song; return li; }));
}

// ---------------- 서버별 채팅방(오른쪽 창)과 고른 사람하고만 같이 듣기
const roomList = () => roomSort(S.snap?.rooms?.rooms || [], S.snap?.settings?.room_order);
// 끌어서 정한 차례(설정 room_order, 서버 번호를 쉼표로). 거기 없는 서버(새로 허가된 서버)는 맨 뒤, 고른 사람끼리의 방은 늘 맨 앞
function roomSort(rooms, saved) {
  if (!saved) return rooms; const at = new Map(saved.split(",").map((id, n) => [id, n])), rank = (r) => r.id === "party" ? -1 : at.get(r.id) ?? 1e9;
  return [...rooms].sort((a, b) => rank(a) - rank(b));
}
// 보이는 서버를 ids 차례로 적음. 지금 안 보이는 서버는 적힌 자리에 그대로 둬서, 돌아오면 있던 자리로
function roomKeep(ids, saved) {
  const was = [...new Set((saved || "").split(",").filter(Boolean))], here = new Set(ids); let n = 0;
  return [...was, ...ids.filter((id) => !was.includes(id))].map((id) => here.has(id) ? ids[n++] : id).slice(0, 200).join(",");
}
const roomOf = (id) => roomList().find((r) => r.id === id);
S.unread = {}; S.picks = new Set(); S.pickNames = new Map(); S.roomEls = new Map(); S.roomAsked = new Set();
// 보고 있는 서버 하나. 고른 적이 없거나 없어진 서버면 첫 서버. 같이 듣기를 시작하면 그 방이 먼저 보이고, 다른 서버를 누르면 그쪽
function roomPick(saved, rooms, partyShut) {
  const ids = rooms.map((r) => r.id); if (ids.includes("party") && !partyShut) return "party";
  const own = ids.filter((i) => i !== "party"); return (saved || "").split(",").find((i) => own.includes(i)) ?? own[0] ?? ids[0] ?? null;      // 0.1.8은 펼친 서버를 쉼표로 여럿 적었음
}
const roomNow = () => roomPick(S.openNow ?? S.snap?.settings?.rooms_open, roomList(), S.partyShut);
// 채팅 탭이 정말로 보이는지. 서버나 친구 탭을 보는 동안 온 글은 새 글로 세고, 알림 소리도 남
const chatSeen = () => asideVisible() && S.tab === "chat" && !S.sheet;
function setRoom(id) {
  const was = roomNow(); if (chatSeen()) delete S.unread[id]; S.partyShut = id !== "party" && !!roomOf("party");
  if (id !== "party" && id !== (S.openNow ?? S.snap.settings?.rooms_open)) { S.openNow = id; look({rooms_open: id}); }
  renderRooms(); if (was !== id && chatSeen()) MO.play("room", () => MO.room(was, id));
}
function takeRoomMsg(m) {
  const r = roomOf(m.room); if (!r) return;
  r.messages.push(m); if (r.messages.length > 200) r.messages.shift();
  if (m.line) return renderRooms();                                             // 누가 들어오고 나간 줄은 새 글로 안 셈
  S.roomEls.get(m.room)?.at.came(m); if (m.room === "party") SING.say(m);
  if (!m.mine && !(chatSeen() && roomNow() === m.room)) S.unread[m.room] = (S.unread[m.room] || 0) + 1;
  if (!asideVisible() && !m.mine) $("rail-chat-dot").hidden = false;
  renderSlim(); renderRooms();
}
// 사람 한 줄: 얼굴과 이름은 왼쪽에, 무엇을 하는지는 이름 아래에, 버튼이나 고르는 동그라미는 오른쪽 끝에
const whoText = (p, say, song) => el("span", {class: "who"}, el("b", {text: p.name || "?"}), say ? el("small", {class: song ? "hears" : "", text: say}) : null);
function askButton(p, mine) {
  const go = async (a) => { a.disabled = true; const r = await call(mine ? "party_unask" : "party_ask", {user_id: p.user_id}); a.disabled = false; if (r.message) toast(r.message); };
  return el("button", {type: "button", class: "ask", text: mine ? "취소" : "입장 요청", "aria-label": `${p.name || "?"}님에게 ${mine ? "넣은 입장 요청 취소" : "입장 요청"}`, onclick: (e) => go(e.currentTarget)});
}
// 같이 듣는 방의 사람. 만든 사람이 맨 앞
function insiders(p) { return p?.role && p.host?.name ? [{...p.host, lead: true}, ...(p.members || []).filter((m) => m.user_id !== p.host.user_id)] : []; }
const outside = (m) => m.state === "invited" || m.state === "away";
// 사람 목록 넷: 친구 탭(앱을 켠 친구 모두), 서버 이름을 누르면 그 서버의 사람, '함께 듣는 중'을 누르면 듣는 사람, 초대를 누르면 부를 수 있는 사람.
// 친구 탭 말고는 채팅 자리에 잠깐 펼쳐지는 장(S.sheet = [종류, 방 번호, 연 단추]). < 나 탭, Esc로 돌아감
const MANY_FRIENDS = 12, MANY_SERVERS = 8, finds = (q, name) => !q || String(name || "").toLowerCase().includes(q), STAR = "M12 4.200l2.400 4.900 5.400.8-3.900 3.800.9 5.400-4.800-2.500-4.800 2.500.9-5.400-3.900-3.800 5.400-.8z";
const starred = () => new Set((S.snap?.settings?.friends_star || "").split(",").filter(Boolean));
function setStar(u) { const all = starred(); all.delete(u) || all.add(u); look({friends_star: [...all].slice(-300).join(",")}); renderRooms(); }
// 모든 서버의 사람을 한 번씩만. 입장을 요청한 사람, 같이 듣는 중, 곡을 듣는 중, 앱만 켬, 통화방의 차례
function everyone(rooms) {
  const asks = new Set((S.snap.party?.asks || []).map((p) => String(p.user_id))), all = new Map(), rank = (p) => asks.has(String(p.user_id)) ? 0 : p.party ? 1 : p.song ? 2 : p.app ? 3 : 4;
  for (const r of rooms) if (r.id !== "party") for (const p of r.people || []) { const o = all.get(p.user_id); if (!o) all.set(p.user_id, {...p, at: [r.name], in: [r.id]}); else { o.at.push(r.name); o.in.push(r.id); o.app ||= p.app; o.song ||= p.song; o.party ||= p.party; o.join ||= p.join; } }
  return [...all.values()].sort((x, y) => rank(x) - rank(y));
}
function openSheet(kind, id, from) { dropSheet(); S.sheet = [kind, id, from || null]; openBell(null); EMO.close(); $("sh-q").value = ""; S.folkKey = {}; if (kind === "invite") S.picks.clear(); renderRooms(); if (!S.sheet) return; $("sh-list").scrollTop = 0; $("sheet-back").focus({preventScroll: true}); MO.play("tab", () => MO.page($("sheet"), 1)); }
function dropSheet() { const s = S.sheet; S.sheet = null; if (s?.[0] === "invite") S.picks.clear(); if (chatSeen()) delete S.unread[roomNow()]; return s; }      // 고르던 것은 그 목록과 같이 사라짐
function closeSheet() { const s = dropSheet(); if (!s) return; renderRooms(); MO.play("tab", () => MO.page($(pageNow()), -1)); if (s[2]?.isConnected) s[2].focus({preventScroll: true}); }
const pageNow = () => S.sheet ? "sheet" : S.tab === "servers" ? "tab-servers" : S.snap?.rooms?.on || roomList().length ? {chat: "rooms", people: "tab-friends"}[S.tab] : `tab-${S.tab}`;
// 한 사람. pick: 고르는 목록이면 오른쪽 끝에 동그라미, 아니면 할 수 있는 일과 별
function folkLine(p, x) {
  const id = String(p.user_id), mine = x.asked.includes(p.user_id), song = p.song && !p.party, say = p.say || (mine ? "대답을 기다리는 중" : p.party ? "같이 듣는 중" : song ? `♪ ${heard(p.song)}` : p.app ? "접속 중" : "통화방"), tip = [song && !p.song.own ? heard(p.song) : p.name, (p.at || []).join(", ")].filter(Boolean).join("\n"), face = [avatar(p), whoText(p, say, song && !mine)];
  if (x.pick) { const on = S.picks.has(p.user_id); return el("button", {type: "button", class: "person" + (on ? " on" : ""), role: "checkbox", "aria-checked": String(on), "data-u": id, title: tip, onclick: () => pickOne(p, !S.picks.has(p.user_id))}, ...face, el("i", {class: "tick", "aria-hidden": "true"})); }
  const star = x.stars.has(id), ask = p.app && (mine || x.ask && (p.party || p.join));
  return el("div", {class: "person" + (p.party ? " hosting" : "") + (mine ? " waiting" : "") + (p.off || !p.say && !p.app ? " away" : ""), "data-u": id, title: tip}, ...face, ask ? askButton(p, mine) : null,
    x.star && p.app ? el("button", {type: "button", class: "star", "aria-pressed": String(star), title: star ? "별표 빼기" : "별표를 누르면 맨 위에 나와요", "aria-label": `${p.name || "?"}, ${star ? "별표 빼기" : "별표 붙이기"}`, onclick: () => setStar(id)}, lineIcon(STAR)) : null);
}
// 목록 하나를 그림. 바뀐 것이 없으면 그대로(누르는 사이에 줄이 안 바뀌게), 굴린 자리와 초점은 지킴
function drawFolks(name, parts, x, none) {
  const box = $(`${name}-list`), find = $(`${name}-find`), total = parts.reduce((n, p) => n + p[1].length, 0); find.hidden = total <= MANY_FRIENDS; const q = find.hidden ? "" : $(`${name}-q`).value.trim().toLowerCase(), key = JSON.stringify([parts, {...x, stars: [...x.stars]}, [...S.picks], q, none, S.imgGen]);
  if ((S.folkKey ||= {})[name] === key) return; S.folkKey[name] = key; const at = document.activeElement, held = box.contains(at) ? [at.closest("[data-u]")?.dataset.u, at.className] : null, top = box.scrollTop;
  const seen = parts.map(([title, list]) => [title, list.filter((p) => finds(q, p.name))]).filter((p) => p[1].length);
  box.replaceChildren(...seen.flatMap(([title, list]) => [...(title ? [el("p", {class: "fr-head"}, el("span", {text: title}), el("small", {text: String(list.length)}))] : []), ...list.map((p) => folkLine(p, x))]), ...(seen.length ? [] : [q ? el("p", {class: "as-none", text: "그런 이름의 친구가 없어요."}) : el("p", {class: "as-none"}, el("b", {text: none[0]}), el("span", {text: none[1]}))]));
  box.scrollTop = top; if (held) { const n = [...box.children].find((n) => n.dataset.u === held[0]); (n?.matches("button") ? n : n?.querySelector(`.${held[1].split(" ")[0]}`) || n?.querySelector("button"))?.focus({preventScroll: true}); }
}
function folkRules() { const s = S.snap, pt = s.party; return {ask: !pt?.role && (s.features || []).includes("party_ask") && s.conn?.state === "online", asked: pt?.asked || [], stars: starred(), star: true, pick: false}; }
const inParty = () => new Set((S.snap.party?.role ? insiders(S.snap.party) : []).map((m) => String(m.user_id)));
function renderFriends() {
  const x = folkRules(), here = everyone(roomList()).filter((p) => p.app), inn = inParty(), list = here.map((p) => inn.has(String(p.user_id)) ? {...p, party: false, song: null, join: false, say: "나와 같이 듣는 중"} : p), near = list.filter((p) => x.stars.has(String(p.user_id))), rest = list.filter((p) => !x.stars.has(String(p.user_id)));
  $("fr-invite").hidden = !!partyWhy() || !list.length; drawFolks("fr", [["별표 친구", near], [near.length ? "접속 중" : "", rest]], x, ["지금은 아무도 없어요", "같은 서버의 친구가 {앱}를 켜면 여기에 저절로 나와요."]);
}
function renderSheet() {
  const box = $("sheet"), [kind, id] = S.sheet || [], r = roomOf(id); if (S.sheet && (!r || S.tab === "chat" && id !== roomNow() || kind === "invite" && partyWhy())) dropSheet(); box.hidden = !S.sheet; if (!S.sheet) return;
  const s = S.snap, x = folkRules(), go = $("sh-go"), all = everyone([r]), inn = inParty(), mine = (p) => inn.has(String(p.user_id)) ? {...p, party: false, song: null, join: false, say: "나와 같이 듣는 중"} : p; let title = "", sub = "", parts = [], none = ["지금은 아무도 없어요", ""]; go.hidden = true;
  if (kind === "members") { title = r.name; sub = "이 서버의 사람"; parts = [["접속 중", all.filter((p) => p.app).map(mine)], ["통화방에만 있음", all.filter((p) => !p.app)]]; none[1] = "친구가 {앱}를 켜거나 칼리가 있는 통화방에 들어오면 나와요."; }
  if (kind === "session") { title = "함께 듣는 사람"; sub = r.name; parts = id === "party" ? [["", insiders(s.party).map((m) => ({...m, app: true, say: MEMBER[m.state] || (m.lead ? "만든 사람" : "같이 듣는 중"), off: !!MEMBER[m.state], at: []}))]] : [["", all.filter((p) => p.party)]]; none = ["지금은 함께 듣는 사람이 없어요", ""]; x.star = false; }
  if (kind === "invite") {
    const home = id === "party" ? null : id, list = everyone(roomList()).filter((p) => p.app && !p.party && !inn.has(String(p.user_id))), near = list.filter((p) => x.stars.has(String(p.user_id))), rest = list.filter((p) => !x.stars.has(String(p.user_id))), here = rest.filter((p) => home && p.in.includes(home)), far = rest.filter((p) => !here.includes(p)), sel = picked();
    title = "함께 들을 친구 초대"; x.pick = true; parts = [["별표 친구", near], [here.length && (near.length || far.length) ? r.name : "", here], [here.length || near.length ? "다른 친구" : "", far]]; none = ["지금 부를 수 있는 친구가 없어요", "친구가 {앱}를 켜면 여기에 나와요."]; go.hidden = !list.length; go.disabled = !sel.length; go.textContent = callLabel(sel);
  }
  $("sheet-title").textContent = title; $("sheet-title").title = title; $("sheet-sub").textContent = sub; drawFolks("sh", parts, x, none);
}
for (const n of ["fr", "sh"]) $(`${n}-q`).addEventListener("input", () => (n === "fr" ? renderFriends() : renderSheet()));
$("sheet-back").addEventListener("click", () => closeSheet()); $("fr-invite").addEventListener("click", (e) => openSheet("invite", roomNow(), e.currentTarget));
$("srv-q").addEventListener("input", () => { S.barKey = ""; drawRoomBar(roomList(), roomNow()); });
function renderNowAsk() {             // 듣는 곡을 보여 줄지 한 번만 물어봄. 고르기 전에는 아무것도 보내지 않음
  const s = S.snap, set = s.settings || {}; $("now-ask").hidden = !(s.rooms?.on && (s.features || []).includes("now_song") && set.show_me && !set.now_asked);
}
const heard = (song) => song.own ? "PC에 있는 곡" : [song.title, song.artist].filter(Boolean).join(" · ");
function pickOne(p, on) { on ? S.picks.add(p.user_id) : S.picks.delete(p.user_id); S.pickNames.set(p.user_id, p.name || "?"); renderRooms(); }
function picked() {                                                              // 고른 사람 가운데 지금도 부를 수 있는 사람만. 앱을 끄고 나간 사람은 뺐다고 말함. 남의 방에 들어가 있으면 아무도 못 부르므로 비움
  if (S.snap?.party?.role === "guest") { S.picks.clear(); return []; }
  const ok = new Set(roomList().flatMap((r) => r.people || []).filter((p) => p.app && !p.party).map((p) => p.user_id)), pt = S.snap?.party, mine = new Set(pt?.role === "host" ? pt.members.map((m) => m.user_id) : []);
  for (const u of [...S.picks]) if (!ok.has(u) || mine.has(u)) { S.picks.delete(u); if (!mine.has(u) && S.snap?.conn?.state === "online") toast(`${S.pickNames.get(u) || "고른 사람"}님은 지금 부를 수 없어서 뺐어요.`); }
  return [...S.picks];
}
function callLabel(sel) { return !sel.length ? "사람을 골라 주세요" : `${sel.length === 1 ? S.pickNames.get(sel[0]) || "1명" : `${sel.length}명`} 초대하기`; }
function roomCard(id) {
  const name = el("b"), title = el("button", {type: "button", class: "room-name", title: "이 서버의 사람 보기", onclick: (e) => openSheet("members", id, e.currentTarget)}, name, el("span", {class: "room-arrow", "aria-hidden": "true", text: "›"})), num = el("small"), faces = el("span", {class: "faces", "aria-hidden": "true"}), log = el("div", {class: "chat-log", "aria-live": "polite", tabindex: "0", "aria-label": "채팅 글. 위아래 화살표로 글을, 왼쪽 오른쪽 화살표로 버튼을 골라요"}), toEnd = el("button", {type: "button", class: "to-end", hidden: ""}), note = el("p", {class: "muted small room-note"}),
    input = el("input", {type: "text", maxlength: "500", autocomplete: "off"}), emo = EMO.field(input, () => id),
    head = el("button", {type: "button", class: "room-head", onclick: (e) => openSheet(id === "party" || serverSay(roomOf(id))[1] ? "session" : "members", id, e.currentTarget)}, faces, num, el("span", {class: "room-arrow", "aria-hidden": "true", text: "›"})),
    add = el("button", {type: "button", class: "btn ghost small room-add", title: "초대", "aria-label": "함께 들을 친구 초대", onclick: (e) => openSheet("invite", id, e.currentTarget)}, lineIcon("M9 11.500a3.300 3.300 0 1 0 0-6.600 3.300 3.300 0 0 0 0 6.600M3 19c.3-3.200 2.700-5 6-5 1.400 0 2.600.3 3.600.9M18 13.500v6M15 16.500h6"), el("span", {text: "초대"})),
    send = el("button", {class: "btn small", type: "submit", text: "보내기"}),
    form = el("form", {class: "chat-form", onsubmit: (e) => { e.preventDefault(); sendRoom(id); }}, emo.box, send),
    who = el("b"), what = el("span"), replying = el("div", {class: "replying"}, who, what, el("button", {type: "button", "aria-label": "그만두기", class: "tip-x", title: "그만두기", onclick: () => { endEdit(c); c.reply = null; c.answer(); input.focus(); }}, crossIcon())),
    bell = el("button", {type: "button", class: "icon-btn bell", "aria-haspopup": "dialog", "aria-expanded": "false", onclick: () => openBell(S.bell === id ? null : id)}),
    wish = el("button", {type: "button", class: "btn ghost small room-wish", hidden: "", onclick: () => setView("find")}, lineIcon(ROW_ICON.wish), el("span", {text: "곡 신청"})),
    body = el("div", {class: "room-body"}, note, log, toEnd, wish, replying, form), root = el("section", {class: "room"}, el("div", {class: "room-top"}, title, bell, head, add), body); bell.append(bellIcon());
  replying.hidden = true; const c = {wish, root, head, title, add, bell, name, num, faces, body, note, log, input, emo, draw: emo.paint, at: chatLog(log, toEnd, input), reply: null, edit: null, send, replying, who, what, answer: () => drawReply(c, roomOf(id))};
  input.addEventListener("keydown", (e) => { if (e.key === "Escape" && (c.reply || c.edit)) { e.stopPropagation(); endEdit(c); c.reply = null; c.answer(); }
    else if (e.key === "ArrowUp" && !e.defaultPrevented && !e.isComposing && !input.value && !c.edit) { const r = roomOf(id), m = [...(r?.messages || [])].reverse().find((x) => canEdit(x, r)); if (m) { e.preventDefault(); startEdit(id, m.id); c.at.go(m.id); } } });      // 빈 칸에서 위쪽 화살표: 방금 쓴 내 글
  return c;
}
function startReply(room, id) { const c = S.roomEls.get(room); if (!c) return; endEdit(c); c.reply = id; c.answer(); c.input.focus(); }
// 내 글 고치기: 아래 입력 칸에서. 쓰던 글은 두었다가 끝나면 되돌려 놓음. 고친 글이 칼리를 거쳐 돌아와야 끝난 것(c.edit.sent: 보낸 때)
const EDIT_WAIT = 6000;
function startEdit(room, id) {
  const c = S.roomEls.get(room), m = roomOf(room)?.messages.find((x) => x.id === id); if (!c || !m || !canEdit(m, roomOf(room))) return;
  if (c.edit?.id !== id) { endEdit(c); c.reply = null; EMO.close(); c.edit = {id, was: c.input.value, n: m.edits || 0, sent: 0}; c.input.value = EMO.back(m.text, m.emoji_imgs); c.draw(); c.answer(); }
  c.input.focus(); const z = c.input.value.length; c.input.setSelectionRange(z, z);
}
function endEdit(c) { if (!c.edit) return; c.input.value = c.edit.was; c.edit = null; c.send.textContent = "보내기"; c.draw(); }
async function sendEdit(id, c) {
  const e = c.edit; if (Date.now() - e.sent < EDIT_WAIT) return; const text = expandEmojis(c.input.value, roomOf(id)?.emojis); if (text.length > 500) return toast("너무 길어요. 서버 이모지는 하나가 30자쯤으로 세어져요.");
  e.n = roomOf(id)?.messages.find((x) => x.id === e.id)?.edits || 0; e.sent = Date.now(); const r = await call("room_edit", {room: id, msg_id: e.id, text}); if (c.edit !== e) return;
  if (!r.ok) { e.sent = 0; if (r.message) toast(r.message); } else if (r.same) { endEdit(c); c.answer(); EMO.close(); }
}
function drawReply(c, r) {                                                       // 입력 칸 위의 '누구에게 답장', '내 글 고치는 중'. 답하던 글이 지워지면 그렇다고
  if (c.edit) {
    const m = r?.messages.find((x) => x.id === c.edit.id), done = c.edit.sent && (m?.edits || 0) > c.edit.n; if (done || !m || !S.snap.rooms?.edits || !canMark(m, r)) { endEdit(c); EMO.close(); if (!done) toast(m?.deleted ? "고치던 글이 지워졌어요." : "이 글은 이제 고칠 수 없어요."); }
    else { c.replying.hidden = false; c.who.textContent = "내 글 고치는 중"; c.what.textContent = plain(m.text); c.send.textContent = "고치기"; return; }
  }
  const m = c.reply && S.snap.rooms?.marks && r?.messages.find((x) => x.id === c.reply); if (!m) c.reply = null;
  c.replying.hidden = !m; if (!m) return; c.who.textContent = m.deleted ? "답장" : m.mine ? "내 글에 답장" : `${m.name}님에게 답장`; c.what.textContent = m.deleted ? GONE.deleted : plain(m.text);
}
async function sendRoom(id) {
  const c = S.roomEls.get(id); if (c.edit) return sendEdit(id, c); const text = expandEmojis(c.input.value, roomOf(id)?.emojis); if (!text.trim()) return;
  if (text.length > 500) return toast("너무 길어요. 서버 이모지는 하나가 30자쯤으로 세어져요.");
  const to = c.reply, r = await call("room_send", {room: id, text, ...(to ? {reply_to: to} : {})}); if (r.ok) { if (c.edit) { c.edit.was = ""; return c.at.end(); } c.input.value = ""; c.draw(); EMO.close(); if (c.reply === to) c.reply = null; c.answer(); c.at.end(); } else if (r.message) toast(r.message);
}
function renderRooms() {
  const s = S.snap; if (!s) return;
  const on = !!s.rooms?.on || roomList().length > 0, list = roomList(), now = roomNow(), box = $("rooms"), muted = (s.rooms?.muted_until || 0) * 1000 > Date.now(); picked();      // 이제 부를 수 없는 사람은 고른 것에서 뺌
  if (!on) dropSheet(); renderSheet(); const at = S.sheet ? "" : S.tab; $("rooms").hidden = !on || at !== "chat"; $("tab-friends").hidden = !on || at !== "people"; $("tab-servers").hidden = at !== "servers"; $("tab-chat").hidden = on || at !== "chat"; $("tab-people").hidden = on || at !== "people";
  if (on) $("rail-people").textContent = String(new Set(list.flatMap((r) => r.people || []).filter((p) => p.app).map((p) => p.user_id)).size || "");
  $("rooms-none").hidden = !!list.length; renderNowAsk();
  for (const [id, c] of S.roomEls) if (!roomOf(id)) { c.root.remove(); S.roomEls.delete(id); }
  drawRoomBar(list, now); if (S.tab === "people" && on) renderFriends(); drawTabs(list, now); let changed = false;
  for (const r of list) {
    let c = S.roomEls.get(r.id); if (!c) { S.roomEls.set(r.id, c = roomCard(r.id)); changed = true; }
    const up = now === r.id, party = r.id === "party";
    if (up && !party && s.conn?.state === "online" && !S.roomAsked.has(r.id)) { S.roomAsked.add(r.id); call("room_open", {room: r.id}); }
    c.root.classList.toggle("open", up); c.root.hidden = !up; if (!up) { c.at.follow = true; c.at.fresh = c.at.last = 0; continue; }      // 다시 고르면 최근 글부터
    drawRoomLine(c, r, s, party); drawBell(c, r.id);
    chatLine(c.note, muted ? `채팅이 ${new Date(s.rooms.muted_until * 1000).toLocaleString()}까지 막혀 있어요. 듣기는 그대로 돼요.` : "", party ? "같이 듣는 사람끼리만 보이는 채팅이에요" : "");
    c.wish.hidden = !party || !canWish();
    c.at.draw(r.messages, (m) => [m.songs ? `${s.party?.role}${canWish()}` : "", S.imgGen || 0, !!s.rooms?.marks, !!s.rooms?.edits, muted, S.pop?.id === m.id].join(), (m) => msgNode(m, () => call("report", {msg_id: m.id, room: r.id}), r), party || s.settings?.chat_tip === false ? "아직 나눈 말이 없어요." : CHAT_TIP); c.answer();
    c.input.disabled = muted; c.emo.able(!muted); c.input.placeholder = "메시지 보내기"; c.input.setAttribute("aria-label", party ? "같이 듣는 사람에게 메시지 보내기" : `${r.name}에 메시지 보내기`);
  }
  const order = (s.rooms?.rooms || []).map((r) => r.id).join(); if (changed || S.roomOrder !== order) { S.roomOrder = order; const at = document.activeElement, keep = [...S.roomEls.values()].find((c) => c.input === at); for (const r of list) box.append(S.roomEls.get(r.id).root); if (keep) keep.input.focus(); }      // 하나만 보이므로 아이콘의 차례는 안 따라감(옮기면 읽던 자리가 사라짐)
  if (!$("share-modal").hidden) { renderPartyPick(); renderHear(); }
  if (S.bell && (now !== S.bell || !roomOf(S.bell))) openBell(null);
  checkPop(); tellLooking(); wishNote();
}
// ---- 채팅 알림 소리의 종. 울릴지는 앱(chime.py)이 정하고, 화면은 지금 보고 있는 방만 알려 줌
function bellIcon() {
  const make = (t, at) => { const n = document.createElementNS("http://www.w3.org/2000/svg", t); for (const [k, v] of Object.entries(at)) n.setAttribute(k, v); return n; }, s = make("svg", {viewBox: "0 0 24 24", "aria-hidden": "true"});
  s.append(make("path", {d: "M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15zM10 21h4"}), make("path", {class: "slash", d: "M4 4l16 16"})); return s;
}
const quietRooms = () => (S.snap?.settings?.chat_sound_off || "").split(",").filter(Boolean);
// 탭 옆의 새 글 숫자: 채팅은 보고 있는 방의 것(다른 탭을 볼 때만), 서버는 나머지 방의 것
function drawTabs(list, now) {
  const put = (id, n) => { const b = $(id), was = b.textContent; b.hidden = !n; b.textContent = !n ? "" : n > 99 ? "99+" : String(n); if (n && was !== b.textContent && was !== undefined) MO.play("badge", () => MO.pop(b, !was)); };
  const rest = list.reduce((x, r) => x + (r.id === now ? 0 : S.unread[r.id] || 0), 0); put("tab-n-chat", S.unread[now] || 0); put("tab-n-servers", rest); $("rail-servers-dot").hidden = !rest;
}
function drawBell(c, id) {
  const mode = S.snap.settings?.chat_sound || "mine", off = mode === "off" || quietRooms().includes(id), text = `채팅 알림 소리: ${off ? "꺼짐" : mode === "all" ? "모두" : "나에게 온 것만"}`;
  if (c.bell.title !== text) { c.bell.title = text; c.bell.setAttribute("aria-label", text); } c.bell.classList.toggle("off", off);
}
function openBell(id) {
  const p = $("bell-panel"), was = S.bell && S.roomEls.get(S.bell); S.bell = id; was?.bell.setAttribute("aria-expanded", "false"); p.hidden = !id; if (!id) return;
  openMore(false); openOut(false); const b = S.roomEls.get(id).bell; b.setAttribute("aria-expanded", "true"); renderBell(); hang(p, b);
}
function renderBell() {
  const s = S.snap?.settings; if (!s) return; const mode = s.chat_sound || "mine";
  for (const b of document.querySelectorAll("[data-act=chat_sound]")) { b.classList.toggle("on", b.dataset.to === mode); b.setAttribute("aria-pressed", String(b.dataset.to === mode)); }
  for (const [id, c] of S.roomEls) drawBell(c, id);
  if (!S.bell) return; $("bell-name").textContent = S.bell === "party" ? "이 방의 소리" : "이 서버의 소리"; $("bell-here").checked = !quietRooms().includes(S.bell); $("bell-here").disabled = mode === "off";
}
// 창이 맨 앞이고 채팅이 펼쳐져 있을 때만 '보고 있는 방'. 다시 앞으로 온 때에는 같아도 알림(앱이 창을 내리며 지웠을 수 있음)
function tellLooking(again) {
  if (!S.snap) return; const room = document.hasFocus?.() && !document.hidden && chatSeen() && !locked() ? roomNow() || "" : "";
  if (S.looking === room && !again) return; S.looking = room; call("looking", {room});
}
window.addEventListener("focus", () => tellLooking(true)); window.addEventListener("blur", () => tellLooking()); document.addEventListener("visibilitychange", () => tellLooking(!document.hidden));
$("bell-here").addEventListener("change", (e) => { const id = S.bell; if (id) call("save_settings", {changes: {chat_sound_off: [...quietRooms().filter((x) => x !== id), ...(e.target.checked ? [] : [id])].slice(-200).join(",")}}); });
$("s-chat_sound_vol").addEventListener("input", () => { DIRTY.add("chat_sound_vol"); $("chime-num").textContent = `${$("s-chat_sound_vol").value}%`; });
$("s-chat_sound_vol").addEventListener("change", async (e) => { await call("save_settings", {changes: {chat_sound_vol: Number(e.target.value) / 100}}); DIRTY.delete("chat_sound_vol"); call("chime_test"); });
// 서버 탭의 목록. 고른 서버에는 바탕, 새 글이 있으면 숫자
function drawRoomBar(list, now) {
  const bar = $("room-bar"), q = srvQ(), lines = new Map(list.map((r) => [r.id, serverSay(r)])), key = JSON.stringify([now, S.imgGen, q, !!S.snap.me?.name, list.map((r) => [r.id, r.name, r.img, S.unread[r.id] || 0, lines.get(r.id)])]); if (S.barKey === key) return;
  if (S.rd?.on) { if (S.rd.order === list.map((r) => r.id).join()) { S.rd.late = true; return; } S.rd.late = false; tabEnd(false); if (list.length) toast("그사이 서버가 바뀌어서 끌던 아이콘은 그대로 뒀어요."); }      // 끄는 동안의 새 글 숫자와 그림은 놓은 뒤에
  const was = S.barKey && JSON.parse(S.barKey)[0]; S.barKey = key;
  const held = bar.contains(document.activeElement) ? document.activeElement.dataset.room : null, x = bar.scrollTop; $("srv-find").hidden = list.length <= MANY_SERVERS;
  const shown = list.filter((r) => finds(q, r.name)); $("srv-none").hidden = !!shown.length; $("srv-none").textContent = q ? "그런 이름의 서버가 없어요." : S.snap.me?.name ? "칼리가 있는 서버가 여기에 저절로 나와요." : "로그인하면 칼리가 있는 서버가 여기에 나와요.";
  bar.replaceChildren(...shown.map((r) => { const n = S.unread[r.id] || 0, [say, hot] = lines.get(r.id);
    return el("button", {type: "button", class: "room-tab" + (r.id === now ? " on" : ""), "data-room": r.id, "data-id": r.id, "aria-pressed": String(r.id === now), title: r.name, "aria-label": `${r.name}, ${say}${n ? `, 새 메시지 ${n}개` : ""}`, onclick: (e) => { setRoom(r.id); setTab("chat"); if (e.detail === 0) S.roomEls.get(r.id)?.input.focus(); }},
      el("span", {class: "room-icon"}, avatar({img: r.img, name: r.id === "party" ? "♪" : r.name})), el("span", {class: "room-text"}, el("b", {text: r.name}), el("small", {class: hot ? "hot" : "", text: say})), n ? el("span", {class: "room-new", text: n > 99 ? "99+" : String(n)}) : null); }));
  const had = new Map(S.barKey0 || []); S.barKey0 = list.map((r) => [r.id, S.unread[r.id] || 0]); for (const b of bar.children) { const n = S.unread[b.dataset.room] || 0, was = had.get(b.dataset.room); if (n && was !== undefined && n > was) MO.play("badge", () => MO.pop(b.querySelector(".room-new"), !was)); }
  const at = (id) => [...bar.children].find((b) => b.dataset.room === id); if (held) at(held)?.focus({preventScroll: true});
  bar.scrollTop = x; if (was !== now) barSee(at(now));
}
// 서버 이름 아래의 한 줄: [글, 같이 듣는 사람이 있는지]
function serverSay(r) {
  const p = S.snap.party; if (r.id === "party") { const n = insiders(p).filter((m) => !outside(m)).length; return [n > 1 ? `${n}명 함께 듣는 중` : "친구를 기다리는 중", true]; }
  const people = r.people || [], both = people.filter((x) => x.party).length, on = people.filter((x) => x.app).length; return both ? [both > 1 ? `${both}명 함께 듣는 중` : "1명이 같이 듣는 중", true] : on ? [`접속 ${on}명`, false] : people.length ? [`통화방 ${people.length}명`, false] : ["지금은 아무도 없어요", false];
}
function barSee(b) { const bar = $("room-bar"); if (!b || !bar.clientHeight) return; const l = b.offsetTop - 30, r = b.offsetTop + b.offsetHeight + 30 - bar.clientHeight; if (l < bar.scrollTop) bar.scrollTop = l; else if (r > bar.scrollTop) bar.scrollTop = r; }
// ---- 서버 줄을 끌어서 순서를 바꿈. 하는 일은 다음 곡 카드와 같고(upCell, MO.G), 차례는 이 컴퓨터의 설정에만. 고른 사람끼리의 방은 안 움직임. 손가락은 줄을 굴려야 해서 마우스만
const srvQ = () => roomList().length > MANY_SERVERS ? $("srv-q").value.trim().toLowerCase() : "";      // 찾는 동안에는 순서를 안 바꿈(안 보이는 서버가 있어서)
const tabsOf = () => [...$("room-bar").children].filter((b) => b.dataset.room && b.dataset.room !== "party");
function moveTab(from, to) {
  const ids = tabsOf().map((b) => b.dataset.room), bar = $("room-bar"), k = MO.G.shot(bar, "queue"); ids.splice(to, 0, ...ids.splice(from, 1));
  S.openNow = roomPick(S.openNow ?? S.snap.settings.rooms_open, roomList(), true);      // 고른 적이 없어 첫 서버를 보고 있었어도, 옮긴 뒤에 다른 서버로 안 바뀌게
  look({room_order: roomKeep(ids, S.snap.settings.room_order), rooms_open: S.openNow}); renderRooms(); if (k) MO.play("queue", () => MO.G.land(bar, k));
}
function tabStart(d) {
  const bar = d.box = $("room-bar"); d.on = true; d.order = roomList().map((r) => r.id).join(); d.li2 = tabsOf(); for (const b of d.li2) { MO.still(b); b.classList.remove("lift"); } d.from = d.to = d.li2.indexOf(d.li); d.cells = d.li2.map((b) => [b.offsetLeft, b.offsetTop, b.offsetWidth, b.offsetHeight]);
  const c = d.cells[d.from], far = (i, f) => f(...d.cells.map((x) => x[i])) - c[i]; d.lim = [[far(0, Math.min), far(0, Math.max)], [far(1, Math.min), far(1, Math.max)]]; d.left0 = bar.scrollLeft; d.top0 = bar.scrollTop;
  d.li.classList.add("drag"); document.documentElement.classList.add("dragging-row"); try { bar.setPointerCapture(d.id); } catch {} MO.play("queue", () => MO.G.start(d));
}
function tabShow(d) {                                                            // 넘쳐서 굴러가는 줄이면 끝에 가까울 때 굴림
  d.frame = 0; if (S.rd !== d || !d.on) return; const bar = d.box, r = bar.getBoundingClientRect(), was = bar.scrollLeft + bar.scrollTop, push = (v, a, b) => Math.max(-8, Math.min(8, (v < a + 16 ? v - a - 16 : v > b - 16 ? v - b + 16 : 0) / 3));
  if (bar.scrollWidth > bar.clientWidth + 6) bar.scrollLeft += push(d.x, r.left, r.right); if (bar.scrollHeight > bar.clientHeight + 6) bar.scrollTop += push(d.y, r.top, r.bottom);
  d.to = upCell(d.cells, d.x - r.left + bar.scrollLeft, d.y - r.top + bar.scrollTop); if (!d.mo || !MO.play("queue", () => MO.G.show(d))) d.li2.forEach((b, n) => { b.classList.toggle("aim", n === d.to && n !== d.from); b.classList.toggle("after", d.to > d.from); });
  if (bar.scrollLeft + bar.scrollTop !== was) d.frame = requestAnimationFrame(() => tabShow(d));
}
function tabEnd(drop) {
  const d = S.rd; if (!d) return; S.rd = null; if (d.frame) cancelAnimationFrame(d.frame); if (!d.on) return; document.documentElement.classList.remove("dragging-row"); for (const b of d.li2) b.classList.remove("aim", "after"); S.qClick = performance.now();
  const go = drop && d.to !== d.from; if (d.mo && !MO.play("queue", () => MO.G.end(d, go))) MO.G.put(d); if (go) moveTab(d.from, d.to); else { d.li.classList.remove("drag"); if (d.late) renderRooms(); }
}
{ const bar = $("room-bar");
  bar.addEventListener("focusin", (e) => { if (e.target.matches?.(".room-tab:focus-visible")) barSee(e.target); });
  if (window.ResizeObserver) new ResizeObserver(() => { if (bar.clientWidth && !S.rd?.on) barSee([...bar.children].find((b) => b.dataset.room === roomNow())); }).observe(bar);
  bar.addEventListener("pointerdown", (e) => { const li = e.target.closest(".room-tab"); if (!li || li.dataset.room === "party" || e.button || e.pointerType !== "mouse" || S.rd || tabsOf().length < 2 || srvQ()) return; S.rd = {li, room: li.dataset.room, id: e.pointerId, x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY, on: false}; });
  window.addEventListener("pointermove", (e) => { const d = S.rd; if (!d || e.pointerId !== d.id) return; if (!e.buttons) return tabEnd(false); d.x = e.clientX; d.y = e.clientY; if (!d.on) { if (Math.hypot(d.x - d.x0, d.y - d.y0) < 6) return; d.li = tabsOf().find((b) => b.dataset.room === d.room); if (!d.li) { S.rd = null; return; } tabStart(d); } if (!d.frame) d.frame = requestAnimationFrame(() => tabShow(d)); });      // 누르고 있는 사이 새 글이 와서 줄을 다시 그렸으면 같은 서버의 새 아이콘으로
  window.addEventListener("pointerup", (e) => { const d = S.rd; if (!d || e.pointerId !== d.id) return; if (d.on) { if (d.frame) cancelAnimationFrame(d.frame); d.x = e.clientX; d.y = e.clientY; tabShow(d); } tabEnd(true); });
  for (const ev of ["pointercancel", "blur"]) window.addEventListener(ev, () => tabEnd(false));
  window.addEventListener("keydown", (e) => { if (e.key === "Escape" && S.rd?.on) { e.preventDefault(); e.stopPropagation(); tabEnd(false); } }, true);
  bar.addEventListener("click", (e) => { if (S.qClick && performance.now() - S.qClick < 80) { e.preventDefault(); e.stopPropagation(); } S.qClick = 0; }, true); bar.addEventListener("dragstart", (e) => e.preventDefault());      // 끌고 놓은 것은 누른 것이 아님
  bar.addEventListener("keydown", (e) => {                                      // 화살표는 고르기(아래쪽의 room-bar), Shift와 같이면 순서 바꾸기
    const step = {ArrowUp: -1, ArrowDown: 1}[e.key], all = tabsOf(), from = all.indexOf(document.activeElement), to = from + step; if (!e.shiftKey || !step || from < 0 || S.rd?.on || srvQ()) return; e.preventDefault(); if (to < 0 || to >= all.length) return;
    moveTab(from, to); barSee(document.activeElement);
  });
}
// 채팅 위의 두 줄: 방 이름과 종, 겹친 얼굴 셋과 몇 명, 초대. 사람이 몇이든 높이가 같음. 이름을 누르면 그 서버의 사람, 얼굴을 누르면 함께 듣는 사람
function drawRoomLine(c, r, s, party) {
  const asks = new Set((s.party?.asks || []).map((p) => p.user_id)), rank = (p) => party ? (outside(p) ? 4 : 3) : asks.has(p.user_id) ? 0 : p.party ? 1 : p.song ? 2 : p.app ? 3 : 4;
  const people = [...(party ? insiders(s.party) : r.people || [])].sort((a, b) => rank(a) - rank(b)), ask = people.filter((p) => !rank(p)).length, out = party ? people.filter(outside).length : 0, top = people.filter((p) => party ? !outside(p) : rank(p) < 2), faces = (top.length ? top : people).slice(0, 3);      // 글이 말하는 사람들의 얼굴만
  const [say, hot] = ask ? [`입장 요청 ${ask}`, true] : serverSay(r); c.name.textContent = r.name; c.title.title = party ? "" : `${r.name}의 사람 보기`; c.title.disabled = party; c.num.textContent = say; c.num.dataset.n = say.match(/\d+/)?.[0].concat("명") || ""; c.num.className = hot ? "hot" : ""; c.add.hidden = !!partyWhy();
  c.head.setAttribute("aria-label", `${r.name}, ${say}${out ? `, 아직 없는 사람 ${out}명` : ""}. 누르면 누구인지 보여요`);
  const key = JSON.stringify([faces.map((p) => [p.user_id, p.name, p.avatar, p.img, rank(p)]), S.imgGen]); if (c.fk === key) return; c.fk = key;
  c.faces.replaceChildren(...faces.map((p) => { const a = avatar(p); if (rank(p) > 3) a.classList.add("away"); return a; }));
}
// 공유 창의 '고른 사람하고만': {앱}를 켜 둔 사람만 한 번씩. 통화방에만 있는 사람은 몇 명인지만
function partyWhy() {
  const s = S.snap, p = s.party || {};
  return !s.me?.name ? "로그인하면 쓸 수 있어요." : s.conn.state !== "online" ? "칼리에 연결되면 쓸 수 있어요." : !p.supported ? "칼리 쪽을 새로 넣으면 쓸 수 있어요."
    : p.role === "guest" ? `${p.host?.name || "다른 사람"}님과 같이 듣는 중이에요. 나간 다음에 부를 수 있어요.` : s.together ? "서버에서 재생하는 중이에요. 서버 재생을 끝낸 다음에 부를 수 있어요." : "";
}
function pickList(rooms) {
  const all = new Map();
  for (const r of rooms) if (r.id !== "party") for (const p of r.people || []) {
    const o = all.get(p.user_id); if (!o) all.set(p.user_id, {...p, at: [r.name]}); else { o.at.push(r.name); o.app ||= p.app; o.song ||= p.song; o.party ||= p.party; }
  }
  const list = [...all.values()]; return {here: list.filter((p) => p.app).sort((a, b) => !!a.party - !!b.party), away: list.filter((p) => !p.app).length};
}
function pickRow(p) {
  const pt = S.snap.party, inn = pt?.role === "host" && (pt.members || []).some((m) => m.user_id === p.user_id), off = inn || !!p.party, on = !off && S.picks.has(p.user_id);
  const at = p.at[0] + (p.at.length > 1 ? ` 외 ${p.at.length - 1}곳` : ""), sub = inn ? "이미 불렀어요" : p.party ? "다른 사람과 같이 듣는 중이에요" : p.song ? `♪ ${heard(p.song)}` : "";
  return el("button", {type: "button", class: "pick-row" + (on ? " on" : ""), role: "checkbox", "aria-checked": String(on || inn), "data-u": p.user_id, title: p.at.join(", "), disabled: off ? "" : null, onclick: () => pickOne(p, !S.picks.has(p.user_id))},
    avatar(p), el("span", {class: "who"}, el("b", {text: p.name || "?"}), el("small", {}, el("span", {text: at}), sub ? el("span", {class: "hears", text: sub}) : null)), el("i", {class: "tick", "aria-hidden": "true"}));
}
function renderPartyPick() {
  const why = partyWhy(), box = $("party-pick"), sel = why ? [] : picked(), {here, away} = pickList(why ? [] : roomList());
  $("party-go").disabled = !sel.length; $("party-go").textContent = callLabel(sel); $("party-go").hidden = shareWay() !== "pick" || !!why || !here.length; $("share-party-text").hidden = !!why;
  $("party-state").textContent = why; $("party-state").className = "share-state" + (why ? " bad" : "");
  $("party-away").textContent = why || !away ? "" : here.length ? `통화방에 ${away}명이 더 있지만 아직 {앱}를 안 켰어요.` : `통화방에 ${away}명이 있지만 아직 {앱}를 안 켰어요.`;
  const key = JSON.stringify([why, here, sel, S.snap.party?.members, S.imgGen]); if (S.pickKey === key) return; S.pickKey = key;      // 바뀐 것이 없으면 그대로(누르는 사이에 줄이 안 바뀌게)
  const held = box.contains(document.activeElement) ? document.activeElement.dataset.u : null, top = box.scrollTop;
  box.replaceChildren(...(why ? [] : here.length ? here.map(pickRow) : [el("p", {class: "pick-none"}, el("b", {text: "지금 {앱}를 켠 친구가 없어요."}), el("span", {text: "친구가 앱을 켜면 여기에 나와요."}))]));
  box.scrollTop = top; if (held) [...box.children].find((n) => n.dataset.u === held)?.focus({preventScroll: true});
}
const MEMBER = {catching: "따라오는 중", blocked: "이 영상을 못 봐요", old: "새 버전이 있어야 해요", invited: "대답을 기다리는 중", away: "연결이 끊김", opening: "곡을 여는 중", cant: "이 곡을 못 열어요", paused: "잠깐 멈춤", full: "이 곡은 소리를 못 받음"};
function renderParty() {
  const s = S.snap, p = s.party || {}, host = p.role === "host";
  $("party-box").hidden = !p.role; renderInvites(); if (!p.role) { $("pb-how").open = false; return showLive("party", null); }
  const rows = p.members || [], n = rows.filter((m) => m.state === "in").length;
  const see = watching() ? "보" : "듣"; $("pb-title").textContent = host ? (n ? `${n}명과 같이 ${see}는 중` : "초대를 보냈어요") : `${p.host?.name || "다른 사람"}님과 같이 ${see}는 중`;
  $("pb-dot").className = "dot " + (!p.online ? "bad" : host && !n || p.note ? "warn" : "live");
  const others = host ? rows : rows.filter((m) => m.user_id !== s.me?.user_id);
  $("pb-people").replaceChildren(...others.map((m) => el("span", {class: "chip"}, `${m.name}${MEMBER[m.state] || MEMBER[m.report] ? ` · ${MEMBER[m.state] || MEMBER[m.report]}` : ""}`,
    host ? el("button", {class: "chip-x", "aria-label": `${m.name} 빼기`, title: "빼기", onclick: () => call("party_kick", {user_id: m.user_id})}, crossIcon()) : null)));
  const say = !p.online ? "칼리와 끊겼어요. 다시 이어지면 이어서 맞춰요." : p.me_paused ? "나만 멈췄어요. 재생을 누르면 지금 자리로 들어가요." : p.note || "";
  $("pb-msg").textContent = say; $("pb-more").hidden = !host; $("pb-end").textContent = host ? `같이 ${see}기 끝내기` : "나가기";
  $("pb-how-text").textContent = see === "보" ? "영상은 저마다의 PC가 유튜브에서 직접 받아요. 칼리는 어느 영상을 어디서 보는지만 전하고, 디스코드 통화방에는 안 나가요. 광고는 사람마다 달라서 끝나면 따라와요." : host ? "초대받은 사람의 {앱}에서 같은 자리가 같이 나와요. 곡과 자리는 내가 정하고, 디스코드 통화방에는 안 나가요." : "곡과 자리는 만든 사람이 정해요. 음량은 저마다 바꿀 수 있어요.";
  showLive("party", {text: $("pb-title").textContent, full: $("pb-title").textContent, dot: $("pb-dot").className, bad: /기다리는 중/.test(say) ? "" : say});
}
function renderInvites() {
  const list = S.snap?.party?.invites || [], asks = S.snap?.party?.asks || [], key = JSON.stringify([list, asks]) + (S.imgGen || 0); if (S.inviteKey === key) return; S.inviteKey = key;
  const say = async (i, ok) => { const r = await call("party_answer", {party_id: i.id, ok}); if (!r.ok) toast(r.message); };
  const let_ = async (p, ok) => { const r = await call("party_let", {user_id: p.user_id, ok}); if (r.message) toast(r.message); };
  $("invites").replaceChildren(...asks.map((p) => el("div", {class: "invite", role: "alertdialog", "aria-label": "입장 요청"}, avatar(p), el("div", {class: "invite-text"}, el("b", {text: `${p.name || "누군가"}님이 ${p.alone ? "같이 듣고 싶어 해요" : "입장을 요청했어요"}`}), el("small", {text: p.alone ? "받아 주면 둘이 같이 듣기가 시작돼요. 내 곡은 그대로 나와요." : "받아 주면 지금 듣는 자리로 바로 들어와요."})),
    el("div", {class: "invite-acts"}, el("button", {class: "btn small", text: "받아 주기", onclick: () => let_(p, true)}), el("button", {class: "btn ghost small", text: "거절", onclick: () => let_(p, false)})))), ...list.map((i) => el("div", {class: "invite", role: "alertdialog", "aria-label": "같이 듣자는 초대"}, avatar(i.from || {}), el("div", {class: "invite-text"}, el("b", {text: i.sing ? `${i.from?.name || "누군가"}님이 노래방에 불렀어요` : `${i.from?.name || "누군가"}님이 같이 ${i.video ? "보" : "듣"}자고 해요`}),
    el("span", {text: [i.song, i.others ? `${i.others}명도 같이 불렀어요` : ""].filter(Boolean).join(" · ")}), el("small", {text: i.sing ? `${i.from?.name || "친구"}님의 노래와 목소리가 들려요. 내 마이크는 안 켜져요. 듣던 곡은 멈추고, 끝나면 돌아와요.` : i.video ? "유튜브 영상이에요. 받으면 지금 듣는 곡은 멈추고, 끝나면 돌아와요." : "받으면 지금 듣는 곡은 멈추고, 끝나면 돌아와요."})),
    el("div", {class: "invite-acts"}, el("button", {class: "btn small", text: i.sing ? "들으러 가기" : "받기", onclick: () => say(i, true)}), el("button", {class: "btn ghost small", text: i.sing ? "안 갈래요" : "안 받기", onclick: () => say(i, false)})))));
}
function renderPeople() {
  const c = S.snap.chat, list = $("people-list"); list.replaceChildren();
  $("rail-people").textContent = c.listeners.length ? String(c.listeners.length) : "";
  $("people-note").textContent = c.joined ? (c.listeners.length ? "칼리가 있는 통화방에서 같이 듣는 사람이에요." : "아직 아무도 없어요.")
    : (S.snap.features.includes("listeners") || !S.snap.me?.name ? "다 같이 듣기를 시작하면 보여요." : "칼리 쪽 접속구를 새로 넣으면 보여요.");
  for (const p of c.listeners) list.append(el("li", {}, avatar(p), el("span", {text: p.name})));
}
const FIELD_KEYS = ["device_name", "share_link_template"];                       // 칸마다 저장 버튼
const ADV_KEYS = ["discord_client_id", "update_url", "download_url"];             // 고급 설정: '고치기'를 눌러야 바뀜
const CHECK_KEYS = ["even", "learn", "video_ok", "show_me", "now_shown", "party_asks", "resume_after_share", "upload_local", "fallback_search", "hear_while_sharing", "presence", "link_previews", "mp3", "discord_start", "auto_update"];   // 누르면 바로 저장
const LOOK_CHECKS = ["bg_blur", "sky_clock", "chat_tip", "own_bar", "moods"];        // 소식 줄(ticker)은 메뉴와 칸 옮기기에
const DIRTY = new Set();                                                          // 쓰는 중인 칸은 새 값으로 덮지 않음
function renderDiscordStart() {             // 디스코드와 함께 열리기: 못 쓰는 앱이면 안 보임. 알림은 답할 때까지 켤 때마다 보임
  const s = S.snap.settings, a = S.snap.app?.autostart;
  $("discord-start-row").hidden = !a; $("discord-start-why").hidden = !a?.why; $("discord-start-why").textContent = a?.why || "";
  $("discord-tip").hidden = !a || !!a.why || !s.discord_start || !!s.discord_start_told;
  $("discord-tip-text").textContent = a?.mac ? "창은 최소화한 채로, 하던 일을 가리지 않게 열려요. 독의 {앱}를 누르면 창이 나와요. 이 기능을 넣을 때 Mac이 '백그라운드 항목'을 추가했다고 알릴 수 있어요. 설정에서 언제든 꺼요."
    : "창은 띄우지 않고, 작업표시줄 오른쪽의 작은 아이콘으로 열려요. 안 보이면 ^ 안에 있고, 누르면 창이 나와요. 설정에서 언제든 꺼요.";
}
const drawThemes = () => { if (typeof THEMES !== "undefined") THEMES.draw(); };
function renderSettings() {
  const s = S.snap.settings; if (!s) return; drawThemes();
  renderDiscordStart(); $("presence-row").hidden = !s.discord_client_id;      // 앱 ID가 없으면 켤 수 없는 것이라 안 보임
  for (const k of FIELD_KEYS) if (!DIRTY.has(k)) $(`s-${k}`).value = s[k] || "";
  for (const k of [...CHECK_KEYS, ...LOOK_CHECKS]) $(`s-${k}`).checked = !!s[k];
  const why = !s.show_me ? "위의 '내가 {앱}를 켠 걸 보이고 초대 받기'를 켜야 쓸 수 있어요." : S.snap.conn?.state === "online" && !(S.snap.features || []).includes("now_song") ? "칼리 쪽을 새로 넣으면 쓸 수 있어요." : "";
  $("s-now_shown").disabled = !s.show_me; $("now-shown-why").textContent = why; $("now-shown-why").hidden = !why; renderNowAsk();
  if (!S.advEdit) {
    for (const k of ADV_KEYS) $(`s-${k}`).value = s[k] || "";
  }
  if (!DIRTY.has("hear_delay_ms")) $("s-hear_delay_ms").value = s.hear_delay_ms ?? 200;
  $("hear-late").hidden = !s.hear_while_sharing; showLate();
  if (!DIRTY.has("fade_s")) $("s-fade_s").value = s.fade_s ?? 5;
  showFade();
  $("again-row").hidden = !s.logged_in; $("adv-undo").hidden = !s.gate_before?.url; if (locked()) renderLock();
  for (const b of document.querySelectorAll(".seg button[data-mode]")) b.classList.toggle("on", b.dataset.mode === (s.bg_mode || "default"));
  renderSkies(s); $("bg-color-row").hidden = s.bg_mode !== "color"; $("bg-image-row").hidden = s.bg_mode !== "image";
  if (s.bg_mode === "color") renderSwatches("bg-color-row", COLORS, s.bg_color, "배경 색", (c) => ({bg_mode: "color", bg_color: c}));
  renderTaste(s); renderLearn(); const bar = S.snap.app?.bar ?? null; $("own-bar-row").hidden = bar === null; $("own-bar-why").hidden = !(bar === false && s.own_bar);
  const pressed = (row, now) => { for (const b of document.querySelectorAll(`${row} button`)) { const on = b.dataset.to === now; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); } };
  renderBell(); if (!DIRTY.has("chat_sound_vol")) { const v = Math.round((s.chat_sound_vol ?? .4) * 100); $("s-chat_sound_vol").value = v; $("chime-num").textContent = `${v}%`; } $("chime-old").hidden = !(S.snap.conn?.state === "online" && !S.snap.rooms?.marks);
  $("mini-row").hidden = !S.snap.app?.mini; pressed("#mini-row", s.mini_size || "small"); pressed("#close-row", s.close_to || ""); pressed("#route-row", ["2", "3"].includes(s.yt_route) ? s.yt_route : "1");
  $("close-row").hidden = !S.snap.app?.stay;
  if (document.activeElement !== $("lib-folder")) $("lib-folder").value = s.music_dir || "";
  const row = $("account-row"); row.replaceChildren();
  if (s.logged_in) row.append(el("span", {class: "muted small", text: S.snap.me?.name ? `${S.snap.me.name} 로그인됨` : "로그인됨"}),
    el("button", {class: "btn ghost small", text: "이 기기 로그아웃", onclick: async () => { await call("logout"); toast("로그아웃했어요."); }}));
  else row.append(el("button", {class: "btn discord small", text: "로그인", onclick: () => setView("lock")}));
  $("version-line").textContent = `지금 버전 ${S.snap.app.version}`; $("route-now").textContent = `루트 ${["2", "3"].includes(s.yt_route) ? s.yt_route : "1"}`;
  $("me-say").textContent = s.logged_in ? [S.snap.me?.name, $("set-conn").textContent].filter(Boolean).join(" · ") : "로그인하면 친구와 같이 들어요";
}
function showFade() {
  const n = Number($("s-fade_s").value); $("fade-num").textContent = n ? `${n}초` : "끔";
  $("fade-note").textContent = n ? "끝나 가는 곡이 작아지면서 다음 곡이 커져요." : "곡이 끝까지 나온 뒤 다음 곡이 시작돼요.";
}
function renderLib() {
  const list = $("lib-list"); list.replaceChildren(); const q = $("lib-filter").value.trim().toLowerCase();
  const rows = S.lib.filter((f) => !q || f.name.toLowerCase().includes(q) || (f.folder || "").toLowerCase().includes(q)).slice(0, 500);
  for (const f of rows) { const li = trackRow({title: f.name, folder: f.folder, path: f.path}, 0, false, () => putFile(f.path, true),
    el("span", {class: "row-acts"}, S.snap.app?.tools ? el("button", {class: "btn ghost small", text: "도구로", title: "도구로 열기", onclick: () => TOOLS.openWith([f.path])}) : null, el("button", {class: "btn ghost small", text: "대기열에", onclick: () => putFile(f.path, false).then(() => toast("대기열에 넣었어요."))}))); li.file = f; list.append(li); }
  markPlaying();
}

// ---------------- 화면 모양: 배경, 창 접기, 작은 창
const rgb = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const hex6 = (c) => "#" + c.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
const mix = (a, b, t) => hex6(rgb(a).map((v, i) => v + (rgb(b)[i] - v) * t));
function lum(hex) { const [r, g, b] = rgb(hex).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; }
function contrast(a, b) { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
// 고른 색에서 글씨, 칸, 줄 색을 정함: 어떤 색이든 글씨 대비가 4.5를 넘게
function palette(bg, pt) {
  const ink = contrast("#ffffff", bg) >= contrast("#000000", bg) ? "#ffffff" : contrast("#101014", bg) >= 5 ? "#101014" : "#000000";
  const away = ink === "#ffffff" ? "#000000" : "#ffffff", roomy = contrast(ink, bg) > 9;
  const lift = (t) => roomy ? mix(bg, ink, t) : mix(bg, away, t * 2.5);      // 글씨와 가까워지면 안 되는 색에서는 반대쪽으로
  const cells = {"--side": mix(bg, away, 0.22), "--card": mix(bg, away, 0.16), "--card2": lift(0.1), "--hover": lift(0.06), "--field": mix(bg, away, 0.3), "--btn": lift(0.1), "--tag": lift(0.14)};
  const all = [bg, ...Object.values(cells)], worst = (c) => Math.min(...all.map((b) => contrast(c, b)));
  const soft = (t) => { for (; t > 0; t -= 0.05) { const c = mix(ink, bg, t); if (worst(c) >= 4.6) return c; } return ink; };
  const first = (...cs) => cs.find((c) => worst(c) >= 4.5) || ink;
  const fill = contrast("#a78bfa", bg) >= 1.7, mine = pt && accentOn(pt, all, ink);
  return {"--bg": bg, ...cells, "--line": mix(bg, ink, 0.14), "--line2": mix(bg, ink, 0.18), "--field-line": mix(bg, ink, 0.24), "--strong": ink,
    "--text": soft(0.05), "--sub": soft(0.2), "--muted": soft(0.35), "--dim": soft(0.4), "--accent-text": mine ? mine.text : first("#a78bfa", "#5b3fc4"),
    "--accent": mine ? mine.fill : fill ? "#a78bfa" : ink, "--accent-ink": mine ? mine.ink : fill ? "#120a2a" : bg, "--link": first("#9fb0ff", "#3448b8"), "--head": first("#b9beff", "#3448b8"), "--tag-ink": soft(0.1)};
}
// 포인트 색: 고른 색을 바탕에서 보일 만큼만 밝게(밝은 바탕이면 어둡게) 옮김. 채운 곳(버튼, 막대)은 대비 3, 글씨는 4.5, 그 위의 글씨도 4.5를 넘게
const DARK_CELLS = ["#0e0e12", "#0a0a0d", "#15151b", "#1c1a26", "#1a1a22", "#1e1d27", "#262531", "#22222c", "#141826", "#343438"];      // 마지막은 커버 색이 번진 자리의 가장 밝은 곳. 기본 화면과, 배경을 바꿔도 늘 어두운 창들의 바탕
function toward(c, ink, ok) { for (let t = 0; t < 1; t += 0.04) { const x = mix(c, ink, t); if (ok(x)) return x; } return ink; }
function inkOn(c) { return contrast("#ffffff", c) >= 4.5 ? "#ffffff" : contrast("#101014", c) >= 4.5 ? "#101014" : "#000000"; }
function accentOn(c, cells, ink = "#ffffff") {
  const worst = (x) => Math.min(...cells.map((b) => contrast(x, b))), fill = toward(c, ink, (x) => worst(x) >= 3);
  return {fill, text: toward(fill, ink, (x) => worst(x) >= 4.5), ink: inkOn(fill)};
}
// 늘 어두운 창과 소식 줄, 형식 딱지에 쓰는 값. 비우면 app.css의 보라 그대로
function accentVars(c) {
  if (!c) return {};
  const a = accentOn(c, DARK_CELLS), dim = mix(c, "#121218", 0.84), tag = mix(c, "#16161c", 0.74);
  return {"--pt": a.fill, "--pt-text": a.text, "--pt-ink": a.ink, "--pt-focus": mix(a.fill, "#101014", 0.45), "--pt-tag": tag, "--pt-tag-ink": toward(mix(a.fill, "#ffffff", 0.7), "#ffffff", (x) => contrast(x, tag) >= 7),
    "--pt-news": dim, "--pt-news-line": mix(dim, c, 0.12), "--pt-news-ink": toward(mix(a.fill, "#ffffff", 0.55), "#ffffff", (x) => contrast(x, dim) >= 7)};
}
// 앨범 색: 커버의 작은 그림(drawGlow의 64x40)에서 가장 넓은 색 하나. 빛깔만 가져오고 밝기와 진하기는 차분한 값으로 맞춤. 흑백이나 거의 까만 커버는 은색
const SILVER = "#c3c5d2";
function hsl(h, s, l) { const f = (n) => { const k = (n + h / 30) % 12; return (l - s * Math.min(l, 1 - l) * Math.max(-1, Math.min(k - 3, 9 - k, 1))) * 255; }; return hex6([f(0), f(8), f(4)]); }
function coverTint(px) {
  const bins = Array.from({length: 24}, () => [0, 0, 0]); let all = 0, n = 0;
  for (let i = 0; i < px.length; i += 4) { const R = px[i], G = px[i + 1], B = px[i + 2], hi = Math.max(R, G, B), d = hi - Math.min(R, G, B); n++;
    if (hi < 36 || d < 24) continue;                                               // 까만 띠와 잿빛은 안 셈
    const h = 60 * (hi === R ? (G - B) / d + 6 : hi === G ? (B - R) / d + 2 : (R - G) / d + 4) % 360, b = bins[Math.floor(h / 15) % 24], w = d / 255, t = h * Math.PI / 180; b[0] += w; b[1] += w * Math.cos(t); b[2] += w * Math.sin(t); all += w; }
  if (!n || all / n < 0.03) return SILVER;
  const near = (i) => [-1, 0, 1].map((k) => bins[(i + k + 24) % 24]), sum = (i, j) => near(i).reduce((t, b) => t + b[j], 0);   // 옆 빛깔까지 묶어서 가장 넓은 곳
  let best = 0; for (let i = 1; i < 24; i++) if (sum(i, 0) > sum(best, 0)) best = i;
  const h = (Math.atan2(sum(best, 2), sum(best, 1)) * 180 / Math.PI + 360) % 360; return hsl(h, Math.min(0.62, 0.36 + all / n), 0.7);
}
const isColor = (c) => /^#[0-9a-f]{6}$/i.test(c || "");
// 지금 쓸 포인트 색. 빈 값이면 처음의 보라
function accentNow(s) { return s.accent === "cover" ? S.tint || "" : isColor(s.accent) ? s.accent.toLowerCase() : ""; }
// 곡이 바뀌어도 새 커버가 다 읽힐 때까지는 앞 색 그대로(곡이 겹치는 동안 깜빡이지 않게). 커버가 끝내 없으면 처음의 색으로
function setTint(c) { clearTimeout(S.tintT); S.tintT = 0; if (S.tint === c) return; S.tint = c; const st = document.documentElement.style; c ? st.setProperty("--tint", c) : st.removeProperty("--tint"); if ((S.look || S.snap?.settings)?.accent === "cover") applyLook(); else applyFine(); }
function noTint() { if (!S.tintT) S.tintT = setTimeout(() => setTint(""), 2500); }

// 사진 위: 어두운 막을 덮고 글씨를 밝게. 막의 세기는 사진 밝기(0~255)로 정함
const OVER_IMAGE = {"--side": "rgba(10,10,13,.62)", "--aside": "rgba(10,10,13,.5)", "--side-solid": "#121217", "--card": "rgba(16,16,22,.72)", "--card2": "rgba(255,255,255,.12)", "--hover": "rgba(255,255,255,.08)",
  "--field": "rgba(10,10,14,.7)", "--btn": "rgba(20,19,28,.8)", "--tag": "rgba(37,30,62,.9)", "--line": "rgba(255,255,255,.12)", "--line2": "rgba(255,255,255,.14)", "--field-line": "rgba(255,255,255,.26)",
  "--text": "#f6f5fa", "--sub": "#e6e4ee", "--muted": "#d3d0de", "--dim": "#c4c1d0", "--accent-text": "#cbb9ff"};
// 사진 위에서 가장 밝은 자리(#c4c1d0 글씨가 겨우 4.5인 밝기)를 바탕으로 봄
function overImage(pt) { if (!pt) return OVER_IMAGE; const a = accentOn(pt, ["#515158"]); return {...OVER_IMAGE, "--accent": a.fill, "--accent-ink": a.ink, "--accent-text": a.text, "--tag": mix(pt, "#16161c", 0.74), "--tag-ink": "#ffffff"}; }
const shadeFor = (bright) => Math.max(0.35, Math.min(0.8, (bright - 72) / Math.max(1, bright - 16)));
const LOOK_VARS = [...new Set([...Object.keys(palette("#000000")), ...Object.keys(overImage("#000000")), ...Object.keys(accentVars("#000000")), "--shade", "--bg-img", "--ly", "--bad-text"])];
// ---- 플레이리스트의 분위기: 그 목록에서 튼 곡이 나오는 동안 내 설정 위에 덮어 보임(설정은 안 고침). 화면을 고르는 곳에서는 내 화면 그대로
function moodHome() {
  const s = S.snap; if (!s?.settings) return ""; if (S.moodSee && S.view === "pick" && S.pickTab === "pl") return S.moodSee; if (s.settings.moods === false || ["settings", "fine", "arrange", "lock"].includes(S.view)) return "";
  const t = cur(), m = t?.home && !t.auto && !guest() && s.moods?.[t.home]; return m && (m.bg || m.accent) ? t.home : "";
}
function moodName() { const h = moodHome(); return h && h === cur()?.home ? allLists().find((p) => `${p.where}|${p.id}` === h)?.title || "" : ""; }
function moodLook() {
  const h = moodHome(), m = h && S.snap.moods?.[h]; if (!m) return null;
  return {...(m.bg === "cover" ? {bg_mode: "image", bg_image: m.pic, bg_shade: m.shade, bg_blur: true, bg_url: `/mood?home=${encodeURIComponent(h)}&k=${encodeURIComponent(KEY)}&v=${encodeURIComponent(m.pic)}`} : m.bg ? {bg_mode: "color", bg_color: m.bg} : {}), ...(m.accent ? {accent: m.accent} : {})};
}
// 달라졌을 때만 다시 칠함. 곡을 빠르게 넘기면 마지막 곡의 것만. 색은 0.6초에 바뀜(움직임을 끄면 바로)
function moodCheck(now) {
  clearTimeout(S.moodT); const go = () => { const key = JSON.stringify(moodLook()); if ((S.moodKey ?? "null") === key || !S.snap?.settings) return; const c = document.documentElement.classList; if (MO.level()) { c.add("mooding"); clearTimeout(S.moodEnd); S.moodEnd = setTimeout(() => c.remove("mooding"), 700); } applyLook(); };
  if (now) go(); else S.moodT = setTimeout(go, 300);
}
function applyLook(preview) {                                                         // preview: 색 창에서 고르는 동안 저장하지 않고 보여 줄 값
  if (!S.snap?.settings || MO.wash.now) return; applyMenu();                                      // 바뀌기 전 화면을 찍는 짧은 동안: 찍고 나서 부름
  const mood = moodLook(); S.moodKey = JSON.stringify(mood); const s = S.look = Object.assign(Object.create(S.snap.settings), mood, preview), color = s.bg_color, mode = s.bg_mode, pt = accentNow(s), st = document.documentElement.style;
  const sky = mode === "sky" ? SKY.now(s) : null, img = mode === "image" && s.bg_image, vars = img ? {...overImage(pt), "--shade": String(s.bg_shade ?? 0.7), "--bg-img": `url("${s.bg_url || `/background?k=${encodeURIComponent(KEY)}&v=${encodeURIComponent(s.bg_image)}`}")`}
    : sky ? SKY.vars(sky, pt) : mode === "color" && isColor(color) ? palette(color, pt) : {};
  Object.assign(vars, accentVars(pt));
  for (const k of LOOK_VARS) if (k in vars) st.setProperty(k, vars[k]); else st.removeProperty(k);
  st.colorScheme = !img && vars["--text"] && lum(vars["--text"]) < 0.2 ? "light" : "dark";      // 스크롤 막대의 색
  document.documentElement.classList.toggle("light", st.colorScheme === "light");
  showGlow(); $("bg").hidden = !img; $("bg").classList.toggle("blur", !!s.bg_blur); if (sky || S.sky) { S.sky = !!sky; document.documentElement.classList.toggle("over-sky", !!sky); SKY.show(sky, sky && s.sky_clock); } applyTaste(); applyFine(s);
  applyPanels(); if (!preview) applyBar(vars, img, sky && SKY.bar(sky));
}
// 줄을 끄고 있어도 색은 알려 줌: 작업표시줄의 작은 플레이어와 메뉴가 씀
// 맨 위 줄: 창에 직접 그려서(frame.py) 이 화면에는 없음. 여기서는 색만 알려 주고, 그 줄에 이름이 있으니 왼쪽 위의 이름을 뺌
function applyBar(vars, img, sky) {
  const bar = S.snap.app?.bar, on = bar === true, tells = typeof bar === "boolean", c = document.documentElement.classList; c.toggle("own-bar", on); c.toggle("over-image", !!img || !!sky);
  let look = `${img ? "#121217" : sky || vars["--side"] || "#0a0a0d"} ${vars["--text"] && !img ? vars["--text"] : "#eceaf2"}`;
  if (sky && S.bar && near6(S.bar, look)) look = S.bar;      // 시간 따라 조금씩 바뀌는 동안 1분마다 창에 알리고 저장하지 않게, 눈에 보일 만큼 달라졌을 때만
  if (tells && S.bar !== look && /^#[0-9a-f]{6} #[0-9a-f]{6}$/i.test(look)) { const [bg, fg] = look.split(" "); call("window_bar", {bg, fg}); }
  S.bar = tells ? look : "";
}
function near6(a, b) { const [x, y] = [a, b].map((v) => v.split(" ").flatMap(rgb)); return x.every((v, i) => Math.abs(v - y[i]) < 4); }
function look(changes) { Object.assign(S.snap.settings, changes); const put = () => { applyLook(); renderSettings(); renderUpdate(); if (S.view === "fine") FINER.values(); }; if (!MO.theme(changes, put)) put(); if ("chat_tip" in changes) { renderChat(); renderRooms(); } return saveLook(changes); }
// 우다다 눌러도 마지막에 고른 대로: 저장은 한 번에 하나씩 보내고, 그사이 바뀐 것은 모아서 마지막 값만. 아직 저장 중인 값은 서버가 먼저 알려 온 옛값으로 되돌아가지 않게 지킴
const LOOK_W = {keep: new Map(), next: null, busy: null};
const kept = (s) => { if (s) for (const [k, x] of LOOK_W.keep) s[k] = x.v; return s; };
async function saveLook(changes) {
  for (const [k, v] of Object.entries(changes)) LOOK_W.keep.set(k, {v}); if (LOOK_W.busy) { Object.assign(LOOK_W.next ||= {}, changes); return LOOK_W.busy; }
  LOOK_W.busy = (async () => { let r = {ok: false}, go = changes, all = Object.keys(changes); try { while (go) { LOOK_W.next = null; r = await call("set_look", {changes: go}); go = LOOK_W.next; all.push(...Object.keys(go || {})); } } finally { LOOK_W.busy = LOOK_W.next = null; const mine = all.map((k) => [k, LOOK_W.keep.get(k)]); setTimeout(() => { for (const [k, x] of mine) if (LOOK_W.keep.get(k) === x) LOOK_W.keep.delete(k); }, 400); } return r; })();
  return LOOK_W.busy;
}

// ---- 메뉴와 칸 옮기기. 순서는 이름의 목록으로만 적음(메뉴의 생김새가 바뀌어도 같은 순서를 씀)
const MENUS = {menu: ["now", "find", "pick", "queue", "mine", "library", "tools"], tabs: ["fav", "pl", "recent", "today", "genre", "chart"]};
const NAMED = {now: "지금 듣는 곡", find: "검색", pick: "음악 고르기", queue: "대기열", mine: "내 기록", library: "내 음악 폴더", tools: "도구", fav: "즐겨찾기", pl: "플레이리스트", recent: "최근", today: "추천곡", genre: "장르", chart: "인기차트"};
// 적힌 순서 → [{name, off}]. 모르는 이름은 버리고, 적히지 않은 이름(새 버전에서 생긴 메뉴)은 처음 순서에서 바로 앞에 있던 것 뒤에 보이게
function ordered(kind, text = S.snap?.settings?.[kind] || "") {
  const all = MENUS[kind], out = []; for (const x of String(text).split(",")) { const name = x.replace(/^-/, ""); if (all.includes(name) && !out.some((o) => o.name === name)) out.push({name, off: x[0] === "-"}); }
  all.forEach((name, i) => { if (out.some((o) => o.name === name)) return; const at = all.slice(0, i).reverse().map((p) => out.findIndex((o) => o.name === p)).find((k) => k >= 0); out.splice(at === undefined ? 0 : at + 1, 0, {name, off: false}); });
  if (kind === "tabs" && out.every((o) => o.off)) out[0].off = false; return out;
}
const orderText = (rows, kind) => { const t = rows.map((r) => (r.off ? "-" : "") + r.name).join(); return t === MENUS[kind].join() ? "" : t; }, partOff = (name) => String(S.snap?.settings?.parts_off || "").split(",").includes(name);
function applyMenu() {
  const s = S.snap?.settings; if (!s) return; $("nav-tools-btn").hidden = !S.snap.app?.tools || ordered("menu").some((r) => r.name === "tools" && r.off); const key = [s.menu, s.tabs, s.parts_off].join("|"); if ((S.menuKey ??= "||") !== key) {
    S.menuKey = key; const menu = ordered("menu"), node = (n) => document.querySelector(`.nav-item[data-view="${n}"]`), end = node("settings"), head = document.querySelector("#side-list .nav-head"), own = menu.some((r, i) => r.name !== MENUS.menu[i]);
    if (end && head) { for (const r of menu) { const b = node(r.name); if (r.name === "mine" && !own) end.before(head); end.before(b); b.hidden = r.off || r.name === "tools" && !S.snap.app?.tools; } head.hidden = own || menu.slice(4).every((r) => r.off); }
    for (const r of ordered("tabs")) { const b = document.querySelector(`#pick-tabs [data-pick="${r.name}"]`); if (b) { b.parentNode.append(b); b.hidden = r.off; } }
    $("nav-mine").classList.toggle("off", partOff("today")); const open = ordered("tabs").filter((r) => !r.off); if (S.pickTab && !open.some((r) => r.name === S.pickTab)) { S.pickTab = open[0].name; renderPick(); } S.fitKey = "";
  }
  const side = ["left", "off"].includes(s.chat_side) ? s.chat_side : "right", sh = $("shell"); sh.classList.toggle("chat-left", side === "left"); sh.classList.toggle("chat-off", side === "off");
}
const firstTab = () => ordered("tabs").find((r) => !r.off).name;
const EYE = ['<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4l16 16M10 5.3A9.6 9.6 0 0 1 12 5c5.5 0 9 7 9 7a16 16 0 0 1-2.9 3.7M6.6 7.4A16 16 0 0 0 3 12s3.500 7 9 7a9 9 0 0 0 4-.9M9.900 9.900a3 3 0 0 0 4.200 4.200"/></svg>', '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12s3.500-7 9-7 9 7 9 7-3.500 7-9 7-9-7-9-7z"/><circle cx="12" cy="12" r="3"/></svg>'];
function renderArrange() {
  if (S.view !== "arrange" || !S.snap || S.arr) return; const s = S.snap.settings;
  for (const kind of ["menu", "tabs"]) {
    const rows = ordered(kind).filter((r) => r.name !== "tools" || S.snap.app?.tools), box = $(`arr-${kind}`), save = (r) => { look({[kind]: orderText(r, kind)}); renderArrange(); };
    redraw(box, (b) => b.append(...rows.map((r, i) => {
      const grip = el("button", {class: "q-grip", type: "button", "data-fk": `g|${r.name}`, title: "끌어서 순서 바꾸기 (위아래 화살표로도 돼요)", "aria-label": `${NAMED[r.name]}, ${rows.length}개 중 ${i + 1}번째. 위아래 화살표로 순서 바꾸기`}), eye = el("button", {class: "icon-btn eye", type: "button", "data-fk": `e|${r.name}`, "aria-pressed": String(!r.off), "aria-label": `${NAMED[r.name]} 보이기`, title: r.off ? "누르면 보여요" : "누르면 숨겨요"}); grip.innerHTML = GRIP; eye.innerHTML = EYE[r.off ? 0 : 1];
      eye.addEventListener("click", () => { if (kind === "tabs" && !r.off && rows.filter((x) => !x.off).length < 2) return toast("탭은 하나는 보여야 해요."); save(rows.map((x) => x === r ? {...x, off: !x.off} : x)); });
      grip.addEventListener("keydown", (e) => { const d = {ArrowUp: -1, ArrowDown: 1}[e.key]; if (!d || !rows[i + d]) return; e.preventDefault(); const n = [...rows]; n.splice(i, 1); n.splice(i + d, 0, r); save(n); });
      const li = el("li", {class: r.off ? "off" : "", "data-name": r.name}, grip, el("span", {class: "arr-name", text: NAMED[r.name]}), eye); grip.addEventListener("pointerdown", (e) => dragArrange(e, li, (names) => save(names.map((n) => rows.find((x) => x.name === n))))); return li;
    })));
  }
  for (const b of document.querySelectorAll("[data-side]")) { const on = b.dataset.side === (s.chat_side || "right"); b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); } $("side-note").hidden = s.chat_side !== "off";
  for (const c of document.querySelectorAll("[data-part]")) c.checked = c.dataset.part === "ticker" ? s.ticker !== false : !partOff(c.dataset.part);
}
// 잡은 줄은 손을 따라오고, 옆 줄의 가운데를 넘으면 자리를 바꿈(옆 줄을 옮김: 잡은 줄을 뺐다 넣으면 마우스를 놓침). 놓을 때 한 번만 저장. Esc나 끊김이면 처음 자리로
function dragArrange(e, li, done) {
  if (e.button || S.arr) return; e.preventDefault(); const box = li.parentNode, was = [...box.children], grip = e.currentTarget, a = S.arr = {y: e.clientY}; li.classList.add("lift"); grip.setPointerCapture?.(e.pointerId); grip.focus();
  const put = (y) => { li.style.translate = `0 ${y}px`; }, top = () => li.offsetTop;
  const move = (ev) => {
    let d = ev.clientY - a.y; for (;;) { const up = li.previousElementSibling, down = li.nextElementSibling, h = li.offsetHeight, n = d < 0 && up && -d > (top() - up.offsetTop) / 2 ? up : d > 0 && down && d > (down.offsetTop - top()) / 2 ? down : null; if (!n) break; const t0 = top(), n0 = n.offsetTop; if (n === up) li.after(up); else li.before(down); a.y += top() - t0; d = ev.clientY - a.y; const by = n0 - n.offsetTop; MO.play("drop", () => MO.nudge(n, by)); if (!h) break; }
    const lim = box.getBoundingClientRect(), hi = -top() - 8, lo = box.offsetHeight - top() - li.offsetHeight + 8; put(Math.max(hi, Math.min(lo, d))); if (!lim.height) put(0);
  };
  const end = (ev) => {
    for (const [k, f] of [["pointermove", move], ["pointerup", end], ["pointercancel", end], ["lostpointercapture", end]]) grip.removeEventListener(k, f); document.removeEventListener("keydown", esc, true); if (!S.arr) return; S.arr = null;
    li.classList.remove("lift"); const y = parseFloat(li.style.translate.split(" ")[1]) || 0; li.style.translate = ""; if (ev.type !== "pointerup") { box.replaceChildren(...was); return renderArrange(); }
    MO.play("drop", () => MO.nudge(li, y)); const now = [...box.children]; if (now.some((x, i) => x !== was[i])) { const names = now.map((x) => x.dataset.name); setTimeout(() => done(names), MO.on("drop") ? 220 : 0); }
  };
  const esc = (ev) => { if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); end(ev); } };
  for (const [k, f] of [["pointermove", move], ["pointerup", end], ["pointercancel", end], ["lostpointercapture", end]]) grip.addEventListener(k, f); document.addEventListener("keydown", esc, true);
}
document.addEventListener("click", (e) => { const b = e.target.closest?.("[data-side]"); if (b) { look({chat_side: b.dataset.side}); renderArrange(); } });
document.addEventListener("change", (e) => {
  const k = e.target.dataset?.part; if (!k) return; if (k === "ticker") look({ticker: e.target.checked}); else { const off = String(S.snap.settings.parts_off || "").split(",").filter((x) => x && x !== k); if (!e.target.checked) off.push(k); look({parts_off: off.join()}); } renderArrange();
});
$("side-list").addEventListener("contextmenu", (e) => { if (!e.target.closest(".nav-item") || locked()) return; e.preventDefault(); setView("arrange"); });
const ARRANGE_START = {menu: "", tabs: "", parts_off: "", chat_side: "right"};

// ---- 취향: 포인트 색, 재생 화면 모양, 움직임, 글자 크기. 값이 이상하면 처음 모양으로
const TASTE = {now_shape: ["record", "square", "cover"], motion: ["normal", "off", "more"], title_size: ["m", "s", "l", "xl"], lyric_size: ["m", "s", "l", "xl"], app_icon: ["violet", "pink", "bright"]};      // 맨 앞이 처음 값
const SIZES = {s: 0.85, m: 1, l: 1.2, xl: 1.45};
const LOOK_START = {bg_mode: "default", sky_clock: false, accent: "", now_shape: "record", motion: "normal", title_size: "m", lyric_size: "m", app_icon: "violet", up_split: 0, up_look: "cards", chat_tip: true, own_bar: true, fine: {}, motion_off: "", ...ARRANGE_START};
function taste(key, s = S.snap?.settings || {}) { return TASTE[key].includes(s[key]) ? s[key] : TASTE[key][0]; }
// ---- 세밀하게: 모서리, 줄 간격, 테두리, 빛, 움직임의 빠르기와 튕김, 레코드와 막대. 처음 값과 다른 것만 fine에 적힘. [가장 작은, 가장 큰, 한 칸, 처음]. 범위는 core.py의 FINE과 같음
const FINE = {r: [0, 200, 10, 100], row: [40, 64, 2, 48], bw: [0, 2.5, .5, 1], glow: [0, 150, 10, 100], speed: [.5, 2, .1, 1], spring: [0, 150, 10, 100], turn: [4, 30, 1, 9]};
const FINE_PICK = {vinyl: ["", "accent", "cover"], groove: ["heard", "fine", "wide", "smooth"], bars: ["square", "round", "dots"], nb: ["3", "4", "5"]};      // 맨 앞이 처음. 판 색(vinyl)은 #색도 됨
const fineStart = (k, s = S.snap?.settings || {}) => k === "spring" && taste("motion", s) === "more" ? 150 : FINE[k] ? FINE[k][3] : FINE_PICK[k][0];
function fineOf(s = S.snap?.settings || {}) {
  const f = s.fine && typeof s.fine === "object" ? s.fine : {}, out = {}; for (const [k, [lo, hi]] of Object.entries(FINE)) out[k] = typeof f[k] === "number" && f[k] >= lo && f[k] <= hi ? f[k] : fineStart(k, s);
  for (const [k, all] of Object.entries(FINE_PICK)) out[k] = all.includes(f[k]) || k === "vinyl" && isColor(f[k]) ? f[k] : all[0]; return out;
}
const without = (...ks) => Object.fromEntries(Object.entries(S.snap?.settings?.fine || {}).filter(([k]) => !ks.includes(k)));
const vinylOf = (f, s) => f.vinyl === "accent" ? accentNow(s) || "#a78bfa" : f.vinyl === "cover" ? S.tint || "" : f.vinyl;      // 앨범 색은 커버가 없으면 검정
function applyFine(s = S.look || S.snap?.settings) {
  if (!s) return; const f = fineOf(s), disc = vinylOf(f, s), key = JSON.stringify([f, disc]); if (S.fineKey === key || S.fineKey === undefined && key === JSON.stringify([fineOf({}), ""])) return; S.fineKey = key;
  const root = document.documentElement, st = root.style, put = (k, v, d) => v === d ? st.removeProperty(k) : st.setProperty(k, v);
  put("--r", f.r / 100, 1); put("--bw", `${f.bw}px`, "1px"); root.classList.toggle("lined", f.bw > 1); put("--row", `${f.row}px`, "48px"); put("--sp", f.speed, 1); put("--turn", `${f.turn}s`, "9s"); put("--disc", disc, ""); put("--disc-ink", disc && lum(disc) > .35 ? "#17171d" : "#ffffff", "#ffffff"); root.dataset.bars = f.bars; root.dataset.nb = f.nb;
  $("cover").classList.toggle("dyed", !!disc); press(f.groove, !!disc); MO.tune({sp: f.speed, z: f.spring, r: f.r / 100, heard: f.groove === "heard", deg: 360 / f.turn}); if (S.glowK !== f.glow) { S.glowK = f.glow; spreadGlow(); } S.fitKey = S.autoKey = ""; fitNow();
}
function applyTaste() {
  document.documentElement.dataset.motion = taste("motion"); $("main").dataset.shape = taste("now_shape"); MO.look();
  const v = $("view-now").style, ls = SIZES[taste("lyric_size")]; v.setProperty("--ls", ls); $("view-lyrics").style.setProperty("--ls", ls); if (S.ls !== ls) { S.ls = ls; S.autoKey = ""; fitLyrics(); }
}
function renderTaste(s) {
  const kind = s.accent === "cover" ? "cover" : isColor(s.accent) ? "color" : "";
  for (const b of document.querySelectorAll(".seg button[data-set],.icons button")) { const on = b.dataset.v === (b.dataset.set === "accent" ? kind : taste(b.dataset.set, s)); b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }
  const pic = taste("app_icon", s); if (S.logo !== pic) { S.logo = pic; for (const x of document.querySelectorAll(".logo")) x.replaceChildren(document.querySelector(`.icons [data-v="${pic}"] svg`).cloneNode(true)); }
  $("accent-row").hidden = kind !== "color"; $("accent-note").hidden = kind !== "cover";
  if (kind === "color") renderSwatches("accent-row", POINTS, s.accent, "포인트 색", (c) => ({accent: c}));
}

const COLORS = [["#14141c", "검정"], ["#1b2a41", "남색"], ["#1f3a2e", "초록"], ["#3a1f2b", "와인"], ["#3b2f5c", "보라"], ["#f7dfe7", "분홍"], ["#dfeaf6", "하늘"], ["#f3efe4", "크림"]];
const POINTS = [["#f472b6", "분홍"], ["#f87171", "빨강"], ["#fb923c", "주황"], ["#facc15", "노랑"], ["#4ade80", "초록"], ["#2dd4bf", "청록"], ["#38bdf8", "하늘"], ["#6d8bff", "파랑"]];
const PICKED = {};                                                                  // 색 고르는 칸마다 '직접 고르기'
function renderSwatches(id, colors, now, name, changes) {                          // changes(색): 저장할 설정
  const box = $(id); now = (now || "").toLowerCase();
  if (!PICKED[id]) {
    const inp = PICKED[id] = el("input", {type: "color", "aria-label": `${name} 직접 고르기`}); let wait = 0;
    inp.addEventListener("input", () => { const c = inp.value; applyLook(changes(c)); clearTimeout(wait); wait = setTimeout(() => look(changes(c)), 350); });
    for (const [c, label] of colors) { const b = el("button", {"aria-label": label, title: label, "data-color": c, onclick: () => { clearTimeout(wait); look(changes(c)); }}); b.style.background = c; box.append(b); }
    box.append(el("label", {class: "small"}, inp, "직접 고르기"));
  }
  for (const b of box.querySelectorAll("button")) b.classList.toggle("on", b.dataset.color === now);
  if (now && document.activeElement !== PICKED[id]) PICKED[id].value = now;
}
// 하늘 고르기: 작은 그림은 처음 펼칠 때 한 번만 그림. 시간 따라 바뀌는 동안에는 고른 표시가 없고, 하나를 고르면 거기서 멈춤
function renderSkies(s) {
  const on = s.bg_mode === "sky", box = $("skies"); $("sky-row").hidden = !on; if (!on) return;
  if (!S.skies) { S.skies = SKY.SKIES.map((k) => { const cv = el("canvas", {"aria-hidden": "true"}), b = el("button", {onclick: () => look({bg_mode: "sky", sky: k.id, sky_clock: false})}, cv, k.name); SKY.paint(cv, k, 208, 128, 2, 112); b.dataset.sky = k.id; box.append(b); return b; }); }
  for (const b of S.skies) { const me = !s.sky_clock && b.dataset.sky === SKY.get(s.sky).id; b.classList.toggle("on", me); b.setAttribute("aria-pressed", String(me)); }
  $("sky-note").hidden = !s.sky_clock;
}
// 사진이 얼마나 밝은지(밝은 쪽 5%의 자리): 글씨가 읽히게 어둡게 덮을 만큼을 정함(shadeFor)
function brightOf(im) {
  const c = el("canvas", {width: 32, height: 32}), g = c.getContext("2d"), br = []; g.fillStyle = "#0e0e12"; g.fillRect(0, 0, 32, 32); g.drawImage(im, 0, 0, 32, 32); const px = g.getImageData(0, 0, 32, 32).data;
  for (let i = 0; i < px.length; i += 4) br.push(0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]);
  return br.sort((a, b) => a - b)[Math.floor(br.length * 0.95)];
}
async function useImage(file) {
  if (!file) return;
  try {
    const url = await new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(f.result); f.onerror = no; f.readAsDataURL(file); });
    const im = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
    const k = Math.min(1, 1920 / Math.max(im.naturalWidth, im.naturalHeight));
    const draw = (w, h) => { const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h));
      const g = c.getContext("2d"); g.fillStyle = "#0e0e12"; g.fillRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height); return [c, g]; };
    const bright = brightOf(im);
    const [c] = draw(im.naturalWidth * k, im.naturalHeight * k);
    let blob = null;
    for (const q of [0.86, 0.7, 0.5, 0.3]) { blob = await new Promise((ok) => c.toBlob(ok, "image/jpeg", q)); if (blob && blob.size < 1900000) break; }
    const r = await (await fetch(`/background?shade=${shadeFor(bright).toFixed(2)}`, {method: "POST", headers: {"X-Karly-Key": KEY}, body: blob})).json();
    toast(r.ok ? "배경을 바꿨어요." : r.message);
  } catch { toast("이 사진은 열지 못했어요. JPG나 PNG로 해 주세요."); }
}

// 창 접기: 고른 대로 두되, 가운데 칸이 너무 좁아지면 저절로 접음(고른 값은 그대로 기억)
const SLIM = 480, SIDE_W = 224, SIDE_RAIL = 56, ASIDE_W = 300, ASIDE_RAIL = 44, MAIN_MIN = 440;
function panels(w, wantSide, wantAside) {
  const side = wantSide && w - SIDE_W - ASIDE_RAIL >= MAIN_MIN;
  return {side, aside: wantAside && w - (side ? SIDE_W : SIDE_RAIL) - ASIDE_W >= MAIN_MIN};
}
function wants() { const s = S.snap?.settings || {}; return [s.side_open !== false, s.aside_open !== false && s.chat_side !== "off"]; }
function asideVisible() { const c = document.body.classList; return c.contains("singing") ? !!S.singChat : c.contains("vd-big") ? VD.chat : !!S.panels?.aside || S.peek === "aside"; }      // 노래방 무대에 덮인 채팅은 안 보이는 것
function applyPanels(quiet) {                                                   // quiet: 창 크기가 바뀐 것이라 밀고 당기지 않고 바로
  const w = window.innerWidth, sh = $("shell"), [ws, wa] = wants(), p = S.panels = panels(w, ws, wa);
  if (S.peek && panels(w, ws || S.peek === "side", wa || S.peek === "aside")[S.peek]) S.peek = null;      // 넓어지면 겹쳐 뜬 창은 닫음
  const was = S.paneAt || {}, at = S.paneAt = Object.fromEntries(["side", "aside"].map((n) => [n, n === "aside" && (S.singChat || VD.big && VD.chat) ? "open" : S.peek === n ? "peek" : p[n] ? "open" : "rail"])), turn = quiet ? [] : ["side", "aside"].filter((n) => was[n] && was[n] !== at[n] && [was[n], at[n]].includes("rail"));
  if (quiet) MO.paneStop(); for (const n of turn) MO.paneMark(n, at[n] === "rail" ? was[n] : ""); const out = MO.outs;      // out: 접었지만 아직 밀려 나가는 중인 칸
  for (const n of ["side", "aside"]) for (const [k, on] of [["rail", at[n] === "rail" && !out[n]], ["peek", at[n] === "peek"], ["out", !!out[n]]]) sh.classList.toggle(`${n}-${k}`, on); sh.classList.toggle("dim-out", !S.peek && Object.values(out).includes("peek"));
  const t = p.side || S.peek === "side" ? "메뉴 접기" : "메뉴 펼치기"; $("side-fold").title = t; $("side-fold").setAttribute("aria-label", t);
  if (asideVisible()) { $("rail-chat-dot").hidden = true; const up = [roomNow()].filter((i) => chatSeen() && S.unread[i]); if (up.length) { for (const i of up) delete S.unread[i]; renderRooms(); } }
  renderSlim(); if (S.boxOpen) openShareBox(false); if (S.bell && !asideVisible()) openBell(null); tellLooking(); fitSide(); fitNow(); for (const n of turn) MO.paneGo(n, at[n] !== "rail");
}
// 디스코드 옆 좁은 창(너비 480 밑): 메뉴는 재생바 위에 앞의 네 개와 채팅, '더 보기'. 나머지와 연결 칸은 더 보기 안에. 도구는 직접 앞으로 옮겼을 때만(전에 적어 둔 순서를 새 메뉴가 밀어내지 않게)
const NAV_SHORT = {now: "듣는 곡", pick: "고르기", mine: "기록", library: "폴더", lock: "로그인"};
// 좁은 창에서는 메뉴가 접혀 있어서, 누구와 듣는지를 지금 듣는 곡의 맨 위에 보임. 목록 화면은 줄이 밀리지 않게 그대로 둠. 누르면 나가기와 자세히가 있는 칸
function slimWho() {                                                             // [이름, 아직 안 들어온 사람인지]
  const p = S.snap?.party || {}, t = S.snap?.together; if (!p.role) return [t?.guild_name || S.snap?.rest?.guild_name].filter(Boolean).map((n) => [n, false]);
  return (p.members || []).filter((m) => p.role === "host" || m.user_id !== S.snap.me?.user_id).map((m) => [m.name || "?", m.state === "invited" || m.state === "away"]);
}
function renderSlimLive() {
  const box = $("slim-live"), top = S.live.party || S.live.together || S.live.rest, on = !!top && window.innerWidth < SLIM && S.view === "now" && !locked() && !document.body.classList.contains("vd-big");
  if (box.hidden === on) { box.hidden = !on; fitNow(); } if (!on) return; const who = slimWho(), few = who.slice(0, who.length > 4 ? 3 : 4);
  $("sl-dot").className = top.dot; $("sl-text").textContent = top.text; box.title = top.full; box.setAttribute("aria-label", `${top.full}${who.length ? `, ${who.map((x) => x[0]).join(", ")}` : ""}. 눌러서 버튼 보기`);
  const key = JSON.stringify(who); if (S.slKey === key) return; S.slKey = key; $("sl-who").replaceChildren(...few.map(([n, w]) => el("span", {class: w ? "wait" : "", text: n})), ...(who.length > few.length ? [el("span", {class: "more", text: `+${who.length - few.length}`})] : []));
}
function renderSlim() {
  renderSlimLive(); renderChatOpen(); const box = $("slim-nav"), on = window.innerWidth < SLIM; box.hidden = !on; if (!on) return;
  const names = locked() ? ["lock", "settings"] : ordered("menu").filter((r) => !r.off && (r.name !== "tools" || /tools/.test(S.snap?.settings?.menu || ""))).slice(0, 4).map((r) => r.name), at = S.view === "lyrics" ? "now" : S.view, more = S.peek === "side", over = more || S.peek === "aside";      // 펼친 것이 있으면 그 화면의 버튼은 안 켜짐
  const key = [names, at, more, over].join("|"); if (S.slimKey === key) return; S.slimKey = key;
  const tab = (name, label, svg, x) => { const b = el("button", {type: "button", class: `slim-tab ${x.on ? "on" : ""}`, "data-fk": `slim|${name}`, ...x.attrs}); b.append(svg, el("span", {text: label})); return b; };
  redraw(box, (x) => { for (const n of names) { const from = document.querySelector(`.nav-item[data-view="${n}"]`); x.append(tab(n, NAV_SHORT[n] || NAMED[n] || "설정", from.querySelector("svg").cloneNode(true), {on: !over && at === n, attrs: {"data-view": n, title: NAMED[n] || from.title, "aria-current": at === n ? "page" : undefined}})); }
    x.append(tab("more", "더 보기", lineIcon("M5 7h14M5 12h14M5 17h14"), {on: more || !over && !names.includes(at), attrs: {"data-act": "slim_more", "aria-expanded": String(more), title: "더 보기"}})); });
}
// 좁은 창에서 채팅을 여는 버튼과 안 읽은 수. 듣는 곡 화면은 제목 줄이 없어서 위에 한 줄(top-row)을 비움
function renderChatOpen() {
  const b = $("chat-open"), slim = window.innerWidth < SLIM && !locked() && !document.body.classList.contains("vd-big"), on = slim && S.snap?.settings?.chat_side !== "off", wrap = $("main-wrap"), was = S.slimN || 0;
  if (asideVisible()) S.oldNew = 0; const n = !on || S.peek === "aside" ? 0 : roomList().reduce((x, r) => x + (S.unread[r.id] || 0), 0) || S.oldNew || 0; S.slimN = n;
  b.hidden = !on || S.peek === "aside"; const c = $("chat-open-n"); c.hidden = !n; c.textContent = n > 99 ? "99+" : String(n); b.setAttribute("aria-label", `채팅 열기${n ? `, 새 메시지 ${n}개` : ""}`);
  const row = slim && S.view === "now" && (on || !$("slim-live").hidden), old = wrap.className; wrap.classList.toggle("chat-side", on); wrap.classList.toggle("new", on && n > 0); wrap.classList.toggle("top-row", row); if (wrap.className !== old) fitNow();
  if (n > was) MO.play("badge", () => MO.pop(c, !was));
}
// 디스코드 옆에 붙이기: 되는 컴퓨터에서만 보임. on 붙어 있음, narrow 끌어서 떨어졌지만 아직 좁은 창(더 보기에만 넓은 창으로 가는 버튼)
function renderBeside() {
  const b = S.snap?.app?.beside, on = !!b?.on, narrow = !on && !!b?.narrow; $("more-beside").hidden = !b; $("more-beside-t").textContent = on ? "원래 크기로" : "디스코드 옆에 붙이기"; $("more-beside-s").textContent = on ? "붙어 있어요" : narrow ? "" : "좁은 창으로";
  $("slim-beside").hidden = !on && !narrow; $("slim-beside-t").textContent = on ? "원래 크기로" : "넓은 창으로"; $("slim-again").hidden = !narrow; $("beside-row").hidden = !b; $("beside-btn").textContent = on ? "원래 크기로" : "붙이기";
}
function togglePanel(name) { const was = MO.folding(); turnPanel(name); MO.folded(was); wishNote(); }
function turnPanel(name) {
  const [ws, wa] = wants(), key = `${name}_open`;
  if (S.peek === name) S.peek = null;
  else if (S.panels[name]) { look({[key]: false}); return; }
  else if (panels(window.innerWidth, ws || name === "side", wa || name === "aside")[name]) { S.peek = null; look({[key]: true}); return; }
  else S.peek = name;
  applyPanels();
}
// 가운데 칸 크기(h는 아래 재생바까지) → 어떤 모양으로, 레코드는 얼마나 크게
function nowShape(w, h) { return {narrow: w < 560, slim: w < 300, short: h < 470, tiny: h < 300, low: h < 620, stack: w < 560 && h >= 470}; }
const COVER_MAX = 720;                                                          // 커버만 크게: 그림이 뭉개지지 않을 만큼
function recordSize(stack, w, h, infoH, k = 1, alone = false) { if (alone) return Math.round(Math.max(72, Math.min(COVER_MAX, w, h))); return Math.round(Math.max(72, stack ? Math.min(280, w * 0.8, h - infoH - 16) : Math.min(280 * k, w * 0.42, h))); }
// 레코드를 그리고 남은 높이에 다음 곡을 몇 곡 보일지. 카드 한 줄도 안 들어가면 한 줄짜리로
let UP_LINE = 72;                                                                // 한 곡만 보일 때의 높이: 제목 한 줄과 그 아래 곡 한 줄(72). 낮은 창이면 곡만(44). 제목과 곡을 옆으로 나란히 두지 않음
function upCols(w) { return Math.max(1, Math.min(4, Math.floor((w + 10) / 250))); }
// 다음 곡 한 칸의 높이(틈까지)와 틈, 한 번에 몇 줄까지. 카드와 목록 가운데 고른 것(설정 up_look)
const UP_ROWS = {cards: {step: 74, gap: 10, most: 4}, list: {step: 46, gap: 2, most: 8}};
const upLook = () => (S.snap?.settings?.up_look === "list" ? "list" : "cards"), UP_FOOT = 30;      // UP_FOOT: 다 안 보일 때 아래에 붙는 '전체 보기'
const upRow = () => UP_ROWS[upLook()];
function nextShape(w, free, n, row = UP_ROWS.cards) {
  const cols = row === UP_ROWS.list ? 1 : upCols(w), fit = (more) => Math.min(row.most, Math.floor((free + UP_LINE - 28 - more + row.gap) / row.step)), whole = fit(0), rows = n > whole * cols ? fit(UP_FOOT) : whole;
  return rows < 1 || !n ? {line: true, count: 1, cols: 1} : {line: false, count: Math.min(n, rows * cols), cols: Math.min(cols, Math.max(2, n)), more: n > rows * cols};
}
function grow(w, h) { return Math.round(Math.max(1, Math.min(2, w / 900, h / 680)) * 100) / 100; }            // 큰 창에서 얼마나 키울지
// 창 크기만 보고 정하는 처음 모양. 끄는 선을 옮겼으면 이 모양에서 얼마나 달라졌는지로 정함(fitSplit)
function setShape(m, shape, k) {
  for (const c in shape) m.classList.toggle(c, shape[c]);
  const root = $("view-now").style; root.setProperty("--k", k); root.setProperty("--kc", Math.round((1 + (k - 1) * 0.6) * 100) / 100); m.classList.toggle("big", k > 1);
}
const coverOnly = () => taste("now_shape") === "cover";
// 제목 크기: 고른 크기가 자리에 안 들어가면 들어갈 때까지만 줄임
// 긴 제목은 다 보일 때까지 두 단계 작게(--tt). 마지막 단계는 넷째 줄까지
const TITLE_STEPS = [1, 0.86, 0.74];
function fitTitle(v, room) {
  const h = $("np-title"); let t = SIZES[taste("title_size")];
  for (;;) {
    v.style.setProperty("--ts", t); for (const [i, x] of TITLE_STEPS.entries()) { h.style.setProperty("--tt", x); h.dataset.tt = i + 1; if (h.scrollHeight <= h.clientHeight + 3) break; }
    if (t <= 1 || $("np-info").offsetHeight <= room) return; t = Math.max(1, Math.round((t - 0.1) * 100) / 100);
  }
}
function restOf(v, gap) { let used = 0; for (const c of v.children) if (c.id !== "now-top" && c.id !== "up-next" && c.offsetHeight) used += c.offsetHeight + gap; return used; }      // 가사가 쓰는 높이
// 가사는 자리가 되면 세 줄. 낮은 창에서 레코드가 자리를 다 쓰면 레코드를 5분의 4쯤까지 줄여서 세 줄을 보이고, 그래도 안 되는 아주 작은 창만 한 줄(ly1). size(): 지금 모습의 레코드 크기, 자리가 모자라면 0
function lyLines(m, shape, size) {
  m.classList.remove("ly1"); if (!shape.low || shape.tiny || $("lyrics").hidden) return;
  const three = size(); m.classList.add("ly1"); if (three && three >= size() * 0.76) m.classList.remove("ly1");
}
// 다음 곡까지 놓고도 자리가 남으면 가사를 그만큼(1.4배까지) 크게
const LYRIC_MAX = 1.4;
function lyricGrow(v, k) { S.lk = k; v.style.setProperty("--lk", k); }
function fitAuto(m, v, n, low = Infinity) {
  lyricGrow(v, 1);
  $("up-next").hidden = partOff("next"); const keep = partOff("next") ? 0 : UP_LINE + ((parseFloat(getComputedStyle(v).rowGap) || 0));
  const root = v.style, W = m.clientWidth, H = m.clientHeight + $("player").offsetHeight, shape = nowShape(W, Math.min(H, low)), wide = grow(W, H), k = Math.min(wide, grow(W, Math.min(H, low))), nowW = wide > 1 ? Math.round(900 * wide) : 0;
  m.classList.remove("roomy", "split"); setShape(m, shape, k); root.setProperty("--now-w", nowW ? `${nowW}px` : "none");
  const cs = getComputedStyle(m), w = Math.min(wide > 1 ? 900 * wide : 1e4, W - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)), inner = m.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  const gap = parseFloat(getComputedStyle(v).rowGap) || 0, alone = coverOnly(), least = shape.stack && !alone ? 16 : 0;
  const room = () => { const r = inner - restOf(v, gap) - (keep ? UP_LINE + gap : 0); fitTitle(v, shape.stack ? r * 0.45 : r); return r; };      // 다음 곡 한 줄 자리는 늘 남겨 둠
  lyLines(m, shape, () => { const r = room(), i = $("np-info").offsetHeight; return r < (least ? i + least + 72 : Math.max(72, i)) ? 0 : recordSize(shape.stack, w, r, i, k, alone); });
  const h = room();
  const infoH = $("np-info").offsetHeight, rec = recordSize(shape.stack, w, h, infoH, k, alone);
  root.setProperty("--rec", `${rec}px`);
  const free = h - (shape.stack && !alone ? rec + $("np-info").offsetHeight + 16 : Math.max(rec, $("np-info").offsetHeight)), less = SPLIT_STEPS.find((x) => x < Math.min(H, low));
  if (free < -1 && less) return fitAuto(m, v, n, less);                                      // 자리가 모자라면 잘리지 않게 더 낮은 창의 모양으로(가사 줄, 딱지, 글씨부터 줄임)
  if (free < -1 && !shape.stack) root.setProperty("--rec", `${Math.max(56, Math.min(rec, Math.floor(h)))}px`);          // 가장 작은 창: 레코드라도 조금 더 줄임
  const u = nextShape(w, free, n, upRow()), ly = $("lyrics").offsetHeight, spare = free + UP_LINE - upHeight(u, -1e9) - 12, lk = ly ? Math.floor(Math.min(LYRIC_MAX, 1 + spare / ly) * 50) / 50 : 1; let left = free;
  if (lk >= 1.06) { lyricGrow(v, lk); left -= Math.max(0, $("lyrics").offsetHeight - ly); }
  m.style.setProperty("--pad-t", cs.paddingTop); m.style.setProperty("--pad-b", cs.paddingBottom);
  return {W, H, w, inner, gap, k, rec, u, alone, stack: shape.stack, up: upHeight(u, left)};
}
// ---- 플레이어와 다음 곡 사이의 끄는 선. 정한 높이는 창에 대한 비율(설정 up_split)로 기억하고, 0이면 처음 모양
const UP_MAX = 100, upCards = () => 28 + upRow().step - upRow().gap;            // 카드(목록이면 곡) 한 줄이 다 보이는 높이, 한 번에 그리는 곡 수
function upHeight(u, free) { const h = u.line ? UP_LINE : 28 + Math.ceil(u.count / u.cols) * upRow().step - upRow().gap + (u.more ? UP_FOOT : 0); return h + Math.max(0, free + UP_LINE - h) / 2; }      // 처음 모양에서 선부터 바닥까지(아래 남는 자리도)
function upSnap(px) { return px < (UP_LINE + upCards()) / 2 ? UP_LINE : Math.max(upCards(), Math.round(px)); }          // 카드가 잘려 보이는 높이는 건너뜀
// 다음 곡이 늘어난 만큼 창이 낮아진 것처럼(H) 플레이어를 줄이고, 줄어든 만큼 레코드를 더 크게
const SPLIT_STEPS = [1000, 840, 680, 619, 469, 280];                            // 그래도 자리가 모자라면 이 높이의 모양으로 한 단계씩 더 줄임
function splitShape(a, up, H) {
  const more = up < a.up && H >= a.H ? (a.up - up) / Math.max(1, a.up - UP_LINE) : 0, shape = nowShape(a.W, H);
  const big = shape.stack ? Math.min(360, a.w * 0.8) : Math.min(360 * a.k, a.w * 0.5);
  return {shape, k: Math.min(a.k, grow(a.W, H)), gap: Math.round(12 + Math.max(0, a.gap - 12) * Math.max(0, Math.min(1, (H - 470) / Math.max(1, a.H - 470)))),
    cap: more ? a.rec + Math.max(0, big - a.rec) * more : Math.max(72, a.rec - (a.rec - 80) * Math.max(0, up - a.up) / Math.max(1, a.inner - 90 - a.up)), roomy: more > 0.5 && H >= 620, ...(a.alone ? {cap: Math.max(72, Math.min(COVER_MAX, a.w, a.rec + a.up - up))} : {})};
}
function fitSplit(m, v, a, want, n) {
  lyricGrow(v, 1);
  const ask = upSnap(want * a.inner), root = v.style, info = $("np-info"); m.classList.add("split");
  let up = ask, H = Math.max(280, a.H - Math.max(0, ask - a.up));
  for (;;) {
    const g = splitShape(a, ask, H), stack = g.shape.stack && !a.alone; setShape(m, g.shape, g.k); m.classList.toggle("roomy", g.roomy); root.setProperty("--vg", `${g.gap}px`); root.setProperty("--rec", `${Math.floor(g.cap)}px`);
    lyLines(m, g.shape, () => { const r = a.inner - restOf(v, g.gap) - g.gap - ask, i = info.offsetHeight, s = stack ? i + (parseFloat(getComputedStyle(info.parentNode).rowGap) || 0) : 0; return r < (stack ? 72 + s : Math.max(72, i)) ? 0 : Math.min(g.cap, r - s); });
    fitTitle(v, stack ? (a.inner - ask) * 0.4 : Math.max(72, a.inner - ask - restOf(v, g.gap) - g.gap));
    const infoH = info.offsetHeight, side = stack ? infoH + (parseFloat(getComputedStyle(info.parentNode).rowGap) || 0) : 0, need = stack ? 72 + side : Math.max(72, infoH);
    const room = a.inner - restOf(v, g.gap) - g.gap; up = ask;
    const low = SPLIT_STEPS.find((h) => h < H);
    if (low && room - up < Math.max(need, side + g.cap * 0.8)) { H = low; continue; }                     // 레코드가 갑자기 작아졌다 커지지 않게 미리 줄임
    if (room - up < need) {
      up = room - need < upCards() ? UP_LINE : Math.floor(room - need);                                             // 제목과 가사가 밀려나기 전에 멈춤
    }
    root.setProperty("--rec", `${Math.floor(Math.max(72, Math.min(g.cap, room - up - side)))}px`); root.setProperty("--up-h", `${up}px`); break;
  }
  if (up === UP_LINE && ask > UP_LINE) return fitSplit(m, v, a, UP_LINE / a.inner, n);                       // 더 보일 자리가 없는 창이면 플레이어도 줄이지 않음
  const line = up === UP_LINE; drawNext(line, line ? 1 : Math.min(n, UP_MAX), line || upRow() === UP_ROWS.list ? 1 : Math.min(upCols(a.w), Math.max(2, n)));
  return up;
}
function fitNow() {
  const m = $("main"); if (typeof VD === "undefined") return; vdFit(); if (S.view !== "now" || watching() || !m.clientWidth) { m.classList.remove("short", "tiny", "low", "stack", "slim", "roomy", "split", "ly1"); S.fitKey = ""; m.classList.toggle("narrow", m.clientWidth < 560); return; }
  UP_LINE = m.clientHeight >= 420 ? 72 : 44;
  const v = $("view-now"), n = S.snap && !partOff("next") ? (theirSongs().length || nextUp(S.snap).length) + sugNow(S.snap).length : 0;
  const want = n ? S.split ?? (S.snap.settings?.up_split || 0) : 0, key = [m.clientWidth, m.clientHeight, $("lyrics").hidden, taste("now_shape"), taste("title_size"), upLook(), S.ls].join();
  // 같은 곡이면 알림이 뜨거나 딱지가 사라져도 크기를 다시 정하지 않음(거절당한 곡을 다시 찾는 동안 커졌다 작아졌다 하지 않게). 글이 늘어 자리가 모자랄 때만 다시
  const info = $("np-info"), song = [key, want, S.songId, $("np-title").textContent, S.snap?.player.speed].join(), all = `${song},${Math.min(n, 16)}`;
  if (S.fitKey === all && S.drawn && info.offsetHeight <= S.infoH) { const [line, cols] = S.drawn; drawNext(line, line ? 1 : want ? Math.min(n, UP_MAX) : S.auto.u.count, cols); return; }
  if (S.fitKey !== all && S.infoKey !== song || S.fitKey === all) info.style.minHeight = "";
  S.fitKey = all; S.infoKey = song;
  $("up-grip").hidden = !n;
  if (!want || S.autoKey !== `${key},${Math.min(n, 16)}`) { S.auto = fitAuto(m, v, n); S.autoKey = `${key},${Math.min(n, 16)}`; }
  S.up = want ? fitSplit(m, v, S.auto, want, n) : S.auto.up;
  if (!want) drawNext(S.auto.u.line, S.auto.u.count, S.auto.u.cols);
  S.infoH = info.offsetHeight; info.style.minHeight = `${S.infoH}px`;
  $("up-grip").setAttribute("aria-valuenow", String(Math.round(S.up / S.auto.inner * 100)));
  if (S.ls * (S.lk || 1) > 1) fitLyrics(); litGlow(); const nt = $("now-top"); if (nt) nt.classList.toggle("room", nt.scrollHeight <= nt.clientHeight + 1);      // 다 들어가면 레코드 그림자를 자르지 않음
}
function moveSplit(px) { S.split = Math.max(1, Math.min(S.auto.inner, px)) / S.auto.inner; fitNow(); }
async function keepSplit(v = S.up / S.auto.inner) {                              // 놓았을 때 한 번만 저장
  clearTimeout(S.splitT); v = Math.min(1, Math.round(v * 1e4) / 1e4); S.split = null; if (S.snap.settings.up_split === v) return fitNow();
  S.snap.settings.up_split = v; fitNow(); await call("set_look", {changes: {up_split: v}});
}
{ const grip = $("up-grip"); let from = null, frame = 0, y = 0;
  const draw = () => { frame = 0; if (from?.moved) moveSplit(from.up + from.y - y); };
  const end = () => { if (!from) return; const moved = from.moved; if (frame) { cancelAnimationFrame(frame); draw(); } from = null; document.documentElement.classList.remove("dragging"); if (moved) keepSplit(); };
  grip.addEventListener("pointerdown", (e) => { if (e.button || !S.auto) return; clearTimeout(S.splitT); from = {y: e.clientY, up: S.up, moved: false}; y = e.clientY; grip.setPointerCapture(e.pointerId); document.documentElement.classList.add("dragging"); });
  grip.addEventListener("pointermove", (e) => { if (!from) return; y = e.clientY; if (!from.moved && Math.abs(y - from.y) < 3) return; from.moved = true; if (!frame) frame = requestAnimationFrame(draw); });      // 화면을 그릴 때마다 한 번만
  for (const ev of ["pointerup", "pointercancel", "lostpointercapture"]) grip.addEventListener(ev, end);
  grip.addEventListener("dblclick", () => keepSplit(0));
  grip.addEventListener("keydown", (e) => {
    const step = {ArrowUp: 24, ArrowDown: -24, PageUp: 120, PageDown: -120}[e.key]; if (!step && !["Home", "End", "Enter"].includes(e.key)) return; e.preventDefault();
    if (e.key === "Enter") return keepSplit(0);
    const now = S.up; moveSplit(step ? now + step : e.key === "Home" ? S.auto.inner : 1);
    if (step && S.up === now) moveSplit(step > 0 ? Math.max(upCards(), now + step) : 1);                             // 건너뛰는 높이에 걸리면 그 너머로
    clearTimeout(S.splitT); S.splitT = setTimeout(keepSplit, 400); });
}

// 커버 색 번짐: 64x40 그림에 한 번 그려 흐리고, 가장자리는 투명하게, 글씨가 읽히게 어둡게 눌러 둠
// 52로 누르는 것만으로는 새빨간 커버가 덜 눌림(숫자는 작아도 눈에는 밝음). 눈이 보는 밝기가 GLOW_TOP을 넘는 곳만 더 눌러서, 가장 흐린 글(--muted)도 4.5 이상으로 읽히게
const GLOW_TOP = 0.0437, lightOf = (r, g, b) => { const f = (v) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return Math.max(1e-6, 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)); };
function glowPixels(px, w, h) {
  let a = Float32Array.from(px); const at = (x, y) => (Math.min(h - 1, Math.max(0, y)) * w + Math.min(w - 1, Math.max(0, x))) * 4;
  for (let pass = 0; pass < 3; pass++) for (const [dx, dy] of [[1, 0], [0, 1]]) { const b = new Float32Array(a.length);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < 3; c++) { let s = 0; for (let r = -6; r <= 6; r++) s += a[at(x + r * dx, y + r * dy) + c]; b[(y * w + x) * 4 + c] = s / 13; }
    a = b; }
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = (y * w + x) * 4, l = 0.2126 * a[i] + 0.7152 * a[i + 1] + 0.0722 * a[i + 2], k = Math.min(1, 52 / Math.max(1, l)), f = k * Math.min(1, Math.sqrt(GLOW_TOP / lightOf(a[i] * k, a[i + 1] * k, a[i + 2] * k)));
    for (let c = 0; c < 3; c++) px[i + c] = a[i + c] * f; }
}
// 빛의 넓이와 진하기: 100까지는 진하기, 그 위로는 넓게만. 색은 위에서 이미 눌러 두어서 어디까지 번져도 글이 읽힘
function spreadGlow() {
  const d = S.glowPx; if (!d) return; const {width: w, height: h, data: px} = d, k = (S.glowK ?? 100) / 100, wide = Math.max(1, k), deep = Math.min(1, k);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) px[(y * w + x) * 4 + 3] = 255 * deep * Math.max(0, 1 - Math.hypot((x / (w - 1) - 0.42) / (0.62 * wide), (y / (h - 1) - 0.45) / (0.6 * wide))) ** 0.8;
  S.glowAt = ""; if (S.glow) { $("glow").getContext("2d").putImageData(d, 0, 0); litGlow(); }
}
function drawGlow(im) {
  MO.play("song", () => MO.glow()); try { const c = $("glow"), g = c.getContext("2d", {willReadFrequently: true}); g.clearRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height);
    const d = g.getImageData(0, 0, c.width, c.height); setTint(coverTint(d.data)); glowPixels(d.data, c.width, c.height); S.glowPx = d; S.glow = true; spreadGlow(); } catch { S.glow = false; noTint(); }
  showGlow();
}
// 레코드 둘레의 옅은 빛: 그림자가 아니라 이미 있는 그 작은 그림에 같이 칠함(듣는 동안 드는 일이 없음). 레코드의 자리가 바뀌면 다시
function litGlow() {
  const c = $("glow"), d = S.glowPx; if (!d || !S.glow) return; if (S.view !== "now") { if (S.glowAt) { S.glowAt = ""; c.getContext("2d").putImageData(d, 0, 0); } return; } const m = c.getBoundingClientRect(), r = $("cover").parentNode.getBoundingClientRect(), n = $("cover").offsetWidth, at = [m.width, m.height, r.left - m.left, r.top - m.top, n].map(Math.round).join() + S.tint; if (!n || !m.width || S.glowAt === at) return; S.glowAt = at;
  const g = c.getContext("2d"), x = r.left - m.left + n / 2, y = r.top - m.top + n / 2, R = n / 2; g.putImageData(d, 0, 0); if (!isColor(S.tint)) return;
  g.save(); g.scale(c.width / m.width, c.height / m.height); const f = g.createRadialGradient(x, y, R * .8, x, y, R * ($("main").classList.contains("stack") ? 1.18 : 1.4)); const k = Math.min(1, (S.glowK ?? 100) / 100), at2 = (v) => Math.round(v * k).toString(16).padStart(2, "0"); f.addColorStop(0, S.tint + at2(102)); f.addColorStop(.4, S.tint + at2(43)); f.addColorStop(1, S.tint + "00"); g.fillStyle = f; g.fillRect(0, 0, m.width, m.height); g.restore();
}
function showGlow() { const m = S.look?.bg_mode || S.snap?.settings?.bg_mode || "default"; $("glow").hidden = !!watching() && S.view === "now" || !(S.glow && (S.view === "now" || S.view === "lyrics") && m === "default"); litGlow(); }

// 유튜브의 4:3 그림은 위아래 검은 띠가 그려져 있어서 조금 키워 띠를 밖으로 밀어냄
function hasBars(t, w, h) { return t.kind === "web" && /youtu/.test(t.page_url || "") && Math.abs(w / h - 4 / 3) < 0.03; }

// 맨 아래 소식 줄: 새 버전이 나왔으면 그 소식, 아니면 이 버전에서 달라진 것
function tickerLine(snap, dismissed) {
  const u = snap.update || {};
  // 뒤에서 알아서 받는 동안에는 말없이, 다 되면 한 줄로
  if (u.available && !u.required && !dismissed && u.state === "ready" && u.later) return {update: true, items: ["새 업데이트가 준비됐어요. 앱을 껐다 켜면 적용돼요"]};
  if (u.available && !u.required && !dismissed && !u.quiet) return {update: true, items: [u.latest ? `새 버전 ${u.latest} 나왔어요. 지금 쓰는 버전은 ${snap.app.version}이에요.` : "새 버전이 나왔어요."]};
  const news = snap.app?.news || [];
  return snap.settings?.ticker !== false && news.length ? {update: false, items: news, from: `${snap.app.version} 소식`} : null;
}
// 한 줄씩 보여 줌: 글 길이만큼 두었다가 다음 줄로. 길어서 다 안 들어가는 줄은 잠깐 두었다가 천천히 끝까지 밀어 보여 줌.
// 폭은 밀기 바로 전에 잼: 잠금 화면이나 숨은 창에서는 폭이 0이라, 처음에 한 번만 재던 0.2.3은 켜자마자 아주 빨리 지나갔음
const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
const TK = {key: "", items: [], i: 0, t: 0, slide: null}, TK_REST = 2500, TK_PX = 28;      // 줄 앞뒤에서 쉬는 시간, 1초에 미는 거리
const newsStay = (text) => Math.min(20000, Math.max(7000, 3000 + [...text].length * 160));
function setTicker(items, from) {
  const key = items.join("|"); $("tk-from").textContent = from || ""; $("tk-from").hidden = !from; $("tk-view").disabled = !from;
  if (TK.key === key) return; Object.assign(TK, {key, items, i: 0}); newsLine();
}
function newsLine() {
  const text = TK.items[TK.i % TK.items.length] || "", line = $("tk-line"); clearTimeout(TK.t); TK.slide?.cancel(); TK.slide = null;
  line.textContent = text; if (line.animate && slides()) line.animate([{opacity: 0, transform: "translateY(5px)"}, {opacity: 1, transform: "none"}], {duration: 260, easing: "ease-out"});
  TK.t = setTimeout(() => newsSlide(newsStay(text) - TK_REST), TK_REST);
}
function newsSlide(left) {
  const line = $("tk-line"), room = $("tk-view").clientWidth;
  if (!room || document.hidden) { TK.t = setTimeout(() => newsSlide(left), 1000); return; }      // 안 보이는 동안에는 넘기지 않고 기다림
  const over = line.scrollWidth - line.clientWidth;
  if (over > 2 && line.animate && slides()) { const ms = over / TK_PX * 1000; TK.slide = $("tk-line").animate([{textIndent: "0px"}, {textIndent: `${-over}px`}], {duration: ms, fill: "forwards"}); left = Math.max(left, ms + TK_REST); }
  TK.t = setTimeout(newsNext, left);
}
function newsNext() {
  if (document.hidden || !$("tk-view").clientWidth || $("ticker").matches?.(":has(:focus-visible)")) { TK.t = setTimeout(newsNext, 1000); return; }      // 키보드로 고른 동안에도 기다림
  TK.i = (TK.i + 1) % Math.max(1, TK.items.length); if (TK.items.length > 1) newsLine();
}
// 소식 줄을 누르면: 이 버전에서 달라진 것 모두
function openNews() {
  const news = S.snap?.app?.news || []; if (!news.length) return;
  $("news-title").textContent = `${S.snap.app.version}에서 달라진 것`; $("news-list").replaceChildren(...news.map((n) => el("li", {text: n}))); show("news-modal"); $("news-list").scrollTop = 0; $("news-ok").focus();
}

// ---------------- 보기와 창
function setView(v) {
  if (locked() ? v !== "settings" : v === "lock") v = locked() ? "lock" : "now";
  const from = S.view, main = $("main"); if (v !== from) { S.openSong = S.openRow = S.sel = null; (S.tops ||= {})[placeOf(from)] = main.scrollTop; }
  const fly = MO.leave(v, from); S.view = v; S.viewAt = Date.now(); S.scrolled = false; hideMenu(); wishNote();
  const nav = document.querySelector(".nav-item.active"); for (const b of document.querySelectorAll(".nav-item")) b.classList.toggle("active", b.dataset.view === (v === "lyrics" ? "now" : v === "arrange" || v === "fine" ? "settings" : v));
  MO.play("btn", () => MO.navTo(nav));
  for (const sec of document.querySelectorAll(".view")) sec.hidden = sec.id !== `view-${v}`;
  vdView(); if (v !== "now" && VD.big) vdBig(false); vdFit(); vdPut();
  if (v === "library") loadLib(); if (v === "tools") TOOLS.enter(); if (v === "arrange") renderArrange(); if (v === "fine") FINER.draw(true);
  if (v === "queue") { paintSel(); drawLeft(); }
  if (v === "lyrics") { LY.key = ""; lySync(false); $("main").scrollTop = 0; }
  if ((v === "lyrics" || v === "now") && S.snap) renderLyrics();
  if (v === "settings") { if (from !== v && from !== "arrange" && from !== "fine") ACTIONS.set_fresh?.(); showCache(); drawThemes(); }
  if (v === "find") { renderFind(); $("find-input").focus(); $("find-input").select?.(); }
  if (v === "mine") { S.openSinger = null; MINE.full = MINE.seen = ""; renderMine(); loadMine(); }
  if (v === "pick") { renderPick(); call("lib_refresh"); if (S.pickTab === "chart") loadChart(); }          // 디스코드에서 바꾼 것도 보이게 열 때 한 번 새로 받음
  if (S.peek === "side") S.peek = null;
  moodCheck(true); showGlow(); applyPanels(); MO.deck(); if (v !== from) { if (v !== "lyrics") main.scrollTop = S.tops[placeOf(v)] || 0; if (fly) MO.play("cover", () => MO.arrive(fly, v)); MO.play("menu", () => MO.enter(v, from)); }
}
// 보고 있는 화면의 메뉴를 한 번 더 누름: 맨 위로(대기열은 지금 나오는 곡으로). 다시 받거나 닫지 않음. 가수를 열어 둔 내 기록은 전처럼 목록으로 돌아감
function again(v) {
  if (v !== S.view || locked() || v === "mine" && (S.openSinger != null || MINE.full)) return false;
  if (v === "settings" && S.setAt) { ACTIONS.set_home(); return true; } if (v === "find") $("find-input").focus({preventScroll: true}); if (S.peek === "side") { S.peek = null; applyPanels(); } goTop(); return true;
}
function goTop() {
  const m = $("main"), li = S.view === "queue" && (document.querySelector("#queue-now:not([hidden])") || document.querySelector("#queue-list li.current")), y = li?.offsetParent ? li.getBoundingClientRect().top - m.getBoundingClientRect().top + m.scrollTop - 16 : 0; S.scrolled = true;
  const to = Math.max(0, Math.min(y, m.scrollHeight - m.clientHeight)); if (!MO.play("top", () => MO.glideTop(m, to))) m.scrollTop = to;
}
// 메뉴마다(음악 고르기는 탭마다) 보던 자리. 앱을 켜 둔 동안만. 목록이 나중에 오는 화면은 온 다음에 한 번 더(seeAgain)
function placeOf(v) { return v === "pick" ? `pick:${S.pickTab || firstTab()}` : v === "settings" && S.setAt ? `settings:${S.setAt}` : v; }
function seeAgain(v) { const want = S.tops?.[placeOf(v)], m = $("main"); if (S.view === v && want && m.scrollTop < want && Date.now() - S.viewAt < 4000 && !S.scrolled) m.scrollTop = want; }
$("main").addEventListener("wheel", () => { S.scrolled = true; }, {passive: true});
// 목록 아래의 스며드는 끝: 아래에 더 있을 때만
function listEnd() { const m = $("main"), on = !["now", "lock", "lyrics", "tools"].includes(S.view) && m.scrollHeight - m.clientHeight - m.scrollTop > 6; if (S.endOn !== on) { S.endOn = on; $("list-end").classList.toggle("on", on); } }
$("main").addEventListener("scroll", listEnd, {passive: true});
// 오른쪽 창의 세 탭. 채팅은 채팅만, 서버와 친구는 따로
const TABS = ["chat", "servers", "people"];
function setTab(t) {
  if (!TABS.includes(t)) t = "chat"; const was = S.tab, had = dropSheet(); S.tab = t;
  for (const b of document.querySelectorAll(".tab")) { b.classList.toggle("active", b.dataset.tab === t); b.setAttribute("aria-selected", String(b.dataset.tab === t)); }
  if (was !== t || had) { openBell(null); EMO.close(); } if (chatSeen()) delete S.unread[roomNow()];
  renderRooms(); if (t === "servers") barSee([...$("room-bar").children].find((b) => b.dataset.room === roomNow()));
  if (was !== t || had) MO.play("tab", () => MO.page($(pageNow()), had && was === t ? -1 : TABS.indexOf(t) < TABS.indexOf(was) ? -1 : 1));
}
// 비상 칸에 넣은 한 줄을 설정으로
function gateChange(addr, pin, s) {
  addr = addr.trim(); pin = pin.trim();
  if (!addr) return pin ? {pin} : {};
  return {gate_url: addr, pin: pin || (addr === s.gate_url ? s.pin || "" : "")};
}
function setAdv(on) {
  S.advEdit = on; $("adv-edit").hidden = on; $("adv-save").hidden = $("adv-cancel").hidden = !on;
  for (const k of ADV_KEYS) $(`s-${k}`).readOnly = !on;
  if (!on) renderSettings();
}
const sizeText = (n) => n < 1e6 ? `${Math.round(n / 1e3)}KB` : n < 1e9 ? `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)}MB` : `${(n / 1e9).toFixed(1)}GB`;
async function showCache(r) { r = r || await call("cache_info"); if (r.ok) $("cache-size").textContent = `지금 ${sizeText(r.bytes)} 쓰고 있어요`; }
function show(id) { endAsk(); $(id).hidden = false; }
function hide(id) { $(id).hidden = true; }
// 지우거나 신고하기 전에 한 번 묻는 창. there: 아직 있는지, back: 누른 버튼이 다시 그려졌으면 키보드가 돌아갈 곳, go: 할 일
function ask(q) {
  if (S.ask) return; S.ask = {...q, from: document.activeElement};
  $("ask-title").textContent = q.title; $("ask-text").textContent = q.text; $("ask-quote").textContent = q.quote || ""; $("ask-quote").hidden = !q.quote; $("ask-yes").textContent = q.yes;
  $("ask-modal").hidden = false; $("ask-no").focus();
}
function endAsk(yes) {
  const q = S.ask; if (!q) return; S.ask = null; $("ask-modal").hidden = true;
  if (q.from !== document.body) (q.from?.isConnected ? q.from : q.back())?.focus({preventScroll: true});
  if (yes && q.there()) q.go();
}
function checkAsk() { if (S.ask && !S.ask.there()) endAsk(); }
async function loadLib() { const r = await call("library"); S.lib = r.files || []; $("lib-msg").textContent = r.message || `${S.lib.length}곡`; renderLib(); seeAgain("library"); }
// ---- 공유 창: 맨 위에서 고른 하나만 보임(설정 share_way에 기억). 영상을 보는 동안에는 링크와 사람 고르기만
function shareWay() { const w = S.snap?.settings?.share_way; return ["link", "pick"].includes(w) ? w : watching() ? "pick" : "room"; }
const linkName = (t) => t?.page_url ? "링크 복사" : "곡 이름 복사";                        // 내 PC에만 있는 곡은 링크가 없음
function renderShare() {
  const t = cur(), vd = !!watching(), way = shareWay(), src = t && imgSrc(t.cover), img = $("share-img"); if (!t) return hide("share-modal");
  $("share-title").textContent = vd ? "같이 보기" : "음악 공유"; $("share-track").textContent = t.title; $("share-artist").textContent = t.artist || "";
  $("share-cover").style.background = swatch(t); img.hidden = !src; if (src && img.getAttribute("src") !== src) { img.onerror = () => { img.hidden = true; }; img.src = src; }
  $("way-room").hidden = vd; for (const w of ["link", "room", "pick"]) $(`way-${w}-in`).checked = w === way;
  $("way-link-name").textContent = linkName(t); $("way-pick-name").textContent = vd ? "고른 사람과" : "고른 사람하고만"; if (!S.linkT) $("link-go-text").textContent = linkName(t);
  $("share-party-text").textContent = vd ? "초대한 사람의 앱에서 같은 자리가 같이 나와요." : "통화방에는 안 나가고, 초대한 사람에게만 들려요.";
  $("share-link").hidden = $("link-go").hidden = way !== "link"; $("share-together").hidden = $("share-go").hidden = way !== "room"; $("share-party").hidden = way !== "pick";
  renderPartyPick(); renderHear(); showLink(t);
}
// 복사될 글을 그대로 보여 줌(링크 모양을 따로 정한 사람도 있어서 앱에 물어봄)
async function showLink(t) {
  const key = `${t.id}|${t.page_url || ""}|${t.title}`; if (shareWay() !== "link" || S.linkKey === key) return; S.linkKey = key;
  let r; try { r = await call("share_link"); } catch { r = {ok: false}; } if (S.linkKey !== key) return;      // 그 사이 다른 곡으로 넘어감
  $("share-link-text").textContent = r.ok ? r.text : t.page_url || t.title; $("share-link-note").textContent = r.note || "아무 채팅에나 붙여넣으면 돼요. 칼리가 없는 서버에서도 쓸 수 있어요.";
}
function saidLink() {
  const b = $("link-go"), s = $("link-go-text"), put = (x) => { const was = s.textContent; if (was === x) return; s.textContent = x; MO.play("copy", () => MO.relabel(was, b)); };
  clearTimeout(S.linkT); put("복사했어요"); S.linkT = setTimeout(() => { S.linkT = 0; put(linkName(cur())); }, 1700);
}
// 칼리로 틀면 같이 듣게 될 사람. 틀 수 있을 때만 보임: 그때는 칼리와 내가 같은 통화방이라, 칼리가 보낸 통화방 사람이 곧 그 방 사람
function renderHear() {
  const r = S.shareOk && S.snap?.rooms?.on ? roomOf(S.shareOk) : null, all = (r?.people || []).filter((p) => p.voice), on = !!r && sharingAt(r.id), n = all.length;
  $("share-how").hidden = !S.shareOk; $("share-hear").hidden = !r; const key = JSON.stringify([on, all.map((p) => [p.user_id, p.name, p.img]), S.imgGen]); if (!r || S.hearKey === key) return; S.hearKey = key;
  $("share-faces").replaceChildren(...all.slice(0, 4).map((p) => avatar(p))); $("share-faces").hidden = !n;
  $("share-hear-num").textContent = n ? `${n}명이 같이 ${on ? "듣고 있어요" : "듣게 돼요"}` : "지금은 통화방에 나 혼자예요"; $("share-hear-who").textContent = n ? all.map((p) => p.name || "?").join(", ") : "누가 들어오면 바로 같이 들려요.";
}
const sharingAt = (gid) => { const t = S.snap?.together; return !!gid && String(t?.guild_id || "") === gid && ["starting", "queued", "live", "paused"].includes(t.phase); };
// 칼리에게 묻기 전에 이미 아는 까닭
function roomWhy() {
  const s = S.snap; return !s.me?.name ? "로그인하면 쓸 수 있어요. 링크 복사는 지금도 돼요." : s.conn?.state !== "online" ? "칼리에 연결되면 쓸 수 있어요. 링크 복사는 지금도 돼요." : s.party?.role ? "고른 사람과 같이 듣는 중이에요. 끝낸 다음에 통화방에서 틀 수 있어요." : "";
}
// Tab은 창 안에서만 돌고, 닫으면 열 때 있던 자리로
function shareTab(e) {
  const all = [...$("share-modal").querySelectorAll("button,select,input")].filter((x) => !x.disabled && x.offsetParent && (x.type !== "radio" || x.checked)), i = all.indexOf(document.activeElement), to = e.shiftKey ? (i <= 0 ? all.length - 1 : -1) : i < 0 || i === all.length - 1 ? 0 : -1;
  if (to >= 0 && all.length) { e.preventDefault(); all[to].focus(); }
}
// 복사 창의 '다시 복사'를 누르면 잠깐 '복사했어요'로
function saidCopied(again) {
  const s = $("copy-again").firstElementChild, put = (t) => { const old = s.textContent; if (old === t) return; s.textContent = t; MO.play("copy", () => MO.relabel(old)); }; clearTimeout(S.copyT);
  if (!again) { s.textContent = "다시 복사"; MO.play("copy", () => MO.tick()); return; } put("복사했어요"); S.copyT = setTimeout(() => put("다시 복사"), 1700);
}
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch {}
  const ta = el("textarea"); ta.value = text; document.body.append(ta); ta.select();
  const ok = document.execCommand("copy"); ta.remove(); return ok;
}
// 지금 틀 수 있는지 칼리에게 물어보고, 못 틀면 '칼리로 재생'을 끔. 창이 열려 있는 동안 3초마다 다시 봐서 통화방에 들어가면 저절로 켜짐
function canShare(r) { return !!r && r.ok !== false; }                             // null: 옛 접속구라 미리 못 봄. 누르면 그때 확인
async function refreshShareState(quiet) {
  quiet = quiet === true; clearTimeout(S.shareT);
  const n = S.shareN = (S.shareN || 0) + 1, gid = $("share-guild").hidden ? $("share-guild-id").value.trim() : $("share-guild").value;
  const again = (ms) => { S.shareT = setTimeout(() => { if (!$("share-modal").hidden) refreshShareState(true); }, ms); }, put = (ok, how, text, act = "칼리로 재생") => {
    const box = $("share-state"), go = $("share-go"); go.disabled = !ok; if (go.textContent !== act) go.textContent = act; box.className = "share-state" + how; if (box.textContent !== text) box.textContent = text; };      // 같은 말이면 그대로: 화면 읽기가 3초마다 되읽지 않게
  const mine = sharingAt(gid), why = mine ? "지금 이 서버에서 재생하는 중이에요." : roomWhy();
  if (why) { S.shareOk = mine ? gid : ""; put(false, mine ? " ok" : " bad", why, mine ? "재생하는 중" : undefined); renderHear(); return again(1000); }
  if (!quiet) { S.shareOk = ""; put(false, "", gid ? "칼리에게 확인하는 중…" : "서버를 골라 주세요."); renderHear(); }
  if (!gid) return;
  let r; try { r = await call("check_share", {guild_id: gid}); } catch { r = {ok: false, message: "앱이 대답하지 않아요."}; }
  if (n !== S.shareN || $("share-modal").hidden) return;                          // 그 사이 다른 서버를 골랐거나 창을 닫음
  again(3000); S.shareOk = r.ok ? gid : "";
  put(canShare(r), r.ok ? " ok" : r.ok === false ? " bad" : "", r.ok ? `${r.channel_name ? r.channel_name + "에 있어요. " : ""}${r.mine ? "칼리가 내 곡을 이어서 틀고 있어요. 같은 곡이면 그 자리부터 이어받고, 다른 곡이면 그 뒤에 나와요." : r.busy ? "지금 누가 송출 중이라 대기열에 들어가요." : "바로 틀 수 있어요."}` : (r.message || ""), r.ok && r.busy && !r.mine ? "대기열에 넣기" : undefined);
  $("share-kbps").textContent = r.bitrate_k ? `이 방은 ${r.bitrate_k}kbps` : "방 설정"; renderHear();
}

// 빠르게 여러 번 눌러도 누른 만큼 바뀌고, 앱에는 마지막 것만 보냄. 알림의 글은 앱이 받아들인 것
const WANT = {};
async function setMode(k, v, say) {
  const busy = k in WANT; WANT[k] = v; if (busy) return; let r, sent; try { do { sent = WANT[k]; r = await call("set_mode", {[k]: sent}); } while (r.ok && WANT[k] !== sent); } finally { delete WANT[k]; }
  if (r.ok) S.snap[k] = sent; toast(r.ok ? say(sent) : r.message, "", null, k);
}
const ACTIONS = {
  shuffle: () => { MO.Q.mark("mix"); setMode("shuffle", !(WANT.shuffle ?? S.snap.shuffle), (v) => v ? "섞어서 재생해요. 지금 곡 다음부터 섞여요." : "원래 순서로 재생해요."); },
  repeat: () => setMode("repeat", (REPEAT[WANT.repeat ?? S.snap.repeat] || REPEAT.off)[1], (v) => ({off: "반복을 껐어요.", one: "이 곡만 반복해요.", all: "대기열 전체를 반복해요."})[v]),
  more: () => openMore($("more-panel").hidden),
  related_on: async () => { const r = await call("save_settings", {changes: {related: true}}); toast(r.ok === false ? r.message : "대기열이 끝나면 비슷한 곡을 이어서 틀어요."); },
  up_look: (a) => { if (a.dataset.to !== upLook()) { const was = MO.shapes($("up-list")); look({up_look: a.dataset.to}); fitNow(); $("up-list").scrollTop = 0; MO.shaped($("up-list"), was); } },
  outputs: () => openOut($("out-panel").hidden),
  speed_normal: () => pickSpeed(1, 0), more_part: (a) => morePart(a.dataset.part),
  mute: () => { const v = Number($("volume").value); setVol(v > 0 ? 0 : S.volBack || 70); },
  fav: () => { const t = cur(); if (t) return toggleFav(songOf(t)); },
  mp3: async () => { if (S.mp3?.busy) return call("stop_mp3"); const r = await call("save_mp3"); toast(r.message); },
  open_pl: () => { const t = cur(); if (!t) return toast("먼저 곡을 골라 주세요."); openMore(false); openPlModal(songOf(t)); },
  copy_now: () => { const t = cur(); if (!t) return toast("먼저 곡을 골라 주세요."); openMore(false); return copySong(songOf(t)); },
  open_lyrics: () => { openMore(false); setView("lyrics"); $("ly-close").focus({preventScroll: true}); },
  lyric_find: () => { openMore(false); if (!cur()) return; $("lf-title").value = $("lf-artist").value = ""; show("lf-modal"); lyricFind(); },
  lyric_auto: async () => { const r = await call("lyric_auto"); if (!r.ok) return; $("lf-modal").hidden = true; toast("다시 앱이 찾은 가사로 보여 줄게요."); },
  ly_sync: () => lySync($("ly-sync").hidden),
  lyric_sync: async (a) => { const d = Number(a.dataset.ms), r = await call("set_lyric_sync", {ms: d ? (S.snap.lyrics?.offset_ms || 0) + d : 0}); if (!r.ok) toast(r.message); },
  keep_queue: keepQueue,
  clear_queue: async () => { const r = await call("clear_queue"); toast(r.removed ? `${r.removed}곡을 뺐어요.${cur() ? " 지금 곡은 그대로 있어요." : ""}` : "뺄 곡이 없어요."); },
  toggle: () => call("toggle"), next: () => call("next"), prev: () => call("prev"),
  open_share: () => { const t = cur(); if (!t) return toast("먼저 곡을 골라 주세요.");
    clearTimeout(S.linkT); S.linkT = 0; S.linkKey = ""; S.shareFrom = document.activeElement; renderGuilds(); show("share-modal"); renderShare(); refreshShareState(); $(`way-${shareWay()}-in`).focus({preventScroll: true}); },
  party_start: async () => { const users = picked(); if (!users.length) return; const more = S.snap.party?.role === "host", r = await call("party_start", {users}); if (!r.ok) return toast(r.message);
    S.picks.clear(); hide("share-modal"); dropSheet(); if (roomOf("party")) { setTab("chat"); setRoom("party"); } renderRooms(); toast(r.message || (more ? "초대를 더 보냈어요." : watching() ? "초대를 보냈어요. 받으면 같이 봐요." : "초대를 보냈어요. 받으면 같이 들려요.")); },
  party_leave: () => call("party_leave"),
  now_yes: async () => { const r = await call("save_settings", {changes: {now_shown: true}}); toast(r.ok ? "켰어요. 이제 듣는 곡이 친구에게 보여요." : r.message); },
  now_no: async () => { const r = await call("save_settings", {changes: {now_shown: false}}); toast(r.ok ? "안 보여 줄게요. 설정의 친구에게 보이는 것에서 켤 수 있어요." : r.message); },
  copy_link: async () => { const r = await call("share_link"); if (!r.ok) return toast(r.message);
    if (await copyText(r.text) && !$("share-modal").hidden) return saidLink();                  // 공유 창에서는 그 버튼이 바로 대답함. 복사가 막힌 곳이면 글을 보여 주는 창으로
    const again = !$("copied-modal").hidden; $("copied-text").textContent = r.text; $("copied-note").textContent = r.note || "디스코드 채팅창에 붙여넣으면 돼요.";
    hide("share-modal"); show("copied-modal"); saidCopied(again); },
  start_together: async () => { const gid = $("share-guild").hidden ? $("share-guild-id").value.trim() : $("share-guild").value;
    const r = await call("start_together", {guild_id: gid}); if (!r.ok) return toast(r.message); hide("share-modal"); if (S.snap.rooms?.on) setRoom(gid); else setTab("chat"); },
  share_box: () => openShareBox(!S.boxOpen), resend: () => call("resend"), handoff: async () => { const r = await call("handoff"); if (r.message) toast(r.message); }, handoff_this: async () => { const r = await call("handoff", {rest: false}); if (r.message) toast(r.message); },
  rest_take: async () => { const r = await call("rest_take"); if (r.message) toast(r.message); }, rest_end: async () => { const r = await call("rest_end"); if (r.message) toast(r.message); }, rest_keep: () => call("rest_keep"),
  stop_together: () => call("stop_together"),
  leave: (a) => { const keep = $("leave-keep").checked; hide("leave-modal"); call("close_app", {mode: a.dataset.to, keep}); if (a.dataset.to === "quit") toast("앱을 끄는 중이에요."); },
  close_to: async (a) => { const r = await call("save_settings", {changes: {close_to: a.dataset.to}}); if (!r.ok) toast(r.message); },
  yt_route: async (a) => { const r = await call("save_settings", {changes: {yt_route: a.dataset.to}}); if (!r.ok) toast(r.message); },
  chat_sound: async (a) => { const r = await call("save_settings", {changes: {chat_sound: a.dataset.to}}); if (!r.ok) toast(r.message); },
  chime_test: async () => { const r = await call("chime_test"); if (!r.ok) toast(r.message); },
  mini_size: async (a) => { const r = await call("save_settings", {changes: {mini_size: a.dataset.to}}); if (!r.ok) toast(r.message); },
  ask_no: (a, e) => { if (e.detail < 2) endAsk(); },      // 두 번 누르기의 둘째는 이 창을 보고 누른 것이 아님
  ask_yes: (a, e) => { if (e.detail < 2) endAsk(true); },
  connect_undo: async () => { const r = await call("connect_undo"); toast(r.ok ? "전에 쓰던 연결로 되돌렸어요." : r.message); },
  close_modal: () => { const from = !$("share-modal").hidden && $("share-modal").contains(document.activeElement) ? S.shareFrom : null; endAsk(); if (!$("leave-modal").hidden) call("close_app", {mode: "stay"}); document.querySelectorAll(".modal").forEach((m) => (m.hidden = true)); if (from?.isConnected) from.focus({preventScroll: true}); },
  login: async () => { if (Date.now() - (S.loginAt || 0) < 3000) return; S.loginAt = Date.now();   // 빠르게 두 번 누른 건 한 번으로
    $("login-err").textContent = "브라우저에서 디스코드 승인 화면을 열었어요. 승인하고 돌아오세요. 안 보이면 다시 눌러 주세요."; const r = await call("login");
    if (r.reason === "replaced") return;                       // 새로 연 로그인 쪽이 결과를 알려 줌
    $("login-err").textContent = r.ok ? "" : r.message; },
  recheck: async (a) => { a.disabled = true; $("login-err").textContent = "확인하는 중…"; try { const r = await call("recheck"); $("login-err").textContent = r.message || ""; } finally { a.disabled = false; } },
  lock_out: async () => { await call("logout"); },
  save_field: async (a) => { const k = a.dataset.key, r = await call("save_settings", {changes: {[k]: $(`s-${k}`).value}}); if (r.ok) DIRTY.delete(k); toast(r.ok ? "저장했어요." : r.message); },
  adv_edit: () => setAdv(true), adv_cancel: () => setAdv(false),
  adv_save: async () => { const ch = {}; for (const k of ADV_KEYS) ch[k] = $(`s-${k}`).value;
    const r = await call("save_settings", {changes: ch}); if (r.ok) setAdv(false); toast(r.ok ? "저장했어요." : r.message); },
  slim_more: () => togglePanel("side"),
  beside: async () => { const on = !!S.snap.app.beside?.on; openMore(false); if (S.peek) { S.peek = null; applyPanels(); } const r = await call("beside", {on: !on}); if (!r.ok) toast(r.message); },
  beside_off: async () => { S.peek = null; applyPanels(); const r = await call("beside", {on: false}); if (!r.ok) toast(r.message); },
  beside_again: async () => { S.peek = null; applyPanels(); const r = await call("beside", {on: true}); if (!r.ok) toast(r.message); },
  fold_side: () => togglePanel("side"), fold_aside: (b) => (b?.id === "chat-open" && setTab("chat"), S.singChat ? SING.chat(false) : VD.big ? vdChat(false, true) : togglePanel("aside")),
  bg_mode: (a) => { const m = a.dataset.mode, s = S.snap.settings; if (m === "image" && !s.bg_image) return $("bg-file").click();
    look(m === "color" ? {bg_mode: m, bg_color: s.bg_color || COLORS[1][0]} : m === "sky" ? {bg_mode: m, sky: s.sky || SKY.near().id} : {bg_mode: m}); },
  taste: (a) => { const k = a.dataset.set, v = a.dataset.v; look({[k]: k === "accent" && v === "color" ? POINTS[0][0] : v, ...(k === "motion" && v !== "off" ? {fine: without("spring")} : {})}); if (S.view === "fine") FINER.draw(); },
  fine: () => setView("fine"),
  hide_chat_tip: () => { look({chat_tip: false}); toast("설정의 채팅과 링크에서 다시 켤 수 있어요."); },
  late_start: () => { DIRTY.delete("hear_delay_ms"); $("s-hear_delay_ms").value = 200; showLate(); call("save_settings", {changes: {hear_delay_ms: 200}}); },
  fine_start: (a) => FINER.reset(a.dataset.partOf), arrange: () => setView("arrange"), arrange_start: () => { look(ARRANGE_START); renderArrange(); toast("메뉴와 칸을 처음대로 돌렸어요."); },
  look_start: () => { const s = S.snap.settings, was = Object.fromEntries(Object.keys(LOOK_START).map((k) => [k, s[k] ?? LOOK_START[k]])); look(taste("motion") === "off" ? {...LOOK_START, motion: "off"} : LOOK_START); if (S.view === "arrange") renderArrange(); toast("화면을 처음 모양으로 돌렸어요. 저장한 테마와 사진은 남아 있어요.", "되돌리기", () => { look(was); if (S.view === "arrange") renderArrange(); }, "look"); },
  pick_bg: () => $("bg-file").click(), clear_bg: () => call("clear_background"),
  open_news: () => openNews(),
  hide_ticker: () => { if (tickerLine(S.snap, S.updateDismissed)?.update) { S.updateDismissed = true; return renderUpdate(); } look({ticker: false}); toast("설정의 화면, 메뉴와 칸 옮기기에서 다시 켤 수 있어요."); },
  reconnect: async (a) => { a.disabled = true; $("again-text").textContent = "연결하는 중…"; try { const r = await call("recheck"); $("again-text").textContent = r.online ? "연결됐어요." : r.message; } finally { a.disabled = false; } },
  check_gate: async () => { $("gate-check").textContent = "확인 중…"; const r = await call("check_gate"); $("gate-check").textContent = r.message; },
  update_now: async () => { hide("required-modal"); if (!S.snap.update.available && ["newest", "unknown", "failed"].includes(S.snap.update.state)) return askUpdate(); const r = await call("update_now"); if (!r.ok) toast(r.message); },
  update_go: async () => { hide("update-modal"); const r = await call("update_now", {confirmed: true}); if (!r.ok) toast(r.message); },
  open_download: async () => { const r = await call("open_download"); if (!r.ok) toast(r.message); },
  pick_files: async () => { const r = await call("pick", {what: "files"}); if (r.unsupported) return toast("이 창에서는 파일 고르기를 못 해요. 내 음악 폴더를 써 주세요.");
    if (r.paths?.length) { const n = await call("add_files", {files: r.paths}); toast(`${n.value || 0}곡을 넣었어요.`); } },
  tool_now: () => { const t = cur(); openMore(false); if (t?.src) TOOLS.openWith([t.src]); },
  pick_folder: async () => { const r = await call("pick", {what: "folder"}); if (r.paths?.[0]) { $("lib-folder").value = r.paths[0]; ACTIONS.save_folder(); } },
  save_folder: async () => { await call("save_settings", {changes: {music_dir: $("lib-folder").value}}); loadLib(); },
  close_hide: () => { hide("close-modal"); call("close_app", {mode: "hide"}); },
  close_handoff: () => call("close_app", {mode: "handoff"}), close_this: () => call("close_app", {mode: "this"}),
  clear_cache: async (a) => { a.disabled = true; try { const r = await call("clear_cache"); toast(r.ok ? "캐시를 비웠어요." : r.message); if (r.ok) showCache(r); } finally { a.disabled = false; } },
  presence_yes: () => sayPresence(true), presence_no: () => sayPresence(false),
  discord_tip_ok: () => call("save_settings", {changes: {discord_start_told: true}}),
  discord_tip_off: async () => { const r = await call("save_settings", {changes: {discord_start_told: true, discord_start: false}}); toast(r.ok ? "껐어요. 설정에서 다시 켤 수 있어요." : r.message); },
  stop_now: () => { const t = cur(); if (t) { openMore(false); openStop(songOf(t)); } },
  wipe_taste: () => { $("wt-stops").checked = false; $("wt-stops-row").hidden = !S.snap.taste?.stops.length; show("wt-modal"); },
  wipe_taste_yes: async () => { hide("wt-modal"); const r = await call("taste_act", {op: "wipe", stops: $("wt-stops").checked}); Object.assign(TODAY, {day: "", songs: []}); toast(r.ok ? "배운 취향을 지웠어요. 하트와 들은 기록은 그대로예요." : r.message); },
  wipe: () => { const n = lib().pc.favorites.length; $("wipe-favs").hidden = !n; $("wipe-favs").textContent = `이 PC에만 있는 하트 ${n}곡도 없어져요. 디스코드에서도 보이는 곡은 남아요.`; show("wipe-modal"); },
  first_yes: async () => { $("first-yes").disabled = true; const r = await call("agree"); $("first-yes").disabled = false; if (!r.ok) toast(r.message || "다시 눌러 주세요."); },
  first_no: async () => { await call("refuse"); firstPage("first-no"); },
  first_back: async () => { await call("agree_back"); firstPage("first-ask"); },
  first_close: () => call("first_close"),
  first_top: () => { if (!$("first-whole").hidden) { $("first-whole").hidden = true; $("first-parts-list").hidden = $("first-more").hidden = false; } else firstPage("first-ask"); },
  first_parts: async () => {
    const t = await fetch("/ui/parts.txt").then((r) => r.text());
    $("first-parts-list").replaceChildren(...t.trim().split("\n").map((l) => { const [name, lic, what] = l.split("|"); return el("p", {}, el("b", {text: name}), ` · ${lic}`, el("br"), what); }));
    firstPage("first-parts");
  },
  first_whole: async () => { const r = await fetch("/ui/THIRD_PARTY.md"); $("first-whole").textContent = r.ok ? (await r.text()).replace(/\*\*|`/g, "") : "앱을 받은 폴더의 THIRD_PARTY.md에 있어요."; $("first-whole").hidden = false; $("first-parts-list").hidden = $("first-more").hidden = true; },
  wipe_yes: async () => { const r = await call("wipe"); hide("wipe-modal"); toast(r.ok ? "모두 지웠어요. 앱을 닫아요." : "지우지 못했어요."); },
};
document.addEventListener("click", (e) => {
  if (S.boxOpen && e.target.isConnected && !e.target.closest("#live-box, #share-pill")) openShareBox(false);
  if (!e.composedPath?.().some((x) => ["out-panel", "out-btn", "more-out"].includes(x.id))) openOut(false);      // 누른 것이 그새 다시 그려져 사라졌어도
  if (!e.target.closest("#more-panel, #more-btn") && !S.moreDown) openMore(false);      // 배속 막대를 끌다 창 밖에서 놓은 것은 안 닫음
  if (S.bell && !e.target.closest("#bell-panel, .bell")) openBell(null);
  const a = e.target.closest("[data-act]"); if (a) { e.preventDefault(); ACTIONS[a.dataset.act]?.(a, e); return; }
  if (e.target === $("ask-modal")) { if (S.askDown && e.detail < 2) endAsk(); return; }      // 창 안에서 끌다 밖에서 놓은 것은 안 닫음
  const rail = e.target.closest("[data-rail]"); if (rail) { setTab(rail.dataset.rail); togglePanel("aside"); return; }
  if (S.peek && e.target === $("shell")) { S.peek = null; applyPanels(); return; }
  const v = e.target.closest("[data-view]"); if (v?.matches(".slim-tab") && S.peek === "aside") { togglePanel("aside"); if (v.dataset.view === (S.view === "lyrics" ? "now" : S.view)) return; }      // 채팅을 덮어 둔 채 다른 버튼: 채팅을 치우고 그 화면으로
  if (v) { document.querySelectorAll(".modal").forEach((m) => (m.hidden = true)); if (!v.matches(".nav-item") || !again(v.dataset.view)) setView(v.dataset.view); return; }
  if (e.target.closest("#sel-btn, #q-sel-btn")) { if (S.sel) selEnd(); else { selStart(); paintSel(); } return; }
  const sb = e.target.closest("[data-sel]"); if (sb?.closest(".sel-bar")) return void selAct(sb.dataset.sel);
  const lk = e.target.closest("[data-look]"); if (lk) return setCards(lk.dataset.look === "covers");
  const pk = e.target.closest("[data-pick]"); if (pk && pk.dataset.pick === S.pickTab && S.openPl == null && S.openGenre == null) return goTop(); if (pk) { const main = $("main"), was = S.pickTab; (S.tops ||= {})[placeOf("pick")] = main.scrollTop; S.pickTab = pk.dataset.pick; S.openPl = S.openGenre = S.openSong = null; renderPick(); if (S.pickTab === "chart") loadChart(); if (S.pickTab !== was) main.scrollTop = S.tops[placeOf("pick")] || 0; return; }
  const sp = e.target.closest("[data-span]"); if (sp) { S.mineSpan = sp.dataset.span; S.mineYear = 0; MINE.full = ""; S.openSinger = S.openSong = null; renderMine(); loadMine(); return; }
  const t = e.target.closest("[data-tab]"); if (t) setTab(t.dataset.tab);
});
$("seek").addEventListener("input", () => { S.seeking = true; clearTimeout(S.seekT); S.seekT = setTimeout(endSeek, 4000); const t = cur(); if (t) $("t-pos").textContent = fmt($("seek").value / 1000 * t.duration_ms); });
for (const ev of ["pointerup", "pointercancel", "blur"]) (ev === "blur" ? $("seek") : document).addEventListener(ev, () => { if (S.seeking) setTimeout(endSeek, 150); });
$("seek").addEventListener("change", () => { const t = cur(); endSeek(); if (t) { const pos_ms = Math.round($("seek").value / 1000 * t.duration_ms), s = S.snap; if (!s.together && !watching()) { s.player.position_ms = pos_ms; markPos(); } call("seek", {pos_ms}); } });      // 답이 올 때까지 옛 자리로 튀지 않게
document.addEventListener("pointerdown", (e) => { S.moreDown = !!e.target.closest("#more-panel"); S.askDown = e.target === $("ask-modal"); }, true);
$("speed").addEventListener("input", (e) => pickSpeed(Number(e.target.value), 600));
$("speed").addEventListener("change", (e) => pickSpeed(Number(e.target.value), 250));
$("volume").addEventListener("input", () => setVol(Number($("volume").value)));
$("add-form").addEventListener("submit", (e) => { e.preventDefault(); addWeb($("add-input")); });
$("find-form").addEventListener("submit", async (e) => { e.preventDefault(); const q = findText(); if (!isLinks(q)) return goFind(q); clearTimeout(FIND.wait); await addWeb($("find-input")); findNote(); });
$("find-input").addEventListener("input", typedFind);
$("pl-new-form").addEventListener("submit", async (e) => { e.preventDefault(); const where = $("pl-new-where").value, song = S.plSong, title = $("pl-new").value;
  const r = await call("lib_act", {op: "pl_create", where, title}); if (!r.ok) return toast(r.message);
  if (S.plMany) { const many = S.plMany; hide("pl-modal"); return addMany({op: "pl_add", where, pl: r.created}, many, `'${title.trim()}'`); }
  if ((await act("pl_add", {where, pl: r.created, song}, `'${title.trim()}'에 담았어요.`)).ok) hide("pl-modal"); });
$("chat-form").addEventListener("submit", async (e) => { e.preventDefault(); const text = expandEmojis($("chat-input").value, S.snap.chat.emojis); if (!text.trim()) return;
  if (text.length > 500) return toast("너무 길어요. 서버 이모지는 하나가 30자쯤으로 세어져요.");
  const r = await call("send_chat", {text}); if (r.ok) { $("chat-input").value = ""; EMO_OLD.paint(); EMO.close(); oldChat.end(); } else if (r.message) toast(r.message); });
$("pair-form").addEventListener("submit", async (e) => { e.preventDefault(); const r = await call("pair", {code: $("pair-code").value});
  $("login-err").textContent = r.ok ? "" : r.message; });
$("share-ways").addEventListener("change", (e) => { look({share_way: e.target.value}); renderShare(); });
$("share-guild").addEventListener("change", refreshShareState);
$("share-guild-id").addEventListener("change", refreshShareState);
$("lib-filter").addEventListener("input", renderLib);
$("room-bar").addEventListener("keydown", (e) => { const b = [...$("room-bar").children], i = b.indexOf(document.activeElement), d = {ArrowDown: 1, ArrowUp: -1}[e.key]; if (d && i >= 0 && !e.shiftKey) { e.preventDefault(); b[(i + d + b.length) % b.length].focus(); } });
$("aside-tabs").addEventListener("keydown", (e) => { const b = [...document.querySelectorAll(".tab")], i = b.indexOf(document.activeElement), d = {ArrowRight: 1, ArrowLeft: -1}[e.key]; if (d && i >= 0) { e.preventDefault(); const to = b[(i + d + b.length) % b.length]; to.focus(); setTab(to.dataset.tab); } });
for (const id of ["fr-list", "sh-list"]) $(id).addEventListener("keydown", (e) => { const b = [...$(id).querySelectorAll("button")], i = b.indexOf(document.activeElement), d = {ArrowDown: 1, ArrowUp: -1}[e.key]; if (d && i >= 0) { e.preventDefault(); b[i + d]?.focus(); } });
document.addEventListener("keydown", (e) => {
  if (S.ask) {
    if (e.key === "Escape") { e.preventDefault(); return endAsk(); }
    if (e.key === "Tab") { e.preventDefault(); return $(document.activeElement === $("ask-no") ? "ask-yes" : "ask-no").focus(); }
    if (e.key === "Enter" && e.repeat) return e.preventDefault();      // 누르고 있던 Enter로 답이 되지 않게
  }
  if (e.key === " " && (document.activeElement.type === "range" || !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) && !document.activeElement.closest(".chat-log button, .ew, .eb, .replying, .to-end, #ask-modal, #share-modal, .past-btn")) { e.preventDefault(); call("toggle"); }
  if ((e.key === "Tab" || e.code === "Tab") && !S.ask && !$("share-modal").hidden) return shareTab(e);
  if (e.key === "Escape" && S.pop) return closePop(true);
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName), modal = [...document.querySelectorAll(".modal")].some((m) => !m.hidden);
  if ((e.ctrlKey || e.metaKey) && e.altKey && !e.shiftKey && e.code === "Digit0") { e.preventDefault(); if (!e.repeat && S.snap?.settings) ACTIONS.look_start(); return; }      // 글씨도 버튼도 안 보일 때 돌아오는 길
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && (e.code === "KeyA" || e.key === "a") && !typing && selOn()) { e.preventDefault(); if (!modal && !e.repeat) selAll(); return; }      // 한글 자판이어도 되게 code로
  if (delKey(e) && !e.repeat && !modal && !S.bell && !S.boxOpen && !S.pop && !S.peek && !EMO.W && !MENU.box && ["more-panel", "out-panel"].every((id) => $(id).hidden) && (!typing || /^(range|checkbox|radio)$/.test(document.activeElement.type)) && !document.activeElement.isContentEditable && (S.sel ? selOn() : S.openRow)) { e.preventDefault(); return pressDrop(); }
  if (e.key === "Escape" && S.sel && !modal && !typing && !S.bell && !S.boxOpen && ["more-panel", "out-panel"].every((id) => $(id).hidden)) return selEnd();      // 떠 있는 칸이 있으면 그것부터 닫고, 다음 Esc에
  if (e.key === "Escape" && S.sheet && asideVisible() && !modal && !S.bell && ["more-panel", "out-panel"].every((id) => $(id).hidden)) { if ($("sh-q").value && document.activeElement === $("sh-q")) { $("sh-q").value = ""; return renderSheet(); } return closeSheet(); }
  if (e.key === "Escape") { const bell = S.bell && S.roomEls.get(S.bell)?.bell; if (bell) { openBell(null); return bell.focus(); }
    const free = !modal && !typing && !S.boxOpen && ["more-panel", "out-panel"].every((id) => $(id).hidden);      // 열려 있는 것이 없을 때만 가사 화면을 닫음
    if (S.openRow && ![...document.querySelectorAll(".modal")].some((m) => !m.hidden)) openSong(null); EMO.close(); openMore(false); if (!$("out-panel").hidden) { openOut(false); $("out-btn").focus(); } if (S.boxOpen) { openShareBox(false); $("share-pill").focus(); } ACTIONS.close_modal(); if (S.peek) { S.peek = null; applyPanels(); } else if (S.view === "lyrics" && free) { setView("now"); $("lyrics").focus({preventScroll: true}); } else if (S.view === "settings" && S.setAt && !modal && !S.boxOpen && (free || /^(checkbox|range)$/.test(document.activeElement.type))) ACTIONS.set_home(); } });
for (const k of CHECK_KEYS) $(`s-${k}`).addEventListener("change", (e) => call("save_settings", {changes: {[k]: e.target.checked}}));
for (const k of MORE_CHECKS) $(`m-${k}`).addEventListener("change", (e) => call("save_settings", {changes: {[k]: e.target.checked}}));
for (const k of LOOK_CHECKS) $(`s-${k}`).addEventListener("change", (e) => look({[k]: e.target.checked}));
const showLate = () => { $("late-num").textContent = `${(Number($("s-hear_delay_ms").value) / 1000).toFixed(2)}초`; };
$("s-hear_delay_ms").addEventListener("input", () => { DIRTY.add("hear_delay_ms"); showLate(); });
$("s-hear_delay_ms").addEventListener("change", async (e) => { await call("save_settings", {changes: {hear_delay_ms: Number(e.target.value)}}); DIRTY.delete("hear_delay_ms"); });
$("s-fade_s").addEventListener("input", () => { DIRTY.add("fade_s"); showFade(); });
$("s-fade_s").addEventListener("change", async (e) => { await call("save_settings", {changes: {fade_s: Number(e.target.value)}}); DIRTY.delete("fade_s"); });
for (const k of FIELD_KEYS) $(`s-${k}`).addEventListener("input", () => DIRTY.add(k));
$("emg-form").addEventListener("submit", async (e) => { e.preventDefault(); const v = $("emg-input").value; if (!v.trim()) return;
  const r = await call("save_settings", {changes: gateChange(v, "", S.snap.settings)}); if (r.ok) $("emg-input").value = ""; toast(r.ok ? "저장했어요. 칼리에 연결하는 중이에요." : r.message); });
let verTaps = [];
$("version-line").addEventListener("click", () => { verTaps = [...verTaps, Date.now()].filter((t) => Date.now() - t < 3000); if (verTaps.length >= 5) { $("emg").hidden = false; $("emg").scrollIntoView({block: "center"}); $("emg-input").focus(); } });
$("bg-file").addEventListener("change", () => { const f = $("bg-file").files[0]; $("bg-file").value = ""; useImage(f); });
window.addEventListener("resize", () => { EMO.close(); openMore(false); openOut(false); openBell(null); openShareBox(false); applyPanels(true); });
if (window.ResizeObserver) { const ro = new ResizeObserver(() => fitNow()), eo = new ResizeObserver(listEnd); for (const v of [$("main"), ...document.querySelectorAll(".view")]) eo.observe(v); ro.observe($("main")); ro.observe($("np-info")); const lo = new ResizeObserver(() => { if (S.view === "lyrics" && !LY.hold) lyGo(true); }); lo.observe($("ly-box")); lo.observe($("ly-lines"));      // 창이나 글자 크기가 바뀌면 지금 줄을 다시 그 자리로
  const so = new ResizeObserver(() => requestAnimationFrame(fitSide)); so.observe($("side")); so.observe($("side-list")); so.observe($("upd")); so.observe($("conn-card")); }
// 막대의 채운 길이. 값은 여러 곳에서 정하므로 값을 넣는 자리를 한 번 감싸서 빠뜨리지 않게
function dye(i) { const lo = Number(i.min) || 0, hi = Number(i.max) || 100; i.style.setProperty("--p", ((Number(i.value) - lo) / (hi - lo || 1)).toFixed(4)); }
if (typeof HTMLInputElement !== "undefined") { const v = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value"); for (const i of document.querySelectorAll("input[type=range]")) { Object.defineProperty(i, "value", {configurable: true, get() { return v.get.call(this); }, set(x) { v.set.call(this, x); dye(this); }}); i.addEventListener("input", () => dye(i)); dye(i); } }
// 레코드 판: 홈, 곡 사이의 넓은 띠, 안쪽의 매끈한 테, 가장자리, 왼쪽 위에서 오는 빛을 그림 한 장으로 한 번만 구움. 못 구우면 css의 줄무늬 그대로
const PRESSED = {}; let pressed = "";                                                // 구운 그림은 무늬와 색 있음/없음마다 한 장씩만
function press(kind = "heard", dyed = false, n = 720) {
  if (kind === "heard") kind = "fine"; const id = kind + dyed; if (typeof ImageData === "undefined" || pressed === id) return; const disc = $("cover").querySelector(".disc"); if (PRESSED[id]) { pressed = id; document.documentElement.style.setProperty("--vinyl", PRESSED[id]); return; }
  const c = el("canvas", {width: n, height: n}), g = c.getContext("2d"), im = g.createImageData(n, n), px = im.data, h = n / 2, mixc = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t), step = (x, a, b) => Math.max(0, Math.min(1, (x - a) / (b - a)));
  const LIT = [[0, 0], [.04, .05], [.08, .2], [.12, .05], [.17, 0], [.52, 0], [.58, .08], [.64, 0], [1, 0]], light = (t) => { for (let i = 1; i < LIT.length; i++) if (t <= LIT[i][0]) return LIT[i - 1][1] + (LIT[i][1] - LIT[i - 1][1]) * step(t, LIT[i - 1][0], LIT[i][0]); return 0; };
  const D = [17, 17, 21], L = [28, 28, 34], B = [8, 8, 11], step2 = {fine: 2.5, wide: 7}[kind], bands = kind === "smooth" ? [] : [[.788, .804], [.892, .906]];      // 280px 판에서 2.5px(굵은 홈은 7px)마다 한 줄. 매끈한 판은 줄도 띠도 없음
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const dx = x + .5 - h, dy = y + .5 - h, r = Math.hypot(dx, dy) / h; if (r > 1.006 || r < .6) continue; const i = (y * n + x) * 4, cut = step2 ? .5 - .5 * Math.cos(r * 140 / step2 * 2 * Math.PI) : .7, band = Math.max(0, ...bands.map(([a, b]) => Math.min(step(r, a - .004, a), 1 - step(r, b, b + .004))));
    const w = light(((Math.atan2(dx, -dy) / (2 * Math.PI) - 283 / 360) % 1 + 1) % 1) * step(r, .665, .675) * (1 - step(r, .975, .985)), edge = 255 * (1 - step(r, .996, 1.003));
    if (dyed) {                                                                                  // 색 있는 판: 색은 css가 깔고, 여기는 그 위의 그늘과 빛만. 그래서 색을 바꿀 때 다시 안 구움
      let dark = .1 + (r < .715 ? .16 : .3 * (1 - cut)), lit = Math.min(.5, w * 1.5); dark += (.5 - dark) * band; if (r > .98) { const t = step(r, .98, .987), u = step(r, .987, .996); lit = .32 * t * (1 - u); dark = .1 + .5 * u; }
      const all = 1 - (1 - dark) * (1 - lit); px[i] = px[i + 1] = px[i + 2] = 255 * lit / all; px[i + 3] = edge * all; continue;
    }
    let q = mixc(D, L, cut); if (r < .715) q = [13, 13, 17]; q = mixc(q, B, band);
    if (r > .98) q = r < .987 ? mixc(q, [74, 74, 85], step(r, .98, .987)) : mixc([74, 74, 85], [10, 10, 13], step(r, .987, .996));
    for (let k = 0; k < 3; k++) px[i + k] = q[k] + (255 - q[k]) * w; px[i + 3] = edge;
  }
  g.putImageData(im, 0, 0); const u = c.toDataURL(); if (!disc || !/^data:image\/png/.test(u)) return; PRESSED[id] = `url("${u}")`; pressed = id; document.documentElement.style.setProperty("--vinyl", PRESSED[id]); $("cover").classList.add("pressed");      // blob 주소는 앱의 보안 규칙이 막음
}
if (typeof ImageData !== "undefined") try { press(); } catch {}
document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", connect) : connect();      // 뒤의 스크립트(영상, 테마)까지 다 읽힌 뒤에: 첫 소식이 먼저 오면 없는 것을 부름
$("main").addEventListener("scroll", () => $("main").classList.toggle("scrolled", $("main").scrollTop > 2), {passive: true});
