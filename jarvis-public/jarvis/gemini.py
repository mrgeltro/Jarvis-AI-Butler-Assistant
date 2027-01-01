"""Everything that talks to Google Gemini: requests, retries, model fallback, friendly errors."""
import json
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"

_lock = threading.Lock()
_cooldown_until = {}   # model -> unix time before which we skip it (after a 429)
_unavailable = set()   # models that answered 404 (they do not exist for this key)
_ssl_ctx = []


class GeminiError(Exception):
    """kind: no_key | auth | denied | quota | network | unavailable | empty | bad_request"""

    def __init__(self, kind, message="", retry_after=None):
        Exception.__init__(self, message or kind)
        self.kind = kind
        self.retry_after = retry_after


def reset_state():
    with _lock:
        _cooldown_until.clear()
        _unavailable.clear()


def status():
    now = time.time()
    with _lock:
        return {
            "cooling_down": dict((m, int(t - now)) for m, t in _cooldown_until.items() if t > now),
            "unavailable": sorted(_unavailable),
        }


def _ssl_context():
    if not _ssl_ctx:
        ctx = ssl.create_default_context()
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())
        except Exception:
            pass
        _ssl_ctx.append(ctx)
    return _ssl_ctx[0]


def _http(url, api_key, payload=None, timeout=30):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url, data=data, method="POST" if payload is not None else "GET",
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
    with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _generate(api_key, model, system, contents, max_tokens, web):
    """One raw call to one model. Returns text ('' if the model said nothing)."""
    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"maxOutputTokens": max_tokens},
    }
    if web:
        payload["tools"] = [{"google_search": {}}, {"url_context": {}}]
    url = "%s/models/%s:generateContent" % (API_ROOT, urllib.parse.quote(model, safe=""))
    body = _http(url, api_key, payload)
    candidates = body.get("candidates") or []
    if not candidates:
        return ""
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()


def _read_body(err):
    try:
        return err.read().decode("utf-8", errors="replace")
    except Exception:
        return ""


def _retry_seconds(body_text, headers):
    try:
        for detail in (json.loads(body_text).get("error", {}).get("details") or []):
            delay = detail.get("retryDelay")
            if delay:
                return max(5, min(3600, int(float(str(delay).rstrip("s")))))
    except Exception:
        pass
    try:
        return max(5, min(3600, int(headers.get("Retry-After"))))
    except Exception:
        return 30


def _try_model(api_key, model, system, contents, max_tokens, web):
    use_web = web
    for _ in range(2):
        try:
            return _generate(api_key, model, system, contents, max_tokens, use_web)
        except urllib.error.HTTPError as err:
            body = _read_body(err)
            code = err.code
            if code == 404:
                with _lock:
                    _unavailable.add(model)
                raise GeminiError("unavailable", "Model %s does not exist for this key" % model)
            if code == 429:
                wait = _retry_seconds(body, err.headers)
                with _lock:
                    _cooldown_until[model] = time.time() + wait
                raise GeminiError("quota", "Rate limited on %s" % model, retry_after=wait)
            if code == 401 or (code == 400 and "api key" in body.lower()):
                raise GeminiError("auth", "Google rejected the API key")
            if code == 403:
                raise GeminiError("denied", "Permission denied for %s" % model)
            if code == 400 and use_web:
                use_web = False   # this model may not support the search tools; retry without them
                continue
            if code >= 500:
                raise GeminiError("network", "Google server error %s" % code)
            raise GeminiError("bad_request", "HTTP %s: %s" % (code, body[:200]))
        except (urllib.error.URLError, OSError, ValueError) as err:
            raise GeminiError("network", str(err))
    raise GeminiError("bad_request", "%s refused the request" % model)


def ask(cfg, system, history, user_text, web=None, max_tokens=None):
    """Ask Gemini. Returns (text, model_used). Raises GeminiError.
    Tries the main model, then each fallback; skips models that are cooling down after a 429."""
    api_key = cfg.get("api_key")
    if not api_key:
        raise GeminiError("no_key", "No API key in config.json")
    if web is None:
        web = bool(cfg.get("web_tools", True))
    max_tokens = int(max_tokens or cfg.get("max_output_tokens", 1024))

    contents = []
    for turn in history or []:
        role = "model" if turn.get("role") == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": str(turn.get("content", ""))}]})
    contents.append({"role": "user", "parts": [{"text": user_text}]})

    models = []
    for m in [cfg.get("model")] + list(cfg.get("fallback_models") or []):
        if m and m not in models:
            models.append(m)

    last_error = None
    waits = []
    now = time.time()
    for model in models:
        with _lock:
            if model in _unavailable:
                continue
            until = _cooldown_until.get(model, 0)
        if until > now:
            waits.append(until - now)
            continue
        try:
            text = _try_model(api_key, model, system, contents, max_tokens, web)
        except GeminiError as err:
            if err.kind == "auth":
                raise
            print("  gemini: %s failed (%s): %s" % (model, err.kind, err))
            last_error = err
            continue
        if text:
            return text, model
        last_error = GeminiError("empty", "%s returned nothing" % model)

    if last_error is None and not waits:
        raise GeminiError("unavailable", "None of the configured models exist for this key")
    if last_error is None:
        raise GeminiError("quota", "Every model is cooling down", retry_after=int(min(waits)) + 1 if waits else 30)
    raise last_error


def friendly_message(err):
    """A line Jarvis can say out loud when something goes wrong."""
    kind = getattr(err, "kind", "")
    if kind == "no_key":
        return "I have no API key, sir. Paste your Google AI Studio key into config.json and ask again."
    if kind == "auth":
        return "Google has rejected the API key, sir. Please check config.json."
    if kind == "quota":
        secs = getattr(err, "retry_after", None) or 30
        when = "about %d seconds" % secs if secs < 90 else "a few minutes"
        return "The free quota is exhausted for the moment, sir. Give me %s and ask again." % when
    if kind == "network":
        return "I can't reach Google just now, sir. Do check the connection and ask again."
    if kind in ("denied", "unavailable"):
        return "Google refused the configured models, sir. The Terminal window has the exact reason."
    return "The model gave me nothing usable, sir. Perhaps rephrase that?"


def list_models(cfg):
    """Names of models this key can use for text generation (for --models)."""
    if not cfg.get("api_key"):
        raise GeminiError("no_key")
    names, token = [], None
    for _ in range(10):
        url = "%s/models?pageSize=100" % API_ROOT
        if token:
            url += "&pageToken=" + urllib.parse.quote(token, safe="")
        try:
            body = _http(url, cfg["api_key"])
        except urllib.error.HTTPError as err:
            raise GeminiError("auth" if err.code in (400, 401, 403) else "network", "HTTP %s" % err.code)
        except (urllib.error.URLError, OSError, ValueError) as err:
            raise GeminiError("network", str(err))
        for m in body.get("models", []):
            if "generateContent" in (m.get("supportedGenerationMethods") or []):
                names.append((m.get("name") or "").replace("models/", "", 1))
        token = body.get("nextPageToken")
        if not token:
            break
    return sorted(set(n for n in names if n))
