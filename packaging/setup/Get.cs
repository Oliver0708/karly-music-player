// 작은 설치 파일이 나머지를 받는 일. 우리 GitHub의 릴리스에서만, https로만 받음
//   releases/latest의 부품표(….json)에서 가장 새 버전과 짐(….pack)의 크기, sha256을 읽고 → 그 버전의 짐을 받음 → sha256이 맞을 때만 씀
// 끊기면 받던 글자부터 이어 받음. 받다 만 것은 캐시 폴더에만 있고, 창을 닫거나 취소하면 지움. 컴퓨터가 꺼졌을 때만 남아서 다음에 이어 받음(앱이 켜질 때도 치움)
using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.NetworkInformation;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

namespace Karly
{
    class Broken : Exception           // 잠깐 안 되는 것: 다시 해 보면 됨. 글은 화면에 보일 까닭
    {
        public Broken(string why) : base(why) { }
    }
    class Missing : Exception { }      // 그 파일이 없음

    static class Web
    {
        static volatile HttpWebRequest now;
        const int Wait = 15000;

        static bool Allowed(Uri u)
        {
            return u.Scheme == "https" && u.IsDefaultPort && u.UserInfo == "" && (u.Host == "github.com" || u.Host.EndsWith(".githubusercontent.com"));
        }

        public static void Abort() { var r = now; if (r != null) try { r.Abort(); } catch (Exception) { } }

        // 넘겨주는 곳을 하나하나 보고 엶. 우리가 아는 곳이 아니면(와이파이 로그인 화면 등) 끊긴 것으로 침
        static HttpWebResponse Open(string url, long from)
        {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            var u = new Uri(url);
            for (int i = 0; i < 6; i++)
            {
                if (!Allowed(u)) { Log.Add("GitHub 밖으로 넘김: " + u.Host); throw new Broken("GitHub에 이어지지 않아요"); }
                var q = now = (HttpWebRequest)WebRequest.Create(u);
                q.AllowAutoRedirect = false; q.Timeout = Wait; q.ReadWriteTimeout = Wait; q.UserAgent = "KarlyPlayer"; q.Accept = "application/octet-stream";
                if (from > 0) q.AddRange(from);
                HttpWebResponse r;
                try { r = (HttpWebResponse)q.GetResponse(); }
                catch (WebException e)
                {
                    using (var bad = e.Response as HttpWebResponse)
                    {
                        Log.Add("받기: " + e.Status + (bad != null ? " " + (int)bad.StatusCode : ""));
                        if (bad == null) throw new Broken(e.Status == WebExceptionStatus.TrustFailure || e.Status == WebExceptionStatus.SecureChannelFailure ? "GitHub에 안전하게 이어지지 않아요" : "인터넷이 끊겼어요");
                        if (bad.StatusCode == HttpStatusCode.NotFound || bad.StatusCode == HttpStatusCode.Gone) throw new Missing();
                        throw new Broken("GitHub이 잠깐 답하지 않아요");
                    }
                }
                int c = (int)r.StatusCode;
                if (c < 300 || c > 399) return r;
                string to = r.Headers["Location"];
                r.Close();
                if (string.IsNullOrEmpty(to) || !Uri.TryCreate(u, to, out u)) throw new Broken("GitHub이 잠깐 답하지 않아요");
            }
            throw new Broken("GitHub이 잠깐 답하지 않아요");
        }

        // 다시 해 볼 때까지 쉼. 인터넷이 돌아오면 바로
        public static void Rest(int tries, Func<bool> stop)
        {
            bool off = !NetworkInterface.GetIsNetworkAvailable();
            for (int i = 0, n = Math.Min(tries, 5) * 5; i < n; i++)
            {
                if (stop()) throw new Cancelled();
                Thread.Sleep(200);
                if (off && NetworkInterface.GetIsNetworkAvailable()) return;
            }
        }

        public static byte[] Small(string url, int most)
        {
            var q = Open(url, 0);
            using (q) using (Stream s = q.GetResponseStream())
            {
                var o = new MemoryStream(); var b = new byte[1 << 15];
                try { for (int k; (k = s.Read(b, 0, b.Length)) > 0;) { o.Write(b, 0, k); if (o.Length > most) throw new Broken("GitHub이 이상한 답을 줬어요"); } }
                catch (IOException) { throw new Broken("인터넷이 끊겼어요"); }
                catch (WebException) { throw new Broken("인터넷이 끊겼어요"); }
                if (q.ContentLength >= 0 && o.Length != q.ContentLength) throw new Broken("인터넷이 끊겼어요");
                return o.ToArray();
            }
        }

        // to에 받음. 이미 있으면 거기서부터. tell(받은 글자, 끊긴 까닭이나 null)
        public static void File_(string url, string to, long size, string sha, Func<bool> stop, Action<long, string> tell)
        {
            using (var f = new FileStream(to, FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.Read))
                for (int round = 0; ; round++)
                {
                    long have = f.Length > size ? 0 : f.Length;
                    if (have > 0) Log.Add("받아 둔 " + have + "부터 이어 받음");
                    if (have < size) have = Math.Max(0, have - (1 << 20));        // 컴퓨터가 갑자기 꺼지면 끝의 조금은 안 적혔을 수 있음
                    f.SetLength(have); f.Position = have; tell(have, null);
                    Get(url, f, have, size, stop, tell);
                    f.Flush();
                    if (Same(f, sha, stop)) return;
                    Log.Add("받은 파일의 지문이 다름");
                    if (round > 0) throw new Problem("받은 파일이 원래 파일과 달라요", "안전하지 않을 수 있어서 버렸어요. 조금 뒤에 다시 해 주세요.\n이 컴퓨터는 설치하기 전 그대로예요.");
                    f.SetLength(0);
                }
        }

        static void Get(string url, FileStream f, long have, long size, Func<bool> stop, Action<long, string> tell)
        {
            var b = new byte[1 << 16];
            for (int tries = 0; have < size;)
            {
                if (stop()) throw new Cancelled();
                bool disk = false;
                try
                {
                    using (HttpWebResponse r = Open(url, have))
                    using (Stream s = r.GetResponseStream())
                        try
                        {
                            if (r.StatusCode == HttpStatusCode.PartialContent)
                            {
                                if (r.Headers["Content-Range"] != "bytes " + have + "-" + (size - 1) + "/" + size) throw new Broken("GitHub이 이상한 답을 줬어요");
                            }
                            else if (have > 0) { have = 0; f.SetLength(0); }      // 이어서 주지 않는 곳: 처음부터
                            for (int k; have < size && (k = s.Read(b, 0, (int)Math.Min(b.Length, size - have))) > 0;)
                            {
                                disk = true; f.Write(b, 0, k); disk = false;
                                have += k; tries = 0; tell(have, null);
                                if (stop()) throw new Cancelled();
                            }
                        }
                        finally { if (have < size) Abort(); }               // 남은 것을 마저 읽느라 기다리지 않게
                    if (have < size) throw new Broken("인터넷이 끊겼어요");
                }
                catch (Exception e)
                {
                    if (disk || !(e is Broken || e is IOException || e is WebException)) throw;
                    if (stop()) throw new Cancelled();
                    Log.Add("끊김 " + have + ": " + e.Message);
                    tell(have, e is Broken ? e.Message : "인터넷이 끊겼어요");
                    Rest(++tries, stop);
                }
            }
        }

        static bool Same(FileStream f, string sha, Func<bool> stop)
        {
            f.Position = 0;
            using (var h = new SHA256CryptoServiceProvider())
            {
                var b = new byte[1 << 20];
                for (int k; (k = f.Read(b, 0, b.Length)) > 0;) { if (stop()) throw new Cancelled(); h.TransformBlock(b, 0, k, null, 0); }
                h.TransformFinalBlock(b, 0, 0);
                return BitConverter.ToString(h.Hash).Replace("-", "").ToLowerInvariant() == sha;
            }
        }
    }

    // 가장 새 버전. 읽고 나면 동의 화면의 크기와 부품 이야기도 그 버전의 것으로 바뀜(Info)
    static class Release
    {
        public const string Page = "/releases/latest";
        static readonly string Home = "https://github.com/" + Info.Get("repo"), Table = "Karly-Music-Player-windows.json", Pack = "Karly-Music-Player-windows.pack";
        public static volatile bool Ready;
        public static string Url, Sha;
        public static long Size;

        public static string Where_ { get { return Home + Page; } }

        public static void Load()
        {
            Dictionary<string, object> t, p, n;
            try
            {
                t = (Dictionary<string, object>)new JavaScriptSerializer { MaxJsonLength = 1 << 23 }.DeserializeObject(Encoding.UTF8.GetString(Web.Small(Home + Page + "/download/" + Table, 1 << 22)));
                var u = (Dictionary<string, object>)t["setup"];
                p = (Dictionary<string, object>)u["pack"]; n = (Dictionary<string, object>)u["sizes"];
                string v = (string)t["version"], sha = (string)p["sha256"]; long size = Convert.ToInt64(p["size"]);
                if (!Regex.IsMatch(v, @"^\d{1,4}\.\d{1,4}\.\d{1,4}\z") || !Regex.IsMatch(sha, @"^[0-9a-f]{64}\z") || size < 1 || size > 600L << 20) throw new InvalidDataException("부품표의 값");
                foreach (string k in new[] { "app", "ffmpeg", "rest", "all" }) Info.Set(k, Convert.ToInt64(n[k]).ToString());
                Info.SetText("parts.txt", (string)u["parts"]); Info.SetText("THIRD_PARTY.md", (string)u["licenses"]);
                Info.Set("version", v);
                Url = Home + "/releases/download/v" + v + "/" + Pack; Sha = sha; Size = size;
                Ready = true;
                Log.Add("가장 새 버전 " + v + ", 받을 것 " + size);
            }
            catch (Exception e)
            {
                if (e is Broken || e is Missing || e is Cancelled) throw;
                Log.Add("부품표: " + e.Message);
                throw new Broken("GitHub이 이상한 답을 줬어요");
            }
        }

        // 뒤에서 미리 읽어 둠. 될 때까지 다시. done은 읽었거나, 릴리스에 없을 때
        public static void Begin(Action<bool> done, Func<bool> stop)
        {
            var t = new Thread(() =>
            {
                for (int tries = 1; !Ready; tries++)
                    try { Load(); }
                    catch (Missing) { done(false); return; }
                    catch (Broken) { if (tries == 1) done(false); try { Web.Rest(tries, stop); } catch (Cancelled) { return; } }
                done(true);
            });
            t.IsBackground = true; t.Start();
        }
    }
}
