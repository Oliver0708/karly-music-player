// ax dump <bundle id>          창의 글과 스위치
// ax switch <bundle id> <이름>  이름이 든 줄의 스위치를 누름
import AppKit
import ServiceManagement
func get(_ e: AXUIElement, _ k: String) -> AnyObject? { var v: CFTypeRef?; return AXUIElementCopyAttributeValue(e, k as CFString, &v) == .success ? v : nil }
struct Row { let e: AXUIElement; let role: String; let text: String; let y: Double; let val: String }
var rows: [Row] = []
func walk(_ e: AXUIElement, _ d: Int) {
    let role = get(e, kAXRoleAttribute) as? String ?? ""
    let parts = [kAXTitleAttribute, kAXDescriptionAttribute, kAXHelpAttribute].compactMap { get(e, $0) as? String }.filter { !$0.isEmpty }
    let v = get(e, kAXValueAttribute); var p = CGPoint.zero
    if let a = get(e, kAXPositionAttribute) { AXValueGetValue(a as! AXValue, .cgPoint, &p) }
    rows.append(Row(e: e, role: role, text: parts.joined(separator: " / "), y: p.y, val: v.map { "\($0)" } ?? ""))
    if d < 40 { for c in get(e, kAXChildrenAttribute) as? [AXUIElement] ?? [] { walk(c, d + 1) } }
}
let a = CommandLine.arguments
if a[1] == "legacy" { print("  statusForLegacyPlist:", SMAppService.statusForLegacyPlist(at: URL(fileURLWithPath: a[2])).rawValue); exit(0) }
if a[1] == "wins" {      // 화면에 떠 있는 창들
    for w in CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? [] { print("  \(w[kCGWindowOwnerName as String] ?? "") \(w[kCGWindowOwnerPID as String] ?? "") layer \(w[kCGWindowLayer as String] ?? "") \(w[kCGWindowBounds as String] ?? "")".replacingOccurrences(of: "\n", with: "")) }; exit(0)
}
let x = AXUIElementCreateApplication(pid_t(a[2])!)
for w in get(x, kAXWindowsAttribute) as? [AXUIElement] ?? [] { walk(w, 0) }
if a[1] == "dump" {
    for r in rows where !(r.text + r.val).isEmpty && r.role != "AXImage" && r.role != "AXScrollBar" && r.role != "AXValueIndicator" { print("  \(r.role) | \(r.text) | \(r.val) | y\(Int(r.y))") }
} else {
    let mine = rows.filter { ($0.text + $0.val).contains(a[3]) }
    let sw = rows.filter { ($0.role == "AXCheckBox" || $0.role == "AXSwitch") && !["Show in Finder", "Finder"].contains($0.text) }
    guard let hit = sw.first(where: { $0.text.contains(a[3]) }) ?? mine.first.flatMap({ m in sw.min { abs($0.y - m.y) < abs($1.y - m.y) } }) else { print("no switch"); exit(1) }
    print("  switch \(hit.text) was \(hit.val), press: \(AXUIElementPerformAction(hit.e, kAXPressAction as CFString) == .success)")
}
