import glob, json, os, sys, time, mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _creojs_assets ():
    """Creo.JS 自带的静态资源（creojs.js 等）——必须从本机 Creo 安装目录读，仓库不分发。"""
    hits = sorted (glob.glob (os.path.join (
        os.environ.get ("PROGRAMFILES", r"C:\Program Files"),
        "PTC", "Creo *", "Common Files", "apps", "creojs", "creojsweb")), reverse=True)
    return hits[0] if hits else ""


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
ROOT = os.environ.get ("CREO10_ROOT", REPO)
WEB = os.environ.get ("CREO10_WEB", os.path.join (HERE, "web"))
ASSETS = os.environ.get ("CREO10_CREOJS_ASSETS") or _creojs_assets ()
LOG = os.environ.get ("CREO10_BRIDGE_LOG", os.path.join (ROOT, "logs", "bridge_report.jsonl"))
CMD = os.environ.get ("CREO10_BRIDGE_CMD", os.path.join (HERE, "cmd.txt"))
PORT = int (sys.argv[1]) if len (sys.argv) > 1 else 8765

mimetypes.add_type ("text/creojs", ".creojs")
mimetypes.add_type ("application/javascript", ".js")

def logline (obj):
    os.makedirs (os.path.dirname (LOG), exist_ok=True)
    with open (LOG, "a", encoding="utf-8") as f:
        f.write (json.dumps (obj, ensure_ascii=False) + "\n")
    print (json.dumps (obj, ensure_ascii=False), flush=True)

class H (BaseHTTPRequestHandler):
    def log_message (self, *a):
        pass

    def _send (self, code, data, ctype):
        self.send_response (code)
        self.send_header ("Content-Type", ctype)
        self.send_header ("Content-Length", str (len (data)))
        self.send_header ("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header ("Access-Control-Allow-Origin", "*")
        self.end_headers ()
        self.wfile.write (data)

    def do_GET (self):
        path = self.path.split ("?")[0]
        if path == "/cmd":
            logline ({"t": time.strftime ("%H:%M:%S"), "path": "/cmd-poll", "ua": (self.headers.get ("User-Agent") or "")[:60]})
            cmd = ""
            if os.path.isfile (CMD):
                cmd = open (CMD, encoding="utf-8").read ().strip ()
                open (CMD, "w", encoding="utf-8").write ("")
            self._send (200, json.dumps ({"cmd": cmd}).encode (), "application/json")
            return
        logline ({"t": time.strftime ("%H:%M:%S"), "path": path, "ua": (self.headers.get ("User-Agent") or "")[:40]})
        if path == "/":
            path = "/index.html"
        for base in (WEB, ASSETS):
            fp = os.path.join (base, path.lstrip ("/").replace ("/", os.sep))
            if os.path.isfile (fp):
                data = open (fp, "rb").read ()
                ctype = mimetypes.guess_type (fp)[0] or "application/octet-stream"
                self._send (200, data, ctype)
                return
        self._send (404, b"not found", "text/plain")

    def do_POST (self):
        n = int (self.headers.get ("Content-Length") or 0)
        body = self.rfile.read (n).decode ("utf-8", "replace") if n else ""
        path = self.path.split ("?")[0]
        try:
            obj = json.loads (body) if body else {}
        except Exception:
            obj = {"raw": body[:2000]}
        logline ({"t": time.strftime ("%H:%M:%S"), "path": path, "body": obj})
        self._send (200, b'{"ok":true}', "application/json")

    def do_OPTIONS (self):
        self.send_response (200)
        self.send_header ("Access-Control-Allow-Origin", "*")
        self.send_header ("Access-Control-Allow-Headers", "*")
        self.end_headers ()

srv = ThreadingHTTPServer (("127.0.0.1", PORT), H)
print (f"serving on http://127.0.0.1:{PORT}/", flush=True)
srv.serve_forever ()