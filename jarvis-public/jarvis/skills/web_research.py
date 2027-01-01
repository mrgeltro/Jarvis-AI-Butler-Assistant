# jarvis/skills/web_research.py
"""Clean topic explanations, live web research, and targeted latest news (including Greek news)."""

import html
import re
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

from .. import notes

NAME = "web_research"
ORDER = 40
ABILITY = "explain topics clearly, research subjects, and fetch latest news including Greek news"

_ssl_ctx = []

_BAD_TEXT_RE = re.compile(
    r"(some features may not work as expected|consider updating your browser|trying a different device|"
    r"enable javascript|please enable cookies|access denied|captcha|robot check|subscribe to read)",
    re.IGNORECASE,
)

_GREEK_RE = re.compile(
    r"[\u0370-\u03FF]|\b(greece|greek|athens|thessaloniki|aegean|crete|peloponnese|mitsotakis|hellenic|taxisnet)\b",
    re.IGNORECASE,
)

_EXPLAIN_RE = re.compile(
    r"^\s*(?:jarvis[,:]?\s*)?(?:please\s+|could\s+you\s+|can\s+you\s+)?(?:briefly\s+)?(?:explain|what\s+is|what\s+are|how\s+does|how\s+do)\s+(?:briefly\s+)?(.+)$",
    re.IGNORECASE | re.DOTALL,
)

_NEWS_RE = re.compile(
    r"^\s*(?:jarvis[,:]?\s*)?(?:please\s+|could\s+you\s+|can\s+you\s+)?(?:"
    r"research\b|"
    r"(?:search\s+(?:the\s+)?(?:web|internet|online)\s+(?:for|about)\b)|"
    r"(?:give\s+me\s+|get\s+me\s+|find\s+|look\s+up\s+|check\s+)?(?:the\s+)?(?:latest\s+)?(?:greek\s+)?(?:news|update|updates|developments?|status|headlines?)\s*(?:on|about|regarding|for|in)?\b|"
    r"what(?:'s| is)\s+(?:the\s+)?(?:latest|current)\s+(?:greek\s+)?(?:news|status|situation)?\s*(?:on|about|with|regarding|in)?\b|"
    r"what(?:'s| is)\s+happening\s+(?:with|in|on)\b|"
    r"any\s+(?:greek\s+)?(?:news|updates?)\s*(?:on|about|in)?\b"
    r")[\s,:]*?(.*)$",
    re.IGNORECASE | re.DOTALL,
)


def _ssl_context():
    if not _ssl_ctx:
        ctx = ssl.create_default_context()
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())
        except Exception:
            pass
        _ssl_ctx.append(ctx)
    return _ssl_ctx[0]


def _fetch(url, timeout=8.0):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
            "Accept": "application/rss+xml, application/xml, text/xml, */*;q=0.8",
            "Accept-Language": "el-GR,el;q=0.9,en-GB;q=0.8,en;q=0.7",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_ssl_context()) as resp:
            charset = resp.headers.get_content_charset() or "utf-8"
            return resp.read().decode(charset, errors="replace")
    except Exception:
        return None


def _clean(text):
    t = re.sub(r"https?://\S+|www\.\S+", "", text or "")
    t = re.sub(r"\b(wikipedia|encyclopedia|wikimedia)\b", "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" -|:,")
    return t


def _parse_block(reply):
    text = re.sub(r"(?im)^[ \t>*_]*sources?[ \t*_]*:.*$", "", reply or "")   # never speak a SOURCES line
    kp_m = re.search(r"\bKEY_POINTS\s*:\s*", text, re.I)
    if kp_m:
        summary = _clean(text[:kp_m.start()])
        tail = text[kp_m.end():]
    else:
        summary = _clean(text)
        tail = ""

    points = []
    for line in tail.splitlines():
        item = _clean(re.sub(r"^[\-\*\u2022]\s*", "", line))
        if item and not _BAD_TEXT_RE.search(item):
            points.append(item[:200])
    return summary[:250], points[:4]


def _rss_items(query, greek=False, max_items=5):
    q = urllib.parse.quote_plus(query)
    if greek:
        url = f"https://news.google.com/rss/search?q={q}&hl=el&gl=GR&ceid=GR:el"
    else:
        url = f"https://news.google.com/rss/search?q={q}&hl=en-GB&gl=GB&ceid=GB:en"
    raw = _fetch(url, timeout=8.0)
    if not raw:
        return []

    out = []
    try:
        root = ET.fromstring(raw)
        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            src_el = item.find("source")
            pub = (src_el.text or "").strip() if src_el is not None else ""
            if " - " in title:
                t_part, p_part = title.rsplit(" - ", 1)
                title = t_part
                if not pub:
                    pub = p_part.strip()
            title = _clean(html.unescape(title))
            if not title or _BAD_TEXT_RE.search(title):
                continue
            domain = pub or urlparse(link).netloc.replace("www.", "") or "news"
            out.append({"title": title[:180], "url": link, "domain": domain[:60]})
            if len(out) >= max_items:
                break
    except Exception:
        return []
    return out


def _get_greek_news():
    found = []
    seen = set()
    for q, greek_mode in [("Ελλάδα ειδήσεις σήμερα", True), ("Greece latest news", False)]:
        for it in _rss_items(q, greek=greek_mode, max_items=6):
            key = it["title"].lower()
            if key in seen:
                continue
            if greek_mode or _GREEK_RE.search(it["title"]):
                seen.add(key)
                found.append(it)
                if len(found) >= 4:
                    return found
    return found


def _is_about_my_notes(topic):
    """True when the topic matches one of the user's own notes, so chat answers it from the galaxy."""
    try:
        nodes, _links = notes.load_graph()
        return bool(notes.search(topic, nodes, top_k=1))
    except Exception:
        return False


def matches(text):
    t = (text or "").strip()
    if _NEWS_RE.match(t):
        return True
    m = _EXPLAIN_RE.match(t)
    return bool(m) and not _is_about_my_notes(m.group(1))


def handle(ctx):
    raw = (ctx.text or "").strip()
    m_exp = _EXPLAIN_RE.match(raw)
    if m_exp:
        topic = re.sub(r"^(?:about|on|for|of)\s+", "", (m_exp.group(1) or "").strip(), flags=re.I)
        if not topic:
            return {"answer": "What would you like me to explain, sir?", "key_points": [], "sources": [], "nodes": [], "is_note_query": False}
        try:
            system = (
                "You are Jarvis, a dry, polite British butler. "
                "Explain the topic in 2 short, fast-paced sentences using simple everyday words. "
                "Never mention news scores or tournaments unless asked about news. "
                "Then on a new line write: KEY_POINTS: followed by 3 short plain-English bullet points."
            )
            reply, _ = ctx.ask(system, f"Explain {topic} simply and briefly.", web=False)
            summary, points = _parse_block(reply)
            if summary:
                return {"answer": summary, "key_points": points, "sources": [], "nodes": [], "is_note_query": False}
        except Exception as exc:
            print("[web_research] explain error:", type(exc).__name__, str(exc)[:150])

        return {
            "answer": f"{topic.capitalize()} is a structured activity or concept with clear rules and strategy, sir.",
            "key_points": [f"Core idea of {topic}", "Basic rules and goals", "Common ways people practice it"],
            "sources": [],
            "nodes": [],
            "is_note_query": False,
        }

    m_news = _NEWS_RE.match(raw)
    topic = re.sub(r"^(?:about|on|for|of|in)\s+", "", (m_news.group(1) if m_news else "").strip(), flags=re.I)
    is_greek = bool(_GREEK_RE.search(raw) or _GREEK_RE.search(topic))

    if is_greek:
        items = _get_greek_news()
        label = "latest Greek news"
    else:
        q_topic = topic or "world news"
        items = _rss_items(f"{q_topic} latest news", greek=False, max_items=4)
        label = q_topic

    headlines = [it["title"] for it in items[:4]]
    sources = [{"title": it["title"], "url": it["url"], "domain": it["domain"]} for it in items[:4]]

    if headlines:
        try:
            extra = "Translate or summarize any Greek items into simple English." if is_greek else ""
            system = (
                "You are Jarvis, a dry, polite British butler. "
                "Summarize ONLY the provided headlines in 2 short, fast-paced sentences using simple everyday words. "
                "Never mention URLs or say you lack web access. "
                f"{extra} "
                "Then on a new line write: KEY_POINTS: followed by 3 short plain-English bullet points."
            )
            prompt = f"Summarize the latest {label} from these headlines:\n" + "\n".join(f"- {h}" for h in headlines)
            reply, _ = ctx.ask(system, prompt, web=False)
            summary, points = _parse_block(reply)
            if summary and not _BAD_TEXT_RE.search(summary):
                return {"answer": summary, "key_points": points or headlines, "sources": sources, "nodes": [], "is_note_query": False}
        except Exception as exc:
            print("[web_research] news error:", type(exc).__name__, str(exc)[:150])

        first = headlines[0].rstrip(".")
        second = headlines[1].rstrip(".") if len(headlines) > 1 else ""
        spoken = f"{first}." + (f" Also, {second[0].lower() + second[1:]}." if len(second) > 2 else "")
        return {"answer": _clean(spoken)[:250], "key_points": headlines, "sources": sources, "nodes": [], "is_note_query": False}

    return {
        "answer": f"No fresh updates found on {label} right now, sir.",
        "key_points": [],
        "sources": [],
        "nodes": [],
        "is_note_query": False,
    }
