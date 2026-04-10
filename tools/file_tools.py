"""
tools/file_tools.py — Utility tools used by the agents.
These are plain Python functions; agents call them directly.
"""

import subprocess
import sys
import tempfile
import os
import ast


def read_file(path: str) -> str:
    """Read a file and return its contents as a string."""
    with open(path, "r") as f:
        return f.read()


def write_file(path: str, content: str) -> None:
    """Write content to a file, creating it if it doesn't exist."""
    os.makedirs(os.path.dirname(path) if os.path.dirname(path) else ".", exist_ok=True)
    with open(path, "w") as f:
        f.write(content)


def execute_code(code: str, timeout: int = 15) -> dict:
    """
    Execute a Python code string in a subprocess.
    Returns a dict with keys: stdout, stderr, exit_code, timed_out.
    """
    with tempfile.NamedTemporaryFile(suffix=".py", mode="w", delete=False) as tmp:
        tmp.write(code)
        tmp_path = tmp.name

    try:
        result = subprocess.run(
            [sys.executable, tmp_path],
            capture_output=True,
            text=True,
            timeout=timeout
        )
        return {
            "stdout": result.stdout,
            "stderr": result.stderr,
            "exit_code": result.returncode,
            "timed_out": False
        }
    except subprocess.TimeoutExpired:
        return {
            "stdout": "",
            "stderr": "Execution timed out.",
            "exit_code": -1,
            "timed_out": True
        }
    finally:
        os.unlink(tmp_path)


def parse_ast(code: str) -> str:
    """
    Try to parse code as an AST. 
    Returns 'OK' if valid Python, or the SyntaxError message.
    """
    try:
        ast.parse(code)
        return "OK"
    except SyntaxError as e:
        return f"SyntaxError at line {e.lineno}: {e.msg}"


def make_diff_summary(original: str, fixed: str) -> str:
    """
    Return a simple line-by-line diff summary without requiring difflib output.
    Lists lines that were added (+) or removed (-).
    """
    orig_lines = original.splitlines()
    fixed_lines = fixed.splitlines()

    removed = [l for l in orig_lines if l not in fixed_lines]
    added   = [l for l in fixed_lines if l not in orig_lines]

    summary = []
    if removed:
        summary.append("Removed lines:")
        summary.extend(f"  - {l}" for l in removed[:10])
    if added:
        summary.append("Added lines:")
        summary.extend(f"  + {l}" for l in added[:10])
    if not removed and not added:
        summary.append("No line-level changes detected.")
    return "\n".join(summary)