"""
agents/tester.py — Tester agent for the MetaGPT baseline pipeline.

Role: Receive the Executor's test result (plain text) and make a final
      pass/fail determination. Reports the result with a structured summary.

BASELINE LIMITATIONS demonstrated here:
  1. No measurable coordination metrics — only success rate is recorded.
     Agent performance, token usage, and inter-agent communication quality
     are not tracked or used to improve future runs.
  2. Cascading errors — by the time the Tester sees a failure, the mistake
     has already propagated through Planner → Coder → Executor. The Tester
     can only report it, not recover from it.
  3. No dynamic replanning — on failure, the Tester reports FAIL and the
     pipeline ends. There is no mechanism to feed the failure reason back
     to the Planner to try a different approach.
"""

from __future__ import annotations
from agents.base_agent import BaseAgent


TESTER_SYSTEM_PROMPT = """You are the Tester agent in a multi-agent software engineering system.

You receive the full pipeline context (issue, plan, patch, executor output) and
produce a final verification report.

Your job is to:
1. Confirm or refute the Executor's result based on all available context
2. Identify any remaining issues or regressions
3. Produce a clear, structured final report

Output format — respond with ONLY the following sections:

VERIFICATION:
<assess whether the patch genuinely fixes the issue based on the full context>

REMAINING_ISSUES:
<list any problems, regressions, or edge cases not addressed — or "None">

LIMITATIONS_OBSERVED:
<list any baseline pipeline limitations you observed in this run>

FINAL_RESULT: PASS|FAIL
CONFIDENCE: HIGH|MEDIUM|LOW
SUMMARY: <one sentence final summary>
"""


class TesterAgent(BaseAgent):
    """
    Tester agent — makes the final pass/fail determination.

    BASELINE BEHAVIOUR:
    - Input:  full pipeline context (plain text) + Executor result
    - Output: structured final report with FINAL_RESULT: PASS|FAIL
    - No ability to trigger replanning on failure
    - Only records pass/fail — no richer metrics
    """

    name = "Tester"
    role_description = TESTER_SYSTEM_PROMPT

    def run(self, context: str) -> str:
        """
        Args:
            context: Full pipeline context string (all prior agent outputs concatenated).

        Returns:
            Plain text final report with FINAL_RESULT: PASS|FAIL.

        BASELINE NOTE: The Tester is the first agent to see the full picture,
        but it can only report — it cannot trigger replanning. Any cascading
        errors from early stages are already baked in.
        """
        prompt = (
            f"Here is the complete pipeline context for this issue:\n\n"
            f"---\n{context}\n---\n\n"
            f"Produce your final verification report. Be honest about whether "
            f"the patch genuinely fixes the issue."
        )
        return self._call_llm(prompt)

    def parse_result(self, tester_output: str) -> dict:
        """
        Parse the Tester's output into a structured result dict.

        Returns a dict with keys: passed, confidence, summary, limitations.
        """
        lines = tester_output.split("\n")
        result = {
            "passed": False,
            "confidence": "LOW",
            "summary": "",
            "limitations": [],
            "raw": tester_output,
        }

        in_limitations = False
        limitation_lines = []

        for line in lines:
            stripped = line.strip()

            if stripped.startswith("FINAL_RESULT:"):
                result["passed"] = "PASS" in stripped

            elif stripped.startswith("CONFIDENCE:"):
                for level in ("HIGH", "MEDIUM", "LOW"):
                    if level in stripped:
                        result["confidence"] = level
                        break

            elif stripped.startswith("SUMMARY:"):
                result["summary"] = stripped.replace("SUMMARY:", "").strip()

            elif stripped.startswith("LIMITATIONS_OBSERVED:"):
                in_limitations = True
                continue

            elif in_limitations:
                if stripped.startswith(("FINAL_RESULT:", "CONFIDENCE:", "SUMMARY:")):
                    in_limitations = False
                elif stripped and stripped != "None":
                    limitation_lines.append(stripped.lstrip("•-123456789. "))

        result["limitations"] = limitation_lines
        return result

    def _mock_response(self, user_message: str) -> str:
        return (
            "VERIFICATION:\n"
            "The patch modifies the correct file (resolvers.py) but introduces a "
            "regression: when SCRIPT_NAME already contains a trailing slash, the "
            "rstrip('/') call on the prefix combined with the leading '/' in the "
            "resolved URL produces a double-slash in some edge cases.\n\n"
            "REMAINING_ISSUES:\n"
            "- Double-slash edge case when SCRIPT_NAME ends with /\n"
            "- Import inside function body is inefficient (minor)\n\n"
            "LIMITATIONS_OBSERVED:\n"
            "- Planner passed subtasks as unstructured text; Coder had to re-parse\n"
            "- Executor retried 3 times with the same patch, no replanning\n"
            "- This failure was only detected at the Tester stage\n\n"
            "FINAL_RESULT: FAIL\n"
            "CONFIDENCE: HIGH\n"
            "SUMMARY: Patch targets the correct location but introduces a trailing-slash "
            "regression that causes 2 existing tests to fail."
        )
