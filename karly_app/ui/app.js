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
    case "library": s.library = data; renderPick(); renderMore(); if (!$("pl-modal").hidden) renderPlChoices(); break;
    case "lyrics": s.lyrics = data; renderLyrics(); renderMore(); break;
    case "together": s.together = data && data.guild_id ? data : null; markPos();   // 끝나면 빈 값이 옴: 있다고 보면 막대가 안 사라짐
      renderTogether(); renderNow(); break;
    case "conn": s.conn = data; renderConn(); maybeLogin(); break;
    case "me": Object.assign(s, data); renderConn(); renderGuilds(); renderSettings(); break;
    case "chat": s.chat = data; renderChat(); renderPeople(); break;
    case "chat_msg": if (!asideVisible()) $("rail-chat-dot").hidden = false; s.chat.messages.push(data); if (s.chat.messages.length > 200) s.chat.messages.shift(); renderChat(); break;
    case "chat_preview": { const m = s.chat.messages.find((x) => x.id === data.id); if (m) { m.preview = data.preview; renderChat(); } break; }
    case "covers": gotCovers(data); break;
    case "covers_reset": COVERS.clear(); S.coverAsked.clear(); renderPick(); if (S.view === "library") renderLib(); break;
    case "images": S.imgGen = (S.imgGen || 0) + 1; renderChat(); renderPeople(); renderConn(); break;
    case "update": s.update = data; renderUpdate(); break;
    case "settings": s.settings = data; applyLook(); renderSettings(); renderMore(); renderConn(); renderUpdate(); renderNow(); break;
    case "busy": s.busy = data.text; $("busy-line").textContent = data.text || ""; renderNow(); break;
    case "toast": toast(data.text); break;
    case "confirm_update": $("update-text").textContent = `지금 ${s.together?.guild_name || "통화방"}에 송출 중이에요. 바꾸려면 앱을 껐다 켜야 해서, 칼리가 이 곡을 이어서 직접 틀어요. 나중에 하려면 메뉴의 버튼을 다시 눌러요.`; show("update-modal"); break;
    case "confirm_close": $("close-text").textContent = `지금 ${s.together?.guild_name || "통화방"}에 송출 중이에요. 닫으면 칼리가 이 곡을 이어서 직접 틀어요.`; show("close-modal"); break;
  }
}

// ---------------- 그리기
function renderAll() { markPos(); renderPick(); renderMore(); applyLook(); renderModes(); renderNow(); renderQueue(); renderTogether(); renderConn(); renderChat(); renderPeople(); renderSettings(); renderUpdate(); renderGuilds(); maybeLogin(); }
function cur() { const s = S.snap; return s && s.index >= 0 ? s.queue[s.index] : null; }

function renderNow() {
  const t = cur(), s = S.snap;
  $("np-title").textContent = t ? t.title : "곡을 골라 주세요";
  $("np-artist").textContent = t ? [t.artist, t.album].filter(Boolean).join(" · ") || (t.kind === "web" ? "링크로 추가한 곡" : "내 PC 파일")
                                 : "대기열이나 내 음악 폴더에서 곡을 추가하면 여기서 들을 수 있어요.";
  $("cover-label").style.background = t ? swatch(t) : "";
  const ci = $("cover-img"), csrc = t && imgSrc(t.cover);
  if (csrc) { if (ci.getAttribute("src") !== csrc) { ci.onerror = () => { ci.hidden = true; S.glow = false; showGlow(); }; ci.onload = () => { ci.classList.toggle("bars", hasBars(t, ci.naturalWidth, ci.naturalHeight)); drawGlow(ci); }; ci.src = csrc; ci.hidden = false; } }
  else { ci.hidden = true; ci.removeAttribute("src"); S.glow = false; }
  showGlow();
  const b = $("np-badges"); b.replaceChildren();
  if (t) {
    if (t.hires) b.append(el("span", {class: "badge hires", text: "Hi-Res"}));
    if (t.fmt) b.append(el("span", {class: "badge fmt", text: t.fmt}));
    const tg = s.together;
    if (tg) b.append(el("span", {class: "badge", text: s.settings.hear_while_sharing ? "통화방과 내 PC에서 같이 재생 중" : "통화방에서 재생 중 · 내 PC 소리는 꺼 둠"}));
    else if (s.player.playing && s.player.fading) b.append(el("span", {class: "badge", text: "앞 곡과 겹치는 중"}));
    else if (s.player.playing) b.append(el("span", {class: "badge", text: s.player.null_output ? "소리 장치가 없어 소리 없이 재생 중" :
      (t.hires && s.player.out_rate && s.player.out_rate < (t.sample_rate || 0) ? `장치가 ${s.player.out_rate / 1000}kHz까지라 바꿔서 재생 중` : "원음 그대로 재생 중")}));
  }
  if (t && (s.player.speed || 1) !== 1) b.append(el("span", {class: "badge fmt", text: `${s.player.speed}배속`}));
  if (t && t.skips?.length && s.settings.skip_sponsors) b.append(el("span", {class: "badge extra", text: `광고 구간 ${t.skips.length}곳 건너뜀`}));
  $("np-eyebrow").textContent = s.together ? "칼리로 다 같이 듣는 중" : "NOW PLAYING";
  const playing = s.together ? ["live", "starting", "queued"].includes(s.together.phase) : (s.player.playing && !s.player.paused);
  $("cover").classList.toggle("spin", s.together ? s.together.phase === "live" : playing);
  $("play-btn").classList.toggle("preparing", !s.together && !!s.player.preparing);
  $("play-icon").innerHTML = playing ? '<path d="M9 5v14M15 5v14"/>' : '<path d="m7 4 13 8-13 8z"/>';
  $("play-btn").setAttribute("aria-label", playing ? "일시정지" : "재생");
  $("np-note").textContent = s.busy || (s.together ? "" : s.player.error) || "";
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
  $("seek").disabled = !dur;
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
function renderLyrics() {
  const s = S.snap, ly = s?.lyrics, t = cur(), box = $("lyrics"); clearTimeout(S.lyricT);
  const mine = ly && t && ly.track_id === t.id && s.settings.lyrics, show = mine && (ly.state === "ok" || (ly.state === "loading" && !box.hidden));
  if (box.hidden === !!show) { box.hidden = !show; fitNow(); }
  if (!show) return;
  const pos = songPos() - (ly.offset_ms || 0), i = lyricAt(ly.lines, pos), put = (id, line) => { const x = line ? line[1] || "♪" : ""; if ($(id).textContent !== x) $(id).textContent = x; };
  put("ly-prev", ly.lines[i - 1]); put("ly-now", ly.lines[i] || (ly.lines.length ? [0, "♪"] : null)); put("ly-next", ly.lines[i + 1]);
  const playing = s.together ? s.together.phase === "live" : s.player.playing && !s.player.paused, nxt = ly.lines[i + 1];
  const cut = nxt ? (t.skips || []).reduce((n, [a, b]) => a >= pos + (ly.offset_ms || 0) && b <= nxt[0] + (ly.offset_ms || 0) ? n + b - a : n, 0) : 0;      // 그 사이에 건너뛸 구간은 안 기다림
  const wait = nxt ? (nxt[0] - pos - cut) / (s.player.speed || 1) : 1e9;                 // 다음 줄이 곧 나올 때만 그 시각에 한 번 다시 그림
  if (playing && wait < 1100) S.lyricT = setTimeout(renderLyrics, Math.max(20, wait + 10));
}
// ---- 곡 메뉴
const SPEEDS = [0.75, 1, 1.25, 1.5, 1.75, 2], MORE_CHECKS = ["related", "lyrics", "skip_sponsors"];
const LYRIC_NOTE = {ok: "앞, 지금, 다음 줄이 보여요", none: "이 곡은 시간이 맞는 가사를 찾지 못했어요", loading: "가사를 찾는 중…", error: "지금은 가사 서비스에 닿지 않아요", off: "앞, 지금, 다음 줄이 보여요"};
function secs(ms) { return `${ms > 0 ? "+" : ""}${Math.round(ms / 100) / 10}초`; }
function renderMore() {
  const s = S.snap; if (!s?.settings) return;
  const v = s.player.speed || 1, ly = s.lyrics || {state: "off"}, t = cur();
  const song = t && songOf(t), fav = !!song && favWhere(song).length > 0; $("fav-btn").disabled = !t; $("fav-btn").textContent = fav ? "★ 즐겨찾기에 있어요" : "☆ 즐겨찾기에 담기"; $("fav-btn").classList.toggle("on", fav); $("fav-btn").setAttribute("aria-pressed", String(fav));
  $("mp3-btn").hidden = !(s.app?.mp3 && s.settings.mp3 && t && t.kind === "web") && !S.mp3?.busy; $("mp3-btn").textContent = S.mp3?.busy ? `${S.mp3.text} 누르면 그만둬요` : "MP3로 저장"; $("mp3-row").hidden = !s.app?.mp3;
  $("more-btn").classList.toggle("on", v !== 1 || !!s.settings.related);
  for (const k of MORE_CHECKS) $(`m-${k}`).checked = !!s.settings[k];
  $("more-lyrics").textContent = t && s.settings.lyrics ? LYRIC_NOTE[ly.state] || "" : LYRIC_NOTE.off;
  $("more-sync").hidden = !(s.settings.lyrics && ly.state === "ok"); $("sync-num").textContent = `싱크 ${secs(ly.offset_ms || 0)}`;
  if (S.speedShown !== v) { S.speedShown = v; $("speeds").replaceChildren(...SPEEDS.map((x) => el("button", {class: "chip-btn" + (x === v ? " on" : ""), "aria-pressed": String(x === v), text: x === 1 ? "보통" : `${x}`, onclick: () => setSpeed(x)}))); }
}
async function setSpeed(v) { const r = await call("set_speed", {v}); if (!r.ok) toast(r.message); }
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
const lib = () => S.snap?.library || {state: "login", karly: {favorites: [], playlists: [], history: [], picks: {items: []}, genres: []}, pc: {favorites: [], playlists: []}, recent: []};
function favWhere(song) { const l = lib(); return ["karly", "pc"].filter((w) => (l[w].favorites || []).some((x) => sameSong(x, song))); }
function allLists() { const l = lib(); return [...(l.karly.playlists || []).map((p) => ({...p, where: "karly"})), ...l.pc.playlists.map((p) => ({...p, where: "pc"}))]; }
const LIB_NOTE = {login: "로그인하면 디스코드에서 담아 둔 목록이 여기에도 보여요. 지금 담는 곡은 이 PC에만 남아요.", old: "칼리 쪽을 새로 넣으면 디스코드의 목록이 여기에도 보여요. 지금 담는 곡은 이 PC에만 남아요.",
  offline: "칼리에 연결되지 않아서 마지막으로 본 목록이에요. 틀 수는 있고, 고치는 건 연결된 뒤에 할 수 있어요.", loading: "칼리에게서 목록을 받는 중…", ok: ""};
async function act(op, args, done) { const r = await call("lib_act", {op, ...args}); toast(r.ok ? done : r.message); return r; }
async function playSongs(songs, mode) { const r = await call("lib_play", {songs, mode}); toast(r.ok ? (mode === "queue" ? `${r.added}곡을 대기열에 넣었어요.` : "") + (r.missing ? ` ${r.missing}곡은 파일이 없어졌어요.` : "") : r.message); }
function songRow(s, where, onRemove) {
  const acts = el("span", {class: "row-acts"}, where === "pc" ? el("span", {class: "badge", text: "이 PC"}) : null,
    el("button", {class: "btn ghost small", text: "대기열에", onclick: () => playSongs([s], "queue")}), onRemove ? el("button", {class: "icon-btn small", "aria-label": "빼기", title: "빼기", text: "✕", onclick: onRemove}) : null);
  return trackRow({title: s.title, artist: s.artist || "", duration_ms: s.duration_ms || 0, url: s.url, path: s.path, thumb: s.thumb}, 0, false, () => playSongs([s], "play"), acts);
}
function songList(songs, empty) { return el("ol", {class: "track-list"}, ...(songs.length ? songs : [el("li", {class: "muted", text: empty})])); }
function playAll(songs) { return songs.length ? el("div", {class: "row pick-acts"}, el("button", {class: "btn small", text: "모두 재생", onclick: () => playSongs(songs, "play")}), el("button", {class: "btn ghost small", text: "모두 대기열에", onclick: () => playSongs(songs, "queue")})) : null; }
const PICKS = {
  fav(box, l) {
    const rows = [...(l.karly.favorites || []).map((s) => ["karly", s]), ...l.pc.favorites.map((s) => ["pc", s])];
    box.append(playAll(rows.map((r) => r[1])) || "", songList(rows.map(([w, s]) => songRow(s, w, () => act("fav_remove", {where: w, song: s}, "즐겨찾기에서 뺐어요."))), "아직 없어요. 재생 화면의 점 세 개 버튼에서 지금 듣는 곡을 담을 수 있어요."));
  },
  pl(box, l) {
    const p = S.openPl && allLists().find((x) => x.where === S.openPl.where && x.id === S.openPl.id);
    if (!p) {
      S.openPl = null; const lists = allLists();
      box.append(el("ol", {class: "track-list"}, ...(lists.length ? lists.map((x) => trackRow({title: x.title, artist: [`${x.songs.length}곡`, x.desc].filter(Boolean).join(" · "), duration_ms: 0, url: x.songs[0]?.url, path: x.songs[0]?.path}, 0, false, () => { S.openPl = {where: x.where, id: x.id}; renderPick(); },
        x.where === "pc" ? el("span", {class: "badge", text: "이 PC"}) : null)) : [el("li", {class: "muted", text: "아직 없어요."})])), newListForm(l)); return;
    }
    const ref = {where: p.where, pl: p.id}, name = el("input", {type: "text", value: p.title, maxlength: "100", "aria-label": "플레이리스트 이름"});
    box.append(el("div", {class: "row pick-acts"}, el("button", {class: "btn ghost small", text: "← 목록", onclick: () => { S.openPl = null; renderPick(); }}), name,
      el("button", {class: "btn ghost small", text: "이름 저장", onclick: () => act("pl_edit", {...ref, title: name.value}, "이름을 바꿨어요.")}),
      el("button", {class: "btn danger-ghost small", text: "지우기", onclick: () => { if (confirm(`'${p.title}' 플레이리스트를 지울까요?${p.where === "karly" ? " 디스코드에서도 없어져요." : ""} 되돌릴 수 없어요.`)) act("pl_delete", ref, "플레이리스트를 지웠어요."); }})),
      p.desc ? el("p", {class: "muted small", text: p.desc}) : "", playAll(p.songs) || "", songList(p.songs.map((s) => songRow(s, "", () => act("pl_remove", {...ref, song: s}, "뺐어요."))), "아직 곡이 없어요."));
  },
  recent(box, l) {
    const h = l.karly.history || [], g = (S.snap.guilds || []).find((x) => x.id === l.karly.history_guild);
    if (h.length) box.append(el("h3", {class: "pick-h", text: `${g ? g.name : "서버"}에서 칼리가 튼 곡`}), songList(h.map((s) => songRow(s, "")), ""));
    box.append(el("h3", {class: "pick-h", text: "이 PC에서 들은 곡"}), songList(l.recent.map((s) => songRow(s, "")), "아직 없어요."));
  },
  today(box, l) {
    const p = l.karly.picks || {items: []}, edit = l.karly.can_edit_picks && l.state === "ok";
    box.append(p.note ? el("p", {class: "muted", text: p.note}) : "", playAll(p.items) || "", songList(p.items.map((s) => songRow(s, "", edit ? () => act("pick_remove", {where: "karly", song: s}, "추천곡에서 뺐어요.") : null)), "오늘의 추천곡이 아직 없어요."));
  },
  genre(box, l) {
    const names = l.karly.genres || [];
    box.append(el("div", {class: "genres"}, ...names.map((n) => el("button", {class: "genre", text: n, disabled: l.state === "ok" ? null : "", onclick: async () => { toast("칼리가 곡을 고르는 중이에요."); const r = await call("lib_genre", {name: n}); toast(r.ok ? `${n} ${r.added}곡을 넣었어요.` : r.message); }}))),
      names.length ? "" : el("p", {class: "muted", text: "칼리에 연결되면 고를 수 있어요."}));
  },
};
function newListForm(l) {
  const name = el("input", {type: "text", maxlength: "100", placeholder: "새 플레이리스트 이름", "aria-label": "새 플레이리스트 이름"}), where = el("select", {"aria-label": "어디에 둘지"}, ...(l.state === "ok" ? [el("option", {value: "karly", text: "칼리와 같이"})] : []), el("option", {value: "pc", text: "이 PC에만"}));
  return el("form", {class: "add-row pick-acts", onsubmit: (e) => { e.preventDefault(); act("pl_create", {title: name.value, where: where.value}, "만들었어요."); }}, name, where, el("button", {class: "btn", type: "submit", text: "만들기"}));
}
function renderPick() {
  if (S.view !== "pick" || !S.snap) return;
  const l = lib(), tab = S.pickTab ||= "fav", box = $("pick-body"), typing = box.contains(document.activeElement) && document.activeElement.tagName === "INPUT" ? document.activeElement.value : null;
  for (const b of document.querySelectorAll("[data-pick]")) b.classList.toggle("on", b.dataset.pick === tab);
  $("pick-note").textContent = LIB_NOTE[l.state] || ""; box.replaceChildren(); PICKS[tab](box, l);
  if (typing !== null) { const i = box.querySelector("input"); if (i) { i.value = typing; i.focus(); } }      // 쓰는 중에 목록이 새로 와도 글이 안 사라지게
}
// 지금 듣는 곡을 플레이리스트에 담는 창
function renderPlChoices() {
  const song = S.plSong; if (!song) return; const l = lib(), file = !!song.path;
  $("pl-song").textContent = [song.title, song.artist].filter(Boolean).join(" · ");
  const rows = allLists().filter((p) => !file || p.where === "pc"), put = (op, args, name) => act(op, {...args, song}, `${name}에 담았어요.`).then((r) => { if (r.ok) hide("pl-modal"); });
  $("pl-choices").replaceChildren(...rows.map((p) => el("button", {class: "pl-choice", onclick: () => put("pl_add", {where: p.where, pl: p.id}, `'${p.title}'`)}, el("span", {text: p.title}), el("small", {text: `${p.songs.length}곡${p.where === "pc" ? " · 이 PC" : ""}`}))),
    ...(l.karly.can_edit_picks && l.state === "ok" && !file ? [el("button", {class: "pl-choice", onclick: () => put("pick_add", {where: "karly"}, "오늘의 추천곡")}, el("span", {text: "오늘의 추천곡"}), el("small", {text: "모두에게 보여요"}))] : []),
    ...(rows.length ? [] : [el("p", {class: "muted small", text: file ? "내 PC 파일은 이 PC에만 두는 플레이리스트에 담을 수 있어요." : "아직 플레이리스트가 없어요. 아래에서 만들어 주세요."})]));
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
  const t = s.index >= 0 ? s.queue[s.index] : null; if (!t) return null;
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
  const rest = nextUp(s), key = `${line}|${count}|${cols}`; if (S.upKey === key) return; S.upKey = key;
  $("up-next").classList.toggle("line", line); $("up-list").style.setProperty("--up-cols", cols);
  $("up-list").replaceChildren(...rest.slice(0, count).map((i) => trackRow(s.queue[i], 0, false, () => call("play_index", {i}))));
  $("up-title").textContent = s.repeat === "one" && s.index >= 0 ? (line ? "한 곡 반복 중" : "한 곡 반복 중 · 다음을 누르면 나올 곡") : s.queue[rest[0]]?.auto ? "다음 곡 · 연관 재생" : "다음 곡";
  if (!rest.length) $("up-list").append(el("li", {class: "none", text: "다음 곡이 없어요."}));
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
  $("tb-msg").textContent = tg.reason || tg.message || (tg.phase === "live" ? "앱을 끄거나 PC가 잠들면 칼리가 알아채고, 같은 곡을 멈춘 자리부터 직접 이어서 틀어요." : "");
  $("tb-msg").classList.toggle("usual", !tg.reason && !tg.message);
  $("tb-resend").hidden = !tg.can_resend;
  $("tb-handoff").hidden = !["live", "paused"].includes(tg.phase);
}
function renderConn() {
  const s = S.snap; if (!s) return;
  const st = s.conn.state, me = s.me || {};
  const titles = {online: "칼리에 연결됨", connecting: "칼리에 연결하는 중", offline: "칼리에 연결할 수 없어요", login: "로그인이 필요해요",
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
  if (tg) line.append(el("span", {class: "dot live"}), document.createTextNode(`${tg.guild_name || "서버"} · ${PHASE[tg.phase] || ""}`));
  else if (st === "online") line.append(el("span", {class: "dot ok"}), document.createTextNode("칼리 대기 중"));
  else line.append(el("span", {class: "dot " + (st === "connecting" ? "warn" : "bad")}), document.createTextNode(s.conn.message || ""));
  const pres = {on: "디스코드에 'Karly에서 듣는 중' 표시 중", no_discord: "디스코드 앱이 꺼져 있어 상태를 못 띄워요",
    no_id: "디스코드 상태 표시: 앱 ID가 없어요", off: "디스코드 상태 표시 꺼짐"};
  $("conn-presence").textContent = pres[s.presence] || "";
}
function maybeLogin() {
  const s = S.snap;
  if (s.conn.state === "login" && !S.loginShown) { S.loginShown = true; $("login-err").textContent = s.conn.message || ""; show("login-modal"); }
  if (s.conn.state === "online") { S.loginShown = false; if (!$("login-modal").hidden) hide("login-modal"); }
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
  if (u.required && !S.requiredShown) { S.requiredShown = true; show("required-modal"); }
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
function addEmoji(code) {
  const box = $("chat-input"), at = box.selectionStart ?? box.value.length, to = box.selectionEnd ?? at, add = `:${code}: `;
  if (box.value.length - (to - at) + add.length > 500) return toast("500자까지 보낼 수 있어요.");
  box.value = box.value.slice(0, at) + add + box.value.slice(to); box.focus(); box.setSelectionRange?.(at + add.length, at + add.length); drawDraft();
}
function drawDraft() {                                                           // 서버 이모지가 있을 때만 보낼 모습을 그림으로
  const raw = $("chat-input").value, list = S.snap?.chat?.emojis || [], text = expandEmojis(raw, list), box = $("chat-draft");
  box.replaceChildren(); box.hidden = text === raw;
  if (!box.hidden) renderTextInto(box, {text, emoji_imgs: Object.fromEntries(list.map((e) => [e.id, e.img]))});
}
function renderChat() {
  const c = S.snap.chat, log = $("chat-log");
  const muted = c.muted_until && c.muted_until * 1000 > Date.now();
  $("chat-head").textContent = !S.snap.me?.name ? "로그인하면 같이 듣는 사람과 채팅할 수 있어요."
    : c.joined ? (muted ? `채팅이 ${new Date(c.muted_until * 1000).toLocaleString()}까지 막혀 있어요. 듣기는 그대로 돼요.` : "디스코드를 거치지 않고 칼리를 통해 전달돼요. 저장되지 않아요.")
    : (c.notice || "다 같이 듣기를 시작하면 그 서버 사람들과 채팅할 수 있어요.");
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
  log.replaceChildren();
  for (const m of c.messages) {
    const body = el("div", {class: "msg-body"});
    const meta = el("div", {class: "msg-meta"}, el("b", {text: m.name || "?"}), el("span", {text: new Date((m.at || 0) * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"})}));
    if (!m.mine) meta.append(el("button", {class: "report", text: "신고", onclick: () => { if (confirm("이 메시지를 관리자에게 신고할까요? 내 화면에서는 바로 가려져요.")) call("report", {msg_id: m.id}); }}));
    const txt = el("div", {class: "msg-text"}); renderTextInto(txt, m);
    body.append(meta, txt);
    if (m.preview) body.append(el("div", {class: "preview", onclick: () => call("open_url", {url: m.preview.url})},
      el("b", {text: m.preview.title}), el("span", {class: "muted", text: [m.preview.site, m.preview.description].filter(Boolean).join(" · ")})));
    log.append(el("div", {class: "msg"}, avatar(m), body));
  }
  if (atBottom) log.scrollTop = log.scrollHeight;
  $("chat-input").disabled = !c.joined || muted;
  const tray = $("emoji-tray"); tray.replaceChildren();
  for (const [code, e] of emojiCodes(c.emojis)) { const src = imgSrc(e.img); if (!src) continue;
    tray.append(el("button", {type: "button", title: `:${code}:`, onclick: () => addEmoji(code)}, el("img", {src, alt: `:${code}:`}))); }
  drawDraft();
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
const CHECK_KEYS = ["resume_after_share", "upload_local", "fallback_search", "hear_while_sharing", "presence", "link_previews", "mp3"];   // 누르면 바로 저장
const LOOK_CHECKS = ["bg_blur", "ticker"];
const DIRTY = new Set();                                                          // 쓰는 중인 칸은 새 값으로 덮지 않음
function renderSettings() {
  const s = S.snap.settings; if (!s) return;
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
  else row.append(el("button", {class: "btn discord small", text: "로그인", onclick: () => show("login-modal")}));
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
  if (asideVisible()) $("rail-chat-dot").hidden = true;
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
function nextShape(w, free, n) {
  const cols = Math.max(1, Math.min(4, Math.floor((w + 10) / 250))), rows = Math.min(4, Math.floor((free + UP_LINE - 28 + 10) / 74));
  return rows < 1 || !n ? {line: true, count: 1, cols: 1} : {line: false, count: Math.min(n, rows * cols), cols: Math.min(cols, Math.max(2, n))};
}
function grow(w, h) { return Math.round(Math.max(1, Math.min(2, w / 900, h / 680)) * 100) / 100; }            // 큰 창에서 얼마나 키울지
function fitNow() {
  const m = $("main"); if (S.view !== "now" || !m.clientWidth) { m.classList.remove("short", "tiny", "low", "stack", "slim"); m.classList.toggle("narrow", m.clientWidth < 560); return; }
  const shape = nowShape(m.clientWidth, m.clientHeight, !$("together-bar").hidden); for (const k in shape) m.classList.toggle(k, shape[k]);
  const root = document.documentElement.style, k = grow(m.clientWidth, m.clientHeight);
  root.setProperty("--k", k); root.setProperty("--kc", Math.round((1 + (k - 1) * 0.6) * 100) / 100); root.setProperty("--now-w", k > 1 ? `${Math.round(900 * k)}px` : "none"); m.classList.toggle("big", k > 1);
  const v = $("view-now"), gap = parseFloat(getComputedStyle(v).rowGap) || 0;
  let used = 0; for (const c of v.children) if (c.id !== "now-top" && c.id !== "up-next" && c.offsetHeight) used += c.offsetHeight + gap;
  used += UP_LINE + gap;                                                       // 다음 곡 한 줄 자리는 늘 남겨 둠
  const bar = $("together-bar"), cs = getComputedStyle(m);
  const w = Math.min(k > 1 ? 900 * k : 1e4, m.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight));
  const h = m.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom) - used - (bar.hidden ? 0 : bar.offsetHeight + gap);
  const rec = recordSize(shape.stack, w, h, $("np-info").offsetHeight, k); root.setProperty("--rec", `${rec}px`);
  const n = S.snap ? nextUp(S.snap).length : 0, u = nextShape(w, h - (shape.stack ? rec + $("np-info").offsetHeight + 16 : Math.max(rec, $("np-info").offsetHeight)), n);
  drawNext(u.line, u.count, u.cols);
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
  S.view = v;
  for (const b of document.querySelectorAll(".nav-item")) b.classList.toggle("active", b.dataset.view === v);
  for (const sec of document.querySelectorAll(".view")) sec.hidden = sec.id !== `view-${v}`;
  if (v === "library") loadLib();
  if (v === "settings") showCache();
  if (v === "pick") { renderPick(); call("lib_refresh"); }          // 디스코드에서 바꾼 것도 보이게 열 때 한 번 새로 받음
  if (S.peek === "side") S.peek = null;
  showGlow(); applyPanels();
}
function setTab(t) {
  S.tab = t;
  for (const b of document.querySelectorAll(".tab")) b.classList.toggle("active", b.dataset.tab === t);
  for (const id of ["chat", "people"]) $(`tab-${id}`).hidden = id !== t;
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
  box.textContent = r.ok ? `${r.channel_name ? r.channel_name + "에 있어요. " : ""}${r.busy ? "지금 누가 송출 중이라 대기열에 들어가요." : "바로 틀 수 있어요."}` : (r.message || "");
  box.className = "share-state " + (r.ok ? "ok" : r.ok === false ? "bad" : "");
  $("share-kbps").textContent = r.bitrate_k ? `이 방은 ${r.bitrate_k}kbps` : "방 설정";
}

const ACTIONS = {
  shuffle: async () => { const r = await call("set_mode", {shuffle: !S.snap.shuffle}); toast(r.ok ? (S.snap.shuffle ? "섞어서 재생해요. 지금 곡 다음부터 섞여요." : "원래 순서로 재생해요.") : r.message); },
  repeat: async () => { const m = (REPEAT[S.snap.repeat] || REPEAT.off)[1], r = await call("set_mode", {repeat: m}); toast(r.ok ? {off: "반복을 껐어요.", one: "이 곡만 반복해요.", all: "대기열 전체를 반복해요."}[m] : r.message); },
  more: () => openMore($("more-panel").hidden),
  fav: async () => { const t = cur(); if (!t) return; const song = songOf(t), on = favWhere(song);
    if (!on.length) { const r = await call("lib_act", {op: "fav_add", song}); return toast(r.ok ? (r.where === "pc" ? "이 PC의 즐겨찾기에 담았어요." : "즐겨찾기에 담았어요. 디스코드에서도 보여요.") : r.message); }
    for (const where of on) { const r = await call("lib_act", {op: "fav_remove", where, song}); if (!r.ok) return toast(r.message); } toast("즐겨찾기에서 뺐어요."); },
  mp3: async () => { if (S.mp3?.busy) return call("stop_mp3"); const r = await call("save_mp3"); toast(r.message); },
  open_pl: () => { const t = cur(); if (!t) return toast("먼저 곡을 골라 주세요."); openMore(false); S.plSong = songOf(t); $("pl-new").value = ""; renderPlChoices(); show("pl-modal"); },
  lyric_sync: async (a) => { const d = Number(a.dataset.ms), r = await call("set_lyric_sync", {ms: d ? (S.snap.lyrics?.offset_ms || 0) + d : 0}); if (!r.ok) toast(r.message); },
  clear_queue: async () => { const r = await call("clear_queue"); toast(r.removed ? `${r.removed}곡을 뺐어요.${cur() ? " 지금 곡은 그대로 있어요." : ""}` : "뺄 곡이 없어요."); },
  toggle: () => call("toggle"), next: () => call("next"), prev: () => call("prev"),
  open_share: () => { const t = cur(); if (!t) return toast("먼저 곡을 골라 주세요.");
    $("share-track").textContent = `${t.title}${t.artist ? " · " + t.artist : ""}`; renderGuilds(); show("share-modal"); refreshShareState(); },
  copy_link: async () => { const r = await call("share_link"); if (!r.ok) return toast(r.message);
    await copyText(r.text); $("copied-text").textContent = r.text; $("copied-note").textContent = r.note || "디스코드 채팅창에 붙여넣으면 돼요.";
    hide("share-modal"); show("copied-modal"); },
  start_together: async () => { const gid = $("share-guild").hidden ? $("share-guild-id").value.trim() : $("share-guild").value;
    const r = await call("start_together", {guild_id: gid}); if (!r.ok) return toast(r.message); hide("share-modal"); setTab("chat"); },
  resend: () => call("resend"), handoff: async () => { const r = await call("handoff"); if (r.message) toast(r.message); },
  stop_together: () => call("stop_together"),
  close_modal: () => document.querySelectorAll(".modal").forEach((m) => (m.hidden = true)),
  login: async () => { if (Date.now() - (S.loginAt || 0) < 3000) return; S.loginAt = Date.now();   // 빠르게 두 번 누른 건 한 번으로
    $("login-err").textContent = "브라우저에서 디스코드 승인 화면을 열었어요. 승인하고 돌아오세요. 안 보이면 다시 눌러 주세요."; const r = await call("login");
    if (r.reason === "replaced") return;                       // 새로 연 로그인 쪽이 결과를 알려 줌
    $("login-err").textContent = r.ok ? "" : r.message; if (r.ok) { hide("login-modal"); toast("연결됐어요."); } },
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
  wipe: () => show("wipe-modal"),
  wipe_yes: async () => { const r = await call("wipe"); hide("wipe-modal"); toast(r.ok ? "모두 지웠어요. 앱을 닫아요." : "지우지 못했어요."); },
};
document.addEventListener("click", (e) => {
  if (!e.target.closest("#more-panel, #more-btn")) openMore(false);
  const a = e.target.closest("[data-act]"); if (a) { e.preventDefault(); ACTIONS[a.dataset.act]?.(a); return; }
  const rail = e.target.closest("[data-rail]"); if (rail) { setTab(rail.dataset.rail); togglePanel("aside"); return; }
  if (S.peek && e.target === $("shell")) { S.peek = null; applyPanels(); return; }
  const v = e.target.closest("[data-view]"); if (v) { document.querySelectorAll(".modal").forEach((m) => (m.hidden = true)); setView(v.dataset.view); return; }
  const pk = e.target.closest("[data-pick]"); if (pk) { S.pickTab = pk.dataset.pick; S.openPl = null; renderPick(); return; }
  const t = e.target.closest("[data-tab]"); if (t) setTab(t.dataset.tab);
});
$("seek").addEventListener("input", () => { S.seeking = true; clearTimeout(S.seekT); S.seekT = setTimeout(endSeek, 4000); const t = cur(); if (t) $("t-pos").textContent = fmt($("seek").value / 1000 * t.duration_ms); });
for (const ev of ["pointerup", "pointercancel", "blur"]) (ev === "blur" ? $("seek") : document).addEventListener(ev, () => { if (S.seeking) setTimeout(endSeek, 150); });
$("seek").addEventListener("change", () => { const t = cur(); endSeek(); if (t) call("seek", {pos_ms: Math.round($("seek").value / 1000 * t.duration_ms)}); });
$("volume").addEventListener("input", () => { S.volTouched = true; $("vol-num").textContent = `${$("volume").value}%`; call("set_volume", {v: $("volume").value / 100}); });
$("add-form").addEventListener("submit", async (e) => { e.preventDefault(); const q = $("add-input").value.trim(); if (!q) return;
  const r = await call("add_web", {query: q}); if (r.ok) { $("add-input").value = ""; toast(r.added ? `${r.added}곡을 넣었어요.${r.failed ? ` ${r.failed}개는 열지 못했어요.` : ""}` : `넣었어요: ${r.track.title}`); } else toast(r.message); });
$("pl-new-form").addEventListener("submit", async (e) => { e.preventDefault(); const where = $("pl-new-where").value, song = S.plSong, title = $("pl-new").value;
  const r = await call("lib_act", {op: "pl_create", where, title}); if (!r.ok) return toast(r.message);
  if ((await act("pl_add", {where, pl: r.created, song}, `'${title.trim()}'에 담았어요.`)).ok) hide("pl-modal"); });
$("chat-form").addEventListener("submit", async (e) => { e.preventDefault(); const text = expandEmojis($("chat-input").value, S.snap.chat.emojis); if (!text.trim()) return;
  if (text.length > 500) return toast("너무 길어요. 서버 이모지는 하나가 30자쯤으로 세어져요.");
  const r = await call("send_chat", {text}); if (r.ok) { $("chat-input").value = ""; drawDraft(); } else if (r.message) toast(r.message); });
$("chat-input").addEventListener("input", drawDraft);
$("pair-form").addEventListener("submit", async (e) => { e.preventDefault(); const r = await call("pair", {code: $("pair-code").value});
  $("login-err").textContent = r.ok ? "" : r.message; if (r.ok) { hide("login-modal"); toast("연결됐어요."); } });
$("share-guild").addEventListener("change", refreshShareState);
$("share-guild-id").addEventListener("change", refreshShareState);
$("lib-filter").addEventListener("input", renderLib);
document.addEventListener("keydown", (e) => { if (e.key === " " && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) { e.preventDefault(); call("toggle"); }
  if (e.key === "Escape") { openMore(false); ACTIONS.close_modal(); if (S.peek) { S.peek = null; applyPanels(); } } });
for (const k of CHECK_KEYS) $(`s-${k}`).addEventListener("change", (e) => call("save_settings", {changes: {[k]: e.target.checked}}));
for (const k of MORE_CHECKS) $(`m-${k}`).addEventListener("change", (e) => call("save_settings", {changes: {[k]: e.target.checked}}));
for (const k of LOOK_CHECKS) $(`s-${k}`).addEventListener("change", (e) => look({[k]: e.target.checked}));
$("s-fade_s").addEventListener("input", () => { DIRTY.add("fade_s"); showFade(); });
$("s-fade_s").addEventListener("change", async (e) => { await call("save_settings", {changes: {fade_s: Number(e.target.value)}}); DIRTY.delete("fade_s"); });
for (const k of FIELD_KEYS) $(`s-${k}`).addEventListener("input", () => DIRTY.add(k));
$("first-gate").addEventListener("submit", async (e) => { e.preventDefault(); const v = $("first-gate-input").value; if (!v.trim()) return;
  const r = await call("save_settings", {changes: gateChange(v, "", S.snap.settings)}); if (r.ok) $("first-gate-input").value = ""; toast(r.ok ? "저장했어요. 칼리에 연결하는 중이에요." : r.message); });
$("bg-file").addEventListener("change", () => { const f = $("bg-file").files[0]; $("bg-file").value = ""; useImage(f); });
window.addEventListener("resize", () => { openMore(false); applyPanels(); if (S.tickerItems) setTicker(S.tickerItems); });
if (window.ResizeObserver) { const ro = new ResizeObserver(() => fitNow()); ro.observe($("main")); ro.observe($("together-bar")); ro.observe($("np-info")); }
connect();
