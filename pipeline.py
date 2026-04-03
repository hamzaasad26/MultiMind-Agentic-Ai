"""
pipeline.py — MetaGPT-style multi-agent pipeline orchestrator.

This is the core of the baseline system. It implements the fixed 4-stage
pipeline from MetaGPT (Zhang et al., 2023):

    Issue → Planner → Coder → Executor → Tester → Result

ARCHITECTURE DECISIONS (baseline, by design):
  - Agents communicate via plain text strings concatenated into a growing
    context — no structured state object.
  - The pipeline is fixed: always runs all 4 stages in order.
  - On failure, the Executor retries (fixed loop). The Planner is NEVER
    re-invoked based on Executor/Tester feedback.
  - Only pass/fail is measured. No agent-level performance metrics.

These are the limitations your improved system should address.
"""

from __future__ import annotations
import json
import os
import time
from datetime import datetime
from dataclasses import dataclass, field, asdict

from agents.planner import PlannerAgent
from agents.coder import CoderAgent
from agents.executor import ExecutorAgent
from agents.tester import TesterAgent
from config import config


@dataclass
class AgentMessage:
    """
    Represents one agent's output in the pipeline.

    BASELINE NOTE: In the baseline, this is just a labelled string.
    No structured fields, no schema validation, no type safety.
    The 'content' field is always a raw string — the next agent must
    parse it manually, introducing fragility.
    """
    agent: str
    content: str          # Plain text — the baseline limitation
    timestamp: float = field(default_factory=time.time)
    tokens_used: int = 0


@dataclass
class PipelineResult:
    """Final result of one pipeline run."""
    issue_id: str
    passed: bool
    confidence: str
    summary: str
    iterations: int
    duration: float
    agent_messages: list[AgentMessage] = field(default_factory=list)
    limitations_observed: list[str] = field(default_factory=list)
    agent_stats: list[dict] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict:
        d = asdict(self)
        d["agent_messages"] = [
            {"agent": m.agent, "content": m.content, "timestamp": m.timestamp}
            for m in self.agent_messages
        ]
        return d


class BaselinePipeline:
    """
    MetaGPT-style fixed 4-stage pipeline.

    Usage:
        pipeline = BaselinePipeline(verbose=True)
        result = pipeline.run(issue)
        print(result.passed, result.summary)
    """

    STAGE_NAMES = ["Planner", "Coder", "Executor", "Tester"]

    def __init__(self, verbose: bool = False, dry_run: bool = False):
        self.verbose = verbose
        self.dry_run = dry_run
        self._init_agents()

    def _init_agents(self):
        kwargs = {"verbose": self.verbose, "dry_run": self.dry_run}
        self.planner = PlannerAgent(**kwargs)
        self.coder = CoderAgent(**kwargs)
        self.executor = ExecutorAgent(
            **kwargs,
            max_retries=config.MAX_RETRIES,
        )
        self.tester = TesterAgent(**kwargs)

    def run(self, issue: dict, on_stage: callable | None = None) -> PipelineResult:
        """
        Run the full pipeline for one issue.

        Args:
            issue:     Issue dict from data/issues.py.
            on_stage:  Optional callback(stage_name, message) for progress reporting.

        Returns:
            PipelineResult with pass/fail, messages, and observed limitations.
        """
        start = time.time()
        messages: list[AgentMessage] = []

        # Reset all agents (clear LLM conversation history between runs)
        for agent in [self.planner, self.coder, self.executor, self.tester]:
            agent.reset()

        def notify(stage: str, text: str):
            if on_stage:
                on_stage(stage, text)
            if self.verbose:
                print(f"\n{'='*60}")
                print(f"[{stage}]")
                print(text[:500] + ("..." if len(text) > 500 else ""))

        try:
            # ── Stage 1: PLANNER ─────────────────────────────────────────
            # Input: plain text issue description
            # Output: plain text subtask list
            # LIMITATION: unstructured handoff
            issue_context = self._format_issue_as_text(issue)
            notify("Planner", f"Analysing issue: {issue['id']}")

            planner_output = self.planner.run(issue_context)
            messages.append(AgentMessage(
                agent="Planner",
                content=planner_output,
                tokens_used=self.planner.stats["total_tokens"],
            ))
            notify("Planner", planner_output)

            # ── Stage 2: CODER ────────────────────────────────────────────
            # Input: issue context + planner output (concatenated plain text)
            # Output: plain text patch (unified diff)
            # LIMITATION: Coder re-reads issue, redundant analysis

            # BASELINE: context is just concatenated strings — no structure
            coder_context = (
                f"=== ISSUE ===\n{issue_context}\n\n"
                f"=== PLANNER OUTPUT ===\n{planner_output}"
            )
            notify("Coder", "Generating patch from subtasks...")

            coder_output = self.coder.run(coder_context)
            messages.append(AgentMessage(
                agent="Coder",
                content=coder_output,
                tokens_used=self.coder.stats["total_tokens"],
            ))
            notify("Coder", coder_output)

            # ── Stage 3: EXECUTOR ─────────────────────────────────────────
            # Input: all prior outputs concatenated as plain text
            # Output: plain text test result
            # LIMITATION: fixed retry loop, no replanning on failure

            executor_context = (
                f"=== ISSUE ===\n{issue_context}\n\n"
                f"=== PLANNER OUTPUT ===\n{planner_output}\n\n"
                f"=== CODER OUTPUT ===\n{coder_output}\n\n"
                f"=== TEST PATCH ===\n{issue.get('test_patch', 'No test patch provided.')}"
            )
            notify("Executor", "Applying patch and running tests...")

            executor_output = self.executor.run(executor_context)
            messages.append(AgentMessage(
                agent="Executor",
                content=executor_output,
                tokens_used=self.executor.stats["total_tokens"],
            ))
            notify("Executor", executor_output)

            # ── Stage 4: TESTER ───────────────────────────────────────────
            # Input: full pipeline context (all prior outputs)
            # Output: final PASS/FAIL report
            # LIMITATION: can only report, cannot trigger replanning

            tester_context = (
                f"=== ISSUE ===\n{issue_context}\n\n"
                f"=== PLANNER OUTPUT ===\n{planner_output}\n\n"
                f"=== CODER OUTPUT ===\n{coder_output}\n\n"
                f"=== EXECUTOR OUTPUT ===\n{executor_output}"
            )
            notify("Tester", "Verifying final result...")

            tester_output = self.tester.run(tester_context)
            messages.append(AgentMessage(
                agent="Tester",
                content=tester_output,
                tokens_used=self.tester.stats["total_tokens"],
            ))
            notify("Tester", tester_output)

            # Parse tester result
            parsed = self.tester.parse_result(tester_output)

            return PipelineResult(
                issue_id=issue["id"],
                passed=parsed["passed"],
                confidence=parsed["confidence"],
                summary=parsed["summary"],
                iterations=self.executor.attempt_count,
                duration=round(time.time() - start, 2),
                agent_messages=messages,
                limitations_observed=parsed.get("limitations", []),
                agent_stats=[a.stats for a in [self.planner, self.coder,
                                               self.executor, self.tester]],
            )

        except Exception as exc:
            return PipelineResult(
                issue_id=issue["id"],
                passed=False,
                confidence="LOW",
                summary=f"Pipeline error: {exc}",
                iterations=getattr(self.executor, "attempt_count", 0),
                duration=round(time.time() - start, 2),
                agent_messages=messages,
                error=str(exc),
            )

    def _format_issue_as_text(self, issue: dict) -> str:
        """
        Format an issue dict as plain text for the Planner.

        BASELINE NOTE: This is a plain text serialisation — no structured
        fields, no schema. The Planner agent has to extract information by
        reading natural language, introducing potential misalignment.
        """
        return (
            f"Issue ID: {issue['id']}\n"
            f"Repository: {issue['repo']}\n"
            f"Title: {issue['title']}\n\n"
            f"Description:\n{issue['description']}\n\n"
            f"Hints:\n{issue.get('hints', 'No hints provided.')}\n\n"
            f"Expected files to modify: {', '.join(issue.get('expected_files', ['unknown']))}\n"
            f"Difficulty: {issue.get('difficulty', 'unknown')}"
        )


def save_result(result: PipelineResult, output_dir: str) -> str:
    """Save a PipelineResult to a JSON file. Returns the file path."""
    os.makedirs(output_dir, exist_ok=True)
    filepath = os.path.join(output_dir, f"{result.issue_id}.json")
    with open(filepath, "w") as f:
        json.dump(result.to_dict(), f, indent=2)
    return filepath


def save_summary(results: list[PipelineResult], output_dir: str) -> str:
    """Save an aggregate summary of all results."""
    os.makedirs(output_dir, exist_ok=True)
    passed = sum(1 for r in results if r.passed)
    total = len(results)

    summary = {
        "timestamp": datetime.now().isoformat(),
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "resolve_rate": round(passed / total, 3) if total > 0 else 0,
        "avg_iterations": round(sum(r.iterations for r in results) / total, 2) if total else 0,
        "avg_duration": round(sum(r.duration for r in results) / total, 2) if total else 0,
        "issues": [
            {
                "id": r.issue_id,
                "passed": r.passed,
                "confidence": r.confidence,
                "iterations": r.iterations,
                "duration": r.duration,
                "summary": r.summary,
            }
            for r in results
        ],
        "baseline_note": (
            "This is the MetaGPT-style baseline. Known limitations: "
            "inconsistent context (plain text handoffs), redundancy (repeated analysis), "
            "cascading errors (failures detected late), no dynamic replanning, "
            "no coordination metrics."
        ),
    }

    filepath = os.path.join(output_dir, "summary.json")
    with open(filepath, "w") as f:
        json.dump(summary, f, indent=2)
    return filepath
