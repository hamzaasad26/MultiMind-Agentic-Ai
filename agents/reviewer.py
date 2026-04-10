"""
agents/reviewer.py — Reviewer Agent
Scores the fix on multiple dimensions and decides: approve or retry.
This is the gatekeeper — its approved=True/False drives the graph routing.
"""

import os
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from dotenv import load_dotenv

load_dotenv()

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.2,
    api_key=os.getenv("GROQ_API_KEY")
)

MAX_ITERATIONS = 3   # hard cap on retry loops

SYSTEM_PROMPT = """You are a lead engineer conducting a final code review.
You will receive the original buggy code, the fixed code, test results, and a diff summary.

Score the fix and decide whether to approve it or send it back for revision.

Respond in EXACTLY this format:

SCORE: <integer 0-10>
CORRECTNESS: <0-10 — does it fix the actual bug?>
CODE_QUALITY: <0-10 — is the code clean, readable, minimal?>
TEST_CONFIDENCE: <0-10 — how confident are you the tests prove it works?>
APPROVED: <YES or NO>
FEEDBACK: <2-3 sentences. If NO, explain exactly what needs to change.>

Approve (YES) if SCORE >= 7 AND tests passed. Otherwise reject (NO)."""


def reviewer_node(state: dict) -> dict:
    """
    LangGraph node function for the Reviewer agent.
    """
    messages_log = state.get("messages", [])
    iteration    = state.get("iteration", 1)

    # Force approval after MAX_ITERATIONS to avoid infinite loops
    if iteration > MAX_ITERATIONS:
        log_entry = f"[Reviewer] Max iterations ({MAX_ITERATIONS}) reached. Force-approving best attempt."
        messages_log.append(log_entry)
        print(f"\n{'='*60}\n{log_entry}\n{'='*60}")
        return {
            **state,
            "approved":       True,
            "review_score":   5,
            "review_feedback": "Max retries reached. Best available fix returned.",
            "messages":       messages_log,
            "final_output":   _build_final_output(state),
        }

    user_message = f"""ORIGINAL BUGGY CODE:
```python
{state['buggy_code']}
```

FIXED CODE:
```python
{state.get('fixed_code', '(no fix generated)')}
```

DIFF SUMMARY:
{state.get('diff_summary', 'N/A')}

TEST RESULTS:
{state.get('test_results', 'No tests run.')}

ERROR THAT NEEDED FIXING:
{state['error_description']}

Review and score this fix."""

    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_message)
    ])

    raw      = response.content.strip()
    score    = _extract_int(raw, "SCORE")
    approved = _extract_field(raw, "APPROVED").upper() == "YES"
    feedback = _extract_field(raw, "FEEDBACK")

    # Also respect the tester — if tests failed, don't approve regardless of score
    if not state.get("tests_passed", False) and approved:
        approved = False
        feedback += " (Auto-rejected: tests did not pass.)"

    log_entry = (
        f"[Reviewer | iter={iteration}] "
        f"Score: {score}/10 | {'APPROVED' if approved else 'REJECTED'}"
    )
    messages_log.append(log_entry)
    print(f"\n{'='*60}")
    print(log_entry)
    print(f"Feedback: {feedback}")
    print('='*60)

    return {
        **state,
        "review_score":    score,
        "review_feedback": feedback,
        "approved":        approved,
        "messages":        messages_log,
        "final_output":    _build_final_output(state) if approved else "",
    }


def _build_final_output(state: dict) -> str:
    """Assemble the final human-readable report."""
    lines = [
        "=" * 60,
        "MULTIMIND — FINAL REPAIR REPORT",
        "=" * 60,
        f"File:        {state.get('file_name', 'unknown')}",
        f"Bug type:    {state.get('bug_type', 'unknown')}",
        f"Location:    {state.get('bug_location', 'unknown')}",
        f"Iterations:  {state.get('iteration', '?')}",
        f"Score:       {state.get('review_score', '?')}/10",
        "",
        "── REPAIR PLAN ──────────────────────────────────────",
        state.get("repair_plan", "N/A"),
        "",
        "── DIFF SUMMARY ─────────────────────────────────────",
        state.get("diff_summary", "N/A"),
        "",
        "── TEST RESULTS ─────────────────────────────────────",
        state.get("test_results", "N/A"),
        "",
        "── REVIEWER FEEDBACK ────────────────────────────────",
        state.get("review_feedback", "N/A"),
        "",
        "── FIXED CODE ───────────────────────────────────────",
        state.get("fixed_code", "N/A"),
        "=" * 60,
    ]
    return "\n".join(lines)


def _extract_field(text: str, field: str) -> str:
    for line in text.splitlines():
        if line.startswith(f"{field}:"):
            return line[len(f"{field}:"):].strip()
    return "Unknown"


def _extract_int(text: str, field: str) -> int:
    val = _extract_field(text, field)
    try:
        return int(val.split()[0])
    except (ValueError, IndexError):
        return 0