"use strict";
// 노래방(베타)의 화면. app.js 다음에 실려서 그쪽의 S, $, el, call을 같이 씀. 무엇을 틀고 마이크를 언제 켜는지는 sing.py가 정하고, 여기는 보이고 누르는 것만.
// S.snap.sing.phase: off | ready 시작 화면 | opening, on 무대. 가사는 원곡의 것이고, 노래방 버전이면 sing.shift만큼 늦춰서 맞춤
const SING = (() => {
  const box = $("sing"), G = {mic: '<g class="o"><rect x="8.6" y="3.2" width="6.8" height="11.2" rx="3.4"/></g><g class="x"><path d="M5.4 11.4a6.6 6.6 0 0 0 13.2 0M12 18v2.8M8.8 20.8h6.4"/></g>', tune: '<g class="o"><circle cx="9" cy="7" r="2.5"/><circle cx="15.4" cy="17" r="2.5"/></g><path d="M3.6 7h2.9M11.5 7h8.9M3.6 17h9.3M17.9 17h2.5"/>',
    head: '<g class="o"><rect x="3.6" y="12.6" width="4.4" height="7.4" rx="1.9"/><rect x="16" y="12.6" width="4.4" height="7.4" rx="1.9"/></g><path d="M4.4 13v-1a7.6 7.6 0 0 1 15.2 0v1"/>', speaker: '<g class="o"><rect x="6" y="3.4" width="12" height="17.2" rx="2.4"/></g><circle cx="12" cy="14.2" r="3.3"/><g class="k"><circle cx="12" cy="7.2" r=".9"/></g>',
    warn: '<g class="o"><path d="M12 4.2 3.7 18.4c-.4.7.1 1.5.9 1.5h14.8c.8 0 1.3-.8.9-1.5z"/></g><path d="M12 9.8v4.2M12 16.9v.1"/>', check: '<path d="m5.5 12.5 4.2 4.2 8.8-9.2"/>', down: '<path d="m6.6 9.6 5.4 5.4 5.4-5.4"/>', sound: '<g class="o"><path d="M11.6 5.6v12.8c0 .6-.7 1-1.2.6l-3.8-3.2H4.4c-.7 0-1.2-.5-1.2-1.2V9.4c0-.7.5-1.2 1.2-1.2h2.2L10.4 5c.5-.4 1.2-.1 1.2.6z"/></g><path d="M15.2 9.2a4 4 0 0 1 0 5.6M17.9 6.4a8 8 0 0 1 0 11.2"/>'};
  const svg = (n) => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); s.innerHTML = G[n]; return s; };
  const BREAK_MS = 8000, COUNT_MS = 5000, DOTS_MS = 3000, HOLD_MS = 4000;                     // 이만큼 쉬면 간주 화면, 이만큼 쉰 뒤에만 점 셋, 들어가기 이만큼 전부터 점과 가사
  const KINDS = {head: "이어폰, 헤드셋", bt: "블루투스", speaker: "스피커"}, ROOMS = {short: "짧게", noraebang: "노래방", hall: "넓은 공연장"}, SHAPE = [.3, .5, .75, 1, .95, .65, .4];
  const now = () => S.snap?.sing || {phase: "off"}, on = () => ["opening", "on"].includes(now().phase);
  let U = null, mode = "", clock = 0, up = 0, drawn = {}, holding = null;                            // U: 만들어 둔 칸들, up: 소리 조절 0 접음 1 폄 2 자세히, drawn: 마지막으로 그린 것
  const btn = (cls, text, fn, more = {}) => el("button", {type: "button", class: cls, onclick: fn, ...more}, text || null), put = (n, text) => { if (n.textContent !== text) n.textContent = text; };
  async function ask(name, args) { const r = await call(name, args); if (r.ok === false && r.message) toast(r.message, "", null, "sing"); return r; }

  // ---- 가사를 줄로. 빈 줄은 앞줄이 끝나는 시각으로만 씀. row는 위(0)와 아래(1)를 번갈아, 간주 뒤에는 다시 위부터
  function plan(lines) {
    const out = []; lines.forEach(([t, x], i) => { x = (x || "").trim(); if (!x || x === "♪") return; const nxt = lines[i + 1]?.[0] ?? Infinity; out.push({t, x, end: Math.min(nxt, t + 1500 + x.length * 380)}); });
    out.forEach((l, i) => { const p = out[i - 1]; l.gap = l.t - (p ? p.end : 0); l.row = p && l.gap <= BREAK_MS ? 1 - p.row : 0; }); return out;
  }
  // pos에 보일 것: {kind: "break", left, all, next, first} | {kind: "lines", top, low, dots} (top과 low는 {x, c})
  function show(L, pos) {
    let i = -1; while (i + 1 < L.length && L[i + 1].t <= pos) i++;
    const cur = L[i], nxt = L[i + 1], from = cur ? cur.end : 0;
    if (nxt && nxt.gap > BREAK_MS && pos >= from && pos < nxt.t - HOLD_MS) return {kind: "break", left: nxt.t - pos, all: nxt.gap, next: nxt.x, first: !cur};
    const fresh = nxt && nxt.gap > BREAK_MS && pos >= from, slot = [null, null];                    // fresh: 간주가 끝나 가서 새 줄들을 먼저 보임
    if (cur && !fresh) slot[cur.row] = {x: cur.x, c: "sung"};
    if (nxt && (fresh || nxt.gap <= BREAK_MS)) { slot[nxt.row] = {x: nxt.x, c: fresh ? "" : "wait"}; const two = L[i + 2]; if (fresh && two && two.gap <= BREAK_MS) slot[two.row] = {x: two.x, c: "wait"}; }
    const dots = nxt && nxt.gap > COUNT_MS && pos >= from && nxt.t - pos <= DOTS_MS ? Math.max(1, Math.ceil((nxt.t - pos) / 1000)) : 0;
    return {kind: "lines", top: slot[0], low: slot[1], dots, dotRow: nxt?.row || 0};
  }
  function posNow() {
    const s = S.snap, p = s.player, going = p.playing && !p.paused, from = p.position_ms || 0, ms = going ? Math.min(1500, Date.now() - (S.posAt || Date.now())) : 0;
    return now().way === "less" ? from + skipped(from, ms) : from + ms;
  }

  // ---- 칸 만들기
  const cover = () => el("span", {class: "cv"}, el("img", {alt: "", hidden: ""}));
  function head() {
    U.cv = cover(); U.title = el("span"); U.artist = el("span"); U.bars = SHAPE.map(() => el("i")); U.live = el("span", {class: "klive", title: "마이크가 켜져 있어요", role: "img", "aria-label": "마이크가 켜져 있어요"}, svg("mic"), el("span", {class: "kbars", "aria-hidden": "true"}, ...U.bars));
    return el("div", {class: "kt"}, U.cv, el("div", {class: "nm"}, el("b", {}, U.title, el("span", {class: "kbeta", text: "베타"})), U.artist), U.live, U.end = btn("kbtn", "끝내기", () => call("sing_end")));
  }
  const slide = (text, key) => { const i = el("input", {type: "range", min: "0", max: "100", "aria-label": text}), o = el("output"); i.addEventListener("input", () => { put(o, i.value); dye(i); later(key, Number(i.value)); }); U[key] = {i, o}; return el("div", {class: "ln"}, text, i, o); };
  const knob = (key, title) => { const i = el("input", {type: "checkbox", "aria-label": title}), small = el("small"); i.addEventListener("change", () => ask("sing_tune", {changes: {[key]: i.checked}})); U[key] = {i, small}; return el("label", {class: "ksw sw-row"}, el("span", {}, el("b", {text: title}), small), i); };
  const seg = (rows, pick) => { const d = el("div", {class: "seg3", role: "group"}); for (const [k, text] of Object.entries(rows)) d.append(btn("", text, () => pick(k), {"data-k": k})); return d; };
  const mark = (d, k) => { for (const b of d.children) { b.classList.toggle("on", b.dataset.k === k); b.setAttribute("aria-pressed", String(b.dataset.k === k)); } };
  let wait = {}, waitT = 0; function later(k, v) { wait[k] = v; waitT ||= setTimeout(() => { const c = wait; wait = {}; waitT = 0; call("sing_tune", {changes: c}); }, 60); }      // 막대를 끄는 동안에도 들으며 맞추게, 1초에 열몇 번까지만
  function dock() {
    U.rooms = seg(ROOMS, (k) => ask("sing_tune", {changes: {room: k}})); U.rooms.classList.add("more"); U.ms = el("small"); U.msb = btn("kbtn sm", "재 보기", () => ask("sing_measure"));
    U.fix = el("div", {class: "ksw"}, el("span", {}, el("b", {text: "가사가 안 맞나요?"}), el("small", {text: "첫 줄에서 한 번 눌러 다시 맞춰요."})), btn("kbtn sm", "다시 맞추기", () => { ask("sing_unalign"); fold(0); }));
    U.un = el("div", {class: "un", id: "sing-tune"}, el("div", {class: "col"}, slide("마이크", "mic"), slide("에코", "echo"), U.rooms), el("div", {class: "col more"}, knob("dry", "내 목소리 바로 듣기"), knob("guard", "삐 소리 막기"), el("div", {class: "ksw"}, el("span", {}, el("b", {text: "목소리가 늦는 정도"}), U.ms), U.msb), U.fix),
      U.mo = btn("kmo", "", () => fold(up === 2 ? 1 : 2))); U.mo.append(U.moT = el("span"), svg("down"));
    U.less = btn("", "−", () => key(-1), {"aria-label": "키 내리기"}); U.plus = btn("", "+", () => key(1), {"aria-label": "키 올리기"}); U.key = el("b", {"aria-live": "polite"}); U.op = btn("op", "", () => fold(up ? 0 : 1), {"aria-controls": "sing-tune"}); U.op.append(svg("tune"), "소리 조절", svg("down"));
    return el("div", {class: "kd"}, U.un, el("div", {class: "rw"}, el("span", {}, "키", el("span", {class: "kst"}, U.less, U.key, U.plus)), U.op));
  }
  function bar() {
    U.at = el("span", {text: "0:00"}); U.dur = el("span", {text: "0:00"}); U.seek = el("input", {type: "range", min: "0", max: "1000", value: "0", "aria-label": "재생 위치"}); U.vol = el("input", {type: "range", min: "0", max: "100", "aria-label": "반주 소리 크기"});
    U.seek.addEventListener("input", () => { holding = U.seek.value / 1000; put(U.at, fmt(holding * len())); dye(U.seek); }); U.seek.addEventListener("change", async () => { const ms = Math.round(U.seek.value / 1000 * len()); await call("seek", {pos_ms: ms}); holding = null; }); U.vol.addEventListener("input", () => { setVol(Number(U.vol.value)); dye(U.vol); });
    const copy = (act) => document.querySelector(`.controls [data-act=${act}] svg`).cloneNode(true), b = (act, name, cls = "") => { const x = btn(cls, "", () => call(act), {"aria-label": name}); if (act !== "toggle") x.append(copy(act)); return x; };
    U.play = b("toggle", "재생", "pl"); U.play.append(document.createElementNS("http://www.w3.org/2000/svg", "svg")); U.play.firstChild.setAttribute("viewBox", "0 0 24 24"); U.play.firstChild.setAttribute("aria-hidden", "true");
    return el("div", {class: "kp"}, el("div", {class: "sk"}, U.at, U.seek, U.dur), el("div", {class: "bt"}, b("prev", "이전 곡"), U.play, b("next", "다음 곡"), el("span", {class: "vo"}, svg("sound"), U.vol)));
  }
  function stage() { U = {}; U.mid = el("div", {class: "kmid"}); box.replaceChildren(head(), U.mid, dock(), bar()); drawn = {}; fold(0); }
  function ready() {
    U = {}; const cv = cover(); U.cv = cv; U.title = el("h3"); U.artist = el("p"); const pick = (what) => (e) => ask("sing_choose", {what, value: Number(e.target.value)});
    const way = (k, title, icon) => { const small = el("span"), b = btn("kopt", "", () => call("sing_choose", {what: "way", value: k}), {"aria-pressed": "false"}); b.append(icon, el("span", {}, el("b", {text: title}), small)); U[k] = {b, small}; return b; };
    const sel = (what, icon) => { const s = el("select", {"aria-label": what === "mic" ? "마이크" : "듣는 곳"}); s.addEventListener("change", pick(what)); U[what] = s; return el("div", {class: "ksel"}, icon, s, svg("down")); };
    const foot = () => { const b = btn("kbtn go", "마이크 켜고 시작", () => (["blocked"].includes(now().err) && !U.tried ? (U.tried = true, ask("sing_settings"), draw()) : (U.tried = false, ask("sing_start")))); U.go.push(b); return el("div", {class: "krow"}, b, el("small", {text: "마이크는 부르는 동안에만 켜져요. 목소리는 저장하지도, 어디로 보내지도 않아요."})); };
    U.go = []; U.outIcon = el("span"); U.micNote = el("div"); U.outNote = el("div"); U.kinds = seg(KINDS, (k) => call("sing_choose", {what: "kind", value: k})); U.kinds.setAttribute("aria-label", "듣는 곳의 종류"); U.outBox = sel("out", svg("head"));
    box.replaceChildren(el("div", {class: "kt"}, el("h2", {tabindex: "-1"}, "노래방", el("span", {class: "kbeta", text: "베타"})), btn("kbtn", "닫기", () => call("sing_end"))),
      el("div", {class: "kgo"}, el("div", {class: "kbig"}, el("div", {class: "kjk"}, el("i"), cv), U.title, U.artist), el("div", {class: "kform"},
        el("div", {class: "kf"}, el("b", {text: "반주"}), el("div", {class: "kopts"}, way("inst", "노래방 버전", el("i")), way("less", "원곡에서 목소리 줄이기", svg("sound")))),
        el("div", {class: "kf"}, el("b", {text: "마이크"}), sel("mic", svg("mic")), U.micNote), el("div", {class: "kf"}, el("b", {text: "듣는 곳"}), U.outBox, U.kinds, U.outNote), foot())), foot());
  }

  // ---- 그리기
  function key(d) { const k = Math.max(-6, Math.min(6, now().key + d)); if (k !== now().key) { now().key = k; draw(); call("sing_key", {n: k}); } }
  function fold(n) { up = n; box.classList.toggle("up", n > 0); box.classList.toggle("full", n > 1); if (U?.un) { U.un.hidden = !n; U.op.setAttribute("aria-expanded", String(n > 0)); put(U.moT, n > 1 ? "간단히" : "자세히"); U.mo.setAttribute("aria-expanded", String(n > 1)); if (n === 2) U.un.scrollTop = 0; } drawn.fit = ""; lines(); }
  const len = () => S.snap.player.duration_ms || now().song?.duration_ms || 0;
  function paint(t) {                                                              // 커버와 뒤의 두 색: 커버의 왼쪽 위와 오른쪽 아래를 한 점으로 줄인 것
    const im = U.cv.firstChild, src = imgSrc(t.cover) || ""; if (U.src === src && U.song === t.id) return; U.src = src; U.song = t.id; im.hidden = !src; U.cv.style.background = swatch(t); const h = hue((t.title || "") + (t.artist || "")), set = (a, b, c) => { box.style.setProperty("--c1", a); box.style.setProperty("--c2", b); box.style.setProperty("--lb", c); }; set(`hsl(${h} 50% 52%)`, `hsl(${(h + 150) % 360} 50% 52%)`, `hsl(${h} 45% 40%)`);
    if (!src) return im.removeAttribute("src"); im.onerror = () => { im.hidden = true; }; im.onload = () => { try { const k = el("canvas", {width: 2, height: 2}), g = k.getContext("2d"), W = im.naturalWidth, H = im.naturalHeight; g.drawImage(im, 0, 0, W, H, 0, 0, 2, 2); const at = (x, y) => `rgb(${[...g.getImageData(x, y, 1, 1).data].slice(0, 3)})`; const mid = el("canvas", {width: 1, height: 1}).getContext("2d"); mid.drawImage(im, 0, 0, 1, 1); set(at(0, 0), at(1, 1), `rgb(${[...mid.getImageData(0, 0, 1, 1).data].slice(0, 3)})`); } catch {} }; im.src = src;
  }
  function note(n, text, bad, icon = bad ? "warn" : "check") { const k = `${text}|${bad}|${icon}`; if (n.dataset.k === k) return; n.dataset.k = k; n.hidden = !text; n.className = `knote${bad ? " bad" : ""}`; n.replaceChildren(svg(icon), el("span", {text})); }
  function drawReady(d) {
    const v = d.ver || {}, t = d.song; put(U.title, t.title); put(U.artist, t.artist || ""); paint(t); box.style.setProperty("--kb", `${Math.max(0, window.innerHeight - $("player").getBoundingClientRect().top)}px`);
    put(U.inst.small, v.state === "busy" ? "유튜브에서 찾는 중…" : v.state === "ok" ? `유튜브에서 찾았어요 · ${fmt(v.ms)}` : "이 곡은 못 찾았어요"); U.inst.b.disabled = v.state !== "ok"; put(U.less.small, "곡에 따라 목소리가 조금 남아요"); for (const k of ["inst", "less"]) { U[k].b.classList.toggle("on", d.way === k); U[k].b.setAttribute("aria-pressed", String(d.way === k)); } if (v.title) U.inst.b.title = v.title;
    for (const [s, rows, at, none] of [[U.mic, d.mics, d.mic, "마이크를 못 찾았어요"], [U.out, d.outs, d.out, "듣는 곳을 못 찾았어요"]]) { const k = JSON.stringify([rows, d.looked]); if (s.dataset.k !== k) { s.dataset.k = k; s.replaceChildren(...(rows.length ? rows.map((x) => el("option", {value: String(x.id), text: x.name})) : [el("option", {value: "", text: d.looked ? none : "장치를 보는 중…"})])); } s.disabled = !rows.length; if (at !== null && at !== undefined) s.value = String(at); }
    const mic = d.mics.find((x) => x.id === d.mic), out = d.outs.find((x) => x.id === d.out), icon = d.kind === "speaker" ? "speaker" : "head"; if (U.icon !== icon) { U.icon = icon; U.outBox.firstChild.replaceWith(svg(icon)); } mark(U.kinds, d.kind); U.kinds.hidden = !out;
    note(U.micNote, d.err ? d.text : mic?.kind === "bt" ? "블루투스 마이크를 켜면 반주 음질이 떨어져요. 다른 마이크가 있으면 그쪽이 좋아요." : d.kind === "bt" && d.mics.some((x) => x.kind === "bt") ? "블루투스의 마이크를 켜면 반주 음질이 떨어져서 다른 마이크를 골랐어요." : "", !!d.err || mic?.kind === "bt");
    note(U.outNote, !out ? "" : d.kind === "bt" ? "블루투스라 내 목소리가 늦게 들려요. 에코만 들리게 시작할게요. 선이 있는 이어폰이면 훨씬 편해요." : d.kind === "speaker" ? "마이크를 스피커에서 멀리, 입 가까이 두면 좋아요. 삐 소리가 나려고 하면 저절로 줄여요." : d.ms >= 80 ? "이 헤드셋은 내 목소리가 조금 늦게 들려서, 에코만 들리게 시작할게요." : "이어폰이나 헤드셋이 노래방에 가장 잘 맞아요.", d.kind === "bt");
    for (const b of U.go) { put(b, d.err === "blocked" && !U.tried ? d.win ? "윈도우 설정 열기" : "Mac 설정 열기" : d.err === "blocked" ? "다시 켜 보기" : "마이크 켜고 시작"); b.disabled = !d.looked || d.err === "nomic"; }
  }
  function drawStage(d) {
    const t = d.song, s = d.sets, p = S.snap.player; put(U.title, t.title); put(U.artist, S.snap.busy || [t.artist, d.way === "inst" ? "노래방 버전" : ""].filter(Boolean).join(" · ")); paint(t); U.live.classList.toggle("mute", d.phase !== "on" || d.silent);
    put(U.key, d.key > 0 ? `+${d.key}` : String(d.key).replace("-", "−")); U.less.disabled = d.key <= -6; U.plus.disabled = d.key >= 6; for (const k of ["mic", "echo"]) if (document.activeElement !== U[k].i || !(k in wait)) { U[k].i.value = s[k]; put(U[k].o, String(s[k])); dye(U[k].i); }
    mark(U.rooms, s.room); U.dry.i.checked = s.dry; put(U.dry.small, s.dry ? "늦게 들려서 거슬리면 꺼 보세요." : "지금은 에코만 들려요."); U.guard.i.checked = s.guard; put(U.guard.small, d.kind === "speaker" ? "스피커에서 울리면 줄여요." : "스피커로 들을 때만 쓰여요."); put(U.ms, d.measuring ? "딱 소리를 내서 재는 중…" : d.ms == null ? "딱 소리를 몇 번 내서 재요." : `${(d.ms / 1000).toFixed(2)}초쯤, ${d.ms < 45 ? "부르기 편해요." : d.ms < 80 ? "괜찮은 편이에요." : "에코만이 편해요."}`); U.msb.disabled = d.measuring || d.phase !== "on"; U.fix.hidden = d.way !== "inst" || !d.known;
    const pause = p.playing && !p.paused; if (U.pause !== pause) { U.pause = pause; U.play.firstChild.innerHTML = ICONS[pause ? "pause" : "play"]; U.play.setAttribute("aria-label", pause ? "일시정지" : "재생"); } U.play.classList.toggle("preparing", !!p.preparing); if (document.activeElement !== U.vol) { U.vol.value = Math.round((p.volume ?? .7) * 100); dye(U.vol); }
    if (d.silent && !U.told) { U.told = true; toast(d.win ? "마이크 소리가 안 들어와요. 윈도우 설정에서 마이크를 막아 두었는지 봐 주세요." : "마이크 소리가 안 들어와요. 설정에서 마이크를 켜 주세요.", "설정 열기", () => ask("sing_settings"), "sing"); }
  }
  function line(where, x, c) {                                                      // 줄 하나. 넘치면 먼저 글씨를 줄이고(.62까지), 그래도 넘치면 꺾음
    if (!where) return; if (where.textContent !== x || where.dataset.w !== `${window.innerWidth}|${up}`) { where.textContent = x; where.dataset.w = `${window.innerWidth}|${up}`; where.classList.remove("fold"); where.style.setProperty("--f", 1); const room = where.parentNode.clientWidth - parseFloat(getComputedStyle(where.parentNode).paddingLeft || 0) * 2, f = where.scrollWidth > room && room > 0 ? room / where.scrollWidth : 1; where.style.setProperty("--f", Math.max(.62, Math.floor(f * 98) / 100 || 1)); if (f === 1) where.style.setProperty("--f", 1); where.classList.toggle("fold", f < .62); }
    for (const k of ["sung", "wait"]) where.classList.toggle(k, c === k);
  }
  const RING = 2 * Math.PI * 48.4;
  function layout(kind, make) { if (drawn.kind === kind) return; drawn.kind = kind; const kids = make(); U.mid.className = `kmid ${{break: "kbreak", tap: "ktap"}[kind] || ""}`; U.mid.replaceChildren(...kids); }
  // 가사 칸. 0.1초마다 불리고, 달라진 것만 고침
  function lines() {
    const d = now(); if (!U?.mid || !on()) return; const ly = S.snap.lyrics || {}, t = d.song, mine = ly.track_id === t.id, state = !S.snap.settings.lyrics ? "off" : mine ? ly.state : "loading", p = S.snap.player, pos = posNow(), dur = len();
    if (holding === null) { put(U.at, fmt(pos)); U.seek.value = dur ? Math.min(1000, Math.round(pos / dur * 1000)) : 0; dye(U.seek); } put(U.dur, fmt(dur));
    if (state === "ok" && drawn.of !== ly) { drawn.of = ly; drawn.L = plan(ly.lines); } const L = state === "ok" ? drawn.L : [];
    if (!L.length) {
      const plain = state === "none" ? ly.plain || [] : [], k = plain.length ? `plain|${t.id}` : `say|${state}|${ly.instrumental}`; if (drawn.kind === k) return; drawn.kind = k; U.mid.className = "kmid";
      if (plain.length) { U.mid.className = ""; U.mid.style.cssText = "flex:1;min-height:0;display:flex;flex-direction:column"; U.mid.replaceChildren(el("div", {class: "kinfo", text: "이 곡은 가사만 있고 시간이 없어요. 직접 내리면서 불러요."}), el("div", {class: "kplain", tabindex: "0"}, ...plain.map((x) => el("p", {text: x || " "})))); return; }
      U.mid.style.cssText = ""; const text = {off: "가사 보기를 꺼 두었어요", loading: "가사를 찾는 중…", error: "지금은 가사 서비스에 닿지 않아요"}[state] || (ly.instrumental ? "연주곡이에요" : "이 곡은 가사를 못 찾았어요. 외운 대로 불러요");
      U.mid.replaceChildren(el("p", {class: "kcap", text}), ...(state === "none" && !ly.instrumental ? [btn("kbtn sm", "가사 직접 찾기", () => ACTIONS.lyric_find(), {style: "align-self:center"})] : [])); return;
    }
    U.mid.style.cssText = ""; const at = pos - (ly.offset_ms || 0) - (d.shift || 0);
    if (!d.known && d.phase === "on") {
      layout("tap", () => [el("small", {}, "노래방 버전은 원곡과 시작하는 때가 달라요.", el("br"), "첫 줄을 부르기 시작할 때 한 번만 눌러 주세요."), U.l0 = el("p", {class: "kl"}), btn("kbtn go", "지금 시작해요", () => ask("sing_align", {ms: Math.round(posNow() - (S.snap.lyrics.offset_ms || 0) - drawn.L[0].t)})), el("small", {text: "다음부터는 이 곡을 틀면 저절로 맞아요."})]);
      return line(U.l0, L[0].x, "");
    }
    const v = show(L, at);
    if (v.kind === "break") {
      layout("break", () => { const r = el("div", {class: "krec"}, el("i")), s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 100 100"); s.setAttribute("aria-hidden", "true"); s.innerHTML = '<circle cx="50" cy="50" r="48.4"/><circle cx="50" cy="50" r="48.4"/>'; U.ring = s.lastChild; r.append(s, U.left = el("b")); return [r, U.cap = el("p", {class: "kcap"}), U.l0 = el("p", {class: "kl"})]; });
      put(U.left, String(Math.ceil(v.left / 1000))); U.ring.setAttribute("stroke-dasharray", `${(RING * Math.max(0, Math.min(1, 1 - v.left / v.all))).toFixed(1)} 400`); put(U.cap, v.first ? "전주 중이에요" : "간주 중이에요"); return line(U.l0, v.next, "wait");
    }
    layout("lines", () => { U.dots = [0, 1].map(() => el("div", {class: "kdots", "aria-hidden": "true"}, el("i"), el("i"), el("i"))); return [U.dots[0], U.l0 = el("p", {class: "kl"}), U.dots[1], U.l1 = el("p", {class: "kl r"})]; });
    line(U.l0, v.top?.x || "", v.top?.c); line(U.l1, v.low?.x || "", v.low?.c); U.dots.forEach((n, r) => { n.classList.toggle("show", v.dots > 0 && v.dotRow === r); n.hidden = r === 1 && !(v.dots > 0 && v.dotRow === 1); [...n.children].forEach((i, k) => i.classList.toggle("on", k < v.dots)); });
  }
  function draw() {
    const d = now(), want = d.phase === "ready" ? "ready" : on() ? "stage" : ""; $("ly-sing").classList.toggle("off", !!d.why); $("ly-sing").title = d.why || "노래방으로 부르기";
    if (mode !== want) {
      const was = mode; mode = want; box.hidden = !want; box.classList.toggle("ready", want === "ready"); box.classList.remove("up", "full"); up = 0; $("shell").inert = !!want; $("player").inert = want === "stage"; document.body.classList.toggle("singing", want === "stage"); clearInterval(clock); clock = 0;
      if (want === "ready") { ready(); openMore(false); box.querySelector("h2").focus({preventScroll: true}); } else if (want) { stage(); clock = setInterval(() => { if (!document.hidden) lines(); }, 100); U.end.focus({preventScroll: true}); } else { U = null; box.replaceChildren(); if (was) $("ly-sing").offsetParent ? $("ly-sing").focus({preventScroll: true}) : 0; }
    }
    if (!want) return; box.classList.toggle("s", window.innerWidth < 700); box.classList.toggle("lt", document.documentElement.classList.contains("light"));
    if (want === "ready") drawReady(d); else { drawStage(d); lines(); }
  }
  function level(v) { if (!U?.bars) return; const h = Math.min(1, Math.sqrt(v) * 1.25); U.bars.forEach((b, i) => { b.style.transform = `scaleY(${Math.max(.17, h * SHAPE[i]).toFixed(2)})`; }); }
  window.addEventListener("resize", () => { if (mode) { drawn.fit = ""; draw(); } });
  document.addEventListener("keydown", (e) => { if (e.key !== "Escape" || !mode || [...document.querySelectorAll(".modal")].some((m) => !m.hidden)) return; e.stopImmediatePropagation(); e.preventDefault(); if (mode === "ready") call("sing_end"); else if (up) { fold(up - 1); U.op.focus(); } }, true);      // 부르는 중에는 Esc로 끝나지 않게: 펼친 칸만 접음
  $("ly-sing").prepend(svg("mic")); ACTIONS.sing_open = async () => { openMore(false); await ask("sing_open"); };
  return {draw, level, plan, show, on};
})();
