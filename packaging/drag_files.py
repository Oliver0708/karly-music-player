"""파일을 진짜 마우스로 끌어다 놓기. 배포 전 검사로만 씀(check_drop.py).
  python packaging/drag_files.py 놓을x 놓을y 파일 [파일 …]
작은 창을 하나 띄우고, 거기서 마우스를 눌러 파일을 끈 채 그 자리로 가서 놓음. 진짜 마우스를 움직이므로 쓰는 컴퓨터에서는 돌리지 말 것."""
import os, sys, threading, time

X, Y, FILES = int(sys.argv[1]), int(sys.argv[2]), [os.path.abspath(p) for p in sys.argv[3:]]
AT = (40, 40)                    # 작은 창의 자리


def steps(move, down, up):
    """창이 뜬 뒤 다른 스레드에서: 누르고, 조금 움직여 끌기를 시작하고, 놓을 곳까지 가서 놓음."""
    x, y = AT[0] + 60, AT[1] + 70
    time.sleep(1.2); move(x, y); time.sleep(0.2); down(x, y); time.sleep(0.3)
    for i in range(1, 6): move(x + i * 3, y + i * 2, True); time.sleep(0.06)
    for i in range(1, 26): move(x + (X - x) * i / 25, y + (Y - y) * i / 25, True); time.sleep(0.04)
    for i in range(12): move(X + i % 2, Y, True); time.sleep(0.08)
    if os.getenv("DRAG_SHOT"): os.system(os.environ["DRAG_SHOT"])
    up(X, Y); time.sleep(1.2); os._exit(0)


if sys.platform == "win32":
    import ctypes, clr
    clr.AddReference("System.Windows.Forms"); clr.AddReference("System.Drawing")
    import System.Windows.Forms as F
    from System import Array, String
    from System.Drawing import Point, Size
    from System.Threading import ApartmentState, Thread, ThreadStart
    u = ctypes.windll.user32
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
    def move(x, y, held=False): u.SetCursorPos(int(x), int(y)); u.mouse_event(1, 0, 0, 0, 0)
    def run():
        f = F.Form(); f.Text = "drag"; f.TopMost = True; f.StartPosition = F.FormStartPosition.Manual; f.Location = Point(*AT); f.Size = Size(180, 140)
        def go(s, e):
            r = f.DoDragDrop(F.DataObject(F.DataFormats.FileDrop, Array[String](FILES)), F.DragDropEffects.Copy); print("놓음:", r, flush=True)
        f.MouseDown += go
        threading.Thread(target=steps, args=(move, lambda x, y: u.mouse_event(2, 0, 0, 0, 0), lambda x, y: u.mouse_event(4, 0, 0, 0, 0)), daemon=True).start()
        F.Application.Run(f)
    t = Thread(ThreadStart(run)); t.SetApartmentState(ApartmentState.STA); t.Start(); t.Join()
else:
    import AppKit as A, Quartz as Q, objc
    class Pad(A.NSView):
        def acceptsFirstMouse_(self, e): return True
        def mouseDown_(self, e):
            out = []
            for p in FILES:
                it = A.NSDraggingItem.alloc().initWithPasteboardWriter_(A.NSURL.fileURLWithPath_(p)); it.setDraggingFrame_contents_(A.NSMakeRect(40, 40, 32, 32), A.NSWorkspace.sharedWorkspace().iconForFile_(p)); out.append(it)
            self.beginDraggingSessionWithItems_event_source_(out, e, self)
        def draggingSession_sourceOperationMaskForDraggingContext_(self, s, c): return A.NSDragOperationCopy
        def draggingSession_endedAtPoint_operation_(self, s, p, op): print("놓음:", op, flush=True)
    app = A.NSApplication.sharedApplication(); app.setActivationPolicy_(0); high = A.NSScreen.screens()[0].frame().size.height
    w = A.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(A.NSMakeRect(AT[0], high - AT[1] - 140, 180, 140), 1, 2, False)
    v = Pad.alloc().initWithFrame_(A.NSMakeRect(0, 0, 180, 140)); w.setContentView_(v); w.setLevel_(3); w.makeKeyAndOrderFront_(None); app.activateIgnoringOtherApps_(True)
    def post(kind, x, y): Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateMouseEvent(None, kind, (x, y), 0))
    threading.Thread(target=steps, args=(lambda x, y, held=False: post(6 if held else 5, x, y), lambda x, y: post(1, x, y), lambda x, y: post(2, x, y)), daemon=True).start()
    app.run()
