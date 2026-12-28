/* 플레이리스트의 분위기를 고르는 칸과 사진 줄이기. 언제 덮어 보일지는 app.js(moodHome, applyLook), 저장은 moods.py */
const MOODS = (() => {
  const url = (home) => `/mood?home=${encodeURIComponent(home)}&k=${encodeURIComponent(KEY)}&v=${S.snap.moods?.[home]?.pic || ""}`, ref = (p) => `${p.where}|${p.id}`, of = (home) => S.snap?.moods?.[home] || {bg: "", accent: "", pic: "", own: false};
  const cover = (home) => of(home).own ? url(home) : "";      // 내 사진을 고른 목록의 커버
  // 사진을 600px JPG로 줄이고, 글씨가 읽힐 만큼 덮을 어둠을 셈
  async function squeeze(src) {
    const im = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; }), k = Math.min(1, 600 / Math.max(im.naturalWidth, im.naturalHeight));
    const draw = (w, h) => { const c = el("canvas", {width: Math.max(1, Math.round(w)), height: Math.max(1, Math.round(h))}), g = c.getContext("2d"); g.fillStyle = "#0e0e12"; g.fillRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height); return [c, g]; };
    const px = draw(32, 32)[1].getImageData(0, 0, 32, 32).data, br = []; for (let i = 0; i < px.length; i += 4) br.push(0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]); const bright = br.sort((a, b) => a - b)[Math.floor(br.length * 0.95)], [c] = draw(im.naturalWidth * k, im.naturalHeight * k);
    let blob = null; for (const q of [0.86, 0.7, 0.5]) { blob = await new Promise((ok) => c.toBlob(ok, "image/jpeg", q)); if (blob && blob.size < 500000) break; } return {blob, shade: shadeFor(bright)};
  }
  async function send(home, src, own) {
    try { const {blob, shade} = await squeeze(src), r = await (await fetch(`/mood?home=${encodeURIComponent(home)}&shade=${shade.toFixed(2)}&own=${own ? 1 : 0}`, {method: "POST", headers: {"X-Karly-Key": KEY}, body: blob})).json(); if (!r.ok) toast(r.message); return r.ok; }
    catch { toast("이 사진은 열지 못했어요. JPG나 PNG로 해 주세요."); return false; }
  }
  const set = async (home, what) => { const r = await call("mood_set", {home, ...what}); if (!r.ok) toast(r.message); };
  let picking = ""; $("mood-file").addEventListener("change", async () => { const f = $("mood-file").files[0], home = picking; $("mood-file").value = ""; if (!f || !home) return; const src = await new Promise((ok) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => ok(""); r.readAsDataURL(f); }); send(home, src, true); });
  const pick = (home) => { picking = home; $("mood-file").click(); };
  // 첫 곡의 큰 커버를 배경으로. 커버를 아직 모르면 못 함
  const firstCover = (p) => imgSrc(p.songs[0] && COVERS.get(coverKey(p.songs[0]))) || "";
  function dots(colors, now, name, go) {
    const box = el("div", {class: "swatches"}); for (const [c, label] of colors) { const b = el("button", {type: "button", "aria-label": label, title: label, class: c === now ? "on" : "", "data-fk": `mood|${name}|${c}`, onclick: () => go(c)}); b.style.background = c; box.append(b); }
    const own = el("input", {type: "color", "aria-label": `${name} 직접 고르기`, "data-fk": `mood|${name}|own`}); own.value = now || colors[0][0]; own.addEventListener("change", () => go(own.value)); box.append(el("label", {class: "small"}, own, "직접 고르기")); return box;
  }
  const seg = (name, all, now) => el("div", {class: "set-group"}, el("div", {class: "set-label", text: name}), el("div", {class: "seg", role: "group", "aria-label": name}, ...all.map(([v, label, go, off]) => el("button", {type: "button", class: v === now ? "on" : "", "aria-pressed": String(v === now), "data-fk": `mood|${name}|${v}`, text: label, disabled: off ? "" : undefined, title: off || undefined, onclick: go}))));
  // 목록 화면의 '분위기' 버튼과 그 아래 칸. 칸을 펴 둔 동안에는 화면이 그 분위기로 보임
  function button(p) { const home = ref(p), on = S.moodSee === home; return el("button", {type: "button", class: `btn small ${on ? "" : "ghost"}`, "aria-expanded": String(on), "data-fk": "mood", text: "분위기", onclick: () => { S.moodSee = on ? "" : home; renderPick(); moodCheck(true); }}); }
  function card(p) {
    const home = ref(p); if (S.moodSee !== home) return ""; const m = of(home), bg = m.bg === "cover" ? "cover" : m.bg ? "color" : "", first = firstCover(p), any = !!(m.bg || m.accent || m.own);
    const box = el("div", {class: "card mood"}, el("h3", {text: "이 목록의 분위기"}), el("p", {class: "muted small", text: "이 목록에서 튼 곡이 나오는 동안만 바뀌고, 다른 곡이 나오면 내 화면으로 돌아와요. 이 PC에만 저장돼요."}),
      seg("커버", [["", "첫 곡 커버", async () => { if (!m.own) return; if (m.bg === "cover" && first) await send(home, first, false); else await set(home, {own: false, ...(m.bg === "cover" ? {bg: ""} : {})}); }], ["own", m.own ? "다른 사진" : "내 사진", () => pick(home)]], m.own ? "own" : ""),
      seg("배경", [["", "내 화면 그대로", () => set(home, {bg: ""})], ["color", "색", () => { if (bg !== "color") set(home, {bg: COLORS[1][0]}); }], ["cover", "이 커버로", () => (m.own ? set(home, {bg: "cover"}) : send(home, first, false)), !m.own && !first ? "첫 곡의 커버를 아직 몰라요. 한 번 듣거나 내 사진을 골라 주세요." : ""]], bg));
    if (bg === "color") box.append(dots(COLORS, m.bg, "배경 색", (c) => set(home, {bg: c}))); box.append(seg("포인트 색", [["", "내 화면 그대로", () => set(home, {accent: ""})], ["color", "색", () => { if (!m.accent) set(home, {accent: POINTS[0][0]}); }]], m.accent ? "color" : "")); if (m.accent) box.append(dots(POINTS, m.accent, "포인트 색", (c) => set(home, {accent: c})));
    if (S.snap.settings.moods === false) box.append(el("p", {class: "muted small", text: "설정의 내 테마에서 플레이리스트의 분위기 쓰기를 꺼 두어서, 곡을 틀어도 바뀌지 않아요."}));
    box.append(el("div", {class: "row"}, el("button", {type: "button", class: "btn small", "data-fk": "mood|done", text: "다 됐어요", onclick: () => { S.moodSee = ""; renderPick(); moodCheck(true); }}), any ? el("button", {type: "button", class: "btn ghost small", "data-fk": "mood|drop", text: "분위기 빼기", onclick: () => call("mood_drop", {home})}) : "")); return box;
  }
  return {button, card, cover, url, ref};
})();
