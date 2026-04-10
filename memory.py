"""
memory.py — Shared state schema for MultiMind.
This TypedDict is the single object that flows through every node in the graph.
Every agent reads from it and writes back to it.
"""

from typing import TypedDict, Optional, List


class AgentState(TypedDict):
    # ── INPUT ──────────────────────────────────────────────────────────────
    buggy_code: str          # raw source of the broken file
    error_description: str   # user-supplied error message / traceback
    file_name: str           # original filename (for output)

    # ── PLANNER OUTPUT ─────────────────────────────────────────────────────
    bug_location: str        # e.g. "line 42, function calculate_total"
    bug_type: str            # e.g. "off-by-one", "type error", "null reference"
    repair_plan: str         # step-by-step natural language plan

    # ── CODER OUTPUT ───────────────────────────────────────────────────────
    fixed_code: str          # full source after the fix is applied
    diff_summary: str        # short human-readable summary of changes made

    # ── TESTER OUTPUT ──────────────────────────────────────────────────────
    test_results: str        # stdout/stderr from running the fixed code
    tests_passed: bool       # True if no exceptions / all assertions pass

    # ── REVIEWER OUTPUT ────────────────────────────────────────────────────
    review_score: int        # 0-10 quality score
    review_feedback: str     # reviewer comments
    approved: bool           # True = done, False = send back to Planner

    # ── ORCHESTRATION ──────────────────────────────────────────────────────
    iteration: int           # how many retry loops have run
    messages: List[str]      # running log of agent actions (for the paper)
    final_output: str        # assembled final report