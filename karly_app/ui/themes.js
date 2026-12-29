/* 설정 > 내 테마: 저장한 모습을 작은 그림으로 보이고, 누르면 씀. 코드나 사진까지 담긴 파일로 나누고 받기. 값의 확인은 모두 앱 안(themes.py)에서 */
const THEMES = (() => {
  const SHAPES = {record: "레코드", square: "네모 커버", cover: "커버만 크게"}, near = (list, c, one) => (list.find(([x]) => x === c) || [0, one])[1];
  let mine = null, got = null, asked = 0, giving = "", busy = false;      // mine: 창에서 고치는 테마의 번호(없으면 새로 저장), got: 받기 창에 읽힌 코드나 파일, giving: 나누기 창의 테마(""이면 지금 모습)
  // 이 모습이면 어떤 색인지. 배경색에서 글자색을 셈하는 것은 화면과 같은 함수(palette)
  function paintOf(k) {
    const pt = k.accent === "cover" ? "#c3c5d2" : k.accent, base = {bg: "#0e0e12", side: "#0a0a0d", line: "#3a3945", accent: pt ? accentOn(pt, ["#0e0e12", "#15151b"]).fill : "#a78bfa"};
    if (k.bg === "color") { const p = palette(k.color, pt); return {bg: p["--bg"], side: p["--side"] || p["--bg"], line: p["--line2"], accent: p["--accent"]}; }
    if (k.bg === "sky") { const s = SKY.get(k.sky), p = SKY.vars(s, pt); return {...base, side: "rgba(0,0,0,.18)", line: s.day ? "rgba(20,24,60,.35)" : "rgba(255,255,255,.35)", accent: p["--accent"] || base.accent, sky: s}; }
    return k.bg === "image" ? {...base, side: "rgba(10,10,13,.6)", line: "rgba(255,255,255,.35)"} : base;
  }
  const picOf = (id) => id ? `/theme/${id}?k=${encodeURIComponent(KEY)}` : `/background?k=${encodeURIComponent(KEY)}&v=${encodeURIComponent(S.snap.settings.bg_image)}`;
  function picture(k, id, cls = "", src = id ? picOf(id) : "") {
    const p = paintOf(k), n = el("span", {class: `tm-pic tmk-${k.shape} ${cls}`, "aria-hidden": "true"}); n.style.background = p.bg; for (const [v, x] of [["--ts", p.side], ["--tl", p.line], ["--ta", p.accent], ["--tr", String((k.fine?.r ?? 100) / 100)]]) n.style.setProperty(v, x);
    if (p.sky) { const c = el("canvas"); SKY.paint(c, p.sky, 208, 128, 2, 60); n.append(c); } if (k.bg === "image" && src) { const i = el("img", {src, alt: ""}), dark = el("i", {class: "tm-dark"}); dark.style.opacity = k.shade ?? .7; n.append(i, dark); }
    const v = k.fine?.vinyl, disc = el("b"); if (k.shape === "record") disc.style.background = `radial-gradient(circle,${p.accent} 0 34%,#0b0b0f 36% 42%,${v === "accent" ? p.accent : v === "cover" ? "#8fa3c8" : isColor(v) ? v : "#101014"} 44%)`; n.append(el("i", {class: "tm-l"}), el("i", {class: "tm-r"}), disc, el("i", {class: "tm-bar"})); return n;
  }
  const say = (k) => [k.bg === "color" ? `${near(COLORS, k.color, "고른 색")} 배경` : k.bg === "sky" ? `하늘 ${k.clock ? "(시간 따라)" : SKY.get(k.sky).name}` : k.bg === "image" ? "사진 배경" : "기본 배경", k.accent === "cover" ? "앨범 색 포인트" : k.accent ? `${near(POINTS, k.accent, "고른 색")} 포인트` : "", SHAPES[k.shape]].filter(Boolean).join(", ");
  function draw() {
    const box = $("themes"), all = S.snap?.themes; if (!all || !S.snap.settings || S.view !== "settings") return; const on = S.snap.settings.theme; $("theme-copy").textContent = `${on && on !== "start" ? "이 테마" : "지금 모습"} ${lookNow().bg === "image" ? "나누기" : "코드 복사"}`;
    const cell = (id, name, sub, k) => { const b = el("button", {type: "button", class: "tm-go", "aria-pressed": String(id === on), "data-fk": `t|${id}`, onclick: () => use(id)}, picture(k, id), el("b", {text: name}), el("small", {text: id === on ? "쓰는 중" : sub})), li = el("li", {class: id === on ? "on" : ""}, b);
      if (id !== "start") { li.append(el("button", {type: "button", class: "tm-more", title: "이름 바꾸기, 나누기, 지우기", "aria-label": `${name} 고치기`, "data-fk": `m|${id}`, text: "⋯", onclick: () => edit(id)})); li.addEventListener("contextmenu", (e) => { e.preventDefault(); edit(id); }); } return li; };
    redraw(box, (o) => { o.append(cell("start", "처음 모양", "앱의 기본", {bg: "default", accent: "", shape: "record", fine: {}}), ...all.map((t) => cell(t.id, t.name, t.given ? "받은 테마" : t.look.bg === "image" ? "사진 배경" : say(t.look), t.look)));
      if (all.length < 12) o.append(el("li", {}, el("button", {type: "button", class: "tm-go new", "data-fk": "new", onclick: () => edit(null)}, el("span", {class: "tm-pic", "aria-hidden": "true", text: "+"}), el("b", {text: "지금 모습 저장"})))); });
  }
  const back = () => call("theme_undo"), worn = (name) => toast(`${name} 테마를 쓰고 있어요.`, "되돌리기", back, "theme");
  async function use(id) { if (id === S.snap.settings.theme) return; const r = await call("theme_use", {id}); if (!r.ok) return toast(r.message); worn(r.name); }
  // 이름 붙이기, 고치기
  function edit(id) {
    mine = id; const t = S.snap.themes.find((x) => x.id === id); if (id && !t) return; let n = S.snap.themes.length + 1; while (S.snap.themes.some((x) => x.name === `내 테마 ${n}`)) n++;
    $("tm-h").textContent = t ? "테마 고치기" : "지금 모습 저장"; $("tm-name").value = t ? t.name : `내 테마 ${n}`; $("tm-see").replaceChildren(picture(t ? t.look : lookNow(), id, "big")); $("tm-what").textContent = t ? say(t.look) : say(lookNow()); $("tm-drop").hidden = $("tm-code").hidden = !t; $("tm-code").textContent = t?.look.bg === "image" ? "나누기" : "코드 복사"; $("tm-note").textContent = ""; $("tm-ok").textContent = t ? "이름 저장" : "저장"; show("tm-modal"); $("tm-name").focus(); $("tm-name").select?.();
  }
  function lookNow() { const s = S.snap.settings, f = s.fine || {}; return {bg: ["color", "sky", "image"].includes(s.bg_mode) ? s.bg_mode : "default", color: s.bg_color, sky: s.sky, clock: s.sky_clock, shade: s.bg_shade, accent: s.accent, shape: taste("now_shape"), fine: f}; }
  async function keep() {
    const name = $("tm-name").value.trim(); if (!name) { $("tm-note").textContent = "이름을 적어 주세요."; return $("tm-name").focus(); } const r = mine ? await call("theme_edit", {id: mine, name}) : await call("theme_save", {name}); if (!r.ok) { $("tm-note").textContent = r.message || "저장하지 못했어요."; return; } hide("tm-modal"); if (!mine) toast(`${r.name} 테마로 저장했어요.`);
  }
  async function gone() { const t = S.snap.themes.find((x) => x.id === mine), r = await call("theme_drop", {id: mine}); if (!r.ok) { $("tm-note").textContent = r.message; return; } hide("tm-modal"); toast(`${t?.name || ""} 테마를 지웠어요. 지금 화면은 그대로예요.`, "되돌리기", async () => { const b = await call("theme_undrop"); if (!b.ok) toast(b.message); }, "theme-drop"); }
  // 사진 대신 넣을 색: 그 사진을 아주 작게 그려 가장 넓은 색 하나를 뽑아 어둡게
  function photoColor(url) { return new Promise((ok) => { const i = new Image(); i.onload = () => { try { const c = el("canvas", {width: 32, height: 32}), g = c.getContext("2d"); g.drawImage(i, 0, 0, 32, 32); ok(mix(coverTint(g.getImageData(0, 0, 32, 32).data), "#101018", .72)); } catch { ok(""); } }; i.onerror = () => ok(""); i.src = url; }); }
  async function copy(id, name = "") {
    const t = S.snap.themes.find((x) => x.id === id), k = t ? t.look : lookNow(), url = k.bg !== "image" ? "" : picOf(t ? id : ""), r = await call("theme_code", {id: id || "", name, color: url ? await photoColor(url) : ""}); if (!r.ok) return toast(r.message);
    const done = await copyText(r.code); toast(!done ? "복사하지 못했어요. 다시 눌러 주세요." : r.photo ? "코드를 복사했어요. 사진 대신 비슷한 색이 들어가요." : "코드를 복사했어요. 친구가 설정의 내 테마에서 붙여넣으면 똑같이 나와요.", null, null, "theme-code");
  }
  // 나누기: 사진이 없으면 짧은 코드로 충분해서 바로 복사하고, 사진 배경이면 사진이 나간다고 먼저 보여 줌
  function share(id) {
    const t = S.snap.themes.find((x) => x.id === id), k = t ? t.look : lookNow(); if (k.bg !== "image") return copy(id); giving = t ? id : "";
    $("ts-see").replaceChildren(picture(k, "", "wide", picOf(giving))); $("ts-name").textContent = t ? t.name : ""; $("ts-name").hidden = !t; $("ts-form").hidden = !!t; $("ts-in").value = "내 테마"; $("ts-what").textContent = say(k); $("ts-note").textContent = "친구의 앱도 0.3.0부터 열 수 있어요."; hide("tm-modal"); show("ts-modal"); $(t ? "ts-go" : "ts-in").focus(); if (!t) $("ts-in").select?.();
  }
  async function give() {
    if (busy) return; busy = true; $("ts-go").disabled = true; let r; try { r = await call("theme_file", {id: giving, name: $("ts-in").value.trim()}); } finally { busy = false; $("ts-go").disabled = false; }
    if (r.stopped) return; if (!r.ok) { $("ts-note").textContent = r.message || "저장하지 못했어요."; return; } hide("ts-modal"); toast("저장했어요. 디스코드로 보내면 친구가 앱 창에 끌어다 놓고 열 수 있어요.", "폴더 열기", () => call("theme_file_show"), "theme-file");
  }
  // 받기: 파일을 놓거나 고르거나 코드를 붙여넣는 대로 읽어서 미리 보임. 저장은 누를 때만
  function open() { got = null; asked++; $("tg-code").value = ""; reading({}); show("tg-modal"); }
  const PUT = "테마 파일을 여기로 끌어다 놓으세요", hint = "친구가 보낸 .marutheme 파일이에요.", plain = (c) => COLORS.some(([x]) => x === c);
  function reading(r) {
    got = r.ok ? r : null; const bad = !r.ok && r.message || ""; $("tg-put").hidden = !!got; $("tg-form").hidden = !!got?.blob; $("tg-put-h").textContent = bad && r.file ? bad : PUT; $("tg-why").textContent = bad && r.file ? "다른 파일을 끌어다 놓거나 골라 주세요." : hint;
    $("tg-see").replaceChildren(...(got ? [picture(r.look, "", "wide", r.src || "")] : [])); $("tg-names").hidden = !got && !(bad && !r.file); $("tg-name").textContent = got ? r.name : "";
    $("tg-what").textContent = got ? say(r.look) + (Object.keys(r.look.fine).length ? ". 모서리나 레코드의 모습도 바뀌어요" : "") + (r.look.bg === "color" && !plain(r.look.color) ? ". 코드에는 사진이 안 들어가요. 친구 화면에 사진이 있었다면 테마 파일로 받아 주세요." : "") : bad; for (const id of ["tg-save", "tg-use"]) $(id).disabled = !got;
  }
  $("tg-code").addEventListener("input", async () => { const n = ++asked, code = $("tg-code").value.trim(); if (!code) return reading({}); const r = await call("theme_read", {code}); if (n === asked) reading(r); });
  const send = async (url, body) => { try { return await (await fetch(url, {method: "POST", headers: {"X-Karly-Key": KEY}, body})).json(); } catch { return {ok: false, message: "파일을 읽지 못했어요. 다시 해 주세요."}; } };
  // 파일의 사진은 남이 만든 것: 앱이 틀을 본 뒤, 여기서 다시 그려서 그린 것만 보여 주고 저장함
  async function redrawn(src) {
    const im = await new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; }), c = el("canvas", {width: im.naturalWidth, height: im.naturalHeight}), g = c.getContext("2d"); g.fillStyle = "#0e0e12"; g.fillRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0);
    let blob = null; for (const q of [.92, .86, .7, .5, .3]) { blob = await new Promise((ok) => c.toBlob(ok, "image/jpeg", q)); if (blob && blob.size < 1900000) break; } if (!blob) throw new Error("그리지 못함"); return {blob, shade: shadeFor(brightOf(im))};
  }
  async function take_file(file) {
    const n = ++asked; if ($("tg-modal").hidden) open(); asked = n; $("tg-code").value = ""; const no = (message) => { if (n === asked) reading({file: true, message}); };
    if (!file || file.size > 3e6 || !file.size) return no("테마 파일이 아니에요. 이름이 .marutheme로 끝나는 파일을 골라 주세요."); $("tg-why").textContent = "읽고 있어요."; const r = await send("/theme-read", file); if (n !== asked) return; if (!r.ok) return no(r.message);
    try { const d = await redrawn(r.pic), src = await new Promise((ok, bad) => { const f = new FileReader(); f.onload = () => ok(f.result); f.onerror = bad; f.readAsDataURL(d.blob); }); if (n !== asked) return; r.look.shade = d.shade; reading({...r, ...d, src}); $("tg-use").focus(); } catch { no("파일 속의 사진을 열지 못했어요. 친구에게 다시 받아 주세요."); }
  }
  async function take(on) {
    if (!got || busy) return; busy = true; let r; try { r = got.blob ? await send(`/theme-add?t=${encodeURIComponent(got.t)}&shade=${got.shade.toFixed(2)}&use=${on ? 1 : 0}`, got.blob) : await call("theme_add", {code: $("tg-code").value, use: on}); } finally { busy = false; }
    if (!r.ok && !r.saved) { $("tg-what").textContent = r.message; return; } hide("tg-modal"); if (r.saved) toast(`저장은 했는데 쓰지 못했어요. ${r.message}`); else if (on) worn(r.name); else toast(`${r.name} 테마로 저장했어요.`);
  }
  $("tg-file").addEventListener("change", () => { const f = $("tg-file").files[0]; $("tg-file").value = ""; if (f) take_file(f); });
  // 끌어다 놓기: 테마 파일은 어느 화면에 놓아도 받기 창이 열림. 음악은 tools.js가 받음
  const wants = () => S.snap && !S.snap.first && [...document.querySelectorAll(".modal:not([hidden])")].every((m) => m.id === "tg-modal") && !S.ask;
  const drop = {over: () => { if (!wants()) return false; const on = !$("tg-modal").hidden; $("tg-put").classList.toggle("over", on); clearTimeout(drop.t); drop.t = setTimeout(drop.out, 700); return on || S.view === "settings"; }, out: () => $("tg-put").classList.remove("over"),
    got: (l) => { drop.out(); const f = [...l].find((x) => /\.marutheme$/i.test(x.name)), here = !$("tg-modal").hidden; if (!f && !here || !wants()) return false; take_file(f || l[0]); return true; }};
  for (const [id, f] of [["tm-form", (e) => { e.preventDefault(); keep(); }], ["ts-form", (e) => { e.preventDefault(); give(); }], ["tg-form", (e) => { e.preventDefault(); take(true); }]]) $(id).addEventListener("submit", f);
  Object.assign(ACTIONS, {theme_copy: () => { const on = S.snap.settings.theme; share(on && on !== "start" ? on : ""); }, theme_get: open, theme_code: () => share(mine), theme_only_code: () => { hide("ts-modal"); copy(giving, $("ts-in").value.trim()); }, theme_pick: () => $("tg-file").click(), theme_drop: gone, theme_keep_got: () => take(false)});
  return {draw, picture, say, use, copy, edit, share, drop, take_file};
})();
