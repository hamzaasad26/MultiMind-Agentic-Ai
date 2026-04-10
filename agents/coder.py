"""
agents/coder.py — Coder Agent
Receives the repair plan from the Planner, rewrites the buggy code,
and writes the fixed version + a diff summary into shared state.
"""

import os
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from dotenv import load_dotenv
from tools.file_tools import make_diff_summary, parse_ast

load_dotenv()

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.1,   # very low — we want deterministic code output
    api_key=os.getenv("GROQ_API_KEY")
)

SYSTEM_PROMPT = """You are an expert Python developer. You will receive:
1. The original buggy Python code
2. A structured repair plan produced by a senior engineer

Your job is to implement the fix exactly as described in the plan.

Rules:
- Return ONLY the complete fixed Python code inside a ```python block
- Do NOT add explanations, comments about what you changed, or any text outside the code block
- Preserve all original functionality not related to the bug
- Keep the same overall structure, imports, and function signatures
- The fix must be minimal — change only what is needed"""


def coder_node(state: dict) -> dict:
    """
    LangGraph node function for the Coder agent.
    """
    messages_log = state.get("messages", [])

    user_message = f"""ORIGINAL BUGGY CODE:
```python
{state['buggy_code']}
```

REPAIR PLAN:
{state['repair_plan']}

BUG LOCATION: {state['bug_location']}
BUG TYPE: {state['bug_type']}

Implement the fix now. Return only the complete corrected Python code."""

    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_message)
    ])

    fixed_code = _extract_code(response.content)

    # Validate syntax before proceeding
    syntax_check = parse_ast(fixed_code)
    if syntax_check != "OK":
        # Syntax error in generated code — flag it and pass raw buggy code
        # so the Tester catches it and Reviewer sends back for retry
        fixed_code = state["buggy_code"]
        diff_summary = f"Coder produced invalid syntax: {syntax_check}. Reverting to original."
    else:
        diff_summary = make_diff_summary(state["buggy_code"], fixed_code)

    log_entry = f"[Coder] Fix applied. Syntax: {syntax_check}"
    messages_log.append(log_entry)
    print(f"\n{'='*60}")
    print(log_entry)
    print(f"Diff summary:\n{diff_summary}")
    print('='*60)

    return {
        **state,
        "fixed_code":   fixed_code,
        "diff_summary": diff_summary,
        "messages":     messages_log,
    }


def _extract_code(text: str) -> str:
    """Pull the Python code block out of the LLM response."""
    if "```python" in text:
        start = text.index("```python") + len("```python")
        end   = text.index("```", start)
        return text[start:end].strip()
    if "```" in text:
        start = text.index("```") + 3
        end   = text.index("```", start)
        return text[start:end].strip()
    # No fences — return the whole response (might still be valid code)
    return text.strip()