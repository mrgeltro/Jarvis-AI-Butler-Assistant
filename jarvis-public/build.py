import os
import re
import json
from pathlib import Path

NOTES_DIR = Path("notes")
OUT_FILE = Path("viewer/graph-data.js")

SAMPLE_NOTES = {
    "strategy/2026-Vision.md": """# 2026 Vision
Our primary goal for 2026 is reaching $1.2M ARR by focusing on [[Product-Roadmap]] and expanding [[Enterprise-Sales]]. Every quarter we review [[Quarterly-OKRs]] and adjust [[Pricing-Strategy]] based on [[Customer-Feedback]].""",
    "strategy/Quarterly-OKRs.md": """# Quarterly OKRs
Key objectives tied directly to [[2026-Vision]]:
1. Ship v2.0 from [[Product-Roadmap]] before Q3.
2. Close 15 mid-market accounts via [[Enterprise-Sales]].
3. Keep [[Churn-Analysis]] under 2.5% monthly.""",
    "strategy/Pricing-Strategy.md": """# Pricing Strategy
We moved from flat tiers to usage-based add-ons after reviewing [[Competitor-Analysis]] and [[Unit-Economics]]. Enterprise deals in [[Enterprise-Sales]] include custom SLA packages.""",
    "strategy/Competitor-Analysis.md": """# Competitor Analysis
Legacy competitors charge high setup fees but lack real-time automation. Insights here shape [[Pricing-Strategy]] and [[Product-Roadmap]].""",
    "strategy/Unit-Economics.md": """# Unit Economics
Average CAC is $420 with a 6-month payback window. Gross margin sits at 82%, supported by [[Cloud-Infrastructure]] optimizations and [[Pricing-Strategy]].""",
    "product/Product-Roadmap.md": """# Product Roadmap
Upcoming releases include AI workflow triggers, SSO for [[Enterprise-Sales]], and faster sync engines. Driven by [[Customer-Feedback]] and [[Tech-Stack]].""",
    "product/Customer-Feedback.md": """# Customer Feedback
Top requested features from [[Support-Playbook]] tickets: dark mode exports, webhook retries, and granular permissions. Feeds directly into [[Product-Roadmap]].""",
    "product/Feature-Specs.md": """# Feature Specs
Detailed architecture for webhook retries and audit logs. Requires coordination between [[Tech-Stack]] and [[Security-Compliance]].""",
    "product/Design-System.md": """# Design System
Unified UI tokens, keyboard shortcuts, and accessible contrast rules used across the web app. Referenced in [[Feature-Specs]] and [[Onboarding-Flow]].""",
    "product/Onboarding-Flow.md": """# Onboarding Flow
Interactive 3-step setup wizard that cuts time-to-value to 4 minutes. Built with [[Design-System]] and monitored via [[Churn-Analysis]].""",
    "engineering/Tech-Stack.md": """# Tech Stack
Core backend runs on Python and PostgreSQL hosted on [[Cloud-Infrastructure]]. Frontend uses lightweight reactive components and adheres to [[Security-Compliance]].""",
    "engineering/Cloud-Infrastructure.md": """# Cloud Infrastructure
Multi-region containers with automated daily snapshots and zero-downtime deploys. Keeps [[Unit-Economics]] healthy and enforces [[Security-Compliance]].""",
    "engineering/Security-Compliance.md": """# Security Compliance
SOC 2 Type II readiness checklist, encryption at rest, and role-based access controls required for [[Enterprise-Sales]] and [[Tech-Stack]].""",
    "engineering/Incident-Response.md": """# Incident Response
On-call escalation runbook, status page updates, and post-mortem templates. Linked to [[Cloud-Infrastructure]] and [[Support-Playbook]].""",
    "engineering/API-Documentation.md": """# API Documentation
REST and webhook guides for customer developers. Maintained alongside [[Feature-Specs]] and [[Tech-Stack]].""",
    "growth/Enterprise-Sales.md": """# Enterprise Sales
Outbound playbook targeting 100–500 seat organizations. Relies on [[Security-Compliance]], custom decks from [[Content-Marketing]], and [[Pricing-Strategy]].""",
    "growth/Content-Marketing.md": """# Content Marketing
Weekly case studies, founder breakdowns, and SEO guides driving inbound leads into [[Lead-Gen-Funnel]] and supporting [[Enterprise-Sales]].""",
    "growth/Lead-Gen-Funnel.md": """# Lead Gen Funnel
Tracks conversion from blog readers in [[Content-Marketing]] to trial signups in [[Onboarding-Flow]].""",
    "growth/Partner-Program.md": """# Partner Program
20% revenue share for agencies and consultants referring clients into [[Lead-Gen-Funnel]] and [[Enterprise-Sales]].""",
    "growth/Brand-Guidelines.md": """# Brand Guidelines
Voice, typography, and visual identity standards used by [[Content-Marketing]] and [[Design-System]].""",
    "operations/Hiring-Plan.md": """# Hiring Plan
Recruiting two senior backend engineers for [[Tech-Stack]] and one account executive for [[Enterprise-Sales]] under [[Budget-Forecast]].""",
    "operations/Budget-Forecast.md": """# Budget Forecast
18-month runway model factoring [[Unit-Economics]], [[Cloud-Infrastructure]] spend, and headcount from [[Hiring-Plan]].""",
    "operations/Support-Playbook.md": """# Support Playbook
Tier-1 triage macros, SLA targets, and bug escalation paths into [[Incident-Response]] and [[Customer-Feedback]].""",
    "operations/Churn-Analysis.md": """# Churn Analysis
Exit survey patterns showing inactive teams drop off after week 3 unless guided by [[Onboarding-Flow]] and [[Support-Playbook]].""",
    "operations/Weekly-Standup.md": """# Weekly Standup
Monday sync reviewing [[Quarterly-OKRs]], [[Lead-Gen-Funnel]] numbers, and blockers across [[Product-Roadmap]]."""
}

def ensure_sample_notes():
    if NOTES_DIR.exists() and any(NOTES_DIR.rglob("*.md")):
        return
    for rel_path, content in SAMPLE_NOTES.items():
        full_path = NOTES_DIR / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content.strip() + "\n", encoding="utf-8")

def build_graph():
    ensure_sample_notes()
    md_files = sorted(NOTES_DIR.rglob("*.md"))
    nodes = []
    raw_texts = []
    title_to_idx = {}

    for idx, path in enumerate(md_files):
        label = path.stem.replace("-", " ")
        rel_folder = path.parent.relative_to(NOTES_DIR).as_posix()
        group = "general" if rel_folder == "." else rel_folder
        text = path.read_text(encoding="utf-8")
        clean_excerpt = re.sub(r"\s+", " ", text).strip()[:700]

        nodes.append({
            "id": idx,
            "label": label,
            "title": path.stem,
            "group": group,
            "excerpt": clean_excerpt
        })
        raw_texts.append(text)
        title_to_idx[path.stem.lower()] = idx
        title_to_idx[label.lower()] = idx

    links_set = set()
    wikilink_map = {}

    for idx, text in enumerate(raw_texts):
        # Match [[wikilinks]]
        for match in re.findall(r"\[\[([^\]]+)\]\]", text):
            target_key = match.split("|")[0].strip().lower()
            wikilink_map.setdefault(target_key, set()).add(idx)
            if target_key in title_to_idx and title_to_idx[target_key] != idx:
                pair = tuple(sorted((idx, title_to_idx[target_key])))
                links_set.add(pair)

        # Match direct title mentions
        lower_text = text.lower()
        for key, target_idx in title_to_idx.items():
            if target_idx != idx and len(key) >= 4:
                if re.search(r"\b" + re.escape(key) + r"\b", lower_text):
                    pair = tuple(sorted((idx, target_idx)))
                    links_set.add(pair)

    # Connect notes that share the same [[wikilink]]
    for indices in wikilink_map.values():
        idx_list = sorted(indices)
        for i in range(len(idx_list)):
            for j in range(i + 1, len(idx_list)):
                links_set.add((idx_list[i], idx_list[j]))

    links = [{"source": s, "target": t} for s, t in sorted(links_set)]
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = f"const GRAPH = {json.dumps({'nodes': nodes, 'links': links}, indent=2)};\n"
    OUT_FILE.write_text(payload, encoding="utf-8")
    print(f"Built {len(nodes)} nodes and {len(links)} links -> {OUT_FILE}")

if __name__ == "__main__":
    build_graph()
