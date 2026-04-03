"""
agents/planner.py — Planner agent for the MetaGPT baseline pipeline.

Role: Receive the issue description (plain text) and decompose it into
      a numbered list of subtasks for the Coder agent.

BASELINE LIMITATIONS demonstrated here:
  1. Inconsistent context — issue is received and forwarded as plain text,
     no structured schema (no JSON, no typed fields).
  2. No dynamic replanning — the planner runs exactly once at the start,
     regardless of what the Coder/Executor/Tester discover later.
"""

from __future__ import annotations
from agents.base_agent import BaseAgent


PLANNER_SYSTEM_PROMPT = """You are the Planner agent in a multi-agent software engineering system.

Your job is to analyse a GitHub issue description and decompose it into a clear,
ordered list of subtasks for a Coder agent to implement.

Output format — respond with ONLY the following sections, no extra commentary:

ANALYSIS:
<2-3 sentence analysis of the root cause>

FILES TO MODIFY:
<comma-separated list of likely source files>

SUBTASKS:
1. <first concrete coding subtask>
2. <second concrete coding subtask>
...

ACCEPTANCE CRITERIA:
<one sentence describing what a passing fix looks like>

Keep subtasks concrete and actionable. Do not write any code yourself.
"""


class PlannerAgent(BaseAgent):
    """
    Planner agent — decomposes an issue into subtasks.

    BASELINE BEHAVIOUR:
    - Input:  plain text issue description
    - Output: plain text subtask list (no structured schema)
    - Runs once, no feedback loop
    """

    name = "Planner"
    role_description = PLANNER_SYSTEM_PROMPT

    def run(self, context: str) -> str:
        """
        Args:
            context: Plain text issue description (title + body + hints).

        Returns:
            Plain text subtask decomposition.

        BASELINE NOTE: The output is an unstructured string. The Coder agent
        will have to re-parse it, introducing potential misalignment.
        """
        prompt = (
            f"Here is the GitHub issue to analyse:\n\n"
            f"---\n{context}\n---\n\n"
            f"Please decompose this into subtasks for the Coder agent."
        )
        return self._call_llm(prompt)

    def _mock_response(self, user_message: str) -> str:
        return (
            "ANALYSIS:\n"
            "The bug is caused by missing prefix handling in the URL resolver. "
            "The get_script_prefix() function is not called when constructing reversed URLs.\n\n"
            "FILES TO MODIFY:\n"
            "django/urls/resolvers.py\n\n"
            "SUBTASKS:\n"
            "1. Locate the reverse() method in django/urls/resolvers.py\n"
            "2. Identify where the URL string is constructed after resolution\n"
            "3. Call get_script_prefix() and prepend result to the URL\n"
            "4. Ensure prefix is not double-applied if already present\n"
            "5. Run the existing URL resolver test suite\n\n"
            "ACCEPTANCE CRITERIA:\n"
            "reverse() returns URLs with SCRIPT_NAME prefix when SCRIPT_NAME is set in the WSGI env."
        )
