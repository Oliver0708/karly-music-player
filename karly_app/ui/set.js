/* 설정 화면: 처음에는 묶음의 목록, 누르면 그 묶음만. 여기는 무엇을 보일지만 정함.
   값을 읽고 저장하는 일은 모두 app.js(renderSettings 등)가 하고, 묶음이 닫혀 있어도 칸은 화면에 그대로 있음. 연 묶음은 S.setAt */
const SET = (() => {
  const box = $("view-settings"), panes = [...box.querySelectorAll(".pane")], find = $("set-find"), none = $("set-none"), norm = (t) => String(t || "").toLowerCase().replace(/\s+/g, "");
  // 찾기: 먼저 칸의 이름과 숨은 말(data-words)에서, 하나도 없으면 설명과 묶음 이름에서도. 지금 못 쓰는 것(hidden)은 안 나옴
  const names = (it) => [it.dataset.words, ...[...it.querySelectorAll("b, .set-label, label:not(.sw-row), .btn, summary")].map((x) => x.textContent)].join(" ");
  const all = (it, p) => [p.dataset.name, it.closest(".sect")?.querySelector("h4")?.textContent, it.dataset.words, it.textContent].join(" ");
  const usable = (it, p) => { for (let n = it; n !== p; n = n.parentNode) if (n.hidden) return false; return true; };
  function draw() {
    const words = find.value.trim().split(/\s+/).map(norm).filter(Boolean), at = S.setAt || "", on = words.length > 0 && !at, open = panes.find((p) => p.dataset.pane === at); let n = 0;
    box.classList.toggle("finding", on); box.classList.toggle("inside", !!open); $("set-home").hidden = $("version-line").hidden = on || !!open; $("set-back").hidden = !open; find.hidden = !!open; $("set-title").textContent = open ? open.dataset.name : "설정";
    for (const text of on ? [names, all] : [() => ""]) {
      for (const p of panes) { let any = false; for (const it of p.querySelectorAll(".si")) { const t = norm(text(it, p)), hit = on && usable(it, p) && words.every((w) => t.includes(w)); it.classList.toggle("hit", hit); any ||= hit; n += hit; } p.hidden = on ? !any : p !== open; }
      if (n) break;
    }
    none.hidden = !on || n > 0; none.textContent = on && !n ? "그런 설정은 없어요. 다른 말로 찾아보세요." : "";
  }
  // 목록에서 보던 자리는 돌아올 때 그대로. 키보드로 열었으면 제목으로, 돌아오면 누른 줄로
  function go(id) {
    const m = $("main"), was = S.setAt || "", p = panes.find((x) => x.dataset.pane === id); if (!was) (S.tops ||= {})[placeOf("settings")] = m.scrollTop; S.setAt = p ? id : ""; if (p) find.value = ""; if (was === S.setAt) return draw();
    draw(); m.scrollTop = p ? 0 : S.tops?.[placeOf("settings")] || 0; (p ? $("set-title") : box.querySelector(`.set-go[data-pane="${was}"]`))?.focus({preventScroll: true});
    MO.play("menu", () => { const n = p || $("set-home"); MO.mv(n, "translate").set([p ? 22 : -22, 0]).to(0, {r: .3}); MO.mv(n, "opacity").set(0).to(1, {r: .2}); });
  }
  find.addEventListener("input", draw); find.addEventListener("keydown", (e) => { if (e.key === "Escape" && find.value) { e.preventDefault(); e.stopPropagation(); find.value = ""; draw(); } });
  // '자세히'는 스위치의 이름표 안에 있어서, 눌러도 스위치가 안 바뀌게 막음
  box.addEventListener("click", (e) => { const b = e.target.closest(".why"); if (!b) return; e.preventDefault(); const t = b.closest(".si").querySelector(".why-t"); t.hidden = !t.hidden; b.setAttribute("aria-expanded", String(!t.hidden)); b.textContent = t.hidden ? "자세히" : "접기"; });
  $("main").addEventListener?.("scroll", () => { if (S.view === "settings") box.classList.toggle("down", $("main").scrollTop > 24); }, {passive: true});
  Object.assign(ACTIONS, {set_open: (a) => go(a.dataset.pane), set_home: () => go(""), set_fresh: () => { S.setAt = ""; find.value = ""; draw(); }}); draw();
  return {draw, go};
})();
