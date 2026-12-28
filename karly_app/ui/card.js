// '이번 달 내 음악' 그림 한 장(1080x1350). 이 PC의 화면 안에서만 그림: 받아 둔 커버만 쓰고, 밖으로 나가는 것은 없음.
// d: {month, name, time(빈 글이면 시간과 막대를 뺌), plays, count, first(첫 막대의 날), days[하루의 ms], songs[{title, artist, n, img, color}], singer, app}
async function drawCard(d, accent = "#a78bfa", family = "sans-serif") {
  const W = 1080, H = 1350, P = 84, c = document.createElement("canvas"), g = c.getContext("2d"); c.width = W; c.height = H;
  const font = (w, s) => { g.font = `${w} ${s}px ${family}`; }, fill = (x) => { g.fillStyle = x; };
  const cut = (t, w) => { if (g.measureText(t).width <= w) return t; const a = [...t]; while (a.length && g.measureText(a.join("") + "…").width > w) a.pop(); return a.join("").trimEnd() + "…"; };
  const round = (x, y, w, h, r) => { r = Math.min(r, w / 2, h / 2); g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); };
  const text = (t, x, y, right) => { g.textAlign = right ? "right" : "left"; g.fillText(t, x, y); };
  const pic = (src) => new Promise((ok) => { if (!src) return ok(null); const i = new Image(); i.onload = () => ok(i); i.onerror = () => ok(null); i.src = src; });
  const art = await Promise.all(d.songs.map((s) => pic(s.img)));
  // 가운데를 네모나게. 유튜브의 4:3 그림은 위아래 검은 띠를 뺀 만큼만
  const cover = (i, s, x, y, size) => { if (!i) { fill(s.color || "#26242f"); return g.fillRect(x, y, size, size); } const w = i.naturalWidth, h = i.naturalHeight, q = Math.min(w, Math.abs(w / h - 4 / 3) < .03 ? h * .74 : h); g.drawImage(i, (w - q) / 2, (h - q) / 2, q, q, x, y, size, size); };
  fill("#0e0e14"); g.fillRect(0, 0, W, H);
  for (const [x, y, r, a] of [[930, 90, 760, "66"], [60, 1330, 700, "2e"]]) { const q = g.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, accent + a); q.addColorStop(1, accent + "00"); fill(q); g.fillRect(0, 0, W, H); }
  // 오른쪽 위의 레코드: 1위 곡의 커버
  g.save(); g.translate(838, 226); fill("#08080b"); g.beginPath(); g.arc(0, 0, 208, 0, 7); g.fill(); g.strokeStyle = "#ffffff12"; g.lineWidth = 2;
  for (let r = 124; r < 204; r += 9) { g.beginPath(); g.arc(0, 0, r, 0, 7); g.stroke(); }
  g.beginPath(); g.arc(0, 0, 112, 0, 7); g.clip(); if (art[0]) cover(art[0], d.songs[0], -112, -112, 224); else { fill(accent); g.fillRect(-112, -112, 224, 224); } g.restore();
  fill("#0e0e14"); g.beginPath(); g.arc(838, 226, 13, 0, 7); g.fill();
  g.textBaseline = "alphabetic"; fill(accent); font(700, 34); text(cut([d.month, d.name].filter(Boolean).join(" · "), 510), P, 132); fill("#fff"); font(800, 78); text("내 음악", P, 224);
  const sum = `${d.plays}번 · ${d.count}곡`; let top = 646;
  if (d.time) {
    fill("#fff"); font(800, 60); text(cut(d.time, 530), P, 352); fill("#b9b6c6"); font(500, 30); text(sum, P, 402);
    const most = Math.max(1, ...d.days), bw = Math.min(64, (W - 2 * P + 8) / d.days.length);      // 날마다 들은 시간
    d.days.forEach((v, i) => { const h = Math.max(6, v / most * 74); fill(v ? accent : "#ffffff1f"); g.globalAlpha = v ? .35 + .65 * v / most : 1; round(P + i * bw, 556 - h, bw - 8, h, 5); g.fill(); g.globalAlpha = 1; });
    fill("#8f8c9c"); font(500, 24); text(`${d.first}일`, P, 594); if (d.days.length > 1) { const at = P + d.days.length * bw - 8; text(`${d.first + d.days.length - 1}일`, Math.max(at, P + 120), 594, true); }
  } else { fill("#fff"); font(700, 44); text(sum, P, 340); top = 480; }
  // 많이 들은 곡: 적으면 있는 만큼만 크게
  const room = (1206 - top) / Math.max(3, d.songs.length), rh = Math.min(150, room), s = rh - 26;
  d.songs.forEach((x, i) => {
    const y = top + i * rh, tx = P + 58 + s + 28; fill(i ? "#7d7a8b" : accent); font(800, 40); text(String(i + 1), P, y + s / 2 + 14); g.save(); round(P + 58, y, s, s, 14); g.clip(); cover(art[i], x, P + 58, y, s); g.restore();
    fill("#d9d6e4"); font(600, 30); const n = `${x.n}번`, w = W - P - g.measureText(n).width - 34 - tx; text(n, W - P, y + s / 2 + 11, true);
    fill("#fff"); font(700, 34); text(cut(x.title, w), tx, y + s / 2 - (x.artist ? 5 : -12)); fill("#a5a2b3"); font(500, 27); text(cut(x.artist, w), tx, y + s / 2 + 35);
  });
  if (d.singer) { fill("#8f8c9c"); font(500, 25); text("가장 많이 들은 가수", P, 1256); fill("#fff"); font(700, 30); text(cut(d.singer, 560), P, 1296); }
  fill("#8f8c9c"); font(600, 25); text(d.app, W - P, 1296, true);
  return c;
}
