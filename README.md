# MultiMind: A Multi-Agent System for Automated Bug Localization and Code Repair
### Umema Ashar 22i2036 | Tabidah Usmani 22i2070 | Hamza Asad 22i1908 
A collaborative AI system where four specialized agents (Planner, Coder, Tester, Reviewer) autonomously diagnose and fix bugs in Python code. Built with LangGraph and Groq (Llama 3.3 70B).


## Architecture
![Alt text](docs/multimind_architecture.svg)

## Project Structure

```
multimind/
├── memory.py               # Shared AgentState schema
├── graph.py                # LangGraph orchestrator + retry loop
├── agents/
│   ├── planner.py          # Bug diagnosis + repair plan
│   ├── coder.py            # Code rewriting
│   ├── tester.py           # Code execution + verdict
│   └── reviewer.py         # Scoring + approve/retry gate
├── tools/
│   └── file_tools.py       # execute_code, parse_ast, make_diff
├── eval/
│   ├── run_eval.py         # Evaluation suite (15 original + 10 hard cases)
│   ├── hard_cases.py       # Real-world bug cases from open-source projects
│   └── analyze_results.py  # Paper-ready table generator
├── demo/
│   ├── app.py              # Flask web UI
│   └── terminal_ui.py      # Rich terminal UI
└── test_cases/
    └── smoke_test.py       # Quick 3-case sanity check
```

---

## Setup

### 1. Clone and create virtual environment

```bash
git clone <your-repo-url>
cd multimind
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install langgraph langchain-groq langchain-core python-dotenv flask rich
```

### 3. Get a free Groq API key

Go to [console.groq.com](https://console.groq.com) → create a free account → API Keys → Create key.

### 4. Create `.env` file

Create a file called `.env` in the `multimind/` root:

```
GROQ_API_KEY=your_key_here
```

### 5. Verify setup

```bash
python -c "
from langchain_groq import ChatGroq
from dotenv import load_dotenv
load_dotenv()
llm = ChatGroq(model='llama-3.3-70b-versatile')
print(llm.invoke('Say: setup works').content)
"
```

You should see `setup works`. If so, you're ready.

---

## Quick Start

### Run a smoke test (3 cases, ~15 seconds)

```bash
python test_cases/smoke_test.py 1
```

Expected output — you should see all four agents printing their results:

```
============================================================
[Planner | iter=0] Located bug: find_max, lines 2-5 | Type: off_by_one
...
[Coder] Fix applied. Syntax: OK
...
[Tester] PASS | Exit code: 0 | Regression risk: LOW
...
[Reviewer | iter=1] Score: 9/10 | APPROVED
============================================================
```

---

## Demo UI

### Web app (recommended for presentations)

```bash
python demo/app.py
```

Open [http://localhost:5000](http://localhost:5000) in your browser.

**Try this example in the UI:**

Paste into the code box:

```python
def celsius_to_fahrenheit(temps):
    results = []
    for c in temps:
        f = (c * 9/5) + 23    # BUG: should be + 32
        results.append(f)
    return results

readings = [0, 100, -40, 37]
converted = celsius_to_fahrenheit(readings)
print(converted)
# Expected: [32.0, 212.0, -40.0, 98.6]
# Actual:   [23.0, 203.0, -49.0, 89.6]
```

Paste into the error box:

```
Logic error: celsius_to_fahrenheit returns wrong values — all results are 9 degrees too low. Expected [32.0, 212.0, -40.0, 98.6] but got [23.0, 203.0, -49.0, 89.6]
```

Click **Run MultiMind** or press `Ctrl+Enter`. Watch each agent card light up in sequence.

The UI also has 5 preset bugs in the top bar — click any of them to auto-fill.

---

### Terminal UI (good for live coding demos)

```bash
# Install rich if you haven't
pip install rich

# Run a preset
python demo/terminal_ui.py --preset 1    # IndexError
python demo/terminal_ui.py --preset 2    # Shallow copy
python demo/terminal_ui.py --preset 3    # Late binding closure

# List all presets
python demo/terminal_ui.py --list

# Run on your own file
python demo/terminal_ui.py --file path/to/buggy.py --error "your error here"
```

---

## Evaluation

### Run original 15 test cases

```bash
python eval/run_eval.py
```

### Run hard cases (real-world bugs from open-source)

```bash
python eval/run_eval.py --suite hard --out eval/hard_results.json
```

### Run everything (25 cases total)

```bash
python eval/run_eval.py --suite all --out eval/full_results.json
```

### Run specific cases

```bash
python eval/run_eval.py --cases TC01 TC03 HC05
```

### Preview cases without running

```bash
python eval/run_eval.py --dry
python eval/run_eval.py --suite hard --dry
```

### Generate paper-ready tables from results

```bash
python eval/analyze_results.py
python eval/analyze_results.py --in eval/hard_results.json
```

---

## Adding Your Own Test Cases

Open `eval/hard_cases.py` and add an entry to `HARD_CASES`:

```python
{
    "id": "HC11",
    "category": "logic_error",
    "difficulty": "hard",
    "file": "my_bug.py",
    "source": "GitHub issue URL or description",
    "code": '''
def my_function():
    # your buggy code here
    pass
''',
    "error": "Description of what goes wrong"
},
```

Then run:

```bash
python eval/run_eval.py --suite hard --cases HC11
```

To see a full how-to with suggested sources for real bugs:

```bash
python eval/hard_cases.py
```

---

## How It Works

```
Input (buggy code + error)
        │
        ▼
   ┌─────────┐
   │ Planner │  → reads code, locates bug, writes repair plan
   └────┬────┘
        │
        ▼
   ┌─────────┐
   │  Coder  │  → implements the fix, validates syntax
   └────┬────┘
        │
        ▼
   ┌─────────┐
   │  Tester │  → executes fixed code, interprets results
   └────┬────┘
        │
        ▼
   ┌──────────┐
   │ Reviewer │  → scores fix (0-10), approves or rejects
   └────┬─────┘
        │
   ┌────┴──────────────────┐
   │                       │
Score ≥ 7 + tests pass    Score < 7 or tests fail
        │                       │
        ▼                       ▼
     Output              Back to Planner
  (fixed code +          (with feedback,
   full report)           max 3 retries)
```

---

## Evaluation Metrics

| Metric | Description |
|---|---|
| Success rate | % of tasks where Reviewer approved the fix |
| Tests passed | % of tasks where fixed code executed correctly |
| Avg iterations | Average retry loops needed per task |
| Review score | Reviewer's 0–10 quality rating |
| Error propagation | Cases where Reviewer approved despite test failure |
| Token cost | Estimated tokens consumed per task |

---

## Troubleshooting

**`model_decommissioned` error**
The model name changed. Open all files in `agents/` and replace any old model name with:
```python
model="llama-3.3-70b-versatile"
```

**`ModuleNotFoundError: No module named 'langgraph'`**
Make sure your virtual environment is activated:
```bash
source venv/bin/activate
pip install langgraph langchain-groq langchain-core python-dotenv
```

**`GROQ_API_KEY not found`**
Make sure your `.env` file is in the `multimind/` root directory (same folder as `graph.py`), not inside a subfolder.

**Flask app shows blank page**
Try a different browser or disable any browser extensions that block localhost. Also check the terminal for error messages.

**Tester always returns FAIL**
This is expected for some logic error cases where the buggy code runs but gives wrong output. The Reviewer takes this into account when scoring.

---

## Tech Stack

| Component | Technology |
|---|---|
| Agent framework | LangGraph |
| LLM | Groq — Llama 3.3 70B Versatile (free) |
| Web UI | Flask + SSE (Server-Sent Events) |
| Terminal UI | Rich |
| Code execution | Python subprocess (sandboxed temp files) |
| State management | LangGraph TypedDict state graph |
