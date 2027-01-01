"""Saves 'remember that...' / 'remind me to...' as a new note and spawns it in the galaxy."""
import re

from .. import gemini, notes, persona

NAME = "remember"
ORDER = 10

_TRIGGER = re.compile(
    r"^\s*(?:(?:hey\s+|ok\s+)?jarvis[\s,]+)?(?:please\s+)?"
    r"(?P<lead>remember\s+(?:that|to)"
    r"|note\s+that|make\s+a\s+note(?:\s+that)?"
    r"|(?:put\s+a\s+|set\s+a\s+)?(?:remind\s+me|reminder)(?:\s+(?:that|to))?"
    r"|don'?t\s+(?:let\s+me\s+)?forget(?:\s+(?:that|to))?)"
    r"(?=[\s,:;\-\u2013\u2014\u2026.!]|$)"
    r"(?!\s+(?:what|when|where|who|whom|which|why|how|if|about|of)\b)"
    r"[\s,:;\-\u2013\u2014\u2026.!]*(?P<body>.*)$",
    re.IGNORECASE | re.DOTALL)


def matches(text):
    return bool(_TRIGGER.match(text)) and not text.rstrip().endswith("?")


def extract_body(text):
    m = _TRIGGER.match(text)
    if not m:
        return text.strip()
    body = m.group("body").strip()
    if body and re.search(r"\bto$", m.group("lead"), re.IGNORECASE):
        body = "Reminder to " + body
    return body


ABILITY = "save a note whenever told 'remember that...' or 'remind me to...' (it is filed in the galaxy, but no alert is ever set)"


def _system(cfg):
    return persona.character(cfg) + " Reply with ONE short sentence in plain text confirming that you have filed the note."


def _confirmation(ctx, node, body):
    fallback = 'Noted, sir. Filed under "%s" before the rest of your thoughts wander off.' % node["label"]
    try:
        text, _ = ctx.ask(
            _system(ctx.cfg), "Confirm in one short sentence that you filed this note titled '%s': %s" % (node["label"], body[:500]),
            history=[], web=False, max_tokens=300)
    except gemini.GeminiError:
        return fallback          # a quota hiccup must never lose the memory
    line = " ".join((text or "").split())
    return line[:240] if line else fallback


def handle(ctx):
    body = extract_body(ctx.text)
    if not body:
        return {"answer": "There's nothing to file, sir. Try \"remember that\" followed by the thing.",
                "nodes": [], "is_note_query": False}
    try:
        node, related_id = notes.add_capture(body)
    except notes.GraphError as err:
        return {"answer": "I couldn't file that, sir. %s" % err, "nodes": [], "is_note_query": False}
    return {
        "answer": _confirmation(ctx, node, body),
        "node": node,
        "related_to": related_id,
        "nodes": [node["id"]] + ([related_id] if related_id is not None else []),
        "is_note_query": False,
    }
