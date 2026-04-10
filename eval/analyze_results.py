"""
eval/analyze_results.py — Paper-ready table generator
Run AFTER run_eval.py has produced eval/results.json

    python eval/analyze_results.py
    python eval/analyze_results.py --in eval/results.json
"""

import json
import argparse
import os


def load(path: str) -> dict:
    with open(path) as f:
        return json.load(f)


def table_overall(s: dict):
    print("\n── Table I: Overall System Performance ─────────────────────")
    print(f"  {'Metric':<35} {'Value'}")
    print(f"  {'─'*50}")
    rows = [
        ("Total test cases",              s["total_cases"]),
        ("Tasks successfully repaired",   f"{s['passed']} ({s['success_rate_pct']}%)"),
        ("Tasks with passing tests",      s["tests_passed_count"]),
        ("Avg. iterations per task",      s["avg_iterations"]),
        ("Max iterations observed",       s["max_iterations"]),
        ("Avg. reviewer score (0–10)",    s["avg_review_score"]),
        ("Avg. time per task (s)",        s["avg_elapsed_sec"]),
        ("Estimated avg. tokens/task",    s["avg_tokens_per_task"]),
        ("Error propagation incidents",   s["error_propagation_incidents"]),
    ]
    for label, val in rows:
        print(f"  {label:<35} {val}")
    print()


def table_category(s: dict):
    print("── Table II: Success Rate by Bug Category ───────────────────")
    print(f"  {'Category':<22} {'Pass/Total':<12} {'Rate (%)'}")
    print(f"  {'─'*44}")
    for cat, stats in sorted(s["category_breakdown"].items()):
        print(f"  {cat:<22} {stats['passed']}/{stats['total']:<11} {stats['pass_rate']}")
    print()


def table_per_case(results: list):
    print("── Table III: Per-Case Results ──────────────────────────────")
    print(f"  {'ID':<6} {'Category':<22} {'Pass':<6} {'Score':<7} {'Iters':<7} {'Time(s)'}")
    print(f"  {'─'*58}")
    for r in results:
        flag = "Y" if r["success"] else "N"
        print(f"  {r['id']:<6} {r['category']:<22} {flag:<6} "
              f"{r['review_score']:<7} {r['iterations']:<7} {r['elapsed_sec']}")
    print()


def analysis_notes(s: dict, results: list):
    print("── Analysis notes (copy into your paper) ────────────────────")

    sr = s["success_rate_pct"]
    if sr >= 80:
        tier = "strong"
    elif sr >= 60:
        tier = "moderate"
    else:
        tier = "limited"

    hardest = min(results, key=lambda r: r["review_score"])
    easiest = max(results, key=lambda r: r["review_score"])

    print(f"""
  Overall success rate: {sr}% — {tier} performance across 15 diverse bug types.

  The system required an average of {s['avg_iterations']} iteration(s) per task,
  demonstrating the value of the Reviewer→Planner retry loop for iterative
  self-correction. The hardest case was {hardest['id']} ({hardest['category']}),
  which scored {hardest['review_score']}/10. The easiest was {easiest['id']}
  ({easiest['category']}), scoring {easiest['review_score']}/10.

  Error propagation — where the Reviewer approved a fix despite test failure —
  occurred {s['error_propagation_incidents']} time(s), highlighting a limitation
  in the current confidence-gating strategy.

  Category '{max(s['category_breakdown'], key=lambda c: s['category_breakdown'][c]['pass_rate'])}'
  achieved the highest pass rate, while
  '{min(s['category_breakdown'], key=lambda c: s['category_breakdown'][c]['pass_rate'])}'
  was most challenging for the system.
""")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="path", default="eval/results.json")
    args = parser.parse_args()

    if not os.path.exists(args.path):
        print(f"Error: {args.path} not found. Run eval/run_eval.py first.")
        return

    data    = load(args.path)
    summary = data["summary"]
    results = data["results"]

    print(f"\n{'═'*62}")
    print("  MULTIMIND — PAPER-READY RESULTS ANALYSIS")
    print(f"{'═'*62}")

    table_overall(summary)
    table_category(summary)
    table_per_case(results)
    analysis_notes(summary, results)


if __name__ == "__main__":
    main()