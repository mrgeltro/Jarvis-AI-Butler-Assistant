"""Add an event to Apple Calendar by voice.

Say: "Jarvis, add dentist to my calendar at 3 pm tomorrow"
Also works: "Jarvis, add gym to my program at 7 pm for 45 minutes"
and "Jarvis, add call mum at 14:30 today to my calendar".

Writes only when a time is given. Without a time, Jarvis asks for one.
"""
import re
from datetime import datetime, timedelta, time as dtime

from jarvis.skills import briefing_inbox as bi
from .. import platform_os

NAME = "calendar_add"
ORDER = 12
ABILITY = "add events to your calendar by voice"

_ADD = re.compile(
    r"^(?:jarvis[,:]?\s+)?(?:please\s+)?(?:add|put|schedule|create)\s+(?P<rest>.+?)\s*[.!?]*$",
    re.IGNORECASE)
_TARGET = re.compile(
    r"\s*\b(?:to|on|in)\s+(?:my\s+|the\s+)?(?:program|calendar|schedule|diary)\b\s*",
    re.IGNORECASE)
_TIME = re.compile(
    r"\b(?:at\s+)?(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?\s*(?P<ap>a\.?m\.?|p\.?m\.?)?(?!\w)",
    re.IGNORECASE)
_NOON = re.compile(r"\b(?P<w>noon|midnight)\b", re.IGNORECASE)
_DAY = re.compile(
    r"\b(?P<w>today|tonight|tomorrow|(?:next\s+)?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday))\b",
    re.IGNORECASE)
_FOR = re.compile(r"\bfor\s+(?P<n>\d{1,3})\s*(?P<u>minutes?|mins?|hours?|hrs?)\b", re.IGNORECASE)
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_NOT_WRITABLE = ["Birthdays", "Siri Suggestions", "Scheduled Reminders"]


def _rest_of(text):
    m = _ADD.match(str(text or "").strip())
    if not m:
        return None
    rest = m.group("rest")
    return rest if _TARGET.search(rest) else None


def matches(text):
    return _rest_of(text) is not None


def parse_request(text, now=None):
    """Return the event to add, or None if this is not an add request.
    Raises ValueError with a spoken question or refusal when something is missing."""
    rest = _rest_of(text)
    if rest is None:
        return None
    now = now or datetime.now()
    rest = " " + _TARGET.sub(" ", rest, count=1) + " "

    duration = 60
    fm = _FOR.search(rest)
    if fm:
        n = int(fm.group("n"))
        duration = n * 60 if fm.group("u").lower().startswith("h") else n
        rest = rest[:fm.start()] + " " + rest[fm.end():]
        if duration < 5 or duration > 1440:
            raise ValueError("I did not understand that length, sir. Please say it like 45 minutes.")

    hour = minute = None
    best = None
    for tm in _TIME.finditer(rest):
        if tm.group(0).lower().startswith("at") or tm.group("ap") or tm.group("m"):
            best = tm
    if best is not None:
        hour = int(best.group("h"))
        minute = int(best.group("m") or 0)
        ap = (best.group("ap") or "").lower().replace(".", "")
        if minute > 59 or hour > 23 or (ap and not 1 <= hour <= 12):
            raise ValueError("I did not understand that time, sir. Please say it like 3 pm.")
        if ap.startswith("p") and hour < 12:
            hour += 12
        elif ap.startswith("a") and hour == 12:
            hour = 0
        elif not ap and hour <= 6:
            hour += 12
        rest = rest[:best.start()] + " " + rest[best.end():]
    else:
        nm = _NOON.search(rest)
        if nm:
            hour, minute = (12, 0) if nm.group("w").lower() == "noon" else (0, 0)
            rest = rest[:nm.start()] + " " + rest[nm.end():]
    if hour is None:
        raise ValueError("At what time, sir?")

    day_m = _DAY.search(rest)
    base = now.date()
    if day_m:
        w = day_m.group("w").lower()
        if w in ("today", "tonight"):
            base = now.date()
        elif w == "tomorrow":
            base = now.date() + timedelta(days=1)
        else:
            wd = next(i for i, d in enumerate(_WEEKDAYS) if d in w)
            delta = (wd - now.weekday()) % 7
            if delta == 0 and w.startswith("next"):
                delta = 7
            base = now.date() + timedelta(days=delta)
        rest = rest[:day_m.start()] + " " + rest[day_m.end():]

    start = datetime.combine(base, dtime(hour, minute))
    rolled = False
    if not day_m and start <= now:
        start += timedelta(days=1)
        rolled = True

    title = re.sub(r"\s+", " ", rest).strip(" ,.-")
    title = re.sub(r"\s+(?:at|on|for|by|from|in|to)$", "", title, flags=re.IGNORECASE).strip(" ,.-")
    if not title:
        raise ValueError("What should I call it, sir?")
    title = title[0].upper() + title[1:]
    return {"title": title, "start": start, "duration": duration, "rolled": rolled}


def _q(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _pick_calendar(cfg):
    wanted = str(cfg.get("calendar") or "").strip()
    names, err = bi._calendar_names()
    if err or not names:
        return None
    if wanted:
        return wanted if wanted in names else None
    skip = set(bi._DEFAULT_SKIP) | set(_NOT_WRITABLE)
    usable = [n for n in names if n not in skip]
    for n in usable:
        if "@" in n:
            return n
    return usable[0] if usable else None


def _date_block(var, dt):
    return "\n".join([
        "set %s to current date" % var,
        "set day of %s to 1" % var,
        "set year of %s to %d" % (var, dt.year),
        "set month of %s to %d" % (var, dt.month),
        "set day of %s to %d" % (var, dt.day),
        "set time of %s to %d" % (var, dt.hour * 3600 + dt.minute * 60),
    ])


def _add_script(calname, title, start, duration):
    """Generate platform-appropriate script for adding a calendar event."""
    end = start + timedelta(minutes=duration)
    # macOS path: use AppleScript as before
    if platform_os.is_mac():
        return (
            "with timeout of 30 seconds\n"
            + _date_block("addStart", start) + "\n"
            + _date_block("addEnd", end) + "\n"
            + "tell application \"Calendar\"\n"
            + "  tell calendar " + _q(calname) + "\n"
            + "    make new event with properties {summary:" + _q(title)
            + ", start date:addStart, end date:addEnd}\n"
            + "  end tell\n"
            + "end tell\n"
            + "end timeout\n"
            + "return \"added\"\n"
        )
    # Windows path: generate a PowerShell script or note the limitation
    else:
        # On Windows, we don't have Calendar AppleScript.
        # The user needs to choose a replacement (Outlook COM, Google Calendar API, etc.)
        # For now, return a placeholder that will be handled in the handle function
        return None


def _forget_briefing():
    try:
        from jarvis.skills import briefing_cache
        briefing_cache._cache.update(at=0.0, key=None, result=None)
    except Exception:
        pass


def _reply(answer):
    return {"answer": answer, "key_points": [], "sources": [], "nodes": [], "is_note_query": False}


def handle(ctx):
    cfg = (ctx.cfg or {}).get("calendar_add") or {}
    try:
        req = parse_request(ctx.text)
    except ValueError as err:
        return _reply(str(err))
    if req is None:
        return _reply("I did not catch that, sir.")

    # Try to pick a calendar name (macOS) or report options for Windows
    calname = _pick_calendar(cfg)
    if not calname:
        if platform_os.is_windows():
            return _reply("I cannot find a calendar on Windows. Calendar and Mail on Windows require a replacement:\n"
                          "1. Outlook through COM with PowerShell\n"
                          "2. Google Calendar API (sign in)\n"
                          "3. IMAP for mail. Wait for your choice.")
        return _reply("I cannot find a calendar I am allowed to write to, sir. Check the Terminal window.")

    script = _add_script(calname, req["title"], req["start"], req["duration"])
    if script is None:
        # Windows: calendar not supported via AppleScript
        return _reply("Calendar events cannot be added on Windows via AppleScript. "
                      "Choose a replacement: Outlook through COM with PowerShell, "
                      "Google Calendar API, or IMAP for mail. Wait for your choice.")

    _, err = platform_os.run_applescript(script, timeout=45)
    if err:
        return _reply("I could not add that to your calendar, sir. The Terminal window has the detail.")
    _forget_briefing()
    answer = "Added %s to your calendar on %s, sir." % (req["title"], req["start"].strftime("%A at %H:%M"))
    if req["rolled"]:
        answer += " That time has already passed today, so I have put it on tomorrow."
    return _reply(answer)

# windows-google
if platform_os.is_windows():
    def handle(ctx):
        return _reply("Your Google calendar is read only for me, sir. I cannot add events yet.")
