"use strict";
// 영상 칸. 앱 화면과 다른 주소(http://localhost:포트)로 열려서 앱의 열쇠도, 파일도, 창구도 못 만짐. 앱 화면과는 아래의 정해진 말만 주고받음.
// 받는 말: {c: "line", ...} 시간표, {c: "again"} 눌러서 다시 틀기, {c: "end"}. 보내는 말: {t: "here"|"api"|"noapi"|"ready"|"said"}
const APP = `http://127.0.0.1:${location.port}`, EVERY = 500, NEAR = .25, FAR = 3, FAST = 1.25;
const W = {p: null, ready: false, line: null, at: 0, load: 0, jump: -1, vol: -1, cmd: -1e9, last: null, stuck: 0, hold: 0, wait: 0, lead: {load: .8, seek: .6}, sought: -1e9, went: "", bad: false, ended: false};
const now = () => performance.now(), tell = (t, o = {}) => parent.postMessage({t, ...o}, APP);
const ask = (f, d) => { try { const v = W.p[f](); return v === undefined ? d : v; } catch { return d; } };
const act = (f, ...a) => { W.cmd = now(); try { W.p[f](...a); } catch { } };
const pos = () => +ask("getCurrentTime", 0) || 0, state = () => ask("getPlayerState", -1), length = () => +ask("getDuration", 0) || 0;
const said = (what, o = {}) => tell("said", {load: W.load, jump: W.line?.jump ?? -1, what, ms: Math.round(pos() * 1000), ...o});
const goal = () => { const l = W.line; return (l.pos_ms + (l.playing ? now() - W.at : 0)) / 1000; };
// 광고가 나오는 동안에는 길이가 영상과 다름. 공식 기능이 따로 알려 주지 않아서 이렇게만 짐작함
const other = (d) => W.line.ms > 0 && d > 0 && Math.abs(d - W.line.ms / 1000) > 2;

function start(id) {
  Object.assign(W, {last: null, stuck: 0, hold: 0, wait: now(), bad: false, ended: false, went: ""}); clearTimeout(W.holdT); speed(1);
  const l = W.line, at = l.follow ? Math.max(0, goal() + (l.playing ? W.lead.load : 0)) : l.pos_ms / 1000, go = !l.shown ? false : l.follow ? l.playing : !l.wait;
  act(go ? "loadVideoById" : "cueVideoById", {videoId: id, startSeconds: at}); if (l.follow && go) { W.sought = now(); W.went = "load"; }
}
function speed(r) { if (ask("getPlaybackRate", 1) !== r) act("setPlaybackRate", r); }
function sound(l) { if (l.vol === W.vol) return; const first = W.vol < 0; W.vol = l.vol; act("setVolume", l.vol); if (first || l.vol > 0) act("unMute"); }
function release() { clearTimeout(W.holdT); W.hold = 0; }
function seek(to) { release(); speed(1); W.sought = now(); W.went = W.line.follow ? "seek" : ""; W.last = null; act("seekTo", Math.max(0, to), true); }

function take(l, at = now()) {
  const was = W.line; W.line = l; W.at = at; if (!W.ready) return; sound(l);
  if (l.load !== W.load) { W.load = l.load; W.jump = l.jump; return start(l.id); }
  if (W.bad || !was) return;
  const jumped = l.jump !== W.jump; W.jump = l.jump;
  if (!l.shown) { release(); if (was.shown || state() === 1) act("pauseVideo"); return; }
  if (!was.shown && l.shown || jumped) { release(); W.ended = false; obey(true); }
}
// 시간표대로. 혼자면 누른 것이 있을 때만, 같이면 0.5초마다 어긋난 만큼 맞춤
function obey(jumped) {
  const l = W.line, s = state(), p = pos();
  if (l.mine || !l.playing && !(l.wait === false && !l.begun)) {
    if (s === 1 || s === 3) act("pauseVideo");
    if (!l.mine && !l.over && jumped && l.begun && Math.abs(p - l.pos_ms / 1000) > .5) { act("seekTo", l.pos_ms / 1000, true); setTimeout(() => { if (W.line && !W.line.playing && state() === 1) act("pauseVideo"); }, 400); }
    return;
  }
  if (jumped) { const g = l.begun ? goal() : 0; if (Math.abs(p - g) > (l.follow ? FAR : 1)) seek(g + (l.follow ? W.lead.seek : 0)); if (s !== 1) act("playVideo"); }
}
function step() {
  const l = W.line; if (!W.ready || !l || W.bad || !l.load) return;
  const t = now(), s = state(), p = pos(), d = length(), ad = other(d), was = W.last;
  const moved = was && s === 1 && was.s === 1 ? p - was.p : 0, dt = was ? (t - was.t) / 1000 : 0, moving = moved > dt * .3 && moved < dt * 3; W.last = {t, s, p, ad};
  if (!l.shown) { if (s === 1 || s === 3) act("pauseVideo"); return; }
  if (s === 0 || W.ended) return;
  // 유튜브 플레이어의 막대를 직접 옮김
  if (was && !ad && !was.ad && t - W.cmd > 1500 && [1, 2, 3].includes(was.s) && Math.abs(p - was.p - (was.s === 1 ? dt * ask("getPlaybackRate", 1) : 0)) > 1.5 && (s === 2 || s === 1 || s === 3)) { W.cmd = t; release(); return said("seek"); }
  if (moving && !ad) {
    W.stuck = t;
    if (!l.follow) { if (t - W.cmd > 700) said("at", {dur: Math.round(d * 1000)}); return; }
  }
  if (!l.follow) {
    if (l.wait) { if (s === 1) act("pauseVideo"); return; }
    if (s === 2 && l.playing && t - W.cmd > 1500) { W.cmd = t; said("pause"); }      // 누른 때를 놓쳤어도 멈춰 있으면
    return;
  }
  if (l.mine || !l.playing) { if (s === 1 && t - W.cmd > 700 && !W.hold) act("pauseVideo"); return; }
  if (W.hold || t - W.cmd < 300) return;
  if (s === 2 || s === 5 || s === -1) { if (t - W.cmd > 1200) act("playVideo"); if (t - (W.stuck || W.wait) > 3000) said("catching"); return; }
  if (!moving || ad) { if (t - (W.stuck || W.wait) > 1500) said("catching"); return; }      // 광고나 버퍼링: 자리를 자꾸 옮기지 않고 기다렸다가 따라감
  const off = p - goal(), rate = ask("getPlaybackRate", 1), can = (ask("getAvailablePlaybackRates", [1]) || [1]).includes(FAST);
  if (W.went) { if (off > -4) W.lead[W.went] = Math.max(0, Math.min(4, W.lead[W.went] - off * .7)); W.went = ""; }      // 옮기는 데 걸린 시간을 배움
  if (Math.abs(off) <= NEAR) { if (rate !== 1 && off > -.06) speed(1); said("moving"); }
  else if (off > 0 && off <= FAR) { speed(1); W.hold = 1; act("pauseVideo"); W.holdT = setTimeout(() => { W.hold = 0; if (W.line?.playing && !W.line.mine && W.line.shown) act("playVideo"); }, off * 1000); }
  else if (off < 0 && off >= -FAR && can) { speed(FAST); if (off < -1) said("catching"); }
  else if (t - W.sought > 4000) { said("catching"); seek(goal() + W.lead.seek); }
}
function changed(s) {
  const l = W.line, t = now(); if (!l || W.bad) return;
  if (s === 0) { if (!W.ended && !other(length())) { W.ended = true; said("ended", {dur: Math.round(length() * 1000)}); } return; }
  if (s === 1) W.ended = false;
  if (!l.shown) { if (s === 1) act("pauseVideo"); return; }
  if (!l.follow && !(l.begun && !l.wait) || t - W.cmd < 700 || W.hold || other(length())) return;
  // 플레이어의 단추를 직접 누름. 끝나기 직전의 멈춤은 빼고
  if (s === 2 && l.playing && !l.mine && length() - pos() > 1) { const j = l.jump; setTimeout(() => { if (state() === 2 && W.line.jump === j && now() - W.cmd > 700) { W.cmd = now() + 400; said("pause"); } }, 250); }
  else if (s === 1 && (!l.playing || l.mine)) { W.cmd = t; said("play"); }
}
addEventListener("message", (e) => {
  if (e.origin !== APP || e.source !== parent || !e.data) return; const m = e.data;
  if (m.c === "line") { if (typeof m.id === "string" && /^[\w-]{11}$/.test(m.id)) take(m); }
  else if (m.c === "again") { if (W.ready) act("playVideo"); }
  else if (m.c === "end") { W.line = null; W.load = 0; release(); if (W.ready) act("stopVideo"); }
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
