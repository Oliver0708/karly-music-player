// LZMA 풀기. 7-Zip의 공개된 설명(lzma-specification, public domain)대로. .NET Framework에는 들어 있지 않아서 직접 둠
// 풀린 것이 맞는지는 여기서 보지 않음: 부르는 쪽이 파일마다 sha256을 봄(Work.cs)
using System;
using System.IO;

namespace Karly
{
    class Lzma
    {
        readonly Stream s;
        readonly byte[] ib = new byte[1 << 17];
        int ip, il, wp, from;
        uint range = 0xFFFFFFFF, code;
        byte[] win;
        long total;
        Action<byte[], int, int> sink;

        public Lzma(Stream s) { this.s = s; }

        byte In()
        {
            if (ip == il) { il = s.Read(ib, 0, ib.Length); ip = 0; if (il <= 0) throw new InvalidDataException("lzma: 짧음"); }
            return ib[ip++];
        }

        int Bit(ushort[] p, int i)
        {
            uint v = p[i], bound = (range >> 11) * v; int b;
            if (code < bound) { p[i] = (ushort)(v + ((2048 - v) >> 5)); range = bound; b = 0; }
            else { p[i] = (ushort)(v - (v >> 5)); code -= bound; range -= bound; b = 1; }
            if (range < 1 << 24) { range <<= 8; code = code << 8 | In(); }
            return b;
        }
        uint Direct(int n)
        {
            uint r = 0;
            do
            {
                range >>= 1; code -= range;
                uint t = 0 - (code >> 31);
                code += range & t;
                if (range < 1 << 24) { range <<= 8; code = code << 8 | In(); }
                r = (r << 1) + t + 1;
            } while (--n != 0);
            return r;
        }
        int Tree(ushort[] p, int at, int bits) { int m = 1; for (int i = 0; i < bits; i++) m = m << 1 | Bit(p, at + m); return m - (1 << bits); }
        uint Back(ushort[] p, int at, int bits) { int m = 1; uint sym = 0; for (int i = 0; i < bits; i++) { int b = Bit(p, at + m); m = m << 1 | b; sym |= (uint)b << i; } return sym; }
        static ushort[] New(int n) { var p = new ushort[n]; for (int i = 0; i < n; i++) p[i] = 1024; return p; }

        class Len
        {
            readonly ushort[] choice = New(2), low = New(16 << 3), mid = New(16 << 3), high = New(256);
            public int Read(Lzma z, int pos)
            {
                if (z.Bit(choice, 0) == 0) return z.Tree(low, pos << 3, 3);
                if (z.Bit(choice, 1) == 0) return 8 + z.Tree(mid, pos << 3, 3);
                return 16 + z.Tree(high, 0, 8);
            }
        }

        void Flush() { if (wp > from) sink(win, from, wp - from); if (wp == win.Length) wp = 0; from = wp; }
        void Put(byte b) { win[wp++] = b; total++; if (wp == win.Length || wp - from >= 1 << 20) Flush(); }
        byte Get(uint dist) { int i = wp - (int)dist; return win[i < 0 ? i + win.Length : i]; }

        // size글자를 풀어서 sink(창, 자리, 길이)로 넘김
        public void Decode(long size, Action<byte[], int, int> to)
        {
            sink = to;
            int d = In(), lc = d % 9, lp = d / 9 % 5, pb = d / 45;
            if (d >= 225) throw new InvalidDataException("lzma: 머리");
            uint dict = 0;
            for (int i = 0; i < 4; i++) dict |= (uint)In() << 8 * i;
            if (dict > 1 << 28) throw new InvalidDataException("lzma: 창이 너무 큼");
            for (int i = 0; i < 8; i++) In();                         // 풀린 길이는 부르는 쪽이 앎
            win = new byte[(int)Math.Max(1 << 16, Math.Min((long)dict, size))];
            if (In() != 0) throw new InvalidDataException("lzma: 머리");
            for (int i = 0; i < 4; i++) code = code << 8 | In();
            ushort[] lit = New(0x300 << lc + lp), isMatch = New(12 << 4), isRep = New(12), g0 = New(12), g1 = New(12), g2 = New(12), rep0Long = New(12 << 4), align = New(16), pos = New(115);
            var slot = new[] { New(64), New(64), New(64), New(64) };
            Len len = new Len(), repLen = new Len();
            uint r0 = 0, r1 = 0, r2 = 0, r3 = 0; int st = 0;
            while (total < size)
            {
                int ps = (int)total & (1 << pb) - 1;
                if (Bit(isMatch, (st << 4) + ps) == 0)
                {
                    int prev = total > 0 ? Get(1) : 0, at = 0x300 * ((((int)total & (1 << lp) - 1) << lc) + (prev >> 8 - lc)), sym = 1;
                    if (st >= 7)
                    {
                        int m = Get(r0 + 1);
                        do { int mb = m >> 7 & 1; m <<= 1; int b = Bit(lit, at + (1 + mb << 8) + sym); sym = sym << 1 | b; if (mb != b) break; } while (sym < 0x100);
                    }
                    while (sym < 0x100) sym = sym << 1 | Bit(lit, at + sym);
                    Put((byte)sym);
                    st = st < 4 ? 0 : st < 10 ? st - 3 : st - 6;
                    continue;
                }
                int n;
                if (Bit(isRep, st) != 0)
                {
                    if (total == 0) throw new InvalidDataException("lzma");
                    if (Bit(g0, st) == 0)
                    {
                        if (Bit(rep0Long, (st << 4) + ps) == 0) { st = st < 7 ? 9 : 11; Put(Get(r0 + 1)); continue; }
                    }
                    else
                    {
                        uint x;
                        if (Bit(g1, st) == 0) x = r1;
                        else { if (Bit(g2, st) == 0) x = r2; else { x = r3; r3 = r2; } r2 = r1; }
                        r1 = r0; r0 = x;
                    }
                    n = repLen.Read(this, ps); st = st < 7 ? 8 : 11;
                }
                else
                {
                    r3 = r2; r2 = r1; r1 = r0;
                    n = len.Read(this, ps); st = st < 7 ? 7 : 10;
                    int sl = Tree(slot[Math.Min(n, 3)], 0, 6);
                    if (sl < 4) r0 = (uint)sl;
                    else
                    {
                        int nd = (sl >> 1) - 1;
                        r0 = (uint)(2 | sl & 1) << nd;
                        if (sl < 14) r0 += Back(pos, (int)r0 - sl, nd); else { r0 += Direct(nd - 4) << 4; r0 += Back(align, 0, 4); }
                    }
                    if (r0 == 0xFFFFFFFF) break;                      // 끝 표시
                }
                n += 2;
                if (r0 >= total || r0 >= win.Length || total + n > size) throw new InvalidDataException("lzma: 거리");
                int a = wp - (int)r0 - 1;
                if (a >= 0 && wp + n < win.Length && wp - from + n < 1 << 20)
                {
                    if (r0 + 1 >= n) Buffer.BlockCopy(win, a, win, wp, n); else for (int i = 0; i < n; i++) win[wp + i] = win[a + i];
                    wp += n; total += n;
                }
                else while (n-- > 0) Put(Get(r0 + 1));
            }
            Flush();
            if (total != size) throw new InvalidDataException("lzma: 길이");
        }
    }
}
