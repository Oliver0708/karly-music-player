"use strict";
// 유튜브 영상 보기. app.js 다음에 실려서 그쪽의 S, $, el, call을 같이 씀. 영상 칸은 다른 주소의 쪽(watch.html)이고, 여기서는 시간표만 말해 줌.
// 전체 화면(VD.big): 왼쪽에 영상, 오른쪽에 지금의 채팅 칸(.aside), 아래에 조작 줄(#vd-ctl). 창을 모니터에 채우는 것은 full.py
// 플레이어(#vd-box)는 한 번 만들면 자리만 옮김: 지금 보는 영상에서는 빈칸(#vd-slot) 위에, 다른 화면에서는 구석에 작게. 위에는 아무것도 안 겹치게 함(유튜브 규칙)
const FACES = ["😂", "❤️", "👍", "😮", "😢", "👏", "😍", "🔥"], FACE_SAY = ["웃겨요", "좋아해요", "최고예요", "놀라워요", "슬퍼요", "박수", "반했어요", "뜨거워요"], VD = {frame: null, live: false, at: 0, ask: 0, tap: null, lane: [], found: null, q: "", listKey: "", hid: false, dock: "", big: false, real: false, chat: false, asked: null, open: "", fit: null, saidOff: ""};
const watching = () => (S.snap?.video?.on ? S.snap.video : null);
const vdPlace = () => `http://localhost:${location.port || String(location.host).split(":")[1] || ""}`;
const vdFoot = "https://www.youtube.com/t/terms", vdPrivacy = "https://policies.google.com/privacy?hl=ko";

function vdPos(v = watching()) { return v ? v.pos_ms + (v.playing && !v.me_paused ? Date.now() - VD.at : 0) : 0; }
function vdTell(m) { VD.frame?.contentWindow?.postMessage(m, vdPlace()); }
function vdLine() {
  const v = watching(); if (!v || !v.id || !VD.live) return;
  vdTell({c: "line", load: v.load, id: v.id, ms: v.song?.duration_ms || 0, pos_ms: Math.round(vdPos(v)), playing: !!v.playing, begun: !!v.begun, follow: !!v.follow, jump: v.jump, vol: Math.round((S.snap.player?.volume ?? 0.7) * 100),
    shown: !!v.shown && !VD.hid, mine: !!v.me_paused, over: !!v.over, prime: !!v.prime, live: !!v.live});
}
const vdSaid = (what, m = {}) => { const v = watching(); if (v) call("video_said", {load: v.load, what, ms: m.ms || 0, jump: m.jump ?? -1, dur: m.dur || 0, code: m.code || 0}); };
window.addEventListener("message", (e) => {
  if (!VD.frame || e.origin !== vdPlace() || e.source !== VD.frame.contentWindow || !e.data) return; const m = e.data, v = watching(); if (!v) return;
  if (m.t === "here") { VD.live = true; vdLine(); }
  else if (m.t === "api") clearTimeout(VD.apiT);
  else if (m.t === "noapi") vdSaid("error", {code: -1});
  else if (m.t === "fit" && m.load === v.load && v.together) { VD.fit = m; vdSame(); }
  else if (m.t === "said" && m.load === v.load) {
    // 1초에도 몇 번씩 오는 '잘 나오는 중'은 달라진 것이 있을 때만 앱에 알림
    if (m.what === "at" && v.spot === "ready" && v.begun && (v.follow || v.playing && Math.abs(vdPos(v) - m.ms) < 400) || m.what === "moving" && v.spot === "ready" || m.what === "catching" && v.spot === "catching") return;
    vdSaid(m.what, m);
  }
});

// ---- 플레이어 만들고 치우기, 놓을 자리
// 플레이어가 하는 일은 다 되지만 앱 창 자체를 다른 페이지로 넘기는 것(allow-top-navigation)만 빠짐
const VD_BOX = "allow-scripts allow-same-origin allow-presentation allow-popups allow-popups-to-escape-sandbox allow-forms allow-pointer-lock allow-orientation-lock";
function vdFrame() {
  const v = watching(), need = !!(v && v.ok && v.id);
  if (!need) { if (VD.frame) { clearTimeout(VD.apiT); VD.frame.remove(); VD.frame = null; VD.live = false; } return; }
  if (VD.frame) return;
  VD.live = false; VD.frame = el("iframe", {id: "vd-frame", "aria-label": "유튜브 플레이어", src: `${vdPlace()}/watch`, allow: "autoplay; encrypted-media; picture-in-picture; fullscreen", allowfullscreen: "", sandbox: VD_BOX});
  $("vd-box").append(VD.frame); clearTimeout(VD.apiT); VD.apiT = setTimeout(() => { if (VD.frame && watching()) vdSaid("error", {code: -1}); }, 20000);
}
function vdAgain() { const v = watching(); if (!v) return; if (VD.frame) { VD.frame.remove(); VD.frame = null; } if (v.together && !v.hosting) return vdFrame(); call("video_open", {video: {id: v.id, title: v.song.title, artist: v.song.artist, ms: v.song.duration_ms}}); }
const vdHit = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
const VD_OVER = ".modal .dialog,#more-panel,#out-panel,#bell-panel,#ew,.live-box.float,.side-peek .side,.aside-peek .aside,.side-out .side,.aside-out .aside,.tip,.view-menu", VD_CHAT = 340, VD_LOW = 76;
function vdPut() {
  const v = watching(), box = $("vd-box"); if (!v || !VD.frame) { box.hidden = true; document.body.classList.remove("vd-dock"); MO.cine(null); return vdHide(false); }
  const W = window.innerWidth, H = window.innerHeight, over = [...document.querySelectorAll(VD_OVER)].filter((n) => n.offsetWidth && n.offsetHeight && !n.closest("[hidden]")).map((n) => n.getBoundingClientRect()), free = (r) => !over.some((o) => vdHit(r, o));
  const rect = (left, top, w, h) => ({left, top, right: left + w, bottom: top + h, width: w, height: h}), modal = document.querySelector(".modal:not([hidden])"), slot = $("vd-slot").getBoundingClientRect();
  let r = S.view === "now" && !modal && slot.width > 199 ? rect(slot.left, slot.top, slot.width, slot.height) : null, dock = false; const full = VD.big && !modal, room = [0, 0, W - (VD.chat ? VD_CHAT : 0), H - VD_LOW];
  if (full) { const w = Math.max(200, Math.min(room[2], room[3] * 16 / 9)), h = Math.max(200, w * 9 / 16); r = rect(Math.round((room[2] - w) / 2), Math.max(0, Math.round((room[3] - h) / 2)), Math.round(w), Math.round(h)); }
  else if (!r || !free(r)) {
    dock = true; const m = $("main").getBoundingClientRect(), low = (modal ? H : m.bottom) - 12, top = (modal ? 0 : m.top) + 12, l = modal ? 12 : m.left + 12, rt = modal ? W - 12 : m.right - 12; r = null;
    for (const [w, h] of [[356, 200], [300, 200], [200, 200]]) { if (rt - l < w || low - top < h) continue; r = [rect(l, low - h, w, h), rect(rt - w, low - h, w, h), rect(rt - w, top, w, h), rect(l, top, w, h)].find(free); if (r) break; }
  }
  document.body.classList.toggle("vd-dock", dock && !!r);
  if (!r) { box.hidden = true; MO.cine(null); return vdHide(true); }                          // 놓을 자리가 없음: 가린 채로 틀지 않고 잠깐 멈춤
  const key = [r.left, r.top, r.width, r.height].map(Math.round).join(); box.hidden = false; box.classList.toggle("dock", dock); box.classList.toggle("full", full); box.classList.toggle("over", !!modal);
  if (VD.dock !== key) { VD.dock = key; Object.assign(box.style, {left: `${Math.round(r.left)}px`, top: `${Math.round(r.top)}px`, width: `${Math.round(r.width)}px`, height: `${Math.round(r.height)}px`}); }
  const px = {left: Math.round(r.left), top: Math.round(r.top), width: Math.round(r.width), height: Math.round(r.height)}, side = full ? null : document.querySelector(".side")?.getBoundingClientRect(), chat = full ? null : document.querySelector(".aside")?.getBoundingClientRect(), left = (b) => b?.width && b.left < r.left;
  MO.cine(dock || modal || S.peek || v.spot === "blocked" ? null : px, !!v.playing && !v.me_paused && !!v.ok, full ? room : [Math.max(0, ...[side, chat].filter(left).map((b) => b.right)), 0, Math.min(W, ...[side, chat].filter((b) => b?.width && !left(b)).map((b) => b.left)), H], full); vdHide(false);
}
function vdHide(on) { if (VD.hid === on) return; VD.hid = on; vdLine(); }
// 빈칸의 크기: 폭에 맞춘 16:9. 아래에 제목과 반응, 목록이 보일 자리를 남기되 200px보다 작아지지는 않게
function vdFit() {
  if (!watching() || S.view !== "now") return; const p = $("view-watch"), w = p.clientWidth, h = $("main").clientHeight; if (!w || !h || VD.big) return;
  const under = VD.open ? 330 : h < 520 ? 140 : 236, hh = Math.max(200, Math.min(w * 9 / 16, h - under - 48)), ww = Math.min(w, Math.max(200, hh * 16 / 9));
  $("vd-slot").style.height = `${Math.round(hh)}px`; $("vd-slot").style.width = `${Math.round(ww)}px`; p.style.setProperty("--vw", `${Math.round(ww)}px`);
}
// 전체 화면. 창이 모니터에 못 채워지면(real이 아니면) 앱 창 안만 채움. 나가면 모두 제자리로
async function vdBig(on) {
  on = on && !!watching() && !!watching().ok; if (on === VD.big) return; VD.big = on; const turn = VD.turn = (VD.turn || 0) + 1;
  if (on && S.view !== "now") setView("now"); if (on) { S.peek = null; openMore(false); VD.open = ""; VD.held = roomNow(); }
  VD.chat = on && !!watching().together && window.innerWidth > 999 && S.snap.settings?.video_chat !== false; document.body.classList.toggle("vd-big", on); $("vd-ctl").hidden = !on; if (VD.chat && roomOf("party")) { setTab("chat"); setRoom("party"); } vdSides(); vdFull(); applyPanels(true); vdFit(); vdPut(); (on ? $("vc-out") : $("vd-big")).focus({preventScroll: true});
  const r = await call("video_full", {on}); if (VD.turn !== turn) return; VD.real = on && !!r.real; VD.fullAt = Date.now(); if (on) { VD.chat ||= !!watching()?.together && window.innerWidth > 999 && S.snap.settings?.video_chat !== false && VD.real; vdSides(); applyPanels(true); vdFull(); vdPut(); }
}
function vdSides() { document.body.classList.toggle("vd-chat", VD.big && VD.chat); for (const id of ["side", "main-wrap", "player"]) $(id).inert = VD.big; $("aside").inert = VD.big && !VD.chat; }
function vdFull() {                                                                  // 아래의 조작 줄
  const v = watching(); if (!v || !VD.big) return; const t = v.song, going = v.playing && !v.me_paused || !v.begun && !v.over && v.spot !== "blocked", say = going ? "멈춤" : "재생";
  if (VD.icon !== say) { VD.icon = say; $("vc-play").setAttribute("aria-label", say); $("vc-icon").innerHTML = going ? '<path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/>' : '<path d="m7 4 13 8-13 8z"/>'; }
  $("vc-title").textContent = v.note && v.spot === "blocked" ? v.note : t?.title || ""; $("vc-seek").disabled = !v.can || v.live || !t?.duration_ms; $("vc-seek").hidden = !!v.live; $("vc-dur").textContent = v.live ? "생방송" : fmt(t?.duration_ms || 0); $("vc-at").hidden = !!v.live;
  $("vc-faces").hidden = !v.together || S.snap.settings?.reacts === false; $("vc-chat").hidden = !v.together; const n = roomList().reduce((a, r) => a + (S.unread[r.id] || 0), 0); $("vc-chat").textContent = VD.chat ? "채팅 숨기기" : n ? `채팅 ${n > 99 ? "99+" : n}` : "채팅 보기"; vdTime();
}
function vdTime() { const v = watching(); if (!v || !VD.big) return; const dur = v.song?.duration_ms || 0, at = Math.max(0, Math.min(dur || 1e12, vdPos(v))); $("vc-at").textContent = fmt(at); if (!VD.drags) { $("vc-seek").value = dur ? Math.round(at / dur * 1000) : 0; dye($("vc-seek")); } }
$("vc-seek").addEventListener("input", () => { VD.drags = true; dye($("vc-seek")); const d = watching()?.song?.duration_ms || 0; $("vc-at").textContent = fmt($("vc-seek").value / 1000 * d); });
$("vc-seek").addEventListener("change", () => { VD.drags = false; const d = watching()?.song?.duration_ms || 0; if (d) call("seek", {pos_ms: Math.round($("vc-seek").value / 1000 * d)}); });

// ---- 모두 같은 장면인지, 얼마나 잘 맞는지(숫자는 이 PC에만)
function vdSame() {
  const v = watching(), box = $("vd-same"), off = !v || !v.together || v.live || !v.ok || v.over || v.spot === "blocked" || v.me_paused; box.hidden = off; $("vc-same").hidden = off || window.innerWidth < 900; if (off) return VD.open === "fit" && vdOpen("");
  const others = (S.snap.party?.members || []).filter((m) => m.state === "in" && String(m.user_id) !== String(S.snap.me?.user_id)), late = v.begun ? others.filter((m) => m.report === "catching") : others.filter((m) => ["opening", "catching", ""].includes(m.report || "")), who = (l) => `${l[0].name || "누군가"}님${l.length > 1 ? ` 외 ${l.length - 1}명` : ""}`;
  const wait = !v.begun ? (late.length ? `${who(late)}을 기다리는 중` : v.hosting ? "곧 시작해요" : `${hostName()}님을 기다리는 중`) : v.spot === "catching" ? "따라오는 중" : late.length ? `${who(late)}이 따라오는 중` : "";
  for (const [b, s] of [[box, $("vd-same-t")], [$("vc-same"), $("vc-same-t")]]) { b.classList.toggle("wait", !!wait); const text = wait || (others.length || !v.hosting ? "모두 같은 장면" : "아직 혼자예요"); if (s.textContent !== text) s.textContent = text; } $("vd-same-n").textContent = !wait && VD.fit && VD.fit.load === v.load ? vdSec(VD.fit.now) : ""; if (VD.open === "fit") vdFits();
}
const vdSec = (n) => `${Number(n || 0).toFixed(2)}초`;
function vdFits() {
  const f = VD.fit; for (const [id, k] of [["vf-now", "now"], ["vf-mid", "mid"], ["vf-max", "max"]]) $(id).textContent = f ? vdSec(f[k]) : "재는 중"; const m = Math.round((f?.sec || 0) / 60), more = [f?.ads ? `광고 ${f.ads}번` : "", f?.cuts ? `끊김 ${f.cuts}번` : ""].filter(Boolean).join("과 ");
  $("vf-text").textContent = `같이 보기 시계와 내 화면의 차이예요. ${f ? `${m ? `${m}분` : "1분 안쪽으로"} 봤${more ? `고, ${more} 뒤에 다시 맞췄어요` : "어요"}. ` : ""}숫자는 이 PC에만 있고, 복사할 때만 나가요.`;
}
function vdOpen(what) { VD.open = what; for (const [id, k, b] of [["vd-alt", "alt", "vd-swap"], ["vd-fit", "fit", "vd-same"]]) { $(id).hidden = what !== k; $(b).setAttribute("aria-expanded", String(what === k)); } $("view-watch").classList.toggle("vd-pick", !!what); $("vd-next").hidden = !!what; vdFit(); vdPut(); }
// ---- 다른 영상
const VD_KIND = {음원: "커버 그림만 나와요"};
function vdThumb(s) { const t = {title: s.title, artist: s.artist, kind: "web", url: `https://www.youtube.com/watch?v=${s.id}`, page_url: `https://www.youtube.com/watch?v=${s.id}`}, sw = el("span", {class: "sw"}); sw.style.background = swatch(t); wantCover(sw, t); return sw; }
async function vdAlts() {
  if (VD.open === "alt") return vdOpen(""); vdOpen("alt"); const note = $("vd-alt-note"), list = $("vd-alt-list"), load = watching()?.load; note.textContent = "같은 노래의 영상을 찾는 중이에요."; list.replaceChildren();
  const r = await call("video_alts"); if (VD.open !== "alt" || watching()?.load !== load) return; if (!r.ok) { note.textContent = r.message; return; } note.textContent = r.rows.length > 1 ? "한번 고르면 이 노래는 다음에도 그 영상으로 나와요." : "같은 노래의 다른 영상을 못 찾았어요.";
  list.replaceChildren(...r.rows.map((s) => el("li", {class: s.on ? "on" : ""}, vdThumb(s), el("div", {class: "tx"}, el("b", {text: s.title, title: s.title}), el("small", {text: [VD_KIND[s.kind] || s.kind, s.artist].filter(Boolean).join(" · ")})), el("span", {class: "len", text: s.ms ? fmt(s.ms) : ""}),
    s.on ? el("span", {class: "go", text: "보는 중"}) : el("button", {type: "button", class: "go", text: "보기", "aria-label": `${s.title} 보기`, onclick: async (e) => { e.currentTarget.disabled = true; const a = await call("video_pick", {id: s.id}); if (a.ok) vdOpen(""); else { e.target.disabled = false; toast(a.message); } }}))));
}
// 한 줄 안내: 듣던 자리에서 이어짐(8초), 뮤비일 수 있는 것, 막혀서 바꿈
function vdSay() {
  const v = watching(), y = v?.say, key = y ? `${v.load}|${y.k}` : "", box = $("vd-say"); if (!y || !v.ok || VD.saidOff === key || v.spot === "blocked" || !$("vd-note").hidden) { box.hidden = true; return; }
  const [text, act] = y.k === "from" ? [`듣던 자리 ${fmt(y.ms)}부터 이어서 나와요.`, "처음부터"] : y.k === "maybe" ? ["커버 그림만 나오는 영상이에요. 뮤비일 수 있는 걸 찾았어요.", "보러 가기"] : [`앱에서 못 보게 막은 영상이라, 같은 노래의 ${y.kind === "음원" ? "커버 그림 영상" : y.kind === "영상" ? "다른 영상" : y.kind}으로 바꿨어요.`.replace("비디오으로", "비디오로").replace("이브으로", "이브로"), "유튜브에서 원래 영상 열기"];
  box.hidden = false; $("vd-say-t").textContent = text; $("vd-say-b").textContent = act; if (y.k === "from" && VD.sayKey !== key) { VD.sayKey = key; setTimeout(() => { VD.saidOff = key; vdSay(); }, 8000); }
}

// ---- 그리기
function renderVideo() {
  const v = watching(), was = VD.on; VD.on = !!v; vdFrame(); document.body.classList.toggle("watching", !!v);
  const now = document.querySelector(".nav-item[data-view=now]"); if (now) { now.title = v ? "지금 보는 영상" : "지금 듣는 곡"; const t = now.querySelector("span"); if (t) t.textContent = now.title; }
  if (v && !was && !locked()) { if (!["now", "find", "pick", "queue"].includes(S.view) || VD.jump) setView("now"); VD.jump = false; }
  vdView(); if (!v) { if (VD.big) vdBig(false); if (VD.open) vdOpen(""); VD.fit = VD.asked = null; clearInterval(VD.timer); VD.timer = 0; VD.found = null; VD.listKey = ""; VD.lane = []; $("vd-lane").replaceChildren(); return vdPut(); }
  VD.timer ||= setInterval(vdTick, 200);
  const ask = !v.ok, bad = v.spot === "blocked";
  $("vd-ask").hidden = !ask; $("vd-none").hidden = ask || !!VD.frame; $("vd-none").textContent = v.id ? "" : "영상을 기다리는 중이에요.";
  $("vd-title").textContent = v.song?.title || "다음 영상을 골라 주세요"; $("vd-title").title = v.song?.title || "";
  const who = v.together && v.who?.name ? `${v.who.name}님이 넣음` : "";
  $("vd-sub").textContent = [v.song?.artist, v.live ? "생방송" : VD_KIND[v.kind] || (v.kind === "영상" ? "" : v.kind), who].filter(Boolean).join(" · ");
  const note = v.spot === "sound" ? "소리를 켜려면 한 번 눌러 주세요." : v.me_paused ? "나만 멈췄어요. 재생을 누르면 지금 자리로 들어가요." : v.note || (v.live && v.together ? "생방송은 사람마다 몇 초 다를 수 있어요." : v.prime && v.ok ? "모두 준비되면 한꺼번에 시작해요. 오래 걸리면 먼저 시작하고, 늦은 사람은 따라와요." : v.over && !v.items.length ? "다음 영상을 넣어 주세요." : "");
  $("vd-note").textContent = note; $("vd-note").hidden = !note; $("vd-note").className = "vd-note" + (bad ? " bad" : "");
  $("vd-sound").hidden = v.spot !== "sound"; $("vd-open").hidden = !bad || !v.id; $("vd-retry").hidden = !bad;
  $("vd-close").hidden = v.together && !v.hosting; $("vd-call").hidden = v.together && !v.hosting; $("vd-call").textContent = v.together ? "사람 더 부르기" : "친구와 같이 보기";
  $("vd-swap").hidden = !v.alts || !v.ok; if (VD.open === "alt" && !v.alts) vdOpen(""); if (!v.together) VD.fit = null; vdSay(); vdSame(); vdFull(); $("vd-close").textContent = window.innerWidth < 700 ? "음악으로" : "음악으로 돌아가기"; if (VD.big && !v.together && VD.chat) vdChat(false);
  $("vd-react").hidden = !v.together; $("vd-faces").hidden = false; $("vd-lane").hidden = S.snap.settings?.reacts === false; $("vd-mute").textContent = S.snap.settings?.reacts === false ? "반응 보기" : "반응 끄기";
  $("vd-free-row").hidden = !v.hosting; $("vd-free").checked = !v.free;
  renderVideoList(v); vdCount(); vdFit(); vdPut(); vdLine();
}
function vdView() { const v = watching(), on = !!v && S.view === "now"; $("view-watch").hidden = !on; if (S.view === "now") $("view-now").hidden = on; $("main").classList.toggle("vd-on", on); if (on) $("glow").hidden = true; }
function vdTick() { if (!watching()) return; vdPut(); vdTime(); if (watching().in_ms !== null) vdCount(); }
function vdCount() {
  const v = watching(), row = $("vd-count"); if (!v) return; const wait = v.in_ms === null ? null : Math.max(0, v.in_ms - (Date.now() - VD.at)), next = v.items.find((i) => !i.bad); row.hidden = !v.homing && (!next || wait === null && !v.over); $("vd-go").textContent = v.homing ? "지금 가기" : "지금 보기";
  if (row.hidden) return; const t = v.homing ? `${Math.ceil(wait / 1000)}초 뒤 음악으로 돌아가요` : wait === null ? `다음 영상: ${next.title}` : `${Math.ceil(wait / 1000)}초 뒤 다음 영상: ${next.title}`; if ($("vd-count-text").textContent !== t) $("vd-count-text").textContent = t;
  $("vd-hold").hidden = wait === null || !v.can; $("vd-go").hidden = !v.can && !v.skip;
}
const vdSum = (ms) => { const m = Math.round(ms / 60000); return m < 1 ? "" : m < 60 ? ` · ${m}분` : ` · ${Math.floor(m / 60)}시간${m % 60 ? ` ${m % 60}분` : ""}`; };
function renderVideoList(v) {
  $("vd-num").textContent = v.items.length ? `${v.items.length}개${vdSum(v.items.reduce((n, i) => n + i.ms, 0))}` : ""; const host = !v.together || v.hosting;
  const key = JSON.stringify([v.items, host, S.imgGen]); if (key === VD.listKey || VD.drag) return; VD.listKey = key; const list = $("vd-list"), held = document.activeElement?.dataset?.vn;
  list.replaceChildren(...(v.items.length ? v.items.map((i, n) => {
    const li = trackRow({title: i.title, artist: i.bad || (v.together ? `${i.mine && i.who?.user_id === S.snap.me?.user_id ? "내가" : `${i.who?.name || "누군가"}님이`} 넣음` : i.artist), duration_ms: i.ms, url: `https://www.youtube.com/watch?v=${i.id}`}, n, false, () => {},
      i.mine ? el("button", {class: "icon-btn small x-ic", "aria-label": `${i.title} 빼기`, title: "빼기", onclick: async () => { const r = await call("video_drop", {n: i.n}); if (!r.ok) toast(r.message); }}) : null);
    li.classList.toggle("bad", !!i.bad); delete li.dataset.song;
    if (host && v.items.length > 1) { const g = el("button", {class: "q-grip", type: "button", "data-vn": i.n, title: "끌어서 순서 바꾸기 (위아래 화살표로도 돼요)", "aria-label": `${i.title}, ${v.items.length}개 중 ${n + 1}번째. 위아래 화살표로 순서 바꾸기`}); g.innerHTML = GRIP; li.prepend(g); }
    return li; }) : [el("li", {class: "muted", text: v.together ? "누구나 넣을 수 있어요. 끝나면 이어서 나와요." : "넣어 두면 끝난 뒤 이어서 나와요."})]));
  if (held) list.querySelector(`[data-vn="${held}"]`)?.focus({preventScroll: true});
}
// ---- 순서 바꾸기: 손잡이를 끌거나 위아래 화살표
{ const list = $("vd-list");
  const rows = () => [...list.children], drop = async (n, to) => { VD.drag = null; const r = await call("video_move", {n, to}); if (!r.ok) { VD.listKey = ""; const v = watching(); if (v) renderVideoList(v); } };
  list.addEventListener("pointerdown", (e) => { const g = e.target.closest(".q-grip"); if (!g || e.button) return; const li = g.closest("li"); VD.drag = {id: e.pointerId, li, n: Number(g.dataset.vn), from: rows().indexOf(li), to: rows().indexOf(li)}; li.classList.add("drag"); try { g.setPointerCapture(e.pointerId); } catch {} e.preventDefault(); });
  list.addEventListener("pointermove", (e) => { const d = VD.drag; if (!d || e.pointerId !== d.id) return; const all = rows(), at = all.indexOf(d.li), tops = all.map((li) => { const r = li.getBoundingClientRect(); return [r.top, r.bottom]; }), to = dropRow(tops, e.clientY, at); if (to === at) return; const left = all.filter((li) => li !== d.li); list.insertBefore(d.li, left[to] || null); d.to = to; });
  const end = (ok) => (e) => { const d = VD.drag; if (!d || e.pointerId !== undefined && e.pointerId !== d.id) return; d.li.classList.remove("drag"); if (ok && d.to !== d.from) return drop(d.n, d.to); VD.drag = null; VD.listKey = ""; const v = watching(); if (v) renderVideoList(v); };
  list.addEventListener("pointerup", end(true)); list.addEventListener("pointercancel", end(false));
  list.addEventListener("keydown", (e) => { const g = e.target.closest(".q-grip"), step = {ArrowUp: -1, ArrowDown: 1}[e.key]; if (!g || !step) return; e.preventDefault(); const to = rows().indexOf(g.closest("li")) + step; if (to >= 0 && to < rows().length) drop(Number(g.dataset.vn), to); });
}

// ---- 켜기, 넣기
async function watchSong(song) {
  const id = ytId(song.url || song.page_url); if (!id) return toast("유튜브 영상이 있는 곡만 볼 수 있어요."); VD.jump = !watching(); if (!watching()) VD.asked = {id, title: song.title, artist: song.artist, ms: song.duration_ms || 0};
  const r = watching() ? await call("video_add", {video: {id, title: song.title, artist: song.artist, ms: song.duration_ms || 0}}) : await call("video_watch", {song: VD.asked}); if (!r.ok) VD.jump = false; if (r.message) vdNo(r, {id, title: song.title, artist: song.artist, ms: 0});
}
function vdNo(r, video) { r.blocked ? toast(r.message, "유튜브에서 열기", () => vdLink(r.id)) : r.live ? toast(r.message, "지금 바로 보기", () => call("video_open", {video: {...video, ms: 0}})) : toast(r.message); }
const vdLink = (id, ms = 0) => call("open_url", {url: `https://www.youtube.com/watch?v=${id}${ms > 5000 ? `&t=${Math.floor(ms / 1000)}s` : ""}`});
async function vdFind(q) {
  q = q.trim(); if (!q) return; VD.q = q; const note = $("vd-find-note"), box = $("vd-found"); note.textContent = "찾는 중…"; box.replaceChildren();
  const link = ytId(q), r = link ? await call("video_look", {q}) : await call("find_songs", {q}); if (VD.q !== q || r.old) return; if (!r.ok) { note.textContent = r.message; return; }
  const rows = link ? [{url: `https://www.youtube.com/watch?v=${link}`, title: r.video.title, artist: r.video.artist, duration_ms: r.video.ms}] : r.songs.slice(0, 8); note.textContent = rows.length ? "" : "찾은 영상이 없어요. 다른 말로 찾아 보세요.";
  box.replaceChildren(...rows.map((s) => { const b = el("button", {class: "btn small", text: "넣기", "aria-label": `${s.title} 넣기`, onclick: async () => { b.disabled = true; b.textContent = "넣는 중…"; const a = await call("video_add", {video: {id: ytId(s.url), title: s.title, artist: s.artist, ms: s.duration_ms}});
    b.textContent = a.ok ? "넣었어요" : "넣기"; b.disabled = !!a.ok; if (!a.ok) vdNo(a, {id: ytId(s.url), title: s.title, artist: s.artist}); }}); return trackRow(s, 0, false, () => {}, b); }));
}
$("vd-form").addEventListener("submit", (e) => { e.preventDefault(); vdFind($("vd-q").value); });
$("vd-free").addEventListener("change", () => call("video_free", {on: !$("vd-free").checked}));

// ---- 반응: 0.5초 동안 누른 것은 하나로. 이 줄 안에서만 떠오르고 영상 위로는 안 나감
for (const id of ["vd-faces", "vc-faces"]) $(id).replaceChildren(...FACES.slice(0, 5).map((f, e) => el("button", {class: "vd-face", type: "button", text: f, "aria-label": `${FACE_SAY[e]} 반응`, onclick: () => vdReact(e)})));
function vdReact(e) {
  if (VD.tap && VD.tap.e !== e) vdFlush(); VD.tap ||= {e, n: 0, t: setTimeout(vdFlush, 500)}; VD.tap.n = Math.min(9, VD.tap.n + 1); vdFloat({e, n: 1, name: "나", id: "me"});
}
function vdFlush() { const t = VD.tap; if (!t) return; VD.tap = null; clearTimeout(t.t); call("video_react", {e: t.e, n: t.n}); }
function vdFloat({e, n, name, id}) {
  if (SING.onStage()) return SING.react({e, n, name, id});
  if (S.snap.settings?.reacts === false || !FACES[e]) return; const now = Date.now(), most = VD.big ? 2 : window.innerWidth < 700 ? 1 : 6, old = VD.lane.find((x) => x.e === e && (x.id === id && now - x.at < 600 || VD.lane.length >= most)), text = (x) => x.name + (x.n > 1 ? ` ×${x.n}` : "");
  if (old) { old.n += n; old.at = now; old.node.querySelector("small").textContent = text(old); return; } if (VD.lane.length >= most) return;
  const x = {e, n, name: name || "누군가", id, at: now};
  x.node = el("span", {class: "vd-pop"}, el("i", {text: FACES[e], "aria-hidden": "true"}), el("small", {text: text(x)})); (VD.big ? $("vc-faces") : $("vd-lane"))[VD.big ? "prepend" : "append"](x.node); VD.lane.push(x);      // 줄을 서서 이름이 안 겹침
  setTimeout(() => { x.node.remove(); VD.lane = VD.lane.filter((y) => y !== x); }, 2000);
}

Object.assign(ACTIONS, {
  watch_now: () => { const t = cur(); openMore(false); hide("share-modal"); if (t) watchSong(songOf(t)); },
  video_yes: async () => { const r = VD.asked && watching()?.alts ? await call("video_watch", {song: VD.asked, ok: true}) : await call("save_settings", {changes: {video_ok: true}}); if (!r.ok) toast(r.message); },
  video_no: () => call(watching()?.together && !watching().hosting ? "party_leave" : "video_close"),
  video_terms: () => call("open_url", {url: vdFoot}), video_privacy: () => call("open_url", {url: vdPrivacy}),
  video_close: () => call("video_close"), video_big: () => vdBig(!VD.big), video_retry: vdAgain, video_sound: () => { vdTell({c: "again"}); }, video_open_yt: () => { const v = watching(); if (v) vdLink(v.id, vdPos(v)); },
  video_hold: () => call("video_hold"), video_go: async () => { const r = await call("video_skip"); if (!r.ok) toast(r.message); },
  video_alts: vdAlts, video_fit: () => { vdOpen(VD.open === "fit" ? "" : "fit"); vdSame(); }, video_shut: () => { const b = $(VD.open === "alt" ? "vd-swap" : "vd-same"); vdOpen(""); b.focus({preventScroll: true}); }, video_chat: () => vdChat(!VD.chat, true),
  video_fit_copy: async () => { const f = VD.fit; if (!f) return toast("아직 재는 중이에요."); toast(await copyText(`영상 맞춤 (${S.snap.app?.name || ""} ${S.snap.app?.version || ""}, ${/Mac/.test(navigator.userAgent || "") ? "Mac" : /Win/.test(navigator.userAgent || "") ? "윈도우" : "그 밖"}): 지금 ${vdSec(f.now)}, 보통 ${vdSec(f.mid)}, 가장 클 때 ${vdSec(f.max)}, ${Math.round(f.sec / 60)}분, 광고 ${f.ads}번, 끊김 ${f.cuts}번`) ? "결과를 복사했어요." : "복사하지 못했어요."); },
  video_say: () => { const v = watching(), y = v?.say; if (!y) return; if (y.k === "from") { VD.saidOff = `${v.load}|${y.k}`; vdSay(); call("seek", {pos_ms: 0}); } else if (y.k === "maybe") call("video_pick", {id: y.id}); else vdLink(y.id); },
  video_mute: () => call("save_settings", {changes: {reacts: S.snap.settings.reacts === false}}),
});
function vdChat(on, keep) { VD.chat = on && !!watching()?.together; if (keep) call("save_settings", {changes: {video_chat: VD.chat}}); if (VD.chat && roomOf("party")) { setTab("chat"); setRoom("party"); } vdSides(); applyPanels(true); vdFull(); vdPut(); }
window.addEventListener("resize", () => { if (VD.big && VD.real && Date.now() - VD.fullAt > 1500 && window.innerHeight < window.screen?.height * .85) return vdBig(false); vdFit(); vdPut(); vdFull(); });      // 창의 버튼으로 전체 화면에서 나왔을 때
window.addEventListener("keydown", (e) => { if (e.key === "Escape" && (VD.big || VD.open) && watching() && !document.querySelector(".modal:not([hidden])")) { e.preventDefault(); if (VD.big) vdBig(false); else ACTIONS.video_shut(); } });
document.addEventListener("visibilitychange", () => { if (S.snap?.video) call("video_shown", {on: !document.hidden}); });
