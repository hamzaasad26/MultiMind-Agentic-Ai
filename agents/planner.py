"""
agents/planner.py — Planner Agent
Reads the buggy code + error description, locates the bug,
classifies it, and writes a structured repair plan into shared state.
"""

import os
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from dotenv import load_dotenv

load_dotenv()

# ── LLM setup ─────────────────────────────────────────────────────────────────
llm = ChatGroq(
    model="llama-3.3-70b-versatile",   # free, fast, strong reasoning
    temperature=0.2,           # low temp = consistent structured output
    api_key=os.getenv("GROQ_API_KEY")
)

SYSTEM_PROMPT = """You are a senior software engineer specializing in bug diagnosis.
Your job is to analyze buggy Python code and an error description, then produce a
precise, structured repair plan.

You must respond in EXACTLY this format — no extra text before or after:

BUG_LOCATION: <function name and line range where the bug lives>
BUG_TYPE: <one of: syntax_error | type_error | logic_error | off_by_one | null_reference | import_error | runtime_error | other>
BUG_EXPLANATION: <1-2 sentences explaining what is wrong and why>
REPAIR_PLAN:
1. <first concrete step>
2. <second concrete step>
3. <third concrete step — add more if needed>

Be specific. Reference actual variable names and line numbers where possible."""


def planner_node(state: dict) -> dict:
    """
    LangGraph node function for the Planner agent.
    Reads state, calls LLM, parses structured output, updates state.
    """
    iteration = state.get("iteration", 0)
    messages_log = state.get("messages", [])

    # Build context — on retry, include reviewer feedback
    retry_context = ""
    if iteration > 0 and state.get("review_feedback"):
        retry_context = f"\n\nPREVIOUS ATTEMPT FEEDBACK:\n{state['review_feedback']}\nPlease adjust your repair plan accordingly."

    user_message = f"""BUGGY CODE ({state['file_name']}):
```python
{state['buggy_code']}
```

ERROR DESCRIPTION:
{state['error_description']}{retry_context}

Analyze and produce a repair plan."""

    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_message)
    ])

    raw = response.content.strip()

    # ── Parse the structured response ─────────────────────────────────────
    bug_location    = _extract_field(raw, "BUG_LOCATION")
    bug_type        = _extract_field(raw, "BUG_TYPE")
    bug_explanation = _extract_field(raw, "BUG_EXPLANATION")
    repair_plan     = _extract_repair_plan(raw)

    log_entry = (
        f"[Planner | iter={iteration}] "
        f"Located bug: {bug_location} | Type: {bug_type}"
    )
    messages_log.append(log_entry)
    print(f"\n{'='*60}")
    print(log_entry)
    print(f"Plan:\n{repair_plan}")
    print('='*60)

    return {
        **state,
        "bug_location":    bug_location,
        "bug_type":        bug_type,
        "repair_plan":     f"Bug explanation: {bug_explanation}\n\nSteps:\n{repair_plan}",
        "messages":        messages_log,
        "iteration":       iteration + 1,
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _extract_field(text: str, field: str) -> str:
    """Extract a single-line field value from the structured LLM response."""
    for line in text.splitlines():
        if line.startswith(f"{field}:"):
            return line[len(f"{field}:"):].strip()
    return "Not identified"


def _extract_repair_plan(text: str) -> str:
    """Extract everything after REPAIR_PLAN: as the plan block."""
    if "REPAIR_PLAN:" in text:
        return text.split("REPAIR_PLAN:", 1)[1].strip()
    return text  # fallback: return full response