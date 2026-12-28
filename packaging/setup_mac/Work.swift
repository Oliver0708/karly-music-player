// 맥의 작은 설치 파일이 하는 일(화면 없음). 화면은 Screens.swift와 Stage.swift, 받는 일은 Get.swift. 차례와 말은 윈도우의 packaging/setup/Work.cs와 같음
//   짐(….pack)을 받아 지문을 봄 → 임시 폴더에 풀며 파일마다 지문을 봄 → 새 앱을 한 번 돌려 봄(--ready-check) → 켜진 앱을 끔 → 응용 프로그램 폴더의 이름만 바꿈
//   이름을 바꾸기 전에 멈추면 전 그대로이고, 바꾸다 안 되면 쓰던 앱을 돌려놓음
// 임시 폴더에 푸는 까닭: 켜져 있는 앱은 제 옆의 '….karly-new'를 치움. 도중에 꺼져서 남아도 맥이 알아서 비우는 곳임
import AppKit
import Compression
import CryptoKit

struct Problem: Error { let title: String, text: String; var settings = false }      // 화면에 그대로 보여 줄 말. settings: 시스템 설정을 여는 단추도
struct Cancelled: Error {}

enum Log {                                  // 파일로 안 남김. 안 됐을 때 '기록 복사'로만 나감
    private static let lock = NSLock()
    private static var lines: [String] = []
    static func add(_ s: String) {
        let f = DateFormatter(); f.dateFormat = "HH:mm:ss"
        lock.lock(); lines.append(f.string(from: Date()) + " " + s); lock.unlock()
    }
    static var all: String {
        lock.lock(); defer { lock.unlock() }
        return "\(Info.name) \(Info.version), macOS \(ProcessInfo.processInfo.operatingSystemVersionString)\n" + lines.joined(separator: "\n").replacingOccurrences(of: NSHomeDirectory(), with: "~")
    }
}

enum Info {                                 // 묶을 때 넣은 값(Resources/info.txt)과, 부품표에서 읽은 값
    private static let lock = NSRecursiveLock()
    private static var texts: [String: String] = [:]
    private static var d: [String: String] = {
        var o: [String: String] = [:]
        for l in embedded("info.txt").split(separator: "\n") { if let i = l.firstIndex(of: "=") { o[String(l[..<i])] = String(l[l.index(after: i)...]) } }
        return o
    }()
    static func embedded(_ n: String) -> String { (try? String(contentsOf: Bundle.main.resourceURL!.appendingPathComponent(n), encoding: .utf8)) ?? "" }
    static func set(_ k: String, _ v: String) { lock.lock(); d[k] = v; lock.unlock() }
    static func setText(_ k: String, _ v: String) { lock.lock(); texts[k] = v; lock.unlock() }
    static func text(_ k: String) -> String { lock.lock(); defer { lock.unlock() }; return texts[k] ?? embedded(k) }
    static func get(_ k: String) -> String { lock.lock(); defer { lock.unlock() }; return d[k] ?? "" }
    static func num(_ k: String) -> Int64 { Int64(get(k)) ?? 0 }
    static var name: String { Info.get("name") }
    static var version: String { Info.get("version") }
    static var before = ""                  // {전}: 지금 깔려 있는 버전
    static func mb(_ n: Int64) -> String { "\((n + 500_000) / 1_000_000)MB" }

    // 글 속의 {앱} {이름} {판} {전}에 말을 끼우고 뒤의 를/을, 가/이를 맞춤 (karly_app/names.py의 fit과 같은 규칙. 숫자는 읽는 소리로)
    static func fit(_ s: String) -> String {
        let re = try! NSRegularExpression(pattern: "\\{(앱|이름|판|전)\\}(이에요|예요|으로|로|을|를|은|는|이고|이|가|과|와)?"), ns = s as NSString
        var out = "", at = 0
        for m in re.matches(in: s, range: NSRange(location: 0, length: ns.length)) {
            out += ns.substring(with: NSRange(location: at, length: m.range.location - at)); at = NSMaxRange(m.range)
            let k = ns.substring(with: m.range(at: 1)), p = m.range(at: 2).location == NSNotFound ? "" : ns.substring(with: m.range(at: 2))
            let word = k == "앱" ? get("short") : k == "이름" ? name : k == "판" ? version : before
            guard p != "", p != "이고", let c = word.unicodeScalars.last?.value else { out += word + p; continue }
            let end = c >= 0xAC00 && c <= 0xD7A3 ? (c - 0xAC00) % 28 : c >= 48 && c <= 57 ? [21, 8, 0, 16, 0, 0, 1, 8, 8, 0][Int(c - 48)] : 0
            let two = [["을", "를"], ["은", "는"], ["이", "가"], ["과", "와"], ["으로", "로"], ["이에요", "예요"]].first { $0.contains(p) }!
            out += word + (end != 0 && !(end == 8 && two[0] == "으로") ? two[0] : two[1])
        }
        return out + ns.substring(from: at)
    }
}

enum Where {
    static let file = "Karly Music Player", id = "com.karly.player"      // 이름이 바뀌어도 이것은 그대로
    static let library = NSHomeDirectory() + "/Library"
    static let data = library + "/Application Support/Karly", cache = library + "/Caches/Karly", update = cache + "/update", got = cache + "/setup"
    static let both = ["/Applications", NSHomeDirectory() + "/Applications"]
    static func app(in folder: String) -> String { "\(folder)/\(file).app" }
    static func beside(_ app: String, _ mark: String) -> String { String(app.dropLast(4)) + mark + ".app" }
    static func main(_ app: String) -> String { app + "/Contents/MacOS/" + file }

    // 쓰던 앱이 있는 자리. 없으면 모두가 쓰는 응용 프로그램 폴더, 거기에 못 쓰는 계정이면 내 폴더 안의 것
    static var app: String {
        for f in both where Files.there(app(in: f)) || Files.there(beside(app(in: f), ".karly-old")) { return app(in: f) }
        return app(in: access(both[0], W_OK) == 0 ? both[0] : both[1])
    }
}

enum Files {
    static let m = FileManager.default
    static func there(_ p: String) -> Bool { var s = stat(); return lstat(p, &s) == 0 }
    @discardableResult static func delete(_ p: String) -> Bool {
        for _ in 0..<6 {
            if !there(p) { return true }
            do { try m.removeItem(atPath: p) } catch { Log.add("못 지움 \(p): \(error.localizedDescription)"); Thread.sleep(forTimeInterval: 0.3) }
        }
        return !there(p)
    }
    static func move(_ a: String, _ b: String) throws {                  // 이름만 바꿈. 있는 것을 덮지 않음
        if there(b) { throw NSError(domain: NSPOSIXErrorDomain, code: Int(EEXIST)) }
        if rename(a, b) != 0 { let e = errno; Log.add("이름 바꾸기 \(a) → \(b): \(String(cString: strerror(e)))"); throw NSError(domain: NSPOSIXErrorDomain, code: Int(e)) }
    }
    static func disk(_ p: String) -> dev_t { var s = stat(); return stat(p, &s) == 0 ? s.st_dev : -1 }

    // 받다 만 것과, 그것 때문에 생긴 빈 폴더를 지움
    static func dropGot() {
        guard there(Where.got) else { return }
        delete(Where.got)
        rmdir(Where.cache)                                                // 비어 있을 때만 지워짐
    }
    static let mark = "KarlySetup-"
    static func temp() throws -> String {
        let t = NSTemporaryDirectory() + mark + "\(getpid())"
        delete(t); try m.createDirectory(atPath: t, withIntermediateDirectories: true); return t
    }
    static func oldTemp() {                                               // 전에 도중에 꺼져서 남은 것
        for n in (try? m.contentsOfDirectory(atPath: NSTemporaryDirectory())) ?? [] where n.hasPrefix(mark) {
            if let pid = pid_t(n.dropFirst(mark.count)), pid != getpid(), kill(pid, 0) != 0 { delete(NSTemporaryDirectory() + n) }
        }
    }
    // 맥이 이 설치 파일의 이름으로 만들 수 있는 것. 창을 닫을 때 치움
    static func own() {
        let id = Bundle.main.bundleIdentifier ?? "com.karly.setup", l = Where.library
        for p in ["\(l)/Caches/\(id)", "\(l)/HTTPStorages/\(id)", "\(l)/WebKit/\(id)", "\(l)/Saved Application State/\(id).savedState", "\(l)/Preferences/\(id).plist"] where there(p) { try? m.removeItem(atPath: p) }
    }
}

// ---------------------------------------------------------------- 켜져 있는 Karly
enum Running {
    static func app() -> Bool { !NSRunningApplication.runningApplications(withBundleIdentifier: Where.id).isEmpty }

    private static func inside(_ folders: [String]) -> [pid_t] {
        var ids = [pid_t](repeating: 0, count: 8192)
        let n = Int(proc_listallpids(&ids, Int32(ids.count * MemoryLayout<pid_t>.size)))
        return ids.prefix(max(0, n)).filter { p in
            var b = [CChar](repeating: 0, count: 4096)
            guard p > 0, p != getpid(), proc_pidpath(p, &b, UInt32(b.count)) > 0 else { return false }
            let at = String(cString: b)
            return folders.contains { at.hasPrefix($0 + "/") || at.hasPrefix("/private" + $0 + "/") }
        }
    }

    // Cmd+Q와 같은 부탁을 해서 하던 일(설정 적기, 칼리에게 넘기기)을 마치고 끝나게 함. 안 끝나면 끔
    static func stop(_ folders: [String]) {
        let end = Date() + 12
        var asked = Set<pid_t>(), hard = false
        while true {
            let apps = NSRunningApplication.runningApplications(withBundleIdentifier: Where.id).filter { !$0.isTerminated }
            let on = Set(inside(folders)).union(apps.map(\.processIdentifier).filter { kill($0, 0) == 0 })
            if on.isEmpty { return }
            for a in apps where asked.insert(a.processIdentifier).inserted { a.terminate() }
            if Date() > end + (hard ? 10 : 0) {
                if hard { return }
                hard = true
                for p in on { Log.add("끔: \(p)"); kill(p, SIGTERM) }
                Thread.sleep(forTimeInterval: 2)
                for p in on where kill(p, 0) == 0 { kill(p, SIGKILL) }
            }
            RunLoop.current.run(until: Date() + 0.2); Thread.sleep(forTimeInterval: 0.1)
        }
    }
}

// ---------------------------------------------------------------- 깔기
final class Install {
    var tell: (String?, Double) -> Void = { _, _ in }                     // 하는 일, 0~1
    var got: (Int64, Int64, String?) -> Void = { _, _, _ in }             // 받은 만큼, 모두, 끊겼으면 까닭
    private let lock = NSLock()
    private var _stop = false, _fixed = false
    var stop: Bool { get { lock.lock(); defer { lock.unlock() }; return _stop } set { lock.lock(); _stop = newValue; lock.unlock() } }        // 그만두기를 눌렀음
    var fixed: Bool { get { lock.lock(); defer { lock.unlock() }; return _fixed } set { lock.lock(); _fixed = newValue; lock.unlock() } }     // 이제는 못 그만둠
    let app = Where.app

    static let same = "이 컴퓨터는 설치하기 전 그대로예요."

    // 깔려 있는 버전. 없으면 nil, 번호를 모르면(0.2.3까지) 빈 글
    static func installed() -> String? {
        let a = Where.app
        guard Files.there(Where.main(a)) else { return nil }
        let v = NSDictionary(contentsOfFile: a + "/Contents/Info.plist")?["CFBundleShortVersionString"] as? String ?? ""
        return v == "0.0.0" ? "" : v
    }

    func check() throws { if stop { throw Cancelled() } }

    func go() throws {
        var tmp: String?
        defer { if let t = tmp { Files.delete(t) } }
        do {
            Files.oldTemp()
            let load = try download()
            defer { close(load) }
            let t = try Files.temp(); tmp = t
            let list = try contents(load)
            try room(list.reduce(0) { $0 + $1.size }, at: t)
            let new = Where.app(in: t)
            try unpack(load, list, to: new)
            try tryOut(new, t)
            try check()
            fixed = true
            try swap(new, t)
            mark()
        } catch let e as NSError where e.domain == NSPOSIXErrorDomain || e.domain == NSCocoaErrorDomain {
            Log.add("\(e)")
            let code = e.domain == NSPOSIXErrorDomain ? e.code : (e.userInfo[NSUnderlyingErrorKey] as? NSError)?.code ?? 0
            if code == Int(ENOSPC) || code == Int(EDQUOT) { throw full(50_000_000) }
            throw Problem(title: "파일을 놓지 못했어요", text: "다른 프로그램이 막고 있을 수 있어요. 조금 뒤에 다시 해 주세요.\n" + Self.same)
        }
    }

    // GitHub에서 받은 짐을 연 채로 돌려줌. 받다 만 것이 있으면 거기서부터. 앱이 이 폴더를 비워도 연 파일은 그대로라 괜찮음
    private func download() throws -> Int32 {
        got(0, 0, nil)
        var gone = 0, tries = 0
        while true {
            do {
                if !Release.ready || gone > 0 { try Release.load() }
                let to = Where.got + "/" + Release.sha.prefix(16) + ".part"
                var s = stat()
                let have = stat(to, &s) == 0 ? Int64(s.st_size) : 0
                try room(Info.num("all") + max(0, Release.size - have), at: NSTemporaryDirectory())
                try Files.m.createDirectory(atPath: Where.got, withIntermediateDirectories: true)
                for n in (try? Files.m.contentsOfDirectory(atPath: Where.got)) ?? [] where Where.got + "/" + n != to { Files.delete(Where.got + "/" + n) }      // 다른 버전을 받다 만 것
                let f = open(to, O_RDWR | O_CREAT | O_CLOEXEC, 0o600)
                if f < 0 { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) }
                do {
                    if flock(f, LOCK_EX | LOCK_NB) != 0 { throw Problem(title: "이미 설치하고 있어요", text: "다른 설치 창이 받고 있어요. 그 창에서 이어서 해 주세요.") }      // 앱도 이 잠금을 보고 안 치움(swap.py의 drop_got)
                    try Web.file(Release.url, f, Release.size, Release.sha, { self.stop }) { self.got($0, Release.size, $1) }
                } catch { close(f); throw error }
                tell("받은 것을 풀고 있어요", 0.05)
                return f
            } catch is Missing {                                          // 그 사이 릴리스가 바뀌었을 수 있어서 한 번만 다시 물음
                gone += 1
                if gone > 1 { throw Problem(title: "지금은 받을 수 없어요", text: "새 버전을 올리는 중일 수 있어요. 조금 뒤에 다시 해 주세요.\n" + Self.same) }
            } catch let e as Broken {
                try check(); got(0, 0, e.why); tries += 1; try Web.rest(tries) { self.stop }
            }
        }
    }

    private struct Item { let size: Int64, sha: String, mode: mode_t, name: String }
    private func odd(_ why: String) -> Problem {
        Log.add("짐: " + why)
        return Problem(title: "받은 파일이 온전하지 않아요", text: "파일이 달라져 있어서 멈췄어요. 조금 뒤에 다시 해 주세요.\n" + Self.same)
    }

    // 짐의 머리: "KPK2", 목록의 길이(4), 목록(줄마다 크기, sha256, 종류와 권한, 이름). 그 뒤는 파일들을 이은 것을 한 번에 xz로 묶은 것
    private func contents(_ f: Int32) throws -> [Item] {
        lseek(f, 0, SEEK_SET)
        let h = try full(f, 8), n = Int(h[4]) | Int(h[5]) << 8 | Int(h[6]) << 16 | Int(h[7]) << 24
        guard Array(h[0..<4]) == Array("KPK2".utf8), n > 0, n < 1 << 22, let t = String(bytes: try full(f, n), encoding: .utf8) else { throw odd("머리") }
        return try t.split(separator: "\n").map { l in
            let c = l.split(separator: "\t", omittingEmptySubsequences: false).map(String.init)
            guard c.count == 4, let size = Int64(c[0]), size >= 0, let mode = mode_t(c[2], radix: 8), c[3] != "", !c[3].hasPrefix("/"), !c[3].split(separator: "/").contains("..") else { throw odd(String(l)) }
            return Item(size: size, sha: c[1], mode: mode, name: c[3])
        }
    }
    private func full(_ f: Int32, _ n: Int) throws -> [UInt8] {
        var b = [UInt8](repeating: 0, count: n), at = 0
        while at < n { let k = b.withUnsafeMutableBytes { read(f, $0.baseAddress! + at, n - at) }; if k <= 0 { throw odd("짧음") }; at += k }
        return b
    }

    private func full(_ more: Int64) -> Problem { Problem(title: "저장 공간이 모자라요", text: Info.mb(more + 1_000_000) + "를 더 비우고 다시 눌러 주세요.\n" + Self.same) }
    private func room(_ size: Int64, at p: String) throws {
        let need = size + 60_000_000
        guard let v = try? URL(fileURLWithPath: p).resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey, .volumeAvailableCapacityKey]) else { return }
        let free = max(v.volumeAvailableCapacityForImportantUsage ?? 0, Int64(v.volumeAvailableCapacity ?? 0))      // 앞의 것은 맥이 비워 줄 수 있는 것까지. 못 셀 때는 0
        if free < need { Log.add("빈 자리 \(free), 필요 \(need)"); throw full(need - free) }
    }

    private func unpack(_ f: Int32, _ list: [Item], to root: String) throws {
        let all = Double(max(1, list.reduce(0) { $0 + $1.size }))
        var done: Int64 = 0, left: Int64 = 0, at = -1, out: Int32 = -1, link = Data(), sha = SHA256()
        defer { if out >= 0 { close(out) } }
        func next() throws {                                              // 다 쓴 파일을 닫으며 지문을 보고, 다음 파일을 엶(빈 파일은 만들고 지나감)
            while left == 0 {
                if at >= 0 {
                    let i = list[at], to = root + "/" + i.name
                    if sha.finalize().map({ String(format: "%02x", $0) }).joined() != i.sha { throw odd("다름: " + i.name) }
                    if i.mode & S_IFMT == S_IFLNK {
                        guard let aim = String(data: link, encoding: .utf8), !aim.hasPrefix("/"), inside(i.name, aim) else { throw odd("링크: " + i.name) }
                        if symlink(aim, to) != 0 { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) }
                    } else {
                        fchmod(out, i.mode & 0o755 | 0o600); close(out); out = -1
                    }
                }
                at += 1
                if at == list.count { return }
                let i = list[at], to = root + "/" + i.name
                try Files.m.createDirectory(atPath: (to as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
                left = i.size; sha = SHA256(); link = Data()
                if i.mode & S_IFMT == S_IFLNK { if i.size > 4096 { throw odd("링크: " + i.name) }; continue }
                out = open(to, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0o600)
                if out < 0 { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) }
            }
        }
        try next()
        let big = 1 << 20
        let src = UnsafeMutablePointer<UInt8>.allocate(capacity: big), dst = UnsafeMutablePointer<UInt8>.allocate(capacity: big)
        defer { src.deallocate(); dst.deallocate() }
        var s = compression_stream(dst_ptr: dst, dst_size: big, src_ptr: UnsafePointer(src), src_size: 0, state: nil)
        guard compression_stream_init(&s, COMPRESSION_STREAM_DECODE, COMPRESSION_LZMA) == COMPRESSION_STATUS_OK else { throw odd("풀 준비") }
        defer { compression_stream_destroy(&s) }
        s.dst_ptr = dst; s.dst_size = big; s.src_size = 0
        var ended = false, last = COMPRESSION_STATUS_OK
        while last != COMPRESSION_STATUS_END {
            try check()
            if s.src_size == 0 && !ended {
                let k = read(f, src, big)
                if k < 0 { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) }
                ended = k == 0; s.src_ptr = UnsafePointer(src); s.src_size = k
            }
            let was = s.src_size
            last = compression_stream_process(&s, ended ? Int32(COMPRESSION_STREAM_FINALIZE.rawValue) : 0)
            if last == COMPRESSION_STATUS_ERROR { throw odd("풀리지 않음") }
            var from = 0, n = big - s.dst_size
            if n == 0 && ended && was == s.src_size && last != COMPRESSION_STATUS_END { throw odd("짐이 짧음") }
            while n > 0 {
                if at >= list.count { throw odd("짐이 김") }
                let k = Int(min(Int64(n), left)), i = list[at], piece = UnsafeRawBufferPointer(start: dst + from, count: k)
                sha.update(bufferPointer: piece)
                if out < 0 { link.append(contentsOf: piece) } else {
                    var w = 0
                    while w < k { let r = write(out, dst + from + w, k - w); if r < 0 { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) }; w += r }
                }
                from += k; n -= k; left -= Int64(k); done += Int64(k)
                tell(i.name.contains("/karly_app/bin/") ? "FFmpeg를 놓고 있어요" : i.name.contains("/numpy") || i.name.contains("/_sounddevice") ? "소리 부품을 놓고 있어요" : "앱을 놓고 있어요", 0.1 + 0.7 * Double(done) / all)
                try next()
            }
            s.dst_ptr = dst; s.dst_size = big
        }
        if at != list.count { throw odd("짐이 짧음") }
    }

    private func inside(_ name: String, _ aim: String) -> Bool {          // 링크가 앱 밖을 가리키지 않는지
        var at = name.split(separator: "/").dropLast().map(String.init)
        for p in aim.split(separator: "/") where p != "." { if p == ".." { if at.isEmpty { return false }; at.removeLast() } else { at.append(String(p)) } }
        return true
    }

    // 새 앱을 한 번 돌려 봄
    private func tryOut(_ new: String, _ tmp: String) throws {
        tell("잘 켜지는지 보고 있어요", 0.82)
        let no = Problem(title: "이 컴퓨터에서 앱이 켜지지 않아요", text: "맥이나 백신이 막았을 수 있어요. 아래 기록을 복사해서 보내 주면 볼게요.\n" + Self.same), res = tmp + "/ready.json"
        let p = Process(); p.executableURL = URL(fileURLWithPath: Where.main(new)); p.arguments = ["--ready-check", res]; p.currentDirectoryURL = URL(fileURLWithPath: tmp)
        p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice; p.standardInput = FileHandle.nullDevice
        do { try p.run() } catch { Log.add("켜지 못함: \(error.localizedDescription)"); throw no }
        let begin = Date()
        while p.isRunning {
            Thread.sleep(forTimeInterval: 0.15)
            let s = Date().timeIntervalSince(begin)
            tell(nil, 0.82 + 0.13 * (1 - exp(-s / 8)))
            if stop || s > 180 { kill(p.processIdentifier, SIGKILL); p.waitUntilExit(); try check(); Log.add("180초 안에 안 끝남"); throw no }
        }
        let said = (try? Data(contentsOf: URL(fileURLWithPath: res))) ?? Data()
        Log.add("켜 보기: \(p.terminationStatus) \(String(decoding: said, as: UTF8.self))")
        let o = (try? JSONSerialization.jsonObject(with: said)) as? [String: Any]
        if p.terminationStatus != 0 || o?["ok"] as? Bool != true || o?["version"] as? String != Info.version { throw no }
    }

    private func swap(_ new: String, _ tmp: String) throws {
        tell("자리에 놓고 있어요", 0.96)
        let folder = (app as NSString).deletingLastPathComponent
        let deny = Problem(title: "맥이 앱을 바꾸지 못하게 막았어요", text: Info.fit("시스템 설정의 개인정보 보호 및 보안 → 앱 관리에서 이 설치 파일을 켠 뒤 다시 해 주세요. 목록에 없으면 관리자 계정에서 열어 주세요.\n이 컴퓨터는 설치하기 전 그대로예요."), settings: true)
        Running.stop([app, Where.update])
        try Files.m.createDirectory(atPath: folder, withIntermediateDirectories: true)
        // 앱이 받아 둔 업데이트는 이제 필요 없음. 앱이 꺼지면서 스스로 바꾸던 중이었으면 이름부터 돌려놓음
        let old = Where.beside(app, ".karly-old")
        if !Files.there(app) && Files.there(old) { try Files.move(old, app) }
        for p in [Where.update, Where.beside(app, ".karly-new"), old] where Files.there(p) { if !Files.delete(p) { throw deny } }
        let near = Files.disk(tmp) == Files.disk(folder), was = near ? tmp + "/old.app" : old
        var ready = new
        if !near { ready = Where.beside(app, ".karly-new"); do { try Files.m.copyItem(atPath: new, toPath: ready) } catch { Files.delete(ready); throw error } }
        let had = Files.there(app)
        if had { do { try Files.move(app, was) } catch { if !near { Files.delete(ready) }; throw deny } }
        do { try Files.move(ready, app) } catch {
            if had { try? Files.move(was, app) }
            if !near { Files.delete(ready) }
            throw deny
        }
        if had { Files.delete(was) }
    }

    private func mark() {
        tell("응용 프로그램에 넣고 있어요", 0.99)
        try? Files.m.createDirectory(atPath: Where.data, withIntermediateDirectories: true)      // 앱이 처음에 묻는 것을 여기서 이미 물었음(agree.py는 이 폴더가 있으면 안 물음)
        utimes(app, nil)                                                  // 독과 파인더가 새 그림을 읽게
        LSRegisterURL(URL(fileURLWithPath: app) as CFURL, true)
        tell(nil, 1)
    }

    static func open_(_ done: @escaping (Error?) -> Void) {
        NSWorkspace.shared.openApplication(at: URL(fileURLWithPath: Where.app), configuration: NSWorkspace.OpenConfiguration()) { _, e in DispatchQueue.main.async { done(e) } }
    }
}
