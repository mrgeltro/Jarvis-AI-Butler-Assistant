import io, json, time, wave, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import numpy as np
from kokoro_onnx import Kokoro

HERE = Path(__file__).parent
model = Kokoro(str(HERE / "kokoro-v1.0.int8.onnx"), str(HERE / "voices-v1.0.bin"))
lock = threading.Lock()
ALLOWED = ("http://localhost:4700", "http://127.0.0.1:4700")

def speak(text, voice="bm_george", speed=0.95, depth=0.93):
    start = time.time()
    with lock:
        samples, rate = model.create(text, voice=voice, speed=max(0.5, min(2.0, speed / depth)), lang="en-gb")
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(rate * depth))
        w.writeframes((np.clip(samples, -1, 1) * 32767).astype(np.int16).tobytes())
    print("%.1fs for %d characters" % (time.time() - start, len(text)), flush=True)
    return out.getvalue()

class Handler(BaseHTTPRequestHandler):
    def reply(self, code, data=b"", kind="application/json"):
        origin = self.headers.get("Origin")
        self.send_response(code)
        if origin in ALLOWED:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_OPTIONS(self):
        self.reply(204)
    def do_GET(self):
        self.reply(200, b'{"ok": true}')
    def do_POST(self):
        if self.headers.get("Origin") not in ALLOWED or self.path != "/speak":
            return self.reply(403)
        try:
            b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            data = speak(str(b["text"])[:600], b.get("voice", "bm_george"), float(b.get("speed", 0.95)), float(b.get("depth", 0.93)))
        except Exception as err:
            print("Voice error:", err, flush=True)
            return self.reply(500)
        self.reply(200, data, "audio/wav")
    def log_message(self, *args):
        pass

speak("Certainly sir, I will look into that for you right away.")
print("Voice server ready on port 4701.", flush=True)
ThreadingHTTPServer(("127.0.0.1", 4701), Handler).serve_forever()
