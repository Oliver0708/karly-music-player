// 깔고 지우는 일(화면 없음). 화면은 Screens.cs. 윈도우에 들어 있는 .NET Framework의 csc로 묶음(C# 5): packaging/build_setup.py
//
// 깔기: 동의하기 전에는 이 컴퓨터에 아무것도 안 씀.
//   짐(….pack)의 지문을 봄 → 앱 옆의 '….karly-setup'에 풂 → 새 앱을 한 번 돌려 봄(--ready-check) → 켜진 앱을 끔 → 이름만 바꿈 → 시작 메뉴와 앱 목록에 적음
//   짐은 작은 설치 파일(kind=small)이면 GitHub에서 받고(Get.cs), 큰 설치 파일(kind=setup)이면 자기 뒤에 붙어 있음. 그 뒤는 같음
//   '….karly-new'는 켜져 있는 앱이 알아서 받은 새 버전을 두는 곳이라 안 씀: 앱이 켜지고 20초쯤 뒤에 그 폴더를 비우고 제 것을 넣음(이미 나간 앱도 그럼)
//   이름을 바꾸기 전에 멈추면 전 그대로이고, 바꾸다 안 되면 쓰던 앱을 돌려놓음. 폴더 이름은 앱의 업데이트(karly_app/swap.py)와 같아서 남은 것을 서로 치움
// 지우기: 앱이 부르거나(모두 지우고 닫기), 윈도우의 '앱 제거'가 부름. 자기 폴더를 지워야 하므로 임시 폴더로 옮겨 가서 함
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using Microsoft.Win32;

namespace Karly
{
    class Problem : Exception          // 화면에 그대로 보여 줄 말
    {
        public readonly string Title;
        public Problem(string title, string text) : base(text) { Title = title; }
    }
    class Cancelled : Exception { }

    static class Info                  // 묶을 때 넣은 값(info.txt)
    {
        static readonly Dictionary<string, string> Texts = new Dictionary<string, string>(), D = Read();
        public static bool Small { get { return Get("kind") == "small"; } }
        public static void Set(string k, string v) { lock (Texts) D[k] = v; }
        public static void SetText(string name, string text) { lock (Texts) Texts[name] = text; }
        static Dictionary<string, string> Read()
        {
            return Embedded("info.txt").Split('\n').Select(l => l.TrimEnd('\r')).Where(l => l.Contains("=")).ToDictionary(l => l.Substring(0, l.IndexOf('=')), l => l.Substring(l.IndexOf('=') + 1));
        }
        public static string Text(string name) { string t; lock (Texts) if (Texts.TryGetValue(name, out t)) return t; return Embedded(name); }
        public static string Embedded(string name)
        {
            using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
            using (var r = new StreamReader(s, Encoding.UTF8)) return r.ReadToEnd();
        }
        public static string Get(string k) { string v; lock (Texts) return D.TryGetValue(k, out v) ? v : ""; }
        public static string Name { get { return Get("name"); } }
        public static string Version { get { return Get("version"); } }
        public static long Num(string k) { long n; return long.TryParse(Get(k), out n) ? n : 0; }
        public static string MB(long n) { return (n + 500000) / 1000000 + "MB"; }

        // 글 속의 {앱} {이름} {판} {전}에 말을 끼우고 뒤의 를/을, 가/이를 맞춤 (karly_app/names.py의 fit과 같은 규칙. 숫자는 읽는 소리로)
        public static string Before = "";                       // {전}: 지금 깔려 있는 버전
        public static string Fit(string text)
        {
            return Regex.Replace(text, @"\{(앱|이름|판|전)\}(이에요|예요|으로|로|을|를|은|는|이고|이|가|과|와)?", m =>
            {
                string k = m.Groups[1].Value, p = m.Groups[2].Value, name = k == "앱" ? Get("short") : k == "이름" ? Name : k == "판" ? Version : Before;
                if (p == "" || p == "이고" || name == "") return name + p;
                char c = name[name.Length - 1];
                int end = c >= 0xAC00 && c <= 0xD7A3 ? (c - 0xAC00) % 28 : c >= '0' && c <= '9' ? new[] { 21, 8, 0, 16, 0, 0, 1, 8, 8, 0 }[c - '0'] : 0;
                string[] two = new[] { "을 를", "은 는", "이 가", "과 와", "으로 로", "이에요 예요" }.Select(x => x.Split(' ')).First(x => x.Contains(p));
                return name + (end != 0 && !(end == 8 && two[0] == "으로") ? two[0] : two[1]);
            });
        }
    }

    static class Where
    {
        public const string File = "Karly Music Player";        // __init__.py의 FILE_NAME. 이름이 바뀌어도 이것은 그대로
        public static readonly string Local = Env("LOCALAPPDATA", Environment.SpecialFolder.LocalApplicationData), Roaming = Env("APPDATA", Environment.SpecialFolder.ApplicationData);
        public static readonly string App = Path.Combine(Local, "Programs", File), Set = App + ".karly-setup", New = App + ".karly-new", Old = App + ".karly-old", Exe = Path.Combine(App, File + ".exe");
        public static readonly string Menu = Path.Combine(Roaming, @"Microsoft\Windows\Start Menu\Programs"), Link = Path.Combine(Menu, Info.Name + ".lnk");
        public static readonly string[] Links = Info.Get("before").Split('|').Where(x => x != "").Select(x => Path.Combine(Menu, x + ".lnk")).ToArray();      // 옛 이름의 바로 가기
        public static readonly string Data = Path.Combine(Roaming, "Karly"), Cache = Path.Combine(Local, "Karly"), Update = Path.Combine(Cache, @"Cache\update"), Got = Path.Combine(Cache, @"Cache\setup");
        public const string Run = @"Software\Microsoft\Windows\CurrentVersion\Run", Approved = @"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run";
        public const string List = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\KarlyMusicPlayer";      // karly_app/winapp.py도 씀
        public const string Remover = @"_internal\remove.exe";
        // 설치 폴더에서 우리 것. 다른 파일이 있으면 사람이 둔 것이라 안 지움
        static readonly HashSet<string> Ours = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { File + ".exe", "_internal", "THIRD_PARTY.md", "Install.cmd", "Uninstall.cmd", "install_windows.ps1", "uninstall_windows.ps1", "desktop.ini", "Thumbs.db" };

        static string Env(string name, Environment.SpecialFolder f)
        {
            string v = Environment.GetEnvironmentVariable(name);
            return string.IsNullOrEmpty(v) ? Environment.GetFolderPath(f) : v;
        }
        public static List<string> Strangers(string folder)
        {
            return Directory.Exists(folder) ? Directory.GetFileSystemEntries(folder).Where(p => !Ours.Contains(Path.GetFileName(p))).ToList() : new List<string>();
        }
        public static bool Inside(string p, string folder) { return p.StartsWith(folder.TrimEnd('\\') + "\\", StringComparison.OrdinalIgnoreCase); }
    }

    static class Log                   // 파일로 안 남김. 안 됐을 때 '기록 복사'로만 나감
    {
        static readonly StringBuilder B = new StringBuilder();
        public static void Add(string s) { lock (B) B.AppendLine(DateTime.Now.ToString("HH:mm:ss ") + s); }
        public static string All
        {
            get
            {
                string me = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                lock (B) return Info.Name + " " + Info.Version + ", Windows " + Environment.OSVersion.Version + "\r\n" + (me.Length > 3 ? Regex.Replace(B.ToString(), Regex.Escape(me), "~", RegexOptions.IgnoreCase) : B.ToString());
            }
        }
    }

    static class Files
    {
        public static bool Gone(string p) { return !File.Exists(p) && !Directory.Exists(p); }

        // 받다 만 것과, 그것 때문에 생긴 빈 폴더를 지움
        public static void DropGot()
        {
            if (!Directory.Exists(Where.Got)) return;
            Delete(Where.Got, 3);
            foreach (string d in new[] { Path.GetDirectoryName(Where.Got), Where.Cache }) try { if (Directory.GetFileSystemEntries(d).Length > 0) return; Directory.Delete(d); } catch (Exception) { return; }
        }

        // 다른 프로그램이 잠깐 붙잡고 있을 때가 있어서 seconds 동안 다시 해 봄. last는 맨 나중에 지울 이름(앱 실행 파일: 덜 지워져도 앱이 알아보고 마저 지움)
        public static bool Delete(string p, double seconds, string last = null)
        {
            DateTime end = DateTime.UtcNow.AddSeconds(seconds);
            while (!Gone(p))
            {
                try { Tree(p, last); }
                catch (Exception e) { if (!(e is IOException || e is UnauthorizedAccessException)) throw; if (DateTime.UtcNow > end) { Log.Add("못 지움 " + p + ": " + e.Message); return false; } }
                if (Gone(p)) break;
                if (DateTime.UtcNow > end) return false;
                Thread.Sleep(400);
            }
            return true;
        }

        static void Tree(string p, string last)
        {
            FileAttributes a = File.GetAttributes(p);
            if ((a & FileAttributes.ReadOnly) != 0) File.SetAttributes(p, a & ~FileAttributes.ReadOnly);
            if ((a & FileAttributes.Directory) == 0) { File.Delete(p); return; }
            if ((a & FileAttributes.ReparsePoint) != 0) { Directory.Delete(p); return; }       // 다른 폴더로 이어진 것은 이어진 것만 끊음
            Exception first = null;
            foreach (string c in Directory.GetFileSystemEntries(p).OrderBy(x => Path.GetFileName(x) == last))
                try { if (first == null || Path.GetFileName(c) != last) Tree(c, null); } catch (Exception e) { first = first ?? e; }
            if (first != null) throw first;
            Directory.Delete(p);
        }

        public static void Move(string a, string b, double seconds)
        {
            DateTime end = DateTime.UtcNow.AddSeconds(seconds);
            while (true)
            {
                try { Directory.Move(a, b); return; }
                catch (Exception e) { if (!(e is IOException || e is UnauthorizedAccessException) || DateTime.UtcNow > end) { Log.Add("이름 바꾸기 " + Path.GetFileName(a) + " → " + Path.GetFileName(b) + ": " + e.Message); throw; } }
                Thread.Sleep(400);
            }
        }

        // 설치하거나 지우다가 도중에 꺼져서 임시 폴더에 남은 것. 지금 이 파일이 든 폴더는 빼고(Remove.Sweep이 지움)
        public static void OldTemp()
        {
            string me = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            foreach (string d in Directory.GetDirectories(Path.GetTempPath(), "KarlySetup-*"))
                if (!string.Equals(Path.GetFileName(d), Path.GetFileName(me), StringComparison.OrdinalIgnoreCase)) Delete(d, 0);
        }

        public static string Temp()
        {
            string t = Path.Combine(Path.GetTempPath(), "KarlySetup-" + Guid.NewGuid().ToString("N").Substring(0, 8));
            Directory.CreateDirectory(t);
            return t;
        }
    }

    // ---------------------------------------------------------------- 켜져 있는 Karly
    static class Running
    {
        static List<Process> In(params string[] folders)
        {
            var found = new List<Process>();
            foreach (Process p in Process.GetProcesses())
            {
                string at = PathOf(p.Id);
                if (at != null && p.Id != Process.GetCurrentProcess().Id && folders.Any(f => Where.Inside(at, f))) found.Add(p); else p.Dispose();
            }
            return found;
        }

        static string PathOf(int pid)
        {
            IntPtr h = Native.OpenProcess(0x1000, false, pid);          // PROCESS_QUERY_LIMITED_INFORMATION
            if (h == IntPtr.Zero) return null;
            try { var b = new StringBuilder(2048); int n = b.Capacity; return Native.QueryFullProcessImageName(h, 0, b, ref n) ? b.ToString() : null; }
            finally { Native.CloseHandle(h); }
        }

        // 디스코드 감시는 창이 없어서 켜져 있다고 말하지 않음
        public static bool App() { return In(Where.App).Any(p => Windows(p.Id).Count > 0); }

        static List<IntPtr> Windows(int pid)
        {
            var hs = new List<IntPtr>();
            Native.EnumWindows((h, _) =>
            {
                int q; Native.GetWindowThreadProcessId(h, out q);
                var c = new StringBuilder(200);
                if (q == pid && Native.GetClassName(h, c, 200) > 0 && c.ToString().StartsWith("WindowsForms10.Window")) hs.Add(h);
                return true;
            }, IntPtr.Zero);
            return hs;
        }

        // 감시를 멈추고, 앱에게는 컴퓨터가 꺼질 때와 같은 신호를 줘서 하던 일(설정 적기, 칼리에게 넘기기)을 마치고 끝나게 함. 안 끝나면 끔
        public static void Stop(params string[] folders)
        {
            EventWaitHandle ev;
            if (EventWaitHandle.TryOpenExisting("Local\\KarlyMusicPlayerWatchStop", System.Security.AccessControl.EventWaitHandleRights.Modify, out ev)) using (ev) ev.Set();
            DateTime end = DateTime.UtcNow.AddSeconds(12);
            var asked = new HashSet<int>();
            while (true)
            {
                List<Process> on = In(folders);
                if (on.Count == 0) return;
                foreach (Process p in on)
                    if (asked.Add(p.Id))
                        foreach (IntPtr h in Windows(p.Id))
                        {
                            IntPtr r;
                            Native.SendMessageTimeout(h, 0x11, IntPtr.Zero, (IntPtr)unchecked((int)0x80000000), 2, 3000, out r);      // WM_QUERYENDSESSION, ENDSESSION_LOGOFF
                            Native.SendMessageTimeout(h, 0x16, (IntPtr)1, (IntPtr)unchecked((int)0x80000000), 2, 8000, out r);       // WM_ENDSESSION
                        }
                if (DateTime.UtcNow > end)
                {
                    foreach (Process p in on) { Log.Add("끔: " + p.ProcessName); try { p.Kill(); } catch (Exception e) { Log.Add(e.Message); } }
                    foreach (Process p in on) try { p.WaitForExit(5000); } catch (Exception) { }
                    if (DateTime.UtcNow > end.AddSeconds(15)) return;
                }
                foreach (Process p in on) p.Dispose();
                Thread.Sleep(200);
            }
        }
    }

    // ---------------------------------------------------------------- 창을 그리는 WebView2 (윈도우 11에는 있고 10에는 없을 때가 있음)
    static class View2
    {
        const string Id = @"\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}";
        const string Url = "https://go.microsoft.com/fwlink/p/?LinkId=2124703";        // Microsoft의 Evergreen Bootstrapper

        public static bool Has()
        {
            foreach (string k in new[] { @"HKEY_LOCAL_MACHINE\SOFTWARE\WOW6432Node" + Id, @"HKEY_LOCAL_MACHINE\SOFTWARE" + Id, @"HKEY_CURRENT_USER\Software" + Id })
            {
                Version v;
                if (Version.TryParse(Registry.GetValue(k, "pv", null) as string ?? "", out v) && v.Major >= 86) return true;      // pywebview가 바라는 가장 옛것
            }
            return false;
        }

        public static void Get(string tmp, Func<bool> stop)
        {
            string f = Path.Combine(tmp, "MicrosoftEdgeWebview2Setup.exe");
            var no = new Problem("WebView2를 받지 못했어요", Info.Fit("인터넷이 되는지 보고 다시 눌러 주세요.\n이 컴퓨터는 설치하기 전 그대로예요."));
            try
            {
                ServicePointManager.SecurityProtocol |= SecurityProtocolType.Tls12;
                using (var w = new WebClient()) { var t = w.DownloadFileTaskAsync(Url, f); while (!t.Wait(200)) if (stop()) { w.CancelAsync(); try { t.Wait(3000); } catch (AggregateException) { } throw new Cancelled(); } }
            }
            catch (AggregateException e) { Log.Add("WebView2 받기: " + e.InnerException); throw no; }
            // 정말 Microsoft가 서명한 것일 때만 돌림
            if (!Native.Signed(f) || !X509Certificate.CreateFromSignedFile(f).Subject.Contains("O=Microsoft Corporation")) { Log.Add("WebView2: 서명이 맞지 않음"); throw no; }
            using (Process p = Process.Start(new ProcessStartInfo(f, "/silent /install") { UseShellExecute = false, WorkingDirectory = tmp }))
            {
                if (!p.WaitForExit(10 * 60 * 1000)) { p.Kill(); Log.Add("WebView2 설치가 안 끝남"); throw no; }
                Log.Add("WebView2 설치: " + p.ExitCode);
            }
            if (!Has()) throw no;
        }
    }

    // ---------------------------------------------------------------- 깔기
    class Install
    {
        public Action<string, double> Tell = (what, part) => { };      // 하는 일, 0~1
        public volatile bool Stop, Fixed;                              // 그만두기를 눌렀음 / 이제는 못 그만둠
        public bool LinkFailed;
        static readonly byte[] Magic = Encoding.ASCII.GetBytes("KARLYPAY");          // 파일 끝: 짐, 짐의 길이(8), sha256(32), Magic(8)
        const int Tail = 48;

        public static string Installed()                                // 깔려 있는 버전. 없으면 null, 번호를 모르면(0.2.1까지) 빈 글
        {
            if (!File.Exists(Where.Exe)) return null;
            return FileVersionInfo.GetVersionInfo(Where.Exe).ProductVersion ?? "";
        }

        public static void Fits()                                       // 이 컴퓨터에서 되는지. 묻기 전에 봄
        {
            if (!Environment.Is64BitOperatingSystem || Environment.OSVersion.Version.Major < 10)
                throw new Problem("이 윈도우에서는 안 돼요", Info.Fit("{앱}는 64비트 윈도우 10과 11에서 돌아가요."));
            object net = Registry.GetValue(@"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full", "Release", 0);
            if (!(net is int) || (int)net < 461808)                      // winready.py의 NET_472
                throw new Problem("윈도우를 먼저 업데이트해 주세요", "윈도우의 .NET Framework가 오래됐어요.\n설정의 윈도우 업데이트를 마친 뒤 다시 열어 주세요.");
        }

        void Check() { if (Stop) throw new Cancelled(); }

        static Problem Remains() { return new Problem("전에 남은 폴더를 못 치웠어요", "컴퓨터를 다시 켠 뒤 이 파일을 한 번 더 열어 주세요.\n쓰던 앱은 그대로예요."); }

        // 풀고 있는 폴더의 앱 파일을 읽기로 열어 둠. 앱은 이 폴더의 이름을 바꿀 수 있을 때만 남은 것으로 보고 치움(swap.py의 abandoned)
        FileStream hold;
        void LetGo() { if (hold != null) hold.Dispose(); hold = null; }

        public Action<long, long, string> Got = (have, size, cut) => { };        // 받은 만큼, 모두, 끊겼으면 까닭

        public void Go()
        {
            string tmp = null;
            bool made = false;
            try
            {
                Files.OldTemp();
                using (Stream load = Info.Small ? Download() : Load())
                {
                    tmp = Files.Temp();
                    List<Item> list = Contents(load);
                    Room(list.Sum(i => i.Size));
                    Check();
                    if (!View2.Has()) { Tell("Microsoft에서 WebView2를 받아 설치하고 있어요", 0.08); View2.Get(tmp, () => Stop); }
                    Check();
                    if (!Files.Gone(Where.Old) && Files.Gone(Where.App)) Files.Move(Where.Old, Where.App, 5);      // 전에 이름을 바꾸다 끊긴 것
                    if (!Files.Delete(Where.Set, 5)) throw Remains();
                    made = true;
                    Unpack(load, list);
                }
                Try(tmp);
                Check();
                Fixed = true;
                Swap();
                made = false;
                Mark();
            }
            catch (IOException e)
            {
                Log.Add(e.ToString());
                int code = e.HResult & 0xFFFF;
                if (code == 0x70 || code == 0x27) throw Full(50000000);
                throw new Problem("파일을 놓지 못했어요", "다른 프로그램이 막고 있을 수 있어요. 조금 뒤에 다시 해 주세요.\n이 컴퓨터는 설치하기 전 그대로예요.");
            }
            catch (InvalidDataException e)
            {
                Log.Add(e.ToString());
                throw new Problem("받은 파일이 온전하지 않아요", "파일이 달라져 있어서 멈췄어요. 받은 곳에서 다시 받아 주세요.\n이 컴퓨터는 설치하기 전 그대로예요.");
            }
            catch (UnauthorizedAccessException e)
            {
                Log.Add(e.ToString());
                throw new Problem("파일을 놓지 못했어요", "이 컴퓨터나 백신이 막았어요. 조금 뒤에 다시 해 주세요.\n이 컴퓨터는 설치하기 전 그대로예요.");
            }
            finally
            {
                LetGo();
                if (made) Files.Delete(Where.Set, 10);
                if (tmp != null) Files.Delete(tmp, 5);
            }
        }

        // 자기 뒤에 붙은 짐
        Stream Load()
        {
            Tell("파일이 온전한지 보고 있어요", 0);
            var bad = new Problem("받은 파일이 온전하지 않아요", "받다가 끊긴 것 같아요. 받은 곳에서 다시 받아 주세요.\n이 컴퓨터에는 아무것도 안 했어요.");
            var me = new FileStream(Assembly.GetExecutingAssembly().Location, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete);
            try
            {
                var tail = new byte[Tail];
                if (me.Length < Tail) throw bad;
                me.Seek(-Tail, SeekOrigin.End);
                for (int n = 0; n < Tail;) { int k = me.Read(tail, n, Tail - n); if (k <= 0) throw bad; n += k; }
                long size = BitConverter.ToInt64(tail, 0), from = me.Length - Tail - size;
                if (!tail.Skip(40).SequenceEqual(Magic) || size <= 0 || from <= 0) throw bad;
                var part = new Part(me, from, size);
                using (var sha = new SHA256CryptoServiceProvider())
                {
                    var b = new byte[1 << 20]; long got = 0;
                    for (int k; (k = part.Read(b, 0, b.Length)) > 0;) { Check(); sha.TransformBlock(b, 0, k, null, 0); got += k; Tell(null, 0.08 * got / size); }
                    sha.TransformFinalBlock(b, 0, 0);
                    if (!sha.Hash.SequenceEqual(tail.Skip(8).Take(32))) throw bad;
                }
                part.Position = 0;
                return part;
            }
            catch (Exception) { me.Dispose(); throw; }
        }

        // GitHub에서 받은 짐. 받다 만 것이 있으면 거기서부터
        Stream Download()
        {
            Got(0, 0, null);
            for (int gone = 0, tries = 0; ;)
                try
                {
                    if (!Release.Ready || gone > 0) Release.Load();
                    string to = Path.Combine(Where.Got, Release.Sha.Substring(0, 16) + ".part");
                    long have = File.Exists(to) ? new FileInfo(to).Length : 0;
                    Room(Info.Num("all") + Math.Max(0, Release.Size - have));
                    Directory.CreateDirectory(Where.Got);
                    foreach (string x in Directory.GetFiles(Where.Got)) if (x != to) Files.Delete(x, 1);      // 다른 버전을 받다 만 것
                    Web.File_(Release.Url, to, Release.Size, Release.Sha, () => Stop, (n, cut) => Got(n, Release.Size, cut));
                    Tell("받은 것을 풀고 있어요", 0.05);
                    return new FileStream(to, FileMode.Open, FileAccess.Read, FileShare.Read);
                }
                catch (Missing)                                          // 그 사이 릴리스가 바뀌었을 수 있어서 한 번만 다시 물음
                {
                    if (gone++ > 0) throw new Problem("지금은 받을 수 없어요", "새 버전을 올리는 중일 수 있어요. 조금 뒤에 다시 해 주세요.\n이 컴퓨터는 설치하기 전 그대로예요.");
                }
                catch (Broken e) { Check(); Got(0, 0, e.Message); Web.Rest(++tries, () => Stop); }
        }

        class Item { public long Size; public string Sha, Name; }

        // 짐의 머리: "KPK1", 목록의 길이(4), 목록(줄마다 크기, sha256, 이름). 그 뒤는 파일들을 이은 것을 한 번에 LZMA로 묶은 것
        static List<Item> Contents(Stream s)
        {
            var b = new byte[8]; Full(s, b);
            int n = BitConverter.ToInt32(b, 4);
            if (Encoding.ASCII.GetString(b, 0, 4) != "KPK1" || n <= 0 || n > 1 << 22) throw new InvalidDataException("짐의 머리");
            var t = new byte[n]; Full(s, t);
            var list = new List<Item>();
            foreach (string[] c in Encoding.UTF8.GetString(t).Split('\n').Where(x => x != "").Select(x => x.Split('\t')))
            {
                var i = new Item { Size = long.Parse(c[0]), Sha = c[1], Name = c[2].Replace('/', '\\') };
                if (i.Size < 0 || !Where.Inside(Path.GetFullPath(Path.Combine(Where.Set, i.Name)), Where.Set)) throw new InvalidDataException(i.Name);
                list.Add(i);
            }
            return list;
        }
        static void Full(Stream s, byte[] b) { for (int n = 0; n < b.Length;) { int k = s.Read(b, n, b.Length - n); if (k <= 0) throw new InvalidDataException("짐이 짧음"); n += k; } }

        static Problem Full(long more)
        {
            return new Problem("저장 공간이 모자라요", Info.MB(more + 1000000) + "를 더 비우고 다시 눌러 주세요.\n이 컴퓨터는 설치하기 전 그대로예요.");
        }

        static void Room(long size)
        {
            long need = size + 60000000, free, a, b;
            if (Native.GetDiskFreeSpaceEx(Where.Local, out free, out a, out b) && free < need) { Log.Add("빈 자리 " + free + ", 필요 " + need); throw Full(need - free); }
        }

        // 앱 실행 파일이 맨 앞에 있음(build_setup.py): 도중에 끊겨도 앱과 이 파일이 '우리가 풀다 만 것'인 줄 알아봄
        void Unpack(Stream load, List<Item> list)
        {
            long all = Math.Max(1, list.Sum(i => i.Size)), done = 0, left = 0;
            int at = -1;
            FileStream o = null; SHA256 sha = null;
            Action next = () =>                                          // 다 쓴 파일을 닫으며 지문을 보고, 다음 파일을 엶(빈 파일은 만들고 지나감)
            {
                while (left == 0)
                {
                    if (o != null)
                    {
                        o.Dispose(); o = null;
                        sha.TransformFinalBlock(new byte[0], 0, 0);
                        if (BitConverter.ToString(sha.Hash).Replace("-", "").ToLowerInvariant() != list[at].Sha) throw new InvalidDataException("다름: " + list[at].Name);
                        sha.Dispose(); sha = null;
                    }
                    if (++at == list.Count) return;
                    string to = Path.Combine(Where.Set, list[at].Name);
                    Directory.CreateDirectory(Path.GetDirectoryName(to));
                    o = new FileStream(to, FileMode.CreateNew, FileAccess.Write, FileShare.Read, 1 << 16); if (at == 0) hold = new FileStream(to, FileMode.Open, FileAccess.Read, FileShare.ReadWrite);
                    sha = new SHA256CryptoServiceProvider(); left = list[at].Size;
                }
            };
            try
            {
                next();
                new Lzma(load).Decode(list.Sum(i => i.Size), (b, from, n) =>
                {
                    while (n > 0)
                    {
                        Check();
                        int k = (int)Math.Min(n, left);
                        o.Write(b, from, k); sha.TransformBlock(b, from, k, null, 0);
                        from += k; n -= k; left -= k; done += k;
                        string name = list[at].Name;
                        Tell(name.Contains(@"\karly_app\bin\") ? "FFmpeg를 놓고 있어요" : name.Contains(@"\numpy") || name.Contains(@"\_sounddevice") ? "소리 부품을 놓고 있어요" : "앱을 놓고 있어요", 0.1 + 0.7 * done / all);
                        next();
                    }
                });
                if (at != list.Count) throw new InvalidDataException("짐이 짧음");
            }
            finally { if (o != null) o.Dispose(); if (sha != null) sha.Dispose(); }
        }

        // 새 앱이 이 컴퓨터에서 도는지. 안 돌면 쓰던 앱을 안 건드린 채 멈춤
        void Try(string tmp)
        {
            Tell("잘 켜지는지 보고 있어요", 0.82);
            string res = Path.Combine(tmp, "ready.json"), exe = Path.Combine(Where.Set, Where.File + ".exe"), said = "";
            var no = new Problem("이 컴퓨터에서 앱이 켜지지 않아요", "백신이 막았을 수 있어요. 아래 기록을 복사해서 보내 주면 볼게요.\n이 컴퓨터는 설치하기 전 그대로예요.");
            Process p;
            try { p = Process.Start(new ProcessStartInfo(exe, "--ready-check \"" + res + "\"") { UseShellExecute = false, WorkingDirectory = tmp }); }
            catch (Win32Exception e) { Log.Add("켜지 못함: " + e.Message); throw no; }
            using (p)
            {
                DateTime begin = DateTime.UtcNow;
                while (!p.WaitForExit(150))
                {
                    double s = (DateTime.UtcNow - begin).TotalSeconds;
                    Tell(null, 0.82 + 0.13 * (1 - Math.Exp(-s / 8)));
                    if (!Stop && s < 180) continue;
                    try { p.Kill(); p.WaitForExit(5000); } catch (Exception) { }
                    Check();
                    Log.Add("180초 안에 안 끝남"); throw no;
                }
                if (File.Exists(res)) said = File.ReadAllText(res, Encoding.UTF8);
                Log.Add("켜 보기: " + p.ExitCode + " " + said);
                if (p.ExitCode != 0 || !Regex.IsMatch(said, "\"ok\": *true") || !said.Contains("\"" + Info.Version + "\"")) throw no;
            }
        }

        void Swap()
        {
            Tell("자리에 놓고 있어요", 0.96);
            Running.Stop(Where.App, Where.Update);
            // 앱이 받아 둔 업데이트는 이제 필요 없음. 앱이 꺼지면서 스스로 바꾸던 중이었으면 이름부터 돌려놓음
            if (Files.Gone(Where.App) && !Files.Gone(Where.Old)) Files.Move(Where.Old, Where.App, 10);
            Files.Delete(Where.Update, 5);
            if (!Files.Delete(Where.New, 5) || !Files.Delete(Where.Old, 5, Where.File + ".exe")) throw Remains();
            bool had = Directory.Exists(Where.App);
            if (had)
                try { Files.Move(Where.App, Where.Old, 30); }
                catch (Exception e) { Log.Add(e.Message); throw new Problem("쓰던 앱을 바꾸지 못했어요", Info.Fit("다른 프로그램이 {앱}의 파일을 쓰고 있어요. 컴퓨터를 다시 켠 뒤 한 번 더 해 주세요.\n쓰던 앱은 그대로예요.")); }
            LetGo();
            try { Files.Move(Where.Set, Where.App, 20); }
            catch (Exception) { if (had) Files.Move(Where.Old, Where.App, 30); throw; }
            foreach (string s in Where.Strangers(Where.Old))             // 사람이 그 폴더에 둔 파일은 새 폴더로 옮김
                try { Directory.Move(s, Path.Combine(Where.App, Path.GetFileName(s))); } catch (Exception e) { Log.Add("옮기지 못함: " + e.Message); }
            if (Where.Strangers(Where.Old).Count == 0) Files.Delete(Where.Old, 20, Where.File + ".exe");      // 못 지운 것은 앱이 켜질 때 다시 지움
        }

        void Mark()
        {
            Tell("시작 메뉴에 넣고 있어요", 0.99);
            try { Shortcut(); } catch (Exception e) { LinkFailed = true; Log.Add("바로가기: " + e); }
            try
            {
                using (RegistryKey k = Registry.CurrentUser.CreateSubKey(Where.List))
                {
                    string remove = Path.Combine(Where.App, Where.Remover);
                    foreach (var v in new Dictionary<string, string> { { "DisplayName", Info.Name }, { "DisplayVersion", Info.Version }, { "Publisher", Info.Name }, { "DisplayIcon", Where.Exe }, { "InstallLocation", Where.App },
                                                                       { "UninstallString", "\"" + remove + "\" --remove" }, { "QuietUninstallString", "\"" + remove + "\" --remove --quiet" }, { "Agreed", Info.Version } })
                        k.SetValue(v.Key, v.Value);
                    k.SetValue("EstimatedSize", (int)(Info.Num("all") / 1024), RegistryValueKind.DWord);
                    k.SetValue("NoModify", 1, RegistryValueKind.DWord); k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                }
            }
            catch (Exception e) { Log.Add("앱 목록: " + e); }              // 앱이 켜질 때 다시 적음(winapp.py)
            Native.SHChangeNotify(0x08000000, 0x1000, IntPtr.Zero, IntPtr.Zero);        // 옛 아이콘 대신 새 그림
            Tell(null, 1);
        }

        static void Shortcut()
        {
            Directory.CreateDirectory(Path.GetDirectoryName(Where.Link));
            var l = (Native.IShellLinkW)new Native.ShellLink();
            l.SetPath(Where.Exe); l.SetWorkingDirectory(Where.App);
            ((IPersistFile)l).Save(Where.Link, true);
            Marshal.ReleaseComObject(l);
            foreach (string old in Where.Links) Files.Delete(old, 0);
        }

        public static void Open() { using (Process.Start(new ProcessStartInfo(Where.Exe) { UseShellExecute = false, WorkingDirectory = Where.App })) { } }

        class Part : Stream                                              // 파일의 한 도막(뒤에 붙은 zip)
        {
            readonly Stream s; readonly long from, size; long at;
            public Part(Stream s, long from, long size) { this.s = s; this.from = from; this.size = size; }
            public override bool CanRead { get { return true; } }
            public override bool CanSeek { get { return true; } }
            public override bool CanWrite { get { return false; } }
            protected override void Dispose(bool all) { if (all) s.Dispose(); base.Dispose(all); }
            public override long Length { get { return size; } }
            public override long Position { get { return at; } set { at = value; } }
            public override int Read(byte[] b, int o, int n) { s.Position = from + at; int k = s.Read(b, o, (int)Math.Max(0, Math.Min(n, size - at))); at += k; return k; }
            public override long Seek(long o, SeekOrigin w) { return at = w == SeekOrigin.Begin ? o : w == SeekOrigin.Current ? at + o : size + o; }
            public override void Flush() { }
            public override void SetLength(long v) { throw new NotSupportedException(); }
            public override void Write(byte[] b, int o, int n) { throw new NotSupportedException(); }
        }
    }

    // ---------------------------------------------------------------- 지우기
    static class Remove
    {
        // 다 지웠으면 빈 목록, 아니면 남은 것. fromApp: 앱이 이미 로그아웃하고 설정을 지웠음
        public static List<string> Go(bool fromApp, int wait)
        {
            if (wait > 0) try { using (Process p = Process.GetProcessById(wait)) if (!p.WaitForExit(40000)) p.Kill(); } catch (Exception) { }
            foreach (string k in new[] { Where.Run, Where.Approved })     // 지우는 중에 다시 켜지지 않게 맨 먼저
                using (RegistryKey r = Registry.CurrentUser.OpenSubKey(k, true)) if (r != null) r.DeleteValue(Where.File, false);
            Running.Stop(Where.App, Where.Update);
            if (!fromApp && File.Exists(Where.Exe))                       // 칼리 쪽 로그인도 끊게 앱에게 시킴. 앱이 고장 났으면 아래에서 지움
                try
                {
                    using (Process p = Process.Start(new ProcessStartInfo(Where.Exe, "--uninstall-data --yes") { UseShellExecute = false, WorkingDirectory = Path.GetTempPath() }))
                        if (!p.WaitForExit(40000)) p.Kill();
                }
                catch (Exception e) { Log.Add("앱으로 지우기: " + e.Message); }
            foreach (string t in new[] { Where.File, "device-token@" + Where.File }) Native.CredDelete(t, 1, 0);
            var mine = new List<string> { Where.Set, Where.New, Where.Old, Where.Link, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), Where.File + ".lnk"), Where.Data, Where.Cache };
            mine.AddRange(Where.Links);
            if (Where.Strangers(Where.App).Count == 0) mine.Insert(0, Where.App);
            else mine.InsertRange(0, Directory.GetFileSystemEntries(Where.App).Except(Where.Strangers(Where.App)));      // 사람이 둔 파일이 있으면 그것과 폴더는 둠
            DateTime end = DateTime.UtcNow.AddSeconds(30);
            List<string> left;
            while (true)                                                  // 방금 끈 앱과 창 부품이 파일을 놓을 때까지
            {
                foreach (string p in mine) Files.Delete(p, 0);
                left = mine.Where(p => !Files.Gone(p)).ToList();
                if (left.Count == 0 || DateTime.UtcNow > end) break;
                Thread.Sleep(700);
            }
            Files.OldTemp();
            if (left.Count == 0) Registry.CurrentUser.DeleteSubKeyTree(Where.List, false);
            Native.SHChangeNotify(0x08000000, 0x1000, IntPtr.Zero, IntPtr.Zero);
            return left;
        }

        // 설치 폴더 안에서 켜졌으면 임시 폴더의 사본으로 넘기고 True
        public static bool Hop(string[] args)
        {
            string me = Assembly.GetExecutingAssembly().Location;
            if (!Where.Inside(me, Where.App) && !Where.Inside(me, Where.Old)) return false;
            string to = Path.Combine(Files.Temp(), "remove.exe");
            File.Copy(me, to);
            using (Process.Start(new ProcessStartInfo(to, string.Join(" ", args)) { UseShellExecute = false, WorkingDirectory = Path.GetTempPath() })) { }
            return true;
        }

        // 임시 폴더의 사본이 끝난 뒤 그 폴더를 지움
        public static void Sweep()
        {
            string dir = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            if (!Path.GetFileName(dir).StartsWith("KarlySetup-")) return;
            string cmd = "/d /c for /l %i in (1,1,20) do @(ping -n 2 127.0.0.1 >nul & rd /s /q \"" + dir + "\" 2>nul & if not exist \"" + dir + "\" exit)";
            try { using (Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "cmd.exe"), cmd) { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = Environment.SystemDirectory })) { } } catch (Exception) { }
        }
    }

    static class Native
    {
        public delegate bool Each(IntPtr h, IntPtr x);
        [DllImport("user32.dll")] public static extern bool EnumWindows(Each f, IntPtr x);
        [DllImport("user32.dll")] public static extern int GetWindowThreadProcessId(IntPtr h, out int pid);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetClassName(IntPtr h, StringBuilder b, int n);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr SendMessageTimeout(IntPtr h, int m, IntPtr w, IntPtr l, int flags, int ms, out IntPtr r);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string cls, string title);
        [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
        [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int how);
        [DllImport("dwmapi.dll")] public static extern int DwmSetWindowAttribute(IntPtr h, int what, ref int v, int size);
        [DllImport("kernel32.dll")] public static extern IntPtr OpenProcess(int access, bool inherit, int pid);
        [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr h);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern bool QueryFullProcessImageName(IntPtr h, int flags, StringBuilder b, ref int n);
        [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern bool GetDiskFreeSpaceEx(string dir, out long free, out long all, out long allFree);
        [DllImport("shell32.dll")] public static extern void SHChangeNotify(int ev, int flags, IntPtr a, IntPtr b);
        [DllImport("advapi32.dll", CharSet = CharSet.Unicode)] public static extern bool CredDelete(string target, int type, int flags);

        [ComImport, Guid("00021401-0000-0000-C000-000000000046")] public class ShellLink { }
        [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
        public interface IShellLinkW
        {
            void GetPath([MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int n, IntPtr fd, int flags);
            void GetIDList(out IntPtr p); void SetIDList(IntPtr p);
            void GetDescription([MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n); void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
            void GetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n); void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
            void GetArguments([MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n); void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
            void GetHotkey(out short k); void SetHotkey(short k);
            void GetShowCmd(out int c); void SetShowCmd(int c);
            void GetIconLocation([MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int n, out int i); void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
            void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, int r); void Resolve(IntPtr h, int flags);
            void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        class TrustFile { public int size = Marshal.SizeOf(typeof(TrustFile)); [MarshalAs(UnmanagedType.LPWStr)] public string path; public IntPtr file, subject; }
        [StructLayout(LayoutKind.Sequential)]
        class Trust
        {
            public int size = Marshal.SizeOf(typeof(Trust)); public IntPtr policy, sip; public int ui = 2, revoke = 0, union = 1; public IntPtr file;
            public int state = 0; public IntPtr data, url; public int flags = 0x10, context = 0; public IntPtr sig;
        }
        [DllImport("wintrust.dll")] static extern int WinVerifyTrust(IntPtr h, [MarshalAs(UnmanagedType.LPStruct)] Guid action, Trust t);
        public static bool Signed(string path)
        {
            var f = new TrustFile { path = path };
            IntPtr p = Marshal.AllocHGlobal(f.size);
            try { Marshal.StructureToPtr(f, p, false); return WinVerifyTrust((IntPtr)(-1), new Guid("00AAC56B-CD44-11d0-8CC2-00C04FC295EE"), new Trust { file = p }) == 0; }
            finally { Marshal.DestroyStructure(p, typeof(TrustFile)); Marshal.FreeHGlobal(p); }
        }
    }
}
