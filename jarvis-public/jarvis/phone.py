"""Phone page: only the orb. Listens on this PC only; Tailscale shares it privately."""
import http.server
import pathlib
import threading
import urllib.error
import urllib.request

PAGE = pathlib.Path(__file__).with_name("phone.html")
ROUTES = {"/chat": "http://127.0.0.1:4700/chat", "/speak": "http://127.0.0.1:4701/speak"}
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open

class Handler(http.server.BaseHTTPRequestHandler):
    def _host_ok(self):
        host = (self.headers.get("Host") or "").lower().split(":")[0]
        return host in ("localhost", "127.0.0.1") or host.endswith(".ts.net")

    def _reply(self, code, data=b"", kind="text/plain", cookie=None):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._host_ok() or self.path.split("?")[0] != "/":
            return self._reply(404)
        self._reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        url = ROUTES.get(self.path)
        if not url or not self._host_ok() or self.headers.get("X-Jarvis") != "phone":
            return self._reply(403)
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= 16000:
            return self._reply(400)
        head = {"Content-Type": "application/json"}
        if self.path == "/speak":
            head["Origin"] = "http://localhost:4700"
        elif self.headers.get("Cookie"):
            head["Cookie"] = self.headers.get("Cookie")
        try:
            req = urllib.request.Request(url, self.rfile.read(length), head)
            with _open(req, timeout=100) as r:
                self._reply(200, r.read(), r.headers.get("Content-Type"), r.headers.get("Set-Cookie"))
        except (urllib.error.URLError, OSError):
            self._reply(502)

    def log_message(self, *args):
        pass

def start():
    try:
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 4702), Handler)
    except OSError:
        print("Phone page could not start on port 4702.")
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print("Phone page ready on port 4702.")
