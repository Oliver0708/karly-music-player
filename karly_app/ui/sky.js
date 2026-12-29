/* 하늘 테마(설정 bg_mode "sky"): 시각마다 다른 하늘 열 가지와 아래쪽의 옅은 도시. app.js의 applyLook이 부름.
   그림은 앱 안에서 그림(받아 오는 파일 없음). 하늘을 고르거나, 창 크기가 바뀌거나, '시간 따라 바뀌기'에서 1분마다 색이 달라졌을 때만 한 번 그리고 그대로 둠 */
const SKY = (() => {
  // m: 그 하늘의 시각(분). c: 위에서 아래로 네 색. day: 밝은 하늘(어두운 글씨). city: 뒤쪽과 앞쪽 건물. glow: 지평선의 빛과 세기. lamp: 불 켜진 창의 세기, star: 별의 수
  const SKIES = [
    {id: "dawn", name: "해 뜰 무렵", m: 330, day: true, c: ["#ffe6d2", "#ffd3c4", "#fdb7b0", "#f2a3b3"], city: ["#f5b0b0", "#e79bab"], glow: ["#fff0c2", .6], lamp: 0, star: 0},
    {id: "haze", name: "아침 안개", m: 480, day: true, c: ["#c2e7fb", "#bbe0fc", "#c8d4fa", "#e6cfef"], city: ["#bdc7f0", "#abb7e8"], glow: ["#ffffff", .4], lamp: 0, star: 0},
    {id: "noon", name: "한낮", m: 720, day: true, c: ["#8fd6fd", "#84cdfc", "#7ac2fa", "#74b7f6"], city: ["#7cbbf5", "#6eadec"], glow: ["#d8f1ff", .4], lamp: 0, star: 0},
    {id: "late", name: "늦은 오후", m: 990, day: true, c: ["#9dbbf7", "#a3b4f3", "#b1aeee", "#c6ade4"], city: ["#b3a5e2", "#a094d8"], glow: ["#ffd9c9", .5], lamp: 0, star: 0},
    {id: "blue", name: "푸른 저녁", m: 1170, c: ["#1c4988", "#17417c", "#123770", "#0e2c63"], city: ["#13366c", "#0a214d"], glow: ["#1d5f7c", .5], lamp: .7, star: .25},
    {id: "lights", name: "불 켜진 도시", m: 1230, c: ["#1a3f82", "#143670", "#102a62", "#0d2153"], city: ["#12305f", "#081a42"], glow: ["#5a4a78", .45], lamp: 1, star: .4},
    {id: "night", name: "깊은 밤", m: 1320, c: ["#3a3075", "#2c2b66", "#21225c", "#191950"], city: ["#29295f", "#141443"], glow: ["#5b3f86", .4], lamp: .75, star: .7},
    {id: "midnight", name: "자정", m: 1440, c: ["#4e3167", "#41285d", "#281d52", "#1a1443"], city: ["#2a1f54", "#140f38"], glow: ["#6d3f74", .35], lamp: .45, star: .9},
    {id: "small", name: "고요한 새벽", m: 1590, c: ["#263060", "#18224c", "#0c1940", "#07123a"], city: ["#131f48", "#050d2c"], glow: ["#2a3a72", .4], lamp: .25, star: 1},
    {id: "before", name: "동트기 전", m: 1710, c: ["#0e1e47", "#081534", "#04112d", "#020c27"], city: ["#0d1c40", "#030a20"], glow: ["#3a3560", .5], lamp: .3, star: .8}];
  // 밝은 하늘과 밤하늘 사이에는 글씨 색이 한 번 뒤집힘. 그때 지나가는 하늘의 밝은 쪽과 어두운 쪽: 해 지는 때(18:10)와 동트는 때(5:00)
  const TURN = {
    late: {m: 1090, day: {c: ["#a9b4ee", "#c5abe0", "#f1abb2", "#fbbf96"], city: ["#e0a0b0", "#cb8da9"], glow: ["#ffdcae", .5], lamp: 0, star: 0}, dark: {c: ["#30366c", "#453467", "#5f345f", "#6c3852"], city: ["#402b5a", "#291d45"], glow: ["#7a4058", .4], lamp: .4, star: .1}},
    before: {m: 1740, day: {c: ["#bfc0e8", "#dabbdb", "#f5b4bd", "#f8b0a4"], city: ["#e29cb0", "#cd8aa8"], glow: ["#ffdcae", .5], lamp: 0, star: 0}, dark: {c: ["#1f2a5a", "#352f63", "#523561", "#653955"], city: ["#35284f", "#1e183a"], glow: ["#7a4058", .4], lamp: .2, star: .4}}};
  const WHITE = "#ffffff", INK = "#14101e", BLACK = "#000000", LAMP = "#ffb84d";
  const DARK_TOP = .07, DAY_LOW = .31, STAR_TOP = .088;                                   // 눈이 보는 밝기(lum)의 선: 밤하늘은 이보다 어둡게, 밝은 하늘은 이보다 밝게, 별과 창의 불은 이만큼만
  const get = (id) => SKIES.find((k) => k.id === id) || SKIES[0];
  const ease = (t) => t * t * (3 - 2 * t), num = (a, b, t) => a + (b - a) * t;
  const far = (c, to, ok) => { let a = 0, b = 1; if (ok(c)) return c; for (let i = 0; i < 9; i++) { const t = (a + b) / 2; if (ok(mix(c, to, t))) b = t; else a = t; } return mix(c, to, b); };      // 선에 닿을 만큼만 옮김(1분마다 튀지 않게 잘게)
  const inside = (c, day) => day ? far(c, WHITE, (x) => lum(x) >= DAY_LOW) : far(c, BLACK, (x) => lum(x) <= DARK_TOP);
  const blend = (a, b, t) => ({c: a.c.map((v, i) => mix(v, b.c[i], t)), city: a.city.map((v, i) => mix(v, b.city[i], t)), glow: [mix(a.glow[0], b.glow[0], t), num(a.glow[1], b.glow[1], t)], lamp: num(a.lamp, b.lamp, t), star: num(a.star, b.star, t)});

  // 하루의 몇 분(0~1439)인지로 하늘을 정함. 정해진 시각 가까이에서는 천천히, 사이에서는 조금 빠르게
  function at(minute) {
    const m = minute < SKIES[0].m ? minute + 1440 : minute; let i = SKIES.length - 1; while (i && SKIES[i].m > m) i--;
    const a = SKIES[i], b = SKIES[(i + 1) % SKIES.length], end = b.m > a.m ? b.m : b.m + 1440, turn = TURN[a.id];
    if (!turn) return {...blend(a, b, ease((m - a.m) / (end - a.m))), day: !!a.day};
    const first = m < turn.m, day = first ? !!a.day : !!b.day, half = day ? turn.day : turn.dark, k = first ? blend(a, half, ease((m - a.m) / (turn.m - a.m))) : blend(half, b, ease((m - turn.m) / (end - turn.m)));
    return {...k, c: k.c.map((c) => inside(c, day)), city: k.city.map((c) => inside(c, day)), glow: [inside(k.glow[0], day), k.glow[1]], day};
  }
  const minuteNow = () => { const d = new Date(); return d.getHours() * 60 + d.getMinutes(); };
  // 지금 시각에 가장 가까운 하늘: 처음 고를 때
  function near(minute = minuteNow()) { const off = (k) => { const d = Math.abs(k.m % 1440 - minute); return Math.min(d, 1440 - d); }; return SKIES.reduce((a, b) => off(b) < off(a) ? b : a); }
  const now = (s) => s.sky_clock ? at(minuteNow()) : get(s.sky);

  // ---- 색
  const colorAt = (k, y) => { const p = Math.max(0, Math.min(2.999, y * 3)), i = Math.floor(p); return mix(k.c[i], k.c[i + 1], p - i); };
  // 바탕보다 밝은 점(별, 창의 불): 글씨 뒤에 와도 읽히는 만큼만 밝게
  const spark = (under, c, want) => { for (let t = want; t > 0; t -= .04) { const x = mix(under, c, t); if (lum(x) <= STAR_TOP) return x; } return under; };
  // 이 하늘에서 글씨 뒤에 올 수 있는 색들(하늘, 지평선의 빛, 건물, 창의 불, 별)
  // plain: 넓은 곳만. 별과 창의 불은 1~2px짜리라 판 한 겹까지만 셈
  function under(k, plain) {
    const sky = []; for (let i = 0; i <= 12; i++) sky.push(colorAt(k, i / 12));
    const all = [...sky, ...sky.slice(4).map((c) => mix(c, k.glow[0], k.glow[1])), ...k.city];
    return k.day || plain ? all : [...all, ...k.city.map((c) => spark(c, LAMP, .8 * k.lamp)), ...sky.map((c) => spark(c, WHITE, .5))];
  }
  const rgba = (c, a) => `rgba(${rgb(c).join(",")},${a})`;
  // 판은 비치게: 하늘이 그 아래로 이어져 보임. [색, 진하기]
  function sheets(k) {
    const deep = mix(k.c[3], BLACK, .45);
    return k.day ? {"--side": [WHITE, .36], "--aside": [WHITE, .26], "--card": [WHITE, .4], "--card2": [WHITE, .5], "--hover": [WHITE, .34], "--field": [WHITE, .5], "--btn": [WHITE, .5]}
      : {"--side": [deep, .42], "--aside": [deep, .3], "--card": [deep, .36], "--card2": [WHITE, .08], "--hover": [WHITE, .06], "--field": [deep, .5], "--btn": [WHITE, .08]};
  }
  // 글씨가 놓일 수 있는 모든 바탕: 하늘, 하늘 위의 판, 그 판 위의 판
  function cells(k) {
    const p = Object.values(sheets(k)), a = under(k), solid = k.day ? [mix(mix(colorAt(k, .5), ...sheets(k)["--side"]), WHITE, .5)] : [], b = a.flatMap((c) => p.map(([x, t]) => mix(c, x, t))), ends = (l) => { let lo = l[0], hi = l[0], x = lum(lo), y = x; for (const c of l) { const v = lum(c); if (v < x) { x = v; lo = c; } if (v > y) { y = v; hi = c; } } return [lo, hi]; };
    const c = ends(under(k, true).flatMap((c) => p.map(([x, t]) => mix(c, x, t)))); return [...solid, ...ends(a), ...ends(b), ...ends(c.flatMap((c) => p.map(([x, t]) => mix(c, x, t))))];
  }
  function vars(k, pt) {
    const all = cells(k), ink = k.day ? INK : WHITE, base = k.day ? k.c[2] : k.c[1], worst = (c) => Math.min(...all.map((b) => contrast(c, b)));
    const soft = (t) => { for (; t > 0; t -= .02) { const c = mix(ink, base, t); if (worst(c) >= 4.6) return c; } return ink; };
    const pick = (c) => toward(c, ink, (x) => worst(x) >= 4.5), a = accentOn(pt || "#a78bfa", all, ink), solid = colorAt(k, .5), menu = mix(solid, ...sheets(k)["--side"]), tag = mix(a.fill, k.day ? WHITE : BLACK, k.day ? .72 : .62), out = {};
    for (const [n, [c, t]] of Object.entries(sheets(k))) out[n] = rgba(c, t);
    if (k.day) out["--btn"] = mix(menu, WHITE, .5);                                       // 늘 어두운 창(입장 요청 등) 위에도 놓이는 버튼이라, 밝은 하늘에서는 안 비치게
    let dim = .52; while (dim < 1 && under(k).some((c) => contrast(mix(c, ink, dim), c) < 4.55)) dim += .02;      // 가사 화면의 지금이 아닌 줄: 흐려도 읽히게
    return {...out, "--ly": dim.toFixed(2), "--bad-text": pick(k.day ? "#c2183a" : "#ff7a85"), "--bg": solid, "--side-solid": menu, "--line": rgba(ink, .12), "--line2": rgba(ink, .16), "--field-line": mix(menu, ink, k.day ? .19 : .16), "--strong": ink, "--text": soft(.06), "--sub": soft(.2), "--muted": soft(.32), "--dim": soft(.38),
      "--accent": a.fill, "--accent-ink": a.ink, "--accent-text": a.text, "--link": pick(k.day ? "#3448b8" : "#9fb0ff"), "--head": pick(k.day ? "#3448b8" : "#b9beff"), "--tag": tag, "--tag-ink": toward(a.text, inkOn(tag), (x) => contrast(x, tag) >= 4.6)};
  }
  // 맨 위 창틀과 작은 플레이어는 한 가지 색만 받음: 왼쪽 메뉴의 맨 위와 같은 색
  const bar = (k) => mix(k.c[0], ...sheets(k)["--side"]);

  // ---- 그림. 가운데에서 양쪽으로 지어 나가서, 창을 넓혀도 있던 건물은 그대로
  function dice(n) { return () => { n = (n * 1664525 + 1013904223) >>> 0; return n / 4294967296; }; }
  function row(g, k, W, H, high, back) {                                               // high: 도시가 차지하는 높이. 뒤쪽은 띄엄띄엄 높고 가는 건물, 앞쪽은 낮은 건물
    const u = high / 100, color = k.city[back ? 0 : 1], fade = g.createLinearGradient(0, H - high * (back ? .95 : .5), 0, H); fade.addColorStop(0, color); fade.addColorStop(.35, color); fade.addColorStop(1, mix(color, k.c[3], back ? .8 : .5));      // 발치로 갈수록 하늘에 묻힘(안개)
    for (const side of [-1, 1]) {
      const r = dice(side * (back ? 71 : 23) + 500); let x = side * (back ? 2.5 : 1) * u;
      while (Math.abs(x) < W / 2 + 30 * u) {
        const off = Math.abs(x) / u, hill = .5 + .5 * Math.cos(off / (back ? 26 : 41) + (back ? .3 : 2.4)), tall = r(), w = (back ? 5 + 5 * r() : 5 + 9 * r()) * u, h = (back ? 40 + 30 * hill * tall + 22 * tall * tall : 16 + 14 * hill + 16 * tall * tall) * u, top = r(), gap = (back ? 1 + 7 * r() * r() : r() < .35 ? 2.5 * r() : 0) * u;
        const L = Math.round(W / 2 + (side > 0 ? x : x - w)), R = Math.round(W / 2 + (side > 0 ? x + w : x)), T = Math.round(H - h), n = R - L; x += side * (w + gap);
        g.fillStyle = fade;
        if (top < .16) { g.beginPath(); g.moveTo(L, T + n * .4); g.lineTo(R, T); g.lineTo(R, H); g.lineTo(L, H); g.fill(); }                 // 비스듬한 지붕
        else { g.fillRect(L, T, n, H - T); const s = Math.round(n * .2), t = Math.round(3.5 * u); if (top < .5) g.fillRect(L + s, T - t, n - 2 * s, t + 1); if (top < .24) g.fillRect(L + 2 * s, T - 2 * t, n - 4 * s, t + 1); if (top > .86 && tall > .4) g.fillRect(L + (n >> 1), T - Math.round(8 * u), Math.max(1, Math.round(.5 * u)), Math.round(8 * u)); }
        const a = Math.max(1, Math.round(.9 * u)), b = Math.max(1, Math.round(1.4 * u)), cols = Math.max(1, Math.floor((n - 2 * a) / (2.6 * u))), step = n / cols;
        for (let y = T + (top < .16 ? n * .4 : 0) + 3 * u; y < H - 3 * u; y += 4 * u) for (let i = 0; i < cols; i++) { const lit = r(), way = r(); if (!k.lamp || lit > (back ? .2 : .3) * k.lamp + .03) continue; g.fillStyle = spark(color, LAMP, (.3 + .5 * way) * k.lamp); g.fillRect(Math.round(L + step * (i + .5) - a / 2), Math.round(y), a, b); }
      }
    }
  }
  function paint(cv, k, W, H, dot = 1, city = 0) {                                     // W, H: 그릴 점의 수, dot: 화면 1px에 든 점의 수, city: 도시의 높이(0이면 창에 맞춰)
    cv.width = W; cv.height = H; const g = cv.getContext("2d", {alpha: false}); if (!g) return;
    const down = (y0, y1, stops) => { const l = g.createLinearGradient(0, y0, 0, y1); for (const [p, c] of stops) l.addColorStop(p, c); return l; }, high = city || Math.min(H * .62, Math.max(H * .4, Math.min(150 * dot, H * .5)), 460 * dot);
    g.fillStyle = down(0, H, k.c.map((c, i) => [i / 3, c])); g.fillRect(0, 0, W, H);
    g.fillStyle = down(H - high * 1.7, H - high * .1, [[0, rgba(k.glow[0], 0)], [.75, rgba(k.glow[0], k.glow[1])], [1, rgba(k.glow[0], k.glow[1] * .5)]]); g.fillRect(0, H - high * 1.7, W, high * 1.7);
    if (k.star) { const r = dice(9), n = Math.round(W * H / dot / dot / 7000 * k.star);
      for (let i = 0; i < n; i++) { const x = r(), y = r() * r() * .72, z = r(); g.fillStyle = spark(colorAt(k, y), WHITE, .16 + .34 * z); g.beginPath(); g.arc(x * W, y * H, (z > .85 ? 1.1 : .75) * dot, 0, 7); g.fill(); } }
    row(g, k, W, H, high, true); row(g, k, W, H, high, false);
  }
  let shown = null, drawn = "", timer = 0, later = 0;
  function draw() {
    const cv = $("sky"); if (!shown) return; const w = window.innerWidth, h = window.innerHeight; if (!(w > 0 && h > 0)) return;
    const d = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(6e6 / (w * h))), W = Math.round(w * d), H = Math.round(h * d), key = JSON.stringify([shown, W, H]); if (key === drawn) return;      // 아주 큰 화면에서도 6백만 점(약 24MB)까지만
    drawn = key; paint(cv, shown, W, H, d);
  }
  // 1분마다 봄. 창이 안 보이는 동안에는 쉬고, 다시 보이면 바로 맞춤
  function tick() { const s = S.snap?.settings; if (s?.bg_mode !== "sky" || !s.sky_clock || document.hidden) return; const k = at(minuteNow()); if (JSON.stringify(k) !== JSON.stringify(shown)) applyLook(); }
  // k가 없으면 그림을 비우고(메모리도 돌려줌) 시계도 멈춤
  function show(k, clock) {
    const cv = $("sky"); cv.hidden = !k; shown = k || null;
    if (!k) { if (drawn) { cv.width = cv.height = 0; drawn = ""; } } else draw();
    if (!!clock === !!timer) return; if (clock) timer = setInterval(tick, 60000); else { clearInterval(timer); timer = 0; }
  }
  window.addEventListener("resize", () => { if (!shown) return; clearTimeout(later); later = setTimeout(draw, 160); });      // 끄는 동안에는 늘여 두고, 멈추면 다시 그림
  document.addEventListener("visibilitychange", tick);
  return {SKIES, at, get, near, now, vars, bar, under, sheets, paint, show, tick};
})();
