// 설치와 지우기 화면. 하는 일은 Work.cs, 받는 일은 Get.cs, 받고 까는 동안의 화면은 Stage.cs. 그림(레코드)과 색은 앱과 같게
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Shell;
using System.Windows.Threading;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.7.2")]

namespace Karly
{
    static class Program
    {
        const string Rick = "https://www.youtube.com/watch?v=dQw4w9WgXcQ";       // login_page.py의 RICK과 같은 것

        [STAThread]
        static int Main(string[] args)
        {
            bool remove = args.Contains("--remove") || Info.Get("kind") == "remove", quiet = args.Contains("--quiet"), fromApp = args.Contains("--from-app");
            int i = Array.IndexOf(args, "--wait"), pid = 0;
            if (i >= 0 && i + 1 < args.Length) int.TryParse(args[i + 1], out pid);
            if (remove && Remove.Hop(args)) return 0;
            bool first;
            using (new Mutex(true, "Local\\KarlyMusicPlayerSetup", out first))
            {
                if (!first && !quiet)
                {
                    IntPtr h = Native.FindWindow(null, Screen.Caption(remove));
                    if (h != IntPtr.Zero) { Native.ShowWindow(h, 9); Native.SetForegroundWindow(h); }
                    return 0;
                }
                List<string> left = null;
                if (remove && quiet)
                {
                    try { left = Remove.Go(fromApp, pid); } catch (Exception e) { Log.Add(e.ToString()); left = new List<string> { Where.App }; }
                    if (left.Count == 0) { Remove.Sweep(); return 0; }
                }
                var app = new Application();
                app.DispatcherUnhandledException += (_, e) => { Log.Add(e.Exception.ToString()); e.Handled = true; ((Screen)app.MainWindow).Odd(); };
                var w = new Screen(remove);
                app.MainWindow = w;
                if (left != null) w.Leftover(left); else if (remove) w.AskRemove(); else w.Begin();
                app.Run(w);
                if (Info.Small) Files.DropGot();
                if (remove) Remove.Sweep();
                return left != null && left.Count > 0 ? 1 : 0;
            }
        }

        public static void Song() { Browse(Rick); }
        public static void Browse(string url) { try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); } catch (Exception) { } }
    }

    partial class Screen : Window
    {
        static Brush B(string c) { var b = (Brush)new BrushConverter().ConvertFromString(c); b.Freeze(); return b; }
        static readonly Brush Bg = B("#0E0E12"), Ink = B("#ECEAF2"), Sub = B("#C9C6D4"), Muted = B("#A6A3B3"), Dim = B("#8B8898"), Accent = B("#A78BFA"), Soft = B("#C4B2FF"), Ok = B("#3BD67F"), Warn = B("#FFD27A");
        static readonly FontFamily Face = new FontFamily("Malgun Gothic, Segoe UI");
        const double Wide = 498;                          // 글이 놓이는 너비

        readonly ContentControl body = new ContentControl { Focusable = false };
        readonly Canvas art = new Canvas { Width = 270, ClipToBounds = true, IsHitTestVisible = false };
        RotateTransform turn;
        readonly Canvas disc;
        readonly DockPanel row = new DockPanel();
        readonly ContentControl whole = new ContentControl { Focusable = false };
        Install job;
        Stage stage;
        string page = "";                                 // 지금 보이는 것: ask known
        bool leave;                                       // 취소가 끝나면 창도 닫음
        string before;                                    // 깔려 있던 버전. 없으면 null

        public static string Caption(bool remove) { return Info.Name + (remove ? " 지우기" : " 설치"); }

        public Screen(bool remove)
        {
            Title = Caption(remove);
            Width = 820; Height = Math.Min(620, SystemParameters.WorkArea.Height); Background = Bg; Foreground = Ink; FontFamily = Face; FontSize = 14;
            WindowStyle = WindowStyle.None; ResizeMode = ResizeMode.CanMinimize; WindowStartupLocation = WindowStartupLocation.CenterScreen; UseLayoutRounding = true;
            TextOptions.SetTextFormattingMode(this, TextFormattingMode.Display);
            WindowChrome.SetWindowChrome(this, new WindowChrome { CaptionHeight = 36, CornerRadius = new CornerRadius(0), GlassFrameThickness = new Thickness(0, 0, 0, 1), ResizeBorderThickness = new Thickness(0), UseAeroCaptionButtons = false });
            Icon = BitmapFrame.Create(Assembly.GetExecutingAssembly().GetManifestResourceStream("icon.ico"), BitmapCreateOptions.None, BitmapCacheOption.OnLoad);
            Resources.MergedDictionaries.Add((ResourceDictionary)XamlReader.Parse(Look));
            SourceInitialized += (_, e) => { int round = 2, dark = 1; IntPtr h = new WindowInteropHelper(this).Handle; try { Native.DwmSetWindowAttribute(h, 33, ref round, 4); Native.DwmSetWindowAttribute(h, 20, ref dark, 4); } catch (Exception) { } };

            var top = new DockPanel { Height = 36, LastChildFill = false };
            top.Children.Add(new Image { Source = Icon, Width = 16, Height = 16, Margin = new Thickness(14, 0, 8, 0) });
            top.Children.Add(new TextBlock { Text = Title, Foreground = Muted, FontSize = 12, VerticalAlignment = VerticalAlignment.Center });
            foreach (var x in new[] { new { t = "닫기", d = "M0,0 L10,10 M10,0 L0,10", go = (Action)Close }, new { t = "내리기", d = "M0,5 L10,5", go = (Action)(() => WindowState = WindowState.Minimized) } })
            {
                var b = new Button { Style = (Style)Resources["bar"], Content = new Path { Data = Geometry.Parse(x.d), Stroke = Sub, StrokeThickness = 1 } };
                AutomationProperties.SetName(b, x.t); WindowChrome.SetIsHitTestVisibleInChrome(b, true); DockPanel.SetDock(b, Dock.Right);
                Action go = x.go; b.Click += (_, e) => go(); top.Children.Add(b);
            }
            disc = Record(196, out turn);
            art.Children.Add(disc);
            DockPanel.SetDock(art, Dock.Left); row.Children.Add(art); row.Children.Add(body);
            var all = new DockPanel(); DockPanel.SetDock(top, Dock.Top); all.Children.Add(top); whole.Content = row; all.Children.Add(whole);
            Content = all;
            Closing += OnClose;
        }

        // ------------------------------------------------------------ 깔기
        public void Begin()
        {
            try { Install.Fits(); } catch (Problem p) { Say(p.Title, p.Message, Btn("닫기", Close, "main")); return; }
            Info.Before = before = Install.Installed();
            if (Info.Small)
            {
                if (before == null) Ask();
                else
                {
                    Say("이미 깔려 있어요", (before == "" ? "" : Info.Fit("지금 쓰는 것은 {전}이에요. ")) + "새 버전이 있는지 보고 있어요.", Btn(Info.Fit("{앱} 켜기"), Open, "main"), Btn("닫기", Close));
                    page = "known";
                }
                Release.Begin(ok => Dispatcher.BeginInvoke((Action)(() => Found(ok))), () => leave);
                return;
            }
            Compare();
        }

        // 가장 새 버전을 알게 됨(ok가 아니면 아직 모름). 그 화면을 보고 있을 때만 바꿈
        void Found(bool ok)
        {
            if (page == "ask" && ok) Ask();
            else if (page == "known") { if (ok) Compare(); else Add("인터넷이 안 되는 것 같아요. 이어지면 저절로 다시 볼게요."); }
        }

        void Compare()
        {
            Version was, mine = Version.Parse(Info.Version);
            if (Version.TryParse(before ?? "", out was) && was > mine)
                Say("더 새 버전이 깔려 있어요", Info.Fit("지금 쓰는 {앱}는 {전}이고, 받을 수 있는 것은 {판}예요.\n그대로 두면 돼요."), Btn(Info.Fit("{앱} 켜기"), Open, "main"), Btn(Info.Fit("{판}로 바꾸기"), Ask));
            else if (before == Info.Version)       // 받은 파일을 앱인 줄 알고 또 누른 사람
                Say("이미 깔려 있어요", Info.Fit("{판}가 깔려 있어서 켜기만 하면 돼요.\n앱이 이상하면 다시 깔아 보세요. 로그인과 설정은 그대로 남아요."), Btn(Info.Fit("{앱} 켜기"), Open, "main"), Btn("다시 깔기", Ask), Btn("닫기", Close));
            else Ask();
        }

        void Ask()
        {
            bool view = View2.Has(), on = before != null && Running.App(), known = !Info.Small || Release.Ready;
            var p = new StackPanel();
            string all = known ? Info.MB(Info.Num("all")) : "300MB쯤", from = !Info.Small ? "모두 이 파일 안에 들어 있어요." : Release.Ready ? "동의하면 GitHub에서 " + Info.MB(Release.Size) + "를 받아요." : "동의하면 GitHub에서 받아 와요.";
            Func<string, string> size = k => known ? Info.MB(Info.Num(k)) : "";
            if (before == null) { p.Children.Add(Para(Info.Get("slogan"), 13, Muted, 0)); p.Children.Add(Head(Info.Fit("{이름}를 설치할까요?"))); }
            else p.Children.Add(Head(Info.Fit(before == Info.Version ? "{판}를 다시 깔까요?" : "{판}로 바꿀까요?")));
            p.Children.Add(Para(before == null ? "아래 부품이 있어야 노래가 나와요. " + (view || Info.Small ? from : "하나만 Microsoft에서 받아요.")
                                               : (before != "" && before != Info.Version ? Info.Fit("지금은 {전}이 깔려 있어요. ") : "") + "로그인, 설정, 플레이리스트는 그대로 남아요." + (Info.Small ? " " + from : ""), 14, Sub, 6));
            var list = new StackPanel { Margin = new Thickness(0, 16, 0, 0) };
            list.Children.Add(Part(Info.Fit("{앱} 앱"), size("app"), "화면과 대기열, 칼리와 다 같이 듣기"));
            list.Children.Add(Part("FFmpeg", size("ffmpeg"), "음악 파일을 읽고, 통화방에 보낼 소리를 만들어요"));
            list.Children.Add(Part("yt-dlp", "앱 안에", "유튜브와 사운드클라우드에서 고른 노래를 가져와요"));
            list.Children.Add(Part("Python과 작은 부품들", size("rest"), "앱이 돌아가는 바탕이에요"));
            list.Children.Add(view ? Part("Microsoft WebView2", "이미 있어요", "앱 창을 그려요. 윈도우에 들어 있는 것을 써요", Ok)
                                   : Part("Microsoft WebView2", "내려받아요", "앱 창을 그려요. 이 컴퓨터에 없어서 Microsoft에서 받아 설치해요", Warn));
            p.Children.Add(list);
            string note = "모두 " + all + "이고 내 계정 폴더에만 깔려요. 시작 메뉴에 이름이 생기고, 디스코드를 켜면 {앱}도 작게 열려요(설정에서 끌 수 있어요). 지울 때는 설정의 \"모두 지우고 닫기\" 하나면 남김없이 지워져요."
                          + (view ? "" : " WebView2는 윈도우 부품이라 지운 뒤에도 남아요.");
            p.Children.Add(Para(Info.Fit(on ? "{앱}가 켜져 있어요. 설치하는 동안 앱을 끌게요." : note), 12.5, Dim, 8));
            Page(p, true, Lnk("부품과 라이선스 자세히", Parts), Btn("동의 안 해요", No), Btn(before == null ? "동의하고 설치" : "동의하고 바꾸기", Go, "main"));
            page = "ask";
        }

        void Parts()
        {
            var p = new StackPanel();
            p.Children.Add(Head("부품과 라이선스"));
            foreach (string l in Info.Text("parts.txt").Split('\n').Select(x => x.Trim()).Where(x => x != ""))
            {
                string[] c = l.Split('|');
                var t = new TextBlock { Margin = new Thickness(0, 9, 0, 0), FontSize = 13, Foreground = Sub, TextWrapping = TextWrapping.Wrap };
                t.Inlines.Add(new Run(c[0]) { FontWeight = FontWeights.Bold, Foreground = Brushes.White });
                t.Inlines.Add(new Run(" · " + c[1]) { Foreground = Muted });
                t.Inlines.Add(new LineBreak()); t.Inlines.Add(new Run(c[2]));
                p.Children.Add(t);
            }
            Page(p, true, Lnk("전체 글 보기", Whole), Btn("돌아가기", Ask, "main"));
        }

        void Whole()
        {
            var t = new TextBox { Text = Info.Text("THIRD_PARTY.md").Replace("**", "").Replace("`", ""), IsReadOnly = true, TextWrapping = TextWrapping.Wrap, Background = Brushes.Transparent, Foreground = Sub, BorderThickness = new Thickness(0), FontSize = 12.5, IsUndoEnabled = false };
            AutomationProperties.SetName(t, "같이 들어 있는 다른 프로그램");
            Page(t, true, Btn("돌아가기", Parts, "main"));
        }

        void No()
        {
            Program.Song();
            Say("설치하지 않았어요", (before == null ? "이 컴퓨터에 남긴 것은 하나도 없어요." : Info.Fit("지금 쓰는 {앱}는 그대로예요.")) + "\n대신 위로곡 한 곡을 브라우저에 틀어 뒀어요.", Btn("마음이 바뀌었어요", Ask), Btn("닫기", Close));
        }

        void Go()
        {
            page = "";
            stage = new Stage(this);
            whole.Content = stage;
            var j = job = new Install();
            stage.Cancel = () => { j.Stop = true; Web.Abort(); };
            // 받는 쪽은 1초에 수백 번 말하므로 화면은 0.1초에 한 번만 고침
            object gate = new object(); long have = 0, size = 0; string cut = null, what = null; double part = -1; bool got = false, due = false, phase = false;
            Action show = () =>
            {
                long h, n; string c, w; double p; bool g, two;
                lock (gate) { h = have; n = size; c = cut; w = what; p = part; g = got; two = phase; got = due = false; }
                if (job != j) return;
                if (two) stage.Step(w, p); else if (g) stage.Got(h, n, c);
                if (j.Fixed) stage.Locked();
            };
            DateTime last = DateTime.MinValue;
            Action<bool> tell = now =>
            {
                lock (gate) { if (due || !now && (DateTime.UtcNow - last).TotalMilliseconds < 100) return; due = true; last = DateTime.UtcNow; }
                Dispatcher.BeginInvoke(DispatcherPriority.Background, show);
            };
            j.Got = (h, n, c) => { bool now; lock (gate) { now = c != cut || n != size || h == n; have = h; size = n; cut = c; got = true; } tell(now); };
            j.Tell = (w, p) => { bool now; lock (gate) { now = w != null && w != what || !phase; phase = true; if (w != null) what = w; if (p >= 0) part = p; } tell(now); };
            var t = new Thread(() =>
            {
                Exception bad = null;
                try { j.Go(); } catch (Exception e) { bad = e; }
                Dispatcher.BeginInvoke((Action)(() => { job = null; Done(j, bad); }));
            });
            t.SetApartmentState(ApartmentState.STA);       // 바로가기를 만드는 윈도우 기능이 바람
            t.Start();
        }

        void Done(Install j, Exception bad)
        {
            string same = before == null ? "이 컴퓨터는 설치하기 전 그대로예요." : "쓰던 앱은 그대로예요.";
            if (bad is Cancelled) { if (Info.Small) Files.DropGot(); if (leave) { Close(); return; } Say("설치를 그만뒀어요", (Info.Small ? "받은 것도 모두 지웠어요. " : "") + same, Btn("다시 하기", Ask, "main"), Btn("닫기", Close)); return; }
            if (bad != null)
            {
                Log.Add(bad.ToString());
                var p = bad as Problem ?? new Problem("뜻밖의 문제로 멈췄어요", "아래 기록을 복사해서 보내 주면 볼게요.\n" + same);
                Say(p.Title, before == null ? p.Message : p.Message.Replace("이 컴퓨터는 설치하기 전 그대로예요.", same), Info.Small ? new UIElement[] { Btn("다시 해 보기", Go, "main"), Btn("다른 방법으로 받기", () => Program.Browse(Release.Where_)), Btn("기록 복사", Copy), Btn("닫기", Close) } : new UIElement[] { Btn("다시 해 보기", Ask, "main"), Btn("기록 복사", Copy), Btn("닫기", Close) });
                return;
            }
            Info.Before = before = Info.Version;
            if (Info.Small) Files.DropGot();
            stage.Finish(j.LinkFailed ? "시작 메뉴에 이름을 만들지 못했어요. 이 파일을 다시 열어 켜 주세요." : Info.Fit("나중에는 시작 메뉴에서 켜요.\n받은 설치 파일은 이제 지워도 돼요."), Open, Close);
        }

        void Open() { try { Install.Open(); Close(); } catch (Exception e) { Log.Add(e.ToString()); Say("앱을 켜지 못했어요", Info.Fit("시작 메뉴에서 {이름}를 눌러 주세요."), Btn("기록 복사", Copy), Btn("닫기", Close)); } }
        void Copy() { try { Clipboard.SetDataObject(Log.All, true); Add("복사했어요. 붙여넣어서 보내 주세요."); } catch (ExternalException) { Add("지금은 복사가 안 돼요. 한 번 더 눌러 주세요."); } }

        // ------------------------------------------------------------ 지우기
        public void AskRemove()
        {
            Say(Info.Fit("{앱}를 지울까요?"), "로그인, 설정, 즐겨찾기, 기록과 앱까지 모두 지워요. 되돌릴 수 없어요.\nMP3로 저장한 노래와 그림은 그대로 남아요.", Btn("모두 지우기", () => Clean(), "red"), Btn("그만두기", Close));
        }

        void Clean()
        {
            Say("지우고 있어요", "잠깐이면 돼요."); Spin(true); busy = true;
            new Thread(() =>
            {
                List<string> left;
                try { left = Remove.Go(false, 0); } catch (Exception e) { Log.Add(e.ToString()); left = new List<string> { Where.App }; }
                Dispatcher.BeginInvoke((Action)(() => { busy = false; Spin(false); if (left.Count > 0) Leftover(left); else Say("다 지웠어요", "이 컴퓨터에 남은 것은 없어요. 들어 줘서 고마웠어요.", Btn("닫기", Close, "main")); }));
            }).Start();
        }

        public void Leftover(List<string> left)
        {
            Say("조금 남았어요", "다른 프로그램이 아직 쓰고 있어요. 컴퓨터를 다시 켠 뒤 한 번 더 눌러 주세요.", Btn("다시 지우기", Clean, "main"), Btn("닫기", Close));
            Add(string.Join("\n", left));
        }

        // ------------------------------------------------------------ 창과 조각
        bool busy;
        public void Odd() { if (job == null && !busy) Say("뜻밖의 문제가 생겼어요", "기록을 복사해서 보내 주면 볼게요.", Btn("기록 복사", Copy, "main"), Btn("닫기", Close)); }

        void OnClose(object _, System.ComponentModel.CancelEventArgs e)
        {
            if (job != null)                                              // 한 번 묻고, 또 누르면 놓던 것을 치운 다음에 닫음
            {
                e.Cancel = true;
                if (job.Fixed) return;
                if (!stage.Asking && !leave) stage.Ask(); else { leave = true; stage.Cancel(); }
            }
            if (busy) e.Cancel = true;
        }

        // 글 위, 단추 아래. tall: 글이 위에서부터 놓이고 넘치면 굴러감. 아니면 가운데
        void Page(UIElement what, bool tall, params UIElement[] foot)
        {
            page = "";
            if (whole.Content != row) { whole.Content = row; stage = null; }
            Canvas.SetLeft(disc, tall ? -186 : -126);
            Canvas.SetTop(disc, Math.Max(-56, (Height - 36 - 392) / 2 - 22));
            var f = new DockPanel { Margin = new Thickness(0, tall ? 14 : 24, 0, 0), LastChildFill = false };
            foreach (UIElement e in tall ? foot.Where(x => x is Button && ((Button)x).Tag == null).Reverse().Concat(foot.Where(x => ((Button)x).Tag != null)) : foot)
            {
                bool link = ((Button)e).Tag != null;
                DockPanel.SetDock(e, tall && !link ? Dock.Right : Dock.Left);
                ((Button)e).Margin = tall && !link ? new Thickness(10, 0, 0, 0) : new Thickness(0, 0, 10, 0);
                f.Children.Add(e);
            }
            var g = new DockPanel { Margin = new Thickness(8, tall ? 8 : 0, 36, tall ? 28 : 64) };
            if (tall)
            {
                DockPanel.SetDock(f, Dock.Bottom); g.Children.Add(f);
                g.Children.Add(new ScrollViewer { Content = what, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Focusable = false, Padding = new Thickness(0, 0, 8, 0) });
            }
            else
            {
                var s = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
                s.Children.Add(what); s.Children.Add(f); s.Children.Add(more = new StackPanel()); g.Children.Add(s);
            }
            body.Content = g;
        }
        StackPanel more;

        void Say(string title, string text, params UIElement[] foot)
        {
            var p = new StackPanel();
            p.Children.Add(Head(title, true)); p.Children.Add(Para(text, 14, Sub, 10));
            Page(p, false, foot);
        }
        void Add(string text) { more.Children.Clear(); more.Children.Add(Para(text, 12.5, Dim, 18)); }

        static TextBlock Head(string t, bool big = false) { return new TextBlock { Text = t, FontSize = big ? 31 : 27, FontWeight = FontWeights.Bold, LineHeight = big ? 42 : 36, TextWrapping = TextWrapping.Wrap }; }

        // 한글이 낱말 가운데서 끊기지 않게, 너비를 재서 낱말 사이에서만 줄을 바꿈
        static TextBlock Para(string text, double size, Brush color, double above)
        {
            var o = new StringBuilder();
            foreach (string line in text.Split('\n'))
            {
                string now = "";
                foreach (string w in line.Split(' '))
                {
                    string next = now == "" ? w : now + " " + w;
                    if (now != "" && new FormattedText(next, CultureInfo.CurrentUICulture, FlowDirection.LeftToRight, new Typeface(Face, FontStyles.Normal, FontWeights.Normal, FontStretches.Normal), size, color, 1.0).Width > Wide - 22) { o.Append(now).Append('\n'); now = w; }
                    else now = next;
                }
                o.Append(now).Append('\n');
            }
            return new TextBlock { Text = o.ToString().TrimEnd('\n'), FontSize = size, Foreground = color, LineHeight = size * 1.6, Margin = new Thickness(0, above, 0, 0), TextWrapping = TextWrapping.Wrap };
        }

        static UIElement Part(string name, string size, string what, Brush c = null)
        {
            var g = new Grid { Margin = new Thickness(0, 0, 0, 11) };
            g.ColumnDefinitions.Add(new ColumnDefinition()); g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            g.RowDefinitions.Add(new RowDefinition()); g.RowDefinitions.Add(new RowDefinition());
            var s = new TextBlock { Text = size, Foreground = c ?? Muted, FontSize = 13 }; Grid.SetColumn(s, 1);
            var d = new TextBlock { Text = what, Foreground = Muted, FontSize = 13, Margin = new Thickness(0, 1, 0, 0), TextWrapping = TextWrapping.Wrap }; Grid.SetRow(d, 1); Grid.SetColumnSpan(d, 2);
            g.Children.Add(new TextBlock { Text = name, FontWeight = FontWeights.Bold, FontSize = 14.5 }); g.Children.Add(s); g.Children.Add(d);
            return g;
        }

        Button Btn(string text, Action go, string look = "soft") { var b = new Button { Content = text, Style = (Style)Resources[look] }; b.Click += (_, e) => go(); return b; }
        Button Lnk(string text, Action go) { var b = Btn(text, go, "link"); b.Tag = "link"; return b; }

        void Spin(bool on) { Turn(turn, on); }

        const string Look = @"<ResourceDictionary xmlns='http://schemas.microsoft.com/winfx/2006/xaml/presentation' xmlns:x='http://schemas.microsoft.com/winfx/2006/xaml'>
<Style x:Key='see'><Setter Property='Control.Template'><Setter.Value><ControlTemplate><Border BorderBrush='#ECEAF2' BorderThickness='2' CornerRadius='23' Margin='-3'/></ControlTemplate></Setter.Value></Setter></Style>
<Style x:Key='soft' TargetType='Button'><Setter Property='Background' Value='#1E1D27'/><Setter Property='Foreground' Value='#ECEAF2'/><Setter Property='Height' Value='42'/><Setter Property='Padding' Value='20,0'/><Setter Property='FontSize' Value='14'/><Setter Property='Cursor' Value='Hand'/><Setter Property='FocusVisualStyle' Value='{StaticResource see}'/>
<Setter Property='Template'><Setter.Value><ControlTemplate TargetType='Button'><Border x:Name='b' Background='{TemplateBinding Background}' CornerRadius='21' Padding='{TemplateBinding Padding}'><ContentPresenter VerticalAlignment='Center' HorizontalAlignment='Center'/></Border>
<ControlTemplate.Triggers><Trigger Property='IsMouseOver' Value='True'><Setter TargetName='b' Property='Opacity' Value='.86'/></Trigger><Trigger Property='IsPressed' Value='True'><Setter TargetName='b' Property='Opacity' Value='.7'/></Trigger><Trigger Property='IsEnabled' Value='False'><Setter TargetName='b' Property='Opacity' Value='.45'/></Trigger></ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter></Style>
<Style x:Key='main' TargetType='Button' BasedOn='{StaticResource soft}'><Setter Property='Background' Value='#A78BFA'/><Setter Property='Foreground' Value='#120A2A'/><Setter Property='FontWeight' Value='Bold'/></Style>
<Style x:Key='line' TargetType='Button' BasedOn='{StaticResource soft}'><Setter Property='Background' Value='#191822'/><Setter Property='Template'><Setter.Value><ControlTemplate TargetType='Button'><Border x:Name='b' Background='{TemplateBinding Background}' BorderBrush='#5A5768' BorderThickness='1' CornerRadius='9' Padding='{TemplateBinding Padding}'><ContentPresenter VerticalAlignment='Center' HorizontalAlignment='Center'/></Border>
<ControlTemplate.Triggers><Trigger Property='IsMouseOver' Value='True'><Setter TargetName='b' Property='Background' Value='#262431'/></Trigger><Trigger Property='IsPressed' Value='True'><Setter TargetName='b' Property='Opacity' Value='.7'/></Trigger></ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter></Style>
<Style x:Key='red' TargetType='Button' BasedOn='{StaticResource soft}'><Setter Property='Background' Value='#2A1A1F'/><Setter Property='Foreground' Value='#FFB3BC'/><Setter Property='FontWeight' Value='Bold'/></Style>
<Style x:Key='link' TargetType='Button'><Setter Property='Foreground' Value='#C4B2FF'/><Setter Property='FontSize' Value='13'/><Setter Property='Cursor' Value='Hand'/><Setter Property='FocusVisualStyle' Value='{StaticResource see}'/><Setter Property='Template'><Setter.Value><ControlTemplate TargetType='Button'><Border Background='Transparent'><TextBlock Text='{TemplateBinding Content}' TextDecorations='Underline' VerticalAlignment='Center'/></Border></ControlTemplate></Setter.Value></Setter></Style>
<Style x:Key='bar' TargetType='Button'><Setter Property='Width' Value='46'/><Setter Property='Focusable' Value='False'/><Setter Property='Template'><Setter.Value><ControlTemplate TargetType='Button'><Border x:Name='b' Background='Transparent'><ContentPresenter VerticalAlignment='Center' HorizontalAlignment='Center'/></Border><ControlTemplate.Triggers><Trigger Property='IsMouseOver' Value='True'><Setter TargetName='b' Property='Background' Value='#26262E'/></Trigger></ControlTemplate.Triggers></ControlTemplate></Setter.Value></Setter></Style>
<Style TargetType='ScrollBar'><Setter Property='Width' Value='8'/><Setter Property='MinWidth' Value='8'/><Setter Property='Template'><Setter.Value><ControlTemplate TargetType='ScrollBar'><Track x:Name='PART_Track' IsDirectionReversed='True'><Track.Thumb><Thumb><Thumb.Template><ControlTemplate TargetType='Thumb'><Border Background='#3A3A46' CornerRadius='3' Margin='2,0,0,0'/></ControlTemplate></Thumb.Template></Thumb></Track.Thumb></Track></ControlTemplate></Setter.Value></Setter></Style>
</ResourceDictionary>";
    }
}
