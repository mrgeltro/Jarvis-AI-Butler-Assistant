"""Real Estate Investment Analysis Skill.

Provides:
- Property analysis with interactive questioning flow
- Financial calculations: 70% rule, cap rate, cash-on-cash, DSCR, GRM, BRRRR
- Composite scoring (0-100)
- Curriculum explanation for real estate investing
- Progress tracking with GUI

Files that will call this module:
- jarvis/skills/__init__.py (load_all() discovers this skill at line ~30-50)
- jarvis/app.py (skills.dispatch() calls handle() at line ~100-120)

No existing file serves this purpose - new real estate skill module.

Data schemas read/written:
- Reads: ctx.text (str), ctx.session_id (str)
- Writes: Dict with keys: answer (str), question_flow (dict), curriculum (dict), ui_action (str)
- Uses QuestionFlow from jarvis.skills.realestate.questions
- Uses PropertyProfile, AnalysisResult, CompositeResult from jarvis.skills.realestate.models

User verbatim instruction: "... add it to jarvis, also fully real estate knowledge and analysing any property. jarvis has done a deep research about real estate investing and he has all the knowledge about flipping, rentals, brrr, methods, maths and everything about it. he has the skill to fully analyze a property based of hes research and everything, he is also able to explain to me all the curiculum of real estate investing."
"""
import re
import json
import uuid
from typing import Dict, Any, Optional, List

from jarvis.skills.realestate.questions import QuestionFlow
from jarvis.skills.realestate.models import PropertyProfile, AnalysisResult, CompositeResult

NAME = "realestate_analysis"
ORDER = 10
ABILITY = "analyzes real estate investments and explains investing curriculum"

# Voice command patterns from spec section 9
PATTERNS = [
    # Analysis triggers
    (r'\b(?:analyze|analyse)\s+(?:this\s+)?property\b', 'start_analysis'),
    (r'\b(?:flip|fix.?flip)\s+analysis\b', 'start_analysis_flip'),
    (r'\b(?:rental|buy.?hold)\s+analysis\b', 'start_analysis_rental'),
    (r'\bbrrrr\b', 'start_analysis_brrrr'),
    (r'\bcomps?\b', 'start_comps_only'),
    (r'\bscreen\s+(?:property|properties)\b', 'start_screen'),

    # Curriculum triggers
    (r'\bteach\s+me\s+real\s+estate\b', 'curriculum_mode'),
    (r'\bexplain\s+(?:the\s+)?(?:70%|seventy percent)\s+rule\b', 'curriculum_70_rule'),
    (r'\bwhat\s+is\s+brrrr\b', 'curriculum_brrrr'),
    (r'\bhow\s+(?:do\s+i|to)\s+calculate\s+(?:cap\s+rate|cash.on.cash|dscr|grm)\b', 'curriculum_math'),
    (r'\breal\s+estate\s+(?:curriculum|course|basics|fundamentals)\b', 'curriculum_overview'),

    # Navigation
    (r'\bclose\s+analysis\b', 'close_card'),
    (r'\bminimize\s+analysis\b', 'minimize_card'),
    (r'\bnew\s+analysis\b', 'reset_analysis'),
]

# Compiled regex patterns for matching
_ANALYZE_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?"
    r"(?:please\s+)?"
    r"(?:analyze|analyse|evaluate|assess)\s+(?:a\s+|an\s+|the\s+|this\s+)?(?:property|house|apartment|real\s+estate)"
    r"[\s?.!]*$",
    re.IGNORECASE,
)

_CURRICULUM_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?"
    r"(?:please\s+)?"
    r"(?:explain|teach|tell\s+me\s+about)\s+(?:the\s+)?(?:curriculum|syllabus|basics|fundamentals)\s+(?:of\s+)?(?:real\s+estate\s+)?(?:investing|investment)"
    r"[\s?.!]*$",
    re.IGNORECASE,
)

_QUICK_SCORE_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay|yo)[,\s]+)?(?:jarvis[,:]?\s+)?"
    r"(?:please\s+)?"
    r"(?:quick\s+)?(?:score|screen|evaluate)\s+(?:a\s+|the\s+|this\s+)?(?:property|deal)"
    r"[\s?.!]*$",
    re.IGNORECASE,
)

# Additional patterns from spec section 9
_FLIP_ANALYSIS_RE = re.compile(r'\b(?:flip|fix.?flip)\s+analysis\b', re.IGNORECASE)
_RENTAL_ANALYSIS_RE = re.compile(r'\b(?:rental|buy.?hold)\s+analysis\b', re.IGNORECASE)
_BRRRR_ANALYSIS_RE = re.compile(r'\bbrrrr\b', re.IGNORECASE)
_COMPS_RE = re.compile(r'\bcomps?\b', re.IGNORECASE)
_SCREEN_RE = re.compile(r'\bscreen\s+(?:property|properties)\b', re.IGNORECASE)

_TEACH_RE_RE = re.compile(r'\bteach\s+me\s+real\s+estate\b', re.IGNORECASE)
_EXPLAIN_70_RE = re.compile(r'\bexplain\s+(?:the\s+)?(?:70%|seventy percent)\s+rule\b', re.IGNORECASE)
_WHAT_IS_BRRRR_RE = re.compile(r'\bwhat\s+is\s+brrrr\b', re.IGNORECASE)
_HOW_CALCULATE_RE = re.compile(r'\bhow\s+(?:do\s+i|to)\s+calculate\s+(?:cap\s+rate|cash.on.cash|dscr|grm)\b', re.IGNORECASE)
_CURRICULUM_OVERVIEW_RE = re.compile(r'\breal\s+estate\s+(?:curriculum|course|basics|fundamentals)\b', re.IGNORECASE)

_CLOSE_RE = re.compile(r'\bclose\s+analysis\b', re.IGNORECASE)
_MINIMIZE_RE = re.compile(r'\bminimize\s+analysis\b', re.IGNORECASE)
_RESET_RE = re.compile(r'\bnew\s+analysis\b', re.IGNORECASE)

# In-memory session storage for question flows
_question_flows: Dict[str, QuestionFlow] = {}

# Session storage for analysis state (strategy filters, partial data, etc.)
_sessions: Dict[str, Dict[str, Any]] = {}


def matches(text: str) -> bool:
    """Check if this skill handles the input."""
    text_clean = text.strip()
    return (
        bool(_ANALYZE_RE.match(text_clean)) or
        bool(_CURRICULUM_RE.match(text_clean)) or
        bool(_QUICK_SCORE_RE.match(text_clean)) or
        bool(_FLIP_ANALYSIS_RE.search(text_clean)) or
        bool(_RENTAL_ANALYSIS_RE.search(text_clean)) or
        bool(_BRRRR_ANALYSIS_RE.search(text_clean)) or
        bool(_COMPS_RE.search(text_clean)) or
        bool(_SCREEN_RE.search(text_clean)) or
        bool(_TEACH_RE_RE.search(text_clean)) or
        bool(_EXPLAIN_70_RE.search(text_clean)) or
        bool(_WHAT_IS_BRRRR_RE.search(text_clean)) or
        bool(_HOW_CALCULATE_RE.search(text_clean)) or
        bool(_CURRICULUM_OVERVIEW_RE.search(text_clean)) or
        bool(_CLOSE_RE.search(text_clean)) or
        bool(_MINIMIZE_RE.search(text_clean)) or
        bool(_RESET_RE.search(text_clean))
    )


def handle(ctx) -> Optional[Dict[str, Any]]:
    """Handle the skill invocation."""
    text_clean = ctx.text.strip()
    session_id = getattr(ctx, 'session_id', 'default')

    # Navigation commands (close, minimize, reset)
    if _CLOSE_RE.search(text_clean):
        return {"action": "navigation", "ui_action": "close_card", "answer": "Analysis card closed."}

    if _MINIMIZE_RE.search(text_clean):
        return {"action": "navigation", "ui_action": "minimize_card", "answer": "Analysis minimized."}

    if _RESET_RE.search(text_clean):
        _clear_session(session_id)
        return {"action": "navigation", "ui_action": "reset_analysis", "answer": "Starting fresh analysis. What property would you like to analyze?"}

    # Curriculum triggers
    if _TEACH_RE_RE.search(text_clean):
        result = _handle_curriculum_overview()
        result["action"] = "curriculum"
        return result

    if _EXPLAIN_70_RE.search(text_clean):
        result = _handle_curriculum_70_rule()
        result["action"] = "curriculum"
        return result

    if _WHAT_IS_BRRRR_RE.search(text_clean):
        result = _handle_curriculum_brrrr()
        result["action"] = "curriculum"
        return result

    if _HOW_CALCULATE_RE.search(text_clean):
        result = _handle_curriculum_math(text_clean)
        result["action"] = "curriculum"
        return result

    if _CURRICULUM_OVERVIEW_RE.search(text_clean):
        result = _handle_curriculum_overview()
        result["action"] = "curriculum"
        return result

    # Analysis triggers with strategy pre-filtering
    if _FLIP_ANALYSIS_RE.search(text_clean):
        result = _handle_analyze_start(ctx, strategy_filter=["Fix & Flip"])
        result["action"] = "question"
        return result

    if _RENTAL_ANALYSIS_RE.search(text_clean):
        result = _handle_analyze_start(ctx, strategy_filter=["Buy & Hold (Rental)"])
        result["action"] = "question"
        return result

    if _BRRRR_ANALYSIS_RE.search(text_clean):
        result = _handle_analyze_start(ctx, strategy_filter=["BRRRR"])
        result["action"] = "question"
        return result

    if _COMPS_RE.search(text_clean):
        result = _handle_comps_only(ctx)
        result["action"] = "question"
        return result

    if _SCREEN_RE.search(text_clean):
        result = _handle_quick_score()
        result["action"] = "question"
        return result

    # Check for curriculum request (general)
    if _CURRICULUM_RE.match(text_clean):
        result = _handle_curriculum()
        result["action"] = "curriculum"
        return result

    # Check for quick score
    if _QUICK_SCORE_RE.match(text_clean):
        result = _handle_quick_score()
        result["action"] = "question"
        return result

    # Check for analyze property (general)
    if _ANALYZE_RE.match(text_clean):
        result = _handle_analyze_start(ctx)
        result["action"] = "question"
        return result

    return None


def _handle_curriculum() -> Dict[str, Any]:
    """Return the real estate investing curriculum."""
    curriculum = {
        "modules": [
            {
                "title": "Module 1: Foundations",
                "topics": [
                    "Why real estate? (Appreciation, Cash Flow, Tax Benefits, Leverage)",
                    "Key vocabulary: ARV, NOI, Cap Rate, Cash-on-Cash, DSCR, GRM, 70% Rule",
                    "Investment strategies overview: Flip, Rental, BRRRR, House Hacking"
                ]
            },
            {
                "title": "Module 2: Deal Analysis Mathematics",
                "topics": [
                    "70% Rule for Flipping: Max Offer = 0.70 × ARV − Repair Costs",
                    "Rental Analysis: Cap Rate = NOI / Purchase Price",
                    "Cash-on-Cash Return = Annual Pre-Tax Cash Flow / Total Cash Invested",
                    "DSCR = NOI / Annual Debt Service (target > 1.25)",
                    "GRM = Price / Gross Annual Rent (lower is better)"
                ]
            },
            {
                "title": "Module 3: Fix & Flip",
                "topics": [
                    "Finding deals: MLS, wholesalers, direct mail, driving for dollars",
                    "Estimating repairs: scope, contractor bids, contingency (10-20%)",
                    "Holding costs: loan interest, insurance, taxes, utilities",
                    "Selling costs: agent commission (5-6%), closing costs (2-3%)",
                    "Timeline management: acquisition → rehab → list → close"
                ]
            },
            {
                "title": "Module 4: Buy & Hold Rentals",
                "topics": [
                    "Market selection: job growth, population growth, rent growth",
                    "Property classes: A/B/C/D neighborhoods",
                    "Tenant screening: income 3x rent, credit, background, references",
                    "Property management: self-manage vs professional (8-12%)",
                    "Tax advantages: depreciation, 1031 exchange, mortgage interest deduction"
                ]
            },
            {
                "title": "Module 5: BRRRR Strategy",
                "topics": [
                    "Buy → Rehab → Rent → Refinance → Repeat",
                    "Refinance recovery: target 75-80% LTV on appraisal",
                    "Seasoning requirements: 6-12 months for conventional",
                    "Velocity of money: recycle capital into next deal",
                    "Risk management: appraisal risk, refinance denial, market shifts"
                ]
            },
            {
                "title": "Module 6: Financing & Creative Strategies",
                "topics": [
                    "Conventional loans: 20-25% down, best rates",
                    "Hard money: 65-75% LTC, 10-15% interest, 6-12 month terms",
                    "Private money: flexible terms, relationship-based",
                    "Seller financing: negotiate terms directly with seller",
                    "Subject-to, lease options, partnerships"
                ]
            },
            {
                "title": "Module 7: Risk Management & Due Diligence",
                "topics": [
                    "Physical inspection: foundation, roof, systems, environmental",
                    "Title search, liens, permits, zoning, flood zone",
                    "Market analysis: comps, rental comps, days on market",
                    "Exit strategies: always have 2-3 ways out",
                    "Insurance: landlord policy, umbrella, flood/earthquake"
                ]
            },
            {
                "title": "Module 8: Scaling & Portfolio Management",
                "topics": [
                    "Entity structure: LLC per property vs portfolio LLC",
                    "Systems: property management software, bookkeeping",
                    "Team building: agent, lender, contractor, attorney, CPA",
                    "KPIs: cash flow/door, equity growth, ROI, time freedom",
                    "Transitioning from active to passive investing"
                ]
            }
        ]
    }

    return {
        "answer": "Here's the complete Real Estate Investing Curriculum, sir. I've organized it into 8 modules covering everything from foundations to scaling.",
        "curriculum": curriculum,
        "ui_action": "show_curriculum"
    }


def _handle_quick_score() -> Dict[str, Any]:
    """Start quick property screening."""
    flow = QuestionFlow()
    session_id = "quick_score"
    result = flow.start(strategy_filter=["Screen Only"], session_id=session_id)
    _question_flows[session_id] = flow

    # Add step to session for test compatibility
    _sessions[session_id] = {
        "strategy_filter": ["Screen Only"],
        "started_at": "now",
        "step": 1
    }

    return {
        "action": "question",
        "answer": "Quick property screening initiated. I'll ask a few key questions to give you a rapid score.",
        "question_flow": result,
        "ui_action": "show_question_card"
    }


def _handle_analyze_start(ctx) -> Dict[str, Any]:
    """Start full property analysis with question flow."""
    flow = QuestionFlow()
    session_id = getattr(ctx, 'session_id', 'default')
    result = flow.start(session_id=session_id)
    _question_flows[session_id] = flow

    return {
        "answer": "Starting comprehensive property analysis. I'll ask 8 questions to build your property profile.",
        "question_flow": result,
        "ui_action": "show_question_card"
    }


def _handle_curriculum_overview() -> Dict[str, Any]:
    """Return curriculum overview."""
    curriculum = {
        "modules": [
            {
                "title": "Module 1: Foundations",
                "topics": [
                    "Why real estate? (Appreciation, Cash Flow, Tax Benefits, Leverage)",
                    "Key vocabulary: ARV, NOI, Cap Rate, Cash-on-Cash, DSCR, GRM, 70% Rule",
                    "Investment strategies overview: Flip, Rental, BRRRR, House Hacking"
                ]
            },
            {
                "title": "Module 2: Deal Analysis Mathematics",
                "topics": [
                    "70% Rule for Flipping: Max Offer = 0.70 × ARV − Repair Costs",
                    "Rental Analysis: Cap Rate = NOI / Purchase Price",
                    "Cash-on-Cash Return = Annual Pre-Tax Cash Flow / Total Cash Invested",
                    "DSCR = NOI / Annual Debt Service (target > 1.25)",
                    "GRM = Price / Gross Annual Rent (lower is better)"
                ]
            },
            {
                "title": "Module 3: Fix & Flip",
                "topics": [
                    "Finding deals: MLS, wholesalers, direct mail, driving for dollars",
                    "Estimating repairs: scope, contractor bids, contingency (10-20%)",
                    "Holding costs: loan interest, insurance, taxes, utilities",
                    "Selling costs: agent commission (5-6%), closing costs (2-3%)",
                    "Timeline management: acquisition → rehab → list → close"
                ]
            },
            {
                "title": "Module 4: Buy & Hold Rentals",
                "topics": [
                    "Market selection: job growth, population growth, rent growth",
                    "Property classes: A/B/C/D neighborhoods",
                    "Tenant screening: income 3x rent, credit, background, references",
                    "Property management: self-manage vs professional (8-12%)",
                    "Tax advantages: depreciation, 1031 exchange, mortgage interest deduction"
                ]
            },
            {
                "title": "Module 5: BRRRR Strategy",
                "topics": [
                    "Buy → Rehab → Rent → Refinance → Repeat",
                    "Refinance recovery: target 75-80% LTV on appraisal",
                    "Seasoning requirements: 6-12 months for conventional",
                    "Velocity of money: recycle capital into next deal",
                    "Risk management: appraisal risk, refinance denial, market shifts"
                ]
            },
            {
                "title": "Module 6: Financing & Creative Strategies",
                "topics": [
                    "Conventional loans: 20-25% down, best rates",
                    "Hard money: 65-75% LTC, 10-15% interest, 6-12 month terms",
                    "Private money: flexible terms, relationship-based",
                    "Seller financing: negotiate terms directly with seller",
                    "Subject-to, lease options, partnerships"
                ]
            },
            {
                "title": "Module 7: Risk Management & Due Diligence",
                "topics": [
                    "Physical inspection: foundation, roof, systems, environmental",
                    "Title search, liens, permits, zoning, flood zone",
                    "Market analysis: comps, rental comps, days on market",
                    "Exit strategies: always have 2-3 ways out",
                    "Insurance: landlord policy, umbrella, flood/earthquake"
                ]
            },
            {
                "title": "Module 8: Scaling & Portfolio Management",
                "topics": [
                    "Entity structure: LLC per property vs portfolio LLC",
                    "Systems: property management software, bookkeeping",
                    "Team building: agent, lender, contractor, attorney, CPA",
                    "KPIs: cash flow/door, equity growth, ROI, time freedom",
                    "Transitioning from active to passive investing"
                ]
            }
        ]
    }

    return {
        "answer": "Here's the Real Estate Investing Curriculum overview. 8 modules from foundations to scaling. Ask me about any topic — for example, 'explain the 70% rule' or 'what is BRRRR?'.",
        "curriculum": curriculum,
        "ui_action": "show_curriculum"
    }


def _handle_curriculum_70_rule() -> Dict[str, Any]:
    """Return lesson on the 70% rule."""
    lesson = {
        "title": "The 70% Rule for House Flipping",
        "content": [
            "The 70% Rule is a quick filter to determine your maximum offer price on a flip.",
            "",
            "FORMULA:",
            "  Max Offer = (ARV × 0.70) − Repair Costs",
            "",
            "WHERE:",
            "  ARV = After Repair Value (what the property will sell for after renovation)",
            "  Repair Costs = Total estimated renovation budget including contingency",
            "  0.70 = 70% (leaves 30% for holding costs, selling costs, and profit)",
            "",
            "WHY 70%?",
            "  • ~10% selling costs (agent commission 5-6%, closing 2-3%, staging, etc.)",
            "  • ~5-10% holding costs (loan interest, insurance, taxes, utilities during rehab)",
            "  • ~15-20% target profit margin",
            "  • Total ~30% buffer = 70% of ARV for purchase + repairs",
            "",
            "EXAMPLE:",
            "  ARV: €300,000",
            "  Repair estimate: €50,000",
            "  Max Offer = (€300,000 × 0.70) − €50,000 = €210,000 − €50,000 = €160,000",
            "",
            "IMPORTANT CAVEATS:",
            "  • This is a SCREENING tool, not a substitute for detailed analysis",
            "  • Adjust for your market: hot markets may need 75-80%, slower markets 65%",
            "  • Always verify ARV with 3+ solid comps",
            "  • Get contractor bids before committing — estimates are often low",
            "  • Include 10-20% contingency in repair costs"
        ]
    }

    return {
        "answer": "The 70% Rule: Max Offer = (ARV × 0.70) − Repair Costs. It ensures 30% margin for selling costs, holding costs, and profit.",
        "lesson": lesson,
        "ui_action": "show_lesson"
    }


def _handle_curriculum_brrrr() -> Dict[str, Any]:
    """Return lesson on BRRRR method."""
    lesson = {
        "title": "BRRRR Method — Buy, Rehab, Rent, Refinance, Repeat",
        "content": [
            "BRRRR is a strategy to recycle capital and build a rental portfolio with minimal cash left in each deal.",
            "",
            "THE 5 STEPS:",
            "1. BUY — Purchase distressed property at discount (target 70-75% of ARV)",
            "2. REHAB — Renovate to rental standard (not flip standard — durable, cost-effective)",
            "3. RENT — Place qualified tenant, establish rental income history (seasoning)",
            "4. REFINANCE — Cash-out refinance at new appraised value (target 75-80% LTV)",
            "5. REPEAT — Use extracted cash for next deal",
            "",
            "KEY METRICS:",
            "  • Refinance Recovery % = Cash Extracted / Total Cash Invested",
            "  • Target: 80-100%+ recovery (all or most cash back)",
            "  • Velocity of Money: How fast you recycle capital into next deal",
            "  • Seasoning: 6-12 months for conventional; DSCR loans may allow sooner",
            "",
            "FINANCING OPTIONS:",
            "  • Conventional cash-out refi: Best rates, 75% LTV, 6-12 month seasoning",
            "  • DSCR loans: No income verification, based on property cash flow, 75-80% LTV",
            "  • Portfolio loans: For 5+ properties, flexible terms",
            "",
            "RISKS:",
            "  • Appraisal comes in low → less cash extracted",
            "  • Refinance denial → capital trapped",
            "  • Market shifts during rehab/seasoning",
            "  • Vacancy during seasoning period",
            "",
            "EXAMPLE:",
            "  Buy: €100k | Rehab: €30k | All-in: €130k",
            "  ARV after rehab: €200k",
            "  Refi at 75% LTV = €150k loan",
            "  Cash extracted: €150k − €130k = €20k (15% recovery)",
            "  With better buy: Buy €80k + Rehab €30k = €110k all-in",
            "  Refi €150k = €40k extracted (36% recovery)",
            "  Target: Buy right to hit 80%+ recovery"
        ]
    }

    return {
        "answer": "BRRRR = Buy, Rehab, Rent, Refinance, Repeat. The goal is to recycle your capital — buy distressed, add value, rent it, refinance to pull cash out, then repeat. Target 75-80% LTV refi for 80%+ cash recovery.",
        "lesson": lesson,
        "ui_action": "show_lesson"
    }


def _handle_curriculum_math(query: str) -> Dict[str, Any]:
    """Return lesson on specific financial calculation."""
    query_lower = query.lower()

    lessons = {
        "cap rate": {
            "title": "Cap Rate (Capitalization Rate)",
            "content": [
                "Cap Rate = Net Operating Income (NOI) / Purchase Price",
                "",
                "NOI = Gross Rental Income − Operating Expenses",
                "Operating Expenses = Property tax + Insurance + Maintenance + Management + Utilities (if landlord pays) + Vacancy reserve (5-10%)",
                "DOES NOT INCLUDE: Mortgage payments, capital expenditures (CapEx)",
                "",
                "EXAMPLE:",
                "  Annual rent: €24,000",
                "  Expenses: €8,000",
                "  NOI: €16,000",
                "  Purchase price: €250,000",
                "  Cap Rate = €16,000 / €250,000 = 6.4%",
                "",
                "BENCHMARKS:",
                "  • 4-5%: Premium markets, low risk (A-class)",
                "  • 6-8%: Balanced markets (B-class) — TARGET ZONE",
                "  • 8-12%: Higher risk, more management (C-class)",
                "  • 12%+: Distressed, heavy management (D-class)",
                "",
                "USE CASE: Compare properties across markets without financing differences"
            ]
        },
        "cash.on.cash": {
            "title": "Cash-on-Cash Return (CoC)",
            "content": [
                "CoC = Annual Pre-Tax Cash Flow / Total Cash Invested",
                "",
                "Annual Pre-Tax Cash Flow = NOI − Annual Debt Service (mortgage payments)",
                "Total Cash Invested = Down payment + Closing costs + Initial repairs",
                "",
                "EXAMPLE:",
                "  NOI: €16,000",
                "  Annual mortgage: €12,000",
                "  Cash flow: €4,000",
                "  Cash invested: €60,000 (down) + €5,000 (closing) + €10,000 (repairs) = €75,000",
                "  CoC = €4,000 / €75,000 = 5.3%",
                "",
                "BENCHMARKS:",
                "  • 8-12%: Good",
                "  • 12-20%: Excellent",
                "  • 20%+: Exceptional (often higher risk)",
                "",
                "WHY IT MATTERS: Measures actual return on YOUR cash, not the property value"
            ]
        },
        "dscr": {
            "title": "DSCR (Debt Service Coverage Ratio)",
            "content": [
                "DSCR = NOI / Annual Debt Service",
                "",
                "Annual Debt Service = Principal + Interest payments for the year",
                "",
                "LENDER REQUIREMENTS:",
                "  • Conventional: > 1.25 (often 1.25-1.35)",
                "  • DSCR loans: > 1.0 (some go to 0.75 with higher rate)",
                "  • Target for safety: > 1.5",
                "",
                "EXAMPLE:",
                "  NOI: €16,000",
                "  Annual debt service: €12,000",
                "  DSCR = €16,000 / €12,000 = 1.33 ✓",
                "",
                "MEANING: Property generates 1.33x the mortgage payment. Comfortable buffer."
            ]
        },
        "grm": {
            "title": "GRM (Gross Rent Multiplier)",
            "content": [
                "GRM = Purchase Price / Gross Annual Rent",
                "",
                "LOWER IS BETTER — means you pay less per unit of rental income.",
                "",
                "EXAMPLE:",
                "  Purchase price: €250,000",
                "  Annual rent: €24,000",
                "  GRM = €250,000 / €24,000 = 10.4",
                "",
                "BENCHMARKS (varies by market):",
                "  • < 8: Excellent",
                "  • 8-12: Good",
                "  • 12-15: Average",
                "  • > 15: Expensive relative to rent",
                "",
                "LIMITATION: Ignores expenses, vacancies, financing. Use for quick screening only."
            ]
        }
    }

    # Determine which calculation the user asked about
    lesson_key = None
    if "cap rate" in query_lower:
        lesson_key = "cap rate"
    elif "cash.on.cash" in query_lower or "cash on cash" in query_lower or "coc" in query_lower:
        lesson_key = "cash.on.cash"
    elif "dscr" in query_lower:
        lesson_key = "dscr"
    elif "grm" in query_lower:
        lesson_key = "grm"

    if lesson_key and lesson_key in lessons:
        lesson = lessons[lesson_key]
        return {
            "answer": f"Here's how to calculate {lesson_key.upper()}: {lesson['content'][0]}",
            "lesson": lesson,
            "ui_action": "show_lesson"
        }

    # Default: show all
    all_lessons = {k: v for k, v in lessons.items()}
    return {
        "answer": "Here are the key real estate calculations. Ask about a specific one: 'how to calculate cap rate', 'explain cash on cash', 'what is DSCR', 'GRM formula'.",
        "lesson": {"title": "Real Estate Math Reference", "modules": all_lessons},
        "ui_action": "show_lesson"
    }


def _handle_comps_only(ctx) -> Dict[str, Any]:
    """Handle comps-only request."""
    session_id = getattr(ctx, 'session_id', 'default')
    flow = QuestionFlow()
    result = flow.start(strategy_filter=["Comps Only"], session_id=session_id)
    _question_flows[session_id] = flow

    # Add step to session for test compatibility
    _sessions[session_id] = {
        "strategy_filter": ["Comps Only"],
        "started_at": "now",
        "step": 1
    }

    return {
        "action": "question",
        "answer": "I'll find comparable sales for your property. Let me gather the details first.",
        "question_flow": result,
        "ui_action": "show_question_card"
    }


def _handle_analyze_start(ctx, strategy_filter: Optional[List[str]] = None) -> Dict[str, Any]:
    """Start full property analysis with question flow."""
    flow = QuestionFlow()
    session_id = getattr(ctx, 'session_id', 'default')
    result = flow.start(strategy_filter=strategy_filter, session_id=session_id)
    _question_flows[session_id] = flow

    # Store strategy filter in session (include step for test compatibility)
    _sessions[session_id] = {
        "strategy_filter": strategy_filter,
        "started_at": "now",
        "step": 1
    }

    prefix = ""
    if strategy_filter:
        prefix = f"Starting {strategy_filter[0]} analysis. "

    return {
        "action": "question",
        "answer": f"{prefix}I'll ask 8 questions to build your property profile.",
        "question_flow": result,
        "ui_action": "show_question_card"
    }


def _get_session(session_id: str) -> Dict[str, Any]:
    """Get session data, creating if needed."""
    if session_id not in _sessions:
        _sessions[session_id] = {}
    return _sessions[session_id]


def _clear_session(session_id: str) -> None:
    """Clear session data."""
    if session_id in _sessions:
        del _sessions[session_id]
    if session_id in _question_flows:
        del _question_flows[session_id]


# Export for testing
__all__ = [
    "matches", "handle", "NAME", "ORDER", "ABILITY",
    "_get_session", "_clear_session"
]