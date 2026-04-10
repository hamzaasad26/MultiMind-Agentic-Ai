"""
eval/run_eval.py — MultiMind Evaluation Suite
Runs 15 buggy Python test cases through the full pipeline and measures:
  - Task success rate
  - Iterations needed per task
  - Review score distribution
  - Bug type breakdown
  - Token estimation (proxy via prompt length)
  - Error propagation incidents

Run from the multimind/ root:
    python eval/run_eval.py
    python eval/run_eval.py --out eval/results.json
    python eval/run_eval.py --cases TC01 TC03 TC07
    python eval/run_eval.py --dry
"""

import sys
import os
import json
import time
import argparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from graph import run

# ══════════════════════════════════════════════════════════════════════════════
# TEST CASES  (15 bugs across 6 categories)
# ══════════════════════════════════════════════════════════════════════════════

TEST_CASES = [

    # ── 1. Off-by-one ─────────────────────────────────────────────────────────
    {
        "id": "TC01", "category": "off_by_one", "file": "find_max.py",
        "code": '''def find_max(numbers):
    max_val = numbers[0]
    for i in range(1, len(numbers) + 1):  # BUG: +1 causes IndexError
        if numbers[i] > max_val:
            max_val = numbers[i]
    return max_val

print(find_max([3, 1, 4, 1, 5, 9, 2, 6]))
''',
        "error": "IndexError: list index out of range in find_max"
    },

    # ── 2. Type error ──────────────────────────────────────────────────────────
    {
        "id": "TC02", "category": "type_error", "file": "average.py",
        "code": '''def calculate_average(scores):
    total = 0
    for score in scores:
        total = total + score
    return total / len(scores)

print(calculate_average(["85", "90", "78"]))  # BUG: strings not ints
''',
        "error": "TypeError: unsupported operand type(s) for +: 'int' and 'str'"
    },

    # ── 3. Logic error ─────────────────────────────────────────────────────────
    {
        "id": "TC03", "category": "logic_error", "file": "palindrome.py",
        "code": '''def is_palindrome(s):
    s = s.lower().replace(" ", "")
    for i in range(len(s) // 2):
        if s[i] != s[i]:   # BUG: comparing s[i] to itself, always True
            return False
    return True

print(is_palindrome("hello"))    # should be False, returns True
print(is_palindrome("racecar"))  # should be True
''',
        "error": "Logic error: is_palindrome always returns True — comparing s[i] to s[i] instead of s[len(s)-1-i]"
    },

    # ── 4. Zero-division ───────────────────────────────────────────────────────
    {
        "id": "TC04", "category": "runtime_error", "file": "safe_div.py",
        "code": '''def safe_divide(a, b):
    return a / b   # BUG: no guard for b == 0

print(safe_divide(10, 0))
''',
        "error": "ZeroDivisionError: division by zero"
    },

    # ── 5. Missing return in recursion ────────────────────────────────────────
    {
        "id": "TC05", "category": "logic_error", "file": "factorial.py",
        "code": '''def factorial(n):
    if n == 0:
        return 1
    factorial(n - 1)   # BUG: missing return keyword

print(factorial(5))    # prints None instead of 120
''',
        "error": "factorial(5) returns None instead of 120 — missing return in recursive call"
    },

    # ── 6. Mutating list while iterating ──────────────────────────────────────
    {
        "id": "TC06", "category": "runtime_error", "file": "remove_evens.py",
        "code": '''def remove_evens(lst):
    for item in lst:         # BUG: modifying list during iteration
        if item % 2 == 0:
            lst.remove(item)
    return lst

print(remove_evens([1, 2, 3, 4, 5, 6]))  # skips elements
''',
        "error": "Logic error: removing elements from a list while iterating over it skips elements; result is incorrect"
    },

    # ── 7. Mutable default argument ───────────────────────────────────────────
    {
        "id": "TC07", "category": "logic_error", "file": "mutable_default.py",
        "code": '''def append_to(element, to=[]):   # BUG: mutable default argument
    to.append(element)
    return to

print(append_to(1))
print(append_to(2))   # prints [1, 2] instead of [2]
''',
        "error": "Mutable default argument bug: the list persists between calls, accumulating values"
    },

    # ── 8. String + int concatenation ─────────────────────────────────────────
    {
        "id": "TC08", "category": "type_error", "file": "formatter.py",
        "code": '''def format_greeting(name, age):
    return "Hello, " + name + "! You are " + age + " years old."

print(format_greeting("Alice", 30))   # BUG: age is int, can't concat
''',
        "error": "TypeError: can only concatenate str (not 'int') to str when age is passed as integer"
    },

    # ── 9. Missing base case in recursion ─────────────────────────────────────
    {
        "id": "TC09", "category": "runtime_error", "file": "fib.py",
        "code": '''def fibonacci(n):
    if n == 0:
        return 0
    # BUG: missing base case for n == 1
    return fibonacci(n - 1) + fibonacci(n - 2)

print(fibonacci(6))
''',
        "error": "RecursionError: fibonacci(1) calls fibonacci(0)+fibonacci(-1) infinitely — missing base case n==1"
    },

    # ── 10. Wrong slice ───────────────────────────────────────────────────────
    {
        "id": "TC10", "category": "logic_error", "file": "first_half.py",
        "code": '''def first_half(lst):
    mid = len(lst) // 2
    return lst[:mid - 1]   # BUG: should be lst[:mid]

print(first_half([1, 2, 3, 4, 5, 6]))  # returns [1,2] instead of [1,2,3]
''',
        "error": "Logic error: slice lst[:mid-1] drops one too many elements; should be lst[:mid]"
    },

    # ── 11. KeyError on missing dict key ──────────────────────────────────────
    {
        "id": "TC11", "category": "runtime_error", "file": "word_count.py",
        "code": '''def word_count(words):
    counts = {}
    for word in words:
        counts[word] += 1   # BUG: key may not exist yet
    return counts

print(word_count(["apple", "banana", "apple"]))
''',
        "error": "KeyError: 'apple' — dict key does not exist on first access; use .get() or defaultdict"
    },

    # ── 12. Wrong comparison operator ─────────────────────────────────────────
    {
        "id": "TC12", "category": "logic_error", "file": "grade.py",
        "code": '''def get_grade(score):
    if score >= 90:
        return "A"
    elif score >= 80:
        return "B"
    elif score >= 70:
        return "C"
    elif score > 60:   # BUG: should be >= 60
        return "D"
    else:
        return "F"

print(get_grade(60))   # returns "F" instead of "D"
''',
        "error": "Logic error: score of exactly 60 returns F instead of D because > is used instead of >="
    },

    # ── 13. Typo in variable name ─────────────────────────────────────────────
    {
        "id": "TC13", "category": "runtime_error", "file": "area.py",
        "code": '''def rectangle_area(width, height):
    area = width * height
    return are   # BUG: typo, 'are' instead of 'area'

print(rectangle_area(5, 3))
''',
        "error": "NameError: name 'are' is not defined — typo in return statement"
    },

    # ── 14. Wrong loop range ──────────────────────────────────────────────────
    {
        "id": "TC14", "category": "off_by_one", "file": "sum_n.py",
        "code": '''def sum_to_n(n):
    total = 0
    for i in range(n):   # BUG: range(n) misses n itself
        total += i
    return total

print(sum_to_n(5))   # returns 10 instead of 15
''',
        "error": "Logic error: range(n) excludes n so sum_to_n(5) returns 10 not 15; use range(1, n+1)"
    },

    # ── 15. Assignment vs comparison ──────────────────────────────────────────
    {
        "id": "TC15", "category": "runtime_error", "file": "countdown.py",
        "code": '''def countdown(n):
    result = []
    i = n
    while i > 0:
        result.append(i)
        i == i - 1   # BUG: == instead of =, i never changes → infinite loop
    return result

# Safe wrapper to avoid hanging the eval
import signal

def handler(sig, frame):
    raise TimeoutError("Infinite loop detected")

signal.signal(signal.SIGALRM, signal.SIGALRM)
print("countdown has infinite loop bug — static analysis needed")
''',
        "error": "Infinite loop: i == i - 1 is a comparison not assignment; i never decrements so while loop runs forever"
    },
]


# ══════════════════════════════════════════════════════════════════════════════
# METRICS COLLECTION
# ══════════════════════════════════════════════════════════════════════════════

def estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 chars per token (standard heuristic)."""
    return max(0, len(text) // 4)


def run_single(tc: dict) -> dict:
    """Run one test case and collect all metrics."""
    print(f"\n{'━'*65}")
    print(f"  {tc['id']} | {tc['category']} | {tc['file']}")
    print(f"{'━'*65}")

    start_time = time.time()

    try:
        state = run(
            buggy_code=tc["code"].strip(),
            error_description=tc["error"],
            file_name=tc["file"]
        )
        elapsed = time.time() - start_time

        input_tokens = estimate_tokens(tc["code"] + tc["error"])
        output_tokens = estimate_tokens(
            state.get("repair_plan", "") +
            state.get("fixed_code", "") +
            state.get("test_results", "") +
            state.get("review_feedback", "")
        )

        result = {
            "id":             tc["id"],
            "category":       tc["category"],
            "file":           tc["file"],
            "success":        state.get("approved", False),
            "tests_passed":   state.get("tests_passed", False),
            "iterations":     state.get("iteration", 1),
            "review_score":   state.get("review_score", 0),
            "bug_type_found": state.get("bug_type", "unknown"),
            "elapsed_sec":    round(elapsed, 2),
            "input_tokens":   input_tokens,
            "output_tokens":  output_tokens,
            "total_tokens":   input_tokens + output_tokens,
            "messages":       state.get("messages", []),
            "error":          None,
        }

    except Exception as e:
        elapsed = time.time() - start_time
        print(f"  ✗ EXCEPTION: {e}")
        result = {
            "id":             tc["id"],
            "category":       tc["category"],
            "file":           tc["file"],
            "success":        False,
            "tests_passed":   False,
            "iterations":     0,
            "review_score":   0,
            "bug_type_found": "error",
            "elapsed_sec":    round(elapsed, 2),
            "input_tokens":   0,
            "output_tokens":  0,
            "total_tokens":   0,
            "messages":       [],
            "error":          str(e),
        }

    status = "✓ PASS" if result["success"] else "✗ FAIL"
    print(f"\n  {status} | score={result['review_score']}/10 | "
          f"iters={result['iterations']} | {result['elapsed_sec']}s")
    return result


# ══════════════════════════════════════════════════════════════════════════════
# AGGREGATE METRICS
# ══════════════════════════════════════════════════════════════════════════════

def compute_summary(results: list) -> dict:
    total  = len(results)
    passed = sum(1 for r in results if r["success"])
    tested = sum(1 for r in results if r["tests_passed"])

    iters  = [r["iterations"] for r in results if r["iterations"] > 0]
    scores = [r["review_score"] for r in results if r["review_score"] > 0]
    times  = [r["elapsed_sec"] for r in results]
    tokens = [r["total_tokens"] for r in results]

    # Per-category breakdown
    categories: dict = {}
    for r in results:
        cat = r["category"]
        if cat not in categories:
            categories[cat] = {"total": 0, "passed": 0}
        categories[cat]["total"] += 1
        if r["success"]:
            categories[cat]["passed"] += 1

    cat_rates = {
        cat: {
            "pass_rate": round(v["passed"] / v["total"] * 100, 1),
            "passed": v["passed"],
            "total":  v["total"],
        }
        for cat, v in categories.items()
    }

    # Error propagation: approved but tests didn't pass
    propagation_incidents = sum(
        1 for r in results
        if r["success"] and not r["tests_passed"]
    )

    return {
        "total_cases":                total,
        "passed":                     passed,
        "failed":                     total - passed,
        "success_rate_pct":           round(passed / total * 100, 1),
        "tests_passed_count":         tested,
        "avg_iterations":             round(sum(iters) / len(iters), 2) if iters else 0,
        "max_iterations":             max(iters) if iters else 0,
        "avg_review_score":           round(sum(scores) / len(scores), 2) if scores else 0,
        "avg_elapsed_sec":            round(sum(times) / len(times), 2),
        "total_elapsed_sec":          round(sum(times), 2),
        "avg_tokens_per_task":        round(sum(tokens) / len(tokens)) if tokens else 0,
        "total_tokens_estimated":     sum(tokens),
        "error_propagation_incidents": propagation_incidents,
        "category_breakdown":         cat_rates,
    }


def print_summary(summary: dict, results: list):
    print(f"\n\n{'═'*65}")
    print("  MULTIMIND EVALUATION RESULTS")
    print(f"{'═'*65}")
    print(f"  Total test cases      : {summary['total_cases']}")
    print(f"  Passed                : {summary['passed']}  ({summary['success_rate_pct']}%)")
    print(f"  Failed                : {summary['failed']}")
    print(f"  Tests passed          : {summary['tests_passed_count']}")
    print(f"  Avg iterations/task   : {summary['avg_iterations']}")
    print(f"  Max iterations seen   : {summary['max_iterations']}")
    print(f"  Avg review score      : {summary['avg_review_score']}/10")
    print(f"  Avg time per task     : {summary['avg_elapsed_sec']}s")
    print(f"  Total runtime         : {summary['total_elapsed_sec']}s")
    print(f"  Avg tokens/task       : {summary['avg_tokens_per_task']}")
    print(f"  Error propagation     : {summary['error_propagation_incidents']} incident(s)")

    print(f"\n  Category breakdown:")
    for cat, stats in summary["category_breakdown"].items():
        bar = "█" * stats["passed"] + "░" * (stats["total"] - stats["passed"])
        print(f"    {cat:<22} {bar}  {stats['passed']}/{stats['total']}  ({stats['pass_rate']}%)")

    print(f"\n  Per-case results:")
    print(f"    {'ID':<6} {'Category':<22} {'Result':<8} {'Score':<7} {'Iters':<7} {'Time'}")
    print(f"    {'─'*60}")
    for r in results:
        status = "PASS ✓" if r["success"] else "FAIL ✗"
        print(f"    {r['id']:<6} {r['category']:<22} {status:<8} "
              f"{r['review_score']:<7} {r['iterations']:<7} {r['elapsed_sec']}s")
    print(f"{'═'*65}\n")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="MultiMind Evaluation Suite")
    parser.add_argument("--out",   default="eval/results.json",
                        help="Output JSON path (default: eval/results.json)")
    parser.add_argument("--cases", nargs="+",
                        help="Run specific IDs only, e.g. --cases TC01 HC03")
    parser.add_argument("--suite", choices=["original", "hard", "all"],
                        default="original",
                        help="Which suite: original | hard | all")
    parser.add_argument("--dry",   action="store_true",
                        help="List test cases without running them")
    args = parser.parse_args()

    if args.suite == "hard":
        from eval.hard_cases import HARD_CASES
        cases_to_run = HARD_CASES
    elif args.suite == "all":
        from eval.hard_cases import HARD_CASES
        cases_to_run = TEST_CASES + HARD_CASES
    else:
        cases_to_run = list(TEST_CASES)

    if args.cases:
        cases_to_run = [tc for tc in cases_to_run if tc["id"] in args.cases]

    if args.dry:
        print(f"\n{'─'*52}")
        print(f"  {'ID':<6} {'Category':<22} {'File'}")
        print(f"{'─'*52}")
        for tc in cases_to_run:
            print(f"  {tc['id']:<6} {tc['category']:<22} {tc['file']}")
        print(f"{'─'*52}")
        print(f"  {len(cases_to_run)} test cases listed.\n")
        return

    print(f"\n{'═'*65}")
    print(f"  MULTIMIND EVALUATION  —  {len(cases_to_run)} test cases")
    print(f"{'═'*65}")

    results = []
    for tc in cases_to_run:
        result = run_single(tc)
        results.append(result)

    summary = compute_summary(results)
    print_summary(summary, results)

    output = {"summary": summary, "results": results}
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(output, f, indent=2)
    print(f"  Results saved → {args.out}\n")


if __name__ == "__main__":
    main()