"""The web server: serves viewer/, answers /chat and /remember, keeps short chat memory per browser."""
import collections
import http.cookies
import http.server
import json
import os
import sys
import threading
import traceback
import urllib.parse
import uuid

from . import gemini, intent, notes, settings, skills, research, brain
from .context import Context

MAX_BODY_BYTES = 64 * 1024
MAX_SESSIONS = 50

_sessions = collections.OrderedDict()
_sessions_lock = threading.Lock()


def _session_for(cookie_header):
    sid = None
    if cookie_header:
        jar = http.cookies.SimpleCookie()
        try:
            jar.load(cookie_header)
            if "jarvis_sid" in jar:
                sid = jar["jarvis_sid"].value
        except http.cookies.CookieError:
            pass
    with _sessions_lock:
        if sid not in _sessions:
            sid = uuid.uuid4().hex
            _sessions[sid] = []
            while len(_sessions) > MAX_SESSIONS:
                _sessions.popitem(last=False)
        _sessions.move_to_end(sid)
        return sid, list(_sessions[sid])


def _save_turn(sid, user_text, answer, cfg):
    limit = max(1, int(cfg.get("max_history_turns", 8))) * 2
    with _sessions_lock:
        hist = _sessions.setdefault(sid, [])
        hist.append({"role": "user", "content": user_text})
        hist.append({"role": "assistant", "content": answer})
        if len(hist) > limit:
            del hist[:-limit]


def status_payload():
    cfg = settings.load_config()
    nodes, links = notes.load_graph()
    info = {
        "ok": True,
        "skills": skills.names(),
        "skill_errors": skills.load_errors,
        "model": cfg["model"],
        "fallback_models": cfg["fallback_models"],
        "api_key_set": bool(cfg["api_key"]),
        "carto_api_key": cfg.get("carto_api_key", ""),
        "notes": len(nodes),
        "links": len(links),
    }
    info.update(gemini.status())
    return info


class Handler(http.server.SimpleHTTPRequestHandler):
    server_version = "Jarvis/2"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(settings.VIEWER_DIR), **kwargs)

    # ---- static files: only ever from viewer/ ----
    def translate_path(self, path):
        clean = urllib.parse.unquote(path.split("?", 1)[0].split("#", 1)[0])
        root = settings.VIEWER_DIR.resolve()
        candidate = (root / (clean.lstrip("/") or "index.html")).resolve()
        if candidate != root and root not in candidate.parents:
            return str(root / "__forbidden__")
        return str(candidate)

    def list_directory(self, path):
        self.send_error(404)
        return None

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    # ---- guards: only this Mac's own browser tab may talk to Jarvis ----
    def _allowed_hosts(self):
        port = self.server.server_address[1]
        return ("localhost:%d" % port, "127.0.0.1:%d" % port)

    def _host_ok(self):
        return (self.headers.get("Host") or "").lower() in self._allowed_hosts()

    def _origin_ok(self):
        origin = (self.headers.get("Origin") or "").lower()
        return (not origin) or origin in ["http://" + h for h in self._allowed_hosts()]

    def _send_json(self, code, payload, sid=None):
        raw = json.dumps(payload).encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            if sid:
                self.send_header("Set-Cookie", "jarvis_sid=%s; HttpOnly; SameSite=Strict; Path=/" % sid)
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass   # the browser tab went away; nothing to do

    def _refuse(self, code, text):
        self._send_json(code, {"answer": text, "nodes": [], "is_note_query": False})

    def do_HEAD(self):
        if not self._host_ok():
            return self.send_error(403)
        super().do_HEAD()

    def _handle_research_jobs(self):
        # Clean up cancelled/errored/stuck jobs before listing
        from .skills.deep_research import _handle_cancelled_jobs
        _handle_cancelled_jobs()
        jobs = research.list_jobs()
        self._send_json(200, {"jobs": jobs})

    def _handle_research_job(self, path):
        job_id = path.split("/")[-1]
        job = research.get_job(job_id)
        if not job:
            return self._send_json(404, {"answer": "Research job not found, sir."})
        self._send_json(200, job)

    def _handle_research_notes(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length == 0:
            return self._refuse(400, "No data provided.")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._refuse(400, "Invalid JSON.")
        job_id = body.get("job_id")
        notes = body.get("notes", "")
        if not job_id:
            return self._refuse(400, "Job ID required.")
        research.update_job(job_id, {"notes": notes})
        self._send_json(200, {"ok": True})

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(403)
        path = self.path.split("?", 1)[0]
        if path == "/status":
            return self._send_json(200, status_payload())
        if path == "/model":
            cfg = settings.load_config()
            installed = []
            try:
                from . import local_llm
                installed = local_llm.list_models(cfg)
            except Exception:
                installed = []
            llm = cfg.get("llm") or {}
            provider = llm.get("provider", "gemini")
            model = llm.get("ollama_model", "")
            # When using Gemini, the active model is the top-level "model" field
            if provider == "gemini":
                model = cfg.get("model", "")
            return self._send_json(200, {"provider": provider,
                                         "model": model,
                                         "installed": installed})
        if path == "/research/jobs":
            return self._handle_research_jobs()
        if path.startswith("/research/job/"):
            return self._handle_research_job(path)
        super().do_GET()

    def do_POST(self):
        try:
            self._handle_post()
        except Exception:
            traceback.print_exc()
            self._refuse(500, "Something went wrong on my side, sir. The details are in the Terminal window.")

    def _handle_post(self):
        if not self._host_ok() or not self._origin_ok():
            return self._refuse(403, "That request was refused, sir.")
        path = self.path.split("?", 1)[0]
        if path == "/research/job/delete":
            n = min(int(self.headers.get("Content-Length", "0") or "0"), 1000)
            try:
                job_id = str(json.loads(self.rfile.read(n).decode("utf-8")).get("job_id", ""))
            except Exception:
                job_id = ""
            if not (len(job_id) == 36 and all(c in "0123456789abcdef-" for c in job_id)):
                return self._refuse(400, "Bad job ID.")
            return self._send_json(200, {"ok": research.delete_job(job_id)})
        if path == "/research/job/notes":
            return self._handle_research_notes()
        if path == "/model" and self.command == "POST":
            return self._handle_save_model()
        if path not in ("/chat", "/remember"):
            return self._refuse(404, "Not found.")
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            return self._refuse(400, "Bad request.")
        if length > MAX_BODY_BYTES:
            self.close_connection = True
            return self._refuse(413, "That is rather too much to take in at once, sir.")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
        except (ValueError, UnicodeDecodeError):
            return self._refuse(400, "I couldn't read that request, sir.")
        if not isinstance(body, dict):
            return self._refuse(400, "I couldn't read that request, sir.")

        text = str(body.get("question") or body.get("text") or body.get("message") or "").strip()
        if not text:
            return self._refuse(400, "I didn't catch that, sir.")

        cfg = settings.load_config()
        sid, history = _session_for(self.headers.get("Cookie", ""))

        import time as _jt
        _began = _jt.time()
        decision = brain.decide(text, history, cfg) if path == "/chat" else None
        if decision and decision.get("say"):
            result = {"answer": decision["say"], "skill": "brain"}
        else:
            command = decision.get("command") if decision else None
            intent_result = None
            if not command:
                intent_result = intent.classify(text, cfg)
                command = intent.to_canonical_command(intent_result)
            ctx = Context(command or text, history, cfg, sid)
            ctx.intent = intent_result
            result = skills.dispatch(ctx, force="remember" if path == "/remember" else None)
        print("[timing] %s skill=%s total=%.2fs" % (path, result.get("skill", "?"), _jt.time() - _began), flush=True)

        result["answer"] = str(result.get("answer") or "")
        result["nodes"] = [i for i in (result.get("nodes") or []) if isinstance(i, int)]
        result["is_note_query"] = bool(result.get("is_note_query", False))
        if not result.get("error_kind"):
            _save_turn(sid, text, result["answer"], cfg)
        self._send_json(200, result, sid=sid)

    def _handle_save_model(self):
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError:
            return self._refuse(400, "Bad request.")
        if length > MAX_BODY_BYTES:
            self.close_connection = True
            return self._refuse(413, "That is rather too much to take in at once, sir.")
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
        except (ValueError, UnicodeDecodeError):
            return self._refuse(400, "I couldn't read that request, sir.")
        if not isinstance(body, dict):
            return self._refuse(400, "I couldn't read that request, sir.")
        provider = str(body.get("provider") or "").strip()
        model = str(body.get("model") or "").strip()
        if provider not in ("gemini", "ollama"):
            return self._refuse(400, "That provider is not one I can use, sir.")
        cfg = settings.load_config()
        try:
            from . import local_llm
            installed = local_llm.list_models(cfg)
        except Exception:
            installed = []
        if provider == "gemini":
            model = ""
        else:
            if not model or model not in installed:
                return self._refuse(400, "That model is not installed, sir.")
        cfg["llm"] = {"provider": provider,
                      "ollama_model": model or "qwen3:8b",
                      "ollama_url": "http://127.0.0.1:11434"}
        try:
            settings.CONFIG_PATH.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        except OSError:
            return self._refuse(500, "I couldn't save that, sir. The Terminal window has the reason.")
        self._send_json(200, {"provider": provider, "model": model})


def make_server(port):
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)   # 127.0.0.1: this Mac only
    httpd.daemon_threads = True
    return httpd


def run():
    cfg = settings.load_config()
    loaded = skills.load_all()
    port = int(cfg.get("port", 4700))
    try:
        httpd = make_server(port)
    except OSError as err:
        print("Could not start on port %d (%s)." % (port, err))
        print("Another Jarvis is probably running. Stop it with:  lsof -ti:%d | xargs kill -9" % port)
        sys.exit(1)
    print("Jarvis is up at http://localhost:%d  (Ctrl+C to stop)" % port)
    print("Skills: %s" % ", ".join(m.NAME for m in loaded))
    for name, problem in skills.load_errors:
        print("  ! skill '%s' failed to load: %s" % (name, problem))
    if not cfg["api_key"]:
        print("  ! No API key in config.json yet.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nVery good, sir. Signing off.")
    finally:
        httpd.server_close()