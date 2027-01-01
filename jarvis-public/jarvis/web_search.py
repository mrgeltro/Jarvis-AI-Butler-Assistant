"""Free web search: DuckDuckGo snippets plus Google News headlines."""
import html
import json
import pathlib
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from .skills import web_research

_NEEDS = re.compile(r"\b(when|who|where|latest|next|last|today|tonight|tomorrow|yesterday|this (week|month|year)|news|score|won|win|price|cost|weather|release|event|match|fight|search|look up|google)\b", re.I)
_PERSONAL = re.compile(r"\b(my|you|your|yourself)\b", re.I)
_FORCE = re.compile(r"\b(search|look up|google)\b", re.I)

def _snippets(query):
    try:
        key = pathlib.Path("data/tavily.txt").read_text(encoding="utf-8").strip()
        body = json.dumps({"query": query, "max_results": 5, "include_answer": True}).encode("utf-8")
        req = urllib.request.Request("https://api.tavily.com/search", body,
                                     {"Content-Type": "application/json", "Authorization": "Bearer " + key})
        with urllib.request.urlopen(req, timeout=10) as r:
            data = json.loads(r.read())
    except Exception as err:
        print("[web] search failed: %s" % type(err).__name__, flush=True)
        return []
    found = ["Short answer: " + data["answer"]] if data.get("answer") else []
    return found + [("%s: %s" % (i.get("title", ""), i.get("content", "")))[:500] for i in data.get("results", [])]

def lookup(text, history):
    text = (text or "").strip()
    if not _NEEDS.search(text) or (_PERSONAL.search(text) and not _FORCE.search(text)):
        return ""
    query = text
    if len(text.split()) < 4:
        last = next((t.get("content", "") for t in reversed(history or []) if t.get("role") == "user"), "")
        query = (last + " " + text).strip()
    snippets = _snippets(query)
    news = [i["title"] for i in web_research._rss_items(query, max_items=5)]
    print("[web] %d snippets, %d headlines" % (len(snippets), len(news)), flush=True)
    lines = ["- " + s for s in snippets] + ["- News: " + n for n in news]
    return "\n".join(lines)
