// 맥의 작은 설치 파일. 동의를 받고 → 나머지를 받아 응용 프로그램 폴더에 놓음. 앱을 지우는 것은 앱의 '모두 지우고 닫기'가 함
// 묶기: packaging/build_setup_mac.sh. 맥에 들어 있는 것만 써서 따로 까는 것이 없음
import AppKit

func Browse(_ url: String) { NSWorkspace.shared.open(URL(string: url)!, configuration: NSWorkspace.OpenConfiguration()) { _, e in if let e = e { Log.add("브라우저: \(e.localizedDescription)") } } }      // 브라우저가 켜질 때까지 창이 멈추지 않게
let Rick = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"                  // login_page.py의 RICK과 같은 것
let Top: CGFloat = 32

final class Screen: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private let win = NSWindow(contentRect: NSRect(x: 0, y: 0, width: Stage.wide, height: Top + Stage.up + Stage.low), styleMask: [.titled, .closable, .miniaturizable, .fullSizeContentView], backing: .buffered, defer: false)
    private let root = Flip(), body = Flip(), disc = Record(radius: 196)
    private var more: Flip?, job: Install?, stage: Stage?
    private var page = "", leave = false, before: String?, app = Where.app
    private var over = false                                              // 창을 닫는 중
    private let wide: CGFloat = 498

    func applicationDidFinishLaunching(_ n: Notification) {
        let twins = NSRunningApplication.runningApplications(withBundleIdentifier: Bundle.main.bundleIdentifier ?? "").filter { $0.processIdentifier != getpid() }
        if let first = twins.first { first.activate(options: [.activateIgnoringOtherApps]); exit(0) }
        win.title = Info.name + " 설치"; win.titleVisibility = .hidden; win.titlebarAppearsTransparent = true; win.isRestorable = false; win.isMovableByWindowBackground = true
        win.appearance = NSAppearance(named: .darkAqua); win.backgroundColor = Bg; win.delegate = self; win.isReleasedWhenClosed = false
        root.wantsLayer = true; win.contentView = root
        let t = Text(win.title, 12, Muted); t.setFrameOrigin(NSPoint(x: (Stage.wide - t.frame.width) / 2, y: 7)); root.addSubview(t)
        body.frame = NSRect(x: 0, y: Top, width: Stage.wide, height: Stage.up + Stage.low); body.wantsLayer = true; body.layer!.masksToBounds = true; root.addSubview(body)
        menu(); begin()
        win.center(); win.makeKeyAndOrderFront(nil); NSApp.activate(ignoringOtherApps: true)
    }

    private func menu() {
        let bar = NSMenu(), a = NSMenu(), w = NSMenu(title: "윈도우")
        a.addItem(withTitle: win.title + " 종료", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        w.addItem(withTitle: "닫기", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w"); w.addItem(withTitle: "최소화", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        for m in [a, w] { let i = NSMenuItem(); i.submenu = m; bar.addItem(i) }
        NSApp.mainMenu = bar
    }

    // ------------------------------------------------------------ 깔기
    private func begin() {
        before = Install.installed(); Info.before = before ?? ""
        if before == nil { ask() } else {
            say("이미 깔려 있어요", (before == "" ? "" : Info.fit("지금 쓰는 것은 {전}이에요. ")) + "새 버전이 있는지 보고 있어요.", [Btn(Info.fit("{앱} 켜기"), "main", open), Btn("닫기", close)]); page = "known"
        }
        Release.begin({ [weak self] in self?.over ?? true }) { ok in DispatchQueue.main.async { self.found(ok) } }
    }
    // 가장 새 버전을 알게 됨(ok가 아니면 아직 모름). 그 화면을 보고 있을 때만 바꿈
    private func found(_ ok: Bool) {
        if page == "ask" && ok { ask() } else if page == "known" { if ok { compare() } else { add("인터넷이 안 되는 것 같아요. 이어지면 저절로 다시 볼게요.") } }
    }
    private func compare() {
        let was = (before ?? "").split(separator: ".").compactMap { Int($0) }, mine = Info.version.split(separator: ".").compactMap { Int($0) }
        if was.count == 3 && mine.lexicographicallyPrecedes(was) { say("더 새 버전이 깔려 있어요", Info.fit("지금 쓰는 {앱}는 {전}이고, 받을 수 있는 것은 {판}예요.\n그대로 두면 돼요."), [Btn(Info.fit("{앱} 켜기"), "main", open), Btn(Info.fit("{판}로 바꾸기"), ask)]) }
        else if before == Info.version { say("이미 깔려 있어요", Info.fit("{판}가 깔려 있어서 켜기만 하면 돼요.\n앱이 이상하면 다시 깔아 보세요. 로그인과 설정은 그대로 남아요."), [Btn(Info.fit("{앱} 켜기"), "main", open), Btn("다시 깔기", ask), Btn("닫기", close)]) }
        else { ask() }
    }

    private func ask() {
        let on = before != nil && Running.app(), known = Release.ready, from = known ? "동의하면 GitHub에서 \(Info.mb(Release.size))를 받아요." : "동의하면 GitHub에서 받아 와요."
        func size(_ k: String) -> String { known ? Info.mb(Info.num(k)) : "" }
        var v: [(NSView, CGFloat)] = []
        if before == nil { v.append((Text(Info.get("slogan"), 13, Muted), 0)) }
        v.append((Text(Info.fit(before == nil ? "{이름}를 설치할까요?" : !known ? "새 버전으로 바꿀까요?" : before == Info.version ? "{판}를 다시 깔까요?" : "{판}로 바꿀까요?"), 27, Ink, bold: true, line: 36, width: wide), before == nil ? 8 : 0))
        v.append((para(before == nil ? "아래 부품이 있어야 노래가 나와요. " + from : (before != "" && before != Info.version ? Info.fit("지금은 {전}이 깔려 있어요. ") : "") + "로그인, 설정, 플레이리스트는 그대로 남아요. " + from, 14, Sub), 6))
        var gap: CGFloat = 16
        for (n, s, w, c) in [(Info.fit("{앱} 앱"), size("app"), "화면과 대기열, 칼리와 다 같이 듣기", Muted), ("FFmpeg", size("ffmpeg"), "음악 파일을 읽고, 통화방에 보낼 소리를 만들어요", Muted),
                             ("yt-dlp", "앱 안에", "유튜브와 사운드클라우드에서 고른 노래를 가져와요", Muted), ("Python과 작은 부품들", size("rest"), "앱이 돌아가는 바탕이에요", Muted), ("WebKit", "이미 있어요", "앱 창을 그려요. macOS에 들어 있는 것을 써요", Good)] {
            let r = Flip(frame: NSRect(x: 0, y: 0, width: wide - 10, height: 40)), a = Text(n, 14.5, Ink, bold: true), b = Text(s, 13, c), d = Text(w, 13, Muted, width: wide - 10)
            b.setFrameOrigin(NSPoint(x: r.frame.width - b.frame.width, y: 1)); d.setFrameOrigin(NSPoint(x: 0, y: 21)); for x in [a, b, d] { r.addSubview(x) }
            v.append((r, gap)); gap = 9
        }
        let place = Where.app.hasPrefix("/Applications") ? "응용 프로그램 폴더" : "내 폴더 안의 응용 프로그램 폴더"
        v.append((para(Info.fit(on ? "{앱}가 켜져 있어요. 설치하는 동안 앱을 끌게요." : "모두 \(known ? Info.mb(Info.num("all")) : "200MB쯤")이고 \(place)에 하나로 깔려요. 디스코드를 켜면 {앱}도 작게 열려요(설정에서 끌 수 있어요). 지울 때는 설정의 \"모두 지우고 닫기\" 하나면 돼요."), 12.5, Dim), 12))
        tall(v, link: Btn("부품과 라이선스 자세히", "link", parts), [Btn("동의 안 해요", no), Btn(before == nil ? "동의하고 설치" : "동의하고 바꾸기", "main", go)])
        page = "ask"
    }
    private func parts() {
        var v: [(NSView, CGFloat)] = [(Text("부품과 라이선스", 27, Ink, bold: true, line: 36, width: wide), 0)]
        for l in Info.text("parts.txt").split(separator: "\n") {
            let c = l.split(separator: "|", omittingEmptySubsequences: false).map(String.init)
            if c.count < 3 { continue }
            let r = Flip(frame: NSRect(x: 0, y: 0, width: wide - 10, height: 0)), a = Text(c[0], 13, .white, bold: true), b = Text("· " + c[1], 13, Muted, width: wide - 20 - a.frame.width), d = Text(c[2], 13, Sub, width: wide - 10)
            b.setFrameOrigin(NSPoint(x: a.frame.width, y: 0)); d.setFrameOrigin(NSPoint(x: 0, y: b.frame.height + 2)); r.setFrameSize(NSSize(width: wide - 10, height: b.frame.height + 2 + d.frame.height)); for x in [a, b, d] { r.addSubview(x) }
            v.append((r, 9))
        }
        tall(v, link: Btn("전체 글 보기", "link", whole), [Btn("돌아가기", "main", ask)])
    }
    private func whole() {
        let t = NSTextView(frame: NSRect(x: 0, y: 0, width: wide - 10, height: 10)); t.isEditable = false; t.drawsBackground = false; t.textColor = Sub; t.font = .systemFont(ofSize: 12.5); t.textContainerInset = .zero
        t.string = Info.text("THIRD_PARTY.md").replacingOccurrences(of: "**", with: "").replacingOccurrences(of: "`", with: ""); t.sizeToFit(); t.setAccessibilityLabel("같이 들어 있는 다른 프로그램")
        tall([(t, 0)], link: nil, [Btn("돌아가기", "main", parts)])
    }
    private func no() {
        Browse(Rick)
        say("설치하지 않았어요", (before == nil ? "이 컴퓨터에 남긴 것은 하나도 없어요." : Info.fit("지금 쓰는 {앱}는 그대로예요.")) + "\n대신 위로곡 한 곡을 브라우저에 틀어 뒀어요.", [Btn("마음이 바뀌었어요", ask), Btn("닫기", close)])
    }

    private func go() {
        page = ""
        let s = Stage(), j = Install(); clear(); s.setFrameOrigin(.zero); body.addSubview(s); stage = s; job = j
        s.cancel = { j.stop = true }
        // 받는 쪽은 1초에 수백 번 말하므로 화면은 0.1초에 한 번만 고침
        let gate = NSLock(); var have: Int64 = 0, size: Int64 = 0, cut: String?, what: String?, part = -1.0, got = false, phase = false, due = false, last = Date.distantPast
        let show = { [weak self] in
            gate.lock(); let h = have, n = size, c = cut, w = what, p = part, g = got, two = phase; got = false; due = false; gate.unlock()
            guard let me = self, me.job === j else { return }
            if two { s.step(w, p) } else if g { s.got(h, n, c) }
            if j.fixed { s.locked() }
        }
        let tell = { (now: Bool) in
            gate.lock(); if due || (!now && Date().timeIntervalSince(last) < 0.1) { gate.unlock(); return }
            due = true; last = Date(); gate.unlock(); DispatchQueue.main.async(execute: show)
        }
        j.got = { h, n, c in gate.lock(); let now = c != cut || n != size || h == n; have = h; size = n; cut = c; got = true; gate.unlock(); tell(now) }
        j.tell = { w, p in gate.lock(); let now = (w != nil && w != what) || !phase; phase = true; if let w = w { what = w }; if p >= 0 { part = p }; gate.unlock(); tell(now) }
        Thread.detachNewThread { var bad: Error?; do { try j.go() } catch { bad = error }; DispatchQueue.main.async { self.job = nil; self.done(bad) } }
    }
    private func done(_ bad: Error?) {
        let same = before == nil ? Install.same : "쓰던 앱은 그대로예요."
        stage?.close()
        if bad is Cancelled { Files.dropGot(); if leave { return close() }; return say("설치를 그만뒀어요", "받은 것도 모두 지웠어요. " + same, [Btn("다시 하기", "main", ask), Btn("닫기", close)]) }
        if let b = bad {
            Log.add("\(b)")
            let p = b as? Problem ?? Problem(title: "뜻밖의 문제로 멈췄어요", text: "아래 기록을 복사해서 보내 주면 볼게요.\n" + Install.same)
            var f = [Btn("다시 해 보기", "main", go)]
            f.append(p.settings ? Btn("시스템 설정 열기") { Browse("x-apple.systempreferences:com.apple.preference.security?Privacy_AppBundles") } : Btn("다른 방법으로 받기") { Browse(Release.page) })
            return say(p.title, p.text.replacingOccurrences(of: Install.same, with: same), f + [Btn("기록 복사", copy), Btn("닫기", close)])
        }
        before = Info.version; Info.before = Info.version; Files.dropGot()
        stage?.finish("나중에는 응용 프로그램 폴더에서 켜요.\n받은 설치 파일은 이제 지워도 돼요.", start: open, later: close)
    }
    private func open() {
        Install.open_ { e in
            if let e = e { Log.add("\(e)"); self.say("앱을 켜지 못했어요", Info.fit("응용 프로그램 폴더에서 {이름}를 눌러 주세요."), [Btn("기록 복사", self.copy), Btn("닫기", self.close)]) } else { self.close() }
        }
    }
    private func copy() { let p = NSPasteboard.general; p.clearContents(); p.setString(Log.all, forType: .string); add("복사했어요. 붙여넣어서 보내 주세요.") }

    // ------------------------------------------------------------ 창
    private func close() { over = true; win.orderOut(nil); Files.dropGot(); Files.own(); exit(0) }
    private func mayClose() -> Bool {                                     // 한 번 묻고, 또 누르면 놓던 것을 치운 다음에 닫음
        guard let j = job else { return true }
        if j.fixed { return false }
        if let s = stage, !s.asking && !leave { s.ask() } else { leave = true; stage?.cancel() }
        return false
    }
    func windowShouldClose(_ s: NSWindow) -> Bool { if mayClose() { close() }; return false }
    func applicationShouldTerminate(_ a: NSApplication) -> NSApplication.TerminateReply { if mayClose() { close() }; return .terminateCancel }

    // ------------------------------------------------------------ 조각
    private func clear() { stage?.close(); stage = nil; more = nil; body.subviews.forEach { $0.removeFromSuperview() } }
    private func para(_ s: String, _ size: CGFloat, _ c: NSColor) -> NSTextField { Text(s, size, c, line: (size * 1.6).rounded(), width: wide - 10) }
    private func left(_ x: CGFloat) { let v = NSView(frame: NSRect(x: 0, y: 0, width: 270, height: body.frame.height)); v.wantsLayer = true; v.layer!.masksToBounds = true; disc.setFrameOrigin(NSPoint(x: x, y: v.frame.height - 392 - 74)); v.addSubview(disc); body.addSubview(v) }

    // 글이 위에서부터 놓이고 넘치면 굴러감. 단추는 아래
    private func tall(_ v: [(NSView, CGFloat)], link: Btn?, _ b: [Btn]) {
        page = ""; clear(); left(-186)
        let H = body.frame.height, y = H - 28 - 42, room = NSRect(x: 278, y: 8, width: wide + 18, height: y - 14 - 8), all = Flip(); var at: CGFloat = 0
        for (x, gap) in v { at += gap; x.setFrameOrigin(NSPoint(x: 0, y: at)); all.addSubview(x); at += x.frame.height }
        all.setFrameSize(NSSize(width: wide, height: max(at, room.height)))
        let s = NSScrollView(frame: room); s.drawsBackground = false; s.hasVerticalScroller = at > room.height; s.scrollerStyle = .overlay; s.verticalScrollElasticity = at > room.height ? .automatic : .none; s.documentView = all; body.addSubview(s); all.scroll(.zero)
        var x = Stage.wide - 36
        for i in b.reversed() { x -= i.frame.width; i.setFrameOrigin(NSPoint(x: x, y: y)); body.addSubview(i); x -= 10 }
        if let l = link { l.setFrameOrigin(NSPoint(x: 278, y: y)); body.addSubview(l) }
        win.makeFirstResponder(nil)
    }
    private func say(_ title: String, _ words: String, _ b: [Btn]) {
        page = ""; clear(); left(-126)
        let a = Text(title, 31, Ink, bold: true, line: 42, width: wide), t = para(words, 14, Sub), m = Flip(frame: NSRect(x: 278, y: 0, width: wide, height: 60)), high = a.frame.height + 10 + t.frame.height + 24 + 42
        var y = ((body.frame.height - 64 - high) / 2).rounded(), x: CGFloat = 278
        a.setFrameOrigin(NSPoint(x: 278, y: y)); y += a.frame.height + 10; t.setFrameOrigin(NSPoint(x: 278, y: y)); y += t.frame.height + 24
        for i in b { i.setFrameOrigin(NSPoint(x: x, y: y)); body.addSubview(i); x += i.frame.width + 10 }
        m.setFrameOrigin(NSPoint(x: 278, y: y + 42 + 18)); more = m
        for v in [a, t, m] as [NSView] { body.addSubview(v) }
        win.makeFirstResponder(nil)
    }
    private func add(_ s: String) { more?.subviews.forEach { $0.removeFromSuperview() }; more?.addSubview(para(s, 12.5, Dim)) }
}

let screen = Screen()
NSApplication.shared.setActivationPolicy(.regular)
NSApp.delegate = screen
NSApp.run()
