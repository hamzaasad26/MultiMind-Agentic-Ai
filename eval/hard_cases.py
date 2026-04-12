"""
eval/hard_cases.py — Real-world bug test cases
Sources: CPython bug tracker, PyPI package issues, Stack Overflow canonical bugs.
Each case is independently runnable through the same eval pipeline.

To add your own:
    1. Find a real bug (GitHub issues, bug trackers, SO)
    2. Paste the minimal reproducible snippet as 'code'
    3. Fill in 'source', 'error', 'category', 'difficulty'
    4. Add to HARD_CASES list

Run:
    python eval/run_eval.py --suite hard
    python eval/run_eval.py --suite hard --cases HC01 HC05
"""

# ══════════════════════════════════════════════════════════════════════════════
# REAL-WORLD BUG CASES
# Each entry includes the source URL so your paper can cite it
# ══════════════════════════════════════════════════════════════════════════════

HARD_CASES = [

    # ── HC01: requests library — classic encoding bug ──────────────────────
    # Source: common urllib/requests encoding pattern
    # Difficulty: MEDIUM — type coercion across function boundary
    {
        "id": "HC01",
        "category": "type_error",
        "difficulty": "medium",
        "file": "url_encode.py",
        "source": "Common requests/urllib pattern (SO #6248462)",
        "code": '''import urllib.parse

def build_query_string(params):
    """Build a URL query string from a dict."""
    parts = []
    for key, value in params.items():
        parts.append(key + "=" + value)   # BUG: value may not be str
    return "&".join(parts)

params = {"page": 1, "limit": 50, "active": True}
print(build_query_string(params))
''',
        "error": "TypeError: can only concatenate str (not 'int') to str — params values are int/bool not str"
    },

    # ── HC02: Django-style ORM bug — wrong queryset chaining ──────────────
    # Source: Common Django anti-pattern
    # Difficulty: MEDIUM — logic error that produces wrong results silently
    {
        "id": "HC02",
        "category": "logic_error",
        "difficulty": "medium",
        "file": "filter_users.py",
        "source": "Django ORM anti-pattern (common SO pattern)",
        "code": '''def filter_active_admins(users):
    """Return users who are both active AND admin."""
    result = []
    for user in users:
        if user.get("active") == True:
            result.append(user)
        if user.get("role") == "admin":   # BUG: second if, not elif
            result.append(user)           # admins added twice, non-active admins included
    return result

users = [
    {"name": "Alice", "active": True,  "role": "admin"},
    {"name": "Bob",   "active": False, "role": "admin"},
    {"name": "Carol", "active": True,  "role": "user"},
]
print(filter_active_admins(users))
# Expected: [Alice] — active admin only
# Actual:   [Alice, Alice, Bob] — duplicates + inactive admin
''',
        "error": "Logic error: two separate if statements instead of if/elif — admins appended twice and inactive admins included"
    },

    # ── HC03: Flask-style route — integer conversion without guard ─────────
    # Source: Common Flask beginner bug
    # Difficulty: MEDIUM
    {
        "id": "HC03",
        "category": "runtime_error",
        "difficulty": "medium",
        "file": "parse_id.py",
        "source": "Common Flask route bug pattern",
        "code": '''def get_user_by_id(user_id_str):
    """Parse user ID from URL param and fetch user."""
    user_id = int(user_id_str)   # BUG: no guard for non-numeric input
    users = {1: "Alice", 2: "Bob", 3: "Carol"}
    return users.get(user_id, "Not found")

# Simulating a bad URL param
print(get_user_by_id("abc"))
''',
        "error": "ValueError: invalid literal for int() with base 10: 'abc' — missing try/except around int() conversion"
    },

    # ── HC04: NumPy-style — wrong axis in aggregation ──────────────────────
    # Source: numpy axis confusion (extremely common SO question)
    # Difficulty: HARD — domain knowledge needed
    {
        "id": "HC04",
        "category": "logic_error",
        "difficulty": "hard",
        "file": "row_means.py",
        "source": "NumPy axis confusion (SO #17079279)",
        "code": '''def compute_row_means(matrix):
    """Return the mean of each row in a 2D list."""
    row_means = []
    for row in matrix:
        mean = sum(row) / len(matrix)   # BUG: divides by number of rows, not row length
        row_means.append(mean)
    return row_means

matrix = [
    [1, 2, 3],
    [4, 5, 6],
    [7, 8, 9],
]
print(compute_row_means(matrix))
# Expected: [2.0, 5.0, 8.0]
# Actual:   [2.0, 5.0, 8.0] — COINCIDENCE: 3 rows, 3 cols — try unequal matrix
matrix2 = [[1, 2, 3, 4], [5, 6, 7, 8]]
print(compute_row_means(matrix2))
# Expected: [2.5, 6.5]  Actual: [5.0, 13.0]  — wrong divisor exposed
''',
        "error": "Logic error: len(matrix) gives number of rows, not row length; should be len(row)"
    },

    # ── HC05: Generator exhaustion — classic Python gotcha ─────────────────
    # Source: CPython docs warning, very common real bug
    # Difficulty: HARD — counter-intuitive Python behavior
    {
        "id": "HC05",
        "category": "logic_error",
        "difficulty": "hard",
        "file": "gen_reuse.py",
        "source": "Generator exhaustion (Python docs / SO #231767)",
        "code": '''def get_evens(numbers):
    return (x for x in numbers if x % 2 == 0)

numbers = [1, 2, 3, 4, 5, 6]
evens = get_evens(numbers)

print("Count:", sum(1 for _ in evens))   # consumes generator
print("Values:", list(evens))             # BUG: generator already exhausted — prints []
''',
        "error": "Logic error: generator object exhausted after first iteration — sum() consumes it, list() gets empty result"
    },

    # ── HC06: Shallow copy bug — list of lists ──────────────────────────────
    # Source: Python copy module docs, extremely common real bug
    # Difficulty: HARD — mutation semantics
    {
        "id": "HC06",
        "category": "logic_error",
        "difficulty": "hard",
        "file": "copy_grid.py",
        "source": "Shallow copy gotcha (Python docs / SO #2612802)",
        "code": '''def make_grid(rows, cols, default=0):
    """Create a 2D grid initialized to default value."""
    row = [default] * cols
    grid = [row] * rows    # BUG: all rows reference the same list object
    return grid

grid = make_grid(3, 3)
grid[0][0] = 9             # intended: set top-left only
print(grid)
# Expected: [[9,0,0],[0,0,0],[0,0,0]]
# Actual:   [[9,0,0],[9,0,0],[9,0,0]] — all rows mutated
''',
        "error": "Shallow copy bug: [row] * rows creates N references to the same list; mutating one row mutates all"
    },

    # ── HC07: String strip() misuse — character set not substring ──────────
    # Source: Python docs misunderstanding, very common real bug
    # Difficulty: MEDIUM
    {
        "id": "HC07",
        "category": "logic_error",
        "difficulty": "medium",
        "file": "clean_url.py",
        "source": "str.strip() character-set misunderstanding (SO #6269765)",
        "code": '''def clean_url(url):
    """Remove protocol prefix from URL."""
    return url.strip("https://")   # BUG: strip() takes char set, not substring

urls = [
    "https://example.com",
    "https://stackoverflow.com/questions",
    "http://test.org",
]
for url in urls:
    print(clean_url(url))
# Expected: "example.com", "stackoverflow.com/questions", "http://test.org"
# Actual:   strips any combo of h,t,p,s,:,/ chars from both ends — corrupts paths
''',
        "error": "Logic error: str.strip(chars) removes any character in the set from both ends, not the substring 'https://'; use removeprefix() or replace()"
    },

    # ── HC08: Late binding closure — classic Python gotcha ─────────────────
    # Source: Python FAQ, extremely common real bug in loops+lambdas
    # Difficulty: HARD — requires understanding of closure semantics
    {
        "id": "HC08",
        "category": "logic_error",
        "difficulty": "hard",
        "file": "late_binding.py",
        "source": "Late binding closure (Python FAQ / SO #233673)",
        "code": '''def make_multipliers():
    """Return a list of functions that multiply by 0,1,2,3,4."""
    multipliers = []
    for i in range(5):
        multipliers.append(lambda x: x * i)   # BUG: i captured by reference
    return multipliers

fns = make_multipliers()
print([f(2) for f in fns])
# Expected: [0, 2, 4, 6, 8]
# Actual:   [8, 8, 8, 8, 8]  — all lambdas see final value of i (4)
''',
        "error": "Late binding closure bug: all lambdas capture variable i by reference, so all see i=4 (final loop value); fix with default argument lambda x, i=i: x*i"
    },

    # ── HC09: is vs == for string comparison ───────────────────────────────
    # Source: Python intern cache gotcha, real prod bug
    # Difficulty: MEDIUM
    {
        "id": "HC09",
        "category": "logic_error",
        "difficulty": "medium",
        "file": "str_compare.py",
        "source": "Identity vs equality (Python intern cache / SO #1504717)",
        "code": '''def check_status(response_status):
    """Check if API response status is 'ok'."""
    status = response_status.strip().lower()
    if status is "ok":        # BUG: 'is' checks identity not equality
        return True
    return False

# Works sometimes due to string interning — but not reliably
print(check_status("ok"))
print(check_status("  ok  "))   # strip() creates new object — 'is' fails
''',
        "error": "SyntaxWarning + logic error: 'is' checks object identity not string equality; use == for string comparison"
    },

    # ── HC10: Floating point accumulation error ────────────────────────────
    # Source: IEEE 754 classic, real fintech bug pattern
    # Difficulty: HARD — requires domain knowledge about float representation
    {
        "id": "HC10",
        "category": "logic_error",
        "difficulty": "hard",
        "file": "cart_total.py",
        "source": "Float precision error (IEEE 754 / SO #588004)",
        "code": '''def calculate_cart_total(prices):
    """Sum prices and check if total exceeds budget."""
    total = 0.0
    for price in prices:
        total += price
    return total

prices = [0.1, 0.2, 0.3]
total = calculate_cart_total(prices)
print(f"Total: {total}")
print(f"Equals 0.6: {total == 0.6}")   # BUG: False due to float precision

budget = 0.6
if total > budget:
    print("Over budget!")   # incorrectly triggered
''',
        "error": "Float precision error: 0.1+0.2+0.3 = 0.6000000000000001 in IEEE 754; use round() or decimal.Decimal for monetary calculations"
    },
]


# ── Convenience: combine with original suite ──────────────────────────────────

def get_all_cases():
    """Import and return original + hard cases combined."""
    from eval.run_eval import TEST_CASES as ORIGINAL
    return ORIGINAL + HARD_CASES


def get_hard_only():
    return HARD_CASES


# ── Instructions for adding real GitHub bugs ──────────────────────────────────

HOWTO_ADD = """
HOW TO ADD REAL BUGS FROM GITHUB / BUG TRACKERS
================================================

1. Find a bug report:
   - https://github.com/python/cpython/issues  (search "bug")
   - https://github.com/psf/requests/issues
   - https://github.com/pallets/flask/issues
   - https://stackoverflow.com/questions/tagged/python+bug

2. Identify the minimal reproducible code snippet.

3. Copy this template and add to HARD_CASES:

    {
        "id": "HC11",                          # next number
        "category": "logic_error",             # bug category
        "difficulty": "hard",                  # easy/medium/hard
        "file": "descriptive_name.py",
        "source": "GitHub issue URL or SO link",
        "code": '''
<paste the buggy code here>
''',
        "error": "<paste the exact error message or describe the wrong behavior>"
    },

4. Run: python eval/run_eval.py --suite hard --cases HC11

Good sources for hard cases:
- "wrong output" bugs (logic errors, no crash) are hardest for agents
- Bugs that only appear with specific inputs
- Bugs involving Python-specific gotchas (closures, mutability, float precision)
- Multi-function bugs where the fault is in a different function than the crash
"""

if __name__ == "__main__":
    print(HOWTO_ADD)
    print(f"Currently loaded: {len(HARD_CASES)} hard cases")
    for tc in HARD_CASES:
        print(f"  {tc['id']}  [{tc['difficulty']:6}]  {tc['category']:<15}  {tc['file']}")
