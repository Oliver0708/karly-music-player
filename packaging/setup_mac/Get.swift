// 나머지를 받는 일. 우리 GitHub의 릴리스에서만, https로만 받음. 윈도우의 packaging/setup/Get.cs와 같은 차례
//   releases/latest의 부품표(….json)에서 가장 새 버전과 짐(….pack)의 크기, sha256을 읽고 → 그 버전의 짐을 받음 → sha256이 맞을 때만 씀
// 받다 만 것은 ~/Library/Caches/Karly/setup에만 있고, 창을 닫거나 취소하면 지움. 컴퓨터가 꺼졌을 때만 남아서 다음에 이어 받음(앱이 켜질 때도 치움)
import CryptoKit
import Foundation

struct Broken: Error { let why: String }    // 잠깐 안 되는 것: 다시 해 보면 됨. 글은 화면에 보일 까닭
struct Missing: Error {}                    // 그 파일이 없음

enum Web {
    static func allowed(_ u: URL?) -> Bool {
        guard let u = u, u.scheme == "https", u.port == nil || u.port == 443, u.user == nil, let h = u.host else { return false }
        return h == "github.com" || h.hasSuffix(".githubusercontent.com")
    }

    // 넘겨주는 곳을 하나하나 보며 받음. 우리가 아는 곳이 아니면(와이파이 로그인 화면 등) 끊긴 것으로 침
    private final class One: NSObject, URLSessionDataDelegate {
        let done = DispatchSemaphore(value: 0), from: Int64
        let head: (HTTPURLResponse) throws -> Void, body: (Data) throws -> Void
        var wrong: Error?, end: Error?, outside = false
        init(_ from: Int64, _ head: @escaping (HTTPURLResponse) throws -> Void, _ body: @escaping (Data) throws -> Void) { self.from = from; self.head = head; self.body = body }

        func urlSession(_ s: URLSession, task: URLSessionTask, willPerformHTTPRedirection r: HTTPURLResponse, newRequest q: URLRequest, completionHandler go: @escaping (URLRequest?) -> Void) {
            guard Web.allowed(q.url) else { outside = true; Log.add("GitHub 밖으로 넘김: \(q.url?.host ?? "?")"); return go(nil) }
            go(Web.ask(q.url!, from))
        }
        func urlSession(_ s: URLSession, dataTask t: URLSessionDataTask, didReceive r: URLResponse, completionHandler go: @escaping (URLSession.ResponseDisposition) -> Void) {
            if outside { return go(.cancel) }
            do { try head(r as! HTTPURLResponse); go(.allow) } catch { wrong = error; go(.cancel) }
        }
        func urlSession(_ s: URLSession, dataTask t: URLSessionDataTask, didReceive d: Data) {
            if wrong != nil { return }
            do { try body(d) } catch { wrong = error; t.cancel() }
        }
        func urlSession(_ s: URLSession, task: URLSessionTask, didCompleteWithError e: Error?) { end = e; done.signal() }
    }

    fileprivate static func ask(_ u: URL, _ from: Int64) -> URLRequest {
        var q = URLRequest(url: u)
        q.setValue("application/octet-stream", forHTTPHeaderField: "Accept"); q.setValue("identity", forHTTPHeaderField: "Accept-Encoding"); q.setValue("KarlyPlayer", forHTTPHeaderField: "User-Agent")
        if from > 0 { q.setValue("bytes=\(from)-", forHTTPHeaderField: "Range") }
        return q
    }

    static func get(_ url: String, from: Int64, _ stop: () -> Bool, head: @escaping (HTTPURLResponse) throws -> Void, body: @escaping (Data) throws -> Void) throws {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = 15; c.timeoutIntervalForResource = 24 * 3600; c.urlCache = nil; c.httpCookieStorage = nil; c.httpShouldSetCookies = false; c.requestCachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        let q = OperationQueue(); q.maxConcurrentOperationCount = 1
        let one = One(from, { r in
            switch r.statusCode {
            case 200, 206: try head(r)
            case 404, 410: Log.add("받기: \(r.statusCode)"); throw Missing()
            default: Log.add("받기: \(r.statusCode)"); throw Broken(why: "GitHub이 잠깐 답하지 않아요")
            }
        }, body)
        let s = URLSession(configuration: c, delegate: one, delegateQueue: q), t = s.dataTask(with: ask(URL(string: url)!, from))
        t.resume()
        while one.done.wait(timeout: .now() + 0.2) == .timedOut { if stop() { t.cancel() } }
        s.invalidateAndCancel(); q.waitUntilAllOperationsAreFinished()
        if stop() { throw Cancelled() }
        if one.outside { throw Broken(why: "GitHub에 이어지지 않아요") }
        if let w = one.wrong { throw w }
        if let e = one.end as? URLError {
            Log.add("받기: \(e.code.rawValue) \(e.localizedDescription)")
            switch e.code {
            case .secureConnectionFailed, .serverCertificateUntrusted, .serverCertificateHasBadDate, .serverCertificateHasUnknownRoot, .serverCertificateNotYetValid, .clientCertificateRejected, .appTransportSecurityRequiresSecureConnection:
                throw Broken(why: "GitHub에 안전하게 이어지지 않아요")
            default: throw Broken(why: "인터넷이 끊겼어요")
            }
        }
        if one.end != nil { throw Broken(why: "인터넷이 끊겼어요") }
    }

    // 다시 해 볼 때까지 쉼
    static func rest(_ tries: Int, _ stop: () -> Bool) throws {
        for _ in 0..<min(tries, 5) * 5 { if stop() { throw Cancelled() }; Thread.sleep(forTimeInterval: 0.2) }
    }

    static func small(_ url: String, most: Int, _ stop: () -> Bool) throws -> Data {
        var d = Data(), want: Int64 = -1
        try get(url, from: 0, stop, head: { want = $0.expectedContentLength }, body: { d.append($0); if d.count > most { throw Broken(why: "GitHub이 이상한 답을 줬어요") } })
        if want >= 0 && Int64(d.count) != want { throw Broken(why: "인터넷이 끊겼어요") }
        return d
    }

    // 연 파일 f에 받음. 이미 있으면 거기서부터. tell(받은 글자, 끊긴 까닭이나 nil)
    static func file(_ url: String, _ f: Int32, _ size: Int64, _ sha: String, _ stop: () -> Bool, _ tell: @escaping (Int64, String?) -> Void) throws {
        var round = 0
        while true {
            var have = Int64(lseek(f, 0, SEEK_END))
            if have > size { have = 0 }
            if have > 0 { Log.add("받아 둔 \(have)부터 이어 받음") }
            if have < size { have = max(0, have - 1 << 20) }              // 컴퓨터가 갑자기 꺼지면 끝의 조금은 안 적혔을 수 있음
            try cutTo(f, have); tell(have, nil)
            var tries = 0
            while have < size {
                do {
                    try get(url, from: have, stop, head: { r in
                        if r.statusCode == 206 {
                            if r.value(forHTTPHeaderField: "Content-Range") != "bytes \(have)-\(size - 1)/\(size)" { throw Broken(why: "GitHub이 이상한 답을 줬어요") }
                        } else if have > 0 { have = 0; try cutTo(f, 0) }      // 이어서 주지 않는 곳: 처음부터
                    }, body: { d in
                        let n = Int(min(Int64(d.count), size - have))
                        try d.withUnsafeBytes { b in
                            var w = 0
                            while w < n { let r = write(f, b.baseAddress! + w, n - w); if r < 0 { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) }; w += r }
                        }
                        have += Int64(n); tries = 0; tell(have, nil)
                    })
                    if have < size { throw Broken(why: "인터넷이 끊겼어요") }
                } catch let e as Broken {
                    Log.add("끊김 \(have): \(e.why)"); tell(have, e.why); tries += 1; try rest(tries, stop)
                }
            }
            if try same(f, sha, stop) { return }
            Log.add("받은 파일의 지문이 다름")
            round += 1
            if round > 1 { throw Problem(title: "받은 파일이 원래 파일과 달라요", text: "안전하지 않을 수 있어서 버렸어요. 조금 뒤에 다시 해 주세요.\n" + Install.same) }
            try cutTo(f, 0)
        }
    }

    private static func cutTo(_ f: Int32, _ n: Int64) throws { if ftruncate(f, n) != 0 || lseek(f, n, SEEK_SET) != n { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) } }

    private static func same(_ f: Int32, _ sha: String, _ stop: () -> Bool) throws -> Bool {
        lseek(f, 0, SEEK_SET)
        var h = SHA256(), b = [UInt8](repeating: 0, count: 1 << 20)
        while true {
            if stop() { throw Cancelled() }
            let k = read(f, &b, b.count)
            if k < 0 { throw NSError(domain: NSPOSIXErrorDomain, code: Int(errno)) }
            if k == 0 { break }
            b.withUnsafeBytes { h.update(bufferPointer: UnsafeRawBufferPointer(rebasing: $0[0..<k])) }
        }
        return h.finalize().map { String(format: "%02x", $0) }.joined() == sha
    }
}

// 가장 새 버전. 읽고 나면 동의 화면의 크기와 부품 이야기도 그 버전의 것으로 바뀜(Info)
enum Release {
    static let chip: String = { var v: Int32 = 0, n = MemoryLayout<Int32>.size; sysctlbyname("hw.optional.arm64", &v, &n, nil, 0); return v == 1 ? "apple" : "intel" }()
    static let home = "https://github.com/" + Info.get("repo"), page = home + "/releases/latest"
    private static let lock = NSLock()
    private static var now: (url: String, sha: String, size: Int64)?
    static var ready: Bool { lock.lock(); defer { lock.unlock() }; return now != nil }
    static var url: String { lock.lock(); defer { lock.unlock() }; return now?.url ?? "" }
    static var sha: String { lock.lock(); defer { lock.unlock() }; return now?.sha ?? "" }
    static var size: Int64 { lock.lock(); defer { lock.unlock() }; return now?.size ?? 0 }

    static func load(_ stop: () -> Bool = { false }) throws {
        let d = try Web.small("\(page)/download/Karly-Music-Player-mac-\(chip).json", most: 1 << 22, stop)
        func num(_ x: Any?) -> Int64 { (x as? NSNumber)?.int64Value ?? -1 }
        guard let t = (try? JSONSerialization.jsonObject(with: d)) as? [String: Any], let u = t["setup"] as? [String: Any], let p = u["pack"] as? [String: Any], let n = u["sizes"] as? [String: Any],
              let v = t["version"] as? String, let sha = p["sha256"] as? String, let parts = u["parts"] as? String, let licenses = u["licenses"] as? String,
              v.range(of: "\\A[0-9]{1,4}\\.[0-9]{1,4}\\.[0-9]{1,4}\\z", options: .regularExpression) != nil, sha.range(of: "\\A[0-9a-f]{64}\\z", options: .regularExpression) != nil,
              num(p["size"]) > 0, num(p["size"]) < 600 << 20, ["app", "ffmpeg", "rest", "all"].allSatisfy({ num(n[$0]) >= 0 })
        else { Log.add("부품표가 이상함(\(d.count)글자)"); throw Broken(why: "GitHub이 이상한 답을 줬어요") }
        for k in ["app", "ffmpeg", "rest", "all"] { Info.set(k, "\(num(n[k]))") }
        Info.setText("parts.txt", parts); Info.setText("THIRD_PARTY.md", licenses); Info.set("version", v)
        lock.lock(); now = ("\(home)/releases/download/v\(v)/Karly-Music-Player-mac-\(chip).pack", sha, num(p["size"])); lock.unlock()
        Log.add("가장 새 버전 \(v), 받을 것 \(num(p["size"]))")
    }

    // 뒤에서 미리 읽어 둠. 될 때까지 다시. done은 읽었거나, 릴리스에 없을 때
    static func begin(_ stop: @escaping () -> Bool, _ done: @escaping (Bool) -> Void) {
        Thread.detachNewThread {
            var tries = 1
            while !ready {
                do { try load(stop) }
                catch is Broken { if tries == 1 { done(false) }; if (try? Web.rest(tries, stop)) == nil { return } }
                catch { done(false); return }
                tries += 1
            }
            done(true)
        }
    }
}
