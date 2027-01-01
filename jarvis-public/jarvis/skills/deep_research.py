"""Skill for triggering, checking, and interacting with deep research background jobs."""

import re
from jarvis.research import create_research_job, run_research_pipeline, get_job, list_jobs, delete_job

NAME = "deep_research"
ORDER = 15
ABILITY = "handles deep research background jobs"

_RESEARCH_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?"
    r"(?:please\s+)?"
    r"(?:research\s+(?:about\s+)?|deep\s+research\s+on\s+)"
    r"(.+)"
    r"[\s?.!]*$",
    re.IGNORECASE,
)

_STATUS_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?"
    r"(?:please\s+)?"
    r"(?:check\s+research(?:\s+status)?|research\s+status|status\s+of\s+research|is\s+my\s+research\s+done)"
    r"[\s?.!]*$",
    re.IGNORECASE,
)

_SUMMARISE_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?"
    r"(?:please\s+)?"
    r"(?:summarise|summarize)\s+(?:the\s+)?research\s+(?:on|about)\s+"
    r"(.+)"
    r"[\s?.!]*$",
    re.IGNORECASE,
)

def matches(text):
    text_clean = text.strip()
    return (
        bool(_STATUS_RE.match(text_clean)) or
        bool(_RESEARCH_RE.match(text_clean)) or
        bool(_SUMMARISE_RE.match(text_clean)) or
        bool(_OPEN_RE.match(text_clean))
    )

def handle(ctx):
    text_clean = ctx.text.strip()

    # Clean up cancelled/errored/stuck jobs on every call
    _handle_cancelled_jobs()

    # Open research panel command
    open_match = _OPEN_RE.match(text_clean)
    if open_match:
        return {"answer": "Opening the research panel, sir.", "research": "open"}

    status_match = _STATUS_RE.match(text_clean)
    if status_match:
        jobs = list_jobs()
        if not jobs:
            return {"answer": "No research jobs found, sir."}
        latest = jobs[0]
        return {
            "answer": f"Latest research on '{latest['topic']}' is {latest['progress']}% complete ({latest['status']}).",
            "research_status": True,
            "job": latest
        }

    match = _RESEARCH_RE.match(text_clean)
    if match:
        topic = match.group(1).strip()
        job = create_research_job(topic)
        run_research_pipeline(job["id"])
        return {
            "answer": f"Started deep research on '{topic}'. I'll notify you when it's ready, sir.",
            "research_job_id": job['id']
        }

    summarise_match = _SUMMARISE_RE.match(text_clean)
    if summarise_match:
        topic_query = summarise_match.group(1).strip()
        jobs = list_jobs()
        # Find job matching the topic query
        matching = [j for j in jobs if topic_query.lower() in j.get("topic", "").lower()]
        if not matching:
            return {"answer": f"No research found on '{topic_query}', sir."}
        job = matching[0]
        if job.get("status") != "completed":
            return {"answer": f"Research on '{job['topic']}' is still {job.get('progress', 0)}% complete. Please wait, sir."}
        return {
            "answer": job.get("summary", "No summary available yet, sir."),
            "research_summary": job.get("summary", ""),
            "job": job
        }

    return None


def _check_completed_jobs():
    """Check for newly completed jobs and return notification data if any."""
    jobs = list_jobs()
    completed = [j for j in jobs if j.get("status") == "completed" and not j.get("notified", False)]
    if completed:
        job = completed[0]  # Notify about the most recent completed job
        update_job(job["id"], {"notified": True})
        return {
            "answer": f"Sir, the research on '{job['topic']}' is complete. Shall I give you a summary?",
            "research_completed": True,
            "research_job_id": job["id"],
            "topic": job["topic"]
        }
    return None


def _handle_cancelled_jobs():
    """Delete cancelled, errored, or stuck jobs completely (file removal)."""
    jobs = list_jobs()
    for job in jobs:
        status = job.get("status")
        if status == "cancelled" or status == "error":
            delete_job(job["id"])
        elif status == "running" and job.get("progress", 0) == 0:
            # Check if job is stuck (created more than 5 minutes ago with no progress)
            created = job.get("created_at")
            if created:
                from datetime import datetime
                created_time = datetime.fromisoformat(created).timestamp()
                if datetime.now().timestamp() - created_time > 300:  # 5 minutes
                    delete_job(job["id"])


# Open research panel intent
_OPEN_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?"
    r"(?:please\s+)?"
    r"(?:open\s+(?:the\s+)?(?:research|research\s+tab|research\s+panel|deep\s+research)|show\s+(?:me\s+)?(?:the\s+)?(?:research|research\s+tab|research\s+panel|deep\s+research)|launch\s+(?:the\s+)?(?:research|research\s+tab|research\s+panel|deep\s+research)|bring\s+up\s+(?:the\s+)?(?:research|research\s+tab|research\s+panel|deep\s+research))"
    r"[\s?.!]*$",
    re.IGNORECASE,
)

def matches_open_research(text):
    return bool(_OPEN_RE.match(text.strip()))

def handle_open_research(ctx):
    return {"answer": "Opening the research panel, sir.", "research": "open"}
