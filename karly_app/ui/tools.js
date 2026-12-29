"use strict";
// 음악 도구: 내 컴퓨터의 음악 파일을 손봐서 새 파일로 저장. 일은 karly_app/tools.py가 하고 여기는 고르는 화면만.
// 어느 도구든 차례가 같음: 파일 → 고를 것 → 저장할 곳과 큰 버튼. 넣은 파일은 도구들이 같이 씀. 파일 이름과 곡 이름은 textContent로만 넣음.
const TOOLS = (() => {
  const IC = {swap: {x: "M4 8.4h14.4M15 5l3.4 3.4L15 11.8M20 15.6H5.600M9 12.2l-3.4 3.4L9 19"}, cut: {o: "M9.300 17.600a2.700 2.700 0 1 1-5.400 0 2.700 2.700 0 0 1 5.400 0M20.100 17.600a2.700 2.700 0 1 1-5.400 0 2.700 2.700 0 0 1 5.400 0", x: "M8 15.300 16.200 4M16 15.300 7.800 4"}, level: {x: "M5.400 15.400V8.600M9.800 17.600V6.400M14.200 17.600V6.400M18.600 15.400V8.600", d: "M3 12h18"},
    tag: {o: "M4.200 11.400V5.800c0-.9.7-1.600 1.600-1.600h5.600c.4 0 .9.2 1.200.5l7 7a1.700 1.700 0 0 1 0 2.300l-5.600 5.600a1.700 1.700 0 0 1-2.300 0l-7-7a1.700 1.700 0 0 1-.5-1.200z", k: "M10 8.600a1.400 1.400 0 1 1-2.800 0 1.400 1.400 0 0 1 2.800 0"}, speed: {o: "M4.600 17.400a8.700 8.700 0 1 1 14.800 0z", x: "m12 13.400 3.600-4.600", k: "M13.500 13.600a1.500 1.500 0 1 1-3 0 1.500 1.500 0 0 1 3 0"},
    file: {o: "M6.200 5.400c0-1 .8-1.800 1.800-1.800h5.400l4.400 4.400v10.600c0 1-.8 1.800-1.800 1.800H8c-1 0-1.800-.8-1.800-1.800z", d: "M11 16v-4.600l3-.8v4.200", k: "M11.100 16a1.100 1.100 0 1 1-2.200 0 1.100 1.100 0 0 1 2.200 0"}, put: {x: "M12 4v10.400M7.800 10.400 12 14.600l4.200-4.200M4.400 16.400v1.800c0 1 .8 1.800 1.800 1.800h11.600c1 0 1.800-.8 1.800-1.800v-1.800"},
    plus: {x: "M12 5.400v13.200M5.400 12h13.200"}, say: {o: "M20.600 12a8.600 8.600 0 1 1-17.200 0 8.600 8.600 0 0 1 17.200 0", x: "M12 11v5", k: "M12.700 8.100a.7.7 0 1 1-1.400 0 .7.7 0 0 1 1.400 0"}, warn: {o: "M10.500 4.900 3.300 17.400a1.700 1.700 0 0 0 1.500 2.600h14.400a1.700 1.700 0 0 0 1.500-2.600L13.500 4.900a1.700 1.700 0 0 0-3 0z", x: "M12 9.600v4", k: "M12.700 16.600a.7.7 0 1 1-1.400 0 .7.7 0 0 1 1.400 0"},
    play: {k: "M8 5.800v12.400c0 .8.9 1.300 1.600.8l9-6.200a1 1 0 0 0 0-1.600l-9-6.200c-.7-.5-1.600 0-1.600.8z"}, still: {k: "M7.500 7.500h9v9h-9z"}, left: {x: "M14 6.600 8.600 12l5.400 5.400"}, right: {x: "m10 6.600 5.400 5.400-5.400 5.400"}, down: {x: "m6.600 10 5.400 5.400 5.400-5.400"}, check: {x: "m5 12.500 4.500 4.500L19 7.500"}, close: {x: "m7 7 10 10M17 7 7 17"}};
  const NS = "http://www.w3.org/2000/svg", LIST = [["convert", "swap", "형식 바꾸기", "MP3, WAV, OGG, FLAC으로. 여러 개도 한 번에"], ["cut", "cut", "구간 자르기", "벨소리나 디스코드 사운드보드용으로"], ["loud", "level", "소리 크기 맞추기", "곡마다 다른 소리 크기를 똑같이"], ["tag", "tag", "곡 정보 고치기", "제목, 가수, 앨범커버 넣기"], ["speed", "speed", "빠르기, 음높이, 울림", "느리고 울리게, 빠르고 높게"]];
  const NAMES = {mp3: "MP3", wav: "WAV", ogg: "OGG", flac: "FLAC", m4a: "M4A", opus: "OPUS", aiff: "AIFF"}, RAW = ["wav", "flac", "aiff"], PICS = ["jpg", "jpeg", "png", "webp", "bmp", "heic"], BOARD = 5, RING = 30;
  const PRE = [["느리고 울리게", "0.85배, 낮은 음, 긴 울림", .85, 45], ["빠르고 높게", "1.25배, 높은 음", 1.25, 0], ["울림만", "빠르기와 음은 그대로", 1, 30]];
  const DOING = {convert: "바꾸는 중", cut: "자르는 중", loud: "맞추는 중", tag: "저장하는 중", speed: "만드는 중"}, DID = {convert: ["바꿨어요", "못 바꿨어요"], cut: ["잘라서 저장했어요", "못 잘랐어요"], loud: ["맞췄어요", "못 맞췄어요"], tag: ["저장했어요", "저장하지 못했어요"], speed: ["저장했어요", "저장하지 못했어요"]};
  const T = {at: "", id: "", fmt: "mp3", all: false, q: "best", use: "board", ring: "mp3", fade: "1", target: "mid", sp: {speed: .85, semi: 0, linked: true, wet: 45}, cuts: {}, shapes: {}, tags: {}, edits: {}, same: false, more: false, hear: {state: "off"}, spots: {}, asks: new Set(), room: null, key: "", busy: false};
  const go = async (what, args = {}) => { const r = await call("tools_do", {what, ...args}); if (r.ok === false && r.message) toast(r.message, "", null, "tools"); return r; };
  const D = () => S.snap?.tools || {files: [], job: {}, formats: []}, files = () => D().files, good = () => files().filter((f) => !f.error && !f.look), box = () => $("view-tools");
  const ic = (n, c = "") => { const s = document.createElementNS(NS, "svg"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); s.setAttribute("class", `ic ${c}`.trim()); for (const [k, d] of Object.entries(IC[n])) { const g = document.createElementNS(NS, "g"), p = document.createElementNS(NS, "path"); g.setAttribute("class", k); p.setAttribute("d", d); g.append(p); s.append(g); } return s; };
  // 바꾸기를 우다다 누르면 그 자리가 그만두기가 되고, 끝나면 폴더 열기가 됨: 아래 버튼이 바뀐 바로 뒤에 이어진 누름은 새 버튼의 것으로 안 침
  const G = {mode: "", turned: 0, hit: 0}, calm = (fn) => () => { const now = Date.now(), soon_ = G.turned && now - Math.max(G.turned, G.hit) < 500; G.hit = now; if (soon_) return; G.turned = 0; return fn(); };
  const btn = (text, cls, fn, more = {}) => el("button", {type: "button", class: cls, text, onclick: fn, ...more}), secs1 = (x) => `${Math.floor(x / 60)}:${(Math.floor(x * 10 + .001) / 10 % 60).toFixed(1).padStart(4, "0")}`;
  const one = () => good().find((f) => f.id === T.id) || good()[0] || null;                 // 한 파일만 다루는 도구의 그 파일
  const tool = () => { const j = D().job; return T.at && j?.state === "run" ? j.tool : T.at; };

  // ---- 조각들
  const head = (t, lead) => [el("div", {class: "tk-head"}, el("button", {type: "button", class: "tk-back", "aria-label": "도구로 돌아가기", title: "도구로 돌아가기", "data-fk": "back", onclick: () => open("")}, ic("left")), el("h2", {text: t})), lead ? el("p", {class: "tk-lead", text: lead}) : null];
  const cover = (f) => { const c = el("span", {class: "tk-c"}), src = imgSrc(f.cover); if (src) { const i = el("img", {src, alt: ""}); i.onerror = () => c.replaceChildren(ic("file")); c.append(i); } else c.append(ic("file")); return c; };
  const about = (f) => [f.artist, f.fmt, f.ms ? fmt(f.ms) : "", f.bytes ? sizeText(f.bytes) : ""].filter(Boolean).join(" · ");
  function row(f, right, {sub, bad, out = true} = {}) {
    return el("li", {class: f.state === "wait" ? "wait" : ""}, cover(f), el("span", {class: "tk-n"}, el("b", {text: f.name, title: f.name}), el("small", {class: f.error || bad ? "bad" : "", text: f.look ? "읽는 중…" : f.error || sub || about(f)})), right || null,
      out ? el("button", {type: "button", class: "tk-x", "aria-label": `${f.name} 빼기`, title: "빼기", "data-fk": `x|${f.id}`, onclick: () => { delete T.edits[f.id]; go("drop", {id: f.id}); }}, ic("close")) : null);
  }
  const list = (rows) => el("ul", {class: "tk-files"}, ...rows), more = (text = "파일 더 넣기") => el("button", {type: "button", class: "tk-more", "data-fk": "more", onclick: pick}, ic("plus"), el("span", {text}));
  const seg = (rows, on, set, extra) => el("div", {class: "seg", role: "group"}, ...rows.map(([v, t]) => btn(t, v === on ? "on" : "", () => { set(v); paint(); }, {"aria-pressed": String(v === on), "data-fk": `s|${v}`})), extra || null);
  const part = (label, small, body) => el("div", {class: "tk-set"}, el("div", {class: "set-label"}, el("span", {text: label}), small ? el("small", {text: small}) : null), body);
  const say = (bold, text, right, bad) => el("p", {class: `tk-say ${bad === true ? "bad" : bad || ""}`}, ic(bad ? "warn" : "say"), el("span", {}, bold ? el("b", {text: bold}) : null, text ? ` ${text}` : ""), right || null);
  const put = () => el("div", {class: "tk-drop"}, ic("put"), el("div", {}, el("b", {text: "음악 파일을 여기로 끌어다 놓으세요"}), el("small", {text: "여러 개나 폴더째로도 돼요"})), btn("파일 고르기", "btn", pick, {"data-fk": "pick"}));
  const line = (p) => el("div", {class: "tk-tr"}, el("i", {style: `width:${p}%`}));
  function foot(label, can, {hear = false, tail = ""} = {}) {
    const on = T.hear.state !== "off", full = T.room && !T.room.room, bar = el("div", {class: "tk-foot"}, el("div", {class: "where"}, "저장할 곳: ", el("b", {text: D().where || ""}), " ", btn("바꾸기", "tk-link", place, {"data-fk": "place"})));
    if (hear) bar.append(el("button", {type: "button", class: "btn tk-hear", "data-fk": "hear", disabled: can ? null : "", onclick: calm(() => hearing(T.asking ? !T.want.on : T.hear.state === "off"))}, ic(on ? "still" : "play"), el("span", {text: on ? "그만 듣기" : "들어 보기"})));
    bar.append(btn(label, "btn", calm(start), {"data-fk": "go", disabled: can && !full && !T.busy ? null : ""}));
    return [full ? say("저장할 곳이 모자라요.", `${sizeText(T.room.need)}쯤 필요한데 ${sizeText(T.room.free)} 남았어요. 다른 곳에 저장해 보세요.${tail}`, null, "bad full") : null, bar];
  }
  // 한 파일만 다루는 도구: 여러 개를 넣었으면 넘겨 가며 고름
  function chosen(f, right) {
    const all = good(), i = all.indexOf(f), step = (d) => { T.id = all[(i + d + all.length) % all.length].id; T.hear.state !== "off" && hearing(false); paint(); };
    const turn = all.length > 1 ? el("span", {class: "tk-turn"}, el("button", {type: "button", "aria-label": "앞 파일", title: "앞 파일", "data-fk": "prev", onclick: () => step(-1)}, ic("left")), el("span", {text: `${i + 1} / ${all.length}`}), el("button", {type: "button", "aria-label": "다음 파일", title: "다음 파일", "data-fk": "next", onclick: () => step(1)}, ic("right"))) : null;
    return [list([...files().filter((x) => x.error).map((x) => row(x)), row(f, right || turn ? el("span", {class: "tk-side"}, right || null, turn) : null)])];
  }

  // ---- 도구마다
  const V = {
    "": () => {
      const n = files().length, j = D().job, runs = j?.state === "run";
      return [el("h2", {text: "도구"}), el("p", {class: "tk-lead", text: "내 컴퓨터에 있는 음악 파일을 손봐요. 원래 파일은 그대로 두고 새 파일로 저장해요."}),
        runs ? null : n ? el("div", {class: "tk-drop"}, ic("file"), el("div", {}, el("b", {text: n > 1 ? `파일 ${n}개를 넣었어요` : files()[0].name}), el("small", {text: "아래에서 할 일을 고르세요"})), btn("비우기", "btn ghost", () => { T.edits = {}; go("drop"); }, {"data-fk": "empty"}), btn("더 넣기", "btn", pick, {"data-fk": "pick"}))
          : el("div", {class: "tk-drop"}, ic("put"), el("div", {}, el("b", {text: "음악 파일을 여기로 끌어다 놓으세요"}), el("small", {text: "먼저 넣고 도구를 골라도 되고, 도구부터 골라도 돼요"})), btn("파일 고르기", "btn", pick, {"data-fk": "pick"})),
        el("div", {class: "tk-rows"}, ...LIST.map(([v, i, t, s]) => el("button", {type: "button", class: "tk-row", "data-fk": `t|${v}`, onclick: () => open(v)}, ic(i), el("span", {}, el("b", {text: t}), el("small", {class: runs && j.tool === v ? "tk-now" : "", text: runs && j.tool === v ? `${DOING[v]} ${j.pct}%` : s})), ic("right", "go"))))];
    },
    convert: () => {
      const all = D().formats || [], first = ["mp3", "wav", "ogg", "flac"].filter((f) => all.includes(f)), rest = all.filter((f) => !first.includes(f)); if (all.length && !all.includes(T.fmt)) T.fmt = all[0]; const open_ = T.all || rest.includes(T.fmt);
      const F = good(), does = F.filter((f) => f.same !== T.fmt), raw = RAW.includes(T.fmt), worse = raw && does.some((f) => f.lossy);
      return [...head("형식 바꾸기"), files().length ? list(files().map((f) => row(f, f.error || f.look || f.same === T.fmt ? null : el("span", {class: "tk-to"}, "→ ", el("em", {text: NAMES[T.fmt]})), {sub: f.same === T.fmt ? `이미 ${NAMES[T.fmt]}${T.fmt === "flac" ? "이" : ""}라서 건너뛰어요` : ""}))) : put(), files().length ? more() : null,
        part("바꿀 형식", "", seg((open_ ? [...first, ...rest] : first).map((f) => [f, NAMES[f]]), T.fmt, (v) => { T.fmt = v; }, !open_ && rest.length ? btn("다른 형식", "plain", () => { T.all = true; paint(); }, {"data-fk": "all"}) : null)),
        raw ? null : part("음질", "높을수록 파일이 커져요", seg([["best", "좋게"], ["mid", "보통"], ["small", "작게"]], T.q, (v) => { T.q = v; })),
        worse ? say(`${NAMES[T.fmt]}${T.fmt === "flac" ? "으" : ""}로 바꿔도 음질이 더 좋아지지는 않아요.`, `원래 파일의 소리 그대로이고 크기만 커져요.${T.fmt === "wav" ? " 앨범커버도 WAV에는 안 들어가요." : ""}`) : raw && T.fmt === "wav" && does.some((f) => f.pic) ? say("", "앨범커버는 WAV에 안 들어가요.") : null,
        ...foot(does.length > 1 ? `${does.length}개 바꾸기` : "바꾸기", does.length, {tail: raw ? " MP3로 바꾸면 훨씬 작아요." : ""})];
    },
    cut: () => {
      const f = one(); if (!f) return [...head("구간 자르기"), ...files().length ? [list(files().map((x) => row(x)))] : [], put()];
      const c = cutOf(f), m4r = (D().formats || []).includes("m4a"), body = [];
      if (c) {
        const n = c.b - c.a, bytes = T.use === "free" ? 0 : n * (T.use === "ring" && T.ring === "m4r" ? 32000 : 40000), tm = (k, t) => el("span", {class: "tk-tm"}, el("small", {text: t}), el("button", {type: "button", "aria-label": `${t}을 0.1초 앞으로`, title: "0.1초 앞으로 (Shift는 1초)", "data-fk": `${k}-`, onclick: (e) => nudge(k, e.shiftKey ? -1 : -.1)}, "‹"), el("b", {"data-t": k, text: secs1(c[k])}), el("button", {type: "button", "aria-label": `${t}을 0.1초 뒤로`, title: "0.1초 뒤로 (Shift는 1초)", "data-fk": `${k}+`, onclick: (e) => nudge(k, e.shiftKey ? 1 : .1)}, "›"));
        body.push(waves(f, c), el("div", {class: "tk-times"}, tm("a", "처음"), tm("b", "끝"), el("span", {class: "tk-len"}, el("b", {"data-t": "n", text: `${n.toFixed(1)}초`}), el("span", {"data-t": "s", text: bytes ? ` · ${sizeText(bytes)}` : ""}))));
      } else body.push(el("p", {class: "tk-lead", text: T.shapes[f.id] === null ? "파일을 읽지 못했어요." : "소리의 모양을 그리는 중…"}));
      return [...head("구간 자르기"), ...chosen(f), part("어디에 쓸 거예요?", "", seg([["board", "사운드보드"], ["ring", "벨소리"], ["free", "길이 자유"]], T.use, (v) => { T.use = v; fitCut(f, true); })), ...body,
        T.use === "board" ? el("p", {class: "tk-say"}, ic("say"), el("span", {}, "디스코드가 받는 크기에 맞춰 ", el("b", {text: "5초까지, MP3"}), "로 저장해요. 저장한 파일을 디스코드의 사운드보드에 올리면 돼요.")) : null,
        T.use === "ring" ? part("어느 폰에 넣을 거예요?", "", seg([["mp3", "안드로이드 (MP3)"], ...(m4r ? [["m4r", "아이폰 (M4R)"]] : [])], T.ring, (v) => { T.ring = v; })) : null,
        T.use === "ring" ? part("처음과 끝을 부드럽게", "", seg([["0", "없음"], ["1", "짧게"], ["2", "길게"]], T.fade, (v) => { T.fade = v; again(); })) : null, ...foot("잘라서 저장", !!c, {hear: true})];
    },
    loud: () => {
      const F = files(), at = (v) => Math.max(2, Math.min(100, (v + 36) / 31 * 100)), mark = at({low: -18, mid: -14, high: -11}[T.target]), can = good().filter((f) => f.lufs !== null);
      return [...head("소리 크기 맞추기", "파일마다 크기를 재서 같은 크기로 맞춰요. 곡 안의 크고 작은 흐름은 거의 그대로예요."), F.length ? el("div", {class: "tk-key"}, el("span", {text: "지금"}), el("span", {text: "맞춘 뒤"})) : null,
        F.length ? list(F.map((f) => { const r = f.reach?.[T.target], d = r ? r[0] - f.lufs : 0; return row(f, r ? el("span", {class: "tk-lv", role: "img", "aria-label": `지금 ${f.lufs}, 맞춘 뒤 ${r[0]} LUFS`}, el("i", {class: "a", style: `width:${at(f.lufs)}%`}), el("i", {class: "b", style: `width:${at(r[0])}%`}), el("s", {style: `left:${mark}%`})) : null, {bad: f.lufs === null, sub: f.lufs === undefined ? "크기를 재는 중…" : f.lufs === null ? "소리가 거의 없어서 건너뛰어요" : r[1] ? "많이 작아서 여기까지만 키워요" : Math.abs(d) < .3 ? "이미 이 크기예요" : d < 0 ? "소리를 줄여요" : "소리를 키워요"}); })) : put(), F.length ? more() : null,
        part("맞출 크기", "", seg([["low", "조용하게"], ["mid", "보통"], ["high", "크게"]], T.target, (v) => { T.target = v; })), ...foot(can.length > 1 ? `${can.length}개 맞추기` : "맞추기", can.length)];
    },
    tag: () => {
      const f = one(); if (!f) return [...head("곡 정보 고치기", "글과 그림만 바꿔요. 소리는 하나도 안 바뀌어요."), ...files().length ? [list(files().map((x) => row(x)))] : [], put()];
      const g = T.tags[f.id], all = good(), n = Object.keys(edits()).length, lead = g?.to ? `이 형식에는 글을 못 넣어서 ${g.to}${g.to === "FLAC" ? "으" : ""}로 저장해요.` : "글과 그림만 바꿔요. 소리는 하나도 안 바뀌어요."; if (!g) return [...head("곡 정보 고치기", lead), ...chosen(f)];
      const e = T.edits[f.id] || {}, val = (k) => e.tags?.[k] ?? g.tags[k] ?? "", field = (k, t, area) => el("label", {}, t, el(area ? "textarea" : "input", {type: area ? null : "text", rows: area ? "5" : null, "data-fk": `f|${k}`, "data-v": val(k), autocomplete: "off", spellcheck: "false", maxlength: area ? "20000" : "300", oninput: (ev) => { edit(f, k, ev.target.value); }}));
      const src = e.cover === "none" ? null : imgSrc(e.cover || g.cover), pic = el("div", {class: "pic"}, src ? el("img", {src, alt: "앨범커버"}) : ic("file")), fixed = Object.entries(g.fixed || {}).filter(([k, v]) => val(k) !== v);
      return [...head("곡 정보 고치기", lead), all.length > 1 || files().length > 1 ? chosen(f) : null,
        el("div", {class: "tk-info"}, el("div", {class: "tk-cv"}, el("i", {class: "pk", "aria-hidden": "true"}), pic, g.pics ? el("p", {}, btn("그림 고르기", "tk-link", art, {"data-fk": "art"}), src ? btn("빼기", "tk-link", () => { cov(f, "none"); }, {"data-fk": "noart"}) : null) : el("p", {}, el("small", {text: "WAV에는 커버를 못 넣어요. FLAC으로 바꾸면 넣을 수 있어요."}))), el("div", {class: "tk-fl"}, field("title", "제목"), field("artist", "가수"), field("album", "앨범"))),
        fixed.length ? say("글자가 깨져 있어요.", `고치면 ${fixed.map(([, v]) => `"${v.length > 40 ? v.slice(0, 40) + "…" : v}"`).join(", ")}${fixed.length ? "가 돼요." : ""}`, btn("고치기", "btn", () => { for (const [k, v] of Object.entries(g.fixed)) edit(f, k, v, true); T.key = ""; paint(); }, {"data-fk": "mend"})) : null,
        g.words ? el("button", {type: "button", class: `tk-more tk-fold ${T.more ? "on" : ""}`, "aria-expanded": String(T.more), "data-fk": "fold", onclick: () => { T.more = !T.more; paint(); }}, ic("down"), el("span", {text: "연도, 곡 번호, 장르, 가사"})) : null, g.words && T.more ? el("div", {class: "tk-fl tk-extra"}, el("div", {class: "tk-three"}, field("date", "연도"), field("track", "곡 번호"), field("genre", "장르")), field("lyrics", "가사", true)) : null,
        all.length > 1 ? el("label", {class: "switch tk-sw"}, el("span", {}, el("b", {text: "가수, 앨범, 커버를 모두 같게"}), el("small", {text: `이 곡에 적은 것을 ${all.length}개에 다 넣어요. 제목은 그대로예요`})), box1(T.same, (v) => { T.same = v; paint(); }, "same")) : null, ...foot(n > 1 ? `${n}개 저장` : "새 파일로 저장", n)];
    },
    speed: () => {
      const f = one(); if (!f) return [...head("빠르기, 음높이, 울림"), ...files().length ? [list(files().map((x) => row(x)))] : [], put()];
      const p = T.sp, ms = f.ms / p.speed + (p.wet ? 2400 : 0), on = PRE.findIndex(([, , s, w]) => p.linked && p.speed === s && p.wet === w), changed = p.speed !== 1 || p.wet || !p.linked && p.semi;
      const bar = (k, t, min, max, step, show) => { const out = el("span", {text: show(p[k])}), r = el("input", {type: "range", min, max, step, "aria-label": t, "aria-valuetext": show(p[k]), "data-fk": `r|${k}`, "data-v": p[k], style: `--p:${(p[k] - min) / (max - min)}`}); r.addEventListener("input", () => { p[k] = Number(r.value); r.style.setProperty("--p", (p[k] - min) / (max - min)); out.textContent = show(p[k]); r.setAttribute("aria-valuetext", show(p[k])); }); r.addEventListener("change", () => { paint(); again(); }); return el("div", {class: "tk-sl"}, el("b", {text: t}), r, out); };
      return [...head("빠르기, 음높이, 울림"), ...chosen(f, el("span", {class: "tk-to"}, `${fmt(f.ms)} → `, el("em", {text: fmt(ms)}))),
        el("div", {class: "tk-pre", role: "group", "aria-label": "골라 쓰기"}, ...PRE.map(([t, s, sp, wet], i) => el("button", {type: "button", class: i === on ? "on" : "", "aria-pressed": String(i === on), "data-fk": `p|${i}`, onclick: () => { Object.assign(p, {speed: sp, wet, semi: 0, linked: true}); paint(); again(); }}, el("b", {text: t}), el("small", {text: s})))),
        bar("speed", "빠르기", .5, 2, .05, (v) => `${+v.toFixed(2)}배`), p.linked ? null : bar("semi", "음높이", -12, 12, 1, (v) => v ? `반음 ${Math.abs(v)}개 ${v > 0 ? "위" : "아래"}` : "그대로"), bar("wet", "울림", 0, 100, 5, (v) => v ? `${v}%` : "없음"),
        el("label", {class: "switch tk-sw"}, el("span", {}, el("b", {text: "빠르기를 따라 음도 바꾸기"}), el("small", {text: "끄면 음높이를 따로 정할 수 있어요"})), box1(p.linked, (v) => { p.linked = v; paint(); again(); }, "linked")), ...foot("새 파일로 저장", !!changed, {hear: true})];
    },
  };
  const box1 = (on, set, fk) => { const c = el("input", {type: "checkbox", "data-fk": `c|${fk}`}); c.checked = on; c.addEventListener("change", () => set(c.checked)); return c; };
  // 하는 중과 다 된 뒤: 어느 도구든 같은 모양
  function running(j) {
    const F = files().filter((f) => f.state);
    return [...head(LIST.find((x) => x[0] === j.tool)[2]), el("div", {class: "tk-all"}, el("p", {}, el("b", {"data-t": "job", text: j.of > 1 ? `${j.of}개 중 ${Math.max(1, j.n)}번째 ${DOING[j.tool]}` : DOING[j.tool]}), el("span", {"data-t": "pct", text: `${j.pct}%`})), line(j.pct)),
      list(F.map((f) => row(f, f.state === "run" ? el("div", {class: "tk-tr", "data-f": f.id}, el("i", {style: `width:${f.pct || 0}%`})) : f.state === "wait" ? el("span", {class: "tk-to", text: "기다리는 중"}) : f.state === "bad" ? el("span", {class: "tk-ok no"}, ic("warn")) : el("span", {class: "tk-ok"}, ic("check")), {out: false, bad: f.state === "bad", sub: f.state === "bad" ? f.note : ""}))),
      el("p", {class: "tk-lead", text: "다른 화면으로 가도 계속해요. 음악도 그대로 나와요."}), el("div", {class: "tk-foot"}, el("div", {class: "where"}), btn("그만두기", "btn tk-hear", calm(() => go("stop")), {"data-fk": "stop"}))];
  }
  function finished(j) {
    const F = files().filter((f) => f.state), ok = F.filter((f) => f.state === "ok"), bad = F.filter((f) => f.state === "bad"), [did, not] = DID[j.tool], n = (l) => F.length > 1 ? `${l.length}개를 ` : "";
    const text = j.state === "stopped" ? `그만뒀어요.${ok.length ? ` 다 된 ${ok.length}개는 저장돼 있어요.` : ""}` : [ok.length ? `${n(ok)}${did}.` : "", bad.length ? `${n(bad)}${not}.` : ""].filter(Boolean).join(" ");
    return [...head(LIST.find((x) => x[0] === j.tool)[2]), el("p", {class: "tk-lead tk-did", text}),
      list(F.map((f) => row(f, f.state === "skip" ? null : el("span", {class: `tk-ok ${f.state === "bad" ? "no" : ""}`}, ic(f.state === "bad" ? "warn" : "check")), {out: false, bad: f.state === "bad" || !!f.note, sub: f.state === "bad" ? f.note : f.state === "skip" ? `이미 ${f.fmt}${f.fmt === "FLAC" ? "이" : ""}라서 그대로 뒀어요` : [f.out, sizeText(f.out_bytes), f.note].filter(Boolean).join(" · ")}))),
      el("p", {class: "tk-lead", text: "원래 파일은 그대로 있어요. 같은 이름이 있으면 뒤에 (2)를 붙여요."}), btn("이 파일로 더 하기", "tk-link tk-again", () => go("again"), {"data-fk": "again"}),
      el("div", {class: "tk-foot"}, el("div", {class: "where"}, "저장한 곳: ", el("b", {text: D().where})), ok.length ? btn(T.queued ? "대기열에 넣었어요" : "대기열에 넣기", "btn tk-hear", calm(async () => { if (T.queued) return; T.queued = true; const r = await go("queue"); if (r.ok) toast(r.message); T.queued = r.ok; paint(); }), {"data-fk": "queue", disabled: T.queued ? "" : null}) : null, btn("폴더 열기", "btn", calm(() => mashed("tools_show", 1200) ? 0 : go("show")), {"data-fk": "show"}))];
  }

  // ---- 자르기: 위는 크게 본 파형과 손잡이, 아래는 곡 전체
  const limit = () => ({board: BOARD, ring: RING}[T.use] || Infinity);
  function cutOf(f) { const sh = T.shapes[f.id]; if (!sh) return null; if (!T.cuts[f.id]) { const s = sh.seconds, a = s > 20 ? Math.round(s * .25 * 10) / 10 : 0; T.cuts[f.id] = {a, b: Math.min(s, a + Math.min(limit(), T.use === "free" ? s / 2 : Infinity)), s}; fitCut(f); } return T.cuts[f.id]; }
  function fitCut(f, use) {                                   // 길이의 끝을 지키고, 고른 곳이 알맞게 보이도록 위쪽의 자리를 다시 잡음
    const c = T.cuts[f.id]; if (!c) return; const most = limit(); if (c.b - c.a > most) c.b = c.a + most; else if (use && most < Infinity && c.b - c.a < most) c.b = Math.min(c.s, c.a + most);
    const n = c.b - c.a, w = Math.min(c.s, Math.max(Math.min(8, c.s), n * (T.use === "free" ? 1.8 : 4))); c.v0 = Math.max(0, Math.min(c.s - w, (c.a + c.b) / 2 - w / 2)); c.v1 = c.v0 + w;
  }
  function nudge(k, d) {
    const f = one(), c = f && T.cuts[f.id]; if (!c) return; const r = (x) => Math.round(x * 10) / 10, most = limit();
    if (k === "a") { c.a = Math.max(0, Math.min(c.b - .1, r(c.a + d))); if (c.b - c.a > most) c.b = c.a + most; } else { c.b = Math.min(c.s, Math.max(c.a + .1, d > 0 ? Math.min(c.s, r(c.b + d)) : r(c.b + d))); if (c.b - c.a > most) c.a = c.b - most; }
    if (c.a < c.v0 || c.b > c.v1 || (c.b - c.a) / (c.v1 - c.v0) > .9) fitCut(f); wave(c); again();
  }
  function bars(sh, from, to, n) { const out = [], step = sh.step; for (let i = 0; i < n; i++) { const x = from + (to - from) * i / n, y = from + (to - from) * (i + 1) / n; let m = 0; for (let k = Math.floor(x / step), e = Math.max(k + 1, Math.ceil(y / step)); k < e; k++) m = Math.max(m, sh.peaks[k] || 0); out.push(m / 255); } return out; }
  const N = 150, M = 200, rects = (n, cls) => { const s = document.createElementNS(NS, "svg"); s.setAttribute("viewBox", `0 0 ${n * 4} 100`); s.setAttribute("preserveAspectRatio", "none"); s.setAttribute("class", cls); s.setAttribute("aria-hidden", "true"); for (let i = 0; i < n; i++) { const r = document.createElementNS(NS, "rect"); r.setAttribute("x", i * 4); r.setAttribute("width", 2.6); r.setAttribute("rx", 1.3); s.append(r); } return s; };
  function waves(f, c) {
    const grip = (k, t) => { const h = el("span", {class: "tk-h", role: "slider", tabindex: "0", "aria-label": t, "aria-valuemin": "0", "aria-valuemax": String(Math.round(c.s)), "data-h": k, "data-fk": `h|${k}`}); h.addEventListener("keydown", (e) => { const d = {ArrowLeft: -.1, ArrowDown: -.1, ArrowRight: .1, ArrowUp: .1}[e.key]; if (!d) return; e.preventDefault(); e.stopPropagation(); nudge(k, e.shiftKey ? d * 10 : d); }); return h; };
    const big = el("div", {class: "tk-wave", id: "tk-wave"}, rects(N, "w"), el("div", {class: "tk-sel"}), grip("a", "처음"), grip("b", "끝"), el("i", {class: "tk-pin", hidden: ""})), map = el("div", {class: "tk-map", id: "tk-map", title: "누르면 그 자리로 가요"}, rects(M, "m"), el("i"));
    bars(T.shapes[f.id], 0, c.s, M).forEach((v, i) => tall(map.firstChild.children[i], v));
    big.addEventListener("pointerdown", (e) => { if (e.button) return; const r = big.getBoundingClientRect(), t = (x) => c.v0 + (c.v1 - c.v0) * Math.max(0, Math.min(1, (x - r.left) / r.width)), at = t(e.clientX), near = 12 / r.width * (c.v1 - c.v0), k = e.target.dataset?.h || (Math.abs(at - c.a) < near ? "a" : Math.abs(at - c.b) < near ? "b" : at > c.a && at < c.b ? "all" : ""), n = c.b - c.a, off = at - c.a, most = limit(); e.preventDefault(); big.setPointerCapture?.(e.pointerId);
      const move = (x) => { const v = t(x); if (k === "a") { c.a = Math.max(0, Math.min(c.b - .1, v)); if (c.b - c.a > most) c.b = c.a + most; } else if (k === "b") { c.b = Math.min(c.s, Math.max(c.a + .1, v)); if (c.b - c.a > most) c.a = c.b - most; } else { c.a = Math.max(0, Math.min(c.s - n, v - (k ? off : n / 2))); c.b = c.a + n; } wave(c); };
      if (!k) move(e.clientX); const mv = (ev) => move(ev.clientX), up = () => { big.removeEventListener("pointermove", mv); big.removeEventListener("pointerup", up); big.removeEventListener("pointercancel", up); c.a = Math.round(c.a * 10) / 10; c.b = Math.min(c.s, Math.round(c.b * 10) / 10); if (c.a < c.v0 + (c.v1 - c.v0) * .04 || c.b > c.v1 - (c.v1 - c.v0) * .04 || (c.b - c.a) / (c.v1 - c.v0) < .08 || (c.b - c.a) / (c.v1 - c.v0) > .85) fitCut(f); wave(c); again(); };
      big.addEventListener("pointermove", mv); big.addEventListener("pointerup", up); big.addEventListener("pointercancel", up); });
    map.addEventListener("pointerdown", (e) => { const r = map.getBoundingClientRect(), n = c.b - c.a, mv = (x) => { c.a = Math.round(Math.max(0, Math.min(c.s - n, c.s * (x - r.left) / r.width - n / 2)) * 10) / 10; c.b = Math.min(c.s, c.a + n); fitCut(f); wave(c); }, on = (ev) => mv(ev.clientX), up = () => { map.removeEventListener("pointermove", on); map.removeEventListener("pointerup", up); map.removeEventListener("pointercancel", up); again(); }; e.preventDefault(); map.setPointerCapture?.(e.pointerId); mv(e.clientX); map.addEventListener("pointermove", on); map.addEventListener("pointerup", up); map.addEventListener("pointercancel", up); });
    const all = el("div", {class: "tk-cut"}, big, map, el("div", {class: "tk-t"}, el("span", {text: "0:00"}), el("span", {text: fmt(c.s * 1000)}))); wave(c, all, f); return all;
  }
  const tall = (r, v) => { const h = Math.max(3, v * 96); r.setAttribute("y", 50 - h / 2); r.setAttribute("height", h); };
  function wave(c, all = box().querySelector(".tk-cut"), f = one()) {
    if (!all) return; const [big, map] = all.children, [svg, sel, a, b] = big.children, w = c.v1 - c.v0, pc = (x) => (x - c.v0) / w * 100, key = `${f.id}|${c.v0}|${c.v1}`;
    if (big.dataset.key !== key) { big.dataset.key = key; bars(T.shapes[f.id], c.v0, c.v1, N).forEach((v, i) => tall(svg.children[i], v)); }
    [...svg.children].forEach((r, i) => { const x = c.v0 + w * (i + .5) / N; r.setAttribute("class", x >= c.a && x < c.b ? "in" : "off"); }); [...map.firstChild.children].forEach((r, i) => { const x = c.s * (i + .5) / M; r.setAttribute("class", x >= c.a && x < c.b ? "in" : "off"); });
    sel.style.left = `${pc(c.a)}%`; sel.style.width = `${pc(c.b) - pc(c.a)}%`; a.style.left = `${pc(c.a)}%`; b.style.left = `${pc(c.b)}%`; for (const [h, v] of [[a, c.a], [b, c.b]]) { h.setAttribute("aria-valuenow", v.toFixed(1)); h.setAttribute("aria-valuetext", secs1(v)); }
    map.lastChild.style.left = `${c.v0 / c.s * 100}%`; map.lastChild.style.width = `${w / c.s * 100}%`; const n = c.b - c.a, put = (k, t) => { const x = box().querySelector(`[data-t="${k}"]`); if (x) x.textContent = t; };
    put("a", secs1(c.a)); put("b", secs1(c.b)); put("n", `${n.toFixed(1)}초`); if (T.use !== "free") put("s", ` · ${sizeText(n * (T.use === "ring" && T.ring === "m4r" ? 32000 : 40000))}`);
  }

  // ---- 곡 정보
  function edit(f, k, v, quiet) { const g = T.tags[f.id], e = T.edits[f.id] ||= {tags: {}}; e.tags ||= {}; if (v === (g?.tags[k] ?? "")) delete e.tags[k]; else e.tags[k] = v; tidy(f); if (!quiet) { const b = box().querySelector('[data-fk="go"]'), n = Object.keys(edits()).length; if (b) { b.disabled = !n || T.busy || !!T.room && !T.room.room; b.textContent = n > 1 ? `${n}개 저장` : "새 파일로 저장"; } } }
  const tidy = (f) => { const e = T.edits[f.id]; if (e && !e.cover && !Object.keys(e.tags || {}).length) delete T.edits[f.id]; };
  function cov(f, v) { const e = T.edits[f.id] ||= {tags: {}}; e.cover = v === "none" && !T.tags[f.id]?.cover ? "" : v; tidy(f); paint(); }
  // 저장할 것: 고친 파일만. '모두 같게'면 이 곡의 가수, 앨범, 커버를 나머지에도
  function edits() {
    const out = {}, all = good(), f = one(); for (const x of all) if (T.edits[x.id]) out[x.id] = {tags: {...T.edits[x.id].tags}, cover: T.edits[x.id].cover || ""};
    if (T.same && all.length > 1 && f && T.tags[f.id]) { const g = T.tags[f.id], e = T.edits[f.id] || {}, both = Object.fromEntries(["artist", "album"].map((k) => [k, e.tags?.[k] ?? g.tags[k] ?? ""])), c = e.cover || g.cover || ""; for (const x of all) out[x.id] = {tags: {...out[x.id]?.tags, ...both}, cover: x === f ? e.cover || "" : c}; }
    return out;
  }
  // 파일 고르는 창은 하나만: 창이 뜨기 전에 여러 번 눌러도
  const choose = async (what) => { if (T.picking) return {}; T.picking = true; try { return await call("pick", {what}); } finally { T.picking = false; } };
  async function art() { const f = one(), r = await choose("picture"); if (r.unsupported) return toast("이 창에서는 파일을 고를 수 없어요."); if (r.paths?.[0]) await useArt(f, r.paths[0]); }
  async function useArt(f, path) { const r = await go("picked", {path}); if (r.ok) cov(f, r.cover); }

  // ---- 하기
  const opts = () => { const f = one(); if (T.at === "convert") return {fmt: T.fmt, q: T.q}; if (T.at === "loud") return {target: T.target}; if (T.at === "tag") return {edits: edits()}; if (!f) return {}; if (T.at === "speed") return {id: f.id, ...T.sp, wet: T.sp.wet / 100}; const c = cutOf(f); return {id: f.id, use: T.use, ring: T.ring, fade: T.fade, a: c?.a, b: c?.b}; };
  async function start() { if (T.busy) return; T.busy = true; paint(); const r = await go("run", {tool: T.at, opts: opts()}); T.busy = false; T.key = ""; paint(); if (r.ok) top(); }
  async function pick() { const r = await choose("tools"); if (r.unsupported) return toast("이 창에서는 파일을 고를 수 없어요."); if (r.paths?.length) await add(r.paths); }
  async function add(paths) { const r = await go("add", {files: paths}); if (r.ok) { if (r.message) toast(r.message); if (r.ids?.length) T.id = good().some((f) => f.id === r.ids[0]) ? r.ids[0] : T.id; T.key = ""; paint(); } return r; }
  async function place() { const r = await choose("folder"); if (r.unsupported) return toast("이 창에서는 폴더를 고를 수 없어요."); if (r.paths?.[0]) go("place", {path: r.paths[0]}); }
  function open(v) { if (T.hear.state !== "off") hearing(false); const j = D().job; if (["done", "stopped"].includes(j?.state) && (v !== j.tool || T.at === j.tool)) go("again"); T.at = v; T.key = ""; T.room = null; paint(); top(); }
  // 그 도구를 여는 데 필요한 것을 받아 옴: 파형, 곡 정보, 소리 크기
  async function load() {
    if (S.view !== "tools" || D().job?.state === "run") return; const f = one(); if (T.at === "loud") return D().loud || !good().some((x) => x.lufs === undefined) ? undefined : void call("tools_do", {what: "measure"}); if (!f) return;
    if (T.at === "cut" && T.shapes[f.id] === undefined) { T.shapes[f.id] = 0; const r = await go("shape", {id: f.id}); T.shapes[f.id] = r.ok ? {peaks: Uint8Array.from(atob(r.peaks), (x) => x.charCodeAt(0)), step: r.step, seconds: r.seconds} : null; paint(); }
    if (T.at === "tag" && T.tags[f.id] === undefined && !T.asks.has(f.id)) { T.asks.add(f.id); const r = await go("tags", {id: f.id}); T.tags[f.id] = r.ok ? r : {tags: {}, fixed: {}, pics: true, words: true}; paint(); }
  }
  async function look() {                                     // 저장할 곳의 자리: 고른 것이 바뀔 때마다 한 번
    const at = tool(); if (!at || D().job?.state || !good().length) { T.room = null; T.asked = ""; return; } const key = JSON.stringify([at, opts(), D().where, good().map((f) => f.id)]); if (T.asked === key) return; T.asked = key; clearTimeout(T.lookT);
    T.lookT = setTimeout(async () => { const r = await call("tools_do", {what: "check", tool: at, opts: opts()}); if (T.asked !== key) return; const was = T.room && !T.room.room; T.room = r.ok ? r : null; if (was !== !!(T.room && !T.room.room)) paint(); }, 250);
  }
  // ---- 들어 보기
  const where = () => { const h = T.hear; return h.state === "on" ? h.a + (h.b - h.a) * Math.min(1, (Date.now() - h.at) / h.ms) : null; };
  async function listen() { const f = one(); if (!f) return; const o = opts(); if (T.at === "speed") { const t = cur(), p = S.snap.player; o.at = where() ?? T.spots[f.id] ?? (t?.kind === "file" && t.title === f.name && !p.at_end ? p.position_ms / 1000 : 0); } T.hear = {...T.hear, state: "load"}; hearBtn(); await go("hear", {tool: T.at, opts: o}); }
  // 듣기와 그만 듣기를 번갈아 빨리 눌러도 부탁은 하나씩 차례로, 마지막에 고른 대로
  async function hearing(on) { T.want = {on}; if (on && T.hear.state === "off") T.hear = {...T.hear, state: "load"}; else if (!on) T.hear = {...T.hear, state: "off"}; hearBtn(); if (T.asking) return; T.asking = true; try { let did; while (did !== T.want) { did = T.want; if (did.on) await listen(); else await go("hush"); } } finally { T.asking = false; } }
  let againT; const again = () => { if (T.hear.state === "off") return; clearTimeout(againT); againT = setTimeout(() => { if (T.hear.state !== "off") hearing(true); }, 250); };       // 듣는 도중에 바꾸면 그 자리에서 바뀐 소리로
  function heard(d) { const spot = where(), f = one(); if (d.state === "off" && spot !== null && f) T.spots[f.id] = spot >= f.ms / 1000 - 2 ? 0 : spot; T.hear = d.state === "on" ? {...d, at: Date.now()} : {...T.hear, state: d.state}; hearBtn(); if (d.state === "on") requestAnimationFrame(pin); }
  function hearBtn() { const b = box().querySelector('[data-fk="hear"]'), on = T.hear.state !== "off"; if (b) b.replaceChildren(ic(on ? "still" : "play"), el("span", {text: on ? "그만 듣기" : "들어 보기"})); if (T.hear.state !== "on") { const p = box().querySelector(".tk-pin"); if (p) p.hidden = true; } }
  function pin() { const p = box().querySelector(".tk-pin"), f = one(), c = f && T.cuts[f.id], x = where(); if (x === null || !p || !c || S.view !== "tools") return; p.hidden = false; p.style.left = `${Math.max(0, Math.min(100, (x - c.v0) / (c.v1 - c.v0) * 100))}%`; requestAnimationFrame(pin); }

  // ---- 그리기. 모양이 바뀔 때만 새로 그리고, 숫자만 바뀌면 그 자리의 숫자만
  // 위(파일과 고를 것)만 굴리고 아래 줄은 그대로 둠. 아래 줄에 바탕을 칠하면 화면에 따라 네모가 비쳐서(0.2.6), 칠하지 않고 위의 글이 아래 줄 앞에서 흐려지며 끝나게 함
  const BODY = el("div", {class: "tk-body"}), top = () => { $("main").scrollTop = BODY.scrollTop = 0; veil(); };
  function halves(all) { const foot = all.at(-1)?.classList.contains("tk-foot") ? all.pop() : null, full = foot && all.at(-1)?.classList.contains("full") ? all.pop() : null; box().classList.toggle("halves", !!foot); BODY.replaceChildren(...foot ? all : []); return foot ? [BODY, el("div", {class: "tk-end"}, full, foot)] : all; }
  function veil() { const left = Math.max(0, Math.min(26, Math.round(BODY.scrollHeight - BODY.clientHeight - BODY.scrollTop))) || 0; if (veil.at !== left) { veil.at = left; BODY.style.setProperty("--veil", `${left}px`); BODY.classList.toggle("more", left > 0); } }
  BODY.addEventListener("scroll", veil, {passive: true}); window.addEventListener("resize", veil); if (window.ResizeObserver) new ResizeObserver(veil).observe(BODY); box().addEventListener("wheel", (e) => { if (!e.ctrlKey && e.target.closest(".tk-end")) BODY.scrollTop += e.deltaY * (e.deltaMode === 1 ? 32 : 1); }, {passive: true});
  function paint() {
    const v = box(); note(); if (!v || S.view !== "tools" || !S.snap?.tools) return; const d = D(), j = d.job || {}, at = tool();
    for (const m of [T.shapes, T.tags, T.cuts, T.edits]) for (const k of Object.keys(m)) if (!d.files.some((f) => f.id === k)) { delete m[k]; T.asks.delete(k); }
    if (j.state === "stopped" && !d.files.some((f) => f.state === "ok") && !T.back) { T.back = true; toast("그만뒀어요."); go("again").then(() => { T.back = false; }); return; }
    const mode = at && at === j.tool && j.state ? j.state : ""; if (G.mode !== mode) { G.mode = mode; G.turned = Date.now(); } if (mode !== "done") T.queued = false; const key = JSON.stringify([at, mode, d.where, d.formats, T.busy, T.hear.state === "off", T.room && !T.room.room, d.files.map((f) => ({...f, pct: 0})), mode ? j.n : 0, !!T.queued]) + (mode ? "" : JSON.stringify([T.id, T.fmt, T.all, T.q, T.use, T.ring, T.fade, T.target, T.sp, T.same, T.more, T.edits[one()?.id]?.cover, Object.keys(T.shapes).map((k) => !!T.shapes[k]), Object.keys(T.tags)]));
    if (T.key !== key || T.force) { T.key = key; T.force = false; const at0 = $("main").scrollTop, at1 = BODY.scrollTop; redraw(v, (b) => { b.append(...halves((mode === "run" ? running(j) : mode ? finished(j) : V[at]()).flat().filter(Boolean))); for (const i of b.querySelectorAll("[data-v]")) i.value = i.dataset.v; }); $("main").scrollTop = at0; BODY.scrollTop = at1; veil(); }
    if (mode === "run") { const p = v.querySelector(".tk-all .tk-tr i"); if (p) p.style.width = `${j.pct}%`; const t = v.querySelector('[data-t="pct"]'); if (t) t.textContent = `${j.pct}%`; for (const f of d.files) if (f.state === "run") { const i = v.querySelector(`[data-f="${f.id}"] i`); if (i) i.style.width = `${f.pct || 0}%`; } }
    else if (!at && j.state === "run") { const t = v.querySelector(".tk-now"); if (t) t.textContent = `${DOING[j.tool]} ${j.pct}%`; }
    look(); if (!mode) load();
  }
  function note() { const n = $("nav-tools"), j = D().job; if (n) n.textContent = j?.state === "run" ? `${j.pct}%` : ""; }
  function done(d) { if (S.view === "tools" && T.at) return; const t = LIST.find((x) => x[0] === d.tool)[2]; toast(d.bad && !d.ok ? `${t}: 안 된 것이 있어요.` : `${t}: 다 됐어요.`, "보기", () => { T.at = d.tool; T.key = ""; setView("tools"); }, "tools_done"); }

  // ---- 끌어다 놓기. 파일의 자리는 창(pywebview)이 알려 줌. 도구 화면이 아닌 곳에 놓은 파일은 아무 일도 안 함(그냥 두면 웹 화면이 그 파일로 넘어가 버림)
  const has = (e) => [...(e.dataTransfer?.types || [])].includes("Files"), takes = () => S.view === "tools" && S.snap?.tools && !locked() && D().job?.state !== "run" && !document.querySelector(".modal:not([hidden])");
  let over = null, overT; const cover_ = (n) => { if (n === null) { clearTimeout(overT); over?.remove(); over = null; return; } if (!over) { over = el("div", {id: "tk-over"}, el("div", {}, ic("put"), el("b", {text: "여기에 놓으세요"}), el("small", {text: n ? `파일 ${n}개` : "음악 파일"}))); $("main-wrap").append(over); } clearTimeout(overT); overT = setTimeout(() => cover_(null), 700); };
  const drop_ = () => typeof THEMES === "undefined" ? null : THEMES.drop;      // 테마 파일은 어느 화면에 놓아도 themes.js가 받음
  window.addEventListener("dragover", (e) => { if (!has(e)) return; e.preventDefault(); const ok = takes(), kinds = [...(e.dataTransfer.items || [])], theme = !ok && drop_() && kinds.length < 2 && !kinds.some((x) => /^(audio|video)\//.test(x.type)); if (theme) drop_().over(); if (theme && !document.querySelector(".modal:not([hidden]):not(#tg-modal)")) { e.dataTransfer.dropEffect = "copy"; return; } e.dataTransfer.dropEffect = ok ? "copy" : "none"; if (ok) cover_(e.dataTransfer.items?.length || 0); });
  window.addEventListener("dragleave", (e) => { if (!e.relatedTarget) cover_(null); });
  window.addEventListener("drop", async (e) => {
    if (!has(e)) return; e.preventDefault(); cover_(null); const l = e.dataTransfer.files, n = l.length; if (drop_()?.got(l) || !takes() || !n) return;
    try { window.chrome?.webview?.postMessageWithAdditionalObjects?.("FilesDropped", l); } catch { /* 아래에서 받지 못했다고 말함 */ }
    const r = await go("dropped", {n}); if (!r.ok) return; const art_ = r.paths.filter((p) => PICS.includes(p.split(".").pop().toLowerCase())), f = one();
    if (T.at === "tag" && f && art_.length === r.paths.length) return useArt(f, art_[0]); add(r.paths);
  });
  return {paint, open, add, heard, done, T, G,
    enter() { T.key = ""; paint(); },
    // 곡 줄의 '도구로 열기': 그 파일을 넣고 도구를 고르게
    async openWith(paths) { T.at = ""; setView("tools"); const j = D().job; if (["done", "stopped"].includes(j?.state)) await go("again"); return add(paths); }};
})();
