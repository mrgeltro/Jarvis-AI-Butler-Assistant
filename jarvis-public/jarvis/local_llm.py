"""Talk to a local Ollama model. Same call shape as gemini.ask."""
import json
import time
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:11434"
TIMEOUT = 60


def _url(cfg):
    return str(cfg.get("ollama_url") or cfg.get("llm", {}).get("ollama_url") or DEFAULT_URL).rstrip("/")


def _model(cfg):
    llm = cfg.get("llm") or {}
    return str(llm.get("ollama_model") or cfg.get("ollama_model") or "qwen3:8b").strip()


def ask(cfg, system, history, user_text, web=None, max_tokens=None):
    model = _model(cfg)
    base = _url(cfg)
    max_tokens = int(max_tokens or cfg.get("max_output_tokens", 1024))
    messages = [{"role": "system", "content": system}]
    for turn in history or []:
        role = "assistant" if turn.get("role") == "assistant" else "user"
        messages.append({"role": role, "content": str(turn.get("content", ""))})
    messages.append({"role": "user", "content": user_text})

    payload = {"model": model, "messages": messages, "stream": False, "think": False,
               "options": {"num_predict": max_tokens}}
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(base + "/api/chat", data=data, method="POST",
                                headers={"Content-Type": "application/json"})
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, ValueError, Exception) as err:
        print("[llm] ollama failed, using gemini")
        raise RuntimeError(str(err))
    text = ""
    msg = body.get("message") or {}
    text = (msg.get("content") or "").strip()
    elapsed = time.time() - started
    print("[timing] local model=%s total=%.1fs" % (model, elapsed), flush=True)
    return text, model


def list_models(cfg=None):
    base = _url(cfg) if cfg else DEFAULT_URL
    try:
        req = urllib.request.Request(base + "/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []
    out = []
    for m in body.get("models", []) or []:
        name = m.get("name") or m.get("model")
        if name:
            out.append(name)
    return out
