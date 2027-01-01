"""Countdown timer: start, pause, resume, add time, cancel."""
import json
import re
import time
from pathlib import Path

NAME = "timer"
ORDER = 4
ABILITY = "sets a countdown timer or alarm after a number of seconds, minutes or hours"
FILE = Path(__file__).resolve().parents[2] / "data" / "timer.json"
T = r"(?:(?:the|my|this|a)\s+)?(?:timer|countdown|alarm)"
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
UNIT = r"(\d+(?:\.\d+)?)[\s-]*(hours?|hrs?|minutes?|mins?|seconds?|secs?)\b"

def _clean(text):
    t = (text or "").strip().lower()
    t = re.sub(r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?", "", t)
    t = re.sub(r"^(?:(?:can|could|would|will) you\s+|please\s+)+", "", t)
    t = re.sub(r"[\s.!?,]+$", "", t)
    return re.sub(r"[\s,]+please$", "", t)

def _numbers(t):
    t = t.replace("an hour and a half", "90 minutes").replace("half an hour", "30 minutes")
    t = t.replace("a minute and a half", "90 seconds").replace("half a minute", "30 seconds")
    for word, n in TENS.items():
        for i in range(1, 10):
            t = re.sub(r"\b%s[\s-]%s\b" % (word, ONES[i]), str(n + i), t)
        t = re.sub(r"\b%s\b" % word, str(n), t)
    for i, word in enumerate(ONES):
        t = re.sub(r"\b%s\b" % word, str(i), t)
    return re.sub(r"\b(?:a|an)\s+(?=hour|minute|second)", "1 ", t)

def _seconds(t):
    total = 0
    for n, u in re.findall(UNIT, t):
        total += float(n) * (3600 if u[0] == "h" else 60 if u[0] == "m" else 1)
    return int(total)

def _parse(text):
    t = _numbers(_clean(text))
    def m(p):
        return re.fullmatch(p, t)
    if t == "timer finished":
        return ("done", 0, "")
    if m(r"(?:cancel|stop|delete|close|clear|end|dismiss|turn off)\s+" + T):
        return ("cancel", 0, "")
    if m(r"pause\s+" + T):
        return ("pause", 0, "")
    if m(r"(?:resume|continue|unpause)\s+" + T):
        return ("resume", 0, "")
    if m(r"(?:how (?:long|much time)(?: is)?(?: left| remaining)(?: on " + T + r")?|(?:check|show(?: me)?|open)\s+" + T + ")"):
        return ("status", 0, "")
    secs = _seconds(t)
    if not secs:
        return None
    if m(r"add .+ to " + T):
        return ("add", secs, "")
    x = m(r"remind me in .+?\s+to\s+(.+)") or m(r"remind me to\s+(.+?)\s+in\s+\d.+")
    if x:
        return ("start", secs, x.group(1))
    if m(r"remind me in .+"):
        return ("start", secs, "")
    if re.search(r"\b(?:timer|countdown)\b", t) and m(r"(?:set|start|create|make|put|give me|timer|countdown|\d).*"):
        return ("start", secs, "")
    return None

def matches(text):
    return _parse(text) is not None

def _spoken(s):
    h, rest = divmod(int(s), 3600)
    mins, sec = divmod(rest, 60)
    parts = ["%d %s%s" % (n, w, "" if n == 1 else "s") for n, w in ((h, "hour"), (mins, "minute"), (sec, "second")) if n]
    return " ".join(parts) or "no time"

def handle(ctx):
    action, secs, label = _parse(ctx.text)
    try:
        st = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        st = {}
    now = time.time()
    left = st.get("left", 0) if st.get("paused") else max(0, st.get("end", 0) - now)
    show = True
    if action == "start":
        st = {"total": secs, "end": now + secs, "paused": False, "label": label}
        left = secs
        say = "Timer set for %s, sir." % _spoken(secs)
    elif action == "done":
        say = "Sir, time to %s." % st["label"] if st.get("label") else "Your timer is finished, sir."
        left = 0
    elif action == "cancel":
        st, left, show = {}, 0, False
        say = "Timer cancelled, sir."
    elif left <= 0:
        say, show = "No timer is running, sir.", False
    elif action == "pause":
        st.update(paused=True, left=left)
        say = "Timer paused, sir."
    elif action == "resume":
        st.update(paused=False, end=now + left)
        say = "Timer resumed, sir."
    elif action == "add":
        left += secs
        st.update(total=st.get("total", 0) + secs, end=now + left, left=left)
        say = "Added %s, sir." % _spoken(secs)
    else:
        say = "%s left, sir." % _spoken(left)
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(json.dumps(st), encoding="utf-8")
    timer = {"action": action, "show": show, "left": left, "total": st.get("total", 0),
             "paused": bool(st.get("paused")), "label": st.get("label", "")}
    return {"answer": say, "key_points": [], "sources": [], "nodes": [],
            "is_note_query": False, "timer": timer}
