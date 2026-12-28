/* 설정 > 화면 > 세밀하게. 값의 범위와 적용은 app.js(FINE, applyFine), 움직임의 '보기'는 motion.js(demo). 여기는 고르는 화면만.
   처음 열 때 한 번 만들고, 그 뒤로는 값만 고침: 막대를 끄는 동안 다시 만들면 손에서 놓침 */
const FINER = (() => {
  const ARROW = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 6 6 6-6 6"/></svg>', BACK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5v5h5M4.6 10A8 8 0 1 1 4 13.5"/></svg>';
  // 막대: [이름, 보이는 글]. turn만 오른쪽이 빠른 쪽이라 거꾸로
  const BARS = {r: ["모서리 둥글기", (v) => `${v}%`], row: ["목록 줄 간격", (v) => `${v}`], bw: ["테두리 굵기", (v) => v.toFixed(1)], glow: ["빛 번짐", (v) => `${v}%`], speed: ["빠르기", (v) => `${v.toFixed(1)}배`], spring: ["튕기는 정도", (v) => `${v}%`], turn: ["도는 속도", (v) => `한 바퀴 ${v}초`]};
  const flip = (k, v) => k === "turn" ? FINE.turn[0] + FINE.turn[1] - v : v, PARTS = {num: ["r", "row", "bw", "glow"], move: ["speed", "spring"], rec: ["vinyl", "groove", "turn", "bars", "nb"]};
  // 움직임 묶음. 이름은 motion.js의 NAMES. ring은 '들은 만큼' 홈이 정하고, 이 컴퓨터에서 안 쓰는 것(edge, theme)은 안 보임
  const SETS = [["버튼과 재생바", {play: "재생 버튼", seek: "재생바 잡기", vol: "음량", heart: "하트", btn: "버튼 누르기", roll: "숫자", long: "잘린 제목", copy: "링크 복사", tip: "버튼 설명"}],
    ["화면이 넘어갈 때", {menu: "메뉴", tab: "탭", room: "서버 채팅", win: "작은 창", open: "앱을 켤 때", theme: "배경 바꾸기", top: "맨 위로", toast: "아래 알림"}],
    ["목록", {queue: "끌어서 옮기기", drop: "빼기와 되돌리기", mix: "섞기", shape: "카드와 목록", edge: "목록 끝에서 늘어나기"}],
    ["레코드", {rec: "바늘과 돌기", speed: "배속", end: "곡의 끝"}], ["곡이 바뀔 때", {cover: "커버 날아가기", song: "색과 제목", wait: "기다릴 때", lyric: "가사"}],
    ["채팅과 같이 듣기", {say: "글 보내기", emo: "이모지", badge: "안 읽은 글", fold: "접고 펴기", share: "송출", cine: "영상 볼 때"}]];
  const real = (id) => id === "edge" ? /Win/.test(navigator.platform || "") : id === "theme" ? MO.wash.ok : true, ids = (all) => Object.keys(all).filter(real);
  const R = {}, offs = () => new Set(String(S.snap.settings.motion_off || "").split(",").map((x) => x.trim()).filter(Boolean)); let built = false, open = "num", saveT = 0;
  const btn = (html, props) => { const b = el("button", {type: "button", ...props}); b.innerHTML = html; return b; };

  // ---- 값 바꾸기. 끄는 동안은 화면에만, 손을 놓으면 한 번 저장
  function put(k, v, save = true) {
    const s = S.snap.settings, f = without(k); if (v !== fineStart(k, s)) f[k] = v; s.fine = f; applyFine(); values(); clearTimeout(saveT); if (save) saveT = setTimeout(() => look({fine: S.snap.settings.fine}), 250);
  }
  function row(k) {
    const [lo, hi, step, d] = FINE[k], [name, say] = BARS[k], input = el("input", {type: "range", min: lo, max: hi, step, "aria-label": name}), out = el("output"), tick = el("i"), back = btn(BACK, {class: "icon-btn", title: "처음 값으로", "aria-label": `${name} 처음 값으로`, onclick: () => { put(k, fineStart(k)); input.focus(); }});
    const paint = () => input.style.setProperty("--p", ((input.value - lo) / (hi - lo)).toFixed(4)), box = el("div", {class: "fine-row"}, el("span", {text: name}), el("span", {class: "fine-line"}, tick, input), out, back);
    const read = () => Math.round(flip(k, Number(input.value)) * 100) / 100; input.addEventListener("input", () => { R[k].held = true; put(k, read(), false); paint(); }); input.addEventListener("change", () => { R[k].held = false; put(k, read()); });
    R[k] = {box, show(v, start) { if (!this.held) input.value = flip(k, v); paint(); out.textContent = say(v); input.setAttribute("aria-valuetext", say(v)); box.classList.toggle("mine", v !== start); const p = (flip(k, start) - lo) / (hi - lo); tick.style.left = `calc(7px + (100% - 14px)*${p.toFixed(4)})`; }}; return box;
  }
  function tiles(k, name, all, gap) {
    const box = el("div", {class: "fine-tiles", role: "group", "aria-label": name}); for (const [v, label, pic] of all) box.append(el("button", {type: "button", "data-v": v, onclick: () => put(k, v === "pick" ? COLORS2[0][0] : v)}, pic, label));
    R[k] = {box, show(v) { const at = k === "vinyl" && isColor(v) ? "pick" : v; for (const b of box.children) { const on = b.dataset.v === at; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); } }}; return el("div", {class: "set-group"}, el("div", {class: "set-label", text: name}), box);
  }
  const COLORS2 = [["#e9e4d4", "크림"], ["#d9485f", "빨강"], ["#e58b3a", "주황"], ["#2f9e6e", "초록"], ["#2f7fc1", "파랑"], ["#7c5cdb", "보라"], ["#e79ac0", "분홍"], ["#8c8f9c", "회색"]];

  // ---- 움직임을 하나씩
  function turnOff(list, off) { const now = offs(); for (const id of list) if (off) now.add(id); else now.delete(id); look({motion_off: [...now].join()}); values(); }
  function set([name, all], i) {
    const mine = ids(all), main = el("input", {type: "checkbox", role: "switch", "aria-label": name, onchange: () => turnOff(mine, !main.checked)}), inside = el("div", {class: "fine-in", id: `fine-in${i}`}), stage = el("div", {class: "fs", "aria-hidden": "true"}); inside.hidden = true; stage.hidden = true;
    const head = btn(`${ARROW}`, {class: "fine-open", "aria-expanded": "false", "aria-controls": `fine-in${i}`, onclick: () => { inside.hidden = !inside.hidden; head.setAttribute("aria-expanded", String(!inside.hidden)); }}); head.append(el("b", {text: name}), el("small", {text: mine.map((id) => all[id]).join(", ")}));
    const each = mine.map((id) => { const c = el("input", {type: "checkbox", role: "switch", "aria-label": all[id], onchange: () => turnOff([id], !c.checked)}); inside.append(el("div", {}, el("span", {text: all[id]}), el("button", {type: "button", class: "link-btn", "aria-label": `${all[id]} 한 번 보기`, text: "보기", onclick: () => { stage.hidden = false; stage.className = `fs${["cover", "fold", "open", "rec", "song", "share", "btn"].includes(id) ? " row1" : ""}`; MO.demo(id, stage); stage.scrollIntoView?.({block: "nearest"}); }}), el("span", {class: "switch"}, c))); return [id, c]; }); inside.append(stage);
    (R.sets ||= []).push((off) => { for (const [id, c] of each) c.checked = !off.has(id); const n = mine.filter((id) => off.has(id)).length; main.checked = n < mine.length; main.indeterminate = n > 0 && n < mine.length; }); return el("div", {class: "fine-set"}, el("div", {class: "switch"}, head, main), inside);
  }

  // ---- 칸 셋: 한 번에 하나만 펼침
  function part(id, title, sub, ...kids) {
    const body = el("div", {class: "fine-body", id: `fine-${id}`}, ...kids, el("div", {class: "row"}, el("button", {type: "button", class: "btn small ghost", "data-act": "fine_start", "data-part-of": id, text: "이 칸 처음대로"}))), head = btn("", {class: "fine-head", "aria-controls": `fine-${id}`, onclick: () => { open = open === id ? "" : id; folds(); }});
    head.append(el("b", {text: title}), el("small", {text: sub})); head.insertAdjacentHTML?.("beforeend", ARROW); R[`part-${id}`] = {head, body}; return el("div", {class: "card fine"}, head, body);
  }
  function folds() { for (const id of ["num", "move", "rec"]) { const {head, body} = R[`part-${id}`]; body.hidden = id !== open; head.setAttribute("aria-expanded", String(id === open)); } }
  const disc = (c) => el("span", {class: `ft-d ${c}`, "aria-hidden": "true"}), bars = (c, n) => el("span", {class: "ft-b", "aria-hidden": "true"}, el("span", {class: `nav-bars on ${c}`}, ...Array.from({length: n}, () => el("b"))));
  function build() {
    built = true; const song = (a, b, c) => el("li", {}, el("div", {class: "sw"}), el("div", {class: "tl-main"}, el("div", {class: "tl-title", text: a}), el("div", {class: "tl-sub", text: b})), el("span", {class: "tl-dur", text: c}));
    const see = el("div", {class: "fine-see", "aria-hidden": "true", inert: ""}, el("div", {class: "muted small", text: "이렇게 보여요"}), el("ol", {class: "track-list"}, song("등대 아래", "작은배", "3:03"), song("소금빛 저녁", "모래정원", "3:06"), song("섬으로 가는 버스", "밤버스", "3:09")), el("div", {class: "row"}, el("span", {class: "btn", text: "모두 재생"}), el("span", {class: "btn ghost", text: "모두 대기열에"}), el("input", {type: "text", value: "글 쓰는 칸", tabindex: "-1"})));
    R.glowNote = el("p", {class: "muted small", text: "빛 번짐은 배경이 기본일 때 재생 화면에서 보여요."});
    const seg = el("div", {class: "seg", role: "group", "aria-label": "움직임"}, ...[["off", "끄기"], ["normal", "보통"], ["more", "많이"]].map(([v, t]) => el("button", {type: "button", "data-act": "taste", "data-set": "motion", "data-v": v, text: t}))); R.seg = seg;
    R.sys = el("p", {class: "muted small"}); R.moving = el("div", {class: "fine-body"}, row("speed"), row("spring"), ...SETS.map(set));
    R.disc = el("div", {class: "fine-disc", "aria-hidden": "true"}, el("i")); R.swatch = el("div", {class: "swatches", id: "fine-swatches"}); R.recNote = el("p", {class: "muted small", text: "판의 색과 홈, 도는 속도는 재생 화면 모양이 레코드일 때 보여요."});
    R.recs = el("div", {class: "fine-body"}, el("div", {class: "fine-rec"}, R.disc, el("div", {class: "fine-picks"}, tiles("vinyl", "판 색", [["", "검정", disc("fine")], ["accent", "포인트 색", disc("fine")], ["cover", "앨범 색", disc("fine")], ["pick", "고르기", disc("fine any")]]), R.swatch, tiles("groove", "홈 무늬", [["heard", "들은 만큼", disc("heard")], ["fine", "가는 홈", disc("fine")], ["wide", "굵은 홈", disc("wide")], ["smooth", "매끈하게", disc("smooth")]]))), row("turn"));
    const kinds = tiles("bars", "움직이는 막대", [["square", "네모", bars("", 3)], ["round", "둥글게", bars("round", 3)], ["dots", "점", bars("dots", 3)]]), many = tiles("nb", "막대의 수", [["3", "3개", bars("", 3)], ["4", "4개", bars("", 4)], ["5", "5개", bars("", 5)]]);
    $("fine-box").replaceChildren(part("num", "숫자로 조절", "모서리 둥글기, 줄 간격, 테두리 굵기, 빛 번짐", row("r"), row("row"), row("bw"), row("glow"), R.glowNote, see), part("move", "움직임", "빠르기, 튕기는 정도, 하나씩 켜고 끄기", seg, R.moving, R.sys),
      part("rec", "레코드와 막대", "판 색, 홈, 도는 속도, 막대 모양", R.recs, R.recNote, el("div", {class: "set-pair"}, kinds, many), el("p", {class: "muted small", text: "막대는 지금 나오는 곡 옆에 보이는 그림이에요. 진짜 소리 크기를 따라가지는 않아요."}))); folds();
  }
  function values() {
    if (!built || !S.snap?.settings) return; const s = S.snap.settings, f = fineOf(s), off = offs(), still = taste("motion") === "off", rec = taste("now_shape") === "record"; for (const k of [...Object.keys(FINE), ...Object.keys(FINE_PICK)]) R[k].show(f[k], fineStart(k, s));
    for (const b of R.seg.children) { const on = b.dataset.v === taste("motion"); b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); } for (const p of R.sets) p(off); R.moving.classList.toggle("dim", still); R.moving.inert = still; const calm = window.matchMedia?.("(prefers-reduced-motion:reduce)")?.matches;
    R.sys.textContent = calm ? "컴퓨터에서 '움직임 줄이기'가 켜져 있어서 지금은 모두 멈춰 있어요." : still ? "끄기를 골라서 모두 멈춰 있어요. 아래에서 고른 것은 남아 있어요." : "꺼도 하는 일은 그대로예요. 움직임만 없어져요."; R.glowNote.hidden = (s.bg_mode || "default") === "default"; R.recNote.hidden = rec; R.recs.classList.toggle("dim", !rec);
    const color = vinylOf(f, s), dyed = !!color; R.disc.className = `fine-disc ${f.groove}${dyed ? " dyed" : ""}`; R.disc.style.boxShadow = ""; const pic = $("cover-img"), src = !pic.hidden && pic.getAttribute("src"); R.disc.firstChild.style.backgroundImage = src ? `url("${src.replace(/["\\\n]/g, "")}")` : "";
    const [, acc, cov] = R.vinyl.box.children, dye = (b, c) => b.firstChild.style.setProperty("--dc", c); dye(acc, accentNow(s) || "#a78bfa"); dye(cov, S.tint || "#8fa3c8"); for (const b of R.groove.box.children) dye(b, color || "#1b1b21"); R.swatch.hidden = !isColor(f.vinyl); if (isColor(f.vinyl)) renderSwatches("fine-swatches", COLORS2, f.vinyl, "판 색", (c) => ({fine: {...S.snap.settings.fine, vinyl: c}}));
  }
  function draw(fresh) { if (!S.snap?.settings || S.view !== "fine") return; if (!built) build(); if (fresh) for (const x of Object.values(R)) x.held = false; values(); }
  // 처음대로: 칸 하나나 모두. '끄기'는 남김. 되돌리기로 다시
  function reset(id) {
    const s = S.snap.settings, was = {fine: {...s.fine}, motion_off: s.motion_off || "", motion: s.motion}, keys = id === "all" ? Object.values(PARTS).flat() : PARTS[id]; if (!keys) return; clearTimeout(saveT); const move = id === "all" || id === "move", next = {fine: without(...keys), ...(move ? {motion_off: "", motion: taste("motion") === "off" ? "off" : "normal"} : {})};
    const same = JSON.stringify(next.fine) === JSON.stringify(was.fine) && (!move || !was.motion_off && next.motion === was.motion); if (same) return void toast("이미 처음 값이에요."); look(next); values(); toast("처음대로 돌렸어요.", "되돌리기", () => { look(was); values(); });
  }
  return {draw, reset, values, SETS, R};
})();
