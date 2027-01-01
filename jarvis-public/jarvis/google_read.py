"""Read-only Gmail and Google Calendar for Windows."""
import email, imaplib, json, re, urllib.request
from datetime import date, datetime, timedelta, timezone
from email.header import decode_header, make_header
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "data" / "google.json"
DAYS = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]

def settings():
    return json.loads(CONFIG.read_text(encoding="utf-8"))

def _text(value):
    return str(make_header(decode_header(value or "")))

def mails(limit=25):
    c = settings()
    box = imaplib.IMAP4_SSL("imap.gmail.com", timeout=30)
    try:
        box.login(c["email"], c["app_password"])
        box.select("INBOX", readonly=True)
        _, data = box.search(None, "X-GM-RAW", '"is:unread category:primary newer_than:14d"')
        out = []
        for num in reversed(data[0].split()[-limit:]):
            _, got = box.fetch(num, "(BODY.PEEK[]<0.60000>)")
            msg = email.message_from_bytes(got[0][1])
            body = ""
            for part in msg.walk():
                if part.get_content_type() in ("text/plain", "text/html"):
                    raw = part.get_payload(decode=True) or b""
                    body = raw.decode(part.get_content_charset() or "utf-8", "replace")
                    body = re.sub(r"(?is)<(style|script).*?</\1>", " ", body)
                    break
            try:
                when = email.utils.parsedate_to_datetime(msg["Date"]).astimezone().strftime("%H:%M")
            except Exception:
                when = ""
            out.append((_text(msg["From"]), " ".join(_text(msg["Subject"]).split()) or "(no subject)", when, body))
        return out
    finally:
        try:
            box.logout()
        except Exception:
            pass

def _when(params, value):
    if len(value) == 8:
        return datetime.strptime(value, "%Y%m%d"), True
    d = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        d = d.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
    elif "TZID=" in params:
        try:
            from zoneinfo import ZoneInfo
            d = d.replace(tzinfo=ZoneInfo(params.split("TZID=")[1].split(";")[0])).astimezone().replace(tzinfo=None)
        except Exception:
            pass
    return d, False

def _repeats(rule, first, day):
    step = int(rule.get("INTERVAL", 1))
    kind = rule.get("FREQ")
    byday = [x for x in rule.get("BYDAY", "").split(",") if x]
    months = (day.year - first.year) * 12 + day.month - first.month
    if day < first:
        return False
    if kind == "DAILY":
        return (day - first).days % step == 0
    if kind == "WEEKLY":
        weeks = ((day - timedelta(day.weekday())) - (first - timedelta(first.weekday()))).days // 7
        return weeks % step == 0 and DAYS[day.weekday()] in (byday or [DAYS[first.weekday()]])
    if kind == "MONTHLY":
        if months % step:
            return False
        if byday:
            n, code = int(byday[0][:-2] or 1), byday[0][-2:]
            nth = (day.day - 1) // 7 + 1 if n > 0 else -(((day + timedelta(7)).month != day.month))
            return DAYS[day.weekday()] == code and nth == n
        return day.day == int(rule.get("BYMONTHDAY", first.day))
    if kind == "YEARLY":
        return (day.year - first.year) % step == 0 and (day.month, day.day) == (first.month, first.day)
    return False

def events(day):
    url = settings()["calendar_url"]
    raw = urllib.request.urlopen(url, timeout=30).read().decode("utf-8", "replace")
    raw = re.sub(r"\r?\n[ \t]", "", raw)
    items, ev = [], None
    for line in raw.splitlines():
        if line == "BEGIN:VEVENT":
            ev = {"EXDATE": []}
        elif line == "END:VEVENT":
            items.append(ev)
            ev = None
        elif ev is not None and ":" in line:
            head, value = line.split(":", 1)
            name, _, params = head.partition(";")
            if name == "EXDATE":
                ev["EXDATE"] += [_when(params, v)[0].date() for v in value.split(",")]
            elif name in ("DTSTART", "DTEND", "RECURRENCE-ID"):
                ev[name] = _when(params, value)
            elif name not in ev:
                ev[name] = value
    moved = {(e.get("UID"), e["RECURRENCE-ID"][0].date()) for e in items if "RECURRENCE-ID" in e}
    found = []
    for e in items:
        if "DTSTART" not in e or e.get("STATUS") == "CANCELLED":
            continue
        start, all_day = e["DTSTART"]
        first = start.date()
        if "RRULE" in e:
            rule = dict(p.split("=", 1) for p in e["RRULE"].split(";"))
            if "UNTIL" in rule and day > _when("", rule["UNTIL"])[0].date():
                continue
            if not _repeats(rule, first, day) or day in e["EXDATE"] or (e.get("UID"), day) in moved:
                continue
            if "COUNT" in rule:
                n = sum(_repeats(rule, first, first + timedelta(i)) for i in range((day - first).days + 1))
                if n > int(rule["COUNT"]):
                    continue
        else:
            last = first
            if all_day and "DTEND" in e:
                last = e["DTEND"][0].date() - timedelta(1)
            if not first <= day <= max(first, last):
                continue
        title = e.get("SUMMARY", "Untitled event").replace("\\,", ",").replace("\\;", ";")
        order = -1 if all_day else start.hour * 60 + start.minute
        found.append({"order": order, "title": title, "calendar": "Google",
                      "time": "all day" if all_day else start.strftime("%H:%M")})
    return sorted(found, key=lambda x: x["order"])

def asks(text):
    t = " ".join((text or "").lower().split()).rstrip(" .?!")
    return bool(re.fullmatch(r"(jarvis[, ]+)?(check (my )?calendar|(what's|what is|anything) (on )?(my )?(calendar|schedule|agenda))( today| tomorrow)?", t))

def briefing(bi, ctx):
    text = (ctx.text or "").lower()
    want_mail = bool(re.search(r"mail|inbox", text))
    want_cal = bool(re.search(r"calendar|schedule|agenda", text))
    if not want_mail and not want_cal:
        want_mail = want_cal = True
    if not CONFIG.exists():
        return bi._reply("Google is not set up yet, sir. Run google setup dot py.")
    day = date.today() + timedelta(days=1 if "tomorrow" in text else 0)
    label = "tomorrow" if "tomorrow" in text else "today"
    said, evs, kept, promo = [], [], [], 0
    if want_cal:
        try:
            evs = events(day)
            if evs:
                said.append("For %s you have: %s." % (label, ", ".join("%s, %s" % (e["title"], e["time"]) for e in evs)))
            else:
                said.append("Your calendar is clear %s, sir." % label)
        except Exception as err:
            print("[google] calendar failed: %s" % type(err).__name__, flush=True)
            said.append("I cannot read your calendar just now, sir.")
    mark = len(said)  # mail-limit
    if want_mail:
        try:
            for sender, subject, when, body in mails():
                body = bi.clean_body(body)
                if bi.is_promo(sender, subject, body):
                    promo += 1
                    continue
                kept.append({"sender_raw": sender, "sender": bi.clean_sender(sender), "subject": subject,
                             "received": when, "body": body, "gist": bi.opening_sentence(body)})
            if kept:
                said.append("You have %d unread, sir." % len(kept))
                said += ["From %s, about %s." % (bi._sayname(m), m["subject"].rstrip(".?!")) for m in kept[:5]]
                if len(kept) > 5:
                    said.append("The rest are on your card.")
            else:
                said.append("No unread email needs you, sir.")
        except Exception as err:
            print("[google] mail failed: %s" % type(err).__name__, flush=True)
            said.append("I cannot read your mail just now, sir.")
    if want_mail and len(kept) > 5:
        said[mark:] = ["You have more than five unread emails, sir. I suggest you check them yourself."]
    return bi._reply(" ".join(said), bi.build_items(evs, kept))
