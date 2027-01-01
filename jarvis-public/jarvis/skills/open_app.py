"""Open apps and websites on Windows."""
import json
import os
import re
import subprocess
from .. import platform_os

NAME = "open_app"
ORDER = 14
ABILITY = "open apps and websites"

SITES = {"youtube": "https://www.youtube.com", "google": "https://www.google.com",
         "gmail": "https://mail.google.com", "google calendar": "https://calendar.google.com",
         "google drive": "https://drive.google.com", "github": "https://github.com",
         "netflix": "https://www.netflix.com", "twitch": "https://www.twitch.tv",
         "reddit": "https://www.reddit.com", "instagram": "https://www.instagram.com",
         "facebook": "https://www.facebook.com", "chatgpt": "https://chatgpt.com",
         "claude": "https://claude.ai", "wikipedia": "https://www.wikipedia.org"}
SKIP = {"settings", "map", "the map", "research panel", "research", "report"}
_OPEN = re.compile(r"^(?:(?:hey |ok |okay )?jarvis[, ]+)?(?:(?:can|could) you |please )*(?:open|launch)(?: up)? (?:the |my )?(.+?)(?: app| website)?(?: for me)?(?: please)?[.!?]*$")
_apps = []

def _start_apps():
    if not _apps:
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
                capture_output=True, timeout=15).stdout.decode("utf-8", "replace")
            _apps.extend(json.loads(out))
        except Exception as err:
            print("[open_app] app list failed: %s" % type(err).__name__, flush=True)
    return _apps

def _find(text):
    if not platform_os.is_windows():
        return None
    m = _OPEN.match((text or "").strip().lower())
    if not m or m.group(1) in SKIP:
        return None
    name = m.group(1)
    if re.search(r"\b(maps?|globe)\b", name):
        return None
    if name in SITES:
        return name, "site", SITES[name]
    apps = [a for a in _start_apps() if "uninstall" not in a["Name"].lower()]
    hits = [a for a in apps if a["Name"].lower() == name]
    if not hits and len(name) >= 3:
        hits = sorted((a for a in apps if re.search(r"\b%s\b" % re.escape(name), a["Name"].lower())),
                      key=lambda a: len(a["Name"]))
    if hits:
        return hits[0]["Name"], "app", hits[0]["AppID"]
    return None

def matches(text):
    return _find(text) is not None

def handle(ctx):
    name, kind, target = _find(ctx.text)
    try:
        if kind == "site":
            os.startfile(target)
        else:
            subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + target])
        answer = "Opening %s, sir." % name.title()
    except Exception:
        answer = "I could not open %s, sir." % name
    return {"answer": answer, "key_points": [], "sources": [], "nodes": [], "is_note_query": False}
