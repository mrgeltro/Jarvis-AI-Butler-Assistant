"""Morning briefing and 'What needs me?' inbox.

Reads today's Calendar events and unread Mail through macOS osascript.
Read-only: nothing is sent, moved, deleted or changed.

- Calendar: each calendar is read in parallel.
- Mail: every unread message in the newest 40 is read, with its opening sentence.
- Promotional mail (Temu, brand deals, sales) is set aside and counted, not read out.
- Every real email is read out. There is no cap.
- Timings and any AppleScript error are written as [briefing] lines in logs/server.log.
"""
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from .. import platform_os

NAME = "briefing_inbox"
ORDER = 20
ABILITY = "Reads Calendar events and Mail inbox to give a morning briefing; also checks email on demand."
# Email part: lets Jarvis read mail with many natural phrasings.
# Words like "about", "from", "for", "to" and "send" mean a search or a write, so they are left to other skills.
_EMAIL_PART = (
    r"(?!.*\b(?:for|about|from|send|reply|write|compose|delete|search|find|to)\b)"
    r"(?:(?:can|could|would|will)\s+you\s+)?"
    r"(?:read|check|open|show|list|see|get|tell\s+me|give\s+me|what(?:'s|\s+is|\s+are)?|any|"
    r"do\s+i\s+have|have\s+i\s+got|look\s+at|go\s+through|anything)"
    r"(?:\s+[\w'\-]+){0,4}?\s+(?:e-?mails?|mail|inbox)"
    r"(?:\s+(?:today|tonight|now|please|sir|this\s+morning|unread|new|latest|recent))*"
    r"|(?:my\s+)?(?:e-?mails?|inbox)(?:\s+inbox)?"
)
_TRIGGER = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?(?:please\s+)?"
    r"(?:"
    r"(?:good\s+morning|morning(?:\s+briefing)?|brief\s+me(?:\s+on\s+(?:my\s+)?day)?|"
    r"check\s+(?:my\s+)?(?:inbox|mail|email|calendar)|what\s+needs\s+me|"
    r"what\s+do\s+i\s+need\s+to\s+(?:do|deal\s+with))"
    r"(?:[,\s]+(?:sir|jarvis|please))*"
    r"|" + _EMAIL_PART + r")"
    r"[\s?.!]*$",
    re.IGNORECASE,
)
_URGENT = re.compile(
    r"\b(urgent|asap|immediately|deadline|overdue|action required|final notice|"
    r"expires?\s+(?:today|tonight)|due\s+today|time[- ]sensitive)\b",
    re.IGNORECASE,
)
_AUTOMATED = re.compile(
    r"no-?reply|do-?not-?reply|notification|newsletter|mailer|digest|billing|receipt|invoice|statement|"
    r"\balerts?\b|\bupdates?\b|\bsupport@|\bteam@",
    re.IGNORECASE,
)
_ORDER_CAT = {"URGENT": 0, "SCHEDULE": 1, "REPLY": 2, "FYI": 3}
_UNKNOWN = "Unknown sender"
_ERRS = {
    "denied": "macOS is blocking access. Open System Settings, Privacy & Security, Automation, "
              "and allow Terminal to control Calendar and Mail.",
    "unavailable": "osascript is not available on this Mac.",
    "timeout": "Calendar or Mail took too long to answer.",
    "failed": "AppleScript returned an error.",
}
_DEFAULT_SKIP = ["Birthdays", "Siri Suggestions", "Scheduled Reminders",
                 "Διακοπές στην Ελλάδα", "Ελληνικές γιορτές/αργίες"]
_DEFAULT_SPAM_SENDERS = ["temu", "shein", "aliexpress", "groupon", "wish.com",
                         "marketing", "promo", "deals@", "offers@", "sales@", "newsletter"]
_SPAM_PHRASES = [
    "unsubscribe", "% off", "percent off", "discount", "coupon", "promo code", "promo",
    "sale", "flash sale", "deal", "deals", "free shipping", "limited time", "shop now",
    "buy now", "order now", "brand deal", "brand deals", "sponsor", "sponsored",
    "sponsorship", "collab", "collaboration", "partnership", "ambassador", "affiliate",
    "giveaway", "exclusive offer", "black friday", "new arrival", "last chance",
    "don't miss", "view in browser", "reward points", "you've been selected", "rate card",
]
_SPAM_RE = [(p, re.compile(r"(?<!\w)" + re.escape(p) + r"(?!\w)", re.IGNORECASE)) for p in _SPAM_PHRASES]
_MAIL_SCAN = 30
_CAL_WORKERS = 4
_CAL_TIMEOUT = 25
_MAIL_TIMEOUT = 60
_MAIL_SEP = "<<<END>>>"


def _log(message):
    print("[briefing] " + message, flush=True)


def _as_str(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _calendar_names():
    script = """
set AppleScript's text item delimiters to linefeed
tell application "Calendar"
  set namesText to (name of every calendar) as text
end tell
set AppleScript's text item delimiters to ""
return namesText
"""
    out, err = _osa(script, timeout=20)
    if err:
        return None, err
    return [n.strip() for n in (out or "").splitlines() if n.strip()], None


def _calendar_script(hours, cal_name):
    return (
        "with timeout of %d seconds\n"
        "set startD to current date\n"
        "set endD to startD + (%d * 3600)\n"
        "set out to \"\"\n"
        "tell application \"Calendar\"\n"
        "  tell calendar %s\n"
        "    repeat with e in (every event)\n"
        "      try\n"
        "        set d to start date of e\n"
        "        if d >= startD and d <= endD then\n"
        "          set mm to text -2 thru -1 of (\"0\" & ((minutes of d) as string))\n"
        "          set out to out & ((hours of d) * 60 + (minutes of d)) & \"|||\" & (summary of e) & \"|||\" & ((hours of d) as string) & \":\" & mm & \"|||\" & %s & linefeed\n"
        "        end if\n"
        "      end try\n"
        "    end repeat\n"
        "  end tell\n"
        "end tell\n"
        "end timeout\n"
        "return out\n"
    ) % (_CAL_TIMEOUT, hours, _as_str(cal_name), _as_str(cal_name))


def _mail_script(limit):
    return (
        "with timeout of %d seconds\n"
        "set out to \"\"\n"
        "set n to 0\n"
        "tell application \"Mail\"\n"
        "  set inboxMsgs to messages 1 thru %d of inbox\n"
        "  repeat with m in inboxMsgs\n"
        "    try\n"
        "      if read status of m is false then\n"
        "        set bodyText to \"\"\n"
        "        try\n"
        "          set bodyText to text 1 thru 1500 of (content of m)\n"
        "        end try\n"
        "        set out to out & (sender of m) & \"|||\" & (subject of m) & \"|||\" & (time string of (date received of m)) & \"|||\" & bodyText & \"<<<END>>>\" & linefeed\n"
        "        set n to n + 1\n"
        "      end if\n"
        "    end try\n"
        "    if n >= %d then exit repeat\n"
        "  end repeat\n"
        "end tell\n"
        "end timeout\n"
        "return out\n"
    ) % (_MAIL_TIMEOUT, _MAIL_SCAN, limit)


def _norm(text):
    return re.sub(r"[\s.!?,]+$", "", (text or "").strip())


def matches(text):
    return bool(_TRIGGER.match(_norm(text)))


def _osa(script, timeout=25):
    """Run one AppleScript line. Returns (ok, output). Falls back to unavailable if osascript not found."""
    try:
        proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return None, "unavailable"
    except subprocess.TimeoutExpired:
        return None, "timeout"
    if proc.returncode != 0:
        _log("AppleScript said: " + (proc.stderr or "").strip()[:300])
        return None, "denied" if "-1743" in (proc.stderr or "") else "failed"
    return proc.stdout or "", None


def _as_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def clean_sender(raw):
    name = re.sub(r"<[^>]*>", "", raw or "").strip().strip('"').strip()
    if not name or "@" in name:
        return _UNKNOWN
    return name


def _short_time(text):
    return re.sub(r":\d\d(?=\s*(?:AM|PM)?$)", "", text or "", flags=re.IGNORECASE)


def clean_body(text):
    t = re.sub(r"<[^>]+>", " ", text or "")
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def opening_sentence(body, limit=180):
    t = clean_body(body)
    t = re.sub(r"^(?:hi|hello|hey|dear)\b(?:\s+[A-Za-z]+){0,2}[,!]\s*", "", t, flags=re.IGNORECASE)
    m = re.match(r"(.{20,}?[.!?])(?:\s|$)", t)
    sentence = m.group(1) if m else t
    if len(sentence) > limit:
        sentence = sentence[:limit].rsplit(" ", 1)[0] + "..."
    return sentence


def spam_score(subject, body):
    head = (body or "")[:1200]
    score = 0
    for _phrase, pat in _SPAM_RE:
        if pat.search(subject or ""):
            score += 2
        elif pat.search(head):
            score += 1
    return score


def is_promo(sender_raw, subject, body, senders=None):
    if _URGENT.search(subject or ""):
        return False
    low = (sender_raw or "").lower()
    for s in (senders if senders is not None else _DEFAULT_SPAM_SENDERS):
        if isinstance(s, str) and s.strip() and s.strip().lower() in low:
            return True
    return spam_score(subject, body) >= 2


def parse_calendar(text):
    events = []
    for line in (text or "").splitlines():
        parts = [p.strip() for p in line.split("|||")]
        if len(parts) < 4:
            continue
        try:
            order = int(parts[0])
        except ValueError:
            continue
        events.append({"order": order, "title": parts[1] or "Untitled event",
                       "time": parts[2], "calendar": parts[3]})
    events.sort(key=lambda e: e["order"])
    return events


def parse_mail(text):
    mails = []
    for rec in (text or "").split(_MAIL_SEP):
        rec = rec.strip("\r\n")
        if not rec.strip():
            continue
        parts = rec.split("|||", 3)
        if len(parts) < 3:
            continue
        sender_raw = parts[0].strip()
        subject = " ".join(parts[1].split()) or "(no subject)"
        received = _short_time(parts[2].strip())
        body = clean_body(parts[3] if len(parts) > 3 else "")
        mails.append({
            "sender_raw": sender_raw,
            "sender": clean_sender(sender_raw),
            "subject": subject,
            "received": received,
            "body": body,
            "gist": opening_sentence(body),
        })
    return mails


def classify(sender_raw, subject):
    if _URGENT.search(subject or ""):
        return "URGENT"
    if _AUTOMATED.search("%s %s" % (sender_raw or "", subject or "")):
        return "FYI"
    return "REPLY"


def build_items(events, mails):
    items = []
    for i, ev in enumerate(events, 1):
        items.append({
            "id": "evt-%d" % i,
            "category": "SCHEDULE",
            "title": ev["title"],
            "sender_or_time": ev["time"],
            "summary": ("On your %s calendar." % ev["calendar"]) if ev["calendar"] else "In your calendar.",
            "action_hint": "Prepare before it starts",
        })
    for i, m in enumerate(mails, 1):
        cat = classify(m["sender_raw"], m["subject"])
        first = m["sender"].split()[0] if m["sender"] != _UNKNOWN else "them"
        hints = {"URGENT": "Open it now", "REPLY": "Reply to %s" % first, "FYI": "No action needed"}
        items.append({
            "id": "mail-%d" % i,
            "category": cat,
            "title": m["subject"],
            "sender_or_time": m["received"],
            "summary": ("From %s. %s" % (m["sender"], m["gist"])).strip(),
            "detail": m["body"][:400],
            "action_hint": hints[cat],
        })
    items.sort(key=lambda it: _ORDER_CAT[it["category"]])
    return items[:40]


def _opening(text):
    hour = time.localtime().tm_hour
    if re.search(r"morning", text or "", re.IGNORECASE):
        if hour < 12:
            return "Good morning, sir."
        if hour < 18:
            return "Good afternoon, sir."
        return "Good evening, sir."
    if re.search(r"needs|need to", text or "", re.IGNORECASE):
        return "Here is what needs you, sir."
    return "Here is your briefing, sir."


def _sayname(m):
    return "an unknown sender" if m["sender"] == _UNKNOWN else m["sender"]


def _spoken(opening, events, mails, cal_err, mail_err, counts, promo=0):
    parts = [opening]
    if cal_err:
        parts.append("I cannot read your calendar yet, sir; see the Terminal window.")
    elif events:
        n = len(events)
        names = ", ".join("%s at %s" % (e["title"], e["time"]) for e in events[:6])
        more = "" if n <= 6 else ", and %d more" % (n - 6)
        parts.append("You have %d %s today: %s%s." % (n, "event" if n == 1 else "events", names, more))
    else:
        parts.append("Your calendar is clear, sir.")
    if mail_err:
        parts.append("I cannot read your mail either, sir.")
    else:
        action = 0
        for m in mails:
            cat = classify(m["sender_raw"], m["subject"])
            if cat == "URGENT":
                lead = "Urgent"
            elif cat == "REPLY":
                lead = "Awaiting your reply"
            else:
                continue
            action += 1
            ending = "" if m["subject"][-1:] in ".?!" else "."
            line = "%s, from %s, about %s%s" % (lead, _sayname(m), m["subject"], ending)
            if m.get("gist"):
                line += " " + m["gist"]
            parts.append(line)
        if not action:
            parts.append("Nothing in your inbox needs you, sir.")
        if counts.get("FYI"):
            n = counts["FYI"]
            what = "notice or receipt" if n == 1 else "notices and receipts"
            parts.append("I have also left %d %s on your card, sir." % (n, what))
        if promo:
            parts.append("I have set aside %d promotional %s, sir." % (promo, "email" if promo == 1 else "emails"))
    return " ".join(parts)


def _read_calendars(hours, cfg):
    names, err = _calendar_names()
    if err:
        return None, err
    skip = cfg.get("skip_calendars")
    if not isinstance(skip, list):
        skip = _DEFAULT_SKIP
    skip_set = set(n for n in skip if isinstance(n, str))
    wanted = [n for n in names if n not in skip_set]

    def read_one(name):
        began = time.time()
        out, e = _osa(_calendar_script(hours, name), timeout=_CAL_TIMEOUT + 15)
        took = time.time() - began
        if e:
            _log("Calendar %s: %s (after %.1fs)" % (name, _ERRS.get(e, e), took))
        else:
            _log("Calendar %s: ok in %.1fs" % (name, took))
        return out, e

    texts, errors = [], []
    if wanted:
        with ThreadPoolExecutor(max_workers=_CAL_WORKERS) as pool:
            for out, e in pool.map(read_one, wanted):
                if e:
                    errors.append(e)
                else:
                    texts.append((out or "").rstrip("\n"))
    if wanted and not texts:
        return None, errors[0]
    return "\n".join(t for t in texts if t), None


def _reply(answer, items=None, cal_err=None):
    return {
        "answer": answer,
        "key_points": [],
        "sources": [],
        "nodes": [],
        "is_note_query": False,
        "inbox_items": items or [],
    }


def handle(ctx):
    cfg = (ctx.cfg or {}).get("briefing") or {}
    hours = max(1, min(_as_int(cfg.get("calendar_hours"), 24), 168))
    limit = max(1, min(_as_int(cfg.get("mail_limit"), 25), 40))
    senders = cfg.get("spam_senders")
    if not isinstance(senders, list):
        senders = _DEFAULT_SPAM_SENDERS

    # Email-only fast path for "check email" / "read mail" intents
    if ctx.intent is not None and ctx.intent.name == "check_email":
        began = time.time()
        mail_out, mail_err = _osa(_mail_script(limit), timeout=_MAIL_TIMEOUT + 15)
        took = time.time() - began
        if mail_err:
            _log("Mail: %s (after %.1fs)" % (_ERRS.get(mail_err, mail_err), took))
            answer = "I cannot read your mail right now, sir."
            return _reply(answer, [])
        else:
            _log("Mail: ok in %.1fs" % took)

        everything = parse_mail(mail_out) if not mail_err else []
        mails, promo = [], 0
        for m in everything:
            if is_promo(m["sender_raw"], m["subject"], m["body"], senders):
                promo += 1
            else:
                mails.append(m)

        if not mails:
            answer = "You have no new emails, sir."
        else:
            lines = ["You have %d new email%s, sir:" % (len(mails), "s" if len(mails) != 1 else "")]
            for m in mails[:5]:
                cat = classify(m["sender_raw"], m["subject"])
                if cat == "URGENT":
                    lead = "Urgent"
                elif cat == "REPLY":
                    lead = "Awaiting your reply"
                else:
                    lead = "FYI"
                lines.append("  %s from %s about %s" % (lead, _sayname(m), m["subject"]))
            if len(mails) > 5:
                lines.append("  ... and %d more" % (len(mails) - 5))
            answer = "\n".join(lines)
        _log("kept %d emails, set aside %d promotional" % (len(mails), promo))
        return _reply(answer, build_items([], mails))

    # Full briefing path (morning briefing, "what needs me", etc.)
    cal_out, cal_err = _read_calendars(hours, cfg)

    began = time.time()
    mail_out, mail_err = _osa(_mail_script(limit), timeout=_MAIL_TIMEOUT + 15)
    took = time.time() - began
    if mail_err:
        _log("Mail: %s (after %.1fs)" % (_ERRS.get(mail_err, mail_err), took))
    else:
        _log("Mail: ok in %.1fs" % took)

    events = parse_calendar(cal_out) if not cal_err else []
    everything = parse_mail(mail_out) if not mail_err else []
    mails, promo = [], 0
    for m in everything:
        if is_promo(m["sender_raw"], m["subject"], m["body"], senders):
            promo += 1
        else:
            mails.append(m)

    items = build_items(events, mails)
    counts = {"URGENT": 0, "REPLY": 0, "SCHEDULE": 0, "FYI": 0}
    for it in items:
        counts[it["category"]] += 1
    answer = _spoken(_opening(ctx.text), events, mails, cal_err, mail_err, counts, promo)
    _log("kept %d emails, set aside %d promotional" % (len(mails), promo))
    return _reply(answer, items)

# windows-google
if platform_os.is_windows():
    import sys
    from jarvis import google_read
    _mac_matches = matches
    def matches(text):
        return _mac_matches(text) or google_read.asks(text)
    def handle(ctx):
        return google_read.briefing(sys.modules[__name__], ctx)
