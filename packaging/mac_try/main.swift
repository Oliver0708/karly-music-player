// 맥에서도 작은 파일 하나로 되는지 보는 시험. 화면 없음. 받기(이어받기), 지문, 풀기, 서명 보기, 놓기, 열기
import AppKit
import CryptoKit
let args = CommandLine.arguments
let home = "https://github.com/Oliver0708/karly-music-player/releases/download/v0.2.2/"
func say(_ s: String) { print(s); fflush(stdout) }
var info = utsname(); uname(&info)
var arm: Int32 = 0; var n = MemoryLayout<Int32>.size
sysctlbyname("hw.optional.arm64", &arm, &n, nil, 0)
let name = "Karly-Music-Player-mac-\(arm == 1 ? "apple" : "intel").zip"
let want = ProcessInfo.processInfo.environment["WANT_\(arm == 1 ? "APPLE" : "INTEL")"] ?? ""
let tmp = FileManager.default.temporaryDirectory.appendingPathComponent("KarlySetup-try"); try? FileManager.default.createDirectory(at: tmp, withIntermediateDirectories: true)
let file = tmp.appendingPathComponent(name)
FileManager.default.createFile(atPath: file.path, contents: nil)
class Down: NSObject, URLSessionDataDelegate {
    let out: FileHandle; let done = DispatchSemaphore(value: 0); var got = 0, cutAt: Int
    init(_ f: URL, cut: Int) { out = try! FileHandle(forWritingTo: f); got = Int(out.seekToEndOfFile()); cutAt = cut }
    func urlSession(_ s: URLSession, dataTask t: URLSessionDataTask, didReceive d: Data) { out.write(d); got += d.count; if cutAt > 0 && got > cutAt { t.cancel() } }
    func urlSession(_ s: URLSession, task: URLSessionTask, didCompleteWithError e: Error?) { say("  \(got) \((task.response as? HTTPURLResponse)?.statusCode ?? 0) \(e.map { "\($0.localizedDescription)" } ?? "끝")"); done.signal() }
    func urlSession(_ s: URLSession, task: URLSessionTask, willPerformHTTPRedirection r: HTTPURLResponse, newRequest q: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        var q = q; if got > 0 { q.setValue("bytes=\(got)-", forHTTPHeaderField: "Range") }
        let h = q.url?.host ?? ""; completionHandler(q.url?.scheme == "https" && (h == "github.com" || h.hasSuffix(".githubusercontent.com")) ? q : nil) }
}
for cut in [20_000_000, 0] {
    let d = Down(file, cut: cut); var q = URLRequest(url: URL(string: home + name)!); if d.got > 0 { q.setValue("bytes=\(d.got)-", forHTTPHeaderField: "Range") }
    let s = URLSession(configuration: .ephemeral, delegate: d, delegateQueue: nil); s.dataTask(with: q).resume(); d.done.wait(); try? d.out.close()
}
let sha = SHA256.hash(data: try! Data(contentsOf: file, options: .mappedIfSafe)).map { String(format: "%02x", $0) }.joined()
say("지문 \(sha == want ? "맞음" : "다름 \(sha)")")
func run(_ p: String, _ a: String...) -> (Int32, String) { let t = Process(); t.executableURL = URL(fileURLWithPath: p); t.arguments = a; let o = Pipe(); t.standardOutput = o; t.standardError = o; try! t.run(); let d = o.fileHandleForReading.readDataToEndOfFile(); t.waitUntilExit(); return (t.terminationStatus, String(decoding: d, as: UTF8.self)) }
say("풀기 \(run("/usr/bin/ditto", "-x", "-k", file.path, tmp.path).0)")
let app = tmp.appendingPathComponent(file.deletingPathExtension().lastPathComponent + "/Karly Music Player.app").path
say("서명 \(run("/usr/bin/codesign", "--verify", "--deep", app)), 표시 \(run("/usr/bin/xattr", "-lr", app).1.contains("quarantine"))")
let to = "/Applications/Karly Music Player.app"
do { try FileManager.default.moveItem(atPath: app, toPath: to); say("응용 프로그램 폴더에 놓음") } catch { say("못 놓음 \(error)") }
try? FileManager.default.removeItem(at: tmp)
say("열기 \(run("/usr/bin/open", to))")
