"""Open and close a live world map.

- Open: "jarvis open the map", "open map", "show me the map", "world map", etc.
- Close: "close the map", "close map", "hide the map", etc.

The skill returns an answer and a 'map' field that the page reads:
  "map": "open"  → open the map
  "map": "close" → close the map
"""
import re

NAME = "world_map"
ORDER = 8
ABILITY = "opens a live world map"

# Open and close commands
_PRE = r"^\s*(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?(?:please\s+)?"
_MAP = r"(?:(?:the|a|my)\s+)?(?:(?:google|world)\s+)?(?:maps?|globe)(?:\s+please)?[\s?.!]*$"
_OPEN_RE = re.compile(_PRE + r"(?:(?:open|show(?:\s+me)?|display|launch|bring\s+up|pull\s+up)(?:\s+up)?\s+)?" + _MAP, re.IGNORECASE)
_CLOSE_RE = re.compile(_PRE + r"(?:close|hide|exit|shut|dismiss)(?:\s+down)?\s+" + _MAP, re.IGNORECASE)

def matches(text):
    return bool(_OPEN_RE.match(text)) or bool(_CLOSE_RE.match(text))

def handle(ctx):
    if _OPEN_RE.match(ctx.text):
        return {"answer": "Opening the map, sir.", "map": "open"}
    if _CLOSE_RE.match(ctx.text):
        return {"answer": "Closing the map, sir.", "map": "close"}
    return None