"""Pipeline for deep research with background jobs, progress tracking, and report generation."""
import os
import json
import uuid
import threading
import re
from datetime import datetime
from pathlib import Path

# Research job storage
RESEARCH_DATA_DIR = "data/research"
os.makedirs(RESEARCH_DATA_DIR, exist_ok=True)

# Notes directory for saving research reports
from . import settings
NOTES_DIR = settings.NOTES_DIR
CAPTURES_DIR = settings.CAPTURES_DIR

def create_research_job(topic):
    """Initializes a new research job."""
    job_id = str(uuid.uuid4())
    job = {
        "id": job_id,
        "topic": topic,
        "status": "pending",
        "progress": 0,
        "created_at": datetime.now().isoformat(),
        "steps": [],
        "notes": "",
        "summary": ""
    }
    save_job(job)
    return job

def save_job(job):
    """Persists job state."""
    with open(os.path.join(RESEARCH_DATA_DIR, f"{job['id']}.json"), "w") as f:
        json.dump(job, f, indent=2)

def get_job(job_id):
    """Retrieves job state."""
    path = os.path.join(RESEARCH_DATA_DIR, f"{job_id}.json")
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return None

def update_job(job_id, updates):
    """Updates job state with arbitrary fields."""
    job = get_job(job_id)
    if job:
        job.update(updates)
        save_job(job)
        return job
    return None

def update_job_progress(job_id, progress, status):
    """Updates job progress and status."""
    return update_job(job_id, {"progress": progress, "status": status})

def list_jobs():
    """Lists all research jobs, newest first."""
    jobs = []
    for fname in os.listdir(RESEARCH_DATA_DIR):
        if fname.endswith(".json"):
            with open(os.path.join(RESEARCH_DATA_DIR, fname), "r") as f:
                jobs.append(json.load(f))
    jobs.sort(key=lambda j: j.get("created_at", ""), reverse=True)
    return jobs


def delete_job(job_id):
    """Deletes a research job file completely."""
    path = os.path.join(RESEARCH_DATA_DIR, f"{job_id}.json")
    if os.path.exists(path):
        os.remove(path)
        return True
    return False

# Background research pipeline
_STAGE_ORDER = ["plan", "search", "fetch", "summarise", "report"]

def _run_stage(job_id, stage, cfg, gemini_client):
    """Runs a single research stage."""
    job = get_job(job_id)
    if not job:
        return

    step_start = datetime.now().isoformat()

    if stage == "plan":
        _run_plan_stage(job, cfg, gemini_client)
    elif stage == "search":
        _run_search_stage(job, cfg, gemini_client)
    elif stage == "fetch":
        _run_fetch_stage(job, cfg, gemini_client)
    elif stage == "summarise":
        _run_summarise_stage(job, cfg, gemini_client)
    elif stage == "report":
        _run_report_stage(job, cfg, gemini_client)

    # Stage functions saved progress/status/summary to disk via update_job
    # (which reads a fresh copy), while our local `job` holds the new step.
    # Merge the disk-written fields into the local job so both survive, then save.
    fresh_job = get_job(job_id)
    if not fresh_job:
        return
    if fresh_job:
        for key in ("progress", "status", "summary", "notified", "error"):
            if key in fresh_job:
                job[key] = fresh_job[key]

    # Update step timing on the local job (which has the stage's new step)
    for s in job.get("steps", []):
        if s["stage"] == stage and not s.get("ended_at"):
            s["ended_at"] = datetime.now().isoformat()
            break
    save_job(job)

def _call_gemini(prompt, cfg):
    """Helper to call gemini.ask safely, returning text output or empty string on failure."""
    from . import gemini
    try:
        text, _ = gemini.ask(cfg, "You are an expert research assistant.", [], prompt)
        return text.strip()
    except Exception as e:
        print(f"[research] Gemini call failed: {e}")
        return ""

def _run_plan_stage(job, cfg, gemini_client):
    """Plans sub-questions for the research topic."""
    prompt = f"""You are a research planner. Given the topic "{job['topic']}", generate 3-5 specific sub-questions that would comprehensively cover this topic. Return only a JSON array of strings, no other text."""
    response = _call_gemini(prompt, cfg)
    try:
        sub_questions = json.loads(response)
        if not isinstance(sub_questions, list):
            sub_questions = []
    except:
        sub_questions = []

    job["steps"].append({
        "stage": "plan",
        "started_at": datetime.now().isoformat(),
        "data": {"sub_questions": sub_questions}
    })
    update_job_progress(job["id"], 10, "running")

def _run_search_stage(job, cfg, gemini_client):
    """Searches for sources on each sub-question."""
    plan_step = next((s for s in job["steps"] if s["stage"] == "plan"), None)
    sub_questions = plan_step.get("data", {}).get("sub_questions", []) if plan_step else []

    sources = []
    for q in sub_questions:
        prompt = f"""Find 2-3 credible sources for: "{q}". Return JSON array of objects with "title", "url", "snippet". No other text."""
        response = _call_gemini(prompt, cfg)
        try:
            found = json.loads(response)
            if isinstance(found, list):
                sources.extend(found)
        except:
            pass

    job["steps"].append({
        "stage": "search",
        "started_at": datetime.now().isoformat(),
        "data": {"sources": sources}
    })
    update_job_progress(job["id"], 30, "running")

def _run_fetch_stage(job, cfg, gemini_client):
    """Fetches content from sources (placeholder - would use web fetch in real impl)."""
    search_step = next((s for s in job["steps"] if s["stage"] == "search"), None)
    sources = search_step.get("data", {}).get("sources", []) if search_step else []

    # In a real implementation, this would fetch actual web content
    # For now, we'll use Gemini's knowledge
    content = []
    for src in sources[:5]:  # Limit to 5 sources
        prompt = f"""Summarize key information from this source for research on "{job['topic']}": {src.get('title', '')} - {src.get('snippet', '')}. Return JSON with "source", "key_points" (array), "relevance" (1-10)."""
        response = _call_gemini(prompt, cfg)
        try:
            parsed = json.loads(response)
            if isinstance(parsed, dict):
                content.append(parsed)
        except:
            pass

    job["steps"].append({
        "stage": "fetch",
        "started_at": datetime.now().isoformat(),
        "data": {"content": content}
    })
    update_job_progress(job["id"], 50, "running")

def _run_summarise_stage(job, cfg, gemini_client):
    """Summarizes fetched content per sub-question."""
    fetch_step = next((s for s in job["steps"] if s["stage"] == "fetch"), None)
    content = fetch_step.get("data", {}).get("content", []) if fetch_step else []

    summaries = []
    for item in content:
        prompt = f"""Summarize this research finding in 2-3 sentences for the topic "{job['topic']}": {json.dumps(item)}. Return plain text."""
        summary = _call_gemini(prompt, cfg)
        summaries.append({
            "source": item.get("source", ""),
            "summary": summary.strip()
        })

    job["steps"].append({
        "stage": "summarise",
        "started_at": datetime.now().isoformat(),
        "data": {"summaries": summaries}
    })
    update_job_progress(job["id"], 70, "running")

def _save_research_report(job, report):
    """Save research report as a note in captures folder and add to graph."""
    try:
        from .notes import add_capture
        # Create a comprehensive note with the research topic and report
        note_body = f"# Research: {job['topic']}\n\n{report}"
        add_capture(note_body)
    except Exception as e:
        print(f"[research] Failed to save report as note: {e}")

def _run_report_stage(job, cfg, gemini_client):
    """Generates final research report."""
    summarise_step = next((s for s in job["steps"] if s["stage"] == "summarise"), None)
    summaries = summarise_step.get("data", {}).get("summaries", []) if summarise_step else []

    prompt = f"""Write a comprehensive research report on "{job['topic']}" based on these summaries:
{json.dumps(summaries, indent=2)}

Structure:
1. Executive Summary
2. Key Findings (with sources)
3. Detailed Analysis
4. Conclusions
5. Further Research Directions

Use markdown formatting. Be thorough but concise."""

    report = _call_gemini(prompt, cfg)
    if not get_job(job["id"]):
        return

    job["steps"].append({
        "stage": "report",
        "started_at": datetime.now().isoformat(),
        "data": {"report": report}
    })

    job["summary"] = report
    update_job(job["id"], {"summary": report, "progress": 100, "status": "completed", "notified": False})

    # Save report as a note in the galaxy
    _save_research_report(job, report)

def run_research_pipeline(job_id):
    """Runs the full research pipeline in background."""
    from . import settings
    cfg = settings.load_config()

    def _run():
        try:
            update_job_progress(job_id, 0, "running")
            for stage in _STAGE_ORDER:
                job = get_job(job_id)
                if not job or job.get("status") == "cancelled":
                    break
                _run_stage(job_id, stage, cfg, None)
        except Exception as e:
            update_job(job_id, {"status": "error", "error": str(e)})

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
