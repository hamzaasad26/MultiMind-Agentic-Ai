"""
data/issues.py — SWE-bench Lite sample issues used for the baseline evaluation.

Each issue is a dict with:
  id          : SWE-bench issue ID
  repo        : GitHub repository (owner/name)
  title       : Short issue title
  description : Full issue description (what the bug is)
  hints       : Hints text from the SWE-bench dataset (optional context)
  test_patch  : The test that must pass for the fix to be accepted
  difficulty  : easy / medium / hard
"""

SAMPLE_ISSUES = [
    {
        "id": "django__django-11001",
        "repo": "django/django",
        "title": "Incorrect URL resolution when SCRIPT_NAME is set",
        "description": (
            "When the SCRIPT_NAME WSGI environment variable is set (e.g. when "
            "Django is mounted at a subpath like /myapp), the reverse() function "
            "returns URLs without the script prefix. This causes broken internal "
            "links in any deployment that uses a URL prefix.\n\n"
            "Steps to reproduce:\n"
            "1. Set SCRIPT_NAME = '/myapp' in your WSGI environment\n"
            "2. Call reverse('some-view') inside a request handler\n"
            "3. Expected: '/myapp/some-view/'\n"
            "4. Got: '/some-view/'\n\n"
            "The bug is in django/urls/resolvers.py — get_script_prefix() is not "
            "called when constructing the reversed URL."
        ),
        "hints": (
            "Look at django/urls/resolvers.py, specifically the reverse() method. "
            "The script prefix from get_script_prefix() should be prepended to the "
            "resolved URL."
        ),
        "test_patch": (
            "def test_reverse_with_script_name():\n"
            "    from django.test import RequestFactory\n"
            "    from django.urls import reverse\n"
            "    rf = RequestFactory(SCRIPT_NAME='/myapp')\n"
            "    request = rf.get('/')\n"
            "    url = reverse('index')\n"
            "    assert url.startswith('/myapp'), f'Expected /myapp prefix, got {url}'\n"
        ),
        "difficulty": "medium",
        "expected_files": ["django/urls/resolvers.py"],
    },
    {
        "id": "sympy__sympy-20442",
        "repo": "sympy/sympy",
        "title": "simplify() does not reduce (x**2 - 1) / (x - 1)",
        "description": (
            "sympy.simplify() fails to cancel the common (x-1) factor in rational "
            "polynomial expressions. It should simplify (x**2 - 1) / (x - 1) to "
            "(x + 1), but instead returns the original expression unchanged.\n\n"
            "Reproduction:\n"
            ">>> from sympy import symbols, simplify\n"
            ">>> x = symbols('x')\n"
            ">>> simplify((x**2 - 1) / (x - 1))\n"
            "# Returns: (x**2 - 1)/(x - 1)   <-- wrong\n"
            "# Expected: x + 1\n\n"
            "The cancel() step in simplify() is not being triggered for this class "
            "of rational expressions."
        ),
        "hints": (
            "Check sympy/simplify/simplify.py. The simplify() function has a series "
            "of transformations it tries. The cancel() call should factor and cancel "
            "common polynomial factors in rational expressions."
        ),
        "test_patch": (
            "def test_simplify_rational_cancel():\n"
            "    from sympy import symbols, simplify\n"
            "    x = symbols('x')\n"
            "    result = simplify((x**2 - 1) / (x - 1))\n"
            "    assert result == x + 1, f'Expected x+1, got {result}'\n"
        ),
        "difficulty": "easy",
        "expected_files": ["sympy/simplify/simplify.py"],
    },
    {
        "id": "flask__flask-4923",
        "repo": "pallets/flask",
        "title": "Blueprint url_prefix ignored when register_blueprint called twice",
        "description": (
            "Registering the same Blueprint instance twice with different url_prefix "
            "values causes the second prefix to be silently dropped. Flask uses the "
            "first registration's prefix for all subsequent registrations of the same "
            "Blueprint object.\n\n"
            "Reproduction:\n"
            "    bp = Blueprint('api', __name__)\n"
            "    app.register_blueprint(bp, url_prefix='/v1')\n"
            "    app.register_blueprint(bp, url_prefix='/v2')  # silently ignored\n\n"
            "The Blueprint._got_registered_once guard prevents re-initialisation of "
            "the url_prefix on second registration."
        ),
        "hints": (
            "Look at src/flask/blueprints.py, specifically the make_setup_state() "
            "method and the _got_registered_once guard. The url_prefix passed to "
            "register_blueprint() should override the stored one on each call."
        ),
        "test_patch": (
            "def test_blueprint_dual_registration():\n"
            "    from flask import Flask, Blueprint\n"
            "    app = Flask(__name__)\n"
            "    bp = Blueprint('api', __name__)\n"
            "    @bp.route('/ping')\n"
            "    def ping(): return 'pong'\n"
            "    app.register_blueprint(bp, url_prefix='/v1')\n"
            "    app.register_blueprint(bp, url_prefix='/v2')\n"
            "    with app.test_client() as c:\n"
            "        assert c.get('/v1/ping').status_code == 200\n"
            "        assert c.get('/v2/ping').status_code == 200\n"
        ),
        "difficulty": "hard",
        "expected_files": ["src/flask/blueprints.py"],
    },
    {
        "id": "requests__requests-5414",
        "repo": "psf/requests",
        "title": "PreparedRequest.copy() does not deep-copy hooks",
        "description": (
            "PreparedRequest.copy() copies the hooks dict by reference rather than "
            "by value. This means that modifying hooks on the copied request also "
            "mutates the original request's hooks, violating the expected semantics "
            "of copy().\n\n"
            "Reproduction:\n"
            "    import requests\n"
            "    req = requests.Request('GET', 'https://example.com')\n"
            "    prep = req.prepare()\n"
            "    prep.hooks['response'].append(lambda r, *a, **kw: None)\n"
            "    copy = prep.copy()\n"
            "    copy.hooks['response'].append(lambda r, *a, **kw: None)\n"
            "    # prep.hooks is now mutated — wrong!\n\n"
            "Fix: use copy.deepcopy(self.hooks) in PreparedRequest.copy()."
        ),
        "hints": (
            "See requests/models.py, PreparedRequest.copy(). Replace the hooks "
            "assignment with a deep copy."
        ),
        "test_patch": (
            "def test_prepared_request_copy_hooks_independent():\n"
            "    import copy as copy_module\n"
            "    from requests import Request\n"
            "    req = Request('GET', 'https://httpbin.org/get')\n"
            "    prep = req.prepare()\n"
            "    copied = prep.copy()\n"
            "    copied.hooks['response'].append(lambda r, *a, **kw: None)\n"
            "    assert len(prep.hooks['response']) != len(copied.hooks['response']), \\\n"
            "        'Hooks should be independent after copy()'\n"
        ),
        "difficulty": "easy",
        "expected_files": ["requests/models.py"],
    },
    {
        "id": "scikit-learn__scikit-learn-14983",
        "repo": "scikit-learn/scikit-learn",
        "title": "RepeatedKFold does not respect random_state across fits",
        "description": (
            "When random_state is explicitly set on RepeatedKFold, calling split() "
            "multiple times on a pipeline produces different fold splits each time. "
            "The random state is not reset between calls, making results "
            "non-reproducible even when random_state is fixed.\n\n"
            "Reproduction:\n"
            "    from sklearn.model_selection import RepeatedKFold\n"
            "    import numpy as np\n"
            "    X = np.arange(20).reshape(10, 2)\n"
            "    rkf = RepeatedKFold(n_splits=2, n_repeats=3, random_state=42)\n"
            "    splits1 = list(rkf.split(X))\n"
            "    splits2 = list(rkf.split(X))\n"
            "    # splits1 != splits2  <-- wrong, should be identical\n\n"
            "Root cause: _iter_test_masks() does not re-seed from random_state on "
            "each call — it advances the numpy RandomState object."
        ),
        "hints": (
            "See sklearn/model_selection/_split.py, RepeatedKFold._iter_test_masks(). "
            "The random state should be re-seeded from self.random_state at the start "
            "of each split() call to ensure reproducibility."
        ),
        "test_patch": (
            "def test_repeated_kfold_reproducible():\n"
            "    from sklearn.model_selection import RepeatedKFold\n"
            "    import numpy as np\n"
            "    X = np.arange(20).reshape(10, 2)\n"
            "    rkf = RepeatedKFold(n_splits=2, n_repeats=3, random_state=42)\n"
            "    splits1 = [tuple(map(list, s)) for s in rkf.split(X)]\n"
            "    splits2 = [tuple(map(list, s)) for s in rkf.split(X)]\n"
            "    assert splits1 == splits2, 'Splits should be identical with fixed random_state'\n"
        ),
        "difficulty": "hard",
        "expected_files": ["sklearn/model_selection/_split.py"],
    },
]


def get_issue(issue_id: str) -> dict:
    """Return an issue by ID, or raise KeyError."""
    for issue in SAMPLE_ISSUES:
        if issue["id"] == issue_id:
            return issue
    raise KeyError(f"Issue not found: {issue_id}")


def list_issue_ids() -> list[str]:
    return [iss["id"] for iss in SAMPLE_ISSUES]
