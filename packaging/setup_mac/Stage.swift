// 받고 까는 동안의 화면: 위에는 도는 레코드와 앱 소개, 아래에는 진행 칸. 자리와 움직임은 윈도우의 packaging/setup/Stage.cs와 같음
// 가볍게: 그림은 한 번만 그려 두고 맥이 돌리기만 함. 맥에서 '동작 줄이기'를 켰으면 막대만 움직임
import AppKit

final class Stage: Flip {
    static let up: CGFloat = 378, low: CGFloat = 206, wide: CGFloat = 820
    private let P = CGPoint(x: 300, y: 66), O = CGPoint(x: 86, y: 206), long = 205.0, bar: CGFloat = 748
    private let still = NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
    private struct Slide { let title: String, text: String, art: CGImage }
    private let slides: [Slide]

    private let record = Record(radius: 196), art = Flip(), text = Flip(), foot = Flip(), dots = Flip()
    private let arm = CALayer(), armPic = CALayer(), shade = CALayer(), shadePic = CALayer(), fill = CALayer()
    private let title = Text("", 21, .white, bold: true, width: 520), percent = Text("", 27, Violet, bold: true, width: 120), line = Text("", 13.5, C("#B4B0C2"), width: 748)
    private let sign = Icon("", Violet)
    private var next: Timer?, watch: Timer?
    private var at = -1, cut = false, ended = false, fetched = false, moved = Date(), last: Int64 = 0, needle = 0.0, mode = ""
    private(set) var asking = false
    var cancel: () -> Void = {}

    private static let down = "M13,3 V15 M8,10.5 L13,15.5 L18,10.5 M4,16 V20 Q4,22.5 6.5,22.5 H19.5 Q22,22.5 22,20 V16", off = "M13,4 L23,21.5 H3 Z M13,10.5 V15 M13,18 V18.2",
        gear = "M4,8 L13,3.5 L22,8 V18 L13,22.5 L4,18 Z M4,8 L13,12.5 L22,8 M13,12.5 V22.5", good = "M4.5,13.5 L10.5,19.5 L21.5,7",
        again = "M21,9 A8.5,8.5 0 0 0 5.2,9.6 M21,4 V9 H16 M4.6,15 A8.5,8.5 0 0 0 20.4,14.4 M4.6,20 V15 H9.6"

    init() {
        slides = Stage.read()
        super.init(frame: NSRect(x: 0, y: 0, width: Self.wide, height: Self.up + Self.low))
        // 위
        let top = Flip(frame: NSRect(x: 0, y: 0, width: Self.wide, height: Self.up)); top.wantsLayer = true; top.layer!.masksToBounds = true; addSubview(top)
        let back = NSView(frame: top.bounds); back.layer = CALayer(); back.wantsLayer = true; top.addSubview(back)
        let glow = CAGradientLayer(); glow.type = .radial; glow.frame = back.bounds; glow.colors = [C("#221A38").cgColor, Bg.cgColor]; glow.startPoint = CGPoint(x: 0.2, y: 0.55); glow.endPoint = CGPoint(x: 0.75, y: 1.35); back.layer!.addSublayer(glow)
        record.setFrameOrigin(NSPoint(x: O.x - 196, y: O.y - 196)); top.addSubview(record)
        let arms = NSView(frame: top.bounds); arms.layer = CALayer(); arms.wantsLayer = true; top.addSubview(arms); armOf(arms.layer!)
        art.frame = NSRect(x: 400, y: 32, width: 384, height: 164); text.frame = NSRect(x: 400, y: 212, width: 400, height: 112); dots.frame = NSRect(x: 400, y: 344, width: 200, height: 18)
        for v in [art, text, dots] { v.wantsLayer = true; top.addSubview(v) }
        for i in 0..<slides.count - 1 { dots.addSubview(Dot { [weak self] in self?.pick(i) }) }

        // 아래: 진행 칸
        let low = Flip(frame: NSRect(x: 0, y: Self.up, width: Self.wide, height: Self.low)); low.wantsLayer = true; low.layer!.backgroundColor = C("#191822").cgColor; addSubview(low)
        let edge = NSView(frame: NSRect(x: 0, y: 0, width: Self.wide, height: 1)); edge.wantsLayer = true; edge.layer!.backgroundColor = C("#322F3E").cgColor; low.addSubview(edge)
        sign.setFrameOrigin(NSPoint(x: 36, y: 27)); title.setFrameOrigin(NSPoint(x: 73, y: 27)); title.setFrameSize(NSSize(width: 520, height: 28))
        percent.frame = NSRect(x: 36 + bar - 120, y: 23, width: 120, height: 34); percent.setAccessibilityIdentifier("percent")
        let track = NSView(frame: NSRect(x: 36, y: 69, width: bar, height: 12)); track.layer = CALayer(); track.wantsLayer = true
        track.layer!.backgroundColor = C("#33313F").cgColor; track.layer!.cornerRadius = 6; track.layer!.masksToBounds = true
        fill.anchorPoint = .zero; fill.bounds = CGRect(x: 0, y: 0, width: 0, height: 12); fill.cornerRadius = 6; fill.backgroundColor = Violet.cgColor; track.layer!.addSublayer(fill)
        line.frame = NSRect(x: 36, y: 90, width: bar, height: 20); foot.frame = NSRect(x: 36, y: 126, width: bar, height: 44)
        for v in [sign, title, percent, track, line, foot] as [NSView] { low.addSubview(v) }

        show(0)
        next = Timer.scheduledTimer(withTimeInterval: 6.5, repeats: true) { [weak self] _ in guard let s = self else { return }; s.show((s.at + 1) % (s.slides.count - 1)) }
        watch = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in guard let s = self else { return }; if s.fetched && !s.cut && Date().timeIntervalSince(s.moved) > 6 { s.broke("인터넷이 느리거나 끊겼어요") } }
        for t in [next!, watch!] { t.tolerance = 0.3 }
        put(0); record.turn(true); say("다운로드 중", Self.down); plain()
    }
    required init?(coder: NSCoder) { nil }
    func close() { next?.invalidate(); watch?.invalidate() }

    // slides.txt: '= 제목 | 글|글' 다음에 '색 길' 또는 '~굵기 색 길'. 마지막 장은 다 됐을 때 씀
    private static func read() -> [Slide] {
        var out: [Slide] = [], head = "", rows: [Substring] = []
        func done() {
            guard let i = head.range(of: " | ") else { return }
            let pic = Picture(164, 164) { c in
                c.scaleBy(x: 0.82, y: 0.82); c.addPath(CGPath(roundedRect: CGRect(x: 0, y: 0, width: 200, height: 200), cornerWidth: 14, cornerHeight: 14, transform: nil)); c.clip(); c.setLineCap(.round)
                for l in rows {
                    let w = l.hasPrefix("~"), s = l.split(separator: " ", maxSplits: w ? 2 : 1)
                    c.addPath(Way(String(s.last!)))
                    if w { c.setStrokeColor(C(String(s[1])).cgColor); c.setLineWidth(CGFloat(Double(s[0].dropFirst())!)); c.strokePath() } else { c.setFillColor(C(String(s[0])).cgColor); c.fillPath() }
                }
            }
            out.append(Slide(title: String(head[head.index(head.startIndex, offsetBy: 2)..<i.lowerBound]), text: head[i.upperBound...].replacingOccurrences(of: "|", with: "\n"), art: pic))
        }
        for l in Info.embedded("slides.txt").split(separator: "\n") { if l.hasPrefix("= ") { done(); head = String(l); rows = [] } else { rows.append(l) } }
        done()
        return out
    }

    // ---------------------------------------------------- 바늘
    private func armOf(_ to: CALayer) {
        let H = Self.up
        func add(_ l: CALayer, _ w: CGFloat, _ h: CGFloat, _ x: CGFloat, _ y: CGFloat, _ parent: CALayer, _ at: CGPoint, _ draw: @escaping (CGContext) -> Void) {      // 그림 속의 (x,y)가 at에 놓이고, 거기를 중심으로 돎
            l.bounds = CGRect(x: 0, y: 0, width: w, height: h); l.anchorPoint = CGPoint(x: x / w, y: 1 - y / h); l.position = at
            l.contents = Picture(w, h) { c in c.translateBy(x: x, y: y); draw(c) }; parent.addSublayer(l)
        }
        func dot(_ c: CGContext, _ r: CGFloat, _ x: CGFloat, _ from: String, _ till: String, _ edge: String?) {
            let b = CGRect(x: x - r, y: x - r, width: r * 2, height: r * 2)
            c.saveGState(); c.addEllipse(in: b); c.clip(); Fade(c, from, till, CGPoint(x: x - r * 0.5, y: x - r * 0.86), CGPoint(x: x + r * 0.5, y: x + r * 0.86)); c.restoreGState()
            if let e = edge { c.setStrokeColor(C(e).cgColor); c.setLineWidth(1); c.strokeEllipse(in: b.insetBy(dx: 0.5, dy: 0.5)) }
        }
        let tube = "M0,-8 L15,112 Q19,142 9,166 L5,175", pivot = CGPoint(x: P.x, y: H - P.y)
        add(CALayer(), 80, 80, 38, 38, to, pivot) { c in dot(c, 31, 3, "#55000000", "#55000000", nil); dot(c, 28, 0, "#33313D", "#15141B", "#4A4757"); dot(c, 20, 0, "#1D1B25", "#1D1B25", "#3B3946") }
        for (l, at) in [(shade, CGPoint(x: pivot.x + 3, y: pivot.y - 5)), (arm, pivot)] { l.bounds = .zero; l.position = at; to.addSublayer(l) }
        add(shadePic, 90, 280, 40, 60, shade, .zero) { c in
            c.setStrokeColor(C("#50000000").cgColor); c.setLineWidth(10); c.setLineJoin(.round); c.addPath(Way(tube)); c.strokePath()
            c.setFillColor(C("#50000000").cgColor); c.addPath(Way("M-3,172 L14,178 L4,208 L-13,202 Z")); c.fillPath()
        }
        add(armPic, 90, 280, 40, 60, arm, .zero) { c in
            c.saveGState(); c.addPath(CGPath(roundedRect: CGRect(x: -11, y: -44, width: 22, height: 26), cornerWidth: 3, cornerHeight: 3, transform: nil)); c.clip()
            c.drawLinearGradient(CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB)!, colors: ["#5B5868", "#E6E3F0", "#8D8A9C", "#3E3C49"].map { C($0).cgColor } as CFArray, locations: [0, 0.38, 0.62, 1])!, start: CGPoint(x: -11, y: 0), end: CGPoint(x: 11, y: 0), options: [])
            c.setStrokeColor(C("#40000000").cgColor); c.setLineWidth(1); c.addPath(Way("M-11,-38 H11 M-11,-33 H11 M-11,-28 H11 M-11,-23 H11")); c.strokePath(); c.restoreGState()
            c.setLineJoin(.round)
            for (w, k, x) in [(8.6, "#3A3845", 0), (6.6, "#908DA0", 0), (3.6, "#C9C6D6", -0.9), (1.4, "#FFFFFF", -1.6)] as [(CGFloat, String, CGFloat)] {
                c.saveGState(); c.translateBy(x: x, y: 0); c.setStrokeColor(C(k).cgColor); c.setLineWidth(w); c.addPath(Way(tube)); c.strokePath(); c.restoreGState()
            }
            let shell = Way("M-4,170 L13,176 L5,201 L-12,195 Z")
            c.saveGState(); c.addPath(shell); c.clip(); Fade(c, "#CDB4FF", "#8E6BEA", CGPoint(x: 0, y: 170), CGPoint(x: 0, y: 201)); c.restoreGState()
            c.setStrokeColor(C("#6A4CC0").cgColor); c.setLineWidth(1); c.addPath(shell); c.strokePath()
            c.setFillColor(C("#6E54C4").cgColor); c.addPath(Way("M-8.5,196.5 L1,200 L-1.5,206 L-9.5,203 Z")); c.fillPath()
        }
        add(CALayer(), 30, 30, 15, 15, to, pivot) { c in dot(c, 12, 0, "#F2F0F8", "#83808F", "#5A5766"); dot(c, 5, 0, "#A7A4B4", "#A7A4B4", nil) }
    }
    private func angle(_ part: Double) -> Double {                        // 바늘이 바깥 홈(0)에서 안쪽 홈(1)까지 갈 때 팔의 각도
        let r = 180 - 90 * max(0, min(1, part)), dx = Double(O.x - P.x), dy = Double(O.y - P.y), d = (dx * dx + dy * dy).squareRoot()
        return atan2(dy, dx) * 180 / .pi - acos((d * d + long * long - r * r) / (2 * d * long)) * 180 / .pi - 90
    }
    private func rad(_ deg: Double) -> CGFloat { CGFloat(-deg * .pi / 180) }      // 이 층들은 위로 자라는 자리라 거꾸로
    private func put(_ part: Double) {
        if still && part > 0 { return }
        needle = angle(part); quiet { for l in [arm, shade] { l.transform = CATransform3DMakeRotation(rad(needle), 0, 0, 1) } }
    }
    private func quiet(_ f: () -> Void) { CATransaction.begin(); CATransaction.setDisableActions(true); f(); CATransaction.commit() }

    // ---------------------------------------------------- 소개
    private final class Dot: NSView {
        let go: () -> Void, spot = CALayer()
        init(_ go: @escaping () -> Void) { self.go = go; super.init(frame: NSRect(x: 0, y: 0, width: 15, height: 18)); layer = CALayer(); wantsLayer = true; spot.cornerRadius = 3; layer!.addSublayer(spot); setAccessibilityElement(false) }
        required init?(coder: NSCoder) { nil }
        override func mouseUp(with e: NSEvent) { go() }
        override var mouseDownCanMoveWindow: Bool { false }
        override func resetCursorRects() { addCursorRect(bounds, cursor: .pointingHand) }
    }
    private func pick(_ k: Int) { if !ended { show(k); next?.fireDate = Date() + 6.5 } }
    private func show(_ k: Int) {
        if k == at { return }
        at = k
        let s = slides[k], pic = NSView(frame: NSRect(x: 0, y: 0, width: 164, height: 164)); pic.wantsLayer = true; pic.layer!.contents = s.art; pic.setAccessibilityElement(false)
        let words = Flip(frame: text.bounds); words.wantsLayer = true
        let a = Text(s.title, 27, Ink, bold: true, line: 38, width: 400), b = Text(s.text, 15, Sub, line: 24, width: 400); b.setFrameOrigin(NSPoint(x: 0, y: a.frame.height + 5)); words.addSubview(a); words.addSubview(b)
        swap(art, pic, 26, 0); swap(text, words, 14, 0.07)
        var x: CGFloat = 0
        CATransaction.begin(); CATransaction.setAnimationDuration(still ? 0 : 0.32)
        for (i, d) in dots.subviews.enumerated() { let w: CGFloat = i == k ? 22 : 6, d = d as! Dot; d.setFrameOrigin(NSPoint(x: x, y: 0)); d.setFrameSize(NSSize(width: w + 9, height: 18)); d.spot.frame = CGRect(x: 0, y: 6, width: w, height: 6); d.spot.backgroundColor = C(i == k ? "#B794FF" : "#4A4757").cgColor; x += w + 9 }
        CATransaction.commit()
    }
    // 있던 것은 왼쪽으로 흐려지고 새것이 오른쪽에서 들어옴
    private func swap(_ g: NSView, _ now: NSView, _ far: CGFloat, _ late: Double) {
        let old = g.subviews
        g.addSubview(now)
        if still || old.isEmpty { old.forEach { $0.removeFromSuperview() }; return }
        let out = CAMediaTimingFunction(controlPoints: 0.215, 0.61, 0.355, 1)
        for o in old {
            move(o.layer!, "opacity", o.layer!.presentation()?.opacity ?? 1, 0, 0.26, 0); move(o.layer!, "transform.translation.x", 0, -far, 0.3, 0, out)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.27) { o.removeFromSuperview() }
        }
        move(now.layer!, "opacity", 0, 1, 0.38, 0.12 + late); move(now.layer!, "transform.translation.x", far, 0, 0.52, 0.12 + late, out)
    }
    private func move(_ l: CALayer, _ key: String, _ from: Any, _ to: Any, _ s: Double, _ wait: Double, _ how: CAMediaTimingFunction? = nil) {
        let a = CABasicAnimation(keyPath: key); a.fromValue = from; a.toValue = to; a.duration = s; a.beginTime = l.convertTime(CACurrentMediaTime(), from: nil) + wait; a.fillMode = .both; a.timingFunction = how; a.isRemovedOnCompletion = false
        l.add(a, forKey: key)
    }

    // ---------------------------------------------------- 진행
    private var tone = Violet, head = NSColor.white, words = "", number = ""
    private func say(_ t: String, _ icon: String) { mode = t; words = t; set(title, t, 21, head, true); sign.show(icon) }
    private func paint(_ a: String, _ b: String) {
        tone = C(a); head = C(b)
        CATransaction.begin(); CATransaction.setAnimationDuration(still ? 0 : 0.35); fill.backgroundColor = tone.cgColor; sign.line.strokeColor = tone.cgColor; CATransaction.commit()
        set(title, words, 21, head, true); write()
    }
    private func write() { set(percent, number, 27, tone, true); let p = percent.attributedStringValue.mutableCopy() as! NSMutableAttributedString, s = NSMutableParagraphStyle(); s.alignment = .right; p.addAttribute(.paragraphStyle, value: s, range: NSRange(location: 0, length: p.length)); percent.attributedStringValue = p }
    private func part(_ x: Double) {
        let x = max(0, min(1, x)), n = "\(Int(x * 100 + 1e-6))%"
        CATransaction.begin(); CATransaction.setAnimationDuration(0.15); fill.bounds = CGRect(x: 0, y: 0, width: bar * CGFloat(x), height: 12); CATransaction.commit()
        if n != number { number = n; write() }
    }
    private func note(_ s: String) { if line.stringValue != s { set(line, s, 13.5, C("#B4B0C2")) } }

    func got(_ have: Int64, _ size: Int64, _ broken: String?) {           // 받는 중
        if ended { return }
        if let b = broken { return broke(b) }
        if have != last || !fetched { moved = Date() }
        if cut && have > last { back() }
        last = have
        if size <= 0 { return note("GitHub에서 새 버전을 찾고 있어요") }
        fetched = have < size
        if !cut && mode != "다운로드 중" { say("다운로드 중", Self.down) }
        let p = Double(have) / Double(size)
        part(p); put(p); note("\(have / 1_000_000) MB / \((size + 500_000) / 1_000_000) MB")
    }
    private func broke(_ why: String) {
        if !cut { cut = true; record.turn(false); say(why, Self.off); paint("#FFA24D", "#FFC78F"); plain() } else if mode != why { say(why, Self.off) }
    }
    private func back() { cut = false; record.turn(true); say("다운로드 중", Self.down); paint("#B794FF", "#FFFFFF"); plain() }

    func step(_ what: String?, _ p: Double) {                             // 까는 중. what이 nil이면 하던 일 그대로
        if ended { return }
        if cut { back() }
        let first = mode != "설치 중"
        fetched = false
        if first { say("설치 중", Self.gear); put(1); plain() }
        part(p); if let w = what { note(w) }
    }
    func locked() { if !ended { foot.subviews.forEach { $0.removeFromSuperview() } }; asking = false }      // 이제는 못 그만둠

    private func foot(_ words: String, _ icon: String? = nil, _ b: [Btn] = []) {
        foot.subviews.forEach { $0.removeFromSuperview() }
        var x = bar
        for i in b.reversed() { x -= i.frame.width; i.setFrameOrigin(NSPoint(x: x, y: 1)); foot.addSubview(i); x -= 10 }
        var left: CGFloat = 0
        if let i = icon { let v = Icon(i, Muted, size: 19, thick: 1.8); v.setFrameOrigin(NSPoint(x: 0, y: 12.5)); foot.addSubview(v); left = 31 }
        let t = Text(words, 13.5, Sub, line: 21, width: max(100, x - left - 4)); t.setFrameOrigin(NSPoint(x: left, y: (44 - t.frame.height) / 2)); foot.addSubview(t)
    }
    private func plain() {
        if asking || ended { return }
        let get = mode != "설치 중", no = Btn("설치 취소", "line") { [weak self] in self?.ask() }
        if cut { foot("다시 이어지면 받던 곳부터 저절로 이어받아요.", Self.again, [Btn("다른 방법으로 받기", "line") { Browse(Release.page) }, no]) }
        else { foot(get ? "연결이 끊겨도 자동으로 이어받아요." : "거의 다 됐어요. 창을 닫지 말고 잠깐만 기다려 주세요.", get ? Self.again : nil, [no]) }
    }
    func ask() {                                                          // 취소할지 한 번 물음. 그동안에도 계속 받음
        if ended || foot.subviews.isEmpty { return }
        asking = true
        foot("취소하면 받은 것까지 모두 지워요.", nil, [Btn("계속하기", "line") { [weak self] in self?.asking = false; self?.plain() }, Btn("취소하고 지우기", "red") { [weak self] in self?.asking = false; self?.foot("정리하고 있어요"); self?.cancel() }])
    }

    // ---------------------------------------------------- 끝: 바늘이 올라가고, 레코드가 멈추고, 버튼이 나옴
    func finish(_ words: String, start: @escaping () -> Void, later: @escaping () -> Void) {
        ended = true; close()
        say("설치 완료", Self.good); paint("#B794FF", "#FFFFFF"); part(1); note(""); dots.isHidden = true
        show(slides.count - 1); record.turn(false)
        let go = Btn(Info.fit("{앱} 시작하기"), "main", start), no = Btn("나중에", "line", later)
        go.keyEquivalent = "\r"; foot(words, nil, [no, go]); window?.makeFirstResponder(nil)
        let rest = angle(0) - 24, t = arm.convertTime(CACurrentMediaTime(), from: nil), ease = CAMediaTimingFunction(controlPoints: 0.215, 0.61, 0.355, 1)
        quiet { for l in [arm, shade] { l.transform = CATransform3DMakeRotation(rad(rest), 0, 0, 1) } }
        if still { return }
        func keys(_ l: CALayer, _ key: String, _ v: [Any]) { let a = CAKeyframeAnimation(keyPath: key); a.values = v; a.keyTimes = [0, 0.2, 0.78, 1]; a.timingFunctions = [ease, CAMediaTimingFunction(name: .linear), ease]; a.duration = 1.6; l.add(a, forKey: key) }
        keys(armPic, "transform.scale", [1, 1.045, 1.045, 1]); keys(shadePic, "position.y", [0, -11, -11, 0])
        for l in [arm, shade] { let a = CABasicAnimation(keyPath: "transform.rotation.z"); a.fromValue = rad(needle); a.toValue = rad(rest); a.beginTime = t + 0.33; a.duration = 0.9; a.fillMode = .backwards; a.timingFunction = CAMediaTimingFunction(controlPoints: 0.645, 0.045, 0.355, 1); l.add(a, forKey: "swing") }
        for (i, b) in [go, no].enumerated() {
            let l = b.layer!, wait = 0.85 + 0.13 * Double(i)
            move(l, "opacity", 0, 1, 0.42, wait); move(l, "transform.translation.y", 16, 0, 0.52, wait, CAMediaTimingFunction(controlPoints: 0.34, 1.5, 0.64, 1))
        }
    }
}
