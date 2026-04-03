"""
tools/file_tools.py — File system utilities for the Executor agent.

Used when REAL_EXECUTION=true to apply patches to an actual repository checkout.
In simulated mode (default), these functions are not called.
"""

from __future__ import annotations
import os
import subprocess
import tempfile


def apply_patch_to_workspace(patch_text: str, workspace: str) -> dict:
    """
    Apply a unified diff patch to a local repository workspace.

    Args:
        patch_text: Unified diff string (from Coder agent output).
        workspace:  Path to the cloned repository directory.

    Returns:
        dict with keys:
          success (bool), files (list of modified files), error (str or None)
    """
    if not os.path.isdir(workspace):
        return {"success": False, "files": [], "error": f"Workspace not found: {workspace}"}

    # Write patch to a temp file
    with tempfile.NamedTemporaryFile(mode="w", suffix=".patch", delete=False) as f:
        f.write(patch_text)
        patch_path = f.name

    try:
        # Dry-run first to check validity
        dry_result = subprocess.run(
            ["git", "apply", "--check", patch_path],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=30,
        )

        if dry_result.returncode != 0:
            return {
                "success": False,
                "files": [],
                "error": f"Patch validation failed: {dry_result.stderr.strip()}",
            }

        # Apply the patch
        apply_result = subprocess.run(
            ["git", "apply", patch_path],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=30,
        )

        if apply_result.returncode != 0:
            return {
                "success": False,
                "files": [],
                "error": f"Patch apply failed: {apply_result.stderr.strip()}",
            }

        # Get list of modified files
        diff_result = subprocess.run(
            ["git", "diff", "--name-only"],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=10,
        )
        modified_files = [f.strip() for f in diff_result.stdout.split("\n") if f.strip()]

        return {"success": True, "files": modified_files, "error": None}

    except subprocess.TimeoutExpired:
        return {"success": False, "files": [], "error": "Patch application timed out"}
    except Exception as exc:
        return {"success": False, "files": [], "error": str(exc)}
    finally:
        os.unlink(patch_path)


def read_file(workspace: str, filepath: str) -> str | None:
    """Read a file from the workspace. Returns None if not found."""
    full_path = os.path.join(workspace, filepath)
    try:
        with open(full_path, "r", encoding="utf-8") as f:
            return f.read()
    except (FileNotFoundError, PermissionError):
        return None


def write_file(workspace: str, filepath: str, content: str) -> bool:
    """Write content to a file in the workspace. Returns True on success."""
    full_path = os.path.join(workspace, filepath)
    try:
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as f:
            f.write(content)
        return True
    except Exception:
        return False


def revert_workspace(workspace: str) -> bool:
    """Revert all uncommitted changes in the workspace (git checkout .)."""
    try:
        result = subprocess.run(
            ["git", "checkout", "."],
            cwd=workspace,
            capture_output=True,
            timeout=30,
        )
        return result.returncode == 0
    except Exception:
        return False


def get_file_context(workspace: str, filepath: str,
                     start_line: int = 1, num_lines: int = 50) -> str:
    """
    Return a slice of a file with line numbers, for debugging context.
    """
    content = read_file(workspace, filepath)
    if content is None:
        return f"[File not found: {filepath}]"
    lines = content.split("\n")
    end_line = min(start_line + num_lines - 1, len(lines))
    numbered = [f"{i+start_line:4d} | {line}" for i, line in enumerate(lines[start_line-1:end_line])]
    return "\n".join(numbered)
