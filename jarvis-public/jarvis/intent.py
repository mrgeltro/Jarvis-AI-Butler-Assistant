"""Natural Language Understanding layer for Jarvis.

Translates natural language input into canonical commands with extracted slots.
Rule-based matching first, optional Gemini fallback if config flag intent.use_gemini_fallback is true.
"""
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional

# Configure logging
logger = logging.getLogger("jarvis.intent")
logger.setLevel(logging.DEBUG)


@dataclass
class IntentResult:
    """Result of intent classification."""
    name: str
    slots: dict = field(default_factory=dict)
    via: str = "rule"  # "rule", "gemini", "none"
    confidence: float = 1.0


# =============================================================================
# TEXT NORMALIZATION
# =============================================================================

_FILLER_WORDS = {
    "jarvis", "hey", "hi", "ok", "okay", "yo", "please", "can you",
    "could you", "would you", "will you", "do you", "i want", "i would like",
    "i need", "i'd like", "i would love", "kindly", "if you would", "if you could",
    "go ahead and", "just", "actually", "basically", "literally", "simply",
    "ok so", "right so", "well", "so", "now", "then", "uh", "um", "er", "ah"
}

_FILLER_REGEX = re.compile(
    r"^(?:" + "|".join(re.escape(w) for w in sorted(_FILLER_WORDS, key=len, reverse=True)) + r")\b[\s,]*",
    re.IGNORECASE
)

_TRAILING_FILLER_REGEX = re.compile(
    r"[\s,]*\b(?:" + "|".join(re.escape(w) for w in sorted(_FILLER_WORDS, key=len, reverse=True)) + r")\b[\s,.!?]*$",
    re.IGNORECASE
)

_MULTI_SPACE = re.compile(r"\s+")


def _extract_keyword_title(text: str, keyword: str) -> Optional[str]:
    """Extract title after a keyword like "album" or "ep".
    e.g. 'play album "dark side of the moon"' -> "dark side of the moon"."""
    if not text:
        return None
    m = re.search(
        r'\b' + re.escape(keyword) + r'\s+(?:"(?P<q>[^"]+)"|\'(?P<s>[^\']+)\'|(?P<u>.+)$)',
        text,
        re.IGNORECASE
    )
    if not m:
        return None
    title = m.group("q") or m.group("s") or m.group("u")
    title = title.strip(" ,.-") if title else None
    return title or None


def normalize(text: str) -> str:
    """Normalize input text: lowercase, remove filler words, collapse whitespace.
    Iteratively strips trailing then leading filler words; never empties the string.
    If stripping would produce "", returns the lowercased original (so "hey jarvis" survives)."""
    if not text:
        return ""
    original = text.strip().lower()
    t = original

    # First pass: strip trailing filler words (once)
    t = _TRAILING_FILLER_REGEX.sub("", t)
    t = _MULTI_SPACE.sub(" ", t).strip()

    # Then iteratively strip leading filler words (longest first) until no change
    while True:
        before = t
        t = _FILLER_REGEX.sub("", t)
        t = _MULTI_SPACE.sub(" ", t).strip()
        if t == before:
            break

    # If result would be empty, return the lowercased original so patterns like greeting can match
    if not t:
        return original
    return t


# =============================================================================
# SYNONYM TABLES
# =============================================================================

VERB_SYNONYMS = {
    "check": ["check", "look at", "see", "view", "show", "display", "get", "read", "what is", "what's", "how is", "how's"],
    "play": ["play", "put on", "start", "listen to", "hear", "queue"],
    "open": ["open", "open up", "launch", "show", "bring up", "pull up", "go to"],
    "close": ["close", "shut", "hide", "minimize", "dismiss", "turn off"],
    "add": ["add", "schedule", "create", "make", "set up", "book"],
    "resume": ["resume", "continue", "unpause", "keep going", "go on"],
    "pause": ["pause", "stop", "halt", "freeze", "hold"],
    "next": ["next", "skip", "forward", "skip forward", "next track", "next song"],
    "research": ["research", "investigate", "look into", "study", "explore", "deep dive", "deep research"],
    "remember": ["remember", "remind me", "note that", "note down", "write down", "save", "record", "capture", "don't forget"],
    "explain": ["explain", "teach", "tell me about", "what is", "how does", "describe", "define"],
    "analyze": ["analyze", "analyse", "evaluate", "assess", "review", "screen", "score"],
}

# Build reverse lookup: verb phrase -> canonical verb (first-declaration-wins via setdefault)
_VERB_TO_CANONICAL = {}
for canon, synonyms in VERB_SYNONYMS.items():
    for syn in synonyms:
        _VERB_TO_CANONICAL.setdefault(syn, canon)


def canonicalize_verb(text: str) -> str:
    """Replace verb synonyms with canonical form.
    Special-case "put": if followed by a music-ish object (music/song/track/playlist/album/ep)
    it maps to "play", otherwise to "add" (for "put meeting at 3pm")."""
    # First handle "put" specially before general synonym replacement
    # Match "put" followed by music-related words
    put_music_pattern = re.compile(r"\bput\s+(?:on\s+)?(?:music|song|track|playlist|album|ep)\b", re.IGNORECASE)
    if put_music_pattern.search(text):
        return put_music_pattern.sub("play", text, count=1)
    # "put" with a non-music object maps to "add" (e.g. "put meeting at 3pm")
    put_pattern = re.compile(r"^\s*put\b", re.IGNORECASE)
    if put_pattern.search(text):
        return put_pattern.sub("add", text, count=1)

    # General synonym replacement (longest phrases first)
    for syn in sorted(_VERB_TO_CANONICAL.keys(), key=len, reverse=True):
        pattern = re.compile(r"\b" + re.escape(syn) + r"\b", re.IGNORECASE)
        if pattern.search(text):
            return pattern.sub(_VERB_TO_CANONICAL[syn], text, count=1)
    return text


# =============================================================================
# SLOT EXTRACTION PATTERNS
# =============================================================================

# Day patterns
_DAY_PATTERNS = {
    "today": ["today", "tonight"],
    "tomorrow": ["tomorrow", "tmrw"],
    "monday": ["monday", "mon"],
    "tuesday": ["tuesday", "tue", "tues"],
    "wednesday": ["wednesday", "wed"],
    "thursday": ["thursday", "thu", "thur", "thurs"],
    "friday": ["friday", "fri"],
    "saturday": ["saturday", "sat"],
    "sunday": ["sunday", "sun"],
}

_DAY_REGEX = re.compile(
    r"\b(" + "|".join(
        v for vals in _DAY_PATTERNS.values() for v in vals
    ) + r")\b",
    re.IGNORECASE
)

# Time patterns
_TIME_REGEX = re.compile(
    r"\b(?:at\s+)?(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<ampm>am|pm|a\.?m\.?|p\.?m\.?)?\b",
    re.IGNORECASE
)
_NOON_REGEX = re.compile(r"\b(noon|midnight)\b", re.IGNORECASE)

# Artist/title patterns for "play TITLE by ARTIST" (quoted or unquoted)
# Title is greedy up to the last " by ", artist is what follows
_ARTIST_TITLE_REGEX = re.compile(
    r'^play\s+(?P<title>.+?)\s+by\s+(?P<artist>.+)$',
    re.IGNORECASE
)

# Playlist name - handles "playlist NAME", "mix NAME", "queue NAME", and "my NAME playlist"
_PLAYLIST_REGEX = re.compile(
    r'\b(?:playlist|mix|queue)\s+(?:"(?P<name_quoted>[^"]+)"|\'(?P<name_single>[^\']+)\'|(?P<name_unquoted>\S+(?:\s+\S+)*))',
    re.IGNORECASE
)
_MY_PLAYLIST_REGEX = re.compile(
    r'\bmy\s+(?:"(?P<name_quoted>[^"]+)"|\'(?P<name_single>[^\']+)\'|(?P<name_unquoted>\S+(?:\s+\S+)*))\s+playlist\b',
    re.IGNORECASE
)

# Research topic
_TOPIC_REGEX = re.compile(
    r'\b(?:about|on|for|into)\s+(?P<topic>.+?)(?:\s+(?:and|then|,|\.|$)|$)',
    re.IGNORECASE
)

# Calendar event title
_EVENT_TITLE_REGEX = re.compile(
    r'\b(?:add|put|schedule|create)\s+(?P<title>.+?)(?:\s+(?:at|on|for|to|in)\b|$)',
    re.IGNORECASE
)

# Duration
_DURATION_REGEX = re.compile(
    r'\bfor\s+(?P<value>\d{1,3})\s*(?P<unit>minutes?|mins?|hours?|hrs?)\b',
    re.IGNORECASE
)


def extract_day(text: str) -> Optional[str]:
    """Extract day reference from text."""
    m = _DAY_REGEX.search(text)
    if not m:
        return None
    word = m.group(1).lower()
    for canon, variants in _DAY_PATTERNS.items():
        if word in variants:
            return canon
    return None


def extract_time(text: str) -> Optional[dict]:
    """Extract time from text, returns dict with hour, minute, ampm."""
    m = _TIME_REGEX.search(text)
    if m:
        hour = int(m.group("hour"))
        minute = int(m.group("minute") or 0)
        ampm = (m.group("ampm") or "").lower().replace(".", "")
        # Normalize 12-hour format
        if ampm.startswith("p") and hour < 12:
            hour += 12
        elif ampm.startswith("a") and hour == 12:
            hour = 0
        elif not ampm and hour <= 6:
            # Assume PM for times like "3" without am/pm (common in voice)
            hour += 12
        return {"hour": hour, "minute": minute}

    m = _NOON_REGEX.search(text)
    if m:
        return {"hour": 12 if m.group(1).lower() == "noon" else 0, "minute": 0}

    return None


def extract_duration(text: str) -> Optional[int]:
    """Extract duration in minutes."""
    m = _DURATION_REGEX.search(text)
    if m:
        value = int(m.group("value"))
        unit = m.group("unit").lower()
        if unit.startswith("h"):
            return value * 60
        return value
    return None


def extract_artist_title(text: str) -> tuple[Optional[str], Optional[str]]:
    """Extract artist and title from play command.
    Expects format: "play TITLE by ARTIST" (quoted or unquoted)."""
    m = _ARTIST_TITLE_REGEX.search(text)
    if m:
        artist = m.group("artist")
        title = m.group("title")
        if artist:
            artist = artist.strip(" ,.-'\"")
        if title:
            title = title.strip(" ,.-'\"")
        return artist, title
    return None, None


def extract_playlist(text: str) -> Optional[str]:
    """Extract playlist name."""
    # Try "my X playlist" pattern first
    m = _MY_PLAYLIST_REGEX.search(text)
    if m:
        name = m.group("name_quoted") or m.group("name_single") or m.group("name_unquoted")
        return name.strip(" ,.-") if name else None
    # Fall back to "playlist X" pattern
    m = _PLAYLIST_REGEX.search(text)
    if m:
        name = m.group("name_quoted") or m.group("name_single") or m.group("name_unquoted")
        return name.strip(" ,.-") if name else None
    return None


def extract_topic(text: str) -> Optional[str]:
    """Extract research topic."""
    m = _TOPIC_REGEX.search(text)
    if m:
        topic = m.group("topic")
        # Clean up trailing conjunctions
        topic = re.sub(r"\s+(?:and|then|,)\s*$", "", topic, flags=re.IGNORECASE)
        return topic.strip(" ,.-")
    return None


def extract_event_title(text: str) -> Optional[str]:
    """Extract event title from calendar add command."""
    m = _EVENT_TITLE_REGEX.search(text)
    if m:
        title = m.group("title")
        # Remove trailing prepositions
        title = re.sub(r"\s+(?:at|on|for|to|in|by|from)$", "", title, flags=re.IGNORECASE)
        return title.strip(" ,.-")
    return None


# =============================================================================
# FALSE TRIGGER GUARDS
# =============================================================================

# Words that must NOT start an intent alone (require a verb before them)
_FALSE_TRIGGER_PREFIXES = {
    "for", "about", "from", "to", "send", "reply", "write", "delete", "search",
    "find", "look", "get", "make", "create", "update", "remove", "cancel"
}

# Phrases that are definitely false triggers
_FALSE_TRIGGER_PHRASES = [
    r"^for\s+\w+",           # "for john"
    r"^about\s+\w+",         # "about the meeting"
    r"^from\s+\w+",          # "from mom"
    r"^to\s+\w+",            # "to the store"
    r"^send\s+\w+",          # "send email"
    r"^reply\s+\w+",         # "reply to"
    r"^write\s+\w+",         # "write a note"
    r"^delete\s+\w+",        # "delete that"
    r"^search\s+\w+",        # "search google"
    r"^find\s+\w+",          # "find my keys"
    r"^get\s+\w+",           # "get milk"
    r"^make\s+\w+",          # "make a call"
    r"^create\s+\w+",        # "create event"
    r"^update\s+\w+",        # "update the file"
    r"^remove\s+\w+",        # "remove that"
    r"^cancel\s+\w+",        # "cancel it"
]


def is_false_trigger(text: str) -> bool:
    """Check if text is a false trigger that should not match any intent."""
    normalized = normalize(text)
    words = normalized.split()
    if not words:
        return True

    # Check if first meaningful word is a false trigger prefix
    first_word = words[0]
    if first_word in _FALSE_TRIGGER_PREFIXES:
        # Allow if it's a known verb synonym
        if first_word not in _VERB_TO_CANONICAL:
            return True

    # Check false trigger phrases
    for pattern in _FALSE_TRIGGER_PHRASES:
        if re.match(pattern, normalized, re.IGNORECASE):
            return True

    return False


# =============================================================================
# INTENT DEFINITIONS
# =============================================================================

INTENTS = [
    {
        "name": "check_calendar",
        "patterns": [
            r"^check\s+(?:my\s+)?(?:calendar|schedule|agenda|appointments?)\b",
            r"^what(?:'s| is)\s+(?:on\s+)?(?:my\s+)?(?:calendar|schedule|agenda)\b",
            r"^show\s+(?:my\s+)?(?:calendar|schedule|agenda)\b",
            r"^do\s+i\s+have\s+(?:any\s+)?(?:meetings?|appointments?|events?)\b",
            r"^any\s+(?:meetings?|appointments?|events?)\b",
        ],
        "slots": ["day"],
        "slot_extractors": {"day": extract_day},
    },
    {
        "name": "check_email",
        "patterns": [
            r"^check\s+(?:my\s+)?(?:email|mail|inbox|messages?)\b",
            r"^show\s+(?:my\s+)?(?:email|mail|inbox|messages?)\b",
            r"^any\s+(?:new\s+)?(?:emails?|mails?|messages?)\b",
            r"^do\s+i\s+have\s+(?:any\s+)?(?:new\s+)?(?:emails?|mails?|messages?)\b",
            r"^read\s+(?:my\s+)?(?:email|mail|messages?)\b",
            r"^anything\s+(?:new\s+)?(?:from|in)\s+(?:my\s+)?(?:e-?mails?|mail|inbox)\b",
            r"^what\s+needs\s+me\b",
        ],
        "slots": ["day"],
        "slot_extractors": {"day": extract_day},
    },
    {
        "name": "morning_briefing",
        "patterns": [
            r"^morning\s+briefing\b",
            r"^briefing\s+(?:for\s+)?(?:today|this\s+morning)\b",
            r"^give\s+me\s+(?:the\s+)?(?:morning\s+)?briefing\b",
            r"^what(?:'s| is)\s+(?:the\s+)?(?:morning\s+)?briefing\b",
            r"^daily\s+briefing\b",
            r"^start\s+(?:my\s+)?day\b",
            r"^good\s+morning\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "add_calendar_event",
        "patterns": [
            r"^add\s+.+\s+(?:at|on|for)\b",
            r"^put\s+.+\s+(?:at|on|for)\b",
            r"^schedule\s+.+\s+(?:at|on|for)\b",
            r"^create\s+.+\s+(?:at|on|for)\b",
            r"^book\s+.+\s+(?:at|on|for)\b",
        ],
        "slots": ["title", "day", "time", "duration"],
        "slot_extractors": {
            "title": extract_event_title,
            "day": extract_day,
            "time": extract_time,
            "duration": extract_duration,
        },
    },
    {
        "name": "play_track",
        "patterns": [
            r'^play\s+(?:"(?:[^"]+)"|\'(?:[^\']+)\')\s+by\s+\S+',
            r"^play\s+\S+\s+by\s+\S+",
            r'^put\s+on\s+(?:"(?:[^"]+)"|\'(?:[^\']+)\')\s+by\s+\S+',
        ],
        "slots": ["artist", "title"],
        "slot_extractors": {"artist": lambda t: extract_artist_title(t)[0], "title": lambda t: extract_artist_title(t)[1]},
    },
    {
        "name": "play_album",
        "patterns": [
            r'^play\s+album\s+(?:"(?:[^"]+)"|\'(?:[^\']+)\'|\S+(?:\s+\S+)*)',
            r'^put\s+on\s+album\s+(?:"(?:[^"]+)"|\'(?:[^\']+)\'|\S+(?:\s+\S+)*)',
        ],
        "slots": ["title"],
        "slot_extractors": {"title": lambda t: _extract_keyword_title(t, "album")},
    },
    {
        "name": "play_ep",
        "patterns": [
            r'^play\s+ep\s+(?:"(?:[^"]+)"|\'(?:[^\']+)\'|\S+(?:\s+\S+)*)',
            r'^put\s+on\s+ep\s+(?:"(?:[^"]+)"|\'(?:[^\']+)\'|\S+(?:\s+\S+)*)',
        ],
        "slots": ["title"],
        "slot_extractors": {"title": lambda t: _extract_keyword_title(t, "ep")},
    },
    {
        "name": "play_playlist",
        "patterns": [
            r'^play\s+playlist\s+(?:"(?:[^"]+)"|\'(?:[^\']+)\'|\S+(?:\s+\S+)*)',
            r'^play\s+my\s+(?:"(?:[^"]+)"|\'(?:[^\']+)\'|\S+(?:\s+\S+)*)\s+playlist',
            r'^put\s+on\s+playlist\s+(?:"(?:[^"]+)"|\'(?:[^\']+)\'|\S+(?:\s+\S+)*)',
        ],
        "slots": ["playlist"],
        "slot_extractors": {"playlist": extract_playlist},
    },
    {
        "name": "resume_music",
        "patterns": [
            r"^resume\b",
            r"^continue\s+(?:playing|music|the\s+music)\b",
            r"^unpause\b",
            r"^keep\s+(?:playing|going)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "pause_music",
        "patterns": [
            r"^pause\b",
            r"^stop\s+(?:playing|music|the\s+music)\b",
            r"^halt\b",
            r"^freeze\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "next_track",
        "patterns": [
            r"^next\b",
            r"^skip\b",
            r"^forward\b",
            r"^next\s+(?:track|song)\b",
            r"^skip\s+(?:track|song|forward)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "open_map",
        "patterns": [
            r"^open\s+(?:map|maps|world\s+map)\b",
            r"^show\s+(?:map|maps|world\s+map)\b",
            r"^launch\s+(?:map|maps|world\s+map)\b",
            r"^bring\s+up\s+(?:map|maps|world\s+map)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "close_map",
        "patterns": [
            r"^close\s+(?:map|maps|world\s+map)\b",
            r"^hide\s+(?:map|maps|world\s+map)\b",
            r"^minimize\s+(?:map|maps|world\s+map)\b",
            r"^dismiss\s+(?:map|maps|world\s+map)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "open_research",
        "patterns": [
            r"^open\s+(?:the\s+)?(?:research|research\s+tab|research\s+panel|deep\s+research)\b",
            r"^show\s+(?:me\s+)?(?:the\s+)?(?:research|research\s+tab|research\s+panel|deep\s+research)\b",
            r"^launch\s+(?:the\s+)?(?:research|research\s+tab|research\s+panel|deep\s+research)\b",
            r"^bring\s+up\s+(?:the\s+)?(?:research|research\s+tab|research\s+panel|deep\s+research)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "research_start",
        "patterns": [
            r"^research\s+(?:about|on|into)\s+\S+",
            r"^deep\s+research\s+(?:about|on|into)\s+\S+",
            r"^investigate\s+\S+",
            r"^look\s+into\s+\S+",
            r"^study\s+\S+",
        ],
        "slots": ["topic"],
        "slot_extractors": {"topic": extract_topic},
    },
    {
        "name": "research_cancel",
        "patterns": [
            r"^cancel\s+(?:research|the\s+research)\b",
            r"^stop\s+(?:research|the\s+research)\b",
            r"^abort\s+(?:research|the\s+research)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "research_status",
        "patterns": [
            r"^(?:check|show)\s+(?:research\s+)?status\b",
            r"^is\s+(?:my\s+)?research\s+done\b",
            r"^how(?:'s| is)\s+(?:the\s+)?research\b",
            r"^research\s+progress\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "remember_note",
        "patterns": [
            r"^remember\s+(?:that\s+)?\S+",
            r"^remind\s+me\s+(?:to\s+)?\S+",
            r"^note\s+(?:that\s+)?\S+",
            r"^write\s+down\s+\S+",
            r"^save\s+\S+",
            r"^record\s+\S+",
            r"^capture\s+\S+",
            r"^don'?t\s+forget\s+\S+",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "greeting",
        "patterns": [
            r"^(?:hey|hi|hello|good\s+morning|good\s+afternoon|good\s+evening)\b",
            r"^how\s+are\s+you\b",
            r"^what(?:'s| is)\s+up\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    # Real Estate Analysis intents
    {
        "name": "analyze_property",
        "patterns": [
            r"^analyze\s+(?:a\s+|an\s+|the\s+|this\s+)?(?:property|house|apartment|real\s+estate)\b",
            r"^analyse\s+(?:a\s+|an\s+|the\s+|this\s+)?(?:property|house|apartment|real\s+estate)\b",
            r"^evaluate\s+(?:a\s+|an\s+|the\s+|this\s+)?(?:property|house|apartment|real\s+estate)\b",
            r"^assess\s+(?:a\s+|an\s+|the\s+|this\s+)?(?:property|house|apartment|real\s+estate)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "flip_analysis",
        "patterns": [
            r"^flip\s+analysis\b",
            r"^fix\s*\.?\s*flip\s+analysis\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "rental_analysis",
        "patterns": [
            r"^rental\s+analysis\b",
            r"^buy\s*\.?\s*hold\s+analysis\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "brrrr_analysis",
        "patterns": [
            r"^brrrr\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "comps_only",
        "patterns": [
            r"^comps\b",
            r"^comp\s+analysis\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "quick_score",
        "patterns": [
            r"^quick\s+(?:score|screen|evaluate)\s+(?:a\s+|the\s+|this\s+)?(?:property|deal)\b",
            r"^screen\s+(?:property|properties)\b",
            r"^score\s+(?:a\s+|the\s+|this\s+)?(?:property|deal)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    # Curriculum intents
    {
        "name": "curriculum_overview",
        "patterns": [
            r"^teach\s+me\s+real\s+estate\b",
            r"^explain\s+(?:the\s+)?(?:curriculum|syllabus|basics|fundamentals)\s+(?:of\s+)?(?:real\s+estate\s+)?(?:investing|investment)\b",
            r"^real\s+estate\s+(?:curriculum|course|basics|fundamentals)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "curriculum_70_rule",
        "patterns": [
            r"^explain\s+(?:the\s+)?(?:70%|seventy percent)\s+rule\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "curriculum_brrrr",
        "patterns": [
            r"^what\s+is\s+brrrr\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "curriculum_math",
        "patterns": [
            r"^how\s+(?:do\s+i|to)\s+calculate\s+(?:cap\s+rate|cash\s+on\s+cash|dscr|grm)\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    # Navigation intents for analysis
    {
        "name": "close_analysis",
        "patterns": [
            r"^close\s+analysis\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "minimize_analysis",
        "patterns": [
            r"^minimize\s+analysis\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
    {
        "name": "reset_analysis",
        "patterns": [
            r"^new\s+analysis\b",
        ],
        "slots": [],
        "slot_extractors": {},
    },
]


# Pre-compile patterns for performance
for intent in INTENTS:
    intent["compiled"] = [re.compile(p, re.IGNORECASE) for p in intent["patterns"]]


# =============================================================================
# RULE-BASED CLASSIFICATION
# =============================================================================

def _match_intents(text_to_match: str, raw_text: str, apply_false_trigger: bool) -> Optional[IntentResult]:
    """Helper to match INTENTS against text and extract slots from raw_text."""
    if apply_false_trigger and is_false_trigger(text_to_match):
        return None

    for intent in INTENTS:
        for pattern in intent["compiled"]:
            if pattern.search(text_to_match):
                # Extract slots from RAW original text to preserve case (e.g., "AI")
                slots = {}
                for slot_name, extractor in intent["slot_extractors"].items():
                    value = extractor(raw_text)
                    if value is not None:
                        slots[slot_name] = value

                # Format slots for logging
                slots_short = ", ".join(f"{k}={v}" for k, v in slots.items()) if slots else "none"

                logger.debug(
                    "[intent] heard=%r -> intent=%s slots=%s via=rule",
                    raw_text, intent["name"], slots_short
                )

                return IntentResult(
                    name=intent["name"],
                    slots=slots,
                    via="rule",
                    confidence=0.95
                )

    return None


def classify_rule(text: str) -> Optional[IntentResult]:
    """Classify using rule-based patterns. Returns IntentResult or None.
    Two-pass design:
      Pass 1: match INTENTS against plain normalized text (natural phrasing, no canonicalization,
              no false-trigger gate). This catches phrases like "what's on my calendar",
              "teach me real estate", "minimize analysis" before synonym rewriting breaks them.
      Pass 2: fall back to canonicalize_verb(normalized) WITH the false-trigger gate applied.
              This catches synonyms like "show my calendar" -> "check my calendar".
    """
    normalized = normalize(text)

    # Pass 1: natural phrasing on normalized text, no false-trigger gate
    result = _match_intents(normalized, text, apply_false_trigger=False)
    if result:
        return result

    # Pass 2: canonicalized text with false-trigger gate
    canonical = canonicalize_verb(normalized)
    return _match_intents(canonical, text, apply_false_trigger=True)


# =============================================================================
# GEMINI FALLBACK (optional)
# =============================================================================

_GEMINI_SYSTEM_PROMPT = """You are Jarvis's intent classifier. Classify the user's input into ONE of these intents:

INTENTS:
- check_calendar: Check calendar/schedule/appointments (slots: day)
- check_email: Check email/inbox/messages (slots: day)
- morning_briefing: Get morning briefing/daily briefing
- add_calendar_event: Add event to calendar (slots: title, day, time, duration)
- play_track: Play specific track by artist (slots: artist, title)
- play_album: Play album (slots: title)
- play_ep: Play EP (slots: title)
- play_playlist: Play playlist (slots: playlist)
- resume_music: Resume/continue music
- pause_music: Pause/stop music
- next_track: Next track/skip
- open_map: Open world map
- close_map: Close world map
- research_start: Start deep research (slots: topic)
- research_cancel: Cancel research
- research_status: Check research status
- remember_note: Remember/note/save something
- greeting: Greeting/hello
- analyze_property: Analyze property (real estate)
- flip_analysis: Fix & flip analysis
- rental_analysis: Buy & hold rental analysis
- brrrr_analysis: BRRRR analysis
- comps_only: Comps only
- quick_score: Quick property score/screen
- curriculum_overview: Real estate curriculum overview
- curriculum_70_rule: Explain 70% rule
- curriculum_brrrr: Explain BRRRR
- curriculum_math: Explain cap rate/cash on cash/DSCR/GRM
- close_analysis: Close analysis card
- minimize_analysis: Minimize analysis card
- reset_analysis: New analysis

Return JSON only: {"intent": "name", "slots": {"key": "value"}, "confidence": 0.0-1.0}
If no intent matches, return: {"intent": "none", "slots": {}, "confidence": 0.0}"""


def classify_gemini(text: str, api_key: str, model: str) -> Optional[IntentResult]:
    """Classify using Gemini fallback. Returns IntentResult or None."""
    try:
        from jarvis import gemini

        response = gemini._generate(
            api_key=api_key,
            model=model,
            system=_GEMINI_SYSTEM_PROMPT,
            contents=[{"role": "user", "parts": [{"text": text}]}],
            max_tokens=200,
            web=False
        )

        # Parse JSON response
        data = json.loads(response.strip())

        intent_name = data.get("intent", "none")
        if intent_name == "none":
            return None

        slots = data.get("slots", {})
        confidence = float(data.get("confidence", 0.7))

        slots_short = ", ".join(f"{k}={v}" for k, v in slots.items()) if slots else "none"

        logger.debug(
            "[intent] heard=%r -> intent=%s slots=%s via=gemini",
            text, intent_name, slots_short
        )

        return IntentResult(
            name=intent_name,
            slots=slots,
            via="gemini",
            confidence=confidence
        )
    except Exception as e:
        logger.debug("Gemini fallback failed: %s", e)
        return None


# =============================================================================
# MAIN CLASSIFICATION FUNCTION
# =============================================================================

def classify(text: str, cfg: dict) -> IntentResult:
    """Main classification entry point.

    Args:
        text: Raw user input
        cfg: Configuration dict (from settings.load_config())

    Returns:
        IntentResult with name, slots, via, confidence
    """
    if not text or not text.strip():
        return IntentResult(name="none", slots={}, via="none", confidence=0.0)

    # Try rule-based first
    result = classify_rule(text)
    if result:
        return result

    # Check if Gemini fallback is enabled
    use_gemini = cfg.get("intent", {}).get("use_gemini_fallback", False)
    if use_gemini:
        api_key = cfg.get("api_key", "")
        model = cfg.get("model", "gemini-3.5-flash-lite")
        if api_key:
            result = classify_gemini(text, api_key, model)
            if result:
                return result

    # No match
    logger.debug("[intent] heard=%r -> intent=none slots=none via=none", text)
    return IntentResult(name="none", slots={}, via="none", confidence=0.0)


# =============================================================================
# CANONICAL COMMAND GENERATION (for backward compatibility with skills)
# =============================================================================

def to_canonical_command(result: IntentResult) -> str:
    """Convert IntentResult to canonical command string that existing skills can match."""
    if result.name == "none":
        return ""

    # Map intent names to phrases that existing skill regexes will match
    canonical_map = {
        "check_calendar": "check my calendar",
        "check_email": "check my email",
        "morning_briefing": "morning briefing",
        "add_calendar_event": "add event to calendar",
        "play_track": f"play {result.slots.get('title', '')} by {result.slots.get('artist', '')}".strip(),
        "play_album": f"play album {result.slots.get('title', '')}".strip(),
        "play_ep": f"play ep {result.slots.get('title', '')}".strip(),
        "play_playlist": f"play playlist {result.slots.get('playlist', '')}".strip(),
        "resume_music": "resume",
        "pause_music": "pause",
        "next_track": "next",
        "open_map": "open map",
        "open_research": "open research",
        "close_map": "close map",
        "research_start": f"research about {result.slots.get('topic', '')}".strip(),
        "research_cancel": "cancel research",
        "research_status": "check research status",
        # "" keeps the original wording: remember._TRIGGER and quick_reply._GREET
        # match the spoken phrase itself, and rewriting it loses the note body
        # or routes greetings to the wrong reply key.
        "remember_note": "",
        "greeting": "",
        "analyze_property": "analyze property",
        "flip_analysis": "flip analysis",
        "rental_analysis": "rental analysis",
        "brrrr_analysis": "brrrr",
        "comps_only": "comps",
        "quick_score": "quick score property",
        "curriculum_overview": "teach me real estate",
        "curriculum_70_rule": "explain 70% rule",
        "curriculum_brrrr": "what is brrrr",
        "curriculum_math": "how to calculate cap rate",
        "close_analysis": "close analysis",
        "minimize_analysis": "minimize analysis",
        "reset_analysis": "new analysis",
    }

    return canonical_map.get(result.name, result.name)


# =============================================================================
# EXPORTS
# =============================================================================

__all__ = [
    "normalize",
    "canonicalize_verb",
    "extract_day",
    "extract_time",
    "extract_duration",
    "extract_artist_title",
    "extract_playlist",
    "extract_topic",
    "extract_event_title",
    "is_false_trigger",
    "classify",
    "classify_rule",
    "classify_gemini",
    "to_canonical_command",
    "IntentResult",
    "INTENTS",
]