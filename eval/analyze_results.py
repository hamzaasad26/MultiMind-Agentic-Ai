"""
eval/analyze_results.py — Paper-ready table generator
Run AFTER run_eval.py and baseline.py have produced their JSON files.

    python eval/analyze_results.py
    python eval/analyze_results.py --in eval/results.json
    python eval/analyze_results.py --in eval/results.json --baseline eval/baseline_results.json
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
        ("Avg. reviewer score (0-10)",    s["avg_review_score"]),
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


def table_comparison(multimind_path: str, baseline_path: str):
    mm_data = load(multimind_path)
    bl_data = load(baseline_path)
    mm = mm_data["summary"]
    bl = bl_data["summary"]

    def fmt_delta(base_str, multi_str, higher_better=True):
        try:
            bv = float(str(base_str).replace('%', '').replace('N/A', ''))
            mv = float(str(multi_str).replace('%', '').replace('N/A', ''))
            d  = mv - bv
            sign  = "+" if d >= 0 else ""
            arrow = "up" if (d >= 0) == higher_better else "down"
            sym   = "+" if arrow == "up" else "-"
            return f"{sym} {sign}{d:.1f}"
        except Exception:
            return "n/a"

    print("── Table IV: MultiMind vs Single-Agent Baseline ─────────────")
    print(f"  {'Metric':<35} {'Baseline':>10}  {'MultiMind':>10}  {'Change'}")
    print(f"  {'─'*65}")

    rows = [
        ("Success rate (%)",
            f"{bl['success_rate_pct']}%",
            f"{mm['success_rate_pct']}%",
            True),
        ("Avg. iterations / task",
            "1.00",
            f"{mm['avg_iterations']}",
            False),
        ("Avg. reviewer score (/10)",
            "N/A",
            f"{mm['avg_review_score']}",
            True),
        ("Avg. time per task (s)",
            f"{bl['avg_elapsed_sec']}",
            f"{mm['avg_elapsed_sec']}",
            False),
        ("Avg. tokens / task",
            f"{bl['avg_tokens']}",
            f"{mm['avg_tokens_per_task']}",
            False),
        ("Error propagation incidents",
            "N/A",
            f"{mm['error_propagation_incidents']}",
            False),
    ]

    for label, base, multi, higher in rows:
        d = fmt_delta(base, multi, higher)
        print(f"  {label:<35} {base:>10}  {multi:>10}  {d}")

    print(f"\n  Category-level comparison (original 15 cases):")
    print(f"  {'Category':<22} {'Baseline':>10}  {'MultiMind':>10}")
    print(f"  {'─'*46}")
    bl_cats = bl.get("category_breakdown", {})
    mm_cats = mm.get("category_breakdown", {})
    for cat in sorted(set(list(bl_cats.keys()) + list(mm_cats.keys()))):
        b = f"{bl_cats[cat]['pass_rate']}%" if cat in bl_cats else "n/a"
        m = f"{mm_cats[cat]['pass_rate']}%" if cat in mm_cats else "n/a"
        print(f"  {cat:<22} {b:>10}  {m:>10}")

    print(f"\n  Per-case comparison:")
    print(f"  {'ID':<6} {'Category':<22} {'Baseline':<10} {'MultiMind':<10} {'Verdict'}")
    print(f"  {'─'*62}")
    bl_by_id = {r["id"]: r for r in bl_data["results"]}
    mm_by_id = {r["id"]: r for r in mm_data["results"]}

    for tc_id in sorted(set(list(bl_by_id.keys()) + list(mm_by_id.keys()))):
        bl_r = bl_by_id.get(tc_id)
        mm_r = mm_by_id.get(tc_id)
        if not bl_r or not mm_r:
            continue
        b_pass = "PASS" if bl_r["success"] else "FAIL"
        m_pass = "PASS" if mm_r["success"] else "FAIL"
        cat    = bl_r["category"]

        if not bl_r["success"] and mm_r["success"]:
            verdict = "MultiMind wins"
        elif bl_r["success"] and not mm_r["success"]:
            verdict = "Baseline wins"
        elif bl_r["success"] and mm_r["success"]:
            verdict = "Both pass"
        else:
            verdict = "Both fail"

        print(f"  {tc_id:<6} {cat:<22} {b_pass:<10} {m_pass:<10} {verdict}")

    both = [(bl_by_id[i], mm_by_id[i])
            for i in sorted(bl_by_id)
            if i in mm_by_id]
    mm_wins   = sum(1 for b, m in both if not b["success"] and m["success"])
    bl_wins   = sum(1 for b, m in both if b["success"] and not m["success"])
    both_pass = sum(1 for b, m in both if b["success"] and m["success"])
    both_fail = sum(1 for b, m in both if not b["success"] and not m["success"])

    print(f"\n  Summary:")
    print(f"    MultiMind wins (baseline failed): {mm_wins}")
    print(f"    Baseline wins (MultiMind failed): {bl_wins}")
    print(f"    Both pass:                        {both_pass}")
    print(f"    Both fail:                        {both_fail}")

    bl_sr = bl["success_rate_pct"]
    mm_sr = mm["success_rate_pct"]
    if mm_sr != bl_sr:
        diff = mm_sr - bl_sr
        direction = "improves" if diff > 0 else "underperforms"
        print(f"\n  MultiMind {direction} the single-agent baseline")
        print(f"  by {abs(diff):.1f} percentage points on the same 15 test cases.")
    print()


def analysis_notes(s: dict, results: list):
    print("── Analysis notes ───────────────────────────────────────────")
    sr   = s["success_rate_pct"]
    tier = "strong" if sr >= 80 else "moderate" if sr >= 60 else "limited"
    hardest = min(results, key=lambda r: r["review_score"])
    easiest = max(results, key=lambda r: r["review_score"])
    print(f"""
  Overall success rate: {sr}% ({tier})
  Avg iterations:       {s['avg_iterations']} (retry loop impact)
  Hardest case:         {hardest['id']} ({hardest['category']}) — {hardest['review_score']}/10
  Easiest case:         {easiest['id']} ({easiest['category']}) — {easiest['review_score']}/10
  Error propagation:    {s['error_propagation_incidents']} incident(s)
""")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in",       dest="path",     default="eval/results.json")
    parser.add_argument("--baseline", dest="baseline", default=None,
                        help="Path to baseline_results.json for Table IV comparison")
    args = parser.parse_args()

    if not os.path.exists(args.path):
        print(f"Error: {args.path} not found. Run eval/run_eval.py first.")
        return

    data    = load(args.path)
    summary = data["summary"]
    results = data["results"]

    print(f"\n{'='*62}")
    print("  MULTIMIND — PAPER-READY RESULTS ANALYSIS")
    print(f"{'='*62}")

    table_overall(summary)
    table_category(summary)
    table_per_case(results)
    analysis_notes(summary, results)

    if args.baseline:
        if os.path.exists(args.baseline):
            table_comparison(args.path, args.baseline)
        else:
            print(f"  Baseline file not found: {args.baseline}")
            print(f"  Run:  python eval/baseline.py")
            print(f"  Then: python eval/analyze_results.py --baseline eval/baseline_results.json\n")


if __name__ == "__main__":
    main()