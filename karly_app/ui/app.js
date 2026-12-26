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
const fmt = (ms) => { ms = Math.max(0, ms | 0); const s = Math.floor(ms / 1000); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
function hue(str) { let h = 0; for (const c of String(str || "")) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
function swatch(t) { const h = hue((t.title || "") + (t.artist || "")); return `linear-gradient(140deg,hsl(${h} 45% 40%),hsl(${(h + 40) % 360} 50% 10%))`; }
function toast(text) { if (!text) return; const t = el("div", {class: "toast", text}); $("toasts").append(t); setTimeout(() => t.remove(), 4200); }
function imgSrc(name) { return name ? `/img/${encodeURIComponent(name)}?k=${encodeURIComponent(KEY)}` : null; }
function avatar(p, cls = "av") {
  const box = el("span", {class: cls}); const src = imgSrc(p.img);
  if (src) { const i = el("img", {src, alt: ""}); i.onerror = () => { i.remove(); box.textContent = (p.name || "?").slice(0, 1); }; box.append(i); }
  else box.textContent = (p.name || "?").slice(0, 1);
  return box;
}

// ---------------- 이벤트
function connect() {
  const ws = new WebSocket(`ws://${location.host}/events?k=${encodeURIComponent(KEY)}`);
  ws.onmessage = (ev) => handle(JSON.parse(ev.data));
  ws.onclose = () => setTimeout(connect, 1000);
}
function handle({kind, data}) {
  const s = S.snap;
  if (kind === "snapshot") { S.snap = data; renderAll(); return; }
  if (!s) return;
  switch (kind) {
    case "tick": { const was = !!s.together; Object.assign(s, {player: data.player, together: data.together, presence: data.presence}); markPos();
      if (was !== !!s.together) { renderTogether(); renderNow(); } else renderProgress(); renderConn(); break; }
    case "queue": Object.assign(s, data); renderQueue(); renderNow(); renderModes(); break;
    case "player": s.player = data; markPos(); renderNow(); renderMore(); break;
    case "mp3": S.mp3 = data; renderMore(); break;
    case "library": { const same = JSON.stringify(data) === JSON.stringify(s.library); s.library = data; if (!same) renderPick(); } renderMore(); if (!$("pl-modal").hidden) renderPlChoices(); break;
    case "lyrics": s.lyrics = data; renderLyrics(); renderMore(); break;
    case "rooms": s.rooms = data; if (!data.on) S.roomAsked.clear(); renderRooms(); break;
    case "room": { const r = roomOf(data.id); if (r) { Object.assign(r, data); renderRooms(); } break; }
    case "room_msg": takeRoomMsg(data); break;
    case "room_set": { const r = roomOf(data.room); if (r) { const by = new Map(data.messages.map((m) => [m.id, m])); r.messages = r.messages.map((m) => by.get(m.id) || m); renderRooms(); } break; }
    case "party": s.party = data; if (!data.role) S.partyShut = false; renderParty(); renderNow(); renderRooms(); renderMore(); renderConn(); break;
    case "together": s.together = data && data.guild_id ? data : null; markPos();   // 끝나면 빈 값이 옴: 있다고 보면 막대가 안 사라짐
      renderTogether(); renderNow(); break;
    case "conn": s.conn = data; renderConn(); break;
    case "access": s.access = data; renderLock(); renderConn(); break;
    case "me": Object.assign(s, data); renderConn(); renderGuilds(); renderSettings(); break;
    case "chat": s.chat = data; renderChat(); renderPeople(); break;
    case "chat_msg": if (!asideVisible()) $("rail-chat-dot").hidden = false; s.chat.messages.push(data); if (s.chat.messages.length > 200) s.chat.messages.shift(); oldChat.came(data); renderChat(); break;
    case "chat_preview": { const m = s.chat.messages.find((x) => x.id === data.id) || roomList().flatMap((r) => r.messages).find((x) => x.id === data.id); if (m) { m.preview = data.preview; renderChat(); renderRooms(); } break; }
    case "covers": gotCovers(data); break;
    case "covers_reset": COVERS.clear(); S.coverAsked.clear(); renderPick(); if (S.view === "library") renderLib(); break;
    case "images": S.imgGen = (S.imgGen || 0) + 1; renderChat(); renderPeople(); renderConn(); renderRooms(); renderInvites(); break;
    case "update": s.update = data; renderUpdate(); break;
    case "settings": s.settings = data; applyLook(); renderSettings(); renderMore(); renderConn(); renderUpdate(); renderNow(); break;
    case "busy": s.busy = data.text; $("busy-line").textContent = data.text || ""; renderNow(); break;
    case "toast": toast(data.text); break;
    case "confirm_update": document.querySelector("#update-modal [data-act=update_go]").textContent = s.together ? "넘기고 바꾸기" : "끝내고 바꾸기"; $("update-text").textContent = !s.together && s.party?.role === "host" ? "지금 고른 사람들과 같이 듣는 중이에요. 바꾸려면 앱을 껐다 켜야 해서, 같이 듣기가 끝나요. 나중에 하려면 메뉴의 버튼을 다시 눌러요." : `지금 ${s.together?.guild_name || "통화방"}에 송출 중이에요. 바꾸려면 앱을 껐다 켜야 해서, 칼리가 이 곡을 이어서 직접 틀어요. 나중에 하려면 메뉴의 버튼을 다시 눌러요.`; show("update-modal"); break;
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
  $("cover-label").style.background = t ? swatch(t) : "";
  const ci = $("cover-img"), csrc = t && imgSrc(t.cover);
  if (csrc) { if (ci.getAttribute("src") !== csrc) { ci.onerror = () => { ci.hidden = true; S.glow = false; showGlow(); }; ci.onload = () => { ci.classList.toggle("bars", hasBars(t, ci.naturalWidth, ci.naturalHeight)); drawGlow(ci); }; ci.src = csrc; ci.hidden = false; } }
  else { ci.hidden = true; ci.removeAttribute("src"); S.glow = false; }
  showGlow();
  const b = $("np-badges"); b.replaceChildren();
  if (S.songId !== t?.id) { S.songAt = S.songId === undefined ? 0 : Date.now(); S.songId = t?.id ?? null; }      // 막 바뀐 곡이면 준비한다는 소식이 곧 옴
  const soon = t && !s.together && t.kind === "web" && (s.player.preparing || Date.now() - S.songAt < 600 || (s.player.playing && !t.fmt));
  const later = (text, extra = "") => { if (soon) b.append(el("span", {class: `badge later${extra}`, "aria-hidden": "true", text})); };      // 열고 나면 나올 딱지의 자리를 미리 비워 둠
  if (t) {
    if (t.hires) b.append(el("span", {class: "badge hires", text: "Hi-Res"}));
    if (t.fmt) b.append(el("span", {class: "badge fmt", text: t.fmt})); else later("OPUS · 128kbps");
    const tg = s.together;
    if (tg) b.append(el("span", {class: "badge", text: s.settings.hear_while_sharing ? "통화방과 내 PC에서 같이 재생 중" : "통화방에서 재생 중 · 내 PC 소리는 꺼 둠"}));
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
  $("cover").classList.toggle("spin", s.together ? s.together.phase === "live" : playing);
  $("play-btn").classList.toggle("preparing", !s.together && !!s.player.preparing);
  $("play-icon").innerHTML = playing ? '<path d="M9 5v14M15 5v14"/>' : '<path d="m7 4 13 8-13 8z"/>';
  $("play-btn").setAttribute("aria-label", playing ? "일시정지" : "재생");
  $("np-note").textContent = $("np-note").title = s.busy || (s.together ? "" : s.player.error) || "";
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
function renderLyrics() {
  const s = S.snap, ly = s?.lyrics, t = cur(), box = $("lyrics"); clearTimeout(S.lyricT);
  const room = lyricRoom(s, t, !box.hidden), show = room === "show" || room === "keep"; if (room !== "late") { clearTimeout(S.lyricLate); S.lyricLate = 0; }
  if (room === "late") { S.lyricLate ||= setTimeout(() => { S.lyricLate = 0; if (lyricRoom(S.snap, cur(), true) === "late") { $("lyrics").hidden = true; fitNow(); } }, 600); return; }
  if (box.hidden === show) { box.hidden = !show; fitNow(); }
  if (!show) return;
  if (room === "keep") { for (const id of ["ly-prev", "ly-now", "ly-next"]) $(id).textContent = ""; return; }
  const pos = songPos() - (ly.offset_ms || 0), i = lyricAt(ly.lines, pos), put = (id, line) => { const x = line ? line[1] || "♪" : ""; if ($(id).textContent !== x) $(id).textContent = x; };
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
  p.hidden = !on; b.setAttribute("aria-expanded", String(on)); if (!on) return;
  const r = b.getBoundingClientRect(), st = p.style,
    up = r.top > window.innerHeight / 2;     // 버튼이 위쪽 구석에 있으면 아래로 펼침
  st.right = `${Math.max(8, window.innerWidth - r.right)}px`; st.bottom = up ? `${window.innerHeight - r.top + 8}px` : "auto"; st.top = up ? "auto" : `${r.bottom + 6}px`;
  st.maxHeight = `${Math.max(120, up ? r.top - 16 : window.innerHeight - r.bottom - 14)}px`;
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
function openPlModal(song) { S.plSong = song; $("pl-new").value = ""; renderPlChoices(); show("pl-modal"); }
function songActs(row) {
  const {song, key, opts} = row, fav = favWhere(song).length > 0, b = (id, text, cls, fn, more = {}) => el("button", {class: `btn small ${cls}`, text, "data-fk": `${key}|${id}`, onclick: fn, ...more});
  return el("div", {class: "song-acts", role: "group", "aria-label": `${song.title}에 할 일`},
    b("play", "지금 재생하기", "", () => { openSong(null); playSongs([song], "play"); }), b("queue", "대기열에 추가하기", "ghost", () => { openSong(null); playSongs([song], "queue"); }),
    opts.fav === false ? null : b("fav", `${fav ? "★" : "☆"} 즐겨찾기`, "ghost", () => toggleFav(song), {"aria-pressed": String(fav), title: fav ? "누르면 즐겨찾기에서 빼요" : "누르면 즐겨찾기에 담아요"}),
    b("pl", "플레이리스트에 추가하기", "ghost", () => openPlModal(song)), opts.remove ? b("remove", "제거", "danger-ghost", opts.remove) : null);
}
function showActs(row, on) { row.li.classList.toggle("open", on); row.main.setAttribute("aria-expanded", String(on)); row.acts?.remove(); row.acts = on ? songActs(row) : null; if (on) row.li.append(row.acts); }
function openSong(row) {
  const was = S.openRow; S.openRow = row; S.openSong = row ? row.key : null;
  if (was) { const held = was.acts?.contains(document.activeElement); showActs(was, false); if (held) was.main.focus({preventScroll: true}); }
  if (row) { showActs(row, true); row.li.scrollIntoView?.({block: "nearest"}); }
}
function songRow(s, key, opts) {
  const {title, artist = "", duration_ms = 0, url, path, thumb} = s, song = {title, artist, duration_ms, ...(path ? {path} : {url})};
  const badges = [opts.plays && s.n ? el("span", {class: "plays", text: `${s.n}번`, title: `${s.n}번 들었어요`}) : null, opts.where === "pc" ? el("span", {class: "badge", text: "이 PC에서만"}) : null].filter(Boolean);
  const li = trackRow({...song, thumb}, 0, false, () => {}, badges.length ? el("span", {class: "row-acts"}, ...badges) : null), row = {li, main: li.querySelector(".tl-main"), key, song, opts};
  li.classList.add("song");
  const flip = () => openSong(S.openRow === row ? null : row);
  li.addEventListener("click", (e) => { if (e.detail < 2 && !e.target.closest(".song-acts")) flip(); });      // 두 번 눌러도 펼쳐진 채
  onEnter(row.main, [title, artist, opts.plays && s.n ? `${s.n}번 들음` : ""].filter(Boolean).join(", "), key, flip); row.main.setAttribute("aria-expanded", "false");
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
function backTo(clear) { return el("button", {class: "btn ghost small", text: "← 목록", "data-fk": "back", onclick: () => { clear(); renderPick(); $("main").scrollTop = 0; }}); }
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
      el("button", {class: "btn danger-ghost small", text: "지우기", onclick: () => { if (confirm(`'${p.title}' 플레이리스트를 지울까요?${p.where === "karly" ? " 디스코드에서도 없어져요." : ""} 되돌릴 수 없어요.`)) act("pl_delete", ref, "플레이리스트를 지웠어요."); }})),
      p.desc ? el("p", {class: "muted small", text: p.desc}) : "", playAll(p.songs) || "", songList(`pl|${p.where}|${p.id}`, p.songs, "아직 곡이 없어요.", (s) => ({remove: () => act("pl_remove", {...ref, song: s}, "이 플레이리스트에서 뺐어요.")})));
  },
  recent(box, l) {
    const h = l.karly.history || [], g = (S.snap.guilds || []).find((x) => x.id === l.karly.history_guild);
    if (h.length) box.append(el("h3", {class: "pick-h", text: `${g ? g.name : "서버"}에서 칼리가 튼 곡`}), songList("history", h, ""));      // 칼리의 기록이라 앱에서 못 지움
    box.append(el("h3", {class: "pick-h", text: "이 PC에서 들은 곡"}), songList("recent", l.recent, "아직 없어요.", (s) => ({remove: () => act("recent_remove", {song: s}, "최근 목록에서 뺐어요.")})));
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
        playAll(g.songs), songList(`genre|${g.name}`, g.songs, "", (s) => ({plays: true, remove: () => act("genre_remove", {song: s}, "장르 목록에서 뺐어요.")}))); return;
    }
    S.openGenre = null;
    box.append(el("h3", {class: "pick-h", text: "내가 들은 곡으로 만든 목록"}), el("p", {class: "muted small", text: `장르는 애플의 곡 검색에서 찾고, 곡 이름과 가수만 보내요.${l.mine.finding ? ` 하나씩 찾는 중이고 ${l.mine.finding}곡 남았어요.` : ""}`}),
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
// 다시 그려도 펼친 곡, 보던 자리, 쓰던 글과 키보드 자리는 그대로
function renderPick() {
  if (S.view !== "pick" || !S.snap) return;
  const l = lib(), tab = S.pickTab ||= "fav", box = $("pick-body"), main = $("main"), f = box.contains(document.activeElement) ? document.activeElement : null, fk = f?.dataset.fk, text = f?.tagName === "INPUT" ? [f.value, f.selectionStart, f.selectionEnd] : null;
  const at = S.openRow?.li.isConnected ? S.openRow.li.getBoundingClientRect().top : null, nth = f ? [...box.querySelectorAll("li.song")].indexOf(f.closest("li.song")) : -1;
  for (const b of document.querySelectorAll("[data-pick]")) b.classList.toggle("on", b.dataset.pick === tab);
  $("pick-note").textContent = LIB_NOTE[l.state] || ""; S.openRow = null; box.replaceChildren(); PICKS[tab](box, l);
  if (!S.openRow) S.openSong = null; else if (at !== null) main.scrollTop += S.openRow.li.getBoundingClientRect().top - at;
  if (!f) return;
  const rows = box.querySelectorAll("li.song"), to = (fk && [...box.querySelectorAll("[data-fk]")].find((x) => x.dataset.fk === fk)) || (nth >= 0 && rows[Math.min(nth, rows.length - 1)]?.querySelector(".tl-main"));      // 뺀 곡에 있었으면 그 자리의 다음 곡으로
  if (!to) return;
  to.focus({preventScroll: true}); if (text && to.dataset.fk === fk) { to.value = text[0]; to.setSelectionRange(text[1], text[2]); }
}
// 지금 듣는 곡을 플레이리스트에 담는 창
function renderPlChoices() {
  const song = S.plSong; if (!song) return; const l = lib(), file = !!song.path;
  $("pl-song").textContent = [song.title, song.artist].filter(Boolean).join(" · ");
  const rows = allLists().filter((p) => !file || p.where === "pc"), put = (op, args, name) => act(op, {...args, song}, `${name}에 담았어요.`).then((r) => { if (r.ok) hide("pl-modal"); });
  $("pl-choices").replaceChildren(...rows.map((p) => el("button", {class: "pl-choice", onclick: () => put("pl_add", {where: p.where, pl: p.id}, `'${p.title}'`)}, el("span", {text: p.title}), el("small", {text: `${p.songs.length}곡${p.where === "pc" ? " · 이 PC에서만" : ""}`}))),
    ...(l.karly.can_edit_picks && l.state === "ok" && !file ? [el("button", {class: "pl-choice", onclick: () => put("pick_add", {where: "karly"}, "디스코드의 오늘의 추천곡")}, el("span", {text: "디스코드의 오늘의 추천곡"}), el("small", {text: "모두에게 보여요"}))] : []),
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
function renderQueue() {
  const s = S.snap, list = $("queue-list"), {next, past} = queueParts(s); list.replaceChildren(); renderQueueNow();
  if (s.index >= 0 && next.length) list.append(el("li", {class: "list-head muted small", text: "다음 곡"}));
  if (!next.length) list.append(el("li", {class: "muted", text: s.index >= 0 ? "다음에 나올 곡이 없어요." : "대기열이 비어 있어요."}));
  const add = (i, first) => { const t = s.queue[i]; list.append(trackRow(t, i, false, () => call("play_index", {i}),
    el("span", {class: "row-acts"}, t.auto && i > s.index ? el("span", {class: "badge", text: "연관"}) : null,
      first ? null : el("button", {class: "btn ghost small", text: "다음에", title: "지금 곡 바로 다음에 재생", onclick: () => call("play_next", {i}).then(() => toast("다음 곡으로 옮겼어요."))}),
      el("button", {class: "icon-btn small", "aria-label": "빼기", title: "빼기", text: "✕", onclick: () => call("remove", {i})})))); };
  next.forEach((i, n) => add(i, n === 0));
  if (past.length) { list.append(el("li", {class: "list-head muted small", text: "지나간 곡"})); past.forEach((i) => add(i, false)); }
  $("queue-clear").hidden = s.queue.length < (s.index >= 0 ? 2 : 1);
  renderNext();
}
// 반복과 섞기 버튼. 누르는 순서는 칼리 음악봇과 같게 끔, 한 곡, 전체
const REPEAT = {off: ["반복 꺼짐", "one"], one: ["한 곡 반복 중", "all"], all: ["전체 반복 중", "off"]};
function renderModes() {
  const s = S.snap, [label, next] = REPEAT[s.repeat] || REPEAT.off, r = $("repeat-btn"), f = $("shuffle-btn");
  r.classList.toggle("on", next !== "one"); r.setAttribute("aria-pressed", String(next !== "one")); r.title = label; r.setAttribute("aria-label", label); $("repeat-one").hidden = s.repeat !== "one";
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
  const tg = S.snap.together, bar = $("together-bar");
  bar.hidden = !tg; if (!tg) return;
  $("tb-title").textContent = PHASE[tg.phase] || "다 같이 듣기";
  $("tb-dot").className = "dot " + ({live: "live", paused: "warn", queued: "warn", starting: "warn", karly: "warn"}[tg.phase] || "bad");
  $("tb-where").textContent = ` ${tg.guild_name || ""}${tg.bitrate_k ? ` · ${tg.bitrate_k}kbps` : ""}`;
  $("tb-room").textContent = tg.phase === "queued" ? `대기열 ${tg.queue_pos}번째` : "통화방";
  $("tb-msg").textContent = tg.reason || tg.message || (["starting", "queued", "live", "paused"].includes(tg.phase) ? "앱을 끄거나 PC가 잠들면 칼리가 알아채고, 같은 곡을 멈춘 자리부터 직접 이어서 틀어요." : "");
  $("tb-msg").classList.toggle("usual", !tg.reason && !tg.message);
  $("tb-resend").hidden = !tg.can_resend;
  $("tb-stop").textContent = tg.phase === "queued" && S.snap.features?.includes("take_back") ? "내 차례 빼기" : "서버 재생 끝내기";     // 기다리는 중에는 나오던 음악을 멈추지 않음
  $("tb-handoff").hidden = !["live", "paused"].includes(tg.phase);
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
  if (s.party?.role) line.append(el("span", {class: "dot live"}), document.createTextNode("고른 사람과 같이 듣는 중"));
  else if (tg) line.append(el("span", {class: "dot live"}), document.createTextNode(`${tg.guild_name || "서버"} · ${PHASE[tg.phase] || ""}`));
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
  if (!was) { ACTIONS.close_modal(); closeTrays(); openMore(false); S.peek = null; if (S.view !== "settings") setView("lock"); }
}
// 업데이트 버튼에 보일 것. on: 누를 수 있음, hot: 새 버전이 있음, why: 버튼 아래 한 줄, page: 직접 받기도 보여 줌
const UPD_ICON = {down: "M12 4v11M7 10.5l5 5 5-5M5 20h14", check: "m5 12.5 4.5 4.5L19 7.5", again: "M20 11a8 8 0 1 0-2.3 6.2M20 5v6h-6"};
function updateLook(u, version) {
  const v = u.latest ? ` ${u.latest}` : "", off = (text, icon = "again", x = {}) => ({text, icon, on: false, ...x}), on = (text, icon, x = {}) => ({text, icon, on: true, ...x});
  switch (u.state) {
    case "checking": return off("업데이트 확인 중");
    case "newest": return off(`최신 버전 ${version}`, "check");
    case "unknown": return on("업데이트 다시 확인", "again", {why: u.reason});
    case "new": return on(u.auto ? `업데이트${v}` : `새 버전${v} 받으러 가기`, "down", {hot: true});
    case "getting": return off(`받는 중 ${u.percent | 0}%`, "down", {hot: true, percent: u.percent | 0, why: "받는 동안 음악은 계속 나와요. 다 받으면 앱이 꺼졌다 켜져요."});
    case "testing": return off("새 버전 확인하는 중", "again", {hot: true, percent: 100, why: "곧 앱이 꺼졌다 켜져요."});
    case "ready": return on("다시 켜서 바꾸기", "again", {hot: true});
    case "swapping": return off("바꾸고 다시 켜는 중", "again", {hot: true, percent: 100});
    case "failed": return on(u.available ? "업데이트 다시 하기" : "업데이트 다시 확인", "again", {why: u.reason, page: true});
    default: return off(`버전 ${version}`, "check");
  }
}
function renderUpdate() {
  const u = S.snap.update, l = updateLook(u, S.snap.app.version), b = $("upd-btn");
  b.disabled = !l.on; b.classList.toggle("hot", !!l.hot); b.classList.toggle("bar", l.percent != null); b.style.setProperty("--p", `${l.percent ?? 0}%`);
  $("upd-text").textContent = l.text; $("upd-icon").setAttribute("d", UPD_ICON[l.icon]);
  $("upd").title = [l.text, l.why].filter(Boolean).join(". "); b.setAttribute("aria-label", l.text);
  $("upd-why").textContent = l.why || ""; $("upd-why").hidden = !l.why; $("upd-page").hidden = !l.page || !u.download;
  $("tk-get").textContent = $("required-go").textContent = u.auto ? "업데이트" : "받으러 가기"; $("tk-get").disabled = $("required-go").disabled = u.available && !l.on;
  const line = tickerLine(S.snap, S.updateDismissed);
  $("ticker").hidden = !line; $("ticker").classList.toggle("new", !!line?.update); $("tk-get").hidden = !line?.update;
  if (line) setTicker(line.items);
  if (u.required && !locked() && !S.requiredShown) { S.requiredShown = true; show("required-modal"); }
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
function renderChat() {
  const c = S.snap.chat, log = $("chat-log");
  const muted = c.muted_until && c.muted_until * 1000 > Date.now();
  $("chat-head").textContent = !S.snap.me?.name ? "로그인하면 같이 듣는 사람과 채팅할 수 있어요."
    : c.joined ? (muted ? `채팅이 ${new Date(c.muted_until * 1000).toLocaleString()}까지 막혀 있어요. 듣기는 그대로 돼요.` : "디스코드를 거치지 않고 칼리를 통해 전달돼요. 저장되지 않아요.")
    : (c.notice || "다 같이 듣기를 시작하면 그 서버 사람들과 채팅할 수 있어요.");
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
async function dropMsg(room, m) {
  const t = plain(m.text); if (!confirm(`이 글을 지울까요? 모두의 화면에서 사라져요.\n\n${t.length > 80 ? t.slice(0, 80) + "…" : t}`)) return;
  const r = await call("room_delete", {room, msg_id: m.id}); if (!r.ok && r.message) toast(r.message);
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
function checkPop() { const p = S.pop; if (!p) return; const r = roomOf(p.room), m = r?.messages.find((x) => x.id === p.id); if (!m || !canMark(m, r) || chatMuted() || !roomsOpen().has(p.room) || !asideVisible()) closePop(); }
function msgNode(m, report, r) {
    const body = el("div", {class: "msg-body"});
    const meta = el("div", {class: "msg-meta"}, el("b", {text: m.name || "?"}), el("span", {text: new Date((m.at || 0) * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"})}));
    const acts = el("div", {class: "acts"}), txt = el("div", {class: "msg-text"});
    if (canMark(m, r) && !chatMuted()) acts.append(actBtn("emo", "이모지 남기기", (e) => openPop(m, r, e)), actBtn("reply", "답장", () => startReply(r.id, m.id)));
    if (canMark(m, r) && m.mine) acts.append(actBtn("drop", "지우기", () => dropMsg(r.id, m)));
    if (!m.mine) acts.append(el("button", {type: "button", tabindex: "-1", "data-k": "report", text: "신고", onclick: () => { if (confirm("이 메시지를 관리자에게 신고할까요? 내 화면에서는 바로 가려져요.")) report(); }}));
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
S.unread = {}; S.picks = new Set(); S.roomEls = new Map(); S.roomAsked = new Set();
// 펼쳐 둔 서버. 아무것도 안 골랐으면 첫 서버만, "-"면 모두 접음. 같이 듣는 방은 늘 펼쳐서 나타남
function openRooms(saved, rooms, partyShut) {
  const ids = rooms.map((r) => r.id).filter((i) => i !== "party"), on = saved ? saved.split(",").filter((i) => ids.includes(i)) : ids.slice(0, 1);
  return new Set(rooms.some((r) => r.id === "party") && !partyShut ? ["party", ...on] : on);
}
const roomsOpen = () => openRooms(S.openNow ?? (S.snap?.settings?.rooms_open || ""), roomList(), S.partyShut);
function setRoom(id, on) {
  const open = roomsOpen(); on ? open.add(id) : open.delete(id); if (on) delete S.unread[id];
  if (id === "party") { S.partyShut = !on; renderRooms(); return; }
  open.delete("party"); S.openNow = [...open].join(",") || "-"; look({rooms_open: S.openNow}); renderRooms();
}
function takeRoomMsg(m) {
  const r = roomOf(m.room); if (!r) return;
  r.messages.push(m); if (r.messages.length > 200) r.messages.shift();
  S.roomEls.get(m.room)?.at.came(m);
  if (!m.mine && !(asideVisible() && roomsOpen().has(m.room))) S.unread[m.room] = (S.unread[m.room] || 0) + 1;
  if (!asideVisible() && !m.mine) $("rail-chat-dot").hidden = false;
  renderRooms();
}
// 같이 듣기를 연 사람: 고르는 대신 입장을 요청함. 내가 이미 듣는 중이면 표시만
function hostChip(p, party) {
  const mine = (party?.asked || []).includes(p.user_id), can = !party?.role && (S.snap.features || []).includes("party_ask");
  const go = async (a) => { a.disabled = true; const r = await call(mine ? "party_unask" : "party_ask", {user_id: p.user_id}); a.disabled = false; if (r.message) toast(r.message); };
  return el("span", {class: "person hosting" + (mine ? " waiting" : "")}, avatar(p), el("span", {text: p.name || "?"}), el("small", {text: mine ? "대답을 기다리는 중" : "같이 듣는 중"}),
    can ? el("button", {type: "button", class: "ask", text: mine ? "취소" : "입장 요청", "aria-label": `${p.name || "?"}님에게 ${mine ? "넣은 입장 요청 취소" : "입장 요청"}`, onclick: (e) => go(e.currentTarget)}) : null);
}
function personChip(p, party) {
  if (p.party) return hostChip(p, party);
  const m = party?.role === "host" && (party.members || []).find((x) => x.user_id === p.user_id), on = S.picks.has(p.user_id), can = p.app && !m && S.snap.party?.supported;
  const why = m ? "이미 불렀어요" : p.app ? "눌러서 고르면 같이 들을 수 있어요" : "Karly를 켜지 않았거나 로그인하지 않아서 고를 수 없어요";
  return el("button", {type: "button", class: "person" + (on && can ? " on" : "") + (p.app ? "" : " away"), title: why, "aria-pressed": String(on && !!can), disabled: can ? null : "",
    onclick: () => { on ? S.picks.delete(p.user_id) : S.picks.add(p.user_id); renderRooms(); }}, avatar(p), el("span", {text: p.name || "?"}), p.voice ? el("small", {text: "통화방"}) : null);
}
function picked() {                                                              // 고른 사람 가운데 지금도 부를 수 있는 사람만
  const ok = new Set(roomList().flatMap((r) => r.people || []).filter((p) => p.app && !p.party).map((p) => p.user_id)), pt = S.snap?.party;
  for (const m of pt?.role === "host" ? pt.members : []) ok.delete(m.user_id);
  for (const u of [...S.picks]) if (!ok.has(u)) S.picks.delete(u);
  return [...S.picks];
}
function callLabel(n) { return !n ? "사람을 골라 주세요" : S.snap.party?.role === "host" ? `${n}명 더 부르기` : `고른 ${n}명과 같이 듣기`; }
function roomCard(id) {
  const icon = el("span", {class: "room-icon"}), name = el("b"), num = el("small"), dot = el("span", {class: "room-new"}), log = el("div", {class: "chat-log", "aria-live": "polite", tabindex: "0", "aria-label": "채팅 글. 위아래 화살표로 글을, 왼쪽 오른쪽 화살표로 버튼을 골라요"}), toEnd = el("button", {type: "button", class: "to-end", hidden: ""}), people = el("div", {class: "persons"}),
    go = el("button", {class: "btn small room-go", type: "button", "data-act": "party_start"}), note = el("p", {class: "muted small room-note"}), draft = el("div", {class: "chat-draft msg-text", "aria-label": "보낼 모습"}), tray = el("div", {class: "emoji-tray"}),
    input = el("input", {type: "text", maxlength: "500", autocomplete: "off"}), face = el("button", {type: "button", class: "icon-btn small", "aria-label": "서버 이모지", text: "☺", onclick: () => { tray.hidden = !tray.hidden; }}),
    head = el("button", {type: "button", class: "room-head", onclick: () => setRoom(id, !roomsOpen().has(id))}, icon, name, num, dot, el("span", {class: "room-arrow", "aria-hidden": "true", text: "›"})),
    form = el("form", {class: "chat-form", onsubmit: (e) => { e.preventDefault(); sendRoom(id); }}, face, input, el("button", {class: "btn small", type: "submit", text: "보내기"})),
    who = el("b"), what = el("span"), replying = el("div", {class: "replying"}, who, what, el("button", {type: "button", "aria-label": "답장 그만두기", title: "답장 그만두기", text: "✕", onclick: () => { c.reply = null; c.answer(); input.focus(); }})),
    body = el("div", {class: "room-body"}, people, go, note, log, toEnd, tray, draft, replying, form), root = el("section", {class: "room"}, head, body);
  tray.hidden = draft.hidden = replying.hidden = true; const c = {root, head, icon, name, num, dot, body, people, go, note, log, tray, draft, input, face, draw: () => draftInto(input.value, roomOf(id)?.emojis || [], draft), at: chatLog(log, toEnd, input), reply: null, replying, who, what, answer: () => drawReply(c, roomOf(id))};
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
  const on = !!s.rooms?.on || roomList().length > 0, list = roomList(), open = roomsOpen(), box = $("rooms"), muted = (s.rooms?.muted_until || 0) * 1000 > Date.now(), sel = picked();
  $("rooms").hidden = $("rooms-top").hidden = !on; $("aside-tabs").hidden = on; $("tab-chat").hidden = on || S.tab !== "chat"; $("tab-people").hidden = on || S.tab !== "people";
  if (on) $("rail-people").textContent = String(new Set(list.flatMap((r) => r.people || []).filter((p) => p.app).map((p) => p.user_id)).size || "");
  for (const [id, c] of S.roomEls) if (!roomOf(id)) { c.root.remove(); S.roomEls.delete(id); }
  let changed = false;
  for (const r of list) {
    let c = S.roomEls.get(r.id); if (!c) { S.roomEls.set(r.id, c = roomCard(r.id)); changed = true; }
    const up = open.has(r.id), n = S.unread[r.id] || 0, party = r.id === "party", apps = (r.people || []).filter((p) => p.app).length;
    if (up && !party && s.conn?.state === "online" && !S.roomAsked.has(r.id)) { S.roomAsked.add(r.id); call("room_open", {room: r.id}); }
    const face = `${r.img || ""}|${r.name}|${S.imgGen || 0}`;
    if (c.face_key !== face) { c.face_key = face; c.icon.replaceChildren(avatar({img: r.img, name: party ? "♪" : r.name})); }
    c.name.textContent = r.name; c.name.title = r.name; c.num.textContent = party ? "" : apps ? `${apps}명 켜 둠` : ""; c.dot.textContent = n > 99 ? "99+" : n ? String(n) : ""; c.dot.hidden = !n;
    c.root.classList.toggle("open", up); c.head.setAttribute("aria-expanded", String(up)); c.head.setAttribute("aria-label", `${r.name}${n ? `, 새 메시지 ${n}개` : ""}`); c.body.hidden = !up; if (!up) { c.at.follow = true; c.at.fresh = c.at.last = 0; continue; }      // 다시 펼치면 최근 글부터
    c.people.replaceChildren(...(r.people || []).map((p) => personChip(p, s.party))); c.people.hidden = party;
    const inHere = sel.filter((u) => (r.people || []).some((p) => p.user_id === u)).length; c.go.hidden = party || !inHere; c.go.textContent = callLabel(sel.length);
    c.note.textContent = muted ? `채팅이 ${new Date(s.rooms.muted_until * 1000).toLocaleString()}까지 막혀 있어요. 듣기는 그대로 돼요.` : party ? "같이 듣는 사람끼리만 보여요. 저장되지 않아요." : (r.people || []).length ? "" : "이 서버에는 지금 Karly를 켠 사람이 없어요.";
    c.at.draw(r.messages, (m) => [S.imgGen || 0, !!s.rooms?.marks, muted, S.pop?.id === m.id].join(), (m) => msgNode(m, () => call("report", {msg_id: m.id, room: r.id}), r), party ? "아직 나눈 말이 없어요." : "이 서버의 Karly 앱끼리 하는 채팅이에요. 저장되지 않아요."); c.answer();
    c.input.disabled = muted; c.input.placeholder = party ? "같이 듣는 사람에게 (글과 링크만)" : `${r.name}에 (글과 링크만)`; c.face.hidden = !(r.emojis || []).length;
    const ek = (r.emojis || []).map((e) => e.id).join() + (S.imgGen || 0);
    if (c.ek !== ek) { c.ek = ek; c.tray.replaceChildren(...[...emojiCodes(r.emojis)].filter(([, e]) => imgSrc(e.img)).map(([code, e]) => el("button", {type: "button", title: `:${code}:`, onclick: () => addEmoji(code, c.input, c.draw)}, el("img", {src: imgSrc(e.img), alt: `:${code}:`})))); }
  }
  const order = list.map((r) => r.id).join(); if (changed || S.roomOrder !== order) { S.roomOrder = order; const at = document.activeElement, keep = [...S.roomEls.values()].find((c) => c.input === at); for (const r of list) box.append(S.roomEls.get(r.id).root); if (keep) keep.input.focus(); }
  if (!$("share-modal").hidden) renderPartyPick();
  checkPop();
}
// 공유 창의 세 번째 선택: 서버마다 앱을 켜 둔 사람
function partyWhy() {
  const s = S.snap, p = s.party || {};
  return !s.me?.name ? "로그인하면 쓸 수 있어요." : s.conn.state !== "online" ? "칼리에 연결되면 쓸 수 있어요." : !p.supported ? "칼리 쪽을 새로 넣으면 쓸 수 있어요."
    : p.role === "guest" ? `${p.host?.name || "다른 사람"}님과 같이 듣는 중이에요. 나간 다음에 부를 수 있어요.` : s.together ? "서버에서 재생하는 중이에요. 서버 재생을 끝낸 다음에 부를 수 있어요." : "";
}
function renderPartyPick() {
  const why = partyWhy(), box = $("party-pick"), n = why ? 0 : picked().length, rooms = roomList().filter((r) => r.id !== "party");
  $("share-party").classList.toggle("off", !!why); $("party-go").disabled = !n; $("party-go").textContent = callLabel(n); $("party-go").hidden = !!why; $("party-state").textContent = why; $("party-state").className = "share-state" + (why ? " bad" : "");
  box.replaceChildren(...(why ? [] : rooms.map((r) => el("div", {class: "pick-room"}, el("div", {class: "pick-name"}, avatar({img: r.img, name: r.name}), el("b", {text: r.name})),
    (r.people || []).length ? el("div", {class: "persons"}, ...r.people.map((p) => personChip(p, S.snap.party))) : el("small", {class: "muted", text: "지금 Karly를 켠 사람이 없어요."})))));
}
const MEMBER = {invited: "대답을 기다리는 중", away: "연결이 끊김", opening: "곡을 여는 중", cant: "이 곡을 못 열어요", paused: "잠깐 멈춤", full: "이 곡은 소리를 못 받음"};
function renderParty() {
  const s = S.snap, p = s.party || {}, bar = $("party-bar"), host = p.role === "host";
  bar.hidden = !p.role; renderInvites(); if (!p.role) return;
  const rows = p.members || [], n = rows.filter((m) => m.state === "in").length;
  $("pb-title").textContent = host ? (n ? `${n}명과 같이 듣는 중` : "초대를 보냈어요") : `${p.host?.name || "다른 사람"}님과 같이 듣는 중`;
  $("pb-dot").className = "dot " + (!p.online ? "bad" : host && !n || p.note ? "warn" : "live");
  const others = host ? rows : rows.filter((m) => m.user_id !== s.me?.user_id);
  $("pb-people").replaceChildren(...others.map((m) => el("span", {class: "chip"}, `${m.name}${MEMBER[m.state] || MEMBER[m.report] ? ` · ${MEMBER[m.state] || MEMBER[m.report]}` : ""}`,
    host ? el("button", {class: "chip-x", "aria-label": `${m.name} 빼기`, title: "빼기", text: "✕", onclick: () => call("party_kick", {user_id: m.user_id})}) : null)));
  $("pb-msg").textContent = !p.online ? "칼리와 끊겼어요. 다시 이어지면 이어서 맞춰요." : p.me_paused ? "나만 멈췄어요. 재생을 누르면 지금 자리로 들어가요." : p.note || (host ? "" : "곡과 자리는 만든 사람이 정해요. 음량은 저마다 바꿀 수 있어요.");
  $("pb-msg").classList.toggle("usual", p.online && !p.note && !p.me_paused); $("pb-more").hidden = !host; $("pb-end").textContent = host ? "같이 듣기 끝내기" : "나가기";
}
function renderInvites() {
  const list = S.snap?.party?.invites || [], asks = S.snap?.party?.asks || [], key = JSON.stringify([list, asks]) + (S.imgGen || 0); if (S.inviteKey === key) return; S.inviteKey = key;
  const say = async (i, ok) => { const r = await call("party_answer", {party_id: i.id, ok}); if (!r.ok) toast(r.message); };
  const let_ = async (p, ok) => { const r = await call("party_let", {user_id: p.user_id, ok}); if (r.message) toast(r.message); };
  $("invites").replaceChildren(...asks.map((p) => el("div", {class: "invite", role: "alertdialog", "aria-label": "입장 요청"}, avatar(p), el("div", {class: "invite-text"}, el("b", {text: `${p.name || "누군가"}님이 입장을 요청했어요`}), el("small", {text: "받아 주면 지금 듣는 자리로 바로 들어와요."})),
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
const CHECK_KEYS = ["show_me", "party_asks", "resume_after_share", "upload_local", "fallback_search", "hear_while_sharing", "presence", "link_previews", "mp3", "discord_start"];   // 누르면 바로 저장
const LOOK_CHECKS = ["bg_blur", "ticker"];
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
  if (!S.advEdit) {
    for (const k of ADV_KEYS) $(`s-${k}`).value = s[k] || "";
    for (const k of SECRET_KEYS) { $(`s-${k}`).value = s[k] ? "저장돼 있어요 (가려 둠)" : ""; $(`s-${k}`).placeholder = "비어 있어요"; }
  }
  if (!DIRTY.has("fade_s")) $("s-fade_s").value = s.fade_s ?? 5;
  showFade();
  $("first-gate").hidden = !!s.gate_url;
  for (const b of document.querySelectorAll(".seg button[data-mode]")) b.classList.toggle("on", b.dataset.mode === (s.bg_mode || "default"));
  $("bg-color-row").hidden = s.bg_mode !== "color"; $("bg-image-row").hidden = s.bg_mode !== "image";
  if (s.bg_mode === "color") renderSwatches(s.bg_color);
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
function palette(bg) {
  const ink = contrast("#ffffff", bg) >= contrast("#000000", bg) ? "#ffffff" : contrast("#101014", bg) >= 5 ? "#101014" : "#000000";
  const away = ink === "#ffffff" ? "#000000" : "#ffffff", roomy = contrast(ink, bg) > 9;
  const lift = (t) => roomy ? mix(bg, ink, t) : mix(bg, away, t * 2.5);      // 글씨와 가까워지면 안 되는 색에서는 반대쪽으로
  const cells = {"--side": mix(bg, away, 0.22), "--card": mix(bg, away, 0.16), "--card2": lift(0.1), "--hover": lift(0.06), "--field": mix(bg, away, 0.3), "--btn": lift(0.1), "--tag": lift(0.14)};
  const all = [bg, ...Object.values(cells)], worst = (c) => Math.min(...all.map((b) => contrast(c, b)));
  const soft = (t) => { for (; t > 0; t -= 0.05) { const c = mix(ink, bg, t); if (worst(c) >= 4.6) return c; } return ink; };
  const first = (...cs) => cs.find((c) => worst(c) >= 4.5) || ink;
  const fill = contrast("#a78bfa", bg) >= 1.7;
  return {"--bg": bg, ...cells, "--line": mix(bg, ink, 0.14), "--line2": mix(bg, ink, 0.18), "--field-line": mix(bg, ink, 0.24), "--strong": ink,
    "--text": soft(0.05), "--sub": soft(0.2), "--muted": soft(0.35), "--dim": soft(0.4), "--accent-text": first("#a78bfa", "#5b3fc4"),
    "--accent": fill ? "#a78bfa" : ink, "--accent-ink": fill ? "#120a2a" : bg, "--link": first("#9fb0ff", "#3448b8"), "--head": first("#b9beff", "#3448b8"), "--tag-ink": soft(0.1)};
}
// 사진 위: 어두운 막을 덮고 글씨를 밝게. 막의 세기는 사진 밝기(0~255)로 정함
const OVER_IMAGE = {"--side": "rgba(10,10,13,.62)", "--aside": "rgba(10,10,13,.5)", "--side-solid": "#121217", "--card": "rgba(16,16,22,.72)", "--card2": "rgba(255,255,255,.12)", "--hover": "rgba(255,255,255,.08)",
  "--field": "rgba(10,10,14,.7)", "--btn": "rgba(20,19,28,.8)", "--tag": "rgba(37,30,62,.9)", "--line": "rgba(255,255,255,.12)", "--line2": "rgba(255,255,255,.14)", "--field-line": "rgba(255,255,255,.26)",
  "--text": "#f6f5fa", "--sub": "#e6e4ee", "--muted": "#d3d0de", "--dim": "#c4c1d0", "--accent-text": "#cbb9ff"};
const shadeFor = (bright) => Math.max(0.35, Math.min(0.8, (bright - 72) / Math.max(1, bright - 16)));
const LOOK_VARS = [...new Set([...Object.keys(palette("#000000")), ...Object.keys(OVER_IMAGE), "--shade", "--bg-img"])];
function applyLook(preview) {
  const s = S.snap?.settings; if (!s) return;
  const color = preview || s.bg_color, mode = preview ? "color" : s.bg_mode, st = document.documentElement.style;
  const img = mode === "image" && s.bg_image, vars = img ? {...OVER_IMAGE, "--shade": String(s.bg_shade ?? 0.7), "--bg-img": `url("/background?k=${encodeURIComponent(KEY)}&v=${encodeURIComponent(s.bg_image)}")`}
    : mode === "color" && /^#[0-9a-f]{6}$/i.test(color) ? palette(color) : {};
  for (const k of LOOK_VARS) if (k in vars) st.setProperty(k, vars[k]); else st.removeProperty(k);
  st.colorScheme = !img && vars["--text"] && lum(vars["--text"]) < 0.2 ? "light" : "dark";      // 스크롤 막대의 색
  showGlow(); $("bg").hidden = !img; $("bg").classList.toggle("blur", !!s.bg_blur);
  applyPanels();
}
function look(changes) { Object.assign(S.snap.settings, changes); applyLook(); renderSettings(); renderUpdate(); return call("set_look", {changes}); }

const COLORS = [["#14141c", "검정"], ["#1b2a41", "남색"], ["#1f3a2e", "초록"], ["#3a1f2b", "와인"], ["#3b2f5c", "보라"], ["#f7dfe7", "분홍"], ["#dfeaf6", "하늘"], ["#f3efe4", "크림"]];
function renderSwatches(now) {
  const box = $("bg-color-row"); now = (now || "").toLowerCase();
  if (!S.colorInput) {
    S.colorInput = el("input", {type: "color", "aria-label": "배경 색 직접 고르기"});
    S.colorInput.addEventListener("input", () => { const c = S.colorInput.value; applyLook(c); clearTimeout(S.colorT); S.colorT = setTimeout(() => look({bg_mode: "color", bg_color: c}), 350); });
    for (const [c, name] of COLORS) { const b = el("button", {"aria-label": name, title: name, "data-color": c, onclick: () => look({bg_mode: "color", bg_color: c})}); b.style.background = c; box.append(b); }
    box.append(el("label", {class: "small"}, S.colorInput, "직접 고르기"));
  }
  for (const b of box.querySelectorAll("button")) b.classList.toggle("on", b.dataset.color === now);
  if (now && document.activeElement !== S.colorInput) S.colorInput.value = now;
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
  if (asideVisible()) { $("rail-chat-dot").hidden = true; const up = [...roomsOpen()].filter((i) => S.unread[i]); if (up.length) { for (const i of up) delete S.unread[i]; renderRooms(); } }
  fitNow();
}
function togglePanel(name) {
  const [ws, wa] = wants(), key = `${name}_open`;
  if (S.peek === name) S.peek = null;
  else if (S.panels[name]) { look({[key]: false}); return; }
  else if (panels(window.innerWidth, ws || name === "side", wa || name === "aside")[name]) { S.peek = null; look({[key]: true}); return; }
  else S.peek = name;
  applyPanels();
}
// 가운데 칸 크기 → 어떤 모양으로, 레코드는 얼마나 크게
function nowShape(w, h, sharing) { if (sharing) h -= 110; return {narrow: w < 560, slim: w < 300, short: h < 470, tiny: h < 300, low: h < 620, stack: w < 560 && h >= 470}; }
function recordSize(stack, w, h, infoH, k = 1) { return Math.round(Math.max(72, stack ? Math.min(280, w * 0.8, h - infoH - 16) : Math.min(280 * k, w * 0.42, h))); }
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
function restOf(v, gap) { let used = 0; for (const c of v.children) if (c.id !== "now-top" && c.id !== "up-next" && c.offsetHeight) used += c.offsetHeight + gap; return used; }      // 가사, 재생바, 버튼이 쓰는 높이
function fitAuto(m, v, bar, n, low = Infinity) {
  const root = v.style, W = m.clientWidth, H = m.clientHeight, shape = nowShape(W, Math.min(H, low), !!bar), wide = grow(W, H), k = Math.min(wide, grow(W, Math.min(H, low))), nowW = wide > 1 ? Math.round(900 * wide) : 0;
  m.classList.remove("roomy", "split"); setShape(m, shape, k); root.setProperty("--now-w", nowW ? `${nowW}px` : "none");
  const gap = parseFloat(getComputedStyle(v).rowGap) || 0, used = restOf(v, gap) + UP_LINE + gap;                 // 다음 곡 한 줄 자리는 늘 남겨 둠
  const cs = getComputedStyle(m), w = Math.min(wide > 1 ? 900 * wide : 1e4, W - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)), inner = H - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
  const h = inner - used - (bar ? bar.offsetHeight + gap : 0), infoH = $("np-info").offsetHeight, rec = recordSize(shape.stack, w, h, infoH, k); root.setProperty("--rec", `${rec}px`);
  const free = h - (shape.stack ? rec + $("np-info").offsetHeight + 16 : Math.max(rec, $("np-info").offsetHeight)), less = SPLIT_STEPS.find((x) => x + (bar ? 110 : 0) < Math.min(H, low));
  if (free < -1 && less) return fitAuto(m, v, bar, n, less + (bar ? 110 : 0));                                      // 자리가 모자라면 잘리지 않게 더 낮은 창의 모양으로(가사 줄, 딱지, 글씨부터 줄임)
  if (free < -1 && !shape.stack) root.setProperty("--rec", `${Math.max(56, Math.min(rec, Math.floor(h)))}px`);          // 가장 작은 창: 레코드라도 조금 더 줄임
  const u = nextShape(w, free, n);
  m.style.setProperty("--pad-t", cs.paddingTop); m.style.setProperty("--pad-b", cs.paddingBottom);
  return {W, H, w, inner, gap, k, rec, u, stack: shape.stack, up: upHeight(u, free)};
}
// ---- 플레이어와 다음 곡 사이의 끄는 선. 정한 높이는 창에 대한 비율(설정 up_split)로 기억하고, 0이면 처음 모양
const UP_CARDS = 92, UP_MAX = 100;                                              // 카드 한 줄이 다 보이는 높이, 한 번에 그리는 곡 수
function upHeight(u, free) { const h = u.line ? UP_LINE : 28 + Math.ceil(u.count / u.cols) * 74 - 10; return h + Math.max(0, free + UP_LINE - h) / 2; }      // 처음 모양에서 선부터 바닥까지(아래 남는 자리도)
function upSnap(px) { return px < (UP_LINE + UP_CARDS) / 2 ? UP_LINE : Math.max(UP_CARDS, Math.round(px)); }          // 카드가 잘려 보이는 높이는 건너뜀
// 다음 곡이 늘어난 만큼 창이 낮아진 것처럼(H) 플레이어를 줄이고, 줄어든 만큼 레코드를 더 크게
const SPLIT_STEPS = [1000, 840, 680, 619, 469, 280];                            // 그래도 자리가 모자라면 이 높이의 모양으로 한 단계씩 더 줄임
function splitShape(a, up, H, sharing) {
  const more = up < a.up && H >= a.H ? (a.up - up) / Math.max(1, a.up - UP_LINE) : 0, shape = nowShape(a.W, H, sharing);
  const big = shape.stack ? Math.min(360, a.w * 0.8) : Math.min(360 * a.k, a.w * 0.5);
  return {shape, k: Math.min(a.k, grow(a.W, H)), gap: Math.round(12 + Math.max(0, a.gap - 12) * Math.max(0, Math.min(1, (H - 470) / Math.max(1, a.H - 470)))),
    cap: more ? a.rec + Math.max(0, big - a.rec) * more : Math.max(72, a.rec - (a.rec - 80) * Math.max(0, up - a.up) / Math.max(1, a.inner - 220 - (sharing ? 110 : 0) - a.up)), roomy: more > 0.5 && H >= 620};
}
function fitSplit(m, v, bar, a, want, n) {
  const ask = upSnap(want * a.inner), extra = bar ? 110 : 0, root = v.style, info = $("np-info"); m.classList.add("split");
  let up = ask, H = Math.max(280 + extra, a.H - Math.max(0, ask - a.up));
  for (;;) {
    const g = splitShape(a, ask, H, !!bar), stack = g.shape.stack; setShape(m, g.shape, g.k); m.classList.toggle("roomy", g.roomy); root.setProperty("--vg", `${g.gap}px`); root.setProperty("--rec", `${Math.floor(g.cap)}px`);
    const infoH = info.offsetHeight, side = stack ? infoH + (parseFloat(getComputedStyle(info.parentNode).rowGap) || 0) : 0, need = stack ? 72 + side : Math.max(72, infoH);
    const room = a.inner - restOf(v, g.gap) - g.gap - (bar ? bar.offsetHeight + g.gap : 0); up = ask;
    const low = SPLIT_STEPS.find((h) => h + extra < H);
    if (low && room - up < Math.max(need, side + g.cap * 0.8)) { H = low + extra; continue; }                     // 레코드가 갑자기 작아졌다 커지지 않게 미리 줄임
    if (room - up < need) {
      up = room - need < UP_CARDS ? UP_LINE : Math.floor(room - need);                                             // 재생바와 버튼이 밀려나기 전에 멈춤
    }
    root.setProperty("--rec", `${Math.floor(Math.max(72, Math.min(g.cap, room - up - side)))}px`); root.setProperty("--up-h", `${up}px`); break;
  }
  if (up === UP_LINE && ask > UP_LINE) return fitSplit(m, v, bar, a, UP_LINE / a.inner, n);                       // 더 보일 자리가 없는 창이면 플레이어도 줄이지 않음
  const line = up === UP_LINE; drawNext(line, line ? 1 : Math.min(n, UP_MAX), line ? 1 : Math.min(upCols(a.w), Math.max(2, n)));
  return up;
}
function fitNow() {
  const m = $("main"); if (S.view !== "now" || !m.clientWidth) { m.classList.remove("short", "tiny", "low", "stack", "slim", "roomy", "split"); S.fitKey = ""; m.classList.toggle("narrow", m.clientWidth < 560); return; }
  const v = $("view-now"), bar = !$("party-bar").hidden ? $("party-bar") : !$("together-bar").hidden ? $("together-bar") : null, n = S.snap ? nextUp(S.snap).length : 0;
  const want = n ? S.split ?? (S.snap.settings?.up_split || 0) : 0, key = [m.clientWidth, m.clientHeight, bar?.id, $("lyrics").hidden].join();
  // 같은 곡이면 알림이 뜨거나 딱지가 사라져도 크기를 다시 정하지 않음(거절당한 곡을 다시 찾는 동안 커졌다 작아졌다 하지 않게). 글이 늘어 자리가 모자랄 때만 다시
  const info = $("np-info"), song = [key, want, bar?.offsetHeight, S.songId, $("np-title").textContent, S.snap?.player.speed].join(), all = `${song},${Math.min(n, 16)}`;
  if (S.fitKey === all && info.offsetHeight <= S.infoH) { const [line, cols] = S.drawn; drawNext(line, line ? 1 : want ? Math.min(n, UP_MAX) : S.auto.u.count, cols); return; }
  if (S.fitKey !== all && S.infoKey !== song || S.fitKey === all) info.style.minHeight = "";
  S.fitKey = all; S.infoKey = song;
  $("up-grip").hidden = !n;
  if (!want || S.autoKey !== `${key},${Math.min(n, 16)}`) { S.auto = fitAuto(m, v, bar, n); S.autoKey = `${key},${Math.min(n, 16)}`; }
  S.up = want ? fitSplit(m, v, bar, S.auto, want, n) : S.auto.up;
  if (!want) drawNext(S.auto.u.line, S.auto.u.count, S.auto.u.cols);
  S.infoH = info.offsetHeight; info.style.minHeight = `${S.infoH}px`;
  $("up-grip").setAttribute("aria-valuenow", String(Math.round(S.up / S.auto.inner * 100)));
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
function glowPixels(px, w, h) {
  let a = Float32Array.from(px); const at = (x, y) => (Math.min(h - 1, Math.max(0, y)) * w + Math.min(w - 1, Math.max(0, x))) * 4;
  for (let pass = 0; pass < 3; pass++) for (const [dx, dy] of [[1, 0], [0, 1]]) { const b = new Float32Array(a.length);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) for (let c = 0; c < 3; c++) { let s = 0; for (let r = -6; r <= 6; r++) s += a[at(x + r * dx, y + r * dy) + c]; b[(y * w + x) * 4 + c] = s / 13; }
    a = b; }
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = (y * w + x) * 4, l = 0.2126 * a[i] + 0.7152 * a[i + 1] + 0.0722 * a[i + 2], f = Math.min(1, 52 / Math.max(1, l));
    const d = Math.hypot((x / (w - 1) - 0.42) / 0.62, (y / (h - 1) - 0.45) / 0.6);
    for (let c = 0; c < 3; c++) px[i + c] = a[i + c] * f; px[i + 3] = 255 * Math.max(0, 1 - d) ** 0.8; }
}
function drawGlow(im) {
  try { const c = $("glow"), g = c.getContext("2d", {willReadFrequently: true}); g.clearRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height);
    const d = g.getImageData(0, 0, c.width, c.height); glowPixels(d.data, c.width, c.height); g.putImageData(d, 0, 0); S.glow = true; } catch { S.glow = false; }
  showGlow();
}
function showGlow() { const m = S.snap?.settings?.bg_mode || "default"; $("glow").hidden = !(S.glow && S.view === "now" && m === "default"); }

// 유튜브의 4:3 그림은 위아래 검은 띠가 그려져 있어서 조금 키워 띠를 밖으로 밀어냄
function hasBars(t, w, h) { return t.kind === "web" && /youtu/.test(t.page_url || "") && Math.abs(w / h - 4 / 3) < 0.03; }

// 맨 아래 소식 줄: 새 버전이 나왔으면 그 소식, 아니면 이 버전에서 달라진 것
function tickerLine(snap, dismissed) {
  const u = snap.update || {};
  if (u.available && !u.required && !dismissed) return {update: true, items: [u.latest ? `새 버전 ${u.latest} 나왔어요. 지금 쓰는 버전은 ${snap.app.version}이에요.` : "새 버전이 나왔어요."]};
  const news = snap.app?.news || [];
  return snap.settings?.ticker !== false && news.length ? {update: false, items: news.map((n, i) => i ? n : `${snap.app.version}에서 달라진 것 · ${n}`)} : null;
}
const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
function setTicker(items) {
  const key = items.join("|"); if (S.tickerKey !== key) { S.tickerKey = key; S.tickerI = 0; S.tickerItems = items; }
  const text = calm.matches ? items[S.tickerI % items.length] : items.join("   ·   ");
  if ($("tk-a").textContent !== text) { $("tk-a").textContent = $("tk-b").textContent = text; $("tk-view").title = calm.matches ? text : ""; }
  const mv = $("tk-move").style; mv.setProperty("--tk-w", `${$("tk-view").clientWidth}px`);
  const wide = $("tk-a").offsetWidth; if (wide) mv.setProperty("--tk-s", `${Math.round(wide / 45)}s`);
}
setInterval(() => { if (calm.matches && S.tickerItems && !$("ticker").hidden) { S.tickerI++; setTicker(S.tickerItems); } }, 8000);   // 움직임을 줄인 PC에서는 한 줄씩 바꿔 보여 줌

// ---------------- 보기와 창
function setView(v) {
  if (locked() ? v !== "settings" : v === "lock") v = locked() ? "lock" : "now";
  S.view = v;
  for (const b of document.querySelectorAll(".nav-item")) b.classList.toggle("active", b.dataset.view === v);
  for (const sec of document.querySelectorAll(".view")) sec.hidden = sec.id !== `view-${v}`;
  if (v === "library") loadLib();
  if (v === "settings") showCache();
  if (v !== "pick") S.openSong = S.openRow = null;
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
function show(id) { $(id).hidden = false; }
function hide(id) { $(id).hidden = true; }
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
  copy_link: async () => { const r = await call("share_link"); if (!r.ok) return toast(r.message);
    await copyText(r.text); $("copied-text").textContent = r.text; $("copied-note").textContent = r.note || "디스코드 채팅창에 붙여넣으면 돼요.";
    hide("share-modal"); show("copied-modal"); },
  start_together: async () => { const gid = $("share-guild").hidden ? $("share-guild-id").value.trim() : $("share-guild").value;
    const r = await call("start_together", {guild_id: gid}); if (!r.ok) return toast(r.message); hide("share-modal"); if (S.snap.rooms?.on) setRoom(gid, true); else setTab("chat"); },
  resend: () => call("resend"), handoff: async () => { const r = await call("handoff"); if (r.message) toast(r.message); },
  stop_together: () => call("stop_together"),
  close_modal: () => document.querySelectorAll(".modal").forEach((m) => (m.hidden = true)),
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
  pick_bg: () => $("bg-file").click(), clear_bg: () => call("clear_background"),
  hide_ticker: () => { if (tickerLine(S.snap, S.updateDismissed)?.update) { S.updateDismissed = true; return renderUpdate(); } look({ticker: false}); toast("설정의 화면에서 다시 켤 수 있어요."); },
  check_gate: async () => { $("gate-check").textContent = "확인 중…"; const r = await call("check_gate"); $("gate-check").textContent = r.message; },
  update_now: async () => { hide("required-modal"); const r = await call("update_now"); if (!r.ok) toast(r.message); },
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
  if (!e.target.closest("#more-panel, #more-btn") && !S.moreDown) openMore(false);      // 배속 막대를 끌다 창 밖에서 놓은 것은 안 닫음
  const a = e.target.closest("[data-act]"); if (a) { e.preventDefault(); ACTIONS[a.dataset.act]?.(a); return; }
  const rail = e.target.closest("[data-rail]"); if (rail) { setTab(rail.dataset.rail); togglePanel("aside"); return; }
  if (S.peek && e.target === $("shell")) { S.peek = null; applyPanels(); return; }
  const v = e.target.closest("[data-view]"); if (v) { document.querySelectorAll(".modal").forEach((m) => (m.hidden = true)); setView(v.dataset.view); return; }
  const pk = e.target.closest("[data-pick]"); if (pk) { S.pickTab = pk.dataset.pick; S.openPl = S.openGenre = S.openSong = null; renderPick(); return; }
  const t = e.target.closest("[data-tab]"); if (t) setTab(t.dataset.tab);
});
$("seek").addEventListener("input", () => { S.seeking = true; clearTimeout(S.seekT); S.seekT = setTimeout(endSeek, 4000); const t = cur(); if (t) $("t-pos").textContent = fmt($("seek").value / 1000 * t.duration_ms); });
for (const ev of ["pointerup", "pointercancel", "blur"]) (ev === "blur" ? $("seek") : document).addEventListener(ev, () => { if (S.seeking) setTimeout(endSeek, 150); });
$("seek").addEventListener("change", () => { const t = cur(); endSeek(); if (t) call("seek", {pos_ms: Math.round($("seek").value / 1000 * t.duration_ms)}); });
document.addEventListener("pointerdown", (e) => { S.moreDown = !!e.target.closest("#more-panel"); }, true);
$("speed").addEventListener("input", (e) => pickSpeed(Number(e.target.value), 600));
$("speed").addEventListener("change", (e) => pickSpeed(Number(e.target.value), 250));
$("volume").addEventListener("input", () => { S.volTouched = true; $("vol-num").textContent = `${$("volume").value}%`; call("set_volume", {v: $("volume").value / 100}); });
$("add-form").addEventListener("submit", async (e) => { e.preventDefault(); const q = $("add-input").value.trim(); if (!q) return;
  const r = await call("add_web", {query: q}); if (r.ok) { $("add-input").value = ""; toast(r.added ? `${r.added}곡을 넣었어요.${r.failed ? ` ${r.failed}개는 열지 못했어요.` : ""}` : `넣었어요: ${r.track.title}`); } else toast(r.message); });
$("pl-new-form").addEventListener("submit", async (e) => { e.preventDefault(); const where = $("pl-new-where").value, song = S.plSong, title = $("pl-new").value;
  const r = await call("lib_act", {op: "pl_create", where, title}); if (!r.ok) return toast(r.message);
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
document.addEventListener("keydown", (e) => { if (e.key === " " && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName) && !document.activeElement.closest(".chat-log button, .react-pop, .replying, .to-end")) { e.preventDefault(); call("toggle"); }
  if (e.key === "Escape" && S.pop) return closePop(true);
  if (e.key === "Escape") { if (S.openRow && ![...document.querySelectorAll(".modal")].some((m) => !m.hidden)) openSong(null); closeTrays(); openMore(false); ACTIONS.close_modal(); if (S.peek) { S.peek = null; applyPanels(); } } });
for (const k of CHECK_KEYS) $(`s-${k}`).addEventListener("change", (e) => call("save_settings", {changes: {[k]: e.target.checked}}));
for (const k of MORE_CHECKS) $(`m-${k}`).addEventListener("change", (e) => call("save_settings", {changes: {[k]: e.target.checked}}));
for (const k of LOOK_CHECKS) $(`s-${k}`).addEventListener("change", (e) => look({[k]: e.target.checked}));
$("s-fade_s").addEventListener("input", () => { DIRTY.add("fade_s"); showFade(); });
$("s-fade_s").addEventListener("change", async (e) => { await call("save_settings", {changes: {fade_s: Number(e.target.value)}}); DIRTY.delete("fade_s"); });
for (const k of FIELD_KEYS) $(`s-${k}`).addEventListener("input", () => DIRTY.add(k));
$("first-gate").addEventListener("submit", async (e) => { e.preventDefault(); const v = $("first-gate-input").value; if (!v.trim()) return;
  const r = await call("save_settings", {changes: gateChange(v, "", S.snap.settings)}); if (r.ok) $("first-gate-input").value = ""; toast(r.ok ? "저장했어요. 칼리에 연결하는 중이에요." : r.message); });
$("bg-file").addEventListener("change", () => { const f = $("bg-file").files[0]; $("bg-file").value = ""; useImage(f); });
window.addEventListener("resize", () => { closePop(); openMore(false); applyPanels(); if (S.tickerItems) setTicker(S.tickerItems); });
if (window.ResizeObserver) { const ro = new ResizeObserver(() => fitNow()); ro.observe($("main")); ro.observe($("together-bar")); ro.observe($("party-bar")); ro.observe($("np-info")); }
connect();
