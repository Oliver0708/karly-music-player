"use strict";
// 영상 칸. 앱 화면과 다른 주소(http://localhost:포트)로 열려서 앱의 열쇠도, 파일도, 창구도 못 만짐. 앱 화면과는 아래의 정해진 말만 주고받음.
// 받는 말: {c: "line", ...} 시간표, {c: "again"} 눌러서 다시 틀기, {c: "end"}. 보내는 말: {t: "here"|"api"|"noapi"|"ready"|"said"|"fit"}
// 같이 볼 때: 먼저 소리 없이 불러와 첫 장면에서 멈추고(prime), 정해진 시각에 한꺼번에 시작. 그 뒤로는 0.2초마다 재서 다섯 번의 가운데 값으로 맞춤:
// 0.14초(시작과 자리 옮긴 뒤 15초는 0.08초)까지는 그냥 두고, 모자란 만큼만 잠깐 0.75배나 1.25배, 0.8초 넘게 앞섰으면 멈춰서, 3초 넘으면 자리를 옮김
const APP = `http://127.0.0.1:${location.port}`, EVERY = 200, NEAR = .14, CLOSE = .08, CALM = 15000, STOP = .8, FAR = 3, SLOW = .75, FAST = 1.25;
const W = {p: null, ready: false, line: null, at: 0, load: 0, jump: -1, vol: -1, cmd: -1e9, last: null, stuck: 0, hold: 0, wait: 0, lead: {load: .8, seek: .6, go: .12}, sought: -1e9, went: "", bad: false, ended: false, offs: [], calm: 0, fixT: 0, primed: false, hush: false, fit: null};
const now = () => performance.now(), tell = (t, o = {}) => parent.postMessage({t, ...o}, APP);
const ask = (f, d) => { try { const v = W.p[f](); return v === undefined ? d : v; } catch { return d; } };
const act = (f, ...a) => { W.cmd = now(); try { W.p[f](...a); } catch { } };
const pos = () => +ask("getCurrentTime", 0) || 0, state = () => ask("getPlayerState", -1), length = () => +ask("getDuration", 0) || 0;
const said = (what, o = {}) => tell("said", {load: W.load, jump: W.line?.jump ?? -1, what, ms: Math.round(pos() * 1000), ...o});
const goal = () => { const l = W.line; return (l.pos_ms + (l.playing ? now() - W.at : 0)) / 1000; };
// 광고가 나오는 동안에는 길이가 영상과 다름. 공식 기능이 따로 알려 주지 않아서 이렇게만 짐작함
const other = (d) => !W.line.live && W.line.ms > 0 && d > 0 && Math.abs(d - W.line.ms / 1000) > 2;

function start(id) {
  Object.assign(W, {last: null, stuck: 0, hold: 0, wait: now(), bad: false, ended: false, went: "", offs: [], fixT: 0, calm: 0, primed: false, ok: false, adSaid: 0}); clearTimeout(W.holdT); speed(1);
  const l = W.line, at = l.prime ? 0 : l.follow ? Math.max(0, goal() + (l.playing ? W.lead.load : 0)) : l.pos_ms / 1000, go = l.shown && (l.prime || !l.follow || l.playing);
  hush(!!l.prime); act(go ? "loadVideoById" : "cueVideoById", l.live ? {videoId: id} : {videoId: id, startSeconds: at}); if (l.follow && go) { W.sought = now(); W.went = "load"; }
}
function speed(r) { if (ask("getPlaybackRate", 1) !== r) try { W.p.setPlaybackRate(r); } catch { } }
function sound(l) { if (l.vol === W.vol) return; const first = W.vol < 0; W.vol = l.vol; if (!W.hush) act("setVolume", l.vol); if (first || l.vol > 0) act("unMute"); }
// 첫 장면을 불러오는 0.5초쯤만 소리를 0으로(광고는 제 소리 그대로). 음소거로 틀면 저절로 틀기가 막힌 것을 늦게 알게 되어서 안 씀
function hush(on) { if (W.hush === on) return; W.hush = on; act("setVolume", on ? 0 : Math.max(0, W.vol)); }
function release() { clearTimeout(W.holdT); W.hold = 0; W.offs = []; W.fixT = 0; }
function seek(to) { release(); speed(1); W.sought = now(); W.went = W.line.follow ? "seek" : ""; W.last = null; act("seekTo", Math.max(0, to), true); }
// 정한 시각에 틀기. 트는 데 걸리는 시간만큼 먼저 누름
function later(s) { clearTimeout(W.holdT); W.hold = 1; W.holdT = setTimeout(() => { W.hold = 0; W.went = "go"; W.calm = now() + CALM; if (W.line?.playing && !W.line.mine && W.line.shown) act("playVideo"); }, Math.max(0, s - W.lead.go) * 1000); }

function take(l, at = now()) {
  const was = W.line; W.line = l; W.at = at; if (!W.ready) return; sound(l); if (!l.follow && !l.prime) W.fit = null;
  if (l.load !== W.load) { W.load = l.load; W.jump = l.jump; return start(l.id); }
  if (W.bad || !was) return; if (!l.prime) hush(false);
  const jumped = l.jump !== W.jump; W.jump = l.jump;
  if (!l.shown) { release(); if (was.shown || state() === 1) act("pauseVideo"); return; }
  if (!was.shown && l.shown || jumped) { release(); speed(1); W.ended = false; W.ok = false; obey(true); }
}
// 시간표대로. 혼자면 누른 것이 있을 때만, 같이면 0.2초마다 어긋난 만큼 맞춤
function obey(jumped) {
  const l = W.line, s = state(), p = pos();
  if (l.prime) return void (W.primed || s === 1 || act("playVideo"));
  if (l.mine || !l.playing && l.begun || l.over) {
    if (s === 1 || s === 3) act("pauseVideo");
    if (!l.mine && !l.over && !l.live && jumped && l.begun && Math.abs(p - l.pos_ms / 1000) > .5) { act("seekTo", l.pos_ms / 1000, true); setTimeout(() => { if (W.line && !W.line.playing && state() === 1) act("pauseVideo"); }, 400); }
    return;
  }
  if (!jumped) return; if (l.live) return void (s === 1 || act("playVideo")); const g = l.begun ? goal() : l.pos_ms / 1000;
  if (l.follow && g < 0) { if (s === 1 || s === 3) act("pauseVideo"); if (p > .3) act("seekTo", 0, true); return later(-g); }      // 한꺼번에 시작하기를 기다림
  if (Math.abs(p - g) > (l.follow ? FAR : 1)) seek(g + (l.follow ? W.lead.seek : 0)); if (l.follow) W.calm = now() + CALM; if (s !== 1) act("playVideo");
}
// 첫 장면 준비: 나오기 시작하면 바로 멈추고 처음으로. 광고면 끝까지 기다림
function prime(t, s, d, ad, moving) {
  if (W.primed) { if (s === 1) act("pauseVideo"); return; }
  if (ad && s === 1) { hush(false); if (t - (W.adSaid || -1e9) > 1000) { W.adSaid = t; said("ad"); } return; }
  if (s === 1 && moving) { W.primed = true; act("pauseVideo"); act("seekTo", 0, true); hush(false); return said("primed", {dur: Math.round(d * 1000)}); }
  if (!W.hush && s !== 1) hush(true); if ((s === 2 || s === 5 || s === -1) && t - W.cmd > 1500) act("playVideo");
}
// 얼마나 잘 맞나요: 이 화면과 시간표의 차이. 이 PC의 메모리에만 있고, 같이 보기가 끝나면 사라짐
function fit(off, t) {
  const f = W.fit ||= {all: [], max: 0, ads: 0, cuts: 0, from: t, told: 0}, x = Math.abs(off); f.now = x; if (W.ok) f.max = Math.max(f.max, x); else if (x <= NEAR) W.ok = true;
  if (t - f.told < 1000) return; f.told = t; if (W.ok) f.all.push(x); if (f.all.length > 3600) f.all.shift(); const r = (n) => Math.round(n * 100) / 100, m = [...f.all].sort((a, b) => a - b)[f.all.length >> 1] ?? x;
  tell("fit", {load: W.load, now: r(x), mid: r(m), max: r(f.max || x), ads: f.ads, cuts: f.cuts, sec: Math.round((t - f.from) / 1000)});
}
function step() {
  const l = W.line; if (!W.ready || !l || W.bad || !l.load) return;
  const t = now(), s = state(), p = pos(), d = length(), ad = other(d), was = W.last;
  const moved = was && s === 1 && was.s === 1 ? p - was.p : 0, dt = was ? (t - was.t) / 1000 : 0, moving = moved > dt * .3 && moved < dt * 3; W.last = {t, s, p, ad};
  if (!l.shown) { if (s === 1 || s === 3) act("pauseVideo"); return; }
  if (s === 0 || W.ended) return; if (l.prime) return prime(t, s, d, ad, moving);
  if (W.fit && was && ad && !was.ad) W.fit.ads++;
  // 유튜브 플레이어의 막대를 직접 옮김
  if (was && !ad && !was.ad && !l.live && t - W.cmd > 1500 && [1, 2, 3].includes(was.s) && Math.abs(p - was.p - (was.s === 1 ? dt * ask("getPlaybackRate", 1) : 0)) > 1.5 && (s === 2 || s === 1 || s === 3)) { W.cmd = t; release(); return said("seek"); }
  if (moving && !ad) {
    W.stuck = t; W.cut = false;
    if (!l.follow) { if (t - W.cmd > 700) said("at", {dur: Math.round(d * 1000)}); return; }
  }
  if (!l.follow) { if (s === 2 && l.playing && t - W.cmd > 1500) { W.cmd = t; said("pause"); } return; }      // 누른 때를 놓쳤어도 멈춰 있으면
  if (l.mine || !l.playing) { if (s === 1 && t - W.cmd > 700 && !W.hold) act("pauseVideo"); return; }
  if (W.hold || t - W.cmd < 300) return;
  if (s === 2 || s === 5 || s === -1) { if (t - W.cmd > 1200 && t - (W.since || 0) > 900) act("playVideo"); if (t - (W.stuck || W.wait) > 3000) said("catching"); return; }
  if (!moving || ad) { W.offs = []; if (W.fit && W.ok && !ad && !W.cut && t - W.stuck > 600) { W.cut = true; W.fit.cuts++; } if (t - (W.stuck || W.wait) > 1500) said("catching"); return; }      // 광고나 버퍼링: 자리를 자꾸 옮기지 않고 기다렸다가 따라감
  const one = p - goal(), rates = ask("getAvailablePlaybackRates", [1]) || [1];
  if (W.went) { if (one > -4) W.lead[W.went] = Math.max(0, Math.min(4, W.lead[W.went] - one * .7)); W.went = ""; W.offs = []; W.calm = t + CALM; }      // 옮기는 데 걸린 시간을 배움
  if (Math.abs(one) > FAR) { W.offs = []; if (t - W.sought > 4000) { fit(one, t); said("catching"); seek(goal() + W.lead.seek); } return; }
  if (W.fixT) { if (t >= W.fixT) { W.fixT = 0; W.offs = []; speed(1); } return; }                                                                    // 고치는 중: 끝나면 새로 잼
  W.offs.push(one); if (W.offs.length < 5) return; if (W.offs.length > 5) W.offs.shift(); const off = [...W.offs].sort((a, b) => a - b)[2]; fit(off, t);
  if (Math.abs(off) <= (t < W.calm ? CLOSE : NEAR)) { speed(1); return said("moving"); }
  if (off > STOP || !rates.includes(off > 0 ? SLOW : FAST)) { W.offs = []; if (off < 0) return; W.hold = 1; act("pauseVideo"); W.holdT = setTimeout(() => { W.hold = 0; W.offs = []; if (W.line?.playing && !W.line.mine && W.line.shown) act("playVideo"); }, off * 1000); return; }
  if (off < -1) said("catching"); else said("moving"); W.fixT = t + Math.abs(off) / .25 * 1000; W.offs = []; speed(off > 0 ? SLOW : FAST);
}
function changed(s) {
  const l = W.line, t = W.since = now(); if (!l || W.bad) return;
  if (s === 0) { if (!W.ended && !other(length())) { W.ended = true; said("ended", {dur: Math.round(length() * 1000)}); } return; }
  if (s === 1) W.ended = false;
  if (!l.shown) { if (s === 1) act("pauseVideo"); return; }
  if (l.prime || l.follow && goal() < 0 || !l.follow && !l.begun || t - W.cmd < 700 || W.hold || other(length())) return;
  // 플레이어의 단추를 직접 누름. 끝나기 직전의 멈춤은 빼고
  if (s === 2 && l.playing && !l.mine && length() - pos() > 1) { const j = l.jump; setTimeout(() => { if (state() === 2 && W.line.jump === j && now() - W.cmd > 700) { W.cmd = now() + 400; said("pause"); } }, 250); }
  else if (s === 1 && (!l.playing || l.mine)) { W.cmd = t; said("play"); }
}
addEventListener("message", (e) => {
  if (e.origin !== APP || e.source !== parent || !e.data) return; const m = e.data;
  if (m.c === "line") { if (typeof m.id === "string" && /^[\w-]{11}$/.test(m.id)) take(m); }
  else if (m.c === "again") { if (W.ready) act("playVideo"); }
  else if (m.c === "end") { W.line = null; W.load = 0; W.fit = null; release(); hush(false); if (W.ready) act("stopVideo"); }
});
window.onYouTubeIframeAPIReady = () => {
  tell("api");
  W.p = new YT.Player("p", {host: "https://www.youtube.com", playerVars: {autoplay: 0, playsinline: 1, rel: 0, origin: location.origin}, events: {
    onReady: () => { W.ready = true; tell("ready"); const l = W.line; if (l) { W.line = null; take(l, W.at); } },
    onError: (e) => { if (!W.line) return; W.bad = true; said("error", {code: +e.data || 0}); },
    onStateChange: (e) => changed(e.data), onAutoplayBlocked: () => { if (W.line) said("sound"); }}});
};
setInterval(step, EVERY);
{ const s = document.createElement("script"); s.src = "https://www.youtube.com/iframe_api"; s.onerror = () => tell("noapi"); document.head.append(s); }
tell("here");
