<# :
@echo off
chcp 65001 >nul
set "KARLY_CHECK_FILE=%~f0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t=[IO.File]::ReadAllText($env:KARLY_CHECK_FILE,[Text.Encoding]::UTF8); Invoke-Expression $t"
exit /b
#>
# Karly 확인 창 (윈도우). 유튜브 영상과 인기차트가 앱 같은 창에서 되는지 보고 끝나는 파일이에요. 까는 것도 남기는 것도 없어요.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$tmp = $null
try {
  Write-Host '확인 창이 열려요. 2분쯤 걸리고, 이 검은 창은 저절로 닫혀요.'
  $spots = @("$env:LOCALAPPDATA\Programs\Karly Music Player")
  $spots += @(Get-Process 'Karly Music Player' -ErrorAction SilentlyContinue | ForEach-Object { if ($_.Path) { Split-Path $_.Path } })
  if ($env:KARLY_CHECK_LIB) { $lib = $env:KARLY_CHECK_LIB } else { $lib = $spots | ForEach-Object { "$_\_internal\webview\lib" } | Where-Object { Test-Path "$_\Microsoft.Web.WebView2.Core.dll" } | Select-Object -First 1 }
  if (-not $lib) { throw '이 PC에서 Karly 앱을 못 찾았어요. Karly를 켠 채로 다시 열어 주세요.' }
  $core = "$lib\Microsoft.Web.WebView2.Core.dll"; $form = "$lib\Microsoft.Web.WebView2.WinForms.dll"
  foreach ($a in 'win-x64', 'win-arm64', 'win-x86') { $env:Path += ";$lib\runtimes\$a\native" }
  Add-Type -Path $core; Add-Type -Path $form
  $code = @'
using System;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

public static class KarlyCheck
{
    public static string Fail = "";
    static string page, watch, key, result;
    static Form form;

    public static void Run(string p, string w, string dir, string saveTo)
    {
        page = p; watch = w; result = saveTo ?? "";
        key = Guid.NewGuid().ToString("N");
        ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
        TcpListener srv = new TcpListener(IPAddress.Loopback, 0);      // 이 PC 안에서만 열림
        srv.Start();
        int port = ((IPEndPoint)srv.LocalEndpoint).Port;
        Thread t = new Thread(delegate() { try { while (true) { TcpClient c = srv.AcceptTcpClient(); ThreadPool.QueueUserWorkItem(delegate { One(c); }); } } catch { } });
        t.IsBackground = true; t.Start();

        Application.EnableVisualStyles();
        form = new Form();
        form.Text = "Karly 확인 창"; form.ClientSize = new Size(980, 680); form.StartPosition = FormStartPosition.CenterScreen; form.BackColor = Color.FromArgb(14, 14, 18);
        WebView2 v = new WebView2();                                   // 앱 창(pywebview)과 같은 부품, 같은 설정
        CoreWebView2CreationProperties o = new CoreWebView2CreationProperties();
        o.UserDataFolder = dir; o.IsInPrivateModeEnabled = true; o.AdditionalBrowserArguments = "--disable-features=ElasticOverscroll --allow-file-access-from-files" + Environment.GetEnvironmentVariable("KARLY_CHECK_ARGS");
        v.CreationProperties = o; v.Dock = DockStyle.Fill; v.DefaultBackgroundColor = Color.FromArgb(255, 14, 14, 18);
        form.Controls.Add(v);
        int pid = 0;
        string url = "http://127.0.0.1:" + port + "/?k=" + key + "&os=" + Uri.EscapeDataString("Windows " + Environment.OSVersion.Version) + (result == "" ? "" : "&auto") + (Environment.GetEnvironmentVariable("KARLY_CHECK_CLICK") == null ? "" : "&click");
        v.CoreWebView2InitializationCompleted += delegate(object s, CoreWebView2InitializationCompletedEventArgs e)
        {
            if (!e.IsSuccess) { Fail = "WebView2: " + (e.InitializationException == null ? "?" : e.InitializationException.Message); form.Close(); return; }
            pid = (int)v.CoreWebView2.BrowserProcessId;
            CoreWebView2Settings q = v.CoreWebView2.Settings;
            q.AreBrowserAcceleratorKeysEnabled = false; q.AreDefaultContextMenusEnabled = false; q.AreDevToolsEnabled = false; q.IsStatusBarEnabled = false; q.IsSwipeNavigationEnabled = false;
            v.CoreWebView2.NewWindowRequested += delegate(object a, CoreWebView2NewWindowRequestedEventArgs b) { b.Handled = true; };
            v.CoreWebView2.DownloadStarting += delegate(object a, CoreWebView2DownloadStartingEventArgs b) { b.Cancel = true; };
            v.CoreWebView2.Navigate(url);
        };
        form.Shown += delegate { form.Activate(); v.EnsureCoreWebView2Async(null); };
        if (result != "")
        {
            System.Windows.Forms.Timer w2 = new System.Windows.Forms.Timer(); w2.Interval = 1000; int n = 0;
            w2.Tick += delegate { n++; if (n > 420 || File.Exists(result)) { w2.Stop(); form.Close(); } };
            w2.Start();
        }
        Application.Run(form);
        try { v.Dispose(); } catch { }
        srv.Stop();
        if (pid != 0) try { System.Diagnostics.Process.GetProcessById(pid).WaitForExit(5000); } catch { }
    }

    static void One(TcpClient c)
    {
        try
        {
            using (c)
            {
                c.ReceiveTimeout = 15000; NetworkStream s = c.GetStream();
                MemoryStream m = new MemoryStream(); byte[] b = new byte[8192]; int cut = -1;
                while (cut < 0 && m.Length < 65536) { int n = s.Read(b, 0, b.Length); if (n <= 0) return; m.Write(b, 0, n); cut = Encoding.ASCII.GetString(m.GetBuffer(), 0, (int)m.Length).IndexOf("\r\n\r\n"); }
                if (cut < 0) return;
                string head = Encoding.ASCII.GetString(m.GetBuffer(), 0, cut); string[] first = head.Split('\n')[0].Trim().Split(' ');
                if (first.Length < 2) return;
                string path = first[1].Split('?')[0]; bool ok = ("&" + first[1].Substring(path.Length).TrimStart('?') + "&").Contains("&k=" + key + "&");
                if (first[0] == "POST")
                {
                    Match l = Regex.Match(head, @"content-length:\s*(\d{1,6})", RegexOptions.IgnoreCase); int want = l.Success ? int.Parse(l.Groups[1].Value) : 0;
                    while (m.Length - cut - 4 < want) { int n = s.Read(b, 0, b.Length); if (n <= 0) break; m.Write(b, 0, n); }
                    if (!ok || path != "/done") { Send(s, "403 Forbidden", "text/plain", "no", ""); return; }
                    if (result != "") { File.WriteAllText(result + ".part", Encoding.UTF8.GetString(m.GetBuffer(), cut + 4, (int)m.Length - cut - 4)); File.Move(result + ".part", result); }
                    Send(s, "200 OK", "text/plain", "ok", ""); return;
                }
                if (path == "/watch") Send(s, "200 OK", "text/html", watch, "default-src 'none'; script-src 'unsafe-inline' https://www.youtube.com https://s.ytimg.com; style-src 'unsafe-inline'; media-src blob:; frame-src https://www.youtube.com https://www.youtube-nocookie.com; connect-src http://127.0.0.1:*");
                else if (!ok) Send(s, "403 Forbidden", "text/plain", "no", "");
                else if (path == "/") Send(s, "200 OK", "text/html", page, "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-src http://localhost:* http://127.0.0.1:*; frame-ancestors 'none'");
                else if (path == "/apple") Send(s, "200 OK", "application/json", Apple(first[1].Contains("c=us") ? "us" : "kr"), "");
                else Send(s, "404 Not Found", "text/plain", "no", "");
            }
        }
        catch { }
    }

    static void Send(NetworkStream s, string status, string kind, string body, string csp)
    {
        byte[] b = Encoding.UTF8.GetBytes(body);
        byte[] h = Encoding.ASCII.GetBytes("HTTP/1.1 " + status + "\r\nContent-Type: " + kind + "; charset=utf-8\r\nContent-Length: " + b.Length + "\r\nCache-Control: no-store\r\nConnection: close\r\n" + (csp == "" ? "" : "Content-Security-Policy: " + csp + "\r\n") + "\r\n");
        s.Write(h, 0, h.Length); s.Write(b, 0, b.Length); s.Flush();
    }

    static string Q(string t) { return "\"" + Regex.Replace(t ?? "", "[\\\\\"\\x00-\\x1f]", " ") + "\""; }
    static string Pick(string j, string name) { Match m = Regex.Match(j, "\"" + name + "\"\\s*:\\s*\"([^\"]*)\""); return m.Success ? Regex.Unescape(m.Groups[1].Value) : ""; }

    static byte[] Get(string url, out int status, out string end)
    {
        HttpWebRequest q = (HttpWebRequest)WebRequest.Create(url); q.UserAgent = "Mozilla/5.0"; q.Timeout = 10000; q.ReadWriteTimeout = 10000;
        using (HttpWebResponse r = (HttpWebResponse)q.GetResponse()) using (Stream i = r.GetResponseStream()) { MemoryStream m = new MemoryStream(); i.CopyTo(m); status = (int)r.StatusCode; end = r.ResponseUri.ToString(); return m.ToArray(); }
    }

    static string Apple(string c)
    {
        string url = "https://rss.marketingtools.apple.com/api/v2/" + c + "/music/most-played/50/songs.json"; int st; string end;
        try
        {
            string j = Encoding.UTF8.GetString(Get(url, out st, out end)); int n = Regex.Matches(j, "\"artistName\"\\s*:").Count; int at = j.IndexOf("\"results\""); string rest = at < 0 ? "" : j.Substring(at); string art = Pick(rest, "artworkUrl100").Replace("\\/", "/"), cover = "";
            try { int s2; string e2; cover = Get(art, out s2, out e2).Length.ToString(); cover = s2 + " " + cover; } catch (Exception e) { cover = e.Message; }
            return "{\"url\":" + Q(url) + ",\"status\":" + st + ",\"end\":" + Q(end) + ",\"count\":" + n + ",\"updated\":" + Q(Pick(j, "updated")) + ",\"first\":" + Q(Pick(rest, "name")) + ",\"by\":" + Q(Pick(rest, "artistName")) + ",\"art\":" + Q(art) + ",\"cover\":" + Q(cover) + "}";
        }
        catch (WebException e) { HttpWebResponse r = e.Response as HttpWebResponse; return "{\"status\":" + (r == null ? 0 : (int)r.StatusCode) + ",\"error\":" + Q(e.Message) + "}"; }
        catch (Exception e) { return "{\"error\":" + Q(e.GetType().Name + " " + e.Message) + "}"; }
    }
}
'@
  $page = @'
<!doctype html><html lang="ko"><meta charset="utf-8"><title>Karly 확인 창</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0E0E12;color:#eee;font:15px/1.55 "Pretendard","Malgun Gothic","Apple SD Gothic Neo","Noto Sans CJK KR",sans-serif;height:100vh;display:flex;flex-direction:column;overflow:hidden}
header{padding:14px 20px 10px}h1{font-size:19px;margin:0 0 2px}#now{color:#b9b6c8}#bar{height:4px;background:#26252f}#bar i{display:block;height:100%;width:0;background:#9b7bff;transition:width .4s}
#stage{flex:1;min-height:0;background:#000;display:flex}#stage iframe{flex:1;border:0;width:100%;height:100%}
#ask,#out{flex:1;min-height:0;display:none;padding:22px 24px;overflow:auto}body.ask #stage{flex:0 0 190px}body.ask #ask,body.out #out{display:block}body.out #stage{display:none}
button{font:inherit;font-weight:600;color:#fff;background:#3a3750;border:0;border-radius:9px;padding:11px 20px;margin:0 8px 8px 0;cursor:pointer}button.main{background:#7d5cf0}button:focus-visible{outline:2px solid #fff}
.q{font-size:18px;font-weight:600;margin:0 0 12px}.small{color:#a9a6b8;font-size:13px}
#list{margin:0 0 14px;padding:0;list-style:none}#list li{display:flex;gap:10px;padding:5px 0;border-bottom:1px solid #22212b}#list b{flex:0 0 auto;width:3.2em;text-align:center;border-radius:6px;height:1.6em;line-height:1.6em}
.y{background:#1f5a3c}.n{background:#7a2836}.u{background:#4b4860}
#raw{white-space:pre-wrap;word-break:break-all;font:11px/1.45 ui-monospace,Consolas,Menlo,monospace;color:#8f8ca0;margin:12px 0 0}
</style>
<header><h1>Karly 확인 창</h1><div id="now">시작하는 중이에요</div></header><div id="bar"><i></i></div>
<div id="stage"></div>
<div id="ask"><p class="q" id="q"></p><div id="a"></div><p class="small" id="qs"></p></div>
<div id="out"><ul id="list"></ul><button class="main" id="copy">결과 복사</button><span class="small" id="copied">이 화면을 사진으로 찍어 보내 주셔도 돼요. 창을 닫으면 끝이고, 이 컴퓨터에 남는 것은 없어요.</span><pre id="raw"></pre></div>
<script>"use strict";
const $=i=>document.getElementById(i),wait=t=>new Promise(r=>setTimeout(r,t)),PORT=location.port,KEY=new URLSearchParams(location.search).get("k"),WHERE=new URLSearchParams(location.search).get("os")||"";
const AUTO=new URLSearchParams(location.search).has("auto");       // 우리 시험용: 묻는 말에 저절로 답함
const R=[],RAW=[],T0=performance.now();                       // R: 사람이 읽는 줄 [y|n|u, 글], RAW: 만드는 사람이 볼 것
const add=(m,t)=>R.push([m,t]),raw=t=>RAW.push(t),sec=x=>(Math.round(x*10)/10)+"초";
const MV=[["9bZkp7q19f0","PSY"],["gdZLi9oWNZg","HYBE"],["4TWR90KJl84","SM"],["6ZUIwj3FgUY","스타쉽"],["yXQViqx6GMY","소니"],["ArmDp-zijuc","HYBE 2"]];
const BASE=["M7lc1UVf-VE","aqz-KE-bpKQ","jNQXAC9IVRw"];
const step=(n,t)=>{$("bar").firstElementChild.style.width=n+"%";$("now").textContent=t};
const WHY={2:"번호가 이상함",5:"플레이어 오류",100:"없는 영상",101:"다른 곳에서 틀기를 막음",150:"다른 곳에서 틀기를 막음",153:"플레이어 설정 오류"};
class View{                                                    // 영상 칸 하나. 늘 하나만 있음
  constructor(id,o={}){this.origin=`http://${o.at||"localhost"}:${PORT}`;this.log=[];this.last=null;this.h={};this.err=null;this.t0=performance.now();
    this.f=document.createElement("iframe");this.f.allow="autoplay; fullscreen; encrypted-media; picture-in-picture";this.f.allowFullscreen=true;
    this.on=e=>{if(e.source!==this.f.contentWindow||e.origin!==this.origin)return;const m=e.data||{};if(m.t==="tick"){this.last=m;this.log.push([this.now(),m.s,m.p,m.d])}else{this.h[m.t]=m;this.log.push([this.now(),m.t,m.code??m.s??m.r??""]);if(m.t==="err")this.err=m.code}};
    addEventListener("message",this.on);$("stage").replaceChildren(this.f);this.f.src=`${this.origin}/watch#${id},${o.host||""}`}
  now(){return Math.round(performance.now()-this.t0)/1000}
  do(c,v){this.f.contentWindow.postMessage({c,v},this.origin)}
  async until(f,t){const e=performance.now()+t*1000;while(performance.now()<e){if(f(this))return true;if(this.err!==null||this.h.noapi)return false;await wait(50)}return false}
  moving(from){return this.last&&this.last.s===1&&this.last.p>from+.4}
  end(){removeEventListener("message",this.on);this.f.remove()}
  short(){let out=[],k="";for(const [t,a,p,d] of this.log){const now=typeof a==="number"?`${a}/${Math.round(d||0)}/${p>0?"+":"0"}`:a+p;if(now!==k)out.push(`${t.toFixed(1)}:${typeof a==="number"?`상태${a} 자리${(p||0).toFixed(1)} 길이${Math.round(d||0)}`:a+(p!==""?"="+p:"")}`);k=now}return out.slice(0,40).join(" | ")}
}
async function get(u,t=12){const c=new AbortController(),i=setTimeout(()=>c.abort(),t*1000);try{const r=await fetch(u+(u.includes("?")?"&":"?")+"k="+KEY,{signal:c.signal});return await r.json()}catch(e){return {error:String(e).slice(0,80)}}finally{clearTimeout(i)}}
async function apple(){
  for(const [c,n] of [["kr","한국"],["us","미국"]]){const r=await get("/apple?c="+c);const ok=r.status===200&&r.count>0;
    add(ok?"y":"n",ok?`애플 인기차트(${n}): 열려요, ${r.count}곡`:`애플 인기차트(${n}): 안 열려요 (${r.error||"답 "+r.status})`);raw(`애플 ${c}: ${JSON.stringify(r).slice(0,420)}`)}}
async function open1(id,o){const v=new View(id,o);await v.until(x=>x.h.ready,15);return v}
async function start(v,sound){                                 // 틀고 자리가 정말 움직이는지
  const a=v.now();v.do("play");await v.until(x=>x.moving(0)||sound&&x.h.blocked,sound?9:12);return v.moving(0)?v.now()-a:null}
let HUSH=false;                                                // 소리를 끈 채로만 저절로 시작하는 창
async function first(){
  step(8,"유튜브 영상을 열어 보는 중이에요. 소리가 조금 나와요");
  let v,h,iso=true,tried=[];
  for(const id of BASE){                                        // 그 영상만 막혔을 수 있어서 셋까지
    v=await open1(id);if(!h){h=v.h.here||{};if(!v.h.tone)await v.until(x=>x.h.tone,2);const tn=v.h.tone||{};add(tn.ok?"y":"n",`소리를 켠 채 저절로 시작(우리 소리): ${tn.ok?"돼요":"막혀요"}`);raw(`우리 소리: ${tn.ok?"됨":tn.why||"답이 없음"}${CLICK?", 누른 뒤":""}`);iso=h.peek==="막힘"&&(v.h.api_try||{}).api==="막힘"&&!/k=/.test(h.ref||"");
      raw(`칸: 앱 화면 엿보기 ${h.peek}, 앱에 부탁 ${(v.h.api_try||{}).api}, 앞 주소 ${h.ref}, RTC ${h.rtc}, 화면 고르기 ${h.cap}, 전체 화면 ${h.full}, 안전 ${h.secure}`)}
    if(v.h.ready&&v.err===null)await start(v,true);
    if(v.h.ready&&v.err===null)break;
    if(AUTO)await wait(4000);
    tried.push(v.err);raw(`첫 영상 ${id}: ${v.h.noapi?"유튜브 스크립트를 못 받음":"오류 "+v.err} ${v.short()}`);const why=v.h.noapi?"유튜브에 닿지 않았어요":v.err!==null?`오류 ${v.err} ${WHY[v.err]||""}`:"15초 안에 안 열렸어요",own=[100,101,150].includes(v.err);v.end();v=null;
    if(own&&id!==BASE[BASE.length-1])continue;
    let other=null;
    if(!own)for(const [n,o] of [["127.0.0.1에서",{at:"127.0.0.1"}],["쿠키 없는 주소로",{host:"https://www.youtube-nocookie.com"}]]){
      const w=await open1(id,o),t=w.h.ready&&w.err===null?await start(w,true):null;raw(`${n}: ${t===null?"안 됨 오류 "+w.err:"됨 "+sec(t)} ${w.short()}`);if(t!==null&&!other)other=n;w.end()}
    add("n",`유튜브 공식 플레이어: ${own?"뜨는데, 유튜브가 이 인터넷에서는 영상을 안 틀어 줘요":"안 나와요"} (${why})`+(other?`. ${other}는 나와요`:""));add(iso?"y":"n",`영상 칸이 앱을 못 엿보는지: ${iso?"막혀 있어요":"안 막혔어요"}`);return own?"막힘":false}
  // 여기까지 오면 플레이어는 떴음. start가 한 번 불렸음
  let ok=v.moving(0)||!v.h.blocked&&await v.until(x=>x.moving(0),1),quiet=false;
  if(!ok){v.do("mute");ok=await start(v)!==null;HUSH=quiet=ok}
  add(ok?"y":"u",ok?"유튜브 공식 플레이어: 앱 창 안에서 나와요":"유튜브 공식 플레이어: 뜨기는 하는데 저절로 시작은 안 해요");
  add(ok&&!quiet&&v.last&&!v.last.m?"y":"n",ok&&!quiet?"저절로 시작: 소리까지 돼요":ok?"저절로 시작: 소리를 끈 채로만 돼요":"저절로 시작: 눌러야 시작해요");
  add(iso?"y":"n",`영상 칸이 앱을 못 엿보는지: ${iso?"막혀 있어요":"안 막혔어요"}`);
  if(ok){step(18,"자리 옮기기와 배속을 보는 중이에요");
    const lag=[];for(const at of v.last.d>200?[60,150,90]:[5,14,9]){const a=v.now();v.do("seek",at);const g=await v.until(x=>x.last&&x.last.s===1&&x.last.p>at+.15&&x.last.p<at+15,8);lag.push(g?Math.max(0,v.now()-a-(v.last.p-at)):null)}
    const fine=lag.every(x=>x!==null);add(fine?"y":"n",fine?`자리 옮기기: 돼요. 다시 나오기까지 ${lag.map(sec).join(", ")}`:"자리 옮기기: 안 될 때가 있어요");
    v.do("rate",1.25);await wait(700);const p=v.last.p,t=v.now();await wait(4000);const speed=(v.last.p-p)/(v.now()-t);add(speed>1.15&&speed<1.35?"y":"n",`조금 빠르게 따라가기(1.25배): ${speed>1.15&&speed<1.35?"돼요":"안 돼요"}`);raw(`1.25배로 잰 빠르기 ${speed.toFixed(3)}`);v.do("rate",1);
    v.do("pause");await wait(600);const q=v.last;await wait(700);add(q.s===2&&Math.abs(v.last.p-q.p)<.15?"y":"n",`멈추기: ${q.s===2?"돼요":"안 돼요"}`)}
  raw(`첫 영상: ${v.short()}`);v.end();return ok}
async function music(){
  let good=[],bad=[],ads=[],n=0;
  for(const [id,who] of MV){step(30+n*10,`뮤직비디오 ${++n}/${MV.length}를 보는 중이에요. 광고가 나오면 그냥 두세요`);
    const v=await open1(id),a=v.now();let t=null;if(v.h.ready&&v.err===null){if(HUSH)v.do("mute");v.do("play");if(await v.until(x=>x.moving(0),n<3?45:20))t=v.now()-a}
    const name=(v.last&&v.last.title||(v.h.ready||{}).title||who).slice(0,34);
    if(t!==null){await wait(1500);good.push(name);if(t>4)ads.push(`${who} ${sec(t)}`)}else if(v.err===100)raw(`${who} ${id}: 없는 번호라 셈에서 뺌`);else bad.push(`${name} (${v.err!==null?`${v.err} ${WHY[v.err]||""}`:"시간 안에 안 나옴"})`);
    raw(`${who} ${id}: ${t!==null?"나옴 "+sec(t):"안 나옴 "+v.err} ${v.short()}`);v.end()}
  add(bad.length?good.length?"u":"n":"y",`소속사 뮤직비디오: ${good.length+bad.length}개 가운데 ${good.length}개 나와요`+(bad.length?`. 안 나온 것: ${bad.join(", ")}`:""));
  if(ads.length)raw(`늦게 시작함(광고일 수 있음): ${ads.join(", ")}`)}
function have(){
  const d=!!(navigator.mediaDevices&&navigator.mediaDevices.getDisplayMedia),r=typeof RTCPeerConnection==="function";let ch="";
  if(r)try{const p=new RTCPeerConnection();p.createDataChannel("x");ch=", 자료 통로 있음";p.close()}catch(e){ch=", 자료 통로 안 됨 "+String(e).slice(0,60)}
  add(r?"y":"n",`다음 버전에 쓸 것, PC끼리 바로 잇기: ${r?"있어요":"없어요"}`);add(d?"y":"n",`다음 버전에 쓸 것, 화면 공유: ${d?"있어요":"없어요"}`);
  const x=document.createElement("video");raw(`RTC ${r}${ch}, 화면 고르기 ${d}, mp4 ${x.canPlayType('video/mp4; codecs="avc1.640028, mp4a.40.2"')}, hevc ${x.canPlayType('video/mp4; codecs="hvc1.1.6.L120.90"')}, MSE ${typeof MediaSource}/${typeof ManagedMediaSource}`)}
const ask=(q,a,s="")=>new Promise(r=>{if(AUTO)setTimeout(()=>$("a").firstElementChild.click(),300);document.body.className="ask";$("q").textContent=q;$("qs").textContent=s;$("a").replaceChildren(...a.map(([t,v,f])=>{const b=document.createElement("button");b.textContent=t;b.onclick=()=>r(f?f():v);return b}))});
function big(){                                               // 누른 바로 그때 불러야 함
  const s=$("stage"),f=s.requestFullscreen||s.webkitRequestFullscreen,a=[innerWidth,innerHeight],E=()=>document.fullscreenElement||document.webkitFullscreenElement;
  if(!f)return Promise.resolve({ok:false,why:"기능이 없음"});let p;try{p=Promise.resolve(f.call(s))}catch(e){return Promise.resolve({ok:false,why:String(e).slice(0,80)})}
  return Promise.race([p.then(()=>wait(1800)).then(()=>({ok:!!E(),from:a,to:[innerWidth,innerHeight],screen:[screen.width,screen.height]})),wait(4000).then(()=>({ok:!!E(),why:"답이 없음"}))]).catch(e=>({ok:false,why:String(e).slice(0,80)})).then(async r=>{try{if(E())await (document.exitFullscreen||document.webkitExitFullscreen).call(document)}catch(e){}return r})}
function text(){return ["Karly 확인 결과",...R.map(([m,t])=>`${{y:"[됨]",n:"[안 됨]",u:"[반반]"}[m]} ${t}`),"","자세한 기록",...RAW].join("\n")}
function show(){step(100,"다 봤어요. 아래를 사진으로 찍거나 복사해서 보내 주세요");document.body.className="out";
  $("list").replaceChildren(...R.map(([m,t])=>{const l=document.createElement("li"),b=document.createElement("b"),s=document.createElement("span");b.className=m;b.textContent={y:"됨",n:"안 됨",u:"반반"}[m];s.textContent=t;l.append(b,s);return l}));$("raw").textContent="자세한 기록\n"+RAW.join("\n");
  $("copy").onclick=async()=>{let ok=false;try{await navigator.clipboard.writeText(text());ok=true}catch(e){const a=document.createElement("textarea");a.value=text();document.body.append(a);a.select();try{ok=document.execCommand("copy")}catch(x){}a.remove()}$("copied").textContent=ok?"복사했어요. 채팅에 붙여넣어 주세요. 창을 닫으면 끝이에요.":"복사가 안 돼요. 사진으로 찍어 보내 주세요."}}
const CLICK=new URLSearchParams(location.search).has("click");      // 우리 시험용: 한 번 누른 뒤에 시작함
async function main(){
  if(CLICK){$("now").textContent="아무 데나 눌러 주세요";await new Promise(r=>addEventListener("pointerup",r,{once:true}))}
  raw(`${WHERE} | ${navigator.userAgent}`);raw(`창 ${innerWidth}x${innerHeight}, 화면 ${screen.width}x${screen.height} x${devicePixelRatio}`);
  const safe=async(n,f)=>{try{return await f()}catch(e){add("n",`${n}: 확인하다 멈췄어요`);raw(`${n} 멈춤: ${String(e&&e.stack||e).slice(0,300)}`);return false}};
  step(3,"인기차트를 열어 보는 중이에요");await safe("애플 인기차트",apple);
  const ok=await safe("유튜브",first);if(ok)await safe("뮤직비디오",music);await safe("다음 버전에 쓸 것",have);
  step(94,"거의 끝났어요");
  if(ok&&ok!=="막힘"){new View("M7lc1UVf-VE");const s=await ask("방금 영상 소리가 들렸나요?",[["들렸어요","들림"],["안 들렸어요","안 들림"]]);
    let f=null;const go=v=>()=>{f=big();return v},a=await ask("영상 앞에 광고가 나온 적이 있나요?",[["나왔어요","나옴",go("나옴")],["안 나왔어요","안 나옴",go("안 나옴")]],"누르면 화면이 2초쯤 커졌다가 돌아와요. 크게 보기도 같이 보는 거예요.");
    f=await f;add(s==="들림"?"y":"n",`소리: 귀로 ${s==="들림"?"들렸어요":"안 들렸어요"}`);add(f.ok?"y":"n",`크게 보기: ${f.ok?"돼요":"안 돼요 ("+f.why+")"}`);raw(`광고 ${a}, 크게 보기 ${JSON.stringify(f)}`);add("u",`광고: ${a==="나옴"?"나왔어요":"이번에는 안 나왔어요"}`)}
  raw(`걸린 시간 ${sec((performance.now()-T0)/1000)}`);show();fetch("/done?k="+KEY,{method:"POST",body:text()}).catch(()=>{})}
main();
</script></html>
'@
  $watch = @'
<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="referrer" content="strict-origin-when-cross-origin"><style>html,body,#p{margin:0;width:100%;height:100%;background:#000;overflow:hidden}iframe{display:block;border:0;width:100%;height:100%}</style><div id="p"></div>
<script>
"use strict";
const APP="http://127.0.0.1:"+location.port,[ID,HOST]=location.hash.slice(1).split(",");let P=null;
const say=(t,o={})=>parent.postMessage({t,...o},APP);
const g=(f,d=null)=>{try{return P&&P[f]?P[f]():d}catch(e){return d}};
let peek="막힘";try{peek=parent.location.href?"보임":"막힘"}catch(e){}
say("here",{peek,ref:document.referrer,rtc:typeof RTCPeerConnection,cap:!!(navigator.mediaDevices&&navigator.mediaDevices.getDisplayMedia),full:!!(document.fullscreenEnabled||document.webkitFullscreenEnabled),secure:isSecureContext});
fetch(APP+"/api/x",{method:"POST"}).then(r=>"답이 옴 "+r.status,()=>"막힘").then(api=>say("api_try",{api}));
// 우리가 만든 0.4초 소리로: 누른 적 없는 칸에서 소리가 저절로 나는지
{const n=8000*.4|0,b=new DataView(new ArrayBuffer(44+n*2)),w=(o,t)=>[...t].forEach((c,i)=>b.setUint8(o+i,c.charCodeAt(0)));w(0,"RIFF");b.setUint32(4,36+n*2,true);w(8,"WAVEfmt ");b.setUint32(16,16,true);b.setUint16(20,1,true);b.setUint16(22,1,true);b.setUint32(24,8000,true);b.setUint32(28,16000,true);b.setUint16(32,2,true);b.setUint16(34,16,true);w(36,"data");b.setUint32(40,n*2,true);
for(let i=0;i<n;i++)b.setInt16(44+i*2,600*Math.sin(i*330*2*Math.PI/8000),true);const a=new Audio(URL.createObjectURL(new Blob([b.buffer],{type:"audio/wav"})));a.play().then(()=>say("tone",{ok:true}),e=>say("tone",{ok:false,why:e.name}))}
addEventListener("message",e=>{if(e.origin!==APP||e.source!==parent||!P)return;const m=e.data||{};
  try{({play:()=>P.playVideo(),pause:()=>P.pauseVideo(),seek:()=>P.seekTo(m.v,true),rate:()=>P.setPlaybackRate(m.v),mute:()=>P.mute(),stop:()=>P.stopVideo()})[m.c]()}catch(x){say("bad",{c:m.c,m:String(x).slice(0,80)})}});
window.onYouTubeIframeAPIReady=()=>{say("api");
  P=new YT.Player("p",{videoId:ID,host:HOST||"https://www.youtube.com",playerVars:{autoplay:0,playsinline:1,rel:0,origin:location.origin},events:{
    onReady:()=>{g("getIframeSrc");try{P.unMute();P.setVolume(20)}catch(e){}say("ready",{title:(g("getVideoData",{})||{}).title||""})},
    onError:e=>say("err",{code:e.data}),onStateChange:e=>say("state",{s:e.data}),onAutoplayBlocked:()=>say("blocked"),onPlaybackRateChange:e=>say("rate",{r:e.data})}})};
setInterval(()=>{if(P&&P.getPlayerState)say("tick",{s:g("getPlayerState"),p:g("getCurrentTime",0),d:g("getDuration",0),m:g("isMuted"),v:g("getVolume"),r:g("getPlaybackRate"),title:(g("getVideoData",{})||{}).title||""})},200);
const s=document.createElement("script");s.src="https://www.youtube.com/iframe_api";s.onerror=()=>say("noapi");document.head.append(s);
</script></html>
'@
  # 방금 연 부품을 새로 만든 코드가 찾을 수 있게 이어 줌
  $find = [ResolveEventHandler] { param($s, $e) foreach ($a in [AppDomain]::CurrentDomain.GetAssemblies()) { if ($a.FullName -eq $e.Name) { return $a } } }
  [AppDomain]::CurrentDomain.add_AssemblyResolve($find)
  Add-Type -IgnoreWarnings -TypeDefinition $code -ReferencedAssemblies $core, $form, System.Windows.Forms, System.Drawing, System
  $tmp = Join-Path ([IO.Path]::GetTempPath()) ('karly-check-' + [Guid]::NewGuid().ToString('N').Substring(0, 8))
  [KarlyCheck]::Run($page, $watch, $tmp, [string]$env:KARLY_CHECK_OUT)
  if ([KarlyCheck]::Fail) { throw [KarlyCheck]::Fail }
} catch {
  $m = "확인 창을 못 열었어요. 이 창을 사진으로 찍어 보내 주세요.`n`n" + $_.Exception.Message
  if ($_.Exception.InnerException) { $m += "`n" + $_.Exception.InnerException.Message }
  if ($env:KARLY_CHECK_OUT) { Write-Host $m; [IO.File]::WriteAllText($env:KARLY_CHECK_OUT, $m) } else { [void][Windows.Forms.MessageBox]::Show($m, 'Karly 확인 창') }
} finally {
  if ($tmp) { for ($i = 0; $i -lt 20 -and (Test-Path $tmp); $i++) { Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue; if (Test-Path $tmp) { Start-Sleep -Milliseconds 300 } } }
}
