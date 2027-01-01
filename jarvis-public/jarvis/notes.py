"""Your notes: loading the graph, finding relevant notes, saving new captures."""
import json
import math
import os
import re
import shutil
import tempfile
import threading
import time
from collections import Counter, namedtuple

from . import settings

Hit = namedtuple("Hit", "node score in_title")


class GraphError(Exception):
    """graph-data.js is missing or damaged. The message is safe to say out loud."""


_lock = threading.RLock()
_cache = {"key": None, "nodes": [], "links": []}
_backup_seq = [0]
_GRAPH_RE = re.compile(r"const\s+GRAPH\s*=\s*(\{.*\})\s*;?\s*$", re.DOTALL)

MIN_SCORE = 1.0        # below this, nothing is considered relevant
RELATIVE_CUTOFF = 0.3  # keep notes scoring at least this fraction of the best one

STOPWORDS = frozenset("""
a about above after again all also am an and any are as at be because been before being but by can could did do
does doing down for from get got had has have having he her here hers him his how i if in into is it its just
like me more most my no nor not now of off on once only or other our ours out over own same she should so some
such than that the their theirs them then there these they this those through to too under until up very was
we were what when where which while who whom why will with would you your yours
tell say says said show give find know need want really much many please hey hello hi thanks thank jarvis sir
note notes remember first second third one ones thing things something anything whats hows
""".split())


def load_graph(strict=False):
    """Return (nodes, links). Treat the dicts as read-only; change the graph with add_capture()."""
    path = settings.GRAPH_JS
    with _lock:
        try:
            st = path.stat()
        except OSError:
            if strict:
                raise GraphError("graph-data.js is missing. Run python3 build.py first.")
            return [], []
        key = (str(path), st.st_mtime_ns, st.st_size)
        if _cache["key"] != key:
            try:
                data = json.loads(_GRAPH_RE.search(path.read_text(encoding="utf-8")).group(1))
                nodes, links = data.get("nodes", []), data.get("links", [])
            except Exception:
                if strict:
                    raise GraphError("graph-data.js looks damaged. Run python3 build.py; older copies are in backups.")
                print("WARNING: could not read graph-data.js")
                return [], []
            _cache.update(key=key, nodes=nodes, links=links)
        return list(_cache["nodes"]), list(_cache["links"])


def _backup_graph():
    src = settings.GRAPH_JS
    if not src.exists():
        return
    try:
        settings.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        _backup_seq[0] += 1
        stamp = "%s-%04d" % (time.strftime("%Y%m%d-%H%M%S"), _backup_seq[0] % 10000)
        shutil.copy2(str(src), str(settings.BACKUP_DIR / ("graph-data-%s.js" % stamp)))
        keep = int(settings.load_config().get("graph_backups_to_keep", 20))
        if keep > 0:
            for old in sorted(settings.BACKUP_DIR.glob("graph-data-*.js"))[:-keep]:
                old.unlink()
    except OSError as err:
        print("WARNING: graph backup failed: %s" % err)


def save_graph(nodes, links):
    """Write graph-data.js atomically (temp file, then rename) after taking a backup."""
    path = settings.GRAPH_JS
    with _lock:
        _backup_graph()
        payload = "const GRAPH = %s;\n" % json.dumps({"nodes": nodes, "links": links}, indent=2)
        fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".graph-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
            os.chmod(tmp, 0o644)
            os.replace(tmp, str(path))
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
        _cache["key"] = None


# ----------------------------------------------------------------------------- searching

def tokenize(text):
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def _stem(tok):
    if len(tok) > 4 and tok.endswith("ies"):
        return tok[:-3] + "y"
    if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
        return tok[:-1]
    return tok


def significant_terms(text):
    """Meaningful words of a sentence: no filler words, plurals folded."""
    return [_stem(t) for t in tokenize(text) if t not in STOPWORDS and len(t) > 1]


def search(query, nodes, top_k=6):
    """Rank notes by relevance to a question. Returns a list of Hit, best first.
    Returns [] when nothing is genuinely relevant (small talk, general questions)."""
    q_terms = list(dict.fromkeys(significant_terms(query)))
    if not q_terms or not nodes:
        return []
    docs = []
    df = Counter()
    for node in nodes:
        title = Counter(_stem(t) for t in tokenize("%s %s" % (node.get("title", ""), node.get("label", ""))))
        body = Counter(_stem(t) for t in tokenize("%s %s" % (node.get("group", ""), node.get("excerpt", ""))))
        docs.append((node, title, body))
        df.update(set(title) | set(body))
    n = float(len(nodes))
    scored = []
    for node, title, body in docs:
        score, in_title = 0.0, False
        for t in q_terms:
            if not df[t]:
                continue
            idf = math.log(1.0 + n / df[t])
            if t in title:
                score += 3.0 * idf
                in_title = True
            if t in body:
                score += idf * (1.0 + math.log(body[t]))
        if score > 0:
            scored.append(Hit(node, score, in_title))
    if not scored:
        return []
    scored.sort(key=lambda h: (-h.score, h.node.get("id", 0)))
    best = scored[0].score
    if best < MIN_SCORE:
        return []
    return [h for h in scored if h.score >= best * RELATIVE_CUTOFF][:top_k]


# ----------------------------------------------------------------------------- capturing

def make_title(text):
    words = re.findall(r"[A-Za-z0-9]+", text or "")
    chosen = words[:5] if words else ["Captured", "Note"]
    return " ".join(w.capitalize() for w in chosen), "-".join(w.lower() for w in chosen)


def add_capture(body):
    """Save a new note under notes/captures/, add it to the graph, link it to its closest note.
    Returns (node, related_id_or_None). Raises GraphError if the graph file is missing or damaged."""
    body = (body or "").strip()
    title, slug = make_title(body)
    with _lock:
        nodes, links = load_graph(strict=True)
        taken = set((n.get("title") or "").lower() for n in nodes)
        hits = search(body, nodes, top_k=1)
        related = hits[0].node if hits else None

        text = "# %s\n\n%s\n" % (title, body)
        if related:
            text += "\nRelated: [[%s]]\n" % related.get("title", related.get("label", ""))

        settings.CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
        stem, counter = slug, 2
        while True:
            if stem.lower() not in taken:
                try:
                    with open(str(settings.CAPTURES_DIR / ("%s.md" % stem)), "x", encoding="utf-8") as f:
                        f.write(text)
                    break
                except FileExistsError:
                    pass
            stem = "%s-%d" % (slug, counter)
            counter += 1

        ids = [n.get("id") for n in nodes if isinstance(n.get("id"), int)]
        new_node = {
            "id": (max(ids) + 1) if ids else 0,
            "label": stem.replace("-", " "),
            "title": stem,
            "group": "captures",
            "excerpt": re.sub(r"\s+", " ", text).strip()[:700],
        }
        nodes.append(new_node)
        related_id = related.get("id") if related else None
        if related_id is not None:
            links.append({"source": related_id, "target": new_node["id"]})
        save_graph(nodes, links)
        return new_node, related_id
