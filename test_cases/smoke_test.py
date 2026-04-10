"""
test_cases/smoke_test.py — Quick end-to-end verification
Run this first to confirm the full pipeline works before running eval.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from graph import run

# ── Test case 1: Off-by-one error ─────────────────────────────────────────────
BUGGY_CODE_1 = '''
def find_max(numbers):
    """Return the largest number in the list."""
    max_val = numbers[0]
    for i in range(1, len(numbers) + 1):   # BUG: should be len(numbers)
        if numbers[i] > max_val:
            max_val = numbers[i]
    return max_val

print(find_max([3, 1, 4, 1, 5, 9, 2, 6]))
'''

ERROR_1 = "IndexError: list index out of range when calling find_max([3,1,4,1,5,9,2,6])"

# ── Test case 2: Type error ────────────────────────────────────────────────────
BUGGY_CODE_2 = '''
def calculate_average(scores):
    """Calculate average score from a list."""
    total = 0
    for score in scores:
        total = total + score
    return total / len(scores)

scores = ["85", "90", "78", "92"]   # BUG: strings not ints
print(f"Average: {calculate_average(scores)}")
'''

ERROR_2 = "TypeError: unsupported operand type(s) for +: 'int' and 'str'"

# ── Test case 3: Logic error ───────────────────────────────────────────────────
BUGGY_CODE_3 = '''
def is_palindrome(s):
    """Check if a string is a palindrome."""
    s = s.lower()
    return s == s[::-1]   # actually correct — swap to wrong version
    # BUG: wrong reversal check
    for i in range(len(s) // 2):
        if s[i] != s[i]:   # BUG: comparing same index to itself
            return False
    return True

print(is_palindrome("racecar"))
print(is_palindrome("hello"))
'''

ERROR_3 = "Logic error: is_palindrome always returns True even for non-palindromes because it compares s[i] to s[i] instead of s[len(s)-1-i]"


if __name__ == "__main__":
    test_num = int(sys.argv[1]) if len(sys.argv) > 1 else 1

    cases = {
        1: (BUGGY_CODE_1, ERROR_1, "find_max.py"),
        2: (BUGGY_CODE_2, ERROR_2, "calculate_average.py"),
        3: (BUGGY_CODE_3, ERROR_3, "is_palindrome.py"),
    }

    code, error, fname = cases[test_num]
    print(f"\n🔍 Running test case {test_num}: {fname}")
    print(f"Error: {error}\n")

    result = run(code, error, fname)
    print("\n" + result.get("final_output", "No output."))
    print(f"\n✅ Agent log:")
    for msg in result.get("messages", []):
        print(f"  {msg}")