"use strict";
// Karly 화면. 남이 쓴 글(채팅, 곡 이름, 서버 이름)은 모두 textContent로만 넣어요(innerHTML 안 씀).
const KEY = new URLSearchParams(location.search).get("k") || "";
const S = {snap: null, view: "now", tab: "chat", lib: [], seeking: false, updateDismissed: false};
const $ = (id) => document.getElementById(id);

async function call(method, args = {}) {
  const r = await fetch(`/api/${method}`, {method: "POST", headers: {"Content-Type": "application/json", "X-Karly-Key": KEY},
    body: JSON.stringify({args})});
  try { return await r.json(); } catch { return {ok: false}; }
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
function toast(text, label, fn) {      // label, fn: 되돌리기 같은 버튼. 누를 시간을 주려고 더 오래 떠 있음
  if (!text) return; const t = el("div", {class: "toast", text}); if (label) t.append(el("button", {class: "toast-btn", text: label, onclick: () => { t.remove(); fn(); }}));
  $("toasts").append(t); setTimeout(() => t.remove(), label ? 9000 : 4200);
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
  if (kind === "snapshot") { S.snap = data; renderAll(); return; }
  if (!s) return;
  switch (kind) {
    case "tick": { const was = !!s.together; Object.assign(s, {player: data.player, together: data.together, presence: data.presence, today_ms: data.today_ms ?? s.today_ms}); markPos(); renderNavNotes();
      if (was !== !!s.together) { renderTogether(); renderNow(); } else renderProgress(); renderConn(); break; }
    case "queue": Object.assign(s, data); renderQueue(); renderNow(); renderModes(); break;
    case "player": s.player = data; markPos(); renderNow(); renderMore(); break;
    case "mp3": S.mp3 = data; renderMore(); break;
    case "library": { const same = JSON.stringify(data) === JSON.stringify(s.library); s.library = data; if (!same) { renderPick(); renderFind(); } if (S.view === "mine") loadMine(); } renderMore(); if (!$("pl-modal").hidden) renderPlChoices(); break;
    case "lyrics": s.lyrics = data; renderLyrics(); renderMore(); break;
    case "rooms": s.rooms = data; if (!data.on) S.roomAsked.clear(); renderRooms(); break;
    case "room": { const r = roomOf(data.id); if (r) { Object.assign(r, data); renderRooms(); } break; }
    case "room_msg": takeRoomMsg(data); break;
    case "room_set": { const r = roomOf(data.room); if (r) { const by = new Map(data.messages.map((m) => [m.id, m])); r.messages = r.messages.map((m) => by.get(m.id) || m); renderRooms(); } break; }
    case "party": s.party = data; if (!data.role) S.partyShut = false; renderParty(); renderNow(); renderRooms(); renderMore(); renderConn(); break;
    case "together": s.together = data && data.guild_id ? data : null; markPos();   // 끝나면 빈 값이 옴: 있다고 보면 막대가 안 사라짐
      renderTogether(); renderNow(); renderConn(); break;
    case "conn": s.conn = data; renderConn(); break;
    case "access": s.access = data; renderLock(); renderConn(); break;
    case "me": Object.assign(s, data); renderConn(); renderGuilds(); renderSettings(); break;
    case "chat": s.chat = data; renderChat(); renderPeople(); break;
    case "chat_msg": if (!asideVisible()) $("rail-chat-dot").hidden = false; s.chat.messages.push(data); if (s.chat.messages.length > 200) s.chat.messages.shift(); oldChat.came(data); renderChat(); break;
    case "chat_preview": { const m = s.chat.messages.find((x) => x.id === data.id) || roomList().flatMap((r) => r.messages).find((x) => x.id === data.id); if (m) { m.preview = data.preview; renderChat(); renderRooms(); } break; }
    case "bulk": if (S.selBusy) { S.selBusy = `담는 중… ${data.done}/${data.total}`; paintSel(); } break;
    case "covers": gotCovers(data); break;
    case "covers_reset": COVERS.clear(); S.coverAsked.clear(); renderPick(); renderFind(); renderMine(); if (S.view === "library") renderLib(); break;
    case "images": S.imgGen = (S.imgGen || 0) + 1; renderChat(); renderPeople(); renderConn(); renderRooms(); renderInvites(); break;
    case "update": s.update = data; renderUpdate(); break;
    case "outputs": if (!$("out-panel").hidden) loadOut(); break;
    case "bar": s.app.bar = data.on; applyLook(); renderSettings(); break;
    case "settings": { const was = s.settings?.recent_view; s.settings = data; if (was !== data.recent_view) renderPick(); } applyLook(); renderSettings(); renderMore(); renderConn(); renderUpdate(); renderNow(); break;
    case "busy": s.busy = data.text; $("busy-line").textContent = data.text || ""; findNote(); renderNow(); break;
    case "toast": toast(data.text); break;
    case "confirm_update": document.querySelector("#update-modal [data-act=update_go]").textContent = s.together ? "넘기고 바꾸기" : "끝내고 바꾸기"; $("update-text").textContent = !s.together && s.party?.role === "host" ? "지금 고른 사람들과 같이 듣는 중이에요. 바꾸려면 앱을 껐다 켜야 해서, 같이 듣기가 끝나요. 나중에 하려면 메뉴의 버튼을 다시 눌러요." : `지금 ${s.together?.guild_name || "통화방"}에 송출 중이에요. 바꾸려면 앱을 껐다 켜야 해서, 칼리가 이 곡을 이어서 직접 틀어요. 나중에 하려면 메뉴의 버튼을 다시 눌러요.`; show("update-modal"); break;
    case "ask_close": askLeave(); break;
    case "confirm_close": $("close-text").textContent = `지금 ${s.together?.guild_name || "통화방"}에 송출 중이에요. 닫으면 칼리가 이 곡을 이어서 직접 틀어요.`; show("close-modal"); break;
  }
}

// ---------------- 그리기
function renderAll() { markPos(); renderPick(); renderMore(); applyLook(); renderModes(); renderNow(); renderQueue(); renderTogether(); renderConn(); renderChat(); renderPeople(); renderSettings(); renderUpdate(); renderGuilds(); renderRooms(); renderParty(); renderLock(); }
// 지금 들리는 곡. 다른 사람이 만든 같이 듣기를 듣는 동안에는 그 곡
const guest = () => S.snap?.party?.role === "guest";
function cur() { const s = S.snap; return guest() ? s.party.song : s && s.index >= 0 ? s.queue[s.index] : null; }

function renderNow() {
  const t = cur(), s = S.snap;
  $("np-title").textContent = t ? t.title : "곡을 골라 주세요";
  $("np-artist").textContent = t ? [t.artist, t.album].filter(Boolean).join(" · ") || (t.kind === "web" ? "링크로 추가한 곡" : t.kind === "stream" ? "같이 듣는 사람의 PC에 있는 곡" : "내 PC 파일")
                                 : "대기열이나 내 음악 폴더에서 곡을 추가하면 여기서 들을 수 있어요.";
  $("bar-title").textContent = t ? t.title : "곡을 골라 주세요"; $("bar-artist").textContent = t ? t.artist || "" : ""; $("pl-song-btn").setAttribute("aria-label", t ? `지금 듣는 곡 보기: ${t.title}` : "지금 듣는 곡 보기");
  $("cover-label").style.background = $("bar-cover").style.background = t ? swatch(t) : "";
  const ci = $("cover-img"), bi = $("bar-img"), csrc = t && imgSrc(t.cover);
  if (csrc) { if (ci.getAttribute("src") !== csrc) { ci.onerror = () => { ci.hidden = bi.hidden = true; S.glow = false; noTint(); showGlow(); }; ci.onload = () => { for (const i of [ci, bi]) i.classList.toggle("bars", hasBars(t, ci.naturalWidth, ci.naturalHeight)); drawGlow(ci); }; ci.src = bi.src = csrc; ci.hidden = bi.hidden = false; } }
  else { ci.hidden = bi.hidden = true; ci.removeAttribute("src"); bi.removeAttribute("src"); S.glow = false; noTint(); }
  showGlow();
  const b = $("np-badges"); b.replaceChildren();
  if (S.songId !== t?.id) { S.songAt = S.songId === undefined ? 0 : Date.now(); S.songId = t?.id ?? null; }      // 막 바뀐 곡이면 준비한다는 소식이 곧 옴
  const soon = t && !s.together && t.kind === "web" && (s.player.preparing || Date.now() - S.songAt < 600 || (s.player.playing && !t.fmt));
  const later = (text, extra = "") => { if (soon) b.append(el("span", {class: `badge later${extra}`, "aria-hidden": "true", text})); };      // 열고 나면 나올 딱지의 자리를 미리 비워 둠
  if (t) {
    if (t.hires) b.append(el("span", {class: "badge hires", text: "Hi-Res"}));
    if (t.fmt) b.append(el("span", {class: "badge fmt", text: t.fmt})); else later("OPUS · 128kbps");
    const tg = s.together;
    if (tg) b.append(el("span", {class: "badge", text: s.settings.hear_while_sharing ? "통화방과 내 PC에서 재생 중" : "통화방에서 재생 중"}));
    else if (s.player.playing && s.player.fading) b.append(el("span", {class: "badge", text: "앞 곡과 겹치는 중"}));
    else if (s.player.playing) b.append(el("span", {class: "badge", text: s.player.null_output ? "소리 장치가 없어 소리 없이 재생 중" :
      (t.hires && s.player.out_rate && s.player.out_rate < (t.sample_rate || 0) ? `장치가 ${s.player.out_rate / 1000}kHz까지라 바꿔서 재생 중` : t.kind === "stream" ? "같이 듣는 사람이 보내 주는 소리" : (s.player.speed || 1) !== 1 ? "내 PC에서 재생 중" : "원음 그대로 재생 중")}));
    else later((s.player.speed || 1) !== 1 ? "내 PC에서 재생 중" : "원음 그대로 재생 중");
  }
  if (t && (s.player.speed || 1) !== 1) b.append(el("span", {class: "badge fmt", text: `${s.player.speed}배속${s.player.keep_pitch === false ? " · 음정도 같이" : ""}`}));
  if (t && t.skips?.length && s.settings.skip_sponsors) b.append(el("span", {class: "badge extra", text: `광고 구간 ${t.skips.length}곳 건너뜀`}));
  else if (t && s.settings.skip_sponsors) later("광고 구간 1곳 건너뜀", " extra");
  $("np-eyebrow").textContent = s.together ? "칼리로 다 같이 듣는 중" : s.party?.role ? "고른 사람과 같이 듣는 중" : "NOW PLAYING";
  for (const a of ["prev", "next", "shuffle", "repeat"]) document.querySelector(`.controls [data-act=${a}]`).disabled = guest();   // 곡은 만든 사람만 바꿈
  const playing = s.together ? ["live", "starting", "queued"].includes(s.together.phase) : (s.player.playing && !s.player.paused);
  const sounding = !!(s.together ? s.together.phase === "live" : playing); $("cover").classList.toggle("spin", sounding); $("nav-eq").hidden = !t; $("nav-eq").classList.toggle("on", sounding);
  $("play-btn").classList.toggle("preparing", !s.together && !!s.player.preparing);
  $("play-icon").innerHTML = playing ? '<path d="M9 5v14M15 5v14"/>' : '<path d="m7 4 13 8-13 8z"/>';
  $("play-btn").setAttribute("aria-label", playing ? "일시정지" : "재생");
  $("np-note").textContent = $("np-note").title = s.busy || (s.together ? "" : s.player.error) || "";
  $("out-btn").disabled = !s.app?.outputs;
  if (!S.volTouched) $("volume").value = Math.round((s.player.volume ?? 0.7) * 100);
  $("vol-num").textContent = `${$("volume").value}%`;
  $("np-title").title = t ? t.title : "";
  renderProgress(); renderQueueNow();
  renderNext();
}
// 막대를 끌다 제자리에 놓거나 창 밖에서 놓으면 change가 안 옴. 그대로 두면 막대가 멈춘 채라 손을 떼면 늘 풀어 줌
function endSeek() { S.seeking = false; clearTimeout(S.seekT); }
function renderProgress() {
  const s = S.snap, t = cur(); if (!s) return;
  const pos = s.together ? (s.together.played_ms || 0) : (s.player.position_ms || 0);
  const dur = t ? t.duration_ms : 0;
  $("t-pos").textContent = fmt(pos); $("t-dur").textContent = fmt(dur);
  if (!S.seeking) $("seek").value = dur ? Math.min(1000, Math.round(pos / dur * 1000)) : 0;
  $("seek").disabled = !dur || guest();
  renderLyrics();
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
function fitLine(p) { p.style.setProperty("--fit", 1); if (S.ls > 1 && p.scrollWidth > p.clientWidth) p.style.setProperty("--fit", Math.max(1 / S.ls, Math.floor(p.clientWidth / p.scrollWidth * 100) / 100)); }
function fitLyrics() { for (const id of ["ly-prev", "ly-now", "ly-next"]) fitLine($(id)); }
function renderLyrics() {
  const s = S.snap, ly = s?.lyrics, t = cur(), box = $("lyrics"); clearTimeout(S.lyricT);
  const room = lyricRoom(s, t, !box.hidden), show = room === "show" || room === "keep"; if (room !== "late") { clearTimeout(S.lyricLate); S.lyricLate = 0; }
  if (room === "late") { S.lyricLate ||= setTimeout(() => { S.lyricLate = 0; if (lyricRoom(S.snap, cur(), true) === "late") { $("lyrics").hidden = true; fitNow(); } }, 600); return; }
  if (box.hidden === show) { box.hidden = !show; fitNow(); }
  if (!show) return;
  if (room === "keep") { for (const id of ["ly-prev", "ly-now", "ly-next"]) $(id).textContent = ""; return; }
  const pos = songPos() - (ly.offset_ms || 0), i = lyricAt(ly.lines, pos), put = (id, line) => { const x = line ? line[1] || "♪" : ""; if ($(id).textContent !== x) { $(id).textContent = x; fitLine($(id)); } };
  put("ly-prev", ly.lines[i - 1]); put("ly-now", ly.lines[i] || (ly.lines.length ? [0, "♪"] : null)); put("ly-next", ly.lines[i + 1]);
  const playing = s.together ? s.together.phase === "live" : s.player.playing && !s.player.paused, nxt = ly.lines[i + 1];
  const cut = nxt ? (t.skips || []).reduce((n, [a, b]) => a >= pos + (ly.offset_ms || 0) && b <= nxt[0] + (ly.offset_ms || 0) ? n + b - a : n, 0) : 0;      // 그 사이에 건너뛸 구간은 안 기다림
  const wait = nxt ? (nxt[0] - pos - cut) / (s.player.speed || 1) : 1e9;                 // 다음 줄이 곧 나올 때만 그 시각에 한 번 다시 그림
  if (playing && wait < 1100) S.lyricT = setTimeout(renderLyrics, Math.max(20, wait + 10));
}
// ---- 곡 메뉴
const MORE_CHECKS = ["related", "lyrics", "skip_sponsors", "keep_pitch"];
const LYRIC_NOTE = {ok: "앞, 지금, 다음 줄이 보여요", none: "이 곡은 시간이 맞는 가사를 찾지 못했어요", loading: "가사를 찾는 중…", error: "지금은 가사 서비스에 닿지 않아요", off: "앞, 지금, 다음 줄이 보여요"};
function secs(ms) { return `${ms > 0 ? "+" : ""}${Math.round(ms / 100) / 10}초`; }
function renderMore() {
  const s = S.snap; if (!s?.settings) return;
  const v = s.player.speed || 1, ly = s.lyrics || {state: "off"}, t = cur();
  const song = t && songOf(t), fav = !!song && favWhere(song).length > 0; $("fav-btn").disabled = !t || t.kind === "stream"; $("fav-btn").textContent = fav ? "★ 즐겨찾기에 있어요" : "☆ 즐겨찾기에 담기"; $("fav-btn").classList.toggle("on", fav); $("fav-btn").setAttribute("aria-pressed", String(fav));
  $("mp3-btn").hidden = !(s.app?.mp3 && s.settings.mp3 && t && t.kind === "web") && !S.mp3?.busy; $("mp3-btn").textContent = S.mp3?.busy ? `${S.mp3.text} 누르면 그만둬요` : "MP3로 저장"; $("mp3-row").hidden = !s.app?.mp3;
  $("more-btn").classList.toggle("on", v !== 1 || !!s.settings.related);
  for (const k of MORE_CHECKS) $(`m-${k}`).checked = !!s.settings[k];
  $("more-lyrics").textContent = t && s.settings.lyrics ? LYRIC_NOTE[ly.state] || "" : LYRIC_NOTE.off;
  $("more-sync").hidden = !(s.settings.lyrics && ly.state === "ok"); $("sync-num").textContent = `싱크 ${secs(ly.offset_ms || 0)}`;
  showSpeed(S.speedPick ?? v); $("m-keep_pitch").disabled = guest(); if (guest()) $("m-keep_pitch").checked = s.player.keep_pitch !== false;      // 같이 듣기의 빠르기와 음정은 만든 사람이 정함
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
  p.hidden = !on; b.setAttribute("aria-expanded", String(on)); if (on) hang(p, b);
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
  const [name, how] = STAY[S.snap.app?.stay] || STAY.tray; ACTIONS.close_modal(); closeTrays(); openMore(false); openOut(false);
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
function favWhere(song) { const l = lib(); return ["karly", "pc"].filter((w) => (l[w].favorites || []).some((x) => sameSong(x, song))); }
function allLists() { const l = lib(); return [...(l.karly.playlists || []).map((p) => ({...p, where: "karly"})), ...l.pc.playlists.map((p) => ({...p, where: "pc"}))]; }
const LIB_NOTE = {login: "로그인하면 디스코드에서 담아 둔 목록이 여기에도 보여요. 지금 담는 곡은 이 PC에만 남아요.", old: "칼리 쪽을 새로 넣으면 디스코드의 목록이 여기에도 보여요. 지금 담는 곡은 이 PC에만 남아요.",
  offline: "칼리에 연결되지 않아서 마지막으로 본 목록이에요. 틀 수는 있고, 고치는 건 연결된 뒤에 할 수 있어요.", loading: "칼리에게서 목록을 받는 중…", ok: ""};
async function act(op, args, done) { const r = await call("lib_act", {op, ...args}); toast(r.ok ? done : r.message); return r; }
async function playSongs(songs, mode) { const r = await call("lib_play", {songs, mode}); toast(r.ok ? (mode === "queue" ? `${r.added}곡을 대기열에 넣었어요.` : "") + (r.missing ? ` ${r.missing}곡은 파일이 없어졌어요.` : "") : r.message); }
// 곡을 누르면 바로 틀지 않고 그 줄 아래에 할 일을 펼침(한 번에 한 곡). S.openSong은 펼친 줄의 이름이라, 목록이 새로 와도 그대로 펼쳐짐
function onEnter(node, label, fk, fn) {
  for (const [k, v] of Object.entries({role: "button", tabindex: "0", "aria-label": label})) node.setAttribute(k, v);
  node.dataset.fk = fk; node.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.target === node) { e.preventDefault(); fn(); } });      // 스페이스는 어디서나 재생과 멈춤
}
async function toggleFav(song) {
  const on = favWhere(song);
  if (!on.length) { const r = await call("lib_act", {op: "fav_add", song}); return toast(r.ok ? (r.where === "pc" ? "이 PC의 즐겨찾기에 담았어요." : "즐겨찾기에 담았어요. 디스코드에서도 보여요.") : r.message); }
  for (const where of on) { const r = await call("lib_act", {op: "fav_remove", where, song}); if (!r.ok) return toast(r.message); }
  toast("즐겨찾기에서 뺐어요.");
}
async function undoRecent() { toast((await call("lib_undo")).message); }
function openPlModal(song, many) { S.plSong = song; S.plMany = many?.length > 1 ? many : null; $("pl-new").value = ""; renderPlChoices(); show("pl-modal"); }
// 들은 곡의 장르를 직접 옮기는 창. s: 장르 목록의 곡(own이면 이미 직접 옮긴 것), now: 지금 있는 목록
async function moveGenre(s, to, back) {
  const r = await call("lib_act", {op: "genre_move", song: {title: s.title, artist: s.artist, url: s.url}, genre: to}); if (!r.ok) return toast(r.message);
  toast(to ? `'${to}'로 옮겼어요.` : "알아서 나누기로 되돌렸어요.", back === undefined ? "" : "되돌리기", () => moveGenre(s, back));
}
function openGenreModal(s, now) {
  const has = lib().mine.genres.filter((g) => g.name), n = (name) => has.find((g) => g.name === name)?.count || 0, names = [...new Set([...has.map((g) => g.name), ...(lib().mine.names || [])])], was = s.own ? now : "";
  $("genre-song").textContent = [s.title, s.artist].filter(Boolean).join(" · "); const go = (to) => { hide("genre-modal"); moveGenre(s, to, was); };
  $("genre-choices").replaceChildren(...names.map((name) => el("button", {class: "pl-choice" + (name === now ? " on" : ""), disabled: name === now ? "" : null, onclick: () => go(name)}, el("span", {text: name}), el("small", {text: name === now ? "지금" : n(name) ? `${n(name)}곡` : ""}))));
  $("genre-back").hidden = !s.own; $("genre-back").onclick = () => go(""); show("genre-modal");
}
function songActs(row) {
  const {song, key, opts} = row, fav = favWhere(song).length > 0, b = (id, text, cls, fn, more = {}) => el("button", {class: `btn small ${cls}`, text, "data-fk": `${key}|${id}`, onclick: fn, ...more});
  return el("div", {class: "song-acts", role: "group", "aria-label": `${song.title}에 할 일`},
    b("play", "지금 재생하기", "", () => { openSong(null); playSongs([song], "play"); }), b("queue", "대기열에 추가하기", "ghost", () => { openSong(null); playSongs([song], "queue"); }),
    opts.fav === false ? null : b("fav", `${fav ? "★" : "☆"} 즐겨찾기`, "ghost", () => toggleFav(song), {"aria-pressed": String(fav), title: fav ? "누르면 즐겨찾기에서 빼요" : "누르면 즐겨찾기에 담아요"}),
    b("pl", "플레이리스트에 추가하기", "ghost", () => openPlModal(song)), opts.move ? b("move", "장르 옮기기", "ghost", opts.move) : null, opts.remove ? b("remove", "제거", "danger-ghost", opts.remove) : null);
}
function showActs(row, on) { row.li.classList.toggle("open", on); row.main.setAttribute("aria-expanded", String(on)); row.acts?.remove(); row.acts = on ? songActs(row) : null; if (on && row.opts.card) row.li.after(row.acts); else if (on) row.li.append(row.acts); }      // 커버로 볼 때는 그 줄 아래에 넓게
function openSong(row) {
  const was = S.openRow; S.openRow = row; S.openSong = row ? row.key : null;
  if (was) { const held = was.acts?.contains(document.activeElement); showActs(was, false); if (held) was.main.focus({preventScroll: true}); }
  if (row) { showActs(row, true); (row.opts.card ? row.acts : row.li).scrollIntoView?.({block: "nearest"}); }
}
function songRow(s, key, opts) {
  const {title, artist = "", duration_ms = 0, url, path, thumb} = s, song = {title, artist, duration_ms, ...(path ? {path} : {url})};
  const badges = [opts.plays && s.n ? el("span", {class: "plays", text: `${s.n}번`, title: `${s.n}번 들었어요`}) : null, opts.where === "pc" ? el("span", {class: "badge", text: "이 PC에서만"}) : null].filter(Boolean);
  const li = trackRow({...song, thumb}, 0, false, () => {}, badges.length ? el("span", {class: "row-acts"}, ...badges) : null), row = {li, main: li.querySelector(".tl-main"), key, song, opts};
  li.classList.add("song");
  const flip = () => { if (opts.sel && S.sel) return togglePick(li); openSong(S.openRow === row ? null : row); };
  if (opts.sel) { li.dataset.sel = coverKey(s); li.selSong = song; li.prepend(el("span", {class: "sel-tick", "aria-hidden": "true"})); }
  li.addEventListener("click", (e) => { if (opts.sel && !e.target.closest(".song-acts") && (S.sel || e.ctrlKey || e.metaKey || e.shiftKey)) return togglePick(li, e.shiftKey); if (e.detail < 2 && !e.target.closest(".song-acts")) flip(); });      // 두 번 눌러도 펼쳐진 채
  onEnter(row.main, [title, artist, opts.plays && s.n ? `${s.n}번 들음` : ""].filter(Boolean).join(", "), key, flip); row.main.setAttribute("aria-expanded", "false");
  if (opts.at) { const sp = el("span", {class: "ago", title: new Date(opts.at).toLocaleString()}), say = () => { const t = agoText(opts.at, opts.card); if (sp.textContent !== t) sp.textContent = t; }; say(); sp.say = say; li.append(sp); }
  if (S.openSong === key) { S.openRow = row; showActs(row, true); }
  return li;
}
// id: 목록 이름. optsOf(곡): {where, remove, fav, plays}. 같은 곡이 두 번 있어도 줄마다 이름이 다름
function songList(id, songs, empty, optsOf = () => ({})) {
  const seen = {};
  return el("ol", {class: "track-list"}, ...(songs.length ? songs.map((s) => { const k = `${id}|${coverKey(s)}`, n = seen[k] = (seen[k] || 0) + 1; return songRow(s, `${k}|${n}`, optsOf(s)); }) : [el("li", {class: "muted", text: empty})]));
}
// 누르면 열리는 목록 한 줄(플레이리스트, 장르)
function groupRow(fk, title, sub, first, open, extra) {
  const li = trackRow({title, artist: sub, duration_ms: 0, url: first?.url, path: first?.path, thumb: first?.thumb}, 0, false, () => {}, extra); li.classList.add("song");
  li.addEventListener("click", open); onEnter(li.querySelector(".tl-main"), `${title}, ${sub}`, fk, open); return li;
}
function playAll(songs) { return songs.length ? el("div", {class: "row pick-acts"}, el("button", {class: "btn small", text: "모두 재생", onclick: () => playSongs(songs, "play")}), el("button", {class: "btn ghost small", text: "모두 대기열에", onclick: () => playSongs(songs, "queue")})) : null; }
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
function recentLook(on) { const m = $("recent-menu"); if (on === !m.hidden) return; m.hidden = !on; $("recent-btn").setAttribute("aria-expanded", String(on)); if (on) m.querySelector(".on")?.focus(); }
// ---- 최근에서 여러 곡 고르기: 선택 버튼, Ctrl+A(Mac은 Cmd+A), Ctrl나 Shift를 누른 채 누르기. S.sel은 고른 곡의 이름들, 고르는 중이 아니면 null
S.sel = null; S.selAt = ""; S.selBusy = "";
const selRows = () => [...$("pick-body").querySelectorAll("li.song")].filter((li) => li.dataset.sel), selOn = () => S.view === "pick" && S.pickTab === "recent" && !!S.snap && !locked();
const selSongs = () => selRows().filter((li) => S.sel?.has(li.dataset.sel)).map((li) => li.selSong);
function selStart() { if (S.sel) return; if (S.openRow) openSong(null); S.sel = new Set(); S.selAt = ""; }
function selEnd() { if (!S.sel) return; S.sel = null; S.selAt = ""; paintSel(); }
function togglePick(li, range) {
  selStart(); const rows = selRows(), at = rows.findIndex((x) => x.dataset.sel === S.selAt), i = rows.indexOf(li), key = li.dataset.sel;
  if (range && at >= 0) for (const x of rows.slice(Math.min(at, i), Math.max(at, i) + 1)) S.sel.add(x.dataset.sel); else { if (!S.sel.delete(key)) S.sel.add(key); S.selAt = key; }
  paintSel();
}
function selAll() { selStart(); const rows = selRows(), all = rows.every((x) => S.sel.has(x.dataset.sel)); S.sel = new Set(all && rows.length ? [] : rows.map((x) => x.dataset.sel)); paintSel(); }
function paintSel() {
  const on = !!S.sel && selOn(), rows = on ? selRows() : [], bar = $("sel-bar"); $("pick-body").classList.toggle("selecting", on);
  if (on) { const have = new Set(rows.map((x) => x.dataset.sel)); for (const k of [...S.sel]) if (!have.has(k)) S.sel.delete(k); }      // 목록에서 없어진 곡
  for (const li of selRows()) { const mine = on && S.sel.has(li.dataset.sel), m = li.querySelector(".tl-main"); li.classList.toggle("sel", mine); if (on) m.setAttribute("aria-pressed", String(mine)); else m.removeAttribute("aria-pressed"); }
  const n = on ? S.sel.size : 0; bar.hidden = !on; $("sel-btn").textContent = on ? "선택 끝내기" : "선택"; $("sel-btn").setAttribute("aria-pressed", String(on)); $("sel-btn").disabled = !on && !selRows().length;
  if (!on) return;
  $("sel-n").textContent = S.selBusy || (n ? `${n}곡 골랐어요` : "곡을 눌러서 골라요");
  for (const b of bar.querySelectorAll("[data-sel]")) { const k = b.dataset.sel; b.disabled = !!S.selBusy || (k === "all" ? !rows.length : !n); if (k === "all") b.textContent = n && n === rows.length ? "모두 풀기" : "모두 고르기"; if (k === "remove") b.hidden = S.recentFrom === "karly"; }
}
async function dropRecent(songs) {
  const r = await call("lib_bulk", {op: "recent_remove", songs}); if (!r.ok) return toast(r.message);
  toast(songs.length > 1 ? r.message : "최근 목록에서 뺐어요.", "되돌리기", undoRecent); return true;
}
// 고른 곡을 한 번에 담기. 칼리의 목록에는 한 곡씩 천천히 보내므로 몇 곡째인지 보여 줌
async function addMany(args, songs, name) {
  S.selBusy = "담는 중…"; paintSel(); let r;
  try { r = await call("lib_bulk", {...args, songs}); } finally { S.selBusy = ""; paintSel(); }
  toast(r.added ? `${name}: ${r.message}` : r.message); if (r.ok) selEnd();
}
async function selAct(k) {
  if (k === "all") return selAll(); const songs = selSongs(); if (!songs.length || S.selBusy) return;
  if (k === "fav") return addMany({op: "fav_add"}, songs, "즐겨찾기"); if (k === "pl") return openPlModal(songs[0], songs);
  if (k === "remove" && await dropRecent(songs)) selEnd();
}
const PICKS = {
  fav(box, l) {
    const rows = [...(l.karly.favorites || []).map((s) => ({...s, where: "karly"})), ...l.pc.favorites.map((s) => ({...s, where: "pc"}))];
    box.append(playAll(rows) || "", songList("fav", rows, "아직 없어요. 다른 목록에서 곡을 누르거나, 재생 화면의 점 세 개 버튼을 누르면 담을 수 있어요.",
      (s) => ({where: s.where, fav: false, remove: () => act("fav_remove", {where: s.where, song: s}, "즐겨찾기에서 뺐어요.")})));
  },
  pl(box, l) {
    const p = S.openPl && allLists().find((x) => x.where === S.openPl.where && x.id === S.openPl.id);
    if (!p) {
      S.openPl = null; const lists = allLists();
      box.append(newListForm(l), el("ol", {class: "track-list"}, ...(lists.length ? lists.map((x) => groupRow(`pl|${x.where}|${x.id}`, x.title, [`${x.songs.length}곡`, x.desc].filter(Boolean).join(" · "), x.songs[0],
        () => { S.openPl = {where: x.where, id: x.id}; renderPick(); $("main").scrollTop = 0; }, x.where === "pc" ? el("span", {class: "row-acts"}, el("span", {class: "badge", text: "이 PC에서만"})) : null)) : [el("li", {class: "muted", text: "아직 없어요."})]))); return;
    }
    const ref = {where: p.where, pl: p.id}, name = el("input", {type: "text", value: p.title, maxlength: "100", "aria-label": "플레이리스트 이름", "data-fk": "pl-name"});
    box.append(el("div", {class: "row pick-acts"}, backTo(() => { S.openPl = null; }), name,
      el("button", {class: "btn ghost small", text: "이름 저장", onclick: () => act("pl_edit", {...ref, title: name.value}, "이름을 바꿨어요.")}),
      el("button", {class: "btn danger-ghost small", text: "지우기", onclick: () => ask({title: `'${p.title}' 플레이리스트를 지울까요?`, text: `${p.where === "karly" ? "디스코드에서도 없어져요. " : ""}되돌릴 수 없어요.`, yes: "지우기",
        there: () => allLists().some((x) => x.where === p.where && x.id === p.id), back: () => $("pick-body").querySelector(".danger-ghost"), go: () => act("pl_delete", ref, "플레이리스트를 지웠어요.")})})),
      p.desc ? el("p", {class: "muted small", text: p.desc}) : "", playAll(p.songs) || "", songList(`pl|${p.where}|${p.id}`, p.songs, "아직 곡이 없어요.", (s) => ({remove: () => act("pl_remove", {...ref, song: s}, "이 플레이리스트에서 뺐어요.")})));
  },
  recent(box, l) {
    const karly = S.recentFrom === "karly", card = S.snap.settings?.recent_view === "covers", g = (S.snap.guilds || []).find((x) => x.id === l.karly.history_guild), seen = new Set();
    const songs = ((karly ? l.karly.history : l.recent) || []).filter((s) => { const k = coverKey(s); return !seen.has(k) && seen.add(k); });      // 같은 곡은 가장 나중 것 하나만
    const from = (v, text) => el("button", {class: (v === "karly") === karly ? "on" : "", "aria-pressed": String((v === "karly") === karly), text, "data-fk": `from|${v}`, onclick: () => { S.recentFrom = v; S.openSong = null; selEnd(); renderPick(); }});
    box.append(el("div", {class: "seg recent-from", role: "group", "aria-label": "누가 튼 곡"}, from("mine", "내가 들은 곡"), from("karly", "칼리가 튼 곡")));
    if (karly && songs.length) box.append(el("p", {class: "muted small", text: `${g ? g.name : "서버"}에서 튼 곡이에요. 나중에 튼 곡부터 보여요.`}));
    const opts = (s) => ({card, sel: true, at: heardAt(s), ...(karly ? {} : {remove: () => dropRecent([s])})}), id = karly ? "history" : "recent";      // 칼리의 기록은 앱에서 못 지움
    const ol = songList(id, songs, karly ? "아직 없어요. 칼리가 통화방에서 튼 곡이 여기에 보여요." : "아직 없어요. 유튜브 같은 링크 곡을 들으면 여기에 보여요.", opts); box.append(ol); if (!songs.length) return;
    if (card) { ol.classList.add("covers"); const r = S.openRow; if (r?.opts.card) r.li.after(r.acts); return; }
    // 날짜마다 제목. 언제 들었는지 모르는 곡(칼리의 기록에는 시간이 없음)은 제목도 시간도 없이 맨 아래에
    const rows = [...ol.querySelectorAll("li.song")].map((li, i) => ({li, at: heardAt(songs[i])})), known = rows.filter((r) => r.at), rest = rows.filter((r) => !r.at); let day = "";
    ol.replaceChildren();
    for (const r of known) { const d = dayName(r.at); if (d !== day) ol.append(el("li", {class: "list-head", text: d})); day = d; ol.append(r.li); }
    if (known.length && rest.length) ol.append(el("li", {class: "list-head", text: "언제 들었는지 적혀 있지 않은 곡"}));
    ol.append(...rest.map((r) => r.li));
  },
  // 내가 많이 들은 곡
  today(box, l) {
    const top = l.mine.top;
    if (top.length) box.append(el("p", {class: "muted small", text: "많이 들은 곡부터 보여요. 30초 넘게 들으면 한 번으로 세요."}), playAll(top));
    box.append(songList("top", top, "아직 없어요. 유튜브 같은 링크 곡을 30초 넘게 들으면 한 번으로 세고, 많이 들은 곡부터 여기에 보여요.", (s) => ({plays: true, remove: () => act("top_remove", {song: s}, "추천곡에서 뺐어요. 또 들으면 1번부터 다시 세요.")})));
  },
  // 들은 곡을 장르별로 나눈 목록. 아래에는 칼리가 골라 주는 장르
  genre(box, l) {
    const title = (g) => g.name || "아직 모르는 곡", g = S.openGenre != null && l.mine.genres.find((x) => x.name === S.openGenre);
    if (g) {
      box.append(el("div", {class: "row pick-acts"}, backTo(() => { S.openGenre = null; }), el("h3", {class: "pick-h grow", text: title(g)})), g.count > g.songs.length ? el("p", {class: "muted small", text: `${g.count}곡 가운데 많이 들은 ${g.songs.length}곡이에요.`}) : "",
        playAll(g.songs), songList(`genre|${g.name}`, g.songs, "", (s) => ({plays: true, move: () => openGenreModal(s, g.name), remove: () => act("genre_remove", {song: s}, "장르 목록에서 뺐어요.")}))); return;
    }
    S.openGenre = null;
    box.append(el("h3", {class: "pick-h", text: "내가 들은 곡으로 만든 목록"}), el("p", {class: "muted small", text: `장르는 애플의 곡 검색에서 찾고, 곡 이름과 가수만 보내요. 잘못 들어간 곡은 눌러서 옮길 수 있어요.${l.mine.finding ? ` 하나씩 찾는 중이고 ${l.mine.finding}곡 남았어요.` : ""}`}),
      el("ol", {class: "track-list"}, ...(l.mine.genres.length ? l.mine.genres.map((x) => groupRow(`genre|${x.name}`, title(x), `${x.count}곡`, x.songs[0], () => { S.openGenre = x.name; renderPick(); $("main").scrollTop = 0; }))
        : [el("li", {class: "muted", text: "아직 없어요. 링크 곡을 들으면 장르별로 나눠서 여기에 만들어 둬요."})])));
    const names = l.karly.genres || []; if (!names.length) return;
    box.append(el("h3", {class: "pick-h", text: "칼리가 골라 주는 장르"}), el("div", {class: "genres"}, ...names.map((n) => el("button", {class: "genre", text: n, disabled: l.state === "ok" ? null : "", onclick: async () => { toast("칼리가 곡을 고르는 중이에요."); const r = await call("lib_genre", {name: n}); toast(r.ok ? `${n} ${r.added}곡을 넣었어요.` : r.message); }}))));
  },
};
function newListForm(l) {
  const name = el("input", {type: "text", maxlength: "100", placeholder: "새 플레이리스트 이름", "aria-label": "새 플레이리스트 이름", "data-fk": "new-name", oninput: () => { S.newName = name.value; }});
  const where = el("select", {"aria-label": "어디에 둘지", "data-fk": "new-where", onchange: () => { S.newWhere = where.value; }}, ...(l.state === "ok" ? [el("option", {value: "karly", text: "칼리 봇에도"})] : []), el("option", {value: "pc", text: "이 PC에서만"}));
  name.value = S.newName || ""; if (l.state === "ok") where.value = S.newWhere || "karly";
  return el("form", {class: "add-row pick-acts", onsubmit: async (e) => { e.preventDefault(); if ((await act("pl_create", {title: name.value, where: where.value}, "만들었어요.")).ok) { S.newName = ""; const i = $("pick-body").querySelector("[data-fk=new-name]"); if (i) i.value = ""; } }}, name, where, el("button", {class: "btn", type: "submit", text: "만들기", "data-fk": "new-go"}));
}
function renderPick() {
  if (S.view !== "pick" || !S.snap) return;
  const l = lib(), tab = S.pickTab ||= "fav";
  for (const b of document.querySelectorAll("[data-pick]")) b.classList.toggle("on", b.dataset.pick === tab);
  const look = S.snap.settings?.recent_view === "covers" ? "covers" : "list"; $("recent-look").hidden = tab !== "recent"; if (tab !== "recent") recentLook(false);
  for (const b of $("recent-menu").querySelectorAll("[data-look]")) { b.classList.toggle("on", b.dataset.look === look); b.setAttribute("aria-checked", String(b.dataset.look === look)); }
  S.pickDay = dayStart(Date.now()); $("pick-note").textContent = LIB_NOTE[l.state] || ""; if (tab !== "recent") S.sel = null; redraw($("pick-body"), (box) => PICKS[tab](box, l)); paintSel();
}
// 목록을 다시 그려도 펼친 곡, 보던 자리, 쓰던 글과 키보드 자리는 그대로
function redraw(box, draw) {
  const main = $("main"), f = box.contains(document.activeElement) ? document.activeElement : null, fk = f?.dataset.fk, text = f?.tagName === "INPUT" ? [f.value, f.selectionStart, f.selectionEnd] : null;
  const at = S.openRow?.li.isConnected ? S.openRow.li.getBoundingClientRect().top : null, nth = f ? [...box.querySelectorAll("li.song")].indexOf(f.closest(".song-acts") && S.openRow ? S.openRow.li : f.closest("li.song")) : -1;
  S.openRow = null; box.replaceChildren(); draw(box);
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
  $("find-note").textContent = isLinks(findText()) ? S.snap?.busy || "링크예요. Enter나 찾기를 누르면 대기열에 넣어요." : f.state === "busy" ? `'${q}' 찾는 중…` : f.state === "error" ? f.message
    : f.state !== "ok" ? "유튜브와 유튜브 뮤직에서 찾아요. 링크를 붙여넣으면 대기열에 넣을 수 있어요." : f.songs.length ? `'${q}' 검색 결과예요. 곡을 누르면 무엇을 할지 골라요.` : `'${q}'에 맞는 곡이 없어요. 다른 말로 찾아 보세요.`;
}
function renderFind() {
  if (S.view !== "find" || !S.snap) return;
  findNote(); $("find-body").setAttribute("aria-busy", String(FIND.state === "busy"));
  redraw($("find-body"), (box) => { if (FIND.songs.length) box.append(songList("find", FIND.songs, "")); });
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
  Object.assign(f, r.ok ? {state: "ok", songs: r.songs || []} : {state: "error", songs: [], message: r.message || "지금은 찾지 못했어요. 다시 찾기를 눌러 주세요."});
  renderFind(); if (r.ok) $("main").scrollTop = 0;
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
async function loadMine() {
  const span = S.mineSpan ||= "week", n = S.mineN = (S.mineN || 0) + 1; let r = {}; try { r = await call("listened", {span}); } catch {}
  if (n === S.mineN && r.ok) { S.mine = r; renderMine(); }
}
function renderMine() {
  if (S.view !== "mine" || !S.snap) return;
  const span = S.mineSpan ||= "week", r = S.mine?.span === span ? S.mine : null;
  for (const b of document.querySelectorAll("[data-span]")) { b.classList.toggle("on", b.dataset.span === span); b.setAttribute("aria-pressed", String(b.dataset.span === span)); }
  const from = r && DAY(r.from), since = r?.since && DAY(r.since);
  $("mine-note").textContent = !r ? "" : since ? `${since.m}월 ${since.d}일부터 세기 시작했어요. 그 전에 들은 것은 날짜가 없어서 여기에 없어요.` : `${from.m}월 ${from.d}일 ${from.name}요일부터 오늘까지예요.`;
  redraw($("mine-body"), (box) => { if (r) drawMine(box, r); });
}
function drawMine(box, r) {
  const drop = (s) => ({plays: true, remove: () => act("days_remove", {song: s}, "내 기록에서 뺐어요. 들은 시간은 그대로예요.")}), one = S.openSinger && r.singers.find((x) => x.name === S.openSinger);
  if (one) {
    box.append(el("div", {class: "row pick-acts"}, backTo(() => { S.openSinger = null; }, renderMine), el("h3", {class: "pick-h grow", text: one.name})), playAll(one.songs), songList(`mine|${r.span}|${one.name}`, one.songs, "", drop)); return;
  }
  S.openSinger = null; const stat = (v, name) => el("div", {class: "stat"}, el("b", {text: v}), el("span", {text: name}));
  box.append(el("div", {class: "stats"}, stat(listenedText(r.ms), "들은 시간"), stat(`${r.plays}번`, "들은 횟수"), stat(`${r.count}곡`, "들은 곡")));
  if (r.singers.length) box.append(el("h3", {class: "pick-h", text: "많이 들은 가수"}), el("ol", {class: "track-list singers"}, ...r.singers.map((x) => groupRow(`singer|${x.name}`, x.name, `${x.n}번 · ${x.count}곡`, x.songs[0], () => { S.openSinger = x.name; renderMine(); $("main").scrollTop = 0; }))));
  box.append(el("h3", {class: "pick-h", text: "많이 들은 곡"}), playAll(r.songs) || "", songList(`mine|${r.span}`, r.songs, "아직 없어요. 링크 곡을 30초 넘게 들으면 여기에 모여요.", drop),
    el("p", {class: "muted small", text: "30초 넘게 들으면 한 번으로 세요. 내 PC 파일은 시간만 더하고 이름은 안 적어요. 이 기록은 이 PC에만 있고 아무에게도 안 보여요."}));
}
setInterval(() => {      // 보고 있는 동안 '10분 전'이 따라가게. 날짜가 바뀌면 제목까지 새로
  if (S.view !== "pick" || S.pickTab !== "recent" || document.hidden || !S.snap || locked()) return;
  if (S.pickDay !== dayStart(Date.now())) renderPick(); else for (const x of $("pick-body").querySelectorAll(".ago")) x.say();
}, 30000);
setInterval(() => { if (S.view === "mine" && !document.hidden && S.snap && !locked()) loadMine(); }, 60000);      // 보고 있는 동안 들은 시간과 날짜가 따라가게
// 지금 듣는 곡을 플레이리스트에 담는 창
function renderPlChoices() {
  const song = S.plSong; if (!song) return; const l = lib(), file = !!song.path;
  const many = S.plMany; $("pl-song").textContent = many ? `${song.title} 외 ${many.length - 1}곡` : [song.title, song.artist].filter(Boolean).join(" · ");
  const rows = allLists().filter((p) => !file || p.where === "pc"), put = (op, args, name) => act(op, {...args, song}, `${name}에 담았어요.`).then((r) => { if (r.ok) hide("pl-modal"); });
  $("pl-choices").replaceChildren(...rows.map((p) => el("button", {class: "pl-choice", onclick: () => { if (!many) return put("pl_add", {where: p.where, pl: p.id}, `'${p.title}'`); hide("pl-modal"); addMany({op: "pl_add", where: p.where, pl: p.id}, many, `'${p.title}'`); }}, el("span", {text: p.title}), el("small", {text: `${p.songs.length}곡${p.where === "pc" ? " · 이 PC에서만" : ""}`}))),
    ...(l.karly.can_edit_picks && l.state === "ok" && !file && !many ? [el("button", {class: "pl-choice", onclick: () => put("pick_add", {where: "karly"}, "디스코드의 오늘의 추천곡")}, el("span", {text: "디스코드의 오늘의 추천곡"}), el("small", {text: "모두에게 보여요"}))] : []),
    ...(rows.length ? [] : [el("p", {class: "muted small", text: file ? "내 PC 파일은 '이 PC에서만' 플레이리스트에 담을 수 있어요." : "아직 플레이리스트가 없어요. 아래에서 만들어 주세요."})]));
  const w = $("pl-new-where"), only = file || l.state !== "ok"; if (only) w.value = "pc"; else if (w.disabled) w.value = "karly"; w.disabled = only;
}
// ---- 목록의 작은 커버: 화면에 보이는 줄만 물어보고, 오면 끼움. 없으면 색으로 그린 그대로
const COVERS = new Map();                                                          // 곡 → 받아 둔 그림 이름
function coverKey(t) { const u = t.url || (t.page_url && t.kind === "web" ? t.page_url : ""), p = t.path || (t.kind === "file" ? t.src : ""); return u ? ytId(u) || u : p ? `f:${p}` : ""; }
function coverAsk(t) { return {key: coverKey(t), title: "", url: t.url || (t.kind === "web" ? t.page_url : undefined), path: t.path || (t.kind === "file" ? t.src : undefined), thumb: t.thumb}; }
S.coverSeen = new Set(); S.coverAsked = new Set();
const coverEye = window.IntersectionObserver ? new IntersectionObserver((all) => { for (const x of all) if (x.isIntersecting) S.coverSeen.add(x.target); else S.coverSeen.delete(x.target); askCovers(); }, {rootMargin: "150px"}) : null;
function putCover(sw, t, name, failed) {
  const i = el("img", {src: imgSrc(name), alt: ""}); i.onerror = () => { i.remove(); failed?.(); }; i.onload = () => i.classList.toggle("bars", hasBars(t, i.naturalWidth, i.naturalHeight)); sw.append(i);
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
  const li = el("li", {class: active ? "current" : ""});
  const sw = el("span", {class: "sw"}); sw.style.background = swatch(t);
  if (t.cover) putCover(sw, t, t.cover, () => wantCover(sw, t)); else wantCover(sw, t);
  li.append(sw, el("div", {class: "tl-main", onclick: onPlay}, el("span", {class: "tl-title", text: t.title || t.name}),
    el("span", {class: "tl-sub", text: [t.artist, t.fmt || t.folder].filter(Boolean).join(" · ")})),
    el("span", {class: "tl-dur", text: t.duration_ms ? fmt(t.duration_ms) : ""}));
  if (extra) li.append(extra);
  return li;
}
// 대기열 화면: 지금 나오는 곡은 맨 위에 따로. 앞으로 나올 곡은 정말 나올 순서대로, 이미 지나간 곡은 아래에 따로
function queueParts(s) {
  const next = nextUp(s).filter((i) => i !== s.index), left = new Set(next);
  return {next, past: s.queue.map((_, i) => i).filter((i) => i !== s.index && !left.has(i))};
}
// 대기열 맨 위 칸. 1초마다 불리므로 바뀐 것이 있을 때만 다시 그림
function nowState(s) {
  const t = guest() ? cur() : s.index >= 0 ? s.queue[s.index] : null; if (!t) return null;
  if (guest()) return {text: `지금 재생 중 · ${s.party.host?.name || "만든 사람"}님과 같이`, on: s.player.playing && !s.player.paused};
  if (s.together) return s.together.phase === "live" ? {text: "지금 재생 중 · 통화방", on: true} : {text: `지금 곡 · ${PHASE[s.together.phase] || "준비 중"}`, on: false};
  if (s.player.preparing) return {text: "지금 곡 · 음원을 준비하는 중", on: false};
  return s.player.playing && !s.player.paused ? {text: "지금 재생 중", on: true} : {text: "지금 곡 · 멈춰 있음", on: false};
}
function renderQueueNow() {
  const s = S.snap; if (!s) return;
  const box = $("queue-now"), st = nowState(s), t = cur(); box.hidden = !st; if (!st) { S.queueNowKey = ""; return; }
  const key = [t.id, t.title, t.artist, t.duration_ms, t.cover, t.fmt, COVERS.get(coverKey(t)), st.text].join("|"); if (S.queueNowKey === key) return; S.queueNowKey = key;
  box.classList.toggle("on", st.on);
  box.replaceChildren(el("div", {class: "qn-head"}, el("span", {class: "eq", "aria-hidden": "true"}, el("i"), el("i"), el("i")), el("b", {text: st.text})),
    el("ol", {class: "track-list"}, trackRow(t, s.index, true, () => setView("now"))));
}
// 왼쪽 메뉴 오른쪽 끝의 작은 글: 대기열 몇 곡, 오늘 들은 시간. 없으면 안 보임
function todayText(ms) { const m = Math.floor((ms || 0) / 60000); return !m ? "" : m < 60 ? `오늘 ${m}분` : `오늘 ${Math.floor(m / 60)}시간`; }
function renderNavNotes() {
  const s = S.snap, put = (id, text) => { if ($(id).textContent !== text) $(id).textContent = text; };
  put("nav-queue", s.queue?.length ? `${s.queue.length}곡` : ""); put("nav-mine", todayText(s.today_ms));
}
function renderQueue() {
  renderNavNotes();
  const s = S.snap, list = $("queue-list"), {next, past} = queueParts(s);
  if (S.qd?.on) { if (S.qd.order === s.order) { S.qd.late = true; renderQueueNow(); renderNext(); return; } dragEnd(false); toast("그사이 대기열이 바뀌어서 끌던 곡은 그대로 뒀어요."); }      // 끄는 동안에는 줄을 새로 안 만듦. 차례가 바뀌었으면 그만둠
  const f = document.activeElement, held = f && f.classList?.contains("q-grip") && list.contains(f) ? {id: f.dataset.id, n: S.qRow ?? [...list.querySelectorAll(".q-grip")].indexOf(f)} : null; S.qRow = null;
  list.replaceChildren(); renderQueueNow();
  if (s.index >= 0 && next.length) list.append(el("li", {class: "list-head muted small", text: "다음 곡"}));
  if (!next.length) list.append(el("li", {class: "muted", text: s.index >= 0 ? "다음에 나올 곡이 없어요." : "대기열이 비어 있어요."}));
  const add = (i, first, at) => { const t = s.queue[i], li = trackRow(t, i, false, () => call("play_index", {i}),
    el("span", {class: "row-acts"}, t.auto && i > s.index ? el("span", {class: "badge", text: "연관"}) : null,
      first ? null : el("button", {class: "btn ghost small", text: "다음에", title: "지금 곡 바로 다음에 재생", onclick: () => call("play_next", {i}).then(() => toast("다음 곡으로 옮겼어요."))}),
      el("button", {class: "icon-btn small", "aria-label": "빼기", title: "빼기", text: "✕", onclick: () => call("remove", {i})})));
    if (at >= 0) { li.dataset.at = at; li.prepend(gripOf(t, at, spots)); } list.append(li); };
  const spots = nextSpots(s), at = spots.length > 1; next.forEach((i, n) => add(i, n === 0, at ? spots[n] : -1));
  if (held) { const g = [...list.querySelectorAll(".q-grip")], own = g.map((b, n) => [b, Math.abs(n - held.n)]).filter(([b]) => b.dataset.id === held.id).sort((x, y) => x[1] - y[1])[0]; (own?.[0] || g[Math.min(held.n, g.length - 1)])?.focus({preventScroll: true}); }      // 그 곡의 손잡이를 따라감(두 번 나오면 가까운 쪽)
  if (past.length) { list.append(el("li", {class: "list-head muted small", text: "지나간 곡"})); past.forEach((i) => add(i, false, -1)); }
  $("queue-clear").hidden = s.queue.length < (s.index >= 0 ? 2 : 1);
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
  const list = $("queue-list"), at = list.getBoundingClientRect().top; d.on = true; d.order = S.snap.order; d.spots = nextSpots(S.snap); d.from = d.to = d.spots.indexOf(Number(d.li.dataset.at));
  d.rows = [...list.querySelectorAll("li[data-at]")].map((li) => { const r = li.getBoundingClientRect(); return [r.top - at, r.bottom - at]; });
  d.line = el("div", {class: "q-line", "aria-hidden": "true"}); list.append(d.line); d.li.classList.add("drag"); document.documentElement.classList.add("dragging-row");
  try { list.setPointerCapture(d.id); } catch {}
}
function dragShow(d) {                                                           // 화면을 그릴 때마다 한 번. 위아래 끝에 가까우면 목록을 굴림
  d.frame = 0; if (S.qd !== d || !d.on) return;
  const main = $("main"), box = main.getBoundingClientRect(), edge = 56, over = d.y < box.top + edge ? d.y - box.top - edge : d.y > box.bottom - edge ? d.y - box.bottom + edge : 0, was = main.scrollTop;
  if (over) main.scrollTop += Math.max(-18, Math.min(18, over / 3));
  d.to = dropRow(d.rows, d.y - $("queue-list").getBoundingClientRect().top, d.from);
  const n = d.to + (d.to > d.from ? 1 : 0), y = n < d.rows.length ? d.rows[n][0] - 1 : d.rows[n - 1][1] + 1; d.line.style.transform = `translateY(${y}px)`; d.line.hidden = d.to === d.from;
  if (over && main.scrollTop !== was) d.frame = requestAnimationFrame(() => dragShow(d));
}
function dragEnd(drop) {
  const d = S.qd; if (!d) return; S.qd = null; if (d.frame) cancelAnimationFrame(d.frame); if (!d.on) return;
  d.line.remove(); document.documentElement.classList.remove("dragging-row"); S.qClick = performance.now();
  const go = drop && d.to !== d.from; if (!go) d.li.classList.remove("drag"); else moveNext(d.spots, d.from, d.to).then((ok) => { if (!ok) renderQueue(); });      // 놓으면 새 차례가 올 때까지 흐린 채로
  if (d.late && !go) renderQueue();
}
{ const list = $("queue-list"); let busy = "";
  list.addEventListener("pointerdown", (e) => {
    const li = e.target.closest("li[data-at]"), grip = e.target.closest(".q-grip"); if (e.button || !li || S.qd || (!grip && (e.pointerType !== "mouse" || e.target.closest("button")))) return;      // 손가락은 손잡이로만: 나머지는 화면을 굴리는 데 씀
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
    busy = S.snap.order; S.qRow = to; if (!await moveNext(spots, from, to)) { busy = ""; S.qRow = null; }          // 누르고 있어도 한 칸씩: 새 차례가 온 다음에 또
    document.activeElement?.closest?.(".q-grip")?.scrollIntoView({block: "nearest"});
  });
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
// 다음 곡: 플레이어 아래. 몇 곡을 어떤 모양으로 보일지는 fitNow가 남는 자리를 보고 정함
function renderNext() { S.upKey = null; fitNow(); }
function drawNext(line, count, cols) {
  const s = S.snap; if (!s) return;
  S.drawn = [line, cols]; const rest = nextUp(s), key = `${line}|${count}|${cols}`; if (S.upKey === key) return; S.upKey = key;
  $("up-next").classList.toggle("line", line); $("up-list").style.setProperty("--up-cols", cols);
  const box = $("up-list"), at = box.scrollTop;                                  // 곡이 바뀌어 다시 그려도 보던 자리 그대로
  box.replaceChildren(...rest.slice(0, count).map((i) => trackRow(s.queue[i], 0, false, () => call("play_index", {i}))));
  $("up-title").textContent = guest() ? "내 대기열 · 나가면 이어져요" : s.repeat === "one" && s.index >= 0 ? (line ? "한 곡 반복 중" : "한 곡 반복 중 · 다음을 누르면 나올 곡") : s.queue[rest[0]]?.auto ? "다음 곡 · 연관 재생" : "다음 곡";
  if (!rest.length) box.append(el("li", {class: "none", text: "다음 곡이 없어요."}));
  box.scrollTop = at;
  const left = rest.length - Math.min(count, rest.length); $("up-more").hidden = !left; $("up-more").textContent = line ? `${left}곡 더` : `${left}곡 더 보기`;
}
const PHASE = {starting: "송출 준비 중", queued: "칼리 대기열에서 차례를 기다리는 중", live: "내 PC에서 송출 중", paused: "일시정지",
  karly: "칼리가 직접 재생 중", finished: "곡이 끝났어요", denied: "칼리가 받지 않았어요", error: "연결이 끊겼어요"};
function renderTogether() {
  const tg = S.snap.together, on = !!tg && Object.keys(tg).length > 0, box = $("share-box"), put = (id, x) => { if ($(id).textContent !== x) $(id).textContent = x; };
  box.hidden = !on; if (!on) { $("tb-more").open = false; return showLive("together", null); }
  const title = PHASE[tg.phase] || "다 같이 듣기", dot = "dot " + ({live: "live", paused: "warn", queued: "warn", starting: "warn", karly: "warn"}[tg.phase] || "bad"), say = tg.reason || tg.message || "";
  put("tb-title", title); $("tb-dot").className = dot;
  put("tb-where", `${tg.guild_name || "서버"}${tg.phase === "queued" && tg.queue_pos ? ` · 대기열 ${tg.queue_pos}번째` : ""}`); $("tb-where").title = tg.guild_name || "";
  put("tb-msg", say);
  put("tb-how", `소리는 내 PC에서 만들고 칼리는 통화방에 그대로 전달해요${tg.bitrate_k ? ` (${tg.bitrate_k}kbps)` : ""}. ${S.snap.settings?.hear_while_sharing ? "" : "통화방에서 나오니까 내 PC 소리는 꺼 둬요. "}앱을 끄거나 PC가 잠들면 칼리가 같은 자리부터 이어서 틀어요.`);
  put("tb-stop", tg.phase === "queued" && S.snap.features?.includes("take_back") ? "내 차례 빼기" : "서버 재생 끝내기");     // 기다리는 중에는 나오던 음악을 멈추지 않음
  $("tb-resend").hidden = !tg.can_resend; $("tb-handoff").hidden = !["live", "paused"].includes(tg.phase);
  showLive("together", {text: title, full: `${tg.guild_name || "서버"} · ${title}`, dot, bad: say && (tg.can_resend || ["error", "denied"].includes(tg.phase)) ? say : ""});
}
// 같이 듣는 두 가지(together: 서버로 송출, party: 고른 사람)가 한 단추와 한 자리를 씀. x가 없으면 그쪽은 끝난 것. bad: 알아야 할 까닭. 칸이 접혀 안 보이면 알림으로 한 번
S.live = {}; S.liveSaid = {};
function showLive(kind, x) {
  if (!x && !S.live[kind]) return; if (x) S.live[kind] = x; else { delete S.live[kind]; delete S.liveSaid[kind]; }
  const top = S.live.party || S.live.together, pill = $("share-pill"); pill.hidden = !top; $("shell").classList.toggle("sharing", !!top);
  if (!top) { openShareBox(false); return fitSide(); }
  if ($("sp-text").textContent !== top.text) $("sp-text").textContent = top.text; $("sp-dot").className = top.dot; pill.title = top.full; pill.setAttribute("aria-label", `${top.full}. 눌러서 버튼 보기`);
  fitSide(); if (!x) return;
  if (x.bad && x.bad !== S.liveSaid[kind] && boxTucked()) toast(x.bad); S.liveSaid[kind] = x.bad;
}
// 그 칸(live-box)은 왼쪽 아래 카드 안에 있음. 메뉴를 접었거나(side-rail) 창이 낮으면 연결 줄부터 빼고(side-tight), 그래도 안 들어가면(side-low) 단추 하나로 줄이고, 누르면 옆에 띄움
function boxTucked() { const c = $("shell").classList; return !S.boxOpen && (c.contains("side-rail") || c.contains("side-low")); }
function fitSide() {
  const sh = $("shell"), side = $("side"); if (!sh.classList.contains("sharing") || sh.classList.contains("side-rail")) { sh.classList.remove("side-tight", "side-low"); if (!sh.classList.contains("sharing")) return; }
  else if (!S.boxOpen && !$("tb-more").open && !$("pb-how").open) { const over = () => side.scrollHeight > side.clientHeight + 1; sh.classList.remove("side-tight", "side-low"); if (over()) { sh.classList.add("side-tight"); if (over()) sh.classList.replace("side-tight", "side-low"); } }      // 펼쳐서 읽는 동안에는 안 바꿈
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
  const s = S.snap; if (!s) return;
  const st = s.conn.state, me = s.me || {};
  const titles = {online: "칼리에 연결됨", connecting: "칼리에 연결하는 중", offline: "칼리에 연결할 수 없어요", login: "로그인이 필요해요", denied: "쓸 수 없는 계정이에요",
    off: "칼리 접속 주소가 없어요", update_required: "새 버전이 필요해요", gate_outdated: "칼리 쪽이 옛 버전이에요"};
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
  const pres = {on: "디스코드에 'Karly에서 듣는 중' 표시 중", no_discord: "디스코드 앱이 꺼져 있어 상태를 못 띄워요",
    no_id: "디스코드 상태 표시: 앱 ID가 없어요", off: "디스코드 상태 표시 꺼짐"};
  $("conn-presence").textContent = pres[s.presence] || "";
}
// ---- 잠금 화면: 칼리가 확인해야 열림. 어느 화면을 보일지만 여기서 정하고, 막는 것은 앱(server.py)과 칼리가 함
const LOCK = {checking: ["칼리에게 확인하는 중이에요", "잠깐이면 돼요."],
  setup: ["칼리에 연결할게요", "디스코드 서버에서 받은 접속 주소 한 줄을 붙여넣어 주세요. 처음 한 번만 하면 돼요."],
  login: ["디스코드로 로그인해 주세요", "칼리가 허가한 서버에 있는 사람만 쓸 수 있어요. 한 번 로그인하면 다음부터는 저절로 열려요."],
  denied: ["이 계정으로는 쓸 수 없어요", ""], offline: ["지금은 확인할 수 없어요", "칼리에 연결할 수 없어요. 연결되면 저절로 열려요."],
  update_required: ["새 버전이 필요해요", "칼리가 이 버전을 더는 받지 않아요. 새 버전으로 바꿔 주세요."], gate_outdated: ["칼리 쪽이 옛 버전이에요", "칼리 관리자에게 알려 주세요."]};
const locked = () => !!S.snap?.access && !S.snap.access.open;
function graceText(a) { if (a?.state !== "grace") return ""; const h = a.left_h | 0, d = Math.floor(h / 24);
  return `혼자 듣기만 돼요. ${d ? `${d}일${h % 24 ? ` ${h % 24}시간` : ""}` : h ? `${h}시간` : "1시간"} 안에 칼리와 연결되면 그대로 이어져요.`; }
function lockLook(a, addr) {
  const [title, text] = LOCK[a.state] || LOCK.offline, st = a.state;
  return {title, text: a.message || text, gate: st === "setup" || !!addr, login: st === "login" && !addr, update: st === "update_required", again: ["denied", "offline", "gate_outdated"].includes(st) && !addr,
    out: st === "denied", addr: st !== "setup" && st !== "checking" && !addr};
}
function renderLock() {
  const on = locked(), a = S.snap?.access, was = S.locked;                       // was: 처음에는 없음
  document.body.classList.toggle("locked", S.locked = on);
  if (!on) { if (was !== false) { S.lockAddr = false; $("login-err").textContent = ""; if (was === undefined || S.view === "lock") setView(S.view === "lock" ? "now" : S.view); } return; }
  if (S.lockState !== a.state) { S.lockState = a.state; S.lockAddr = false; $("login-err").textContent = ""; }
  const l = lockLook(a, S.lockAddr);
  $("lock-title").textContent = l.title; $("lock-text").textContent = l.text;
  for (const [id, show] of [["lock-gate", l.gate], ["lock-login", l.login], ["lock-pair", l.login], ["lock-update", l.update], ["lock-again", l.again], ["lock-out", l.out], ["lock-addr", l.addr]]) $(id).hidden = !show;
  if (!was) { ACTIONS.close_modal(); closeTrays(); openMore(false); openOut(false); openShareBox(false); S.peek = null; if (S.view !== "settings") setView("lock"); }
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
  if (line) setTicker(line.items);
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
  const text = m.text || "";
  while ((x = re.exec(text))) {
    if (x.index > last) box.append(text.slice(last, x.index));
    if (x[1]) { const url = x[1]; box.append(el("a", {href: "#", text: url, onclick: (e) => { e.preventDefault(); call("open_url", {url}); }})); }
    else { const name = (m.emoji_imgs || {})[x[4]]; const src = imgSrc(name);
      if (src) { const i = el("img", {class: "emoji", src, alt: `:${x[3]}:`, title: `:${x[3]}:`}); i.onerror = () => i.replaceWith(`:${x[3]}:`); box.append(i); }
      else box.append(`:${x[3]}:`); }
    last = re.lastIndex;
  }
  if (last < text.length) box.append(text.slice(last));
}
// 입력 칸에는 :이름:으로 짧게 보이고, 보낼 때만 디스코드 주소로 바꿈. 같은 이름이 또 있으면 :이름~2:
function emojiCodes(emojis) {
  const seen = {}, map = new Map();
  for (const e of emojis || []) { const n = seen[e.name] = (seen[e.name] || 0) + 1; map.set(n > 1 ? `${e.name}~${n}` : e.name, e); }
  return map;
}
function expandEmojis(text, emojis) {
  const map = emojiCodes(emojis);
  return text.replace(/<a?:\w{2,32}:\d{5,25}>|:(\w{2,32}(?:~\d+)?):/g, (all, code) => { const e = code && map.get(code); return e ? `<${e.animated ? "a" : ""}:${e.name}:${e.id}>` : all; });
}
function addEmoji(code, box = $("chat-input"), draw = drawDraft) {
  const at = box.selectionStart ?? box.value.length, to = box.selectionEnd ?? at, add = `:${code}: `;
  if (box.value.length - (to - at) + add.length > 500) return toast("500자까지 보낼 수 있어요.");
  box.value = box.value.slice(0, at) + add + box.value.slice(to); box.focus(); box.setSelectionRange?.(at + add.length, at + add.length); draw();
}
// 이모지 창 밖을 누르면 닫음. 그 창의 입력 줄(☺, 입력 칸, 보내기)은 밖이 아님: ☺는 스스로 여닫고, 보내기는 보내졌을 때 닫음
function closeTrays(at) { for (const t of document.querySelectorAll(".emoji-tray")) if (!t.hidden && !(at && (t.contains(at) || t.parentElement.querySelector(".chat-form").contains(at)))) t.hidden = true; }
function drawDraft() { draftInto($("chat-input").value, S.snap?.chat?.emojis || [], $("chat-draft")); }
function draftInto(raw, list, box) {                                             // 서버 이모지가 있을 때만 보낼 모습을 그림으로
  const text = expandEmojis(raw, list);
  box.replaceChildren(); box.hidden = text === raw;
  if (!box.hidden) renderTextInto(box, {text, emoji_imgs: Object.fromEntries(list.map((e) => [e.id, e.img]))});
}
// 채팅 글 칸: 맨 아래에 있으면 새 글을 따라가고, 위로 올려 읽는 중이면 그 자리에 둠. 많이 올렸거나 새 글이 왔으면 '최근 대화로'가 보임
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
      if (held && !log.contains(document.activeElement)) { const n = held.id && f.row(held.id); ((n && [...n.querySelectorAll("button")].find((b) => b.dataset.k === held.k && !b.disabled)) || n || log).focus({preventScroll: true}); }
      if (f.follow) { f.end(); if (born !== null) f.row(born)?.classList.add("came"); return; }       // 자리를 잡은 다음에 움직여야 스크롤 높이가 안 흔들림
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
const oldChat = chatLog($("chat-log"), $("chat-end"), $("chat-input"));
const CHAT_TIP = "저장되지 않는 채팅이에요";
// 채팅 위의 한 줄. 늘 같은 안내(tip)에는 x가 붙고, 끄면(설정 chat_tip) 다시 안 나옴. 막힘이나 문제를 알리는 글(say)은 못 끔
function chatLine(box, say, tip) {
  if (S.snap.settings?.chat_tip === false) tip = "";
  const key = say || (tip ? `x ${tip}` : ""); if (box.dataset.line === key) return; box.dataset.line = key;      // 같은 글이면 그대로 두어 x의 초점이 안 사라짐
  if (say || !tip) box.textContent = say || ""; else box.replaceChildren(el("span", {text: tip}), el("button", {type: "button", class: "tip-x", "data-act": "hide_chat_tip", "aria-label": "이 안내 끄기", title: "이 안내 끄기", text: "✕"}));
}
function renderChat() {
  const c = S.snap.chat, log = $("chat-log");
  const muted = c.muted_until && c.muted_until * 1000 > Date.now();
  chatLine($("chat-head"), !S.snap.me?.name ? "로그인하면 같이 듣는 사람과 채팅할 수 있어요."
    : c.joined ? (muted ? `채팅이 ${new Date(c.muted_until * 1000).toLocaleString()}까지 막혀 있어요. 듣기는 그대로 돼요.` : "")
    : (c.notice || "다 같이 듣기를 시작하면 그 서버 사람들과 채팅할 수 있어요."), CHAT_TIP);
  oldChat.draw(c.messages, () => S.imgGen || 0, (m) => msgNode(m, () => call("report", {msg_id: m.id})));
  $("chat-input").disabled = !c.joined || muted;
  const tray = $("emoji-tray"); tray.replaceChildren();
  for (const [code, e] of emojiCodes(c.emojis)) { const src = imgSrc(e.img); if (!src) continue;
    tray.append(el("button", {type: "button", title: `:${code}:`, onclick: () => addEmoji(code)}, el("img", {src, alt: `:${code}:`}))); }
  drawDraft();
}
// 메시지 하나. r은 서버별 방(이모지, 답장, 지우기가 되는 곳)이고, 칼리 쪽이 옛 버전인 채팅이면 없음
const ACT_ICON = {emo: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M8.5 14.5c1.8 2 5.2 2 7 0M9 9.5v.01M15 9.5v.01", reply: "M10 8 5 13l5 5M5 13h9a5 5 0 0 0 5-5V6", drop: "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"};
const GONE = {deleted: "지운 메시지예요", old: "오래된 메시지예요", hidden: "신고해서 가린 메시지예요"};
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
  const src = x.img && imgSrc(x.img), face = src ? el("img", {src, alt: x.name}) : el("i", {text: x.name || x.e}); if (src) face.onerror = () => face.replaceWith(el("i", {text: x.name}));
  return el("button", {type: "button", tabindex: "-1", class: "mark" + (x.me ? " me" : ""), "data-k": `m${x.e}`, "aria-pressed": String(!!x.me), "aria-label": `${x.name || x.e} ${x.n}명${x.me ? ", 나도 남김" : ""}`, title: x.me ? "다시 누르면 빠져요" : "나도 남기기",
    disabled: canMark(m, r) && !chatMuted() ? null : "", onclick: () => markMsg(r.id, m.id, x.e, !x.me)}, face, String(x.n));
}
// 이모지 고르기: 자주 쓰는 것과 그 서버의 이모지. 창 밖으로 안 나가게 놓음
const QUICK = ["👍", "❤️", "😂", "😮", "😢", "🎉"];
function closePop(back) {
  const p = S.pop; if (!p) return; S.pop = null; $("react-pop").hidden = true; $("react-pop").replaceChildren(); renderRooms();
  if (back && p.byKey) S.roomEls.get(p.room)?.at.row(p.id)?.focus({preventScroll: true});
}
function popAt(b, w, h, W, H) { return {left: Math.max(8, Math.min(b.right - w, W - w - 8)), top: Math.max(8, b.top - h - 6 >= 8 ? b.top - h - 6 : Math.min(b.bottom + 6, H - h - 8))}; }
function openPop(m, r, e) {
  if (S.pop?.id === m.id) return closePop(true);
  const at = e.currentTarget.getBoundingClientRect(), box = $("react-pop"), mine = new Set((m.marks || []).filter((x) => x.me).map((x) => x.e.replace(/^<a?:\w+/, "")));
  const one = (code, face, name) => { const on = mine.has(code.replace(/^<a?:\w+/, "")); return el("button", {type: "button", title: on ? `${name} 빼기` : name, "aria-label": name, "aria-pressed": String(on), onclick: () => { closePop(true); markMsg(r.id, m.id, code, !on); }}, face); };
  const own = (r.emojis || []).filter((x) => imgSrc(x.img)).map((x) => one(`<${x.animated ? "a" : ""}:${x.name}:${x.id}>`, el("img", {src: imgSrc(x.img), alt: `:${x.name}:`}), `:${x.name}:`));
  S.pop = {id: m.id, room: r.id, byKey: !e.detail}; box.replaceChildren(el("div", {}, ...QUICK.map((q) => one(q, q, q))), ...(own.length ? [el("div", {class: "own"}, ...own)] : []));
  box.hidden = false; const to = popAt(at, box.offsetWidth, box.offsetHeight, window.innerWidth, window.innerHeight); box.style.left = `${to.left}px`; box.style.top = `${to.top}px`;
  renderRooms(); if (S.pop?.byKey) box.querySelector("button")?.focus();
}
// 이모지를 고르는 사이 그 글이 지워지거나, 방을 접었거나, 채팅이 막히면 닫음
function checkPop() { const p = S.pop; if (!p) return; const r = roomOf(p.room), m = r?.messages.find((x) => x.id === p.id); if (!m || !canMark(m, r) || chatMuted() || roomNow() !== p.room || !asideVisible()) closePop(); }
function msgNode(m, report, r) {
    const body = el("div", {class: "msg-body"});
    const meta = el("div", {class: "msg-meta"}, el("b", {text: m.name || "?"}), el("span", {text: new Date((m.at || 0) * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"})}));
    const acts = el("div", {class: "acts"}), txt = el("div", {class: "msg-text"});
    if (canMark(m, r) && !chatMuted()) acts.append(actBtn("emo", "이모지 남기기", (e) => openPop(m, r, e)), actBtn("reply", "답장", () => startReply(r.id, m.id)));
    if (canMark(m, r) && m.mine) acts.append(actBtn("drop", "지우기", () => dropMsg(r.id, m)));
    if (!m.mine) acts.append(el("button", {type: "button", tabindex: "-1", "data-k": "report", text: "신고", onclick: () => ask({title: "이 메시지를 관리자에게 신고할까요?", text: "내 화면에서는 바로 가려져요.", yes: "신고",
      there: () => (r ? roomOf(r.id)?.messages : S.snap.chat?.messages)?.some((x) => x.id === m.id), back: () => (r ? S.roomEls.get(r.id)?.at : oldChat)?.row(m.id), go: report})}));      // 그사이 지운 글도 신고는 됨
    if (m.deleted) { txt.className = "msg-text wiped"; txt.textContent = GONE.deleted; } else renderTextInto(txt, m);
    if (m.reply && r && !m.deleted) body.append(quoteLine(m, r));
    body.append(meta, txt);
    if (m.preview) body.append(el("div", {class: "preview", onclick: () => call("open_url", {url: m.preview.url})},
      el("b", {text: m.preview.title}), el("span", {class: "muted", text: [m.preview.site, m.preview.description].filter(Boolean).join(" · ")})));
    if (m.marks?.length) body.append(el("div", {class: "marks"}, ...m.marks.map((x) => markChip(m, r, x))));
    return el("div", {class: "msg" + (S.pop && S.pop.id === m.id && r ? " on" : ""), tabindex: "-1", "data-mid": String(m.id)}, avatar(m), body, acts.childNodes?.length ? acts : null);
}

// ---------------- 서버별 채팅방(오른쪽 창)과 고른 사람하고만 같이 듣기
const roomList = () => S.snap?.rooms?.rooms || [];
const roomOf = (id) => roomList().find((r) => r.id === id);
S.unread = {}; S.picks = new Set(); S.pickNames = new Map(); S.roomEls = new Map(); S.roomAsked = new Set();
// 보고 있는 서버 하나. 고른 적이 없거나 없어진 서버면 첫 서버. 같이 듣기를 시작하면 그 방이 먼저 보이고, 다른 서버를 누르면 그쪽
function roomPick(saved, rooms, partyShut) {
  const ids = rooms.map((r) => r.id); if (ids.includes("party") && !partyShut) return "party";
  const own = ids.filter((i) => i !== "party"); return (saved || "").split(",").find((i) => own.includes(i)) ?? own[0] ?? ids[0] ?? null;      // 0.1.8은 펼친 서버를 쉼표로 여럿 적었음
}
const roomNow = () => roomPick(S.openNow ?? S.snap?.settings?.rooms_open, roomList(), S.partyShut);
function setRoom(id) {
  delete S.unread[id]; S.peopleUp = false; S.partyShut = id !== "party" && !!roomOf("party");
  if (id !== "party" && id !== (S.openNow ?? S.snap.settings?.rooms_open)) { S.openNow = id; look({rooms_open: id}); }
  renderRooms();
}
function takeRoomMsg(m) {
  const r = roomOf(m.room); if (!r) return;
  r.messages.push(m); if (r.messages.length > 200) r.messages.shift();
  S.roomEls.get(m.room)?.at.came(m);
  if (!m.mine && !(asideVisible() && roomNow() === m.room)) S.unread[m.room] = (S.unread[m.room] || 0) + 1;
  if (!asideVisible() && !m.mine) $("rail-chat-dot").hidden = false;
  renderRooms();
}
// 같이 듣기를 연 사람: 고르는 대신 입장을 요청함. 내가 이미 듣는 중이면 표시만
function hostChip(p, party) {
  const mine = (party?.asked || []).includes(p.user_id), can = !party?.role && (S.snap.features || []).includes("party_ask");
  return el("span", {class: "person hosting" + (mine ? " waiting" : "")}, avatar(p), el("span", {text: p.name || "?"}), el("small", {text: mine ? "대답을 기다리는 중" : "같이 듣는 중"}),
    can ? askButton(p, mine) : null);
}
function askButton(p, mine) {
  const go = async (a) => { a.disabled = true; const r = await call(mine ? "party_unask" : "party_ask", {user_id: p.user_id}); a.disabled = false; if (r.message) toast(r.message); };
  return el("button", {type: "button", class: "ask", text: mine ? "취소" : "입장 요청", "aria-label": `${p.name || "?"}님에게 ${mine ? "넣은 입장 요청 취소" : "입장 요청"}`, onclick: (e) => go(e.currentTarget)});
}
// 서버 한 칸의 사람들. 바뀐 것이 없으면 다시 만들지 않음(누르는 사이에 버튼이 바뀌지 않게)
function drawPeople(c, people, s) {
  const key = JSON.stringify([people, s.party?.role, s.party?.asked, s.party?.members?.map((m) => m.user_id), s.party?.supported, s.features, [...S.picks], S.imgGen]); if (c.pk === key) return; c.pk = key;
  const spot = (n) => n && c.people.contains(n) ? [[...c.people.children].find((x) => x.contains(n))?.dataset.u, n.className === "ask"] : null, at = spot(document.activeElement);
  const rows = people.map((p) => { const n = p.song && !p.party ? friendRow(p, s.party) : personChip(p, s.party); n.dataset.u = p.user_id; return n; });
  const rank = (n) => n.classList.contains("hosting") ? 0 : n.classList.contains("song") ? 1 : 2; c.people.replaceChildren(...[0, 1, 2].flatMap((k) => rows.filter((n) => rank(n) === k)));
  if (at) { const n = rows.find((x) => x.dataset.u === at[0]); (at[1] && n?.querySelector(".ask") || (n?.matches("button") ? n : n?.querySelector("button")))?.focus({preventScroll: true}); }
}
function renderNowAsk() {             // 듣는 곡을 보여 줄지 한 번만 물어봄. 고르기 전에는 아무것도 보내지 않음
  const s = S.snap, set = s.settings || {}; $("now-ask").hidden = !(s.rooms?.on && (s.features || []).includes("now_song") && set.show_me && !set.now_asked);
}
const heard = (song) => song.own ? "PC에 있는 곡" : [song.title, song.artist].filter(Boolean).join(" · ");
// 듣는 곡을 보여 주기로 한 친구: 한 줄을 다 씀. 왼쪽을 누르면 고르고, 오른쪽은 같이 듣자는 요청
function friendRow(p, party) {
  const chip = personChip({...p, song: null}, party), mine = (party?.asked || []).includes(p.user_id), can = p.join && !party?.role && (S.snap.features || []).includes("party_ask"), text = heard(p.song);
  chip.className = "pick"; chip.title = p.song.own ? chip.title : text; chip.replaceChildren(avatar(p), el("span", {class: "who"}, el("b", {text: p.name || "?"}), el("span", {class: "hears", text: mine ? "대답을 기다리는 중" : `♪ ${text}`})));
  return el("div", {class: "person song" + (S.picks.has(p.user_id) && !chip.disabled ? " on" : "") + (mine ? " waiting" : "")}, chip, can || mine ? askButton(p, mine) : null);
}
function personChip(p, party) {
  if (p.party) return hostChip(p, party);
  const m = party?.role === "host" && (party.members || []).find((x) => x.user_id === p.user_id), on = S.picks.has(p.user_id), can = p.app && !m && S.snap.party?.supported;
  const why = m ? "이미 불렀어요" : p.app ? "눌러서 고르면 같이 들을 수 있어요" : "Karly를 켜지 않았거나 로그인하지 않아서 고를 수 없어요";
  return el("button", {type: "button", class: "person" + (on && can ? " on" : "") + (p.app ? "" : " away"), title: why, "aria-pressed": String(on && !!can), disabled: can ? null : "",
    onclick: () => pickOne(p, !on)}, avatar(p), el("span", {text: p.name || "?"}), p.voice ? el("small", {text: "통화방"}) : null);
}
function pickOne(p, on) { on ? S.picks.add(p.user_id) : S.picks.delete(p.user_id); S.pickNames.set(p.user_id, p.name || "?"); renderRooms(); }
function picked() {                                                              // 고른 사람 가운데 지금도 부를 수 있는 사람만. 앱을 끄고 나간 사람은 뺐다고 말함
  const ok = new Set(roomList().flatMap((r) => r.people || []).filter((p) => p.app && !p.party).map((p) => p.user_id)), pt = S.snap?.party, mine = new Set(pt?.role === "host" ? pt.members.map((m) => m.user_id) : []);
  for (const u of [...S.picks]) if (!ok.has(u) || mine.has(u)) { S.picks.delete(u); if (!mine.has(u) && S.snap?.conn?.state === "online") toast(`${S.pickNames.get(u) || "고른 사람"}님은 지금 부를 수 없어서 뺐어요.`); }
  return [...S.picks];
}
function callLabel(sel) { return !sel.length ? "사람을 골라 주세요" : `${sel.length === 1 ? S.pickNames.get(sel[0]) || "1명" : `${sel.length}명`} 초대하기`; }
function roomCard(id) {
  const name = el("b"), num = el("small"), faces = el("span", {class: "faces", "aria-hidden": "true"}), log = el("div", {class: "chat-log", "aria-live": "polite", tabindex: "0", "aria-label": "채팅 글. 위아래 화살표로 글을, 왼쪽 오른쪽 화살표로 버튼을 골라요"}), toEnd = el("button", {type: "button", class: "to-end", hidden: ""}), people = el("div", {class: "persons"}),
    go = el("button", {class: "btn small room-go", type: "button", "data-act": "party_start"}), note = el("p", {class: "muted small room-note"}), draft = el("div", {class: "chat-draft msg-text", "aria-label": "보낼 모습"}), tray = el("div", {class: "emoji-tray"}),
    input = el("input", {type: "text", maxlength: "500", autocomplete: "off"}), face = el("button", {type: "button", class: "icon-btn small", "aria-label": "서버 이모지", text: "☺", onclick: () => { tray.hidden = !tray.hidden; }}),
    head = el("button", {type: "button", class: "room-head", onclick: () => { S.peopleUp = !S.peopleUp; renderRooms(); }}, name, faces, num, el("span", {class: "room-arrow", "aria-hidden": "true", text: "›"})),
    form = el("form", {class: "chat-form", onsubmit: (e) => { e.preventDefault(); sendRoom(id); }}, face, input, el("button", {class: "btn small", type: "submit", text: "보내기"})),
    who = el("b"), what = el("span"), replying = el("div", {class: "replying"}, who, what, el("button", {type: "button", "aria-label": "답장 그만두기", title: "답장 그만두기", text: "✕", onclick: () => { c.reply = null; c.answer(); input.focus(); }})),
    body = el("div", {class: "room-body"}, people, go, note, log, toEnd, tray, draft, replying, form), root = el("section", {class: "room"}, head, body);
  tray.hidden = draft.hidden = replying.hidden = true; const c = {root, head, name, num, faces, body, people, go, note, log, tray, draft, input, face, draw: () => draftInto(input.value, roomOf(id)?.emojis || [], draft), at: chatLog(log, toEnd, input), reply: null, replying, who, what, answer: () => drawReply(c, roomOf(id))};
  input.addEventListener("keydown", (e) => { if (e.key === "Escape" && c.reply) { e.stopPropagation(); c.reply = null; c.answer(); } });
  input.addEventListener("input", c.draw); return c;
}
function startReply(room, id) { const c = S.roomEls.get(room); if (!c) return; c.reply = id; c.answer(); c.input.focus(); }
function drawReply(c, r) {                                                       // 입력 칸 위의 '누구에게 답장'. 답하던 글이 지워지면 그렇다고
  const m = c.reply && S.snap.rooms?.marks && r?.messages.find((x) => x.id === c.reply); if (!m) c.reply = null;
  c.replying.hidden = !m; if (!m) return; c.who.textContent = m.deleted ? "답장" : m.mine ? "내 글에 답장" : `${m.name}님에게 답장`; c.what.textContent = m.deleted ? GONE.deleted : plain(m.text);
}
async function sendRoom(id) {
  const c = S.roomEls.get(id), text = expandEmojis(c.input.value, roomOf(id)?.emojis); if (!text.trim()) return;
  if (text.length > 500) return toast("너무 길어요. 서버 이모지는 하나가 30자쯤으로 세어져요.");
  const to = c.reply, r = await call("room_send", {room: id, text, ...(to ? {reply_to: to} : {})}); if (r.ok) { c.input.value = ""; c.draw(); c.tray.hidden = true; if (c.reply === to) c.reply = null; c.answer(); c.at.end(); } else if (r.message) toast(r.message);
}
function renderRooms() {
  const s = S.snap; if (!s) return;
  const on = !!s.rooms?.on || roomList().length > 0, list = roomList(), now = roomNow(), box = $("rooms"), muted = (s.rooms?.muted_until || 0) * 1000 > Date.now(), sel = picked();
  $("rooms").hidden = $("rooms-top").hidden = !on; $("aside-tabs").hidden = on; $("tab-chat").hidden = on || S.tab !== "chat"; $("tab-people").hidden = on || S.tab !== "people";
  if (on) $("rail-people").textContent = String(new Set(list.flatMap((r) => r.people || []).filter((p) => p.app).map((p) => p.user_id)).size || "");
  renderNowAsk();
  for (const [id, c] of S.roomEls) if (!roomOf(id)) { c.root.remove(); S.roomEls.delete(id); }
  drawRoomBar(list, now); let changed = false;
  for (const r of list) {
    let c = S.roomEls.get(r.id); if (!c) { S.roomEls.set(r.id, c = roomCard(r.id)); changed = true; }
    const up = now === r.id, party = r.id === "party";
    if (up && !party && s.conn?.state === "online" && !S.roomAsked.has(r.id)) { S.roomAsked.add(r.id); call("room_open", {room: r.id}); }
    c.root.classList.toggle("open", up); c.root.hidden = !up; if (!up) { c.at.follow = true; c.at.fresh = c.at.last = 0; continue; }      // 다시 고르면 최근 글부터
    drawRoomLine(c, r, s, party);
    drawPeople(c, r.people || [], s); c.people.hidden = party || !S.peopleUp;
    const inHere = sel.filter((u) => (r.people || []).some((p) => p.user_id === u)).length; c.go.hidden = party || !inHere; c.go.textContent = callLabel(sel);
    chatLine(c.note, muted ? `채팅이 ${new Date(s.rooms.muted_until * 1000).toLocaleString()}까지 막혀 있어요. 듣기는 그대로 돼요.` : party || !S.peopleUp || (r.people || []).length ? "" : "이 서버에는 지금 Karly를 켠 사람이 없어요.", party ? "같이 듣는 사람끼리만 보이는 채팅이에요" : "");
    c.at.draw(r.messages, (m) => [S.imgGen || 0, !!s.rooms?.marks, muted, S.pop?.id === m.id].join(), (m) => msgNode(m, () => call("report", {msg_id: m.id, room: r.id}), r), party || s.settings?.chat_tip === false ? "아직 나눈 말이 없어요." : CHAT_TIP); c.answer();
    c.input.disabled = muted; c.input.placeholder = party ? "같이 듣는 사람에게 (글과 링크만)" : `${r.name}에 (글과 링크만)`; c.face.hidden = !(r.emojis || []).length;
    const ek = (r.emojis || []).map((e) => e.id).join() + (S.imgGen || 0);
    if (c.ek !== ek) { c.ek = ek; c.tray.replaceChildren(...[...emojiCodes(r.emojis)].filter(([, e]) => imgSrc(e.img)).map(([code, e]) => el("button", {type: "button", title: `:${code}:`, onclick: () => addEmoji(code, c.input, c.draw)}, el("img", {src: imgSrc(e.img), alt: `:${code}:`})))); }
  }
  const order = list.map((r) => r.id).join(); if (changed || S.roomOrder !== order) { S.roomOrder = order; const at = document.activeElement, keep = [...S.roomEls.values()].find((c) => c.input === at); for (const r of list) box.append(S.roomEls.get(r.id).root); if (keep) keep.input.focus(); }
  if (!$("share-modal").hidden) renderPartyPick();
  checkPop();
}
// 맨 위의 서버 아이콘 줄. 고른 서버에는 테두리, 새 글이 있으면 숫자
function drawRoomBar(list, now) {
  const bar = $("room-bar"), key = JSON.stringify([now, S.imgGen, list.map((r) => [r.id, r.name, r.img, S.unread[r.id] || 0])]); if (S.barKey === key) return;
  const was = S.barKey && JSON.parse(S.barKey)[0]; S.barKey = key;
  const held = bar.contains(document.activeElement) ? document.activeElement.dataset.room : null;
  bar.replaceChildren(...list.map((r) => { const n = S.unread[r.id] || 0, name = r.id === "party" ? "같이 듣는 사람" : r.name;
    return el("button", {type: "button", class: "room-tab" + (r.id === now ? " on" : ""), "data-room": r.id, "aria-pressed": String(r.id === now), title: name, "aria-label": `${name}${n ? `, 새 메시지 ${n}개` : ""}`, onclick: () => setRoom(r.id)},
      el("span", {class: "room-icon"}, avatar({img: r.img, name: r.id === "party" ? "♪" : r.name})), n ? el("span", {class: "room-new", text: n > 99 ? "99+" : String(n)}) : null); }));
  const at = (id) => [...bar.children].find((b) => b.dataset.room === id); if (held) at(held)?.focus({preventScroll: true});
  if (was !== now) at(now)?.scrollIntoView?.({block: "nearest", inline: "nearest"});
}
// 아이콘 줄 아래의 한 줄: 서버 이름, 얼굴 셋, 몇 명. 누르면 사람들이 펼쳐짐. 접혀 있어도 같이 듣는 중이거나 입장을 요청한 사람은 먼저, 색으로 보임
function drawRoomLine(c, r, s, party) {
  const asks = new Set((s.party?.asks || []).map((p) => p.user_id)), rank = (p) => asks.has(p.user_id) ? 0 : p.party ? 1 : p.song ? 2 : p.app ? 3 : 4;
  const people = party ? [] : [...(r.people || [])].sort((a, b) => rank(a) - rank(b)), hot = people.filter((p) => rank(p) < 2), say = hot.length ? `${rank(hot[0]) ? "같이 듣는 중" : "입장 요청"}${hot.length > 1 ? ` ${hot.length}` : ""}` : "";
  c.name.textContent = r.name; c.name.title = r.name; c.num.textContent = party ? "" : say || (people.length ? `${people.length}명` : "아무도 없어요"); c.num.className = say ? "hot" : ""; c.head.disabled = party; c.head.classList.toggle("up", !!S.peopleUp);
  c.head.setAttribute("aria-expanded", String(!!S.peopleUp && !party)); c.head.setAttribute("aria-label", party ? r.name : `${r.name}, ${people.length ? `${people.length}명` : "아무도 없어요"}${say ? `, ${say}` : ""}. 누르면 사람들이 보여요`);
  const key = JSON.stringify([people.slice(0, 3).map((p) => [p.user_id, p.name, p.avatar, p.img, rank(p)]), S.imgGen]); if (c.fk === key) return; c.fk = key;
  c.faces.replaceChildren(...people.slice(0, 3).map((p) => { const a = avatar(p); if (rank(p) < 2) a.classList.add("hot"); if (!p.app) a.classList.add("away"); return a; }));
}
// 공유 창의 세 번째 선택: Karly를 켜 둔 사람만 한 번씩. 통화방에만 있는 사람은 몇 명인지만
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
  $("share-party").classList.toggle("off", !!why); $("party-go").disabled = !sel.length; $("party-go").textContent = callLabel(sel); $("party-go").hidden = !!why || !here.length; $("party-state").textContent = why; $("party-state").className = "share-state" + (why ? " bad" : "");
  $("party-away").textContent = why || !away ? "" : here.length ? `통화방에 ${away}명이 더 있지만 아직 Karly를 안 켰어요.` : `통화방에 ${away}명이 있지만 아직 Karly를 안 켰어요.`;
  const key = JSON.stringify([why, here, sel, S.snap.party?.members, S.imgGen]); if (S.pickKey === key) return; S.pickKey = key;      // 바뀐 것이 없으면 그대로(누르는 사이에 줄이 안 바뀌게)
  const held = box.contains(document.activeElement) ? document.activeElement.dataset.u : null, top = box.scrollTop;
  box.replaceChildren(...(why ? [] : here.length ? here.map(pickRow) : [el("p", {class: "pick-none"}, el("b", {text: "지금 Karly를 켠 친구가 없어요."}), el("span", {text: "친구가 앱을 켜면 여기에 나와요."}))]));
  box.scrollTop = top; if (held) [...box.children].find((n) => n.dataset.u === held)?.focus({preventScroll: true});
}
const MEMBER = {invited: "대답을 기다리는 중", away: "연결이 끊김", opening: "곡을 여는 중", cant: "이 곡을 못 열어요", paused: "잠깐 멈춤", full: "이 곡은 소리를 못 받음"};
function renderParty() {
  const s = S.snap, p = s.party || {}, host = p.role === "host";
  $("party-box").hidden = !p.role; renderInvites(); if (!p.role) { $("pb-how").open = false; return showLive("party", null); }
  const rows = p.members || [], n = rows.filter((m) => m.state === "in").length;
  $("pb-title").textContent = host ? (n ? `${n}명과 같이 듣는 중` : "초대를 보냈어요") : `${p.host?.name || "다른 사람"}님과 같이 듣는 중`;
  $("pb-dot").className = "dot " + (!p.online ? "bad" : host && !n || p.note ? "warn" : "live");
  const others = host ? rows : rows.filter((m) => m.user_id !== s.me?.user_id);
  $("pb-people").replaceChildren(...others.map((m) => el("span", {class: "chip"}, `${m.name}${MEMBER[m.state] || MEMBER[m.report] ? ` · ${MEMBER[m.state] || MEMBER[m.report]}` : ""}`,
    host ? el("button", {class: "chip-x", "aria-label": `${m.name} 빼기`, title: "빼기", text: "✕", onclick: () => call("party_kick", {user_id: m.user_id})}) : null)));
  const say = !p.online ? "칼리와 끊겼어요. 다시 이어지면 이어서 맞춰요." : p.me_paused ? "나만 멈췄어요. 재생을 누르면 지금 자리로 들어가요." : p.note || "";
  $("pb-msg").textContent = say; $("pb-more").hidden = !host; $("pb-end").textContent = host ? "같이 듣기 끝내기" : "나가기";
  $("pb-how-text").textContent = host ? "초대받은 사람의 Karly에서 같은 자리가 같이 나와요. 곡과 자리는 내가 정하고, 디스코드 통화방에는 안 나가요." : "곡과 자리는 만든 사람이 정해요. 음량은 저마다 바꿀 수 있어요.";
  showLive("party", {text: $("pb-title").textContent, full: $("pb-title").textContent, dot: $("pb-dot").className, bad: /기다리는 중/.test(say) ? "" : say});
}
function renderInvites() {
  const list = S.snap?.party?.invites || [], asks = S.snap?.party?.asks || [], key = JSON.stringify([list, asks]) + (S.imgGen || 0); if (S.inviteKey === key) return; S.inviteKey = key;
  const say = async (i, ok) => { const r = await call("party_answer", {party_id: i.id, ok}); if (!r.ok) toast(r.message); };
  const let_ = async (p, ok) => { const r = await call("party_let", {user_id: p.user_id, ok}); if (r.message) toast(r.message); };
  $("invites").replaceChildren(...asks.map((p) => el("div", {class: "invite", role: "alertdialog", "aria-label": "입장 요청"}, avatar(p), el("div", {class: "invite-text"}, el("b", {text: `${p.name || "누군가"}님이 ${p.alone ? "같이 듣고 싶어 해요" : "입장을 요청했어요"}`}), el("small", {text: p.alone ? "받아 주면 둘이 같이 듣기가 시작돼요. 내 곡은 그대로 나와요." : "받아 주면 지금 듣는 자리로 바로 들어와요."})),
    el("div", {class: "invite-acts"}, el("button", {class: "btn small", text: "받아 주기", onclick: () => let_(p, true)}), el("button", {class: "btn ghost small", text: "거절", onclick: () => let_(p, false)})))), ...list.map((i) => el("div", {class: "invite", role: "alertdialog", "aria-label": "같이 듣자는 초대"}, avatar(i.from || {}), el("div", {class: "invite-text"}, el("b", {text: `${i.from?.name || "누군가"}님이 같이 듣자고 해요`}),
    el("span", {text: [i.song, i.others ? `${i.others}명도 같이 불렀어요` : ""].filter(Boolean).join(" · ")}), el("small", {text: "받으면 지금 듣는 곡은 멈추고, 끝나면 돌아와요."})),
    el("div", {class: "invite-acts"}, el("button", {class: "btn small", text: "받기", onclick: () => say(i, true)}), el("button", {class: "btn ghost small", text: "안 받기", onclick: () => say(i, false)})))));
}
function renderPeople() {
  const c = S.snap.chat, list = $("people-list"); list.replaceChildren();
  $("people-count").textContent = $("rail-people").textContent = c.listeners.length ? String(c.listeners.length) : "";
  $("people-note").textContent = c.joined ? (c.listeners.length ? "칼리가 있는 통화방에서 같이 듣는 사람이에요." : "아직 아무도 없어요.")
    : (S.snap.features.includes("listeners") || !S.snap.me?.name ? "다 같이 듣기를 시작하면 보여요." : "칼리 쪽 접속구를 새로 넣으면 보여요.");
  for (const p of c.listeners) list.append(el("li", {}, avatar(p), el("span", {text: p.name})));
}
const FIELD_KEYS = ["device_name", "share_link_template"];                       // 칸마다 저장 버튼
const ADV_KEYS = ["discord_client_id", "update_url", "download_url"];             // 고급 설정: '고치기'를 눌러야 바뀜
const SECRET_KEYS = ["gate_url", "pin"];                                          // 고급 설정: 값은 화면에 안 보여 줌
const CHECK_KEYS = ["show_me", "now_shown", "party_asks", "resume_after_share", "upload_local", "fallback_search", "hear_while_sharing", "presence", "link_previews", "mp3", "discord_start", "auto_update"];   // 누르면 바로 저장
const LOOK_CHECKS = ["bg_blur", "ticker", "chat_tip", "own_bar"];
const DIRTY = new Set();                                                          // 쓰는 중인 칸은 새 값으로 덮지 않음
function renderDiscordStart() {             // 디스코드와 함께 열리기: 못 쓰는 앱이면 안 보임. 알림은 답할 때까지 켤 때마다 보임
  const s = S.snap.settings, a = S.snap.app?.autostart;
  $("discord-start-row").hidden = !a; $("discord-start-why").hidden = !a?.why; $("discord-start-why").textContent = a?.why || "";
  $("discord-tip").hidden = !a || !!a.why || !s.discord_start || !!s.discord_start_told;
  $("discord-tip-text").textContent = a?.mac ? "창은 최소화한 채로, 하던 일을 가리지 않게 열려요. 독의 Karly를 누르면 창이 나와요. 이 기능을 넣을 때 Mac이 '백그라운드 항목'을 추가했다고 알릴 수 있어요. 설정에서 언제든 꺼요."
    : "창은 띄우지 않고, 작업표시줄 오른쪽의 작은 아이콘으로 열려요. 안 보이면 ^ 안에 있고, 누르면 창이 나와요. 설정에서 언제든 꺼요.";
}
function renderSettings() {
  const s = S.snap.settings; if (!s) return;
  renderDiscordStart();
  for (const k of FIELD_KEYS) if (!DIRTY.has(k)) $(`s-${k}`).value = s[k] || "";
  for (const k of [...CHECK_KEYS, ...LOOK_CHECKS]) $(`s-${k}`).checked = !!s[k];
  const why = !s.show_me ? "위의 '내가 Karly를 켠 걸 보이기'를 켜야 쓸 수 있어요." : S.snap.conn?.state === "online" && !(S.snap.features || []).includes("now_song") ? "칼리 쪽을 새로 넣으면 쓸 수 있어요." : "";
  $("s-now_shown").disabled = !s.show_me; $("now-shown-why").textContent = why; $("now-shown-why").hidden = !why; renderNowAsk();
  if (!S.advEdit) {
    for (const k of ADV_KEYS) $(`s-${k}`).value = s[k] || "";
    for (const k of SECRET_KEYS) { $(`s-${k}`).value = s[k] ? "저장돼 있어요 (가려 둠)" : ""; $(`s-${k}`).placeholder = "비어 있어요"; }
  }
  if (!DIRTY.has("fade_s")) $("s-fade_s").value = s.fade_s ?? 5;
  showFade();
  $("first-gate").hidden = !!s.gate_url;
  for (const b of document.querySelectorAll(".seg button[data-mode]")) b.classList.toggle("on", b.dataset.mode === (s.bg_mode || "default"));
  $("bg-color-row").hidden = s.bg_mode !== "color"; $("bg-image-row").hidden = s.bg_mode !== "image";
  if (s.bg_mode === "color") renderSwatches("bg-color-row", COLORS, s.bg_color, "배경 색", (c) => ({bg_mode: "color", bg_color: c}));
  renderTaste(s); const bar = S.snap.app?.bar ?? null; $("own-bar-row").hidden = bar === null; $("own-bar-why").hidden = !(bar === false && s.own_bar);
  const pressed = (row, now) => { for (const b of document.querySelectorAll(`${row} button`)) { const on = b.dataset.to === now; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); } };
  $("mini-row").hidden = !S.snap.app?.mini; pressed("#mini-row", s.mini_size || "small"); pressed("#close-row", s.close_to || ""); pressed("#route-row", ["2", "3"].includes(s.yt_route) ? s.yt_route : "1");
  $("close-row").hidden = !S.snap.app?.stay;
  if (document.activeElement !== $("lib-folder")) $("lib-folder").value = s.music_dir || "";
  const row = $("account-row"); row.replaceChildren();
  if (s.logged_in) row.append(el("span", {class: "muted small", text: `로그인됨${S.snap.me?.name ? ` (${S.snap.me.name})` : ""}`}),
    el("button", {class: "btn ghost small", text: "이 기기 로그아웃", onclick: async () => { await call("logout"); toast("로그아웃했어요."); }}));
  else row.append(el("button", {class: "btn discord small", text: "로그인", onclick: () => setView("lock")}));
  $("version-line").textContent = `지금 버전 ${S.snap.app.version}`;
}
function showFade() {
  const n = Number($("s-fade_s").value); $("fade-num").textContent = n ? `${n}초` : "끔";
  $("fade-note").textContent = n ? "끝나 가는 곡이 작아지면서 다음 곡이 커져요. 다음을 누르거나 멈출 때는 바로 바뀌어요. 공유 중에는 겹치지 않고, 끝이 작아졌다가 다음 곡이 커지며 시작해요." : "곡이 끝까지 나온 뒤 다음 곡이 시작돼요.";
}
function renderLib() {
  const list = $("lib-list"); list.replaceChildren(); const q = $("lib-filter").value.trim().toLowerCase();
  const rows = S.lib.filter((f) => !q || f.name.toLowerCase().includes(q) || (f.folder || "").toLowerCase().includes(q)).slice(0, 500);
  for (const f of rows) list.append(trackRow({title: f.name, folder: f.folder, path: f.path}, 0, false, () => call("add_files", {files: [f.path], play: true}),
    el("button", {class: "btn ghost small", text: "대기열에", onclick: () => call("add_files", {files: [f.path]}).then(() => toast("대기열에 넣었어요."))})));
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
function setTint(c) { clearTimeout(S.tintT); S.tintT = 0; if (S.tint === c) return; S.tint = c; if (S.snap?.settings?.accent === "cover") applyLook(); }
function noTint() { if (!S.tintT) S.tintT = setTimeout(() => setTint(""), 2500); }

// 사진 위: 어두운 막을 덮고 글씨를 밝게. 막의 세기는 사진 밝기(0~255)로 정함
const OVER_IMAGE = {"--side": "rgba(10,10,13,.62)", "--aside": "rgba(10,10,13,.5)", "--side-solid": "#121217", "--card": "rgba(16,16,22,.72)", "--card2": "rgba(255,255,255,.12)", "--hover": "rgba(255,255,255,.08)",
  "--field": "rgba(10,10,14,.7)", "--btn": "rgba(20,19,28,.8)", "--tag": "rgba(37,30,62,.9)", "--line": "rgba(255,255,255,.12)", "--line2": "rgba(255,255,255,.14)", "--field-line": "rgba(255,255,255,.26)",
  "--text": "#f6f5fa", "--sub": "#e6e4ee", "--muted": "#d3d0de", "--dim": "#c4c1d0", "--accent-text": "#cbb9ff"};
// 사진 위에서 가장 밝은 자리(#c4c1d0 글씨가 겨우 4.5인 밝기)를 바탕으로 봄
function overImage(pt) { if (!pt) return OVER_IMAGE; const a = accentOn(pt, ["#515158"]); return {...OVER_IMAGE, "--accent": a.fill, "--accent-ink": a.ink, "--accent-text": a.text, "--tag": mix(pt, "#16161c", 0.74), "--tag-ink": "#ffffff"}; }
const shadeFor = (bright) => Math.max(0.35, Math.min(0.8, (bright - 72) / Math.max(1, bright - 16)));
const LOOK_VARS = [...new Set([...Object.keys(palette("#000000")), ...Object.keys(overImage("#000000")), ...Object.keys(accentVars("#000000")), "--shade", "--bg-img"])];
function applyLook(preview) {                                                         // preview: 색 창에서 고르는 동안 저장하지 않고 보여 줄 값
  if (!S.snap?.settings) return;
  const s = {...S.snap.settings, ...preview}, color = s.bg_color, mode = s.bg_mode, pt = accentNow(s), st = document.documentElement.style;
  const img = mode === "image" && s.bg_image, vars = img ? {...overImage(pt), "--shade": String(s.bg_shade ?? 0.7), "--bg-img": `url("/background?k=${encodeURIComponent(KEY)}&v=${encodeURIComponent(s.bg_image)}")`}
    : mode === "color" && isColor(color) ? palette(color, pt) : {};
  Object.assign(vars, accentVars(pt));
  for (const k of LOOK_VARS) if (k in vars) st.setProperty(k, vars[k]); else st.removeProperty(k);
  st.colorScheme = !img && vars["--text"] && lum(vars["--text"]) < 0.2 ? "light" : "dark";      // 스크롤 막대의 색
  showGlow(); $("bg").hidden = !img; $("bg").classList.toggle("blur", !!s.bg_blur); applyTaste();
  applyPanels(); if (!preview) applyBar(vars, img);
}
// 줄을 끄고 있어도 색은 알려 줌: 작업표시줄의 작은 플레이어와 메뉴가 씀
// 맨 위 줄: 창에 직접 그려서(frame.py) 이 화면에는 없음. 여기서는 색만 알려 주고, 그 줄에 이름이 있으니 왼쪽 위의 이름을 뺌
function applyBar(vars, img) {
  const bar = S.snap.app?.bar, on = bar === true, tells = typeof bar === "boolean", c = document.documentElement.classList; c.toggle("own-bar", on); c.toggle("over-image", !!img);
  const look = `${img ? "#121217" : vars["--side"] || "#0a0a0d"} ${vars["--text"] && !img ? vars["--text"] : "#eceaf2"}`;
  if (tells && S.bar !== look && /^#[0-9a-f]{6} #[0-9a-f]{6}$/i.test(look)) { const [bg, fg] = look.split(" "); call("window_bar", {bg, fg}); }
  S.bar = tells ? look : "";
}
function look(changes) { Object.assign(S.snap.settings, changes); applyLook(); renderSettings(); renderUpdate(); if ("chat_tip" in changes) { renderChat(); renderRooms(); } return call("set_look", {changes}); }

// ---- 취향: 포인트 색, 재생 화면 모양, 움직임, 글자 크기. 값이 이상하면 처음 모양으로
const TASTE = {now_shape: ["record", "square", "cover"], motion: ["normal", "off", "more"], title_size: ["m", "s", "l", "xl"], lyric_size: ["m", "s", "l", "xl"], app_icon: ["violet", "pink", "bright"]};      // 맨 앞이 처음 값
const SIZES = {s: 0.85, m: 1, l: 1.2, xl: 1.45};
const LOOK_START = {bg_mode: "default", accent: "", now_shape: "record", motion: "normal", title_size: "m", lyric_size: "m", app_icon: "violet", up_split: 0, chat_tip: true, own_bar: true};
function taste(key, s = S.snap?.settings || {}) { return TASTE[key].includes(s[key]) ? s[key] : TASTE[key][0]; }
function applyTaste() {
  document.documentElement.dataset.motion = taste("motion"); $("main").dataset.shape = taste("now_shape");
  const v = $("view-now").style, ls = SIZES[taste("lyric_size")]; v.setProperty("--ls", ls); if (S.ls !== ls) { S.ls = ls; S.autoKey = ""; fitLyrics(); }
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
async function useImage(file) {
  if (!file) return;
  try {
    const url = await new Promise((ok, no) => { const f = new FileReader(); f.onload = () => ok(f.result); f.onerror = no; f.readAsDataURL(file); });
    const im = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = url; });
    const k = Math.min(1, 1920 / Math.max(im.naturalWidth, im.naturalHeight));
    const draw = (w, h) => { const c = document.createElement("canvas"); c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h));
      const g = c.getContext("2d"); g.fillStyle = "#0e0e12"; g.fillRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height); return [c, g]; };
    const [, g] = draw(32, 32), px = g.getImageData(0, 0, 32, 32).data, br = [];
    for (let i = 0; i < px.length; i += 4) br.push(0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]);
    const bright = br.sort((a, b) => a - b)[Math.floor(br.length * 0.95)];
    const [c] = draw(im.naturalWidth * k, im.naturalHeight * k);
    let blob = null;
    for (const q of [0.86, 0.7, 0.5, 0.3]) { blob = await new Promise((ok) => c.toBlob(ok, "image/jpeg", q)); if (blob && blob.size < 1900000) break; }
    const r = await (await fetch(`/background?shade=${shadeFor(bright).toFixed(2)}`, {method: "POST", headers: {"X-Karly-Key": KEY}, body: blob})).json();
    toast(r.ok ? "배경을 바꿨어요." : r.message);
  } catch { toast("이 사진은 열지 못했어요. JPG나 PNG로 해 주세요."); }
}

// 창 접기: 고른 대로 두되, 가운데 칸이 너무 좁아지면 저절로 접음(고른 값은 그대로 기억)
const SIDE_W = 224, SIDE_RAIL = 56, ASIDE_W = 300, ASIDE_RAIL = 44, MAIN_MIN = 440;
function panels(w, wantSide, wantAside) {
  const side = wantSide && w - SIDE_W - ASIDE_RAIL >= MAIN_MIN;
  return {side, aside: wantAside && w - (side ? SIDE_W : SIDE_RAIL) - ASIDE_W >= MAIN_MIN};
}
function wants() { const s = S.snap?.settings || {}; return [s.side_open !== false, s.aside_open !== false]; }
function asideVisible() { return !!S.panels?.aside || S.peek === "aside"; }
function applyPanels() {
  const w = window.innerWidth, sh = $("shell"), [ws, wa] = wants(), p = S.panels = panels(w, ws, wa);
  if (S.peek && panels(w, ws || S.peek === "side", wa || S.peek === "aside")[S.peek]) S.peek = null;      // 넓어지면 겹쳐 뜬 창은 닫음
  sh.classList.toggle("side-rail", !p.side && S.peek !== "side"); sh.classList.toggle("side-peek", S.peek === "side");
  sh.classList.toggle("aside-rail", !p.aside && S.peek !== "aside"); sh.classList.toggle("aside-peek", S.peek === "aside");
  const t = p.side || S.peek === "side" ? "메뉴 접기" : "메뉴 펼치기"; $("side-fold").title = t; $("side-fold").setAttribute("aria-label", t);
  if (asideVisible()) { $("rail-chat-dot").hidden = true; const up = [roomNow()].filter((i) => S.unread[i]); if (up.length) { for (const i of up) delete S.unread[i]; renderRooms(); } }
  if (S.boxOpen) openShareBox(false); fitSide(); fitNow();
}
function togglePanel(name) {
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
const UP_LINE = 32;
function upCols(w) { return Math.max(1, Math.min(4, Math.floor((w + 10) / 250))); }
function nextShape(w, free, n) {
  const cols = upCols(w), rows = Math.min(4, Math.floor((free + UP_LINE - 28 + 10) / 74));
  return rows < 1 || !n ? {line: true, count: 1, cols: 1} : {line: false, count: Math.min(n, rows * cols), cols: Math.min(cols, Math.max(2, n))};
}
function grow(w, h) { return Math.round(Math.max(1, Math.min(2, w / 900, h / 680)) * 100) / 100; }            // 큰 창에서 얼마나 키울지
// 창 크기만 보고 정하는 처음 모양. 끄는 선을 옮겼으면 이 모양에서 얼마나 달라졌는지로 정함(fitSplit)
function setShape(m, shape, k) {
  for (const c in shape) m.classList.toggle(c, shape[c]);
  const root = $("view-now").style; root.setProperty("--k", k); root.setProperty("--kc", Math.round((1 + (k - 1) * 0.6) * 100) / 100); m.classList.toggle("big", k > 1);
}
const coverOnly = () => taste("now_shape") === "cover";
// 제목 크기: 고른 크기가 자리에 안 들어가면 들어갈 때까지만 줄임
function fitTitle(v, room) { let t = SIZES[taste("title_size")]; for (;;) { v.style.setProperty("--ts", t); if (t <= 1 || $("np-info").offsetHeight <= room) return; t = Math.max(1, Math.round((t - 0.1) * 100) / 100); } }
function restOf(v, gap) { let used = 0; for (const c of v.children) if (c.id !== "now-top" && c.id !== "up-next" && c.offsetHeight) used += c.offsetHeight + gap; return used; }      // 가사가 쓰는 높이
function fitAuto(m, v, n, low = Infinity) {
  const root = v.style, W = m.clientWidth, H = m.clientHeight + $("player").offsetHeight, shape = nowShape(W, Math.min(H, low)), wide = grow(W, H), k = Math.min(wide, grow(W, Math.min(H, low))), nowW = wide > 1 ? Math.round(900 * wide) : 0;
  m.classList.remove("roomy", "split"); setShape(m, shape, k); root.setProperty("--now-w", nowW ? `${nowW}px` : "none");
  const gap = parseFloat(getComputedStyle(v).rowGap) || 0, used = restOf(v, gap) + UP_LINE + gap;                 // 다음 곡 한 줄 자리는 늘 남겨 둠
  const cs = getComputedStyle(m), w = Math.min(wide > 1 ? 900 * wide : 1e4, W - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)), inner = m.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  const h = inner - used, alone = coverOnly(); fitTitle(v, shape.stack ? h * 0.45 : h);
  const infoH = $("np-info").offsetHeight, rec = recordSize(shape.stack, w, h, infoH, k, alone);
  root.setProperty("--rec", `${rec}px`);
  const free = h - (shape.stack && !alone ? rec + $("np-info").offsetHeight + 16 : Math.max(rec, $("np-info").offsetHeight)), less = SPLIT_STEPS.find((x) => x < Math.min(H, low));
  if (free < -1 && less) return fitAuto(m, v, n, less);                                      // 자리가 모자라면 잘리지 않게 더 낮은 창의 모양으로(가사 줄, 딱지, 글씨부터 줄임)
  if (free < -1 && !shape.stack) root.setProperty("--rec", `${Math.max(56, Math.min(rec, Math.floor(h)))}px`);          // 가장 작은 창: 레코드라도 조금 더 줄임
  const u = nextShape(w, free, n);
  m.style.setProperty("--pad-t", cs.paddingTop); m.style.setProperty("--pad-b", cs.paddingBottom);
  return {W, H, w, inner, gap, k, rec, u, alone, stack: shape.stack, up: upHeight(u, free)};
}
// ---- 플레이어와 다음 곡 사이의 끄는 선. 정한 높이는 창에 대한 비율(설정 up_split)로 기억하고, 0이면 처음 모양
const UP_CARDS = 92, UP_MAX = 100;                                              // 카드 한 줄이 다 보이는 높이, 한 번에 그리는 곡 수
function upHeight(u, free) { const h = u.line ? UP_LINE : 28 + Math.ceil(u.count / u.cols) * 74 - 10; return h + Math.max(0, free + UP_LINE - h) / 2; }      // 처음 모양에서 선부터 바닥까지(아래 남는 자리도)
function upSnap(px) { return px < (UP_LINE + UP_CARDS) / 2 ? UP_LINE : Math.max(UP_CARDS, Math.round(px)); }          // 카드가 잘려 보이는 높이는 건너뜀
// 다음 곡이 늘어난 만큼 창이 낮아진 것처럼(H) 플레이어를 줄이고, 줄어든 만큼 레코드를 더 크게
const SPLIT_STEPS = [1000, 840, 680, 619, 469, 280];                            // 그래도 자리가 모자라면 이 높이의 모양으로 한 단계씩 더 줄임
function splitShape(a, up, H) {
  const more = up < a.up && H >= a.H ? (a.up - up) / Math.max(1, a.up - UP_LINE) : 0, shape = nowShape(a.W, H);
  const big = shape.stack ? Math.min(360, a.w * 0.8) : Math.min(360 * a.k, a.w * 0.5);
  return {shape, k: Math.min(a.k, grow(a.W, H)), gap: Math.round(12 + Math.max(0, a.gap - 12) * Math.max(0, Math.min(1, (H - 470) / Math.max(1, a.H - 470)))),
    cap: more ? a.rec + Math.max(0, big - a.rec) * more : Math.max(72, a.rec - (a.rec - 80) * Math.max(0, up - a.up) / Math.max(1, a.inner - 90 - a.up)), roomy: more > 0.5 && H >= 620, ...(a.alone ? {cap: Math.max(72, Math.min(COVER_MAX, a.w, a.rec + a.up - up))} : {})};
}
function fitSplit(m, v, a, want, n) {
  const ask = upSnap(want * a.inner), root = v.style, info = $("np-info"); m.classList.add("split");
  let up = ask, H = Math.max(280, a.H - Math.max(0, ask - a.up));
  for (;;) {
    const g = splitShape(a, ask, H), stack = g.shape.stack && !a.alone; setShape(m, g.shape, g.k); m.classList.toggle("roomy", g.roomy); root.setProperty("--vg", `${g.gap}px`); root.setProperty("--rec", `${Math.floor(g.cap)}px`);
    fitTitle(v, stack ? (a.inner - ask) * 0.4 : Math.max(72, a.inner - ask - restOf(v, g.gap) - g.gap));
    const infoH = info.offsetHeight, side = stack ? infoH + (parseFloat(getComputedStyle(info.parentNode).rowGap) || 0) : 0, need = stack ? 72 + side : Math.max(72, infoH);
    const room = a.inner - restOf(v, g.gap) - g.gap; up = ask;
    const low = SPLIT_STEPS.find((h) => h < H);
    if (low && room - up < Math.max(need, side + g.cap * 0.8)) { H = low; continue; }                     // 레코드가 갑자기 작아졌다 커지지 않게 미리 줄임
    if (room - up < need) {
      up = room - need < UP_CARDS ? UP_LINE : Math.floor(room - need);                                             // 제목과 가사가 밀려나기 전에 멈춤
    }
    root.setProperty("--rec", `${Math.floor(Math.max(72, Math.min(g.cap, room - up - side)))}px`); root.setProperty("--up-h", `${up}px`); break;
  }
  if (up === UP_LINE && ask > UP_LINE) return fitSplit(m, v, a, UP_LINE / a.inner, n);                       // 더 보일 자리가 없는 창이면 플레이어도 줄이지 않음
  const line = up === UP_LINE; drawNext(line, line ? 1 : Math.min(n, UP_MAX), line ? 1 : Math.min(upCols(a.w), Math.max(2, n)));
  return up;
}
function fitNow() {
  const m = $("main"); if (S.view !== "now" || !m.clientWidth) { m.classList.remove("short", "tiny", "low", "stack", "slim", "roomy", "split"); S.fitKey = ""; m.classList.toggle("narrow", m.clientWidth < 560); return; }
  const v = $("view-now"), n = S.snap ? nextUp(S.snap).length : 0;
  const want = n ? S.split ?? (S.snap.settings?.up_split || 0) : 0, key = [m.clientWidth, m.clientHeight, $("lyrics").hidden, taste("now_shape"), taste("title_size"), S.ls].join();
  // 같은 곡이면 알림이 뜨거나 딱지가 사라져도 크기를 다시 정하지 않음(거절당한 곡을 다시 찾는 동안 커졌다 작아졌다 하지 않게). 글이 늘어 자리가 모자랄 때만 다시
  const info = $("np-info"), song = [key, want, S.songId, $("np-title").textContent, S.snap?.player.speed].join(), all = `${song},${Math.min(n, 16)}`;
  if (S.fitKey === all && info.offsetHeight <= S.infoH) { const [line, cols] = S.drawn; drawNext(line, line ? 1 : want ? Math.min(n, UP_MAX) : S.auto.u.count, cols); return; }
  if (S.fitKey !== all && S.infoKey !== song || S.fitKey === all) info.style.minHeight = "";
  S.fitKey = all; S.infoKey = song;
  $("up-grip").hidden = !n;
  if (!want || S.autoKey !== `${key},${Math.min(n, 16)}`) { S.auto = fitAuto(m, v, n); S.autoKey = `${key},${Math.min(n, 16)}`; }
  S.up = want ? fitSplit(m, v, S.auto, want, n) : S.auto.up;
  if (!want) drawNext(S.auto.u.line, S.auto.u.count, S.auto.u.cols);
  S.infoH = info.offsetHeight; info.style.minHeight = `${S.infoH}px`;
  $("up-grip").setAttribute("aria-valuenow", String(Math.round(S.up / S.auto.inner * 100)));
  if (S.ls > 1) fitLyrics();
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
    if (step && S.up === now) moveSplit(step > 0 ? Math.max(UP_CARDS, now + step) : 1);                             // 건너뛰는 높이에 걸리면 그 너머로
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
    const d = Math.hypot((x / (w - 1) - 0.42) / 0.62, (y / (h - 1) - 0.45) / 0.6);
    for (let c = 0; c < 3; c++) px[i + c] = a[i + c] * f; px[i + 3] = 255 * Math.max(0, 1 - d) ** 0.8; }
}
function drawGlow(im) {
  try { const c = $("glow"), g = c.getContext("2d", {willReadFrequently: true}); g.clearRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height);
    const d = g.getImageData(0, 0, c.width, c.height); setTint(coverTint(d.data)); glowPixels(d.data, c.width, c.height); g.putImageData(d, 0, 0); S.glow = true; } catch { S.glow = false; noTint(); }
  showGlow();
}
function showGlow() { const m = S.snap?.settings?.bg_mode || "default"; $("glow").hidden = !(S.glow && S.view === "now" && m === "default"); }

// 유튜브의 4:3 그림은 위아래 검은 띠가 그려져 있어서 조금 키워 띠를 밖으로 밀어냄
function hasBars(t, w, h) { return t.kind === "web" && /youtu/.test(t.page_url || "") && Math.abs(w / h - 4 / 3) < 0.03; }

// 맨 아래 소식 줄: 새 버전이 나왔으면 그 소식, 아니면 이 버전에서 달라진 것
function tickerLine(snap, dismissed) {
  const u = snap.update || {};
  // 뒤에서 알아서 받는 동안에는 말없이, 다 되면 한 줄로
  if (u.available && !u.required && !dismissed && u.state === "ready" && u.later) return {update: true, items: ["새 업데이트가 준비됐어요. 앱을 껐다 켜면 적용돼요"]};
  if (u.available && !u.required && !dismissed && !u.quiet) return {update: true, items: [u.latest ? `새 버전 ${u.latest} 나왔어요. 지금 쓰는 버전은 ${snap.app.version}이에요.` : "새 버전이 나왔어요."]};
  const news = snap.app?.news || [];
  return snap.settings?.ticker !== false && news.length ? {update: false, items: news.map((n, i) => i ? n : `${snap.app.version}에서 달라진 것 · ${n}`)} : null;
}
const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
const NEWS_PX = 22;                                                                 // 소식 줄이 1초에 지나가는 거리. 45는 읽기 전에 지나갔음
function setTicker(items) {
  const key = items.join("|"); if (S.tickerKey !== key) { S.tickerKey = key; S.tickerI = 0; S.tickerItems = items; }
  const text = calm.matches ? items[S.tickerI % items.length] : items.join("   ·   ");
  if ($("tk-a").textContent !== text) { $("tk-a").textContent = $("tk-b").textContent = text; $("tk-view").title = calm.matches ? text : ""; }
  const mv = $("tk-move").style; mv.setProperty("--tk-w", `${$("tk-view").clientWidth}px`);
  const wide = $("tk-a").offsetWidth; if (wide) mv.setProperty("--tk-s", `${Math.round(wide / NEWS_PX)}s`);
}
setInterval(() => { if (calm.matches && S.tickerItems && !$("ticker").hidden) { S.tickerI++; setTicker(S.tickerItems); } }, 8000);   // 움직임을 줄인 PC에서는 한 줄씩 바꿔 보여 줌

// ---------------- 보기와 창
function setView(v) {
  if (locked() ? v !== "settings" : v === "lock") v = locked() ? "lock" : "now";
  if (v !== S.view) S.openSong = S.openRow = S.sel = null;
  S.view = v;
  for (const b of document.querySelectorAll(".nav-item")) b.classList.toggle("active", b.dataset.view === v);
  for (const sec of document.querySelectorAll(".view")) sec.hidden = sec.id !== `view-${v}`;
  if (v === "library") loadLib();
  if (v === "settings") showCache();
  if (v === "find") { renderFind(); $("find-input").focus(); $("find-input").select?.(); }
  if (v === "mine") { S.openSinger = null; renderMine(); loadMine(); }
  if (v === "pick") { renderPick(); call("lib_refresh"); }          // 디스코드에서 바꾼 것도 보이게 열 때 한 번 새로 받음
  if (S.peek === "side") S.peek = null;
  showGlow(); applyPanels();
}
function setTab(t) {
  S.tab = t;
  for (const b of document.querySelectorAll(".tab")) b.classList.toggle("active", b.dataset.tab === t);
  for (const id of ["chat", "people"]) $(`tab-${id}`).hidden = id !== t || !!S.snap?.rooms?.on;
}
// 접속 주소를 바꿀 때: 비워 두면 그대로, 새 주소에 지문이 없으면 옛 지문은 버림(같은 주소면 그대로)
function gateChange(addr, pin, s) {
  addr = addr.trim(); pin = pin.trim();
  if (!addr) return pin ? {pin} : {};
  return {gate_url: addr, pin: pin || (addr === s.gate_url ? s.pin || "" : "")};
}
function setAdv(on) {
  S.advEdit = on; $("adv-edit").hidden = on; $("adv-save").hidden = $("adv-cancel").hidden = !on;
  for (const k of [...ADV_KEYS, ...SECRET_KEYS]) $(`s-${k}`).readOnly = !on;
  if (on) for (const k of SECRET_KEYS) { const i = $(`s-${k}`); i.value = ""; i.placeholder = S.snap.settings[k] ? "저장돼 있어요. 바꿀 때만 새로 붙여넣어요" : k === "pin" ? "접속 주소 한 줄에 같이 들어 있으면 비워 둬요" : "서버에서 받은 한 줄을 그대로 붙여넣어요"; }
  else renderSettings();
}
const sizeText = (n) => n < 1e6 ? `${Math.round(n / 1e3)}KB` : n < 1e9 ? `${(n / 1e6).toFixed(n < 1e7 ? 1 : 0)}MB` : `${(n / 1e9).toFixed(1)}GB`;
async function showCache(r) { r = r || await call("cache_info"); if (r.ok) $("cache-size").textContent = `지금 ${sizeText(r.bytes)} 쓰는 중`; }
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
async function loadLib() { const r = await call("library"); S.lib = r.files || []; $("lib-msg").textContent = r.message || `${S.lib.length}곡`; renderLib(); }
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
  const box = $("share-state"), go = $("share-go");
  if (!quiet) { go.disabled = true; box.className = "share-state"; box.textContent = gid ? "칼리에게 확인하는 중…" : "서버를 골라 주세요."; }
  if (!gid) return;
  let r; try { r = await call("check_share", {guild_id: gid}); } catch { r = {ok: false, message: "앱이 대답하지 않아요."}; }
  if (n !== S.shareN || $("share-modal").hidden) return;                          // 그 사이 다른 서버를 골랐거나 창을 닫음
  go.disabled = !canShare(r);
  S.shareT = setTimeout(() => { if (!$("share-modal").hidden) refreshShareState(true); }, 3000);
  box.textContent = r.ok ? `${r.channel_name ? r.channel_name + "에 있어요. " : ""}${r.mine ? "칼리가 내 곡을 이어서 틀고 있어요. 같은 곡이면 그 자리부터 이어받고, 다른 곡이면 그 뒤에 나와요." : r.busy ? "지금 누가 송출 중이라 대기열에 들어가요." : "바로 틀 수 있어요."}` : (r.message || "");
  box.className = "share-state " + (r.ok ? "ok" : r.ok === false ? "bad" : "");
  $("share-kbps").textContent = r.bitrate_k ? `이 방은 ${r.bitrate_k}kbps` : "방 설정";
}

const ACTIONS = {
  shuffle: async () => { const r = await call("set_mode", {shuffle: !S.snap.shuffle}); toast(r.ok ? (S.snap.shuffle ? "섞어서 재생해요. 지금 곡 다음부터 섞여요." : "원래 순서로 재생해요.") : r.message); },
  repeat: async () => { const m = (REPEAT[S.snap.repeat] || REPEAT.off)[1], r = await call("set_mode", {repeat: m}); toast(r.ok ? {off: "반복을 껐어요.", one: "이 곡만 반복해요.", all: "대기열 전체를 반복해요."}[m] : r.message); },
  more: () => openMore($("more-panel").hidden),
  outputs: () => openOut($("out-panel").hidden),
  speed_normal: () => pickSpeed(1, 0),
  fav: () => { const t = cur(); if (t) return toggleFav(songOf(t)); },
  mp3: async () => { if (S.mp3?.busy) return call("stop_mp3"); const r = await call("save_mp3"); toast(r.message); },
  open_pl: () => { const t = cur(); if (!t) return toast("먼저 곡을 골라 주세요."); openMore(false); openPlModal(songOf(t)); },
  lyric_sync: async (a) => { const d = Number(a.dataset.ms), r = await call("set_lyric_sync", {ms: d ? (S.snap.lyrics?.offset_ms || 0) + d : 0}); if (!r.ok) toast(r.message); },
  clear_queue: async () => { const r = await call("clear_queue"); toast(r.removed ? `${r.removed}곡을 뺐어요.${cur() ? " 지금 곡은 그대로 있어요." : ""}` : "뺄 곡이 없어요."); },
  toggle: () => call("toggle"), next: () => call("next"), prev: () => call("prev"),
  open_share: () => { const t = cur(); if (!t) return toast("먼저 곡을 골라 주세요.");
    $("share-track").textContent = `${t.title}${t.artist ? " · " + t.artist : ""}`; renderGuilds(); show("share-modal"); renderPartyPick(); refreshShareState(); },
  party_start: async () => { const users = picked(); if (!users.length) return; const more = S.snap.party?.role === "host", r = await call("party_start", {users}); if (!r.ok) return toast(r.message);
    S.picks.clear(); hide("share-modal"); renderRooms(); toast(r.message || (more ? "초대를 더 보냈어요." : "초대를 보냈어요. 받으면 같이 들려요.")); },
  party_leave: () => call("party_leave"),
  now_yes: async () => { const r = await call("save_settings", {changes: {now_shown: true}}); toast(r.ok ? "켰어요. 이제 듣는 곡이 친구에게 보여요." : r.message); },
  now_no: async () => { const r = await call("save_settings", {changes: {now_shown: false}}); toast(r.ok ? "안 보여 줄게요. 설정의 다 같이 듣기에서 켤 수 있어요." : r.message); },
  copy_link: async () => { const r = await call("share_link"); if (!r.ok) return toast(r.message);
    await copyText(r.text); $("copied-text").textContent = r.text; $("copied-note").textContent = r.note || "디스코드 채팅창에 붙여넣으면 돼요.";
    hide("share-modal"); show("copied-modal"); },
  start_together: async () => { const gid = $("share-guild").hidden ? $("share-guild-id").value.trim() : $("share-guild").value;
    const r = await call("start_together", {guild_id: gid}); if (!r.ok) return toast(r.message); hide("share-modal"); if (S.snap.rooms?.on) setRoom(gid); else setTab("chat"); },
  share_box: () => openShareBox(!S.boxOpen), resend: () => call("resend"), handoff: async () => { const r = await call("handoff"); if (r.message) toast(r.message); },
  stop_together: () => call("stop_together"),
  leave: (a) => { const keep = $("leave-keep").checked; hide("leave-modal"); call("close_app", {mode: a.dataset.to, keep}); if (a.dataset.to === "quit") toast("앱을 끄는 중이에요."); },
  close_to: async (a) => { const r = await call("save_settings", {changes: {close_to: a.dataset.to}}); if (!r.ok) toast(r.message); },
  yt_route: async (a) => { const r = await call("save_settings", {changes: {yt_route: a.dataset.to}}); if (!r.ok) toast(r.message); },
  mini_size: async (a) => { const r = await call("save_settings", {changes: {mini_size: a.dataset.to}}); if (!r.ok) toast(r.message); },
  ask_no: (a, e) => { if (e.detail < 2) endAsk(); },      // 두 번 누르기의 둘째는 이 창을 보고 누른 것이 아님
  ask_yes: (a, e) => { if (e.detail < 2) endAsk(true); },
  close_modal: () => { endAsk(); if (!$("leave-modal").hidden) call("close_app", {mode: "stay"}); document.querySelectorAll(".modal").forEach((m) => (m.hidden = true)); },
  login: async () => { if (Date.now() - (S.loginAt || 0) < 3000) return; S.loginAt = Date.now();   // 빠르게 두 번 누른 건 한 번으로
    $("login-err").textContent = "브라우저에서 디스코드 승인 화면을 열었어요. 승인하고 돌아오세요. 안 보이면 다시 눌러 주세요."; const r = await call("login");
    if (r.reason === "replaced") return;                       // 새로 연 로그인 쪽이 결과를 알려 줌
    $("login-err").textContent = r.ok ? "" : r.message; },
  recheck: async (a) => { a.disabled = true; $("login-err").textContent = "확인하는 중…"; try { const r = await call("recheck"); $("login-err").textContent = r.message || ""; } finally { a.disabled = false; } },
  lock_out: async () => { await call("logout"); }, lock_addr: () => { S.lockAddr = true; renderLock(); $("lock-gate-input").focus(); },
  save_field: async (a) => { const k = a.dataset.key, r = await call("save_settings", {changes: {[k]: $(`s-${k}`).value}}); if (r.ok) DIRTY.delete(k); toast(r.ok ? "저장했어요." : r.message); },
  adv_edit: () => setAdv(true), adv_cancel: () => setAdv(false),
  adv_save: async () => { const ch = {}; for (const k of ADV_KEYS) ch[k] = $(`s-${k}`).value;
    Object.assign(ch, gateChange($("s-gate_url").value, $("s-pin").value, S.snap.settings));
    const r = await call("save_settings", {changes: ch}); if (r.ok) setAdv(false); toast(r.ok ? "저장했어요." : r.message); },
  fold_side: () => togglePanel("side"), fold_aside: () => togglePanel("aside"),
  bg_mode: (a) => { const m = a.dataset.mode, s = S.snap.settings; if (m === "image" && !s.bg_image) return $("bg-file").click();
    look(m === "color" ? {bg_mode: m, bg_color: s.bg_color || COLORS[1][0]} : {bg_mode: m}); },
  taste: (a) => { const k = a.dataset.set, v = a.dataset.v; look({[k]: k === "accent" && v === "color" ? POINTS[0][0] : v}); },
  hide_chat_tip: () => { look({chat_tip: false}); toast("설정의 화면에서 다시 켤 수 있어요."); },
  look_start: () => { look(LOOK_START); toast("화면을 처음 모양으로 돌렸어요. 고른 사진은 남아 있어요."); },
  pick_bg: () => $("bg-file").click(), clear_bg: () => call("clear_background"),
  hide_ticker: () => { if (tickerLine(S.snap, S.updateDismissed)?.update) { S.updateDismissed = true; return renderUpdate(); } look({ticker: false}); toast("설정의 화면에서 다시 켤 수 있어요."); },
  check_gate: async () => { $("gate-check").textContent = "확인 중…"; const r = await call("check_gate"); $("gate-check").textContent = r.message; },
  update_now: async () => { hide("required-modal"); if (!S.snap.update.available && ["newest", "unknown", "failed"].includes(S.snap.update.state)) return askUpdate(); const r = await call("update_now"); if (!r.ok) toast(r.message); },
  update_go: async () => { hide("update-modal"); const r = await call("update_now", {confirmed: true}); if (!r.ok) toast(r.message); },
  open_download: async () => { const r = await call("open_download"); if (!r.ok) toast(r.message); },
  pick_files: async () => { const r = await call("pick", {what: "files"}); if (r.unsupported) return toast("이 창에서는 파일 고르기를 못 해요. 내 음악 폴더를 써 주세요.");
    if (r.paths?.length) { const n = await call("add_files", {files: r.paths}); toast(`${n.value || 0}곡을 넣었어요.`); } },
  pick_folder: async () => { const r = await call("pick", {what: "folder"}); if (r.paths?.[0]) { $("lib-folder").value = r.paths[0]; ACTIONS.save_folder(); } },
  save_folder: async () => { await call("save_settings", {changes: {music_dir: $("lib-folder").value}}); loadLib(); },
  emoji: () => { $("emoji-tray").hidden = !$("emoji-tray").hidden; },
  close_hide: () => { hide("close-modal"); call("close_app", {mode: "hide"}); },
  close_handoff: () => call("close_app", {mode: "handoff"}),
  clear_cache: async (a) => { a.disabled = true; try { const r = await call("clear_cache"); toast(r.ok ? "캐시를 비웠어요." : r.message); if (r.ok) showCache(r); } finally { a.disabled = false; } },
  discord_tip_ok: () => call("save_settings", {changes: {discord_start_told: true}}),
  discord_tip_off: async () => { const r = await call("save_settings", {changes: {discord_start_told: true, discord_start: false}}); toast(r.ok ? "껐어요. 설정에서 다시 켤 수 있어요." : r.message); },
  wipe: () => show("wipe-modal"),
  wipe_yes: async () => { const r = await call("wipe"); hide("wipe-modal"); toast(r.ok ? "모두 지웠어요. 앱을 닫아요." : "지우지 못했어요."); },
};
document.addEventListener("click", (e) => { closeTrays(e.target); if (S.pop && !$("react-pop").contains(e.target) && !(e.target.closest?.("[data-k=emo]") && e.target.closest(".msg")?.dataset.mid === String(S.pop.id))) closePop(); }, true);      // 누른 것이 제 일을 하며 화면을 다시 그리기 전에 봄
document.addEventListener("click", (e) => {
  if (S.boxOpen && e.target.isConnected && !e.target.closest("#live-box, #share-pill")) openShareBox(false);
  if (!e.composedPath?.().some((x) => ["out-panel", "out-btn", "more-out"].includes(x.id))) openOut(false);      // 누른 것이 그새 다시 그려져 사라졌어도
  if (!e.target.closest("#more-panel, #more-btn") && !S.moreDown) openMore(false);      // 배속 막대를 끌다 창 밖에서 놓은 것은 안 닫음
  const a = e.target.closest("[data-act]"); if (a) { e.preventDefault(); ACTIONS[a.dataset.act]?.(a, e); return; }
  if (e.target === $("ask-modal")) { if (S.askDown && e.detail < 2) endAsk(); return; }      // 창 안에서 끌다 밖에서 놓은 것은 안 닫음
  const rail = e.target.closest("[data-rail]"); if (rail) { setTab(rail.dataset.rail); togglePanel("aside"); return; }
  if (S.peek && e.target === $("shell")) { S.peek = null; applyPanels(); return; }
  const v = e.target.closest("[data-view]"); if (v) { document.querySelectorAll(".modal").forEach((m) => (m.hidden = true)); setView(v.dataset.view); return; }
  if (e.target.closest("#sel-btn")) { recentLook(false); if (S.sel) selEnd(); else { selStart(); paintSel(); } return; }
  const sb = e.target.closest("[data-sel]"); if (sb?.closest(".sel-bar")) return void selAct(sb.dataset.sel);
  if (e.target.closest("#recent-btn")) return recentLook($("recent-menu").hidden);
  const lk = e.target.closest("[data-look]"); if (lk) { recentLook(false); $("recent-btn").focus(); if (S.snap.settings.recent_view !== lk.dataset.look) { S.snap.settings.recent_view = lk.dataset.look; renderPick(); $("main").scrollTop = 0; call("save_settings", {changes: {recent_view: lk.dataset.look}}); } return; }
  recentLook(false);
  const pk = e.target.closest("[data-pick]"); if (pk) { S.pickTab = pk.dataset.pick; S.openPl = S.openGenre = S.openSong = null; renderPick(); return; }
  const sp = e.target.closest("[data-span]"); if (sp) { S.mineSpan = sp.dataset.span; S.openSinger = S.openSong = null; renderMine(); loadMine(); return; }
  const t = e.target.closest("[data-tab]"); if (t) setTab(t.dataset.tab);
});
$("seek").addEventListener("input", () => { S.seeking = true; clearTimeout(S.seekT); S.seekT = setTimeout(endSeek, 4000); const t = cur(); if (t) $("t-pos").textContent = fmt($("seek").value / 1000 * t.duration_ms); });
for (const ev of ["pointerup", "pointercancel", "blur"]) (ev === "blur" ? $("seek") : document).addEventListener(ev, () => { if (S.seeking) setTimeout(endSeek, 150); });
$("seek").addEventListener("change", () => { const t = cur(); endSeek(); if (t) call("seek", {pos_ms: Math.round($("seek").value / 1000 * t.duration_ms)}); });
document.addEventListener("pointerdown", (e) => { S.moreDown = !!e.target.closest("#more-panel"); S.askDown = e.target === $("ask-modal"); }, true);
$("speed").addEventListener("input", (e) => pickSpeed(Number(e.target.value), 600));
$("speed").addEventListener("change", (e) => pickSpeed(Number(e.target.value), 250));
$("volume").addEventListener("input", () => { S.volTouched = true; $("vol-num").textContent = `${$("volume").value}%`; call("set_volume", {v: $("volume").value / 100}); });
$("add-form").addEventListener("submit", (e) => { e.preventDefault(); addWeb($("add-input")); });
$("find-form").addEventListener("submit", async (e) => { e.preventDefault(); const q = findText(); if (!isLinks(q)) return goFind(q); clearTimeout(FIND.wait); await addWeb($("find-input")); findNote(); });
$("find-input").addEventListener("input", typedFind);
$("pl-new-form").addEventListener("submit", async (e) => { e.preventDefault(); const where = $("pl-new-where").value, song = S.plSong, title = $("pl-new").value;
  const r = await call("lib_act", {op: "pl_create", where, title}); if (!r.ok) return toast(r.message);
  if (S.plMany) { const many = S.plMany; hide("pl-modal"); return addMany({op: "pl_add", where, pl: r.created}, many, `'${title.trim()}'`); }
  if ((await act("pl_add", {where, pl: r.created, song}, `'${title.trim()}'에 담았어요.`)).ok) hide("pl-modal"); });
$("chat-form").addEventListener("submit", async (e) => { e.preventDefault(); const text = expandEmojis($("chat-input").value, S.snap.chat.emojis); if (!text.trim()) return;
  if (text.length > 500) return toast("너무 길어요. 서버 이모지는 하나가 30자쯤으로 세어져요.");
  const r = await call("send_chat", {text}); if (r.ok) { $("chat-input").value = ""; drawDraft(); $("emoji-tray").hidden = true; oldChat.end(); } else if (r.message) toast(r.message); });
$("chat-input").addEventListener("input", drawDraft);
$("pair-form").addEventListener("submit", async (e) => { e.preventDefault(); const r = await call("pair", {code: $("pair-code").value});
  $("login-err").textContent = r.ok ? "" : r.message; });
$("lock-gate").addEventListener("submit", async (e) => { e.preventDefault(); const v = $("lock-gate-input").value; if (!v.trim()) return;
  const r = await call("save_settings", {changes: gateChange(v, "", S.snap.settings)}); if (!r.ok) { $("login-err").textContent = r.message; return; }
  $("lock-gate-input").value = ""; S.lockAddr = false; $("login-err").textContent = "저장했어요. 칼리에 연결하는 중이에요."; renderLock(); });
$("share-guild").addEventListener("change", refreshShareState);
$("share-guild-id").addEventListener("change", refreshShareState);
$("lib-filter").addEventListener("input", renderLib);
$("room-bar").addEventListener("keydown", (e) => { const b = [...$("room-bar").children], i = b.indexOf(document.activeElement), d = {ArrowRight: 1, ArrowLeft: -1}[e.key]; if (d && i >= 0) { e.preventDefault(); b[(i + d + b.length) % b.length].focus(); } });
$("room-bar").addEventListener("wheel", (e) => { const b = $("room-bar"); if (b.scrollWidth > b.clientWidth && e.deltaY) { b.scrollLeft += e.deltaY; e.preventDefault(); } }, {passive: false});
document.addEventListener("keydown", (e) => {
  if (S.ask) {
    if (e.key === "Escape") { e.preventDefault(); return endAsk(); }
    if (e.key === "Tab") { e.preventDefault(); return $(document.activeElement === $("ask-no") ? "ask-yes" : "ask-no").focus(); }
    if (e.key === "Enter" && e.repeat) return e.preventDefault();      // 누르고 있던 Enter로 답이 되지 않게
  }
  if (e.key === " " && (document.activeElement.type === "range" || !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) && !document.activeElement.closest(".chat-log button, .react-pop, .replying, .to-end, #ask-modal")) { e.preventDefault(); call("toggle"); }
  if (e.key === "Escape" && S.pop) return closePop(true);
  if (!$("recent-menu").hidden && ["Escape", "Tab", "ArrowDown", "ArrowUp"].includes(e.key)) {
    if (e.key === "Tab") return recentLook(false);
    e.preventDefault(); if (e.key === "Escape") { recentLook(false); return $("recent-btn").focus(); }
    const all = [...$("recent-menu").querySelectorAll("button")]; return all[(all.indexOf(document.activeElement) + 1) % all.length].focus();
  }
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName), modal = [...document.querySelectorAll(".modal")].some((m) => !m.hidden);
  if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && (e.code === "KeyA" || e.key === "a") && !typing && selOn()) { e.preventDefault(); if (modal) return; selStart(); S.sel = new Set(selRows().map((x) => x.dataset.sel)); return paintSel(); }      // 한글 자판이어도 되게 code로
  if (e.key === "Escape" && S.sel && !modal && !typing) return selEnd();
  if (e.key === "Escape") { if (S.openRow && ![...document.querySelectorAll(".modal")].some((m) => !m.hidden)) openSong(null); closeTrays(); openMore(false); if (!$("out-panel").hidden) { openOut(false); $("out-btn").focus(); } if (S.boxOpen) { openShareBox(false); $("share-pill").focus(); } ACTIONS.close_modal(); if (S.peek) { S.peek = null; applyPanels(); } } });
for (const k of CHECK_KEYS) $(`s-${k}`).addEventListener("change", (e) => call("save_settings", {changes: {[k]: e.target.checked}}));
for (const k of MORE_CHECKS) $(`m-${k}`).addEventListener("change", (e) => call("save_settings", {changes: {[k]: e.target.checked}}));
for (const k of LOOK_CHECKS) $(`s-${k}`).addEventListener("change", (e) => look({[k]: e.target.checked}));
$("s-fade_s").addEventListener("input", () => { DIRTY.add("fade_s"); showFade(); });
$("s-fade_s").addEventListener("change", async (e) => { await call("save_settings", {changes: {fade_s: Number(e.target.value)}}); DIRTY.delete("fade_s"); });
for (const k of FIELD_KEYS) $(`s-${k}`).addEventListener("input", () => DIRTY.add(k));
$("first-gate").addEventListener("submit", async (e) => { e.preventDefault(); const v = $("first-gate-input").value; if (!v.trim()) return;
  const r = await call("save_settings", {changes: gateChange(v, "", S.snap.settings)}); if (r.ok) $("first-gate-input").value = ""; toast(r.ok ? "저장했어요. 칼리에 연결하는 중이에요." : r.message); });
$("bg-file").addEventListener("change", () => { const f = $("bg-file").files[0]; $("bg-file").value = ""; useImage(f); });
window.addEventListener("resize", () => { closePop(); openMore(false); openOut(false); openShareBox(false); applyPanels(); if (S.tickerItems) setTicker(S.tickerItems); });
if (window.ResizeObserver) { const ro = new ResizeObserver(() => fitNow()); ro.observe($("main")); ro.observe($("np-info")); const so = new ResizeObserver(() => requestAnimationFrame(fitSide)); so.observe($("side")); so.observe($("upd")); so.observe($("conn-card")); }
connect();
