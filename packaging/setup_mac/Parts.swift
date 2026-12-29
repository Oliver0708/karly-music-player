// 화면의 조각들: 색, 글, 단추, 길로 그린 그림. 색과 모양은 윈도우의 설치 파일(packaging/setup)과 같음
import AppKit

func C(_ s: String) -> NSColor {            // #RRGGBB, #AARRGGBB
    let v = UInt64(s.dropFirst(), radix: 16)!, a = s.count == 9 ? CGFloat(v >> 24 & 255) / 255 : 1
    return NSColor(srgbRed: CGFloat(v >> 16 & 255) / 255, green: CGFloat(v >> 8 & 255) / 255, blue: CGFloat(v & 255) / 255, alpha: a)
}
let Bg = C("#0E0E12"), Ink = C("#ECEAF2"), Sub = C("#C9C6D4"), Muted = C("#A6A3B3"), Dim = C("#8B8898"), Good = C("#3BD67F"), Violet = C("#B794FF")

class Flip: NSView { override var isFlipped: Bool { true } }

func Text(_ s: String, _ size: CGFloat, _ color: NSColor, bold: Bool = false, line: CGFloat = 0, width: CGFloat = 0) -> NSTextField {
    let t = NSTextField(wrappingLabelWithString: ""); t.isSelectable = false; t.allowsDefaultTighteningForTruncation = false
    set(t, s, size, color, bold, line)
    let r = width > 0 ? t.cell!.cellSize(forBounds: NSRect(x: 0, y: 0, width: width, height: 9999)) : t.cell!.cellSize
    t.setFrameSize(NSSize(width: width > 0 ? width : ceil(r.width) + 2, height: ceil(r.height)))
    return t
}
func set(_ t: NSTextField, _ s: String, _ size: CGFloat, _ color: NSColor, _ bold: Bool = false, _ line: CGFloat = 0) {
    let p = NSMutableParagraphStyle(), f = NSFont.systemFont(ofSize: size, weight: bold ? .bold : .regular)
    p.lineBreakStrategy = .hangulWordPriority                             // 한글이 낱말 가운데서 끊기지 않게
    var a: [NSAttributedString.Key: Any] = [.font: f, .foregroundColor: color, .paragraphStyle: p]
    if line > 0 { p.minimumLineHeight = line; p.maximumLineHeight = line; a[.baselineOffset] = (line - f.ascender + f.descender) / 4 }
    t.attributedStringValue = NSAttributedString(string: s, attributes: a)
}

final class Btn: NSButton {
    let go: () -> Void, look: String
    init(_ title: String, _ look: String, _ go: @escaping () -> Void) {
        self.go = go; self.look = look
        super.init(frame: .zero)
        let ink = ["main": "#120A2A", "red": "#FFB3BC", "link": "#C4B2FF"][look] ?? "#ECEAF2"
        var a: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: look == "link" ? 13 : 14, weight: look == "main" || look == "red" ? .bold : .regular), .foregroundColor: C(ink)]
        if look == "link" { a[.underlineStyle] = NSUnderlineStyle.single.rawValue }
        self.title = title; attributedTitle = NSAttributedString(string: title, attributes: a)
        isBordered = false; setButtonType(.momentaryChange); target = self; action = #selector(press); wantsLayer = true
        let w = ceil(attributedTitle.size().width)
        setFrameSize(NSSize(width: look == "link" ? w + 4 : w + 40, height: 42))
        if look != "link" {
            layer!.backgroundColor = C(["main": "#A78BFA", "line": "#191822", "red": "#2A1A1F"][look] ?? "#1E1D27").cgColor
            layer!.cornerRadius = look == "line" ? 9 : 21; layer!.cornerCurve = .continuous
            if look == "line" { layer!.borderWidth = 1; layer!.borderColor = C("#5A5768").cgColor }
        }
        addTrackingArea(NSTrackingArea(rect: .zero, options: [.mouseEnteredAndExited, .activeInActiveApp, .inVisibleRect], owner: self))
    }
    convenience init(_ title: String, _ go: @escaping () -> Void) { self.init(title, "soft", go) }
    required init?(coder: NSCoder) { nil }
    @objc private func press() { go() }
    override func mouseEntered(with e: NSEvent) { alphaValue = 0.86 }
    override func mouseExited(with e: NSEvent) { alphaValue = 1 }
    override func resetCursorRects() { addCursorRect(bounds, cursor: .pointingHand) }
    override var focusRingMaskBounds: NSRect { bounds }
    override func drawFocusRingMask() { let r = look == "line" ? 9.0 : look == "link" ? 3 : 21; NSBezierPath(roundedRect: bounds, xRadius: r, yRadius: r).fill() }
    override var acceptsFirstResponder: Bool { true }
}

// 위에서 아래로 자라는 자리에 그린 그림. 화면보다 두 배 촘촘하게 한 번만 그려 둠
func Picture(_ w: CGFloat, _ h: CGFloat, _ draw: (CGContext) -> Void) -> CGImage {
    let k: CGFloat = 2, c = CGContext(data: nil, width: Int(w * k), height: Int(h * k), bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    c.translateBy(x: 0, y: h * k); c.scaleBy(x: k, y: -k)
    draw(c)
    return c.makeImage()!
}
func Fade(_ c: CGContext, _ from: String, _ to: String, _ a: CGPoint, _ b: CGPoint) {
    c.drawLinearGradient(CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB)!, colors: [C(from).cgColor, C(to).cgColor] as CFArray, locations: [0, 1])!, start: a, end: b, options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
}

// SVG처럼 적은 길: M L H V C Q A Z(모두 큰 글자)
func Way(_ s: String) -> CGPath {
    let p = CGMutablePath(), u = Array(s.utf8)
    var i = 0, cmd: UInt8 = 0, at = CGPoint.zero, first = CGPoint.zero
    func skip() { while i < u.count, u[i] == 32 || u[i] == 44 { i += 1 } }
    func num() -> CGFloat {
        skip(); let from = i
        while i < u.count, u[i] == 45 || u[i] == 46 || (u[i] >= 48 && u[i] <= 57) { if u[i] == 45 && i > from { break }; i += 1 }
        return CGFloat(Double(String(decoding: u[from..<i], as: UTF8.self)) ?? 0)
    }
    func pt() -> CGPoint { let x = num(); return CGPoint(x: x, y: num()) }
    while true {
        skip()
        if i >= u.count { return p }
        if u[i] >= 65 { cmd = u[i]; i += 1 }
        switch cmd {
        case 77: at = pt(); first = at; p.move(to: at); cmd = 76
        case 76: at = pt(); p.addLine(to: at)
        case 72: at.x = num(); p.addLine(to: at)
        case 86: at.y = num(); p.addLine(to: at)
        case 67: let a = pt(), b = pt(); at = pt(); p.addCurve(to: at, control1: a, control2: b)
        case 81: let a = pt(); at = pt(); p.addQuadCurve(to: at, control: a)
        case 65: let r = pt(), turn = num(), large = num() != 0, sweep = num() != 0, to = pt(); arc(p, at, to, r, turn, large, sweep); at = to
        case 90: p.closeSubpath(); at = first
        default: return p
        }
    }
}
private func arc(_ p: CGMutablePath, _ a: CGPoint, _ b: CGPoint, _ r: CGPoint, _ turn: CGFloat, _ large: Bool, _ sweep: Bool) {
    var rx = abs(r.x), ry = abs(r.y); let f = turn * .pi / 180
    if rx == 0 || ry == 0 || a == b { return p.addLine(to: b) }
    let dx = (a.x - b.x) / 2, dy = (a.y - b.y) / 2, x = cos(f) * dx + sin(f) * dy, y = -sin(f) * dx + cos(f) * dy
    let big = x * x / (rx * rx) + y * y / (ry * ry)
    if big > 1 { rx *= sqrt(big); ry *= sqrt(big) }
    let q = max(0, (rx * rx * ry * ry - rx * rx * y * y - ry * ry * x * x) / (rx * rx * y * y + ry * ry * x * x)), s = (large == sweep ? -1 : 1) * sqrt(q)
    let cx = s * rx * y / ry, cy = -s * ry * x / rx
    let from = atan2((y - cy) / ry, (x - cx) / rx); var by = atan2((-y - cy) / ry, (-x - cx) / rx) - from
    if sweep && by < 0 { by += 2 * .pi } else if !sweep && by > 0 { by -= 2 * .pi }
    var t = CGAffineTransform(translationX: cos(f) * cx - sin(f) * cy + (a.x + b.x) / 2, y: sin(f) * cx + cos(f) * cy + (a.y + b.y) / 2).rotated(by: f).scaledBy(x: rx, y: ry)
    // 조각내어 굽은 선으로
    let n = max(1, Int(ceil(abs(by) / (.pi / 2)))), d = by / CGFloat(n), k = 4 / 3 * tan(d / 4)
    for i in 0..<n {
        let u = from + d * CGFloat(i), v = u + d
        withUnsafePointer(to: &t) { m in
            p.addCurve(to: CGPoint(x: cos(v), y: sin(v)).applying(m.pointee), control1: CGPoint(x: cos(u) - k * sin(u), y: sin(u) + k * cos(u)).applying(m.pointee), control2: CGPoint(x: cos(v) + k * sin(v), y: sin(v) - k * cos(v)).applying(m.pointee))
        }
    }
}

// 선으로 그린 작은 그림(26x26)
final class Icon: NSView {
    let line = CAShapeLayer()
    init(_ d: String, _ color: NSColor, size: CGFloat = 26, thick: CGFloat = 2.2) {
        super.init(frame: NSRect(x: 0, y: 0, width: size, height: size))
        layer = CALayer(); wantsLayer = true
        line.fillColor = nil; line.lineCap = .round; line.lineJoin = .round; line.strokeColor = color.cgColor; line.lineWidth = thick * size / 26
        layer!.addSublayer(line); show(d); setAccessibilityElement(false)
    }
    required init?(coder: NSCoder) { nil }
    func show(_ d: String) { let k = frame.width / 26; var t = CGAffineTransform(a: k, b: 0, c: 0, d: -k, tx: 0, ty: frame.height); line.path = Way(d).copy(using: &t) }
}

// 레코드 한 장. 가운데 이름표만 돎
final class Record: NSView {
    private let label = CALayer()
    private static var still: Bool { NSWorkspace.shared.accessibilityDisplayShouldReduceMotion }

    init(radius R: CGFloat) {
        super.init(frame: NSRect(x: 0, y: 0, width: R * 2, height: R * 2))
        layer = CALayer(); wantsLayer = true
        let k = R / 196, disc = CALayer(); disc.frame = bounds; disc.contents = Self.vinyl(R); layer!.addSublayer(disc)
        let mid = CGPoint(x: R, y: R), whole = CGRect(x: 0, y: 0, width: 140, height: 140)
        label.bounds = CGRect(x: 0, y: 0, width: 140 * k, height: 140 * k); label.position = mid
        label.contents = Picture(140, 140) { c in
            c.saveGState(); c.addEllipse(in: whole); c.clip(); Fade(c, "#C9B0FF", "#6E5CF2", CGPoint(x: 25, y: 16), CGPoint(x: 115, y: 124)); c.restoreGState()
            c.setStrokeColor(C("#F6F3FF").cgColor); c.setLineWidth(12.5); c.setLineCap(.round); c.addPath(Way("M34,54 V86 M58.5,32 V108 M83,44 V96 M106,55 V85")); c.strokePath()
        }
        layer!.addSublayer(label)
        let pin = CALayer(); pin.bounds = CGRect(x: 0, y: 0, width: 16 * k, height: 16 * k); pin.position = mid
        pin.contents = Picture(16, 16) { c in
            for (r, f, o) in [(6.5, "#2B2937", 0.0), (5.0, "#D8D5E4", 0), (2.2, "#FFFFFF", 1.2)] as [(CGFloat, String, CGFloat)] { c.setFillColor(C(f).cgColor); c.fillEllipse(in: CGRect(x: 8 - r - o, y: 8 - r - o, width: r * 2, height: r * 2)) }
        }
        layer!.addSublayer(pin)
        setAccessibilityElement(false)
    }
    required init?(coder: NSCoder) { nil }

    // 천천히 돌기 시작하고, 멈출 때는 미끄러지다 멈춤. 1초에 60도
    func turn(_ on: Bool) {
        if Self.still { return }
        let key = "transform.rotation.z", now = (label.presentation() ?? label).value(forKeyPath: key) as? CGFloat ?? 0, t = label.convertTime(CACurrentMediaTime(), from: nil), ease = 36 * CGFloat.pi / 180
        label.removeAllAnimations()
        CATransaction.begin(); CATransaction.setDisableActions(true)
        let a = CABasicAnimation(keyPath: key); a.fromValue = now; a.toValue = now - ease; a.beginTime = t; a.duration = 1.2
        if on {
            a.timingFunction = CAMediaTimingFunction(controlPoints: 1 / 3, 0, 2 / 3, 1 / 3)
            let b = CABasicAnimation(keyPath: key); b.fromValue = now - ease; b.toValue = now - ease - 2 * .pi; b.beginTime = t + 1.2; b.duration = 6; b.repeatCount = .infinity
            slow(b); label.add(b, forKey: "go")
        } else { a.timingFunction = CAMediaTimingFunction(controlPoints: 1 / 3, 2 / 3, 2 / 3, 1); label.setValue(now - ease, forKeyPath: key) }
        slow(a); label.add(a, forKey: "ease")
        CATransaction.commit()
    }
    private func slow(_ a: CAAnimation) { if #available(macOS 12, *) { a.preferredFrameRateRange = CAFrameRateRange(minimum: 24, maximum: 30, preferred: 30) } }

    // 레코드의 홈과 빛. 점 하나하나를 셈으로 그림(Stage.cs의 Vinyl과 같은 셈)
    private static var made: [CGFloat: CGImage] = [:]
    private static func vinyl(_ R: CGFloat) -> CGImage {
        if let have = made[R] { return have }
        let scale = 2.0, r_ = Double(R), n = Int(r_ * 2 * scale)
        var sheen = [Double](repeating: 0, count: 1440)
        for (at, wide, much) in [(300, 13, 1), (318, 20, 0.5), (262, 8, 0.55), (118, 15, 0.72), (98, 24, 0.38), (20, 10, 0.28), (200, 12, 0.2)] as [(Double, Double, Double)] {
            for i in 0..<1440 { let d = abs((Double(i) / 4 - at + 540).truncatingRemainder(dividingBy: 360) - 180) / wide; sheen[i] += much * exp(-d * d) }
        }
        func noise(_ x: Double, _ k: Double) -> Double { let v = sin(x) * k; return v - v.rounded(.down) }
        let rings = Int(r_ * 8) + 2
        var floor_ = [Double](repeating: 9, count: rings), take = floor_, rim = floor_
        for i in 0..<rings {
            let r = Double(i) / 8, u = r / r_, h = noise((r * 2).rounded(.down) * 12.9898, 43758.5453), slow = noise((r / 5.5).rounded(.down) * 78.233, 12543.123)
            var gap = 0.0
            for g in [0.80, 0.635, 0.50] { gap = max(gap, exp(-pow((u - g) / 0.0045, 2))) }
            let inner = u > 0.40 && u < 0.965
            if inner { floor_[i] = 11 + 5 * h * (1 - gap) }
            take[i] = (inner ? (0.62 + 0.26 * h + 0.22 * slow) * (1 - 0.55 * gap) : 0.35) * (0.55 + 0.45 * max(0, min(1, (u - 0.37) / 0.5)))
            rim[i] = exp(-pow((u - 0.985) / 0.008, 2))
        }
        func to(_ v: Double, _ a: Double) -> UInt8 { UInt8(max(0, min(255, v)) * a) }
        var px = [UInt8](repeating: 0, count: n * n * 4)
        px.withUnsafeMutableBufferPointer { px in
            for y in 0..<n { for x in 0..<n {
                let X = (Double(x) + 0.5) / scale - r_, Y = (Double(y) + 0.5) / scale - r_, r = (X * X + Y * Y).squareRoot(), a = max(0, min(1, (r_ - r) * scale + 0.5))
                if a <= 0 { continue }
                let k = min(rings - 1, Int(r * 8)), o = (y * n + x) * 4, s = sheen[(Int(atan2(Y, X) * 720 / .pi) + 1440) % 1440], light = s * take[k], edge = rim[k] * (30 + 70 * s)
                px[o] = to(floor_[k] + light * 144 + edge, a); px[o + 1] = to(floor_[k] + light * 124 + edge * 0.95, a); px[o + 2] = to(floor_[k] + 4 + light * 186 + edge * 1.1, a); px[o + 3] = UInt8(a * 255)
            } }
        }
        let img = CGImage(width: n, height: n, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: n * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.premultipliedLast.rawValue),
                          provider: CGDataProvider(data: Data(px) as CFData)!, decode: nil, shouldInterpolate: true, intent: .defaultIntent)!
        made[R] = img
        return img
    }
}
