"""Caches the briefing for a few minutes, so a repeat "good morning" answers at once.

Wraps briefing_inbox without changing it. Runs just before it (ORDER 15).
"""
import time

from jarvis.skills import briefing_inbox

NAME = "briefing_cache"
ORDER = 15
ABILITY = "briefing (cached)"
TTL_SECONDS = 180

_cache = {"at": 0.0, "key": None, "result": None}


def matches(text):
    return briefing_inbox.matches(text)


def handle(ctx):
    key = " ".join((ctx.text or "").lower().split())
    now = time.time()
    if _cache["key"] == key and _cache["result"] and now - _cache["at"] < TTL_SECONDS:
        return dict(_cache["result"])
    result = briefing_inbox.handle(ctx)
    failed = bool(result.get("error_kind")) or "cannot read" in result.get("answer", "")
    if not failed:
        _cache.update(at=now, key=key, result=dict(result))
    return result
