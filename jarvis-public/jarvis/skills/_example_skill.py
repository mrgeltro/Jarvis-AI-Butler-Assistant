"""TEMPLATE. Copy this file to jarvis/skills/<yourname>.py (no leading underscore) to add a capability,
then restart Jarvis. Files starting with an underscore are ignored.

A skill is three things:
  NAME      a short unique name
  matches() True if this skill should handle the message (cheap check, no network calls here)
  handle()  does the work and returns a dict

Lower ORDER runs first. chat.py has ORDER 1000 and catches everything else, so use 20-900.

handle() may return these keys (only "answer" is required):
  answer         text Jarvis shows and speaks
  nodes          list of note ids to highlight in the galaxy (default: none)
  is_note_query  True only if the answer came from notes (decides whether the camera moves)
  node           a brand-new node to spawn live (see remember.py)

Inside handle(), ctx gives you:
  ctx.text   what the user said        ctx.history   recent turns        ctx.cfg   config.json values
  ctx.ask(system_prompt, user_text)  ->  (reply_text, model_used)   # asks Gemini; raises GeminiError on trouble
You do not need to catch GeminiError: Jarvis turns it into a polite spoken message.
"""
import re
import time

NAME = "clock"
ORDER = 50


def matches(text):
    return bool(re.search(r"\bwhat time is it\b|\bwhat(?:'s| is) the time\b", text, re.IGNORECASE))


def handle(ctx):
    return {"answer": "It is %s, sir." % time.strftime("%H:%M"), "nodes": [], "is_note_query": False}
