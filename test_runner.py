"""
tools/test_runner.py — Test execution utilities for the Executor agent.

Used when REAL_EXECUTION=true to run actual pytest test suites.
In simulated mode (default), the LLM reasons about test outcomes instead.
"""

from __future__ import annotations
import os
import subprocess
import time


# Map of repo names to their test directories and run commands
REPO_TEST_CONFIG = {
    "django": {
        "test_cmd": ["python", "-m", "pytest", "tests/", "-x", "--tb=short", "-q"],
        "timeout": 120,
    },
    "sympy": {
        "test_cmd": ["python", "-m", "pytest", "sympy/", "-x", "--tb=short", "-q"],
        "timeout": 120,
    },
    "flask": {
        "test_cmd": ["python", "-m", "pytest", "tests/", "-x", "--tb=short", "-q"],
        "timeout": 60,
    },
    "requests": {
        "test_cmd": ["python", "-m", "pytest", "tests/", "-x", "--tb=short", "-q"],
        "timeout": 60,
    },
    "scikit-learn": {
        "test_cmd": ["python", "-m", "pytest", "sklearn/model_selection/tests/", "-x", "--tb=short", "-q"],
        "timeout": 120,
    },
}


def run_tests(workspace: str, modified_files: list[str]) -> dict:
    """
    Run the test suite for the repository in the given workspace.

    Args:
        workspace:      Path to the repository checkout.
        modified_files: List of files modified by the patch (used to
                        select relevant test modules).

    Returns:
        dict with keys:
          passed (bool), output (str), summary (str), duration (float)
    """
    repo_name = _detect_repo(workspace)
    config = REPO_TEST_CONFIG.get(repo_name, {
        "test_cmd": ["python", "-m", "pytest", "-x", "--tb=short", "-q"],
        "timeout": 90,
    })

    # Narrow the test scope to files related to the patch when possible
    test_paths = _select_test_paths(workspace, modified_files, repo_name)
    cmd = config["test_cmd"] + test_paths

    start = time.time()
    try:
        result = subprocess.run(
            cmd,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=config["timeout"],
            env={**os.environ, "PYTHONPATH": workspace},
        )
        duration = time.time() - start
        output = result.stdout + result.stderr
        passed = result.returncode == 0

        return {
            "passed": passed,
            "output": output,
            "summary": _parse_pytest_summary(output),
            "duration": round(duration, 2),
            "returncode": result.returncode,
        }

    except subprocess.TimeoutExpired:
        return {
            "passed": False,
            "output": "Test run timed out.",
            "summary": f"Timed out after {config['timeout']}s",
            "duration": config["timeout"],
            "returncode": -1,
        }
    except Exception as exc:
        return {
            "passed": False,
            "output": str(exc),
            "summary": f"Exception: {exc}",
            "duration": 0.0,
            "returncode": -1,
        }


def run_specific_test(workspace: str, test_code: str) -> dict:
    """
    Write a test function to a temp file and run it.
    Used to run the SWE-bench test_patch directly.

    Args:
        workspace:  Repository workspace path.
        test_code:  Python test function source code string.

    Returns:
        dict with keys: passed, output, summary, duration
    """
    import tempfile

    test_file = os.path.join(workspace, "_swe_bench_test.py")
    try:
        with open(test_file, "w") as f:
            f.write("import pytest\n\n")
            f.write(test_code)

        result = subprocess.run(
            ["python", "-m", "pytest", "_swe_bench_test.py", "-v", "--tb=short"],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "PYTHONPATH": workspace},
        )
        output = result.stdout + result.stderr
        return {
            "passed": result.returncode == 0,
            "output": output,
            "summary": _parse_pytest_summary(output),
            "duration": 0.0,
        }
    finally:
        if os.path.exists(test_file):
            os.unlink(test_file)


def _detect_repo(workspace: str) -> str:
    """Detect the repository name from the workspace path or contents."""
    basename = os.path.basename(workspace.rstrip("/"))
    for repo_name in REPO_TEST_CONFIG:
        if repo_name in basename.lower():
            return repo_name
    # Fallback: check for setup.py or pyproject.toml
    for candidate in REPO_TEST_CONFIG:
        if os.path.exists(os.path.join(workspace, candidate)):
            return candidate
    return "unknown"


def _select_test_paths(workspace: str, modified_files: list[str], repo_name: str) -> list[str]:
    """
    Try to find test files relevant to the modified source files.
    Falls back to an empty list (run all tests) if none found.
    """
    if not modified_files:
        return []

    test_paths = []
    for src_file in modified_files:
        # Convert e.g. django/urls/resolvers.py -> tests/urlresolvers/
        parts = src_file.split("/")
        if len(parts) >= 2:
            module = parts[-1].replace(".py", "")
            candidates = [
                f"tests/test_{module}.py",
                f"tests/{module}/",
                f"tests/{parts[-2]}/test_{module}.py",
            ]
            for candidate in candidates:
                full = os.path.join(workspace, candidate)
                if os.path.exists(full):
                    test_paths.append(candidate)
                    break

    return test_paths


def _parse_pytest_summary(output: str) -> str:
    """Extract the final pytest summary line from output."""
    lines = output.strip().split("\n")
    for line in reversed(lines):
        if "passed" in line or "failed" in line or "error" in line:
            return line.strip()
    return "No summary found"
