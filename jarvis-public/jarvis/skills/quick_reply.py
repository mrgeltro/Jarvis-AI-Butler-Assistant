"""Instant replies for plain greetings. No network call, so it answers at once.

Runs before the chat skill (ORDER 5). Briefing words such as "good morning" are never matched here.
"""
import random
import re

NAME = "quick_reply"
ORDER = 5
ABILITY = "instant greetings"

_GREET = re.compile(
    r"^\s*(hello|hi|hey|good afternoon|good evening|good night|thanks|thank you)"
    r"(\s+jarvis)?\s*[.!?]*\s*$",
    re.IGNORECASE,
)
_REPLIES = {
    "hello": ["Hello, sir. What can I do for you?", "Good to hear from you, sir."],
    "hi": ["Hello, sir. What can I do for you?"],
    "hey": ["Hello, sir. What can I do for you?"],
    "good afternoon": ["Good afternoon, sir. Standing by."],
    "good evening": ["Good evening, sir. Standing by."],
    "good night": ["Good night, sir."],
    "thanks": ["You are welcome, sir."],
    "thank you": ["You are welcome, sir."],
}


def _key(text):
    m = _GREET.match(text or "")
    return m.group(1).lower() if m else None


def matches(text):
    return _key(text) is not None


def handle(ctx):
    key = _key(ctx.text)
    answer = random.choice(_REPLIES.get(key, ["Standing by, sir."]))
    return {"answer": answer, "nodes": [], "is_note_query": False}
