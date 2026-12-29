import webview, threading, time, subprocess, os, http.server
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1",8123),http.server.SimpleHTTPRequestHandler).serve_forever,daemon=True).start()
w=webview.create_window("x","http://127.0.0.1:8123/font.html",width=1240,height=700,x=0,y=30)
def go(): time.sleep(6); subprocess.run(["screencapture","-x","s.png"]); subprocess.run(["sips","-Z","1600","-s","format","jpeg","s.png","--out","font.jpg"]); os._exit(0)
webview.start(go)
