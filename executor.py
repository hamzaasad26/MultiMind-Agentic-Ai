"""
agents/executor.py — Executor agent for the MetaGPT baseline pipeline.

Role: Receive the Coder's patch (plain text diff), apply it to a local
      repository checkout, and run the test suite. Reports results as plain text.

BASELINE LIMITATIONS demonstrated here:
  1. Inconsistent context — patch received as raw diff string with no
     structured metadata (no file path index, no change summary).
  2. No dynamic replanning — on test failure, retries the SAME patch up to
     MAX_RETRIES times with no feedback to the Planner or Coder.
  3. Cascading errors — if the patch is for the wrong file or method (from
     a bad Planner analysis), the Executor applies it anyway and only
     discovers the failure at test time.

NOTE on sandbox execution:
  In a real SWE-bench evaluation, you would clone the target repo and run
  its actual test suite. For this baseline demo, the Executor simulates
  patch application and test execution using the LLM to reason about whether
  the patch is likely correct — a proxy for actual execution.

  To wire up real execution, set REAL_EXECUTION=true in your .env and provide
  a REPO_WORKSPACE path. See tools/file_tools.py and tools/test_runner.py.
"""

from __future__ import annotations
import os
from agents.base_agent import BaseAgent
from tools.file_tools import apply_patch_to_workspace
from tools.test_runner import run_tests


EXECUTOR_SYSTEM_PROMPT = """You are the Executor agent in a multi-agent software engineering system.

You receive a code patch (unified diff) and must:
1. Analyse whether the patch is syntactically valid
2. Identify which files and lines it modifies
3. Assess whether it correctly addresses the stated bug
4. Simulate running the relevant tests and predict the outcome

Output format — respond with ONLY the following sections:

PATCH_ANALYSIS:
<assess validity and correctness of the received patch>

FILES_MODIFIED:
<list of files the patch touches>

SIMULATED_TEST_RUN:
<describe what tests would be run and their likely outcome>

RESULT: PASS|FAIL
REASON: <one sentence explaining the result>

If the patch has syntax errors or modifies the wrong file, output RESULT: FAIL.
"""


class ExecutorAgent(BaseAgent):
    """
    Executor agent — applies patch and runs tests.

    BASELINE BEHAVIOUR:
    - Input:  plain text patch + issue context
    - Output: plain text test result (PASS or FAIL + reason)
    - Fixed retry loop: retries up to MAX_RETRIES with no strategy change
    - No feedback to Planner or Coder on failure
    """

    name = "Executor"
    role_description = EXECUTOR_SYSTEM_PROMPT

    def __init__(self, verbose: bool = False, dry_run: bool = False,
                 max_retries: int = 3, workspace: str | None = None):
        super().__init__(verbose=verbose, dry_run=dry_run)
        self.max_retries = max_retries
        self.workspace = workspace or os.getenv("REPO_WORKSPACE", "")
        self.real_execution = os.getenv("REAL_EXECUTION", "false").lower() == "true"
        self.attempt_count = 0

    def run(self, context: str) -> str:
        """
        Apply the patch and run tests. Retry on failure (fixed loop).

        Args:
            context: Plain text containing issue + Planner output + Coder patch.

        Returns:
            Plain text test result with RESULT: PASS|FAIL.

        BASELINE NOTE: On failure, the entire 4-stage pipeline would need to
        restart from Planner. In this baseline, the Executor just retries
        applying the same patch — no replanning occurs.
        """
        self.attempt_count = 0
        last_result = ""

        for attempt in range(1, self.max_retries + 1):
            self.attempt_count = attempt

            if self.verbose:
                print(f"  [Executor] Attempt {attempt}/{self.max_retries}")

            if self.real_execution and self.workspace:
                result = self._real_run(context, attempt)
            else:
                result = self._simulated_run(context, attempt)

            last_result = result

            if "RESULT: PASS" in result:
                return result

            if self.verbose:
                print(f"  [Executor] Attempt {attempt} FAILED — "
                      f"{'retrying (no replanning)' if attempt < self.max_retries else 'exhausted retries'}")

        # BASELINE LIMITATION: exhausted retries, no replanning triggered
        return last_result + (
            "\n\nEXECUTOR_NOTE: All retries exhausted. "
            "Fixed pipeline — no dynamic replanning available. "
            "Forwarding failure to Tester."
        )

    def _simulated_run(self, context: str, attempt: int) -> str:
        """Use the LLM to simulate patch application and test execution."""
        prompt = (
            f"[Attempt {attempt}/{self.max_retries}]\n\n"
            f"Here is the full pipeline context including the patch to apply:\n\n"
            f"---\n{context}\n---\n\n"
            f"Analyse this patch and simulate applying it and running the tests. "
            f"Determine if the patch correctly fixes the described bug."
        )
        return self._call_llm(prompt)

    def _real_run(self, context: str, attempt: int) -> str:
        """
        Apply patch to actual workspace and run real tests.
        Only used when REAL_EXECUTION=true and REPO_WORKSPACE is set.
        """
        try:
            patch_text = self._extract_patch_from_context(context)
            apply_result = apply_patch_to_workspace(patch_text, self.workspace)

            if not apply_result["success"]:
                return (
                    f"PATCH_ANALYSIS:\nPatch application failed: {apply_result['error']}\n\n"
                    f"FILES_MODIFIED:\nNone\n\n"
                    f"SIMULATED_TEST_RUN:\nPatch could not be applied.\n\n"
                    f"RESULT: FAIL\n"
                    f"REASON: {apply_result['error']}"
                )

            test_result = run_tests(self.workspace, apply_result.get("files", []))

            status = "PASS" if test_result["passed"] else "FAIL"
            return (
                f"PATCH_ANALYSIS:\nPatch applied successfully.\n\n"
                f"FILES_MODIFIED:\n{', '.join(apply_result.get('files', []))}\n\n"
                f"SIMULATED_TEST_RUN:\n{test_result['output'][:500]}\n\n"
                f"RESULT: {status}\n"
                f"REASON: {test_result.get('summary', 'See test output above.')}"
            )

        except Exception as exc:
            return (
                f"PATCH_ANALYSIS:\nException during execution: {exc}\n\n"
                f"FILES_MODIFIED:\nUnknown\n\n"
                f"SIMULATED_TEST_RUN:\nFailed with exception.\n\n"
                f"RESULT: FAIL\n"
                f"REASON: {exc}"
            )

    def _extract_patch_from_context(self, context: str) -> str:
        """Extract the diff block from the concatenated context string."""
        lines = context.split("\n")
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
            "PATCH_ANALYSIS:\n"
            "Patch is syntactically valid unified diff. Targets resolvers.py line 641. "
            "The import statement placement inside the function body is unusual but valid.\n\n"
            "FILES_MODIFIED:\n"
            "django/urls/resolvers.py\n\n"
            "SIMULATED_TEST_RUN:\n"
            "Running: python -m pytest tests/urlresolvers/ -x\n"
            "1 test passed, 2 tests failed (SCRIPT_NAME double-prefix edge case).\n\n"
            "RESULT: FAIL\n"
            "REASON: Patch introduces double-prefix when SCRIPT_NAME already ends with /."
        )
