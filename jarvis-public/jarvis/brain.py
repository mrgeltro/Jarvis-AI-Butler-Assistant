"""The brain: turns natural speech into a command the skills understand."""
import json
import re

from . import gemini, local_llm, persona

_FAST = [
    (r"(?:(?:can|could) you |please )*(?:open|show|bring up|pull up|launch|load)(?: me)?(?: up)? (?:(?:the|a|my|your) )?(?:google |world )?(?:maps?|globe)(?: for me| please)*", "open map"),
    (r"(?:(?:can|could) you |please )*(?:close|hide|exit|shut)(?: down)? (?:(?:the|my|your) )?(?:google |world )?(?:maps?|globe)(?: please)?", "close map"),
    (r"(pause|pause the music|stop the music)", "pause"),
    (r"(next|skip|next song|next track|skip this song)", "next song"),
    (r"(volume up|louder|turn it up)", "volume up"),
    (r"(volume down|quieter|turn it down)", "volume down"),
]
_GREETING = r"(hello|hi|hey|thanks|thank you|good night)( jarvis)?"
_ALLOWED = ("set a timer", "cancel the timer", "pause the timer", "resume the timer", "add ", "delete ", "tick off ", "close my list", "clear my list", "play", "pause", "next song", "volume up", "volume down", "set volume to ", "open ", "close map", "research about ",
            "open research panel", "check email", "check calendar", "what needs me", "check research status", "summarise research on ")

_PROMPT = """You decide what Jarvis does with the user's latest message. Use the conversation to resolve
words like yes, no, that, it, another one, something else.

Reply with ONLY one JSON object: {"command": "...", "say": "..."}

Commands you may use, written exactly in these forms:
play <song>
play <song> by <artist>
play playlist <mood or genre>
play album <name> by <artist>
play            (resume)
pause
next song
volume up
volume down
set volume to <number>
open <app or website>
research about <topic>
open research panel
stop research
delete research on <topic>
check research status
summarise research on <topic>
check email
check calendar
check calendar tomorrow
what needs me
add <item> to my list
delete <item> from my list
tick off <item>
open my list
close my list
set a timer for <number> minutes
cancel the timer
pause the timer
resume the timer
PASS            (questions, facts, news, notes, maps, property, anything else)

Rules:
- If the user wants one of these actions, in any wording, set command and leave say empty.
- A vague music wish becomes play playlist <fitting genre>.
- If you offered something and the user agrees, output the command for it.
- If it is unclear, or the user declines, or asks what you can do, leave command empty and put a short reply in say.
- In say, never claim an action was done, and never deny that you can use Spotify or research.
- You can: play music on Spotify, change volume, run deep research, answer questions, search the web, use notes.
- You can open apps and websites on this PC.
- You have your own built-in world map. For any map or globe request use exactly: open map, or close map. Never open Google Maps.
- You can read Gmail and Google Calendar, but cannot send mail or add events.
"""


def _stop_research():
    from . import research
    running = [j for j in research.list_jobs() if j.get("status") in ("pending", "running")]
    for job in running:
        research.delete_job(job["id"])
    return {"say": "Research stopped, sir." if running else "No research is running, sir."}

def _library(text, history):
    from . import research
    try:
        jobs = [j for j in research.list_jobs() if j.get("status") == "completed" and j.get("summary")]
    except Exception as err:
        print("[brain] research library failed: %s" % err, flush=True)
        return ""
    if not jobs:
        return "\nSaved research: none."
    words = set(re.findall(r"[a-z]{4,}", (text + " " + str(history[-4:])).lower()))
    def score(j):
        return sum(5 for w in words if w in j["topic"].lower()) + sum(1 for w in words if w in j["summary"].lower())
    out = "\nSaved research topics: " + "; ".join(j["topic"] for j in jobs)
    for j in sorted(jobs, key=score, reverse=True)[:2]:
        out += "\n\nReport on %s:\n%s" % (j["topic"], j["summary"][:5000])
    out += "\n\nFor questions about saved research, leave command empty and answer briefly in say, using only these reports."
    return out
def _delete_research(query):
    from . import research
    skip = {"the", "my", "a", "on", "about", "of", "research", "report", "please", "one", "for", "me"}
    words = [w.rstrip("s") for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in skip]
    jobs = research.list_jobs()
    found = [j for j in jobs if words and all(w in j["topic"].lower() for w in words)]
    if len(found) == 1:
        research.delete_job(found[0]["id"])
        return {"say": "Deleted the research on %s, sir." % found[0]["topic"]}
    names = "; ".join(j["topic"] for j in (found or jobs)[:5])
    if not names:
        return {"say": "There is no saved research, sir."}
    return {"say": "Which one shall I delete, sir? I have: %s." % names}

def decide(text, history, cfg):
    """Return {"command": ...}, {"say": ...}, or None to use the normal skills."""
    plain = re.sub(r"[.!?,]+$", "", text.strip().lower())
    plain = re.sub(r"^(hey |ok |okay )?jarvis[, ]+", "", plain)
    if re.fullmatch(r"(stop|cancel|end) (the |my )?research", plain):
        return _stop_research()
    wish = re.fullmatch(r"(?:(?:can|could) you |please )*(?:delete|remove|get rid of) (.*\bresearch\b.*)", plain)
    if wish:
        return _delete_research(wish.group(1))
    from .skills import todo
    if todo.matches(text):
        return {"command": text}
    from .skills import timer
    if timer.matches(text):
        return {"command": text}
    for pattern, command in _FAST:
        if re.fullmatch(pattern, plain):
            return {"command": command}
    if re.fullmatch(_GREETING, plain):
        return {"command": text}
    system = persona.character(cfg) + "\n\n" + _PROMPT
    system += _library(text, history)
    try:
        if (cfg.get("llm") or {}).get("provider") == "ollama":
            reply, _model = local_llm.ask(cfg, system, history, text, max_tokens=300)
        else:
            reply, _model = gemini.ask(cfg, system, history, text, web=False, max_tokens=600)
        data = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
        command = str(data.get("command") or "").strip()
        say = str(data.get("say") or "").strip()
    except Exception as err:
        print("[brain] failed: %s: %s" % (type(err).__name__, err), flush=True)
        return None
    print("[brain] command=%r say=%r" % (command, say), flush=True)
    if command.lower().startswith("delete research on "):
        return _delete_research(command[19:])
    if command.lower() == "stop research":
        return _stop_research()
    if command.lower().startswith(_ALLOWED):
        return {"command": command}
    if say and command.upper() != "PASS":
        return {"say": say}
    return None
