// 검사용: 다른 앱의 창을 손 쉬운 사용(AX)으로 읽고 누름. check_small_mac.py가 켜 두고 한 줄씩 부탁함. 친구들에게 안 나감
import AppKit
setbuf(stdout, nil)
func get(_ e: AXUIElement, _ k: String) -> AnyObject? { var v: CFTypeRef?; return AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success ? v : nil }
func all(_ e: AXUIElement, _ f: (AXUIElement, String, String) -> Void) {
    let role = get(e, kAXRoleAttribute) as? String ?? "", sub = get(e, kAXSubroleAttribute) as? String ?? ""
    var t = get(e, kAXTitleAttribute) as? String ?? ""
    if role == "AXStaticText" || role == "AXTextArea" { t = get(e, kAXValueAttribute) as? String ?? "" }
    if sub == "AXCloseButton" { t = "닫기 단추" }
    f(e, role, t)
    for c in get(e, kAXChildrenAttribute) as? [AXUIElement] ?? [] { all(c, f) }
}
func out(_ x: Any) { print(String(decoding: try! JSONSerialization.data(withJSONObject: x), as: UTF8.self)) }
while let l = readLine() {
    let c = l.split(separator: "\t").map(String.init)
    if c[0] == "ok" { out(["ok": AXIsProcessTrusted(), "still": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion]); continue }
    guard c.count > 1, let pid = pid_t(c[1]) else { out([String: String]()); continue }
    let app = AXUIElementCreateApplication(pid), wins = get(app, kAXWindowsAttribute) as? [AXUIElement] ?? []
    var texts: [String] = [], buttons: [String] = [], hit: AXUIElement?
    for w in wins { all(w) { e, r, t in
        if r == "AXStaticText" || r == "AXTextArea" { texts.append(t) }
        if r == "AXButton" { buttons.append(t); if c.count > 2 && t == c[2] && (get(e, kAXEnabledAttribute) as? Bool ?? true) { hit = e } }
    } }
    if c[0] == "look" {
        let id = (CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []).first { $0[kCGWindowOwnerPID as String] as? Int == Int(pid) && ($0[kCGWindowLayer as String] as? Int) == 0 }
        out(["texts": texts, "buttons": buttons, "id": id?[kCGWindowNumber as String] ?? 0, "box": id?[kCGWindowBounds as String] ?? [:]])
    } else { out(["done": hit.map { AXUIElementPerformAction($0, kAXPressAction as CFString) == .success } ?? false]) }
}
