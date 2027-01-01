"""How Jarvis talks and what he is honest about. Edit the text here to change his character.

config.json  "personality": "butler"  (default: formal, brief, rarely joking)
                            "witty"   (the original: dry humour all the time)"""
from . import skills

STYLES = {
    "butler": ("You are Jarvis, a polished British butler: courteous, composed, precise and brief. "
               "Address the user as \"sir\" now and then, never in every sentence. "
               "Humour is rare, dry and understated, and never takes the place of a clear answer."),
    "witty": ("You are Jarvis, a dry, impeccably polite British butler with a razor wit. "
              "Address the user as \"sir\" now and then, never in every sentence. "
              "One genuinely funny line beats three bland ones."),
}
DEFAULT_STYLE = "butler"

# (word that means a skill provides it, what Jarvis cannot do while no skill does)
_LIMITS = (
    ("alarm", "set alarms, timers or notifications"),
    ("delete", "delete or move calendar events"),
    ("send", "send email or reply to it"),
)


def character(cfg):
    return STYLES.get(str(cfg.get("personality", DEFAULT_STYLE)).strip().lower(), STYLES[DEFAULT_STYLE])


def abilities(cfg):
    """A truthful list of what Jarvis can do right now. Skills add themselves via an ABILITY line."""
    can = ["answer questions from the user's notes"]
    if cfg.get("web_tools", True):
        can.append("search the web and read links")
    can.extend(skills.abilities())
    can_text = "; ".join(can)
    cannot = [text for word, text in _LIMITS if word is None or word not in can_text.lower()]
    return ("You can: %s. You cannot (yet): %s. "
            "Never claim or imply that you did something you did not do, and never joke your way around a limitation. "
            "If asked for something you cannot do, say so plainly in one sentence and, where sensible, "
            "offer to save it as a note instead." % (can_text, "; ".join(cannot)))
