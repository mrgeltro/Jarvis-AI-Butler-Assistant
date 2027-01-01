"""python3 server.py --check   : is everything in place?
python3 server.py --models  : which Gemini models can my key use?"""
import sys

from . import gemini, notes, settings, skills


def _line(status, text):
    print("  [%-4s] %s" % (status, text))


def check():
    bad = 0
    print("Jarvis self-check\n")
    v = sys.version_info
    _line("OK" if v >= (3, 8) else "WARN", "Python %d.%d.%d" % v[:3])

    cfg = settings.load_config()
    if settings.CONFIG_PATH.exists():
        _line("OK", "config.json found (model: %s)" % cfg["model"])
    else:
        _line("FAIL", "config.json is missing"); bad += 1
    if cfg["api_key"]:
        _line("OK", "API key is set")
    else:
        _line("FAIL", "no API key in config.json"); bad += 1
    _line("OK", "fallback models: %s" % ", ".join(cfg["fallback_models"]))

    nodes, links = notes.load_graph()
    if nodes:
        _line("OK", "graph-data.js: %d notes, %d links" % (len(nodes), len(links)))
    else:
        _line("FAIL", "graph-data.js is missing or empty. Run: python3 build.py"); bad += 1
    if (settings.VIEWER_DIR / "index.html").exists():
        _line("OK", "viewer/index.html found")
    else:
        _line("FAIL", "viewer/index.html is missing"); bad += 1

    try:
        settings.CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
        probe = settings.CAPTURES_DIR / ".write-test"
        probe.write_text("ok")
        probe.unlink()
        _line("OK", "notes/captures is writable")
    except OSError as err:
        _line("FAIL", "cannot write to notes/captures: %s" % err); bad += 1

    loaded = skills.load_all()
    _line("OK" if loaded else "FAIL", "skills: %s" % (", ".join(m.NAME for m in loaded) or "none"))
    for name, problem in skills.load_errors:
        _line("FAIL", "skill '%s' did not load: %s" % (name, problem)); bad += 1

    print("\n%s" % ("All good." if not bad else "%d problem(s) above." % bad))
    return 1 if bad else 0


def models():
    cfg = settings.load_config()
    try:
        names = gemini.list_models(cfg)
    except gemini.GeminiError as err:
        print(gemini.friendly_message(err))
        return 1
    wanted = [cfg["model"]] + cfg["fallback_models"]
    print("Models your key can use (* = in your config):\n")
    for name in names:
        print("  %s %s" % ("*" if name in wanted else " ", name))
    missing = [m for m in dict.fromkeys(wanted) if m not in names]
    if missing:
        print("\nIn your config but not offered to this key: %s" % ", ".join(missing))
        print("Edit model / fallback_models in config.json to fix.")
    return 0
