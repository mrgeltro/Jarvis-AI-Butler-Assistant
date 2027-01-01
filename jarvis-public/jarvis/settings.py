"""Paths and configuration. Every other file imports these from here."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VIEWER_DIR = ROOT / "viewer"
NOTES_DIR = ROOT / "notes"
CAPTURES_DIR = NOTES_DIR / "captures"
GRAPH_JS = VIEWER_DIR / "graph-data.js"
BACKUP_DIR = ROOT / "backups"
CONFIG_PATH = ROOT / "config.json"

DEFAULTS = {
    "api_key": "",
    "model": "gemini-3.5-flash-lite",
    "fallback_models": ["gemini-2.5-flash-lite"],
    "port": 4700,
    "max_history_turns": 8,
    "max_output_tokens": 1024,
    "top_notes": 6,
    "web_tools": False,
    "graph_backups_to_keep": 20,
    "intent": {
        "use_gemini_fallback": False,
    },
    "llm": {
        "provider": "gemini",
        "ollama_model": "qwen3:8b",
        "ollama_url": "http://127.0.0.1:11434",
    },
}


def load_config():
    """Read config.json fresh each time, so edits apply without a restart."""
    cfg = dict(DEFAULTS)
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            user = json.load(f)
        if isinstance(user, dict):
            cfg.update(dict((k, v) for k, v in user.items() if v is not None))
    except FileNotFoundError:
        pass
    except ValueError as err:
        print("WARNING: config.json is not valid JSON (%s). Using defaults." % err)
    key = str(cfg.get("api_key") or "").strip()
    if key.upper().startswith("PUT-") or key.upper().startswith("PASTE-") or key.upper() == "REDACTED":
        key = ""
    cfg["api_key"] = key
    cfg["model"] = str(cfg.get("model") or DEFAULTS["model"]).strip()
    fallbacks = cfg.get("fallback_models")
    if isinstance(fallbacks, list):
        cfg["fallback_models"] = [str(m).strip() for m in fallbacks if str(m).strip()]
    else:
        cfg["fallback_models"] = list(DEFAULTS["fallback_models"])
    return cfg
