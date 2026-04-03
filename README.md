# SWE-bench Baseline: MetaGPT-style Multi-Agent System

A faithful implementation of the MetaGPT baseline pipeline for repository-level
bug fixing, evaluated on SWE-bench Lite issues.

## Architecture

```
Issue Description (plain text)
        ↓
   [Planner Agent]      — decomposes into subtasks (plain text list)
        ↓
   [Coder Agent]        — generates patch from subtasks (plain text diff)
        ↓
   [Executor Agent]     — applies patch, runs tests (fixed retry loop)
        ↓
   [Tester Agent]       — verifies results, reports pass/fail
        ↓
   Result (pass/fail + metrics)
```

### Known Baseline Limitations (by design)
| Limitation | Why It Happens |
|---|---|
| Inconsistent context | Agents exchange plain text strings, no structured state |
| Redundancy | Multiple agents re-analyse the same code independently |
| Cascading errors | Mistakes early in pipeline go undetected until Tester |
| No dynamic replanning | Fixed 4-stage pipeline, retry loop only |
| No coordination metrics | Only success rate is measured |

---

## Setup

### Requirements
- Python 3.9+
- An Anthropic API key

### Install

```bash
tar -xzf swe_bench_baseline.tar.gz
cd swe_bench_baseline
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### Configure

```bash
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

---

## Usage

### Run on a single issue (interactive)
```bash
python main.py --issue django__django-11001
```

### Run all 5 sample issues
```bash
python main.py --all
```

### Run with verbose logging
```bash
python main.py --all --verbose
```

### Run in dry-run mode (no API calls, uses mock responses)
```bash
python main.py --all --dry-run
```

### Generate results report
```bash
python main.py --all --report
```

---

## Output

Results are saved to `results/` as JSON files:
```
results/
  run_20240101_120000/
    django__django-11001.json
    sympy__sympy-20442.json
    ...
    summary.json
```

Each result file contains:
- Agent messages (plain text, as passed between agents)
- Generated patch
- Test output
- Detected baseline limitations
- Pass/fail status

---

## Project Structure

```
swe_bench_baseline/
├── main.py               # Entry point
├── pipeline.py           # MetaGPT-style pipeline orchestrator
├── config.py             # Configuration
├── requirements.txt
├── .env.example
├── agents/
│   ├── base_agent.py     # Base agent class
│   ├── planner.py        # Planner agent
│   ├── coder.py          # Coder agent
│   ├── executor.py       # Executor agent
│   └── tester.py         # Tester agent
├── tools/
│   ├── file_tools.py     # File system operations
│   └── test_runner.py    # Test execution
├── data/
│   └── issues.py         # SWE-bench Lite sample issues
├── results/              # Output directory (auto-created)
└── tests/
    └── test_pipeline.py  # Unit tests
```
