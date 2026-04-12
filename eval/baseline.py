"""
eval/baseline.py — Single-Agent Baseline for MultiMind Comparison
Uses a single LLM call (no pipeline, no agents, no retry) to fix bugs.
Same model (Llama 3.3 70B), same test cases (original 15), same metrics.

This is the ablation baseline that proves the multi-agent architecture
adds measurable value over a naive single-prompt approach.

Run from multimind/ root:
    python eval/baseline.py
    python eval/baseline.py --out eval/baseline_results.json
"""

import sys
import os
import json
import time
import argparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage
from tools.file_tools import execute_code, parse_ast, make_diff_summary

load_dotenv()

# ── Same model as MultiMind agents ────────────────────────────────────────────

llm = ChatGroq(
    model="llama-3.3-70b-versatile",
    temperature=0.2,
    api_key=os.getenv("GROQ_API_KEY")
)

# ── Single system prompt — everything in one shot ─────────────────────────────

SYSTEM_PROMPT = """You are a Python debugging assistant.
You will receive a buggy Python program and an error description.
Your job is to return the complete fixed Python code.

Rules:
- Return ONLY the fixed Python code inside a ```python block
- No explanations, no comments about what changed
- Fix the bug completely and minimally
- Preserve all original functionality"""

# ── Exact same 15 test cases as run_eval.py ───────────────────────────────────

from eval.run_eval import TEST_CASES


# ── Single-agent fix function ─────────────────────────────────────────────────

def single_agent_fix(buggy_code: str, error_description: str) -> dict:
    """
    One LLM call. No planning, no testing, no reviewing, no retry.
    Returns fixed_code, syntax_ok, exec_result, elapsed.
    """
    user_message = f"""BUGGY CODE:
```python
{buggy_code}
```

ERROR:
{error_description}

Return the fixed code."""

    start = time.time()
    response = llm.invoke([
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_message)
    ])
    elapsed = time.time() - start

    raw = response.content.strip()

    # Extract code block
    if "```python" in raw:
        start_idx = raw.index("```python") + len("```python")
        end_idx   = raw.index("```", start_idx)
        fixed_code = raw[start_idx:end_idx].strip()
    elif "```" in raw:
        start_idx = raw.index("```") + 3
        end_idx   = raw.index("```", start_idx)
        fixed_code = raw[start_idx:end_idx].strip()
    else:
        fixed_code = raw

    syntax_check = parse_ast(fixed_code)
    syntax_ok    = (syntax_check == "OK")

    if not syntax_ok:
        return {
            "fixed_code":  buggy_code,   # revert to original
            "syntax_ok":   False,
            "exec_result": {"stdout": "", "stderr": syntax_check, "exit_code": -1, "timed_out": False},
            "elapsed":     elapsed,
            "diff":        "Syntax error in generated fix — reverted to original.",
        }

    exec_result = execute_code(fixed_code, timeout=15)
    diff        = make_diff_summary(buggy_code, fixed_code)

    return {
        "fixed_code":  fixed_code,
        "syntax_ok":   True,
        "exec_result": exec_result,
        "elapsed":     elapsed,
        "diff":        diff,
    }


# ── Determine success ─────────────────────────────────────────────────────────

def is_success(result: dict, original_error: str) -> bool:
    """
    A single-agent fix is considered successful if:
      1. Syntax is valid, AND
      2. Code executes with exit code 0, AND
      3. No stderr output (no exceptions at runtime)
    
    Note: we cannot do semantic review (no Reviewer agent),
    so we use execution-based success only — which is LESS generous
    than MultiMind's reviewer scoring, making this a fair conservative baseline.
    """
    if not result["syntax_ok"]:
        return False
    er = result["exec_result"]
    if er["timed_out"]:
        return False
    if er["exit_code"] != 0:
        return False
    if er["stderr"].strip():
        return False
    return True


# ── Run single case ───────────────────────────────────────────────────────────

def run_single(tc: dict) -> dict:
    print(f"\n{'━'*60}")
    print(f"  {tc['id']} | {tc['category']} | {tc['file']}")
    print(f"{'━'*60}")

    try:
        result  = single_agent_fix(tc["code"].strip(), tc["error"])
        success = is_success(result, tc["error"])
        tokens  = len(tc["code"] + tc["error"] + result["fixed_code"]) // 4

        status = "✓ PASS" if success else "✗ FAIL"
        er     = result["exec_result"]
        print(f"  {status} | exit={er['exit_code']} | syntax={'OK' if result['syntax_ok'] else 'ERR'} | {result['elapsed']:.2f}s")

        return {
            "id":          tc["id"],
            "category":    tc["category"],
            "file":        tc["file"],
            "success":     success,
            "syntax_ok":   result["syntax_ok"],
            "exit_code":   er["exit_code"],
            "timed_out":   er["timed_out"],
            "stderr":      er["stderr"][:200] if er["stderr"] else "",
            "elapsed_sec": round(result["elapsed"], 2),
            "tokens":      tokens,
            "diff":        result["diff"],
            "error":       None,
        }

    except Exception as e:
        print(f"  ✗ EXCEPTION: {e}")
        return {
            "id":          tc["id"],
            "category":    tc["category"],
            "file":        tc["file"],
            "success":     False,
            "syntax_ok":   False,
            "exit_code":   -1,
            "timed_out":   False,
            "stderr":      str(e),
            "elapsed_sec": 0.0,
            "tokens":      0,
            "diff":        "",
            "error":       str(e),
        }


# ── Summary ───────────────────────────────────────────────────────────────────

def compute_summary(results: list) -> dict:
    total   = len(results)
    passed  = sum(1 for r in results if r["success"])
    syntax  = sum(1 for r in results if r["syntax_ok"])
    times   = [r["elapsed_sec"] for r in results]
    tokens  = [r["tokens"] for r in results]

    categories: dict = {}
    for r in results:
        cat = r["category"]
        if cat not in categories:
            categories[cat] = {"total": 0, "passed": 0}
        categories[cat]["total"] += 1
        if r["success"]:
            categories[cat]["passed"] += 1

    return {
        "total_cases":        total,
        "passed":             passed,
        "failed":             total - passed,
        "success_rate_pct":   round(passed / total * 100, 1),
        "syntax_valid":       syntax,
        "avg_elapsed_sec":    round(sum(times) / len(times), 2) if times else 0,
        "total_elapsed_sec":  round(sum(times), 2),
        "avg_tokens":         round(sum(tokens) / len(tokens)) if tokens else 0,
        "iterations":         1,    # always 1 — no retry in baseline
        "review_score":       "N/A",  # no Reviewer agent
        "error_propagation":  "N/A",  # no Reviewer to propagate through
        "category_breakdown": {
            cat: {
                "pass_rate": round(v["passed"] / v["total"] * 100, 1),
                "passed":    v["passed"],
                "total":     v["total"],
            }
            for cat, v in categories.items()
        },
    }


def print_summary(summary: dict, results: list):
    print(f"\n\n{'═'*62}")
    print("  SINGLE-AGENT BASELINE RESULTS")
    print(f"{'═'*62}")
    print(f"  Total test cases      : {summary['total_cases']}")
    print(f"  Passed                : {summary['passed']}  ({summary['success_rate_pct']}%)")
    print(f"  Failed                : {summary['failed']}")
    print(f"  Syntax valid          : {summary['syntax_valid']}")
    print(f"  Avg iterations        : 1 (no retry — single call)")
    print(f"  Avg review score      : N/A (no Reviewer agent)")
    print(f"  Avg time per task     : {summary['avg_elapsed_sec']}s")
    print(f"  Total runtime         : {summary['total_elapsed_sec']}s")
    print(f"  Avg tokens/task       : {summary['avg_tokens']}")
    print(f"  Error propagation     : N/A")

    print(f"\n  Category breakdown:")
    for cat, stats in summary["category_breakdown"].items():
        bar = "█" * stats["passed"] + "░" * (stats["total"] - stats["passed"])
        print(f"    {cat:<22} {bar}  {stats['passed']}/{stats['total']}  ({stats['pass_rate']}%)")

    print(f"\n  Per-case results:")
    print(f"    {'ID':<6} {'Category':<22} {'Result':<8} {'Syntax':<8} {'Time'}")
    print(f"    {'─'*56}")
    for r in results:
        status = "PASS ✓" if r["success"] else "FAIL ✗"
        syn    = "OK" if r["syntax_ok"] else "ERR"
        print(f"    {r['id']:<6} {r['category']:<22} {status:<8} {syn:<8} {r['elapsed_sec']}s")

    print(f"{'═'*62}\n")

    # ── Paper-ready comparison table ─────────────────────────────────────────
    print(f"  COMPARISON TABLE (paste into paper)")
    print(f"  {'─'*58}")
    print(f"  {'Metric':<35} {'Baseline':>10}  {'MultiMind':>10}")
    print(f"  {'─'*58}")
    rows = [
        ("Success rate",          f"{summary['success_rate_pct']}%",  "100.0%"),
        ("Avg iterations/task",   "1",                                 "1.09"),
        ("Avg reviewer score",    "N/A",                               "9.15/10"),
        ("Avg time per task (s)", str(summary['avg_elapsed_sec']),     "8.37"),
        ("Avg tokens/task",       str(summary['avg_tokens']),          "504"),
        ("Error propagation",     "N/A",                               "0"),
    ]
    for label, base, multi in rows:
        print(f"  {label:<35} {base:>10}  {multi:>10}")
    print(f"  {'─'*58}\n")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Single-Agent Baseline Evaluation")
    parser.add_argument("--out",  default="eval/baseline_results.json")
    parser.add_argument("--dry",  action="store_true")
    parser.add_argument("--cases", nargs="+")
    args = parser.parse_args()

    cases = list(TEST_CASES)
    if args.cases:
        cases = [tc for tc in cases if tc["id"] in args.cases]

    if args.dry:
        print(f"\n  {len(cases)} cases would run (single-agent, no pipeline):")
        for tc in cases:
            print(f"    {tc['id']}  {tc['category']:<20}  {tc['file']}")
        return

    print(f"\n{'═'*62}")
    print(f"  SINGLE-AGENT BASELINE  —  {len(cases)} cases")
    print(f"  Model: llama-3.3-70b-versatile (same as MultiMind)")
    print(f"  Mode:  1 LLM call per case, no planning/testing/review")
    print(f"{'═'*62}")

    results = []
    for tc in cases:
        results.append(run_single(tc))

    summary = compute_summary(results)
    print_summary(summary, results)

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as f:
        json.dump({"summary": summary, "results": results}, f, indent=2)
    print(f"  Saved → {args.out}\n")


if __name__ == "__main__":
    main()