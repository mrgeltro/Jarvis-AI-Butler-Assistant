"""Skill loader. Every .py file in this folder that defines NAME, matches() and handle() is a skill.

A skill that fails to load, or crashes while running, is reported in the Terminal and never takes
Jarvis down. Files whose names start with an underscore are ignored."""
import importlib
import pkgutil
import traceback

from .. import gemini

_loaded = []
load_errors = []


def load_all():
    """(Re)discover skills. Returns the loaded skill modules, lowest ORDER first."""
    del _loaded[:]
    del load_errors[:]
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("_"):
            continue
        try:
            mod = importlib.import_module("%s.%s" % (__name__, info.name))
            for attr in ("NAME", "matches", "handle"):
                if not hasattr(mod, attr):
                    raise AttributeError("missing %s" % attr)
            _loaded.append(mod)
        except Exception as err:
            load_errors.append((info.name, "%s: %s" % (type(err).__name__, err)))
            traceback.print_exc()
    _loaded.sort(key=lambda m: (getattr(m, "ORDER", 100), m.NAME))
    return list(_loaded)


def names():
    return [m.NAME for m in _loaded]


def abilities():
    """One-line descriptions that skills publish via an optional ABILITY = "..." line."""
    return [m.ABILITY for m in _loaded if getattr(m, "ABILITY", None)]


def _failure(text, kind):
    return {"answer": text, "nodes": [], "is_note_query": False, "error_kind": kind}


def dispatch(ctx, force=None):
    """Hand the message to the first skill that wants it. `force` names a skill to use regardless."""
    for mod in _loaded:
        if force:
            if mod.NAME != force:
                continue
        else:
            try:
                if not mod.matches(ctx.text):
                    continue
            except Exception:
                traceback.print_exc()
                continue
        try:
            result = mod.handle(ctx)
        except gemini.GeminiError as err:
            result = _failure(gemini.friendly_message(err), err.kind)
            result["retry_after"] = err.retry_after
        except Exception:
            traceback.print_exc()
            result = _failure("My %s department has had a mishap, sir. The details are in the Terminal window." % mod.NAME, "skill_crashed")
        result.setdefault("skill", mod.NAME)
        return result
    return _failure("None of my departments could take that, sir.", "no_skill")
