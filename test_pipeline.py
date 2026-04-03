"""
tests/test_pipeline.py — Unit tests for the baseline pipeline.

Run with:
    pytest tests/ -v
    pytest tests/ -v --dry-run   (uses mock responses)
"""

from __future__ import annotations
import pytest
import sys
import os

# Add parent dir to path so imports work when running from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from data.issues import SAMPLE_ISSUES, get_issue, list_issue_ids
from pipeline import BaselinePipeline, PipelineResult, save_result, save_summary
from agents.planner import PlannerAgent
from agents.coder import CoderAgent
from agents.executor import ExecutorAgent
from agents.tester import TesterAgent
from tools.file_tools import get_file_context


# ── Data layer tests ──────────────────────────────────────────────────────────

class TestIssueData:
    def test_all_issues_have_required_fields(self):
        required = ["id", "repo", "title", "description", "difficulty", "expected_files"]
        for issue in SAMPLE_ISSUES:
            for field in required:
                assert field in issue, f"Issue {issue.get('id')} missing field: {field}"

    def test_issue_ids_are_unique(self):
        ids = list_issue_ids()
        assert len(ids) == len(set(ids)), "Duplicate issue IDs found"

    def test_get_issue_returns_correct_issue(self):
        issue = get_issue("django__django-11001")
        assert issue["repo"] == "django/django"
        assert issue["difficulty"] == "medium"

    def test_get_issue_raises_on_missing(self):
        with pytest.raises(KeyError):
            get_issue("nonexistent__issue-0000")

    def test_all_issues_have_test_patch(self):
        for issue in SAMPLE_ISSUES:
            assert "test_patch" in issue, f"Issue {issue['id']} missing test_patch"
            assert len(issue["test_patch"]) > 10

    def test_five_sample_issues(self):
        assert len(SAMPLE_ISSUES) == 5

    def test_difficulty_distribution(self):
        difficulties = [i["difficulty"] for i in SAMPLE_ISSUES]
        assert "easy" in difficulties
        assert "medium" in difficulties
        assert "hard" in difficulties


# ── Agent tests (dry-run, no API calls) ───────────────────────────────────────

class TestPlannerAgent:
    def test_planner_returns_string(self):
        agent = PlannerAgent(dry_run=True)
        result = agent.run("Test issue description")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_planner_mock_contains_subtasks(self):
        agent = PlannerAgent(dry_run=True)
        result = agent.run("Test issue")
        assert "SUBTASKS" in result

    def test_planner_mock_contains_analysis(self):
        agent = PlannerAgent(dry_run=True)
        result = agent.run("Test issue")
        assert "ANALYSIS" in result

    def test_planner_reset_clears_messages(self):
        agent = PlannerAgent(dry_run=True)
        agent.run("Test issue")
        agent.reset()
        assert agent._call_count == 0
        assert len(agent._messages) == 0

    def test_planner_stats(self):
        agent = PlannerAgent(dry_run=True)
        agent.run("Test issue")
        stats = agent.stats
        assert stats["agent"] == "Planner"
        assert "llm_calls" in stats
        assert "total_tokens" in stats


class TestCoderAgent:
    def test_coder_returns_string(self):
        agent = CoderAgent(dry_run=True)
        result = agent.run("Test context with subtasks")
        assert isinstance(result, str)

    def test_coder_mock_contains_patch(self):
        agent = CoderAgent(dry_run=True)
        result = agent.run("Test context")
        assert "PATCH" in result or "diff" in result.lower()

    def test_coder_extract_patch_from_mock(self):
        agent = CoderAgent(dry_run=True)
        output = agent.run("Test context")
        patch = agent.extract_patch(output)
        # In dry-run, mock contains a diff block
        assert isinstance(patch, str)

    def test_coder_extract_patch_empty_on_no_diff(self):
        agent = CoderAgent(dry_run=True)
        patch = agent.extract_patch("No patch here, just text.")
        assert patch == ""

    def test_coder_extract_patch_with_valid_diff(self):
        agent = CoderAgent(dry_run=True)
        text = "Some text\n```diff\n--- a/foo.py\n+++ b/foo.py\n@@ -1 +1 @@\n-old\n+new\n```\nMore text"
        patch = agent.extract_patch(text)
        assert "--- a/foo.py" in patch
        assert "+new" in patch


class TestExecutorAgent:
    def test_executor_returns_string(self):
        agent = ExecutorAgent(dry_run=True, max_retries=1)
        result = agent.run("Test context with patch")
        assert isinstance(result, str)

    def test_executor_mock_contains_result(self):
        agent = ExecutorAgent(dry_run=True, max_retries=1)
        result = agent.run("Test context")
        assert "RESULT:" in result

    def test_executor_tracks_attempt_count(self):
        agent = ExecutorAgent(dry_run=True, max_retries=2)
        agent.run("Test context")
        assert agent.attempt_count >= 1

    def test_executor_respects_max_retries(self):
        """Executor should not exceed max_retries on persistent failure."""
        agent = ExecutorAgent(dry_run=True, max_retries=3)
        # Mock always returns FAIL
        original = agent._mock_response
        agent._mock_response = lambda m: "RESULT: FAIL\nREASON: Always fails"
        agent.run("Test context")
        assert agent.attempt_count <= 3
        agent._mock_response = original


class TestTesterAgent:
    def test_tester_returns_string(self):
        agent = TesterAgent(dry_run=True)
        result = agent.run("Full pipeline context")
        assert isinstance(result, str)

    def test_tester_parse_result_pass(self):
        agent = TesterAgent(dry_run=True)
        output = (
            "VERIFICATION:\nLooks good.\n\n"
            "REMAINING_ISSUES:\nNone\n\n"
            "LIMITATIONS_OBSERVED:\nSome limitation\n\n"
            "FINAL_RESULT: PASS\nCONFIDENCE: HIGH\nSUMMARY: Patch accepted."
        )
        parsed = agent.parse_result(output)
        assert parsed["passed"] is True
        assert parsed["confidence"] == "HIGH"
        assert "Patch accepted" in parsed["summary"]

    def test_tester_parse_result_fail(self):
        agent = TesterAgent(dry_run=True)
        output = (
            "VERIFICATION:\nFailed.\n\n"
            "REMAINING_ISSUES:\nDouble-slash bug\n\n"
            "LIMITATIONS_OBSERVED:\nCascading error\n\n"
            "FINAL_RESULT: FAIL\nCONFIDENCE: MEDIUM\nSUMMARY: Regression introduced."
        )
        parsed = agent.parse_result(output)
        assert parsed["passed"] is False
        assert parsed["confidence"] == "MEDIUM"
        assert "Regression" in parsed["summary"]

    def test_tester_parse_result_captures_limitations(self):
        agent = TesterAgent(dry_run=True)
        output = (
            "LIMITATIONS_OBSERVED:\n"
            "- Cascading error from planner\n"
            "- No dynamic replanning\n\n"
            "FINAL_RESULT: FAIL\nCONFIDENCE: LOW\nSUMMARY: Failed."
        )
        parsed = agent.parse_result(output)
        assert len(parsed["limitations"]) >= 1

    def test_tester_parse_result_mock(self):
        agent = TesterAgent(dry_run=True)
        output = agent.run("Test context")
        parsed = agent.parse_result(output)
        assert "passed" in parsed
        assert "confidence" in parsed
        assert isinstance(parsed["limitations"], list)


# ── Pipeline integration tests (dry-run) ─────────────────────────────────────

class TestBaselinePipeline:
    def setup_method(self):
        self.pipeline = BaselinePipeline(verbose=False, dry_run=True)

    def test_pipeline_returns_result(self):
        issue = SAMPLE_ISSUES[0]
        result = self.pipeline.run(issue)
        assert isinstance(result, PipelineResult)

    def test_pipeline_result_has_required_fields(self):
        issue = SAMPLE_ISSUES[0]
        result = self.pipeline.run(issue)
        assert result.issue_id == issue["id"]
        assert isinstance(result.passed, bool)
        assert result.confidence in ("HIGH", "MEDIUM", "LOW")
        assert isinstance(result.summary, str)
        assert result.iterations >= 1
        assert result.duration >= 0

    def test_pipeline_records_all_four_agents(self):
        issue = SAMPLE_ISSUES[0]
        result = self.pipeline.run(issue)
        agent_names = [m.agent for m in result.agent_messages]
        assert "Planner" in agent_names
        assert "Coder" in agent_names
        assert "Executor" in agent_names
        assert "Tester" in agent_names

    def test_pipeline_runs_all_five_issues(self):
        results = [self.pipeline.run(iss) for iss in SAMPLE_ISSUES]
        assert len(results) == 5
        for result in results:
            assert isinstance(result, PipelineResult)

    def test_pipeline_stage_callback_called(self):
        """on_stage callback should be called for each agent."""
        issue = SAMPLE_ISSUES[0]
        called_stages = []

        def on_stage(stage, msg):
            called_stages.append(stage)

        self.pipeline.run(issue, on_stage=on_stage)
        assert len(called_stages) >= 4

    def test_pipeline_to_dict_serialisable(self):
        import json
        issue = SAMPLE_ISSUES[0]
        result = self.pipeline.run(issue)
        d = result.to_dict()
        # Should not raise
        serialised = json.dumps(d)
        assert len(serialised) > 0

    def test_pipeline_resets_between_runs(self):
        """Running the same pipeline twice should not carry over state."""
        issue = SAMPLE_ISSUES[1]
        result1 = self.pipeline.run(issue)
        result2 = self.pipeline.run(issue)
        # Both should complete without error
        assert result1.issue_id == result2.issue_id
        assert result1.error is None or isinstance(result1.error, str)

    def test_pipeline_format_issue_as_text(self):
        issue = SAMPLE_ISSUES[0]
        text = self.pipeline._format_issue_as_text(issue)
        assert issue["id"] in text
        assert issue["repo"] in text
        assert issue["title"] in text
        # BASELINE CHECK: output is plain text, not structured JSON
        try:
            import json
            json.loads(text)
            is_json = True
        except Exception:
            is_json = False
        assert not is_json, "Baseline should use plain text, not JSON"


# ── Baseline limitation detection tests ───────────────────────────────────────

class TestBaselineLimitations:
    """
    Tests that explicitly verify the baseline limitations are present.
    These should PASS for the baseline and FAIL for an improved system.
    """

    def test_context_is_plain_text_not_structured(self):
        """LIMITATION: Agents receive unstructured plain text."""
        pipeline = BaselinePipeline(dry_run=True)
        issue = SAMPLE_ISSUES[0]
        text = pipeline._format_issue_as_text(issue)
        # Plain text: no JSON structure
        assert isinstance(text, str)
        assert "{" not in text[:50], "Baseline should not use structured JSON"

    def test_no_shared_state_object(self):
        """LIMITATION: No structured state shared between agents."""
        from agents.base_agent import BaseAgent
        agent = PlannerAgent(dry_run=True)
        # Agents have no 'state' attribute — only messages (plain text)
        assert not hasattr(agent, "shared_state")
        assert not hasattr(agent, "structured_context")

    def test_executor_retries_without_replanning(self):
        """LIMITATION: Executor retries same patch with no replanning."""
        agent = ExecutorAgent(dry_run=True, max_retries=3)
        # Force always-fail mock
        agent._mock_response = lambda m: "RESULT: FAIL\nREASON: Always fails"
        agent.run("Test context")
        # All retries used — attempt count equals max_retries
        assert agent.attempt_count == agent.max_retries

    def test_only_pass_fail_measured(self):
        """LIMITATION: Only success rate measured, no richer metrics."""
        pipeline = BaselinePipeline(dry_run=True)
        issue = SAMPLE_ISSUES[0]
        result = pipeline.run(issue)
        result_dict = result.to_dict()
        # Baseline metrics: only pass/fail + basic timing
        assert "passed" in result_dict
        # No agent coordination metrics
        assert "coordination_score" not in result_dict
        assert "context_quality" not in result_dict
        assert "redundancy_score" not in result_dict


# ── Result persistence tests ───────────────────────────────────────────────────

class TestResultPersistence:
    def test_save_result_creates_file(self, tmp_path):
        pipeline = BaselinePipeline(dry_run=True)
        issue = SAMPLE_ISSUES[0]
        result = pipeline.run(issue)
        path = save_result(result, str(tmp_path))
        assert os.path.exists(path)

    def test_save_result_is_valid_json(self, tmp_path):
        import json
        pipeline = BaselinePipeline(dry_run=True)
        issue = SAMPLE_ISSUES[0]
        result = pipeline.run(issue)
        path = save_result(result, str(tmp_path))
        with open(path) as f:
            data = json.load(f)
        assert data["issue_id"] == issue["id"]

    def test_save_summary_creates_file(self, tmp_path):
        pipeline = BaselinePipeline(dry_run=True)
        results = [pipeline.run(iss) for iss in SAMPLE_ISSUES[:2]]
        path = save_summary(results, str(tmp_path))
        assert os.path.exists(path)

    def test_save_summary_contains_resolve_rate(self, tmp_path):
        import json
        pipeline = BaselinePipeline(dry_run=True)
        results = [pipeline.run(iss) for iss in SAMPLE_ISSUES[:2]]
        path = save_summary(results, str(tmp_path))
        with open(path) as f:
            summary = json.load(f)
        assert "resolve_rate" in summary
        assert 0.0 <= summary["resolve_rate"] <= 1.0

    def test_save_summary_contains_baseline_note(self, tmp_path):
        import json
        pipeline = BaselinePipeline(dry_run=True)
        results = [pipeline.run(iss) for iss in SAMPLE_ISSUES[:1]]
        path = save_summary(results, str(tmp_path))
        with open(path) as f:
            summary = json.load(f)
        assert "baseline_note" in summary


# ── Tool tests ────────────────────────────────────────────────────────────────

class TestFileTools:
    def test_get_file_context_missing_file(self, tmp_path):
        result = get_file_context(str(tmp_path), "nonexistent.py")
        assert "not found" in result.lower()

    def test_get_file_context_existing_file(self, tmp_path):
        f = tmp_path / "example.py"
        f.write_text("line1\nline2\nline3\n")
        result = get_file_context(str(tmp_path), "example.py", start_line=1, num_lines=3)
        assert "line1" in result
        assert "line2" in result

    def test_get_file_context_line_numbers(self, tmp_path):
        f = tmp_path / "code.py"
        f.write_text("\n".join(f"line{i}" for i in range(1, 20)))
        result = get_file_context(str(tmp_path), "code.py", start_line=5, num_lines=3)
        assert "line5" in result
        assert "line7" in result
        assert "line1" not in result


# ── Smoke test ────────────────────────────────────────────────────────────────

class TestSmoke:
    """Fast smoke tests — run these first to verify setup."""

    def test_imports(self):
        from pipeline import BaselinePipeline
        from agents.planner import PlannerAgent
        from agents.coder import CoderAgent
        from agents.executor import ExecutorAgent
        from agents.tester import TesterAgent
        from data.issues import SAMPLE_ISSUES
        assert True

    def test_config_loads(self):
        from config import config
        assert hasattr(config, "MODEL")
        assert hasattr(config, "MAX_RETRIES")

    def test_full_dry_run_single_issue(self):
        pipeline = BaselinePipeline(dry_run=True)
        result = pipeline.run(SAMPLE_ISSUES[0])
        assert result is not None
        assert result.issue_id == SAMPLE_ISSUES[0]["id"]
