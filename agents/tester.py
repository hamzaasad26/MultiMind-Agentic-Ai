"""
agents/tester.py — Tester Agent
Executes the fixed code, captures output/errors, and determines
whether the fix actually works. Updates test_results and tests_passed.
"""

import os
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from dotenv import load_dotenv
from tools.file_tools import execute_code

load_dotenv()

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.1,
    api_key=os.getenv("GROQ_API_KEY")
)

SYSTEM_PROMPT = """You are a QA engineer analyzing code execution results.
You will receive:
1. The fixed Python code
2. The original error description
3. Execution output (stdout + stderr)

Respond in EXACTLY this format:

PASS: <YES or NO>
REASON: <one sentence explaining why it passed or failed>
REGRESSION_RISK: <LOW | MEDIUM | HIGH — risk that the fix broke something else>"""


def tester_node(state: dict) -> dict:
    """
    LangGraph node function for the Tester agent.
    First executes the code directly, then uses LLM to interpret results.
    """
    messages_log = state.get("messages", [])
    fixed_code = state.get("fixed_code", state["buggy_code"])

    # ── Step 1: Actually run the code ─────────────────────────────────────
    exec_result = execute_code(fixed_code)

    stdout    = exec_result["stdout"].strip() or "(no stdout)"
    stderr    = exec_result["stderr"].strip() or "(no stderr)"
    exit_code = exec_result["exit_code"]
    timed_out = exec_result["timed_out"]

    raw_output = (
        f"Exit code: {exit_code}\n"
        f"Timed out: {timed_out}\n"
        f"STDOUT:\n{stdout}\n"
        f"STDERR:\n{stderr}"
    )

    # ── Step 2: LLM interprets what the execution result means ────────────
    user_message = f"""FIXED CODE:
```python
{fixed_code}
```

ORIGINAL ERROR DESCRIPTION:
{state['error_description']}

EXECUTION RESULT:
{raw_output}

Evaluate whether the fix resolved the described error."""

    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_message)
    ])

    raw = response.content.strip()
    passed          = _extract_field(raw, "PASS").upper() == "YES"
    reason          = _extract_field(raw, "REASON")
    regression_risk = _extract_field(raw, "REGRESSION_RISK")

    test_results = (
        f"Execution output:\n{raw_output}\n\n"
        f"Tester verdict: {'PASS' if passed else 'FAIL'}\n"
        f"Reason: {reason}\n"
        f"Regression risk: {regression_risk}"
    )

    log_entry = (
        f"[Tester] {'PASS' if passed else 'FAIL'} | "
        f"Exit code: {exit_code} | Regression risk: {regression_risk}"
    )
    messages_log.append(log_entry)
    print(f"\n{'='*60}")
    print(log_entry)
    print(f"Reason: {reason}")
    print('='*60)

    return {
        **state,
        "test_results": test_results,
        "tests_passed": passed,
        "messages":     messages_log,
    }


def _extract_field(text: str, field: str) -> str:
    for line in text.splitlines():
        if line.startswith(f"{field}:"):
            return line[len(f"{field}:"):].strip()
    return "Unknown"