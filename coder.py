"""
agents/coder.py — Coder agent for the MetaGPT baseline pipeline.

Role: Receive the Planner's plain-text subtask list and generate a code
      patch (unified diff format) to fix the issue.

BASELINE LIMITATIONS demonstrated here:
  1. Inconsistent context — receives subtasks as an unstructured string;
     must re-parse the Planner's output manually.
  2. Redundancy — the Coder often re-analyses the same code paths the
     Planner already described, duplicating work.
  3. Cascading errors — if the Planner's analysis was wrong, the Coder
     silently inherits and amplifies the mistake; no validation step.
"""

from __future__ import annotations
from agents.base_agent import BaseAgent


CODER_SYSTEM_PROMPT = """You are the Coder agent in a multi-agent software engineering system.

You receive a plain-text subtask list from a Planner agent and your job is to produce
a concrete code patch that fixes the described bug.

Output format — respond with ONLY the following sections:

REASONING:
<explain which subtask you are addressing and why your patch is correct>

PATCH:
```diff
--- a/<filepath>
+++ b/<filepath>
@@ -<line>,<count> +<line>,<count> @@
 <context line>
-<removed line>
+<added line>
 <context line>
```

NOTES:
<any important assumptions or caveats about the patch>

Rules:
- Produce a valid unified diff patch.
- Only patch the minimum lines necessary to fix the bug.
- Do not refactor unrelated code.
- Do not add new dependencies.
- Do not write tests (the Tester agent handles that).
"""


class CoderAgent(BaseAgent):
    """
    Coder agent — generates a patch from the Planner's subtask list.

    BASELINE BEHAVIOUR:
    - Input:  plain text subtask list (from Planner)
    - Output: plain text patch (unified diff) + reasoning notes
    - No validation of the Planner's analysis before patching
    """

    name = "Coder"
    role_description = CODER_SYSTEM_PROMPT

    def run(self, context: str) -> str:
        """
        Args:
            context: Plain text containing the original issue + Planner output.

        Returns:
            Plain text patch (unified diff) with reasoning.

        BASELINE NOTE: The Coder re-reads the issue description embedded in
        the context string — re-tracing work the Planner already did. This is
        the redundancy limitation in action.
        """
        prompt = (
            f"Here is the issue context and the Planner's subtask decomposition:\n\n"
            f"---\n{context}\n---\n\n"
            f"Generate a code patch to fix the issue. Follow the output format exactly."
        )
        return self._call_llm(prompt)

    def extract_patch(self, coder_output: str) -> str:
        """
        Extract just the diff block from the Coder's response.

        BASELINE NOTE: This parsing is fragile — relies on the LLM consistently
        formatting its output. Any deviation causes the Executor to fail.
        """
        lines = coder_output.split("\n")
        in_patch = False
        patch_lines = []

        for line in lines:
            if line.strip().startswith("```diff"):
                in_patch = True
                continue
            if in_patch and line.strip() == "```":
                break
            if in_patch:
                patch_lines.append(line)

        return "\n".join(patch_lines)

    def _mock_response(self, user_message: str) -> str:
        return (
            "REASONING:\n"
            "The Planner identified that get_script_prefix() is not called in reverse().\n"
            "I will patch the _route_to_regex helper to prepend the script prefix.\n\n"
            "PATCH:\n"
            "```diff\n"
            "--- a/django/urls/resolvers.py\n"
            "+++ b/django/urls/resolvers.py\n"
            "@@ -641,6 +641,8 @@ class URLResolver:\n"
            "     def reverse(self, lookup_view, *args, **kwargs):\n"
            "         result = self._reverse_with_prefix(lookup_view, '', *args, **kwargs)\n"
            "+        from django.urls import get_script_prefix\n"
            "+        result = get_script_prefix().rstrip('/') + result\n"
            "         return result\n"
            "```\n\n"
            "NOTES:\n"
            "This prepends the WSGI SCRIPT_NAME prefix to all reversed URLs. "
            "The rstrip('/') prevents double-slash when prefix ends with /."
        )
