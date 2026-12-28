// 받고 까는 동안의 화면: 위에는 도는 레코드와 앱 소개, 아래에는 진행 칸. 그림은 slides.txt(길로 그린 것)와 셈으로 그린 레코드라 사진이 없음
// 가볍게: 레코드의 빛은 한 번만 그려 두고 가운데 이름표만 돌림(초에 30번). 윈도우에서 움직임을 꺼 뒀으면 막대만 움직임
using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Documents;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;

namespace Karly
{
    // 레코드의 홈과 빛. 점 하나하나를 셈으로 그림
    static class Vinyl
    {
        static readonly Dictionary<int, BitmapSource> Made = new Dictionary<int, BitmapSource>();

        public static BitmapSource Draw(double radius, double scale)
        {
            int n = (int)Math.Ceiling(radius * 2 * scale), key = n;
            lock (Made)
            {
                BitmapSource have;
                if (Made.TryGetValue(key, out have)) return have;
                var px = new byte[n * n * 4];
                double R = radius;
                // 빛줄기: 방향마다 한 번만 셈
                var sheen = new double[1440];
                foreach (var l in new[] { new[] { 300, 13, 1.0 }, new[] { 318, 20, .5 }, new[] { 262, 8, .55 }, new[] { 118, 15, .72 }, new[] { 98, 24, .38 }, new[] { 20, 10, .28 }, new[] { 200, 12, .2 } })
                    for (int i = 0; i < sheen.Length; i++) { double d = Math.Abs((i / 4.0 - l[0] + 540) % 360 - 180) / l[1]; sheen[i] += l[2] * Math.Exp(-d * d); }
                int rings = (int)(R * 8) + 2;                                       // 가운데에서의 거리마다: 바탕, 빛을 받는 만큼, 테두리
                double[] floor = new double[rings], take = new double[rings], rim = new double[rings];
                for (int i = 0; i < rings; i++)
                {
                    double r = i / 8.0, u = r / R, h = Noise(Math.Floor(r * 2) * 12.9898, 43758.5453), slow = Noise(Math.Floor(r / 5.5) * 78.233, 12543.123), gap = 0;
                    foreach (double g in new[] { .80, .635, .50 }) gap = Math.Max(gap, Math.Exp(-Math.Pow((u - g) / .0045, 2)));
                    bool inner = u > .40 && u < .965;
                    floor[i] = inner ? 11 + 5 * h * (1 - gap) : 9;
                    take[i] = (inner ? (.62 + .26 * h + .22 * slow) * (1 - .55 * gap) : .35) * (.55 + .45 * Math.Max(0, Math.Min(1, (u - .37) / .5)));
                    rim[i] = Math.Exp(-Math.Pow((u - .985) / .008, 2));
                }
                for (int y = 0; y < n; y++)
                    for (int x = 0; x < n; x++)
                    {
                        double X = (x + .5) / scale - R, Y = (y + .5) / scale - R, r = Math.Sqrt(X * X + Y * Y), a = Math.Max(0, Math.Min(1, (R - r) * scale + .5));
                        if (a <= 0) continue;
                        int k = Math.Min(rings - 1, (int)(r * 8)), o = (y * n + x) * 4;
                        double s = sheen[((int)(Math.Atan2(Y, X) * 720 / Math.PI) + 1440) % 1440], light = s * take[k], edge = rim[k] * (30 + 70 * s);
                        px[o] = To(floor[k] + 4 + light * 186 + edge * 1.1, a); px[o + 1] = To(floor[k] + light * 124 + edge * .95, a); px[o + 2] = To(floor[k] + light * 144 + edge, a); px[o + 3] = (byte)(a * 255);
                    }
                var b = BitmapSource.Create(n, n, 96, 96, PixelFormats.Pbgra32, null, px, n * 4);
                b.Freeze();
                return Made[key] = b;
            }
        }
        static double Noise(double x, double k) { double v = Math.Sin(x) * k; return v - Math.Floor(v); }
        static byte To(double v, double a) { return (byte)(Math.Max(0, Math.Min(255, v)) * a); }
    }

    partial class Screen
    {
        static readonly bool Still = !SystemParameters.ClientAreaAnimation;          // 윈도우의 '애니메이션 효과'를 껐음

        // 레코드 한 장. 가운데 이름표만 turn으로 돎
        Canvas Record(double radius, out RotateTransform turn)
        {
            double k = radius / 196, m = PresentationScale();
            var c = new Canvas { Width = radius * 2, Height = radius * 2 };
            var img = new Image { Width = radius * 2, Height = radius * 2, Source = Vinyl.Draw(radius, m) };
            RenderOptions.SetBitmapScalingMode(img, BitmapScalingMode.HighQuality);
            c.Children.Add(img);
            turn = new RotateTransform(0, 70, 70);
            var label = new Canvas { Width = 140, Height = 140, RenderTransform = turn, CacheMode = new BitmapCache(m * k * 1.5) };
            label.Children.Add(new Ellipse { Width = 140, Height = 140, Fill = new LinearGradientBrush(Color.FromRgb(0xC9, 0xB0, 0xFF), Color.FromRgb(0x6E, 0x5C, 0xF2), 50) });
            label.Children.Add(new Path { Stroke = B("#F6F3FF"), StrokeThickness = 12.5, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round, Data = Geometry.Parse("M34,54 V86 M58.5,32 V108 M83,44 V96 M106,55 V85") });
            var box = new Canvas { Width = 140, Height = 140, LayoutTransform = new ScaleTransform(k, k) };
            box.Children.Add(label);
            foreach (var d in new[] { new { r = 6.5, f = "#2B2937" }, new { r = 5.0, f = "#D8D5E4" }, new { r = 2.2, f = "#FFFFFF" } })
            {
                var e = new Ellipse { Width = d.r * 2, Height = d.r * 2, Fill = B(d.f) }; Canvas.SetLeft(e, 70 - d.r - (d.r < 3 ? 1.2 : 0)); Canvas.SetTop(e, 70 - d.r - (d.r < 3 ? 1.2 : 0)); box.Children.Add(e);
            }
            Canvas.SetLeft(box, radius - 70 * k); Canvas.SetTop(box, radius - 70 * k);
            c.Children.Add(box);
            return c;
        }

        double PresentationScale()
        {
            var s = PresentationSource.FromVisual(this);
            return s != null && s.CompositionTarget != null ? Math.Max(1, s.CompositionTarget.TransformToDevice.M11) : 1.5;
        }

        // 천천히 돌기 시작하고, 멈출 때는 미끄러지다 멈춤
        static void Turn(RotateTransform t, bool on)
        {
            if (Still) return;
            const double speed = 60;                                                  // 1초에 60도
            double now = t.Angle % 360;
            var a = new DoubleAnimation(now, now + speed * (on ? .6 : .55), TimeSpan.FromSeconds(1.2)) { EasingFunction = new QuadraticEase { EasingMode = on ? EasingMode.EaseIn : EasingMode.EaseOut } };
            Timeline.SetDesiredFrameRate(a, 30);
            if (on) a.Completed += (_, e) =>
            {
                double from = now + speed * .6;
                if (Math.Abs(t.Angle - from) > .5) return;                            // 그 사이 멈추라고 했음
                var go = new DoubleAnimation(from, from + 360, TimeSpan.FromSeconds(360 / speed)) { RepeatBehavior = RepeatBehavior.Forever };
                Timeline.SetDesiredFrameRate(go, 30); t.BeginAnimation(RotateTransform.AngleProperty, go);
            };
            t.BeginAnimation(RotateTransform.AngleProperty, a);
        }

        class Slide { public string Title; public string[] Text; public Drawing Art; }

        // slides.txt: '= 제목 | 글|글' 다음에 '색 길' 또는 '~굵기 색 길'. 마지막 장은 다 됐을 때 씀
        static List<Slide> Slides()
        {
            var all = new List<Slide>(); DrawingGroup g = null;
            foreach (string l in Info.Embedded("slides.txt").Split('\n').Select(x => x.TrimEnd('\r')).Where(x => x != ""))
            {
                if (l.StartsWith("= "))
                {
                    int i = l.IndexOf(" | ");
                    g = new DrawingGroup { ClipGeometry = new RectangleGeometry(new Rect(0, 0, 200, 200), 14, 14) };
                    all.Add(new Slide { Title = l.Substring(2, i - 2), Text = l.Substring(i + 3).Split('|'), Art = g });
                    continue;
                }
                string[] c = l.Split(new[] { ' ' }, l[0] == '~' ? 3 : 2);
                var p = Geometry.Parse("F1 " + c.Last()); p.Freeze();
                if (l[0] == '~') g.Children.Add(new GeometryDrawing(null, new Pen(B(c[1]), double.Parse(c[0].Substring(1), System.Globalization.CultureInfo.InvariantCulture)) { StartLineCap = PenLineCap.Round, EndLineCap = PenLineCap.Round }, p));
                else g.Children.Add(new GeometryDrawing(B(c[0]), null, p));
            }
            foreach (Slide s in all) s.Art.Freeze();
            return all;
        }

        class Stage : Grid
        {
            readonly Screen own;
            readonly List<Slide> slides;
            readonly RotateTransform turn;
            readonly Grid text = new Grid(), foot = new Grid(), art = new Grid();
            readonly RotateTransform arm = new RotateTransform(), shade = new RotateTransform();
            readonly ScaleTransform lift = new ScaleTransform(1, 1);
            readonly TranslateTransform far = new TranslateTransform(3, 5);
            readonly SolidColorBrush tone = new SolidColorBrush(C("#B794FF")), head = new SolidColorBrush(C("#FFFFFF"));
            readonly Border fill;
            readonly TextBlock title, percent, line;
            readonly Path sign;
            readonly StackPanel dots = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 20, 0, 0) };
            readonly DispatcherTimer next = new DispatcherTimer { Interval = TimeSpan.FromSeconds(6.5) }, watch = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
            int at = -1;
            bool cut, asking, ended, fetched;
            DateTime moved = DateTime.UtcNow;
            string why = "";
            public Action Cancel = () => { };
            const double Bar = 748, Px = 300, Py = 66, Cx = 86, Cy = 206, Arm = 205;

            static Color C(string s) { return (Color)ColorConverter.ConvertFromString(s); }

            public Stage(Screen own)
            {
                this.own = own; slides = Slides();
                RowDefinitions.Add(new RowDefinition()); RowDefinitions.Add(new RowDefinition { Height = new GridLength(206) });
                ClipToBounds = true;
                var up = new Canvas { ClipToBounds = true, Background = new RadialGradientBrush(C("#221A38"), C("#0E0E12")) { Center = new Point(.2, .45), GradientOrigin = new Point(.2, .45), RadiusX = .55, RadiusY = .8 } };
                Children.Add(up);
                Canvas rec = own.Record(196, out turn); Canvas.SetLeft(rec, Cx - 196); Canvas.SetTop(rec, Cy - 196); up.Children.Add(rec);
                up.Children.Add(ArmOf());
                var right = new StackPanel { Width = 384 }; Canvas.SetLeft(right, 400); Canvas.SetTop(right, 32);
                art.Height = 164; right.Children.Add(art); text.Height = 112; text.Margin = new Thickness(0, 16, 0, 0); right.Children.Add(text); right.Children.Add(dots);
                up.Children.Add(right);

                // 아래: 진행 칸
                var low = new Border { Background = B("#191822"), BorderBrush = B("#322F3E"), BorderThickness = new Thickness(0, 1, 0, 0) }; SetRow(low, 1); Children.Add(low);
                var p = new StackPanel { Margin = new Thickness(36, 22, 36, 0), Width = Bar }; low.Child = p;
                var top = new DockPanel { Height = 34, LastChildFill = false };
                sign = new Path { Stroke = tone, StrokeThickness = 2.2, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round, StrokeLineJoin = PenLineJoin.Round, Width = 26, Height = 26, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 1, 11, 0) };
                title = new TextBlock { FontSize = 21, FontWeight = FontWeights.Bold, Foreground = head, VerticalAlignment = VerticalAlignment.Center };
                percent = new TextBlock { FontSize = 27, FontWeight = FontWeights.Bold, Foreground = tone, VerticalAlignment = VerticalAlignment.Center };
                AutomationProperties.SetAutomationId(percent, "percent"); DockPanel.SetDock(percent, Dock.Right);
                top.Children.Add(sign); top.Children.Add(title); top.Children.Add(percent); p.Children.Add(top);
                fill = new Border { Background = tone, CornerRadius = new CornerRadius(6), HorizontalAlignment = HorizontalAlignment.Left, Width = 0 };
                p.Children.Add(new Border { Height = 12, CornerRadius = new CornerRadius(6), Background = B("#33313F"), Margin = new Thickness(0, 12, 0, 0), Child = fill });
                line = new TextBlock { FontSize = 13.5, Foreground = B("#B4B0C2"), Margin = new Thickness(0, 9, 0, 0), Height = 20 }; p.Children.Add(line);
                foot.Height = 44; foot.Margin = new Thickness(0, 16, 0, 0); p.Children.Add(foot);

                for (int i = 0; i < slides.Count - 1; i++)
                {
                    int k = i;
                    var d = new Border { Background = Brushes.Transparent, Padding = new Thickness(0, 6, 9, 6), Cursor = Cursors.Hand, Child = new Border { Height = 6, Width = 6, CornerRadius = new CornerRadius(3), Background = B("#4A4757") } };
                    d.MouseLeftButtonUp += (_, e) => { if (!ended) { Show(k); next.Stop(); next.Start(); } };
                    dots.Children.Add(d);
                }
                Show(0);
                next.Tick += (_, e) => Show((at + 1) % (slides.Count - 1)); next.Start();
                watch.Tick += (_, e) => { if (fetched && !cut && (DateTime.UtcNow - moved).TotalSeconds > 6) Cut("인터넷이 느리거나 끊겼어요"); }; watch.Start();
                Unloaded += (_, e) => { next.Stop(); watch.Stop(); };
                Needle(0); Turn(turn, true); Mode("다운로드 중", Down); Plain();
            }

            const string Down = "M13,3 V15 M8,10.5 L13,15.5 L18,10.5 M4,16 V20 Q4,22.5 6.5,22.5 H19.5 Q22,22.5 22,20 V16", Off = "M13,4 L23,21.5 H3 Z M13,10.5 V15 M13,18 V18.2",
                         Gear = "M4,8 L13,3.5 L22,8 V18 L13,22.5 L4,18 Z M4,8 L13,12.5 L22,8 M13,12.5 V22.5", Good = "M4.5,13.5 L10.5,19.5 L21.5,7",
                         Again = "M21,9 A8.5,8.5 0 0 0 5.2,9.6 M21,4 V9 H16 M4.6,15 A8.5,8.5 0 0 0 20.4,14.4 M4.6,20 V15 H9.6";

            void Mode(string t, string icon) { if (title.Text != t) title.Text = t; sign.Data = Geometry.Parse(icon); }

            // ---------------------------------------------------- 바늘
            UIElement ArmOf()
            {
                var c = new Canvas(); Canvas.SetLeft(c, Px); Canvas.SetTop(c, Py);
                Action<Panel, double, Brush, Brush, double> dot = (to, r, f, line_, x) => { var e = new Ellipse { Width = r * 2, Height = r * 2, Fill = f, Stroke = line_, StrokeThickness = 1 }; Canvas.SetLeft(e, -r + x); Canvas.SetTop(e, -r + x); to.Children.Add(e); };
                dot(c, 31, B("#55000000"), null, 3); dot(c, 28, new LinearGradientBrush(C("#33313D"), C("#15141B"), 60), B("#4A4757"), 0); dot(c, 20, B("#1D1B25"), B("#3B3946"), 0);
                const string tube = "M0,-8 L15,112 Q19,142 9,166 L5,175";
                var dark = new Canvas { RenderTransform = new TransformGroup { Children = { shade, far } } };
                dark.Children.Add(new Path { Data = Geometry.Parse(tube), Stroke = B("#50000000"), StrokeThickness = 10, StrokeLineJoin = PenLineJoin.Round });
                dark.Children.Add(new Path { Data = Geometry.Parse("M-3,172 L14,178 L4,208 L-13,202 Z"), Fill = B("#50000000") });
                c.Children.Add(dark);
                var a = new Canvas { RenderTransform = new TransformGroup { Children = { lift, arm } } };
                a.Children.Add(new Path { Data = Geometry.Parse("M-9,-44 H9 Q11,-44 11,-41 V-21 Q11,-18 9,-18 H-9 Q-11,-18 -11,-21 V-41 Q-11,-44 -9,-44 Z"), Fill = new LinearGradientBrush(new GradientStopCollection { new GradientStop(C("#5B5868"), 0), new GradientStop(C("#E6E3F0"), .38), new GradientStop(C("#8D8A9C"), .62), new GradientStop(C("#3E3C49"), 1) }, 0) });
                a.Children.Add(new Path { Data = Geometry.Parse("M-11,-38 H11 M-11,-33 H11 M-11,-28 H11 M-11,-23 H11"), Stroke = B("#40000000"), StrokeThickness = 1 });
                foreach (var s in new[] { new { w = 8.6, c = "#3A3845", x = 0.0 }, new { w = 6.6, c = "#908DA0", x = 0.0 }, new { w = 3.6, c = "#C9C6D6", x = -.9 }, new { w = 1.4, c = "#FFFFFF", x = -1.6 } })
                    a.Children.Add(new Path { Data = Geometry.Parse(tube), Stroke = B(s.c), StrokeThickness = s.w, StrokeLineJoin = PenLineJoin.Round, RenderTransform = new TranslateTransform(s.x, 0) });
                a.Children.Add(new Path { Data = Geometry.Parse("M-4,170 L13,176 L5,201 L-12,195 Z"), Fill = new LinearGradientBrush(C("#CDB4FF"), C("#8E6BEA"), 90), StrokeLineJoin = PenLineJoin.Round, Stroke = B("#6A4CC0"), StrokeThickness = 1 });
                a.Children.Add(new Path { Data = Geometry.Parse("M-8.5,196.5 L1,200 L-1.5,206 L-9.5,203 Z"), Fill = B("#6E54C4") });
                c.Children.Add(a);
                dot(c, 12, new LinearGradientBrush(C("#F2F0F8"), C("#83808F"), 60), B("#5A5766"), 0); dot(c, 5, B("#A7A4B4"), null, 0);
                return c;
            }

            static double AngleAt(double part)                      // 바늘이 바깥 홈(0)에서 안쪽 홈(1)까지 갈 때 팔의 각도
            {
                double r = 180 - 90 * Math.Max(0, Math.Min(1, part)), dx = Cx - Px, dy = Cy - Py, d = Math.Sqrt(dx * dx + dy * dy);
                return Math.Atan2(dy, dx) * 180 / Math.PI - Math.Acos((d * d + Arm * Arm - r * r) / (2 * d * Arm)) * 180 / Math.PI - 90;
            }
            double needle;
            void Needle(double part) { if (Still && part > 0) return; needle = AngleAt(part); arm.Angle = shade.Angle = needle; }

            // ---------------------------------------------------- 소개
            void Show(int k)
            {
                if (k == at) return;
                at = k;
                Slide s = slides[k];
                var img = new Image { Source = new DrawingImage(s.Art), Width = 164, Height = 164, HorizontalAlignment = HorizontalAlignment.Left };
                var t = new StackPanel { VerticalAlignment = VerticalAlignment.Top };
                t.Children.Add(new TextBlock { Text = s.Title, FontSize = 27, FontWeight = FontWeights.Bold, LineHeight = 38 });
                t.Children.Add(new TextBlock { Text = string.Join("\n", s.Text), FontSize = 15, Foreground = Sub, LineHeight = 24, Margin = new Thickness(0, 5, 0, 0) });
                Swap(art, img, 26, 0); Swap(text, t, 14, 70);
                for (int i = 0; i < dots.Children.Count; i++)
                {
                    var d = (Border)((Border)dots.Children[i]).Child; bool on = i == k;
                    d.Background = B(on ? "#B794FF" : "#4A4757");
                    if (Still) d.Width = on ? 22 : 6; else d.BeginAnimation(WidthProperty, new DoubleAnimation(on ? 22 : 6, TimeSpan.FromMilliseconds(320)) { EasingFunction = new CubicEase() });
                }
            }

            // 있던 것은 왼쪽으로 흐려지고 새것이 오른쪽에서 들어옴
            static void Swap(Grid g, FrameworkElement now, double far, int late)
            {
                var old = g.Children.Cast<FrameworkElement>().ToList();
                g.Children.Add(now);
                if (Still || old.Count == 0) { foreach (var o in old) g.Children.Remove(o); return; }
                var ease = new CubicEase { EasingMode = EasingMode.EaseOut };
                foreach (var o in old)
                {
                    var o_ = o; var m = new TranslateTransform(); o.RenderTransform = m;
                    var bye = new DoubleAnimation(0, TimeSpan.FromMilliseconds(260)); bye.Completed += (_, e) => g.Children.Remove(o_);
                    o.BeginAnimation(OpacityProperty, bye); m.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(-far, TimeSpan.FromMilliseconds(300)) { EasingFunction = ease });
                }
                var n = new TranslateTransform(far, 0); now.RenderTransform = n; now.Opacity = 0;
                var wait = TimeSpan.FromMilliseconds(120 + late);
                now.BeginAnimation(OpacityProperty, new DoubleAnimation(1, TimeSpan.FromMilliseconds(380)) { BeginTime = wait });
                n.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(0, TimeSpan.FromMilliseconds(520)) { BeginTime = wait, EasingFunction = ease });
            }

            // ---------------------------------------------------- 진행
            void Paint(string color, string text_)
            {
                var d = TimeSpan.FromMilliseconds(Still ? 0 : 350);
                tone.BeginAnimation(SolidColorBrush.ColorProperty, new ColorAnimation(C(color), d)); head.BeginAnimation(SolidColorBrush.ColorProperty, new ColorAnimation(C(text_), d));
            }

            void Part(double part) { part = Math.Max(0, Math.Min(1, part)); fill.Width = Bar * part; percent.Text = (int)(part * 100 + 1e-6) + "%"; }

            long last;
            public void Got(long have, long size, string broken)      // 받는 중
            {
                if (ended) return;
                if (broken != null) { Cut(broken); return; }
                if (have != last || !fetched) moved = DateTime.UtcNow;
                if (cut && have > last) Back();
                last = have;
                if (size <= 0) { line.Text = "GitHub에서 새 버전을 찾고 있어요"; return; }
                fetched = have < size;
                if (!cut) Mode("다운로드 중", Down);
                double part = (double)have / size;
                Part(part); Needle(part);
                line.Text = have / 1000000 + " MB / " + (size + 500000) / 1000000 + " MB";
            }

            void Cut(string reason)
            {
                why = reason;
                if (!cut) { cut = true; Turn(turn, false); Paint("#FFA24D", "#FFC78F"); }
                Mode(reason, Off); Plain();
            }
            void Back() { cut = false; Turn(turn, true); Paint("#B794FF", "#FFFFFF"); Mode("다운로드 중", Down); Plain(); }

            public void Step(string what, double part)               // 까는 중. what이 null이면 하던 일 그대로
            {
                if (ended) return;
                if (cut) Back();
                bool first = title.Text != "설치 중";
                fetched = false;
                Mode("설치 중", Gear);
                if (!Info.Small) Needle(part); else if (first) Needle(1);
                Part(part); if (what != null) line.Text = what;
                if (first) Plain();
            }

            public void Locked() { foot.Children.Clear(); asking = false; }        // 이제는 못 그만둠

            void Foot(UIElement left, params Button[] b)
            {
                foot.Children.Clear();
                var d = new DockPanel { LastChildFill = true };
                foreach (Button x in b.Reverse()) { DockPanel.SetDock(x, Dock.Right); x.Margin = new Thickness(10, 0, 0, 0); d.Children.Add(x); }
                d.Children.Add(left); foot.Children.Add(d);
            }
            static UIElement Note(string t, string icon = null)
            {
                var p = new StackPanel { Orientation = Orientation.Horizontal, VerticalAlignment = VerticalAlignment.Center };
                if (icon != null) p.Children.Add(new Path { Data = Geometry.Parse(icon), Stroke = B("#A6A3B3"), StrokeThickness = 1.8, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round, Width = 26, Height = 26, LayoutTransform = new ScaleTransform(.72, .72), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 12, 0) });
                p.Children.Add(new TextBlock { Text = t, FontSize = 13.5, Foreground = Sub, LineHeight = 21, VerticalAlignment = VerticalAlignment.Center });
                return p;
            }

            void Plain()
            {
                if (asking || ended) return;
                bool get = title.Text != "설치 중";
                Button no = own.Btn("설치 취소", Ask, "line");
                if (cut) Foot(Note("다시 이어지면 받던 곳부터 저절로 이어받아요.", Again), own.Btn("다른 방법으로 받기", () => Program.Browse(Release.Where_), "line"), no);
                else Foot(Note(get ? "연결이 끊겨도 자동으로 이어받아요." : "거의 다 됐어요. 창을 닫지 말고 잠깐만 기다려 주세요.", get ? Again : null), no);
            }

            public bool Asking { get { return asking; } }
            public void Ask()                                         // 취소할지 한 번 물음. 그동안에도 계속 받음
            {
                if (ended || foot.Children.Count == 0) return;
                asking = true;
                Foot(Note(Info.Small ? "취소하면 받은 것까지 모두 지워요." : "취소하면 넣던 것을 모두 지워요."), own.Btn("계속하기", () => { asking = false; Plain(); }, "line"), own.Btn("취소하고 지우기", () => { asking = false; Foot(Note("정리하고 있어요")); Cancel(); }, "red"));
            }

            // ---------------------------------------------------- 끝: 바늘이 올라가고, 레코드가 멈추고, 버튼이 나옴
            public void Finish(string note, Action start, Action later)
            {
                ended = true; next.Stop(); watch.Stop();
                Paint("#B794FF", "#FFFFFF"); Mode("설치 완료", Good); Part(1); line.Text = "";
                foreach (UIElement d in dots.Children) d.Visibility = Visibility.Hidden;
                Show(slides.Count - 1); Turn(turn, false);
                Button go = own.Btn(Info.Fit("{앱} 시작하기"), start, "main"), no = own.Btn("나중에", later, "line");
                go.IsDefault = true; Foot(Note(note), no, go);
                double rest = AngleAt(0) - 24;
                if (Still) { arm.Angle = shade.Angle = rest; return; }
                var up = new DoubleAnimationUsingKeyFrames(); up.KeyFrames.Add(new EasingDoubleKeyFrame(1.045, KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(320)), new CubicEase())); up.KeyFrames.Add(new LinearDoubleKeyFrame(1.045, KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(1250)))); up.KeyFrames.Add(new EasingDoubleKeyFrame(1, KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(1600)), new CubicEase()));
                lift.BeginAnimation(ScaleTransform.ScaleXProperty, up); lift.BeginAnimation(ScaleTransform.ScaleYProperty, up);
                var away = new DoubleAnimationUsingKeyFrames(); away.KeyFrames.Add(new EasingDoubleKeyFrame(16, KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(320)), new CubicEase())); away.KeyFrames.Add(new LinearDoubleKeyFrame(16, KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(1250)))); away.KeyFrames.Add(new EasingDoubleKeyFrame(5, KeyTime.FromTimeSpan(TimeSpan.FromMilliseconds(1600)), new CubicEase()));
                far.BeginAnimation(TranslateTransform.YProperty, away);
                var swing = new DoubleAnimation(needle, rest, TimeSpan.FromMilliseconds(900)) { BeginTime = TimeSpan.FromMilliseconds(330), EasingFunction = new CubicEase { EasingMode = EasingMode.EaseInOut } };
                arm.BeginAnimation(RotateTransform.AngleProperty, swing); shade.BeginAnimation(RotateTransform.AngleProperty, swing);
                int i = 0;
                foreach (Button b in new[] { go, no })
                {
                    var m = new TranslateTransform(0, 16); b.RenderTransform = m; b.Opacity = 0;
                    var wait = TimeSpan.FromMilliseconds(850 + 130 * i++);
                    b.BeginAnimation(OpacityProperty, new DoubleAnimation(1, TimeSpan.FromMilliseconds(420)) { BeginTime = wait });
                    m.BeginAnimation(TranslateTransform.YProperty, new DoubleAnimation(0, TimeSpan.FromMilliseconds(520)) { BeginTime = wait, EasingFunction = new BackEase { EasingMode = EasingMode.EaseOut, Amplitude = .35 } });
                }
            }
        }
    }
}
