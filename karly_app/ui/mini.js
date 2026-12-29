"use strict";
// 작업표시줄의 작은 플레이어. 창이 보이는 동안만 앱과 이어져 있고, 숨으면 끊어서 아무 일도 안 함(wake, rest는 tray.py가 부름)
const KEY = new URLSearchParams(location.search).get("k") || "", $ = (id) => document.getElementById(id), M = {snap: null, ws: null, up: false, drag: false};
async function call(method, args = {}) {
  try { return await (await fetch(`/api/${method}`, {method: "POST", headers: {"Content-Type": "application/json", "X-Karly-Key": KEY}, body: JSON.stringify({args})})).json(); } catch { return {ok: false}; }
}
function wake() { M.up = true; M.sent = ""; if (!M.ws) connect(); $("list").scrollTop = 0; }
function rest() { M.up = false; M.ws?.close(); M.ws = null; }
function connect() {
  const ws = M.ws = new WebSocket(`ws://${location.host}/events?k=${encodeURIComponent(KEY)}`);
  ws.onmessage = (ev) => handle(JSON.parse(ev.data));
  ws.onclose = () => { if (M.ws === ws) { M.ws = null; if (M.up) setTimeout(() => { if (M.up && !M.ws) connect(); }, 1000); } };
}
function handle({kind, data}) {
  const s = M.snap;
  if (kind === "snapshot") { M.snap = data; return draw(); }
  if (!s) return;
  if (kind === "tick") { Object.assign(s, {player: data.player, together: data.together}); drawPos(); drawPlay(); }
  else if (kind === "queue") { Object.assign(s, data); draw(); }
  else if (kind === "player") { s.player = data; draw(); }
  else if (kind === "party" || kind === "video" || kind === "settings" || kind === "access" || kind === "library") { s[kind] = data; draw(); }
  else if (kind === "together") { s.together = data?.guild_id ? data : null; draw(); }
}
const fmt = (ms) => { const n = Math.max(0, Math.floor((ms || 0) / 1000)); return `${Math.floor(n / 60)}:${String(n % 60).padStart(2, "0")}`; };
const guest = () => M.snap?.party?.role === "guest", shut = () => !!M.snap?.access && !M.snap.access.open;
const cur = () => { const s = M.snap; return shut() ? null : s?.video?.on ? s.video.song : guest() ? s.party.song : s && s.index >= 0 ? s.queue[s.index] : null; };
const next = () => { const s = M.snap; return Array.isArray(s.next) ? s.next.filter((i) => s.queue[i]) : s.queue.map((_, i) => i).slice(s.index + 1); };
function put(id, text) { const e = $(id); if (e.textContent !== text) { e.textContent = text; if (id === "title" || id === "artist") e.title = text; } }
function swatch(t) { let h = 7; for (const c of (t.title || "") + (t.artist || "")) h = (h * 31 + c.codePointAt(0)) % 360; return `linear-gradient(140deg,hsl(${h} 45% 40%),hsl(${(h + 40) % 360} 50% 10%))`; }
function picture(img, box, t) {
  const src = t?.cover ? `/img/${encodeURIComponent(t.cover)}?k=${encodeURIComponent(KEY)}` : ""; box.style.background = t ? swatch(t) : "";
  if (!src) { img.hidden = true; img.removeAttribute("src"); return; }
  if (img.getAttribute("src") !== src) { img.onerror = () => { img.hidden = true; }; img.src = src; } img.hidden = false;
}
function colors() {
  const s = M.snap.settings || {}, m = /^(#[0-9a-f]{6}) (#[0-9a-f]{6})$/.exec(s.bar_look || ""), st = document.documentElement.style;
  const l = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) / 255).map((x) => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4).reduce((n, x, i) => n + x * [.2126, .7152, .0722][i], 0);
  const near = (a, b) => { const x = l(a), y = l(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const bg = m ? m[1] : "#121217", fg = m ? m[2] : "#eceaf2", ac = /^#[0-9a-f]{6}$/i.test(s.accent || "") ? s.accent : "#a78bfa";
  const fill = near(ac, bg) >= 1.7 ? ac : fg;
  st.setProperty("--bg", bg); st.setProperty("--fg", fg); st.setProperty("--accent", fill); st.setProperty("--on", near(fill, bg) >= 3 ? fill : fg);
  st.setProperty("--ink", near(fill, "#ffffff") >= 4.5 ? "#ffffff" : "#101014"); st.colorScheme = l(bg) > .3 ? "light" : "dark";
}
// 창의 높이는 내용만큼: 대기열은 두 곡 반(반쯤 보이는 곡이 더 있다는 표시), 비었으면 그만큼 낮게
function fit() {
  const list = $("list"), high = () => Math.ceil(document.body.getBoundingClientRect().height); list.style.height = "";
  const over = high() - Math.max(200, (screen.availHeight || 900) - 24); if (over > 0 && !list.hidden) list.style.height = `${Math.max(40, list.clientHeight - over)}px`;      // 낮은 화면에서는 대기열을 줄임
  const h = high(), w = M.snap.settings?.mini_size === "big" ? 340 : 290, sent = `${w} ${h}`; if (sent !== M.sent) { M.sent = sent; call("mini", {what: "size", w, h}); }
}
function drawPlay() {
  const s = M.snap, on = s.together ? ["live", "starting", "queued"].includes(s.together.phase) : s.player.playing && !s.player.paused, d = on ? "M9 5v14M15 5v14" : "m7 4 13 8-13 8z";
  const p = $("icon").firstElementChild; if (p.getAttribute("d") !== d) p.setAttribute("d", d);
  $("play").setAttribute("aria-label", on ? "일시정지" : "재생"); $("play").title = on ? "일시정지" : "재생"; $("play").disabled = shut() || (!cur() && !s.queue.length);
}
function drawPos() {
  const s = M.snap, t = cur(), dur = t?.duration_ms || 0, bar = $("seek"); bar.disabled = !dur || (s.video?.on ? !s.video.can : guest()); put("dur", fmt(dur)); if (M.drag) return;
  const pos = (s.together ? s.together.played_ms : s.player.position_ms) || 0, v = dur ? Math.min(1000, Math.round(pos / dur * 1000)) : 0;
  put("pos", fmt(pos)); bar.value = v; bar.style.setProperty("--p", `${v / 10}%`);
}
const REPEAT = {off: ["반복 꺼짐", "one"], one: ["한 곡 반복 중", "all"], all: ["전체 반복 중", "off"]};
// 하트: 큰 창과 같은 즐겨찾기. 담긴 것을 보고 나서 참
const same = (a, b) => { if (a.path || b.path) return a.path === b.path; const id = (u) => (/(?:youtube\.com\/(?:watch\?(?:[^#\s]*&)?v=|shorts\/|live\/|embed\/)|youtu\.be\/)([\w-]{11})(?![\w-])/.exec(u || "") || [])[1], x = id(a.url), y = id(b.url); return x && y ? x === y : a.url === b.url; };
const songOf = (t) => ({title: t.title, artist: t.artist || "", duration_ms: t.duration_ms || 0, ...(t.kind === "web" ? {url: t.page_url} : {path: t.src})}), favIn = (song) => ["karly", "pc"].filter((w) => (M.snap.library?.[w]?.favorites || []).some((x) => same(x, song)));
function drawHeart() {
  const t = cur(), b = $("heart"); b.hidden = !t || t.kind === "stream" || !(t.page_url || t.src); if (b.hidden) return;
  const on = favIn(songOf(t)).length > 0; b.setAttribute("aria-pressed", String(on)); b.title = on ? "즐겨찾기에서 빼기" : "즐겨찾기에 담기"; b.setAttribute("aria-label", b.title);
}
async function love() {
  const t = cur(); if (!t || M.love) return; M.love = true; const song = songOf(t), on = favIn(song);
  try { if (!on.length) await call("lib_act", {op: "fav_add", song}); else for (const where of on) if (!(await call("lib_act", {op: "fav_remove", where, song})).ok) break; } finally { M.love = false; }
}
function draw() {
  const s = M.snap, t = cur(), g = guest() || shut(); colors(); document.body.classList.toggle("big", s.settings?.mini_size === "big"); drawPlay(); drawPos();
  drawHeart(); put("title", t ? t.title : "곡을 골라 주세요"); put("artist", t ? t.artist || "" : ""); picture($("img"), $("sw"), t);
  const mode = (id, on, label) => { const b = $(id); b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); b.setAttribute("aria-label", label); b.title = label; };
  mode("shuffle", !!s.shuffle, s.shuffle ? "섞어서 재생 켜짐" : "섞어서 재생 꺼짐"); mode("repeat", (s.repeat || "off") !== "off", (REPEAT[s.repeat] || REPEAT.off)[0]); $("one").hidden = s.repeat !== "one";
  for (const id of ["shuffle", "prev", "next", "repeat"]) $(id).disabled = g;      // 같이 듣기에서는 만든 사람만 곡을 바꿈
  const up = g ? [] : next(), key = JSON.stringify([g, shut(), !!t, up, up.map((i) => { const x = s.queue[i]; return [x.id, x.title, x.artist, x.cover, x.duration_ms]; })]); if (M.key === key) return fit(); M.key = key;
  const n = new Set(up.filter((i) => i !== s.index)).size; put("count", n ? `${n}곡` : "");      // 전체 반복이면 지금 곡도 목록 끝에 있음
   $("list").hidden = $("head").hidden = !up.length; $("empty").hidden = !!up.length;
  put("empty", shut() ? "{앱}를 열어서 디스코드로 로그인해 주세요." : g ? "같이 듣는 중이에요. 곡은 만든 사람이 골라요." : t ? "다음에 나올 곡이 없어요." : "대기열이 비어 있어요.");
  $("list").replaceChildren(...up.map((i) => {
    const x = s.queue[i], li = document.createElement("li"), b = document.createElement("button"), sw = document.createElement("span"), img = new Image(), text = document.createElement("span"), name = document.createElement("b"), who = document.createElement("small"), len = document.createElement("i");
    sw.className = "sw"; img.alt = ""; img.loading = "lazy"; sw.append(img); picture(img, sw, x); text.className = "text"; name.textContent = x.title; name.title = x.title; who.textContent = x.artist || ""; text.append(name, who); len.textContent = x.duration_ms ? fmt(x.duration_ms) : "";
    b.append(sw, text, len); b.addEventListener("click", () => call("play_index", {i})); li.append(b); return li;
  }));
  fit();
}
for (const id of ["prev", "next"]) $(id).addEventListener("click", () => call(id));
$("heart").addEventListener("click", love);
$("play").addEventListener("click", () => call("toggle"));
$("shuffle").addEventListener("click", () => call("set_mode", {shuffle: !M.snap?.shuffle}));
$("repeat").addEventListener("click", () => call("set_mode", {repeat: (REPEAT[M.snap?.repeat] || REPEAT.off)[1]}));
$("open").addEventListener("click", () => call("mini", {what: "open"}));
const free = () => { M.drag = false; clearTimeout(M.dragT); };
$("seek").addEventListener("input", () => { M.drag = true; clearTimeout(M.dragT); M.dragT = setTimeout(free, 4000); const v = $("seek").value; $("seek").style.setProperty("--p", `${v / 10}%`); put("pos", fmt(v / 1000 * (cur()?.duration_ms || 0))); });
$("seek").addEventListener("change", () => { const t = cur(); free(); if (t) call("seek", {pos_ms: Math.round($("seek").value / 1000 * t.duration_ms)}); });
for (const ev of ["pointerup", "pointercancel"]) document.addEventListener(ev, () => { if (M.drag) setTimeout(free, 150); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") call("mini", {what: "hide"}); });
document.addEventListener("contextmenu", (e) => e.preventDefault());
wake();
