"""To-do list: open, close, add, tick, delete."""
import json
import re
from pathlib import Path

NAME = "todo"
ORDER = 5
ABILITY = "keeps a to-do list: add, tick off, delete, open and close it"
FILE = Path(__file__).resolve().parents[2] / "data" / "todo.json"
LIST = r"(?:(?:my|the|a)\s+)?(?:(?:to[\s-]?do|shopping|check)[\s-]?)?list"

def _load():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []

def _save(items):
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(json.dumps(items, indent=1), encoding="utf-8")

def _clean(text):
    t = (text or "").strip()
    t = re.sub(r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?", "", t, flags=re.I)
    t = re.sub(r"^(?:(?:can|could|would|will) you\s+|please\s+)+", "", t, flags=re.I)
    t = re.sub(r"[\s.!?,]+$", "", t)
    return re.sub(r"[\s,]+please$", "", t, flags=re.I)

def _find(items, name):
    n = name.lower().strip()
    for i, it in enumerate(items):
        if it["text"].lower() == n:
            return i
    for i, it in enumerate(items):
        if re.search(r"\b%s\b" % re.escape(n), it["text"].lower()):
            return i
    return None

def _parse(text):
    t = _clean(text)
    def m(p):
        return re.fullmatch(p, t, re.I)
    if m(r"(?:close|hide|dismiss|exit)\s+" + LIST):
        return ("close", "")
    if m(r"(?:(?:open|show(?: me)?|bring up|pull up)\s+)?" + LIST) and (" " in t):
        return ("open", "")
    if m(r"(?:read(?: me)?|what(?:'s| is) on)\s+" + LIST):
        return ("read", "")
    if m(r"(?:clear|empty|wipe)\s+" + LIST):
        return ("clear", "")
    x = m(r"(?:add|put|write(?: down)?)\s+(.+?)\s+(?:to|on|in|into)\s+" + LIST)
    if x:
        return ("add", x.group(1))
    x = m(r"(?:delete|remove|erase)\s+(.+?)\s+(?:from|off)\s+" + LIST)
    if x:
        return ("delete", x.group(1))
    x = m(r"(?:delete|remove|erase)\s+(.+)")
    if x and _find(_load(), x.group(1)) is not None:
        return ("delete", x.group(1))
    x = (m(r"(?:tick|cross|check)\s+off\s+(.+?)(?:\s+(?:on|from)\s+" + LIST + ")?")
         or m(r"(?:tick|cross)\s+(.+?)\s+off(?:\s+" + LIST + ")?")
         or m(r"mark\s+(.+?)\s+(?:as\s+)?done"))
    if x:
        return ("tick", x.group(1))
    return None

def matches(text):
    return _parse(text) is not None

def handle(ctx):
    action, arg = _parse(ctx.text)
    items = _load()
    show = True
    if action == "close":
        say, show = "Closing your list, sir.", False
    elif action == "open":
        say = "Your list, sir."
    elif action == "read":
        left = [i["text"] for i in items if not i["done"]]
        say = "On your list, sir: %s." % ", ".join(left) if left else "Your list is clear, sir."
    elif action == "clear":
        items, say = [], "List cleared, sir."
        _save(items)
    elif action == "add":
        new = [p.strip() for p in re.split(r",|\band\b", arg) if p.strip()]
        items += [{"text": p, "done": False} for p in new]
        say = "Added %s, sir." % " and ".join(new)
        _save(items)
    else:
        i = _find(items, arg)
        if i is None:
            say = "I cannot find %s on your list, sir." % arg
        elif action == "delete":
            say = "Removed %s, sir." % items.pop(i)["text"]
            _save(items)
        else:
            items[i]["done"] = not items[i]["done"]
            say = "%s %s, sir." % ("Ticked off" if items[i]["done"] else "Unticked", items[i]["text"])
            _save(items)
    return {"answer": say, "key_points": [], "sources": [], "nodes": [],
            "is_note_query": False, "todo": {"show": show, "items": items}}
