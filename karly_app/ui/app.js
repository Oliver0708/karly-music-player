"use strict";
// Karly 화면. 남이 쓴 글(채팅, 곡 이름, 서버 이름)은 모두 textContent로만 넣어요(innerHTML 안 씀).
const KEY = new URLSearchParams(location.search).get("k") || "";
const S = {snap: null, view: "now", tab: "next", lib: [], seeking: false, updateDismissed: false};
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
    case "tick": { const was = !!s.together; Object.assign(s, {player: data.player, together: data.together, presence: data.presence});
      if (was !== !!s.together) { renderTogether(); renderNow(); } else renderProgress(); renderConn(); break; }
    case "queue": s.queue = data.queue; s.index = data.index; renderQueue(); renderNow(); break;
    case "player": s.player = data; renderNow(); break;
    case "together": s.together = data && data.guild_id ? data : null;   // 끝나면 빈 값이 옴: 있다고 보면 막대가 안 사라짐
      renderTogether(); renderNow(); break;
    case "conn": s.conn = data; renderConn(); maybeLogin(); break;
    case "me": Object.assign(s, data); renderConn(); renderGuilds(); renderSettings(); break;
    case "chat": s.chat = data; renderChat(); renderPeople(); break;
    case "chat_msg": s.chat.messages.push(data); if (s.chat.messages.length > 200) s.chat.messages.shift(); renderChat(); break;
    case "chat_preview": { const m = s.chat.messages.find((x) => x.id === data.id); if (m) { m.preview = data.preview; renderChat(); } break; }
    case "images": S.imgGen = (S.imgGen || 0) + 1; renderChat(); renderPeople(); renderConn(); break;
    case "update": s.update = data; renderUpdate(); break;
    case "settings": s.settings = data; renderSettings(); renderConn(); break;
    case "busy": s.busy = data.text; $("busy-line").textContent = data.text || ""; renderNow(); break;
    case "toast": toast(data.text); break;
    case "confirm_close": $("close-text").textContent = `지금 ${s.together?.guild_name || "통화방"}에 송출 중이에요. 닫으면 칼리가 이 곡을 이어서 직접 틀어요.`; show("close-modal"); break;
  }
}

// ---------------- 그리기
function renderAll() { renderNow(); renderQueue(); renderTogether(); renderConn(); renderChat(); renderPeople(); renderSettings(); renderUpdate(); renderGuilds(); maybeLogin(); }
function cur() { const s = S.snap; return s && s.index >= 0 ? s.queue[s.index] : null; }

function renderNow() {
  const t = cur(), s = S.snap;
  $("np-title").textContent = t ? t.title : "곡을 골라 주세요";
  $("np-artist").textContent = t ? [t.artist, t.album].filter(Boolean).join(" · ") || (t.kind === "web" ? "링크로 추가한 곡" : "내 PC 파일")
                                 : "대기열이나 내 음악 폴더에서 곡을 추가하면 여기서 들을 수 있어요.";
  $("cover-label").style.background = t ? swatch(t) : "";
  const ci = $("cover-img"), csrc = t && imgSrc(t.cover);
  if (csrc) { if (ci.getAttribute("src") !== csrc) { ci.onerror = () => { ci.hidden = true; }; ci.src = csrc; ci.hidden = false; } }
  else { ci.hidden = true; ci.removeAttribute("src"); }
  const b = $("np-badges"); b.replaceChildren();
  if (t) {
    if (t.hires) b.append(el("span", {class: "badge hires", text: "Hi-Res"}));
    if (t.fmt) b.append(el("span", {class: "badge fmt", text: t.fmt}));
    const tg = s.together;
    if (tg) b.append(el("span", {class: "badge", text: s.settings.hear_while_sharing ? "통화방과 내 PC에서 같이 재생 중" : "통화방에서 재생 중 · 내 PC 소리는 꺼 둠"}));
    else if (s.player.playing) b.append(el("span", {class: "badge", text: s.player.null_output ? "소리 장치가 없어 소리 없이 재생 중" :
      (t.hires && s.player.out_rate && s.player.out_rate < (t.sample_rate || 0) ? `장치가 ${s.player.out_rate / 1000}kHz까지라 바꿔서 재생 중` : "원음 그대로 재생 중")}));
  }
  $("np-eyebrow").textContent = s.together ? "칼리로 다 같이 듣는 중" : "NOW PLAYING";
  const playing = s.together ? ["live", "starting", "queued"].includes(s.together.phase) : (s.player.playing && !s.player.paused);
  $("cover").classList.toggle("spin", s.together ? s.together.phase === "live" : playing);
  $("play-btn").classList.toggle("preparing", !s.together && !!s.player.preparing);
  $("play-icon").innerHTML = playing ? '<path d="M9 5v14M15 5v14"/>' : '<path d="m7 4 13 8-13 8z"/>';
  $("play-btn").setAttribute("aria-label", playing ? "일시정지" : "재생");
  $("np-note").textContent = s.busy || (s.together ? "" : s.player.error) || "";
  if (!S.volTouched) $("volume").value = Math.round((s.player.volume ?? 0.7) * 100);
  renderProgress();
  renderNext();
}
function renderProgress() {
  const s = S.snap, t = cur(); if (!s) return;
  const pos = s.together ? (s.together.played_ms || 0) : (s.player.position_ms || 0);
  const dur = t ? t.duration_ms : 0;
  $("t-pos").textContent = fmt(pos); $("t-dur").textContent = fmt(dur);
  if (!S.seeking) $("seek").value = dur ? Math.min(1000, Math.round(pos / dur * 1000)) : 0;
  $("seek").disabled = !dur;
}
function trackRow(t, i, active, onPlay, extra) {
  const li = el("li", {class: active ? "current" : ""});
  const sw = el("span", {class: "sw"}); sw.style.background = swatch(t);
  const tsrc = imgSrc(t.cover); if (tsrc) { const i = el("img", {src: tsrc, alt: ""}); i.onerror = () => i.remove(); sw.append(i); }
  li.append(sw, el("div", {class: "tl-main", onclick: onPlay}, el("span", {class: "tl-title", text: t.title || t.name}),
    el("span", {class: "tl-sub", text: [t.artist, t.fmt || t.folder].filter(Boolean).join(" · ")})),
    el("span", {class: "tl-dur", text: t.duration_ms ? fmt(t.duration_ms) : ""}));
  if (extra) li.append(extra);
  return li;
}
function renderQueue() {
  const s = S.snap, list = $("queue-list"); list.replaceChildren();
  if (!s.queue.length) list.append(el("li", {class: "muted", text: "대기열이 비어 있어요."}));
  s.queue.forEach((t, i) => list.append(trackRow(t, i, i === s.index, () => call("play_index", {i}),
    el("button", {class: "icon-btn small", "aria-label": "빼기", text: "✕", onclick: () => call("remove", {i})}))));
  renderNext();
}
function renderNext() {
  const s = S.snap, list = $("next-list"); list.replaceChildren();
  const rest = s.queue.slice(s.index + 1);
  if (!rest.length) list.append(el("li", {class: "muted small", text: "다음 곡이 없어요."}));
  rest.slice(0, 30).forEach((t, k) => list.append(trackRow(t, s.index + 1 + k, false, () => call("play_index", {i: s.index + 1 + k}))));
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
  $("tb-resend").hidden = !tg.can_resend;
  $("tb-handoff").hidden = !["live", "paused"].includes(tg.phase);
}
function renderConn() {
  const s = S.snap; if (!s) return;
  const st = s.conn.state, me = s.me || {};
  const titles = {online: "칼리에 연결됨", connecting: "칼리에 연결하는 중", offline: "칼리에 연결할 수 없어요", login: "로그인이 필요해요",
    off: "칼리 접속 주소가 없어요", update_required: "새 버전이 필요해요", gate_outdated: "칼리 쪽이 옛 버전이에요"};
  $("conn-title").textContent = titles[st] || "칼리 연결";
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
function renderUpdate() {
  const u = S.snap.update;
  $("update-bar").hidden = !(u.available && !S.updateDismissed && !u.required);
  $("update-text").textContent = u.latest ? `새 버전 ${u.latest}이 있어요. 지금은 ${S.snap.app.version}이에요.` : "새 버전이 있어요.";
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
  for (const e of c.emojis || []) { const src = imgSrc(e.img); if (!src) continue;
    tray.append(el("button", {type: "button", title: `:${e.name}:`, onclick: () => { $("chat-input").value += `<${e.animated ? "a" : ""}:${e.name}:${e.id}>`; $("chat-input").focus(); }}, el("img", {src, alt: `:${e.name}:`}))); }
}
function renderPeople() {
  const c = S.snap.chat, list = $("people-list"); list.replaceChildren();
  $("people-count").textContent = c.listeners.length ? String(c.listeners.length) : "";
  $("people-note").textContent = c.joined ? (c.listeners.length ? "칼리가 있는 통화방에서 같이 듣는 사람이에요." : "아직 아무도 없어요.")
    : (S.snap.features.includes("listeners") || !S.snap.me?.name ? "다 같이 듣기를 시작하면 보여요." : "칼리 쪽 접속구를 새로 넣으면 보여요.");
  for (const p of c.listeners) list.append(el("li", {}, avatar(p), el("span", {text: p.name})));
}
const SETTING_KEYS = ["gate_url", "pin", "device_name", "discord_client_id", "update_url", "download_url", "share_link_template"];
const CHECK_KEYS = ["upload_local", "fallback_search", "hear_while_sharing", "presence", "link_previews"];
function renderSettings() {
  const s = S.snap.settings; if (!s) return;
  for (const k of SETTING_KEYS) if (document.activeElement !== $(`s-${k}`)) $(`s-${k}`).value = s[k] || "";
  for (const k of CHECK_KEYS) $(`s-${k}`).checked = !!s[k];
  if (document.activeElement !== $("lib-folder")) $("lib-folder").value = s.music_dir || "";
  const row = $("account-row"); row.replaceChildren();
  if (s.logged_in) row.append(el("span", {class: "muted small", text: `로그인됨${S.snap.me?.name ? ` (${S.snap.me.name})` : ""} · 토큰은 ${S.snap.token_store}에 있어요.`}),
    el("button", {class: "btn ghost small", text: "이 기기 로그아웃", onclick: async () => { await call("logout"); toast("로그아웃했어요."); }}));
  else row.append(el("button", {class: "btn discord small", text: "로그인", onclick: () => show("login-modal")}));
  $("version-line").textContent = `지금 버전 ${S.snap.app.version}`;
}
function renderLib() {
  const list = $("lib-list"); list.replaceChildren(); const q = $("lib-filter").value.trim().toLowerCase();
  const rows = S.lib.filter((f) => !q || f.name.toLowerCase().includes(q) || (f.folder || "").toLowerCase().includes(q)).slice(0, 500);
  for (const f of rows) list.append(trackRow({title: f.name, folder: f.folder}, 0, false, () => call("add_files", {files: [f.path], play: true}),
    el("button", {class: "btn ghost small", text: "대기열에", onclick: () => call("add_files", {files: [f.path]}).then(() => toast("대기열에 넣었어요."))})));
}

// ---------------- 보기와 창
function setView(v) {
  S.view = v;
  for (const b of document.querySelectorAll(".nav-item")) b.classList.toggle("active", b.dataset.view === v);
  for (const sec of document.querySelectorAll(".view")) sec.hidden = sec.id !== `view-${v}`;
  if (v === "library") loadLib();
}
function setTab(t) {
  S.tab = t;
  for (const b of document.querySelectorAll(".tab")) b.classList.toggle("active", b.dataset.tab === t);
  for (const id of ["next", "chat", "people"]) $(`tab-${id}`).hidden = id !== t;
}
function show(id) { $(id).hidden = false; }
function hide(id) { $(id).hidden = true; }
async function loadLib() { const r = await call("library"); S.lib = r.files || []; $("lib-msg").textContent = r.message || `${S.lib.length}곡`; renderLib(); }
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch {}
  const ta = el("textarea"); ta.value = text; document.body.append(ta); ta.select();
  const ok = document.execCommand("copy"); ta.remove(); return ok;
}
async function refreshShareState() {
  const gid = $("share-guild").hidden ? $("share-guild-id").value.trim() : $("share-guild").value;
  const box = $("share-state"); box.className = "share-state"; box.textContent = gid ? "칼리에게 확인하는 중…" : "서버를 골라 주세요.";
  if (!gid) return;
  const r = await call("check_share", {guild_id: gid});
  box.textContent = r.ok ? `${r.channel_name ? r.channel_name + "에 있어요. " : ""}${r.busy ? "지금 누가 송출 중이라 대기열에 들어가요." : "바로 틀 수 있어요."}` : (r.message || "");
  box.className = "share-state " + (r.ok ? "ok" : r.ok === false ? "bad" : "");
  $("share-kbps").textContent = r.bitrate_k ? `이 방은 ${r.bitrate_k}kbps` : "방 설정";
}

const ACTIONS = {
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
  save_settings: async () => { const ch = {}; for (const k of SETTING_KEYS) ch[k] = $(`s-${k}`).value; for (const k of CHECK_KEYS) ch[k] = $(`s-${k}`).checked;
    const r = await call("save_settings", {changes: ch}); toast(r.ok ? "저장했어요." : r.message); },
  check_gate: async () => { $("gate-check").textContent = "확인 중…"; const r = await call("check_gate"); $("gate-check").textContent = r.message; },
  open_download: async () => { const r = await call("open_download"); if (!r.ok) toast(r.message); },
  dismiss_update: () => { S.updateDismissed = true; renderUpdate(); },
  pick_files: async () => { const r = await call("pick", {what: "files"}); if (r.unsupported) return toast("이 창에서는 파일 고르기를 못 해요. 내 음악 폴더를 써 주세요.");
    if (r.paths?.length) { const n = await call("add_files", {files: r.paths}); toast(`${n.value || 0}곡을 넣었어요.`); } },
  pick_folder: async () => { const r = await call("pick", {what: "folder"}); if (r.paths?.[0]) { $("lib-folder").value = r.paths[0]; ACTIONS.save_folder(); } },
  save_folder: async () => { await call("save_settings", {changes: {music_dir: $("lib-folder").value}}); loadLib(); },
  emoji: () => { $("emoji-tray").hidden = !$("emoji-tray").hidden; },
  close_hide: () => { hide("close-modal"); call("close_app", {mode: "hide"}); },
  close_handoff: () => call("close_app", {mode: "handoff"}),
  wipe: () => show("wipe-modal"),
  wipe_yes: async () => { const r = await call("wipe"); hide("wipe-modal"); toast(r.ok ? "모두 지웠어요. 앱을 닫아요." : "지우지 못했어요."); },
};
document.addEventListener("click", (e) => {
  const a = e.target.closest("[data-act]"); if (a) { e.preventDefault(); ACTIONS[a.dataset.act]?.(); return; }
  const v = e.target.closest("[data-view]"); if (v) { document.querySelectorAll(".modal").forEach((m) => (m.hidden = true)); setView(v.dataset.view); return; }
  const t = e.target.closest("[data-tab]"); if (t) setTab(t.dataset.tab);
});
$("seek").addEventListener("input", () => { S.seeking = true; const t = cur(); if (t) $("t-pos").textContent = fmt($("seek").value / 1000 * t.duration_ms); });
$("seek").addEventListener("change", () => { const t = cur(); S.seeking = false; if (t) call("seek", {pos_ms: Math.round($("seek").value / 1000 * t.duration_ms)}); });
$("volume").addEventListener("input", () => { S.volTouched = true; call("set_volume", {v: $("volume").value / 100}); });
$("add-form").addEventListener("submit", async (e) => { e.preventDefault(); const q = $("add-input").value.trim(); if (!q) return;
  const r = await call("add_web", {query: q}); if (r.ok) { $("add-input").value = ""; toast(`넣었어요: ${r.track.title}`); } else toast(r.message); });
$("chat-form").addEventListener("submit", async (e) => { e.preventDefault(); const text = $("chat-input").value; if (!text.trim()) return;
  const r = await call("send_chat", {text}); if (r.ok) $("chat-input").value = ""; else if (r.message) toast(r.message); });
$("pair-form").addEventListener("submit", async (e) => { e.preventDefault(); const r = await call("pair", {code: $("pair-code").value});
  $("login-err").textContent = r.ok ? "" : r.message; if (r.ok) { hide("login-modal"); toast("연결됐어요."); } });
$("share-guild").addEventListener("change", refreshShareState);
$("share-guild-id").addEventListener("change", refreshShareState);
$("lib-filter").addEventListener("input", renderLib);
document.addEventListener("keydown", (e) => { if (e.key === " " && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)) { e.preventDefault(); call("toggle"); }
  if (e.key === "Escape") ACTIONS.close_modal(); });
connect();
