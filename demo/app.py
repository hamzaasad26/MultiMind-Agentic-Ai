"""
demo/app.py — MultiMind Web Demo
A Flask web app for live demonstration at the poster session.
Paste any buggy Python code, watch all 4 agents work in real time via SSE.

Install:  pip install flask
Run:      python demo/app.py
Open:     http://localhost:5000
"""

import sys
import os
import json
import threading
import queue
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, render_template_string, request, Response, jsonify

app = Flask(__name__)

# ── Patch agent nodes to emit SSE events ──────────────────────────────────────

_event_queue: queue.Queue = queue.Queue()


def emit(agent: str, status: str, detail: str = ""):
    _event_queue.put({"agent": agent, "status": status, "detail": detail})


def patched_run(buggy_code: str, error_description: str, file_name: str):
    """Run the pipeline but intercept agent outputs for streaming."""
    from graph import run as original_run

    # Monkey-patch print to capture agent banners
    original_print = __builtins__.__dict__["print"] if isinstance(__builtins__, dict) else print

    results = {}

    def capturing_run():
        emit("planner",  "running", "Analyzing bug location and type...")
        emit("coder",    "waiting", "")
        emit("tester",   "waiting", "")
        emit("reviewer", "waiting", "")

        try:
            state = original_run(buggy_code, error_description, file_name)

            emit("planner",  "done",    f"{state.get('bug_type','?')} at {state.get('bug_location','?')}")
            emit("coder",    "done",    state.get("diff_summary", "")[:120])
            emit("tester",   "done",    "PASS" if state.get("tests_passed") else "FAIL")
            emit("reviewer", "done",    f"Score: {state.get('review_score',0)}/10 — {'APPROVED' if state.get('approved') else 'RETRYING'}")
            emit("__done__", "done",    json.dumps({
                "fixed_code":      state.get("fixed_code", ""),
                "diff_summary":    state.get("diff_summary", ""),
                "test_results":    state.get("test_results", ""),
                "review_score":    state.get("review_score", 0),
                "review_feedback": state.get("review_feedback", ""),
                "bug_type":        state.get("bug_type", ""),
                "bug_location":    state.get("bug_location", ""),
                "iterations":      state.get("iteration", 1),
                "approved":        state.get("approved", False),
                "messages":        state.get("messages", []),
            }))
        except Exception as e:
            emit("__error__", "error", str(e))

    t = threading.Thread(target=capturing_run, daemon=True)
    t.start()


# ── HTML template (single-file, no external files needed) ────────────────────

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>MultiMind — AI Bug Repair Demo</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Space+Mono:wght@400;700&family=DM+Sans:wght@300;400;500;600&display=swap" rel="stylesheet">
<style>
  :root {
    --bg:       #0a0b0f;
    --bg2:      #12141a;
    --bg3:      #1a1d26;
    --border:   #2a2d3a;
    --accent:   #6c63ff;
    --accent2:  #00d4aa;
    --warn:     #ff6b35;
    --text:     #e8eaf0;
    --muted:    #6b7080;
    --green:    #00c896;
    --red:      #ff4757;
    --mono:     'Space Mono', monospace;
    --sans:     'DM Sans', sans-serif;
  }

  * { box-sizing: border-box; margin: 0; padding: 0; }

  body {
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    min-height: 100vh;
    overflow-x: hidden;
  }

  /* ── Grid noise background ── */
  body::before {
    content: '';
    position: fixed;
    inset: 0;
    background-image:
      linear-gradient(var(--border) 1px, transparent 1px),
      linear-gradient(90deg, var(--border) 1px, transparent 1px);
    background-size: 40px 40px;
    opacity: 0.25;
    pointer-events: none;
    z-index: 0;
  }

  .wrap {
    position: relative;
    z-index: 1;
    max-width: 1200px;
    margin: 0 auto;
    padding: 2rem 1.5rem 4rem;
  }

  /* ── Header ── */
  header {
    display: flex;
    align-items: baseline;
    gap: 1rem;
    margin-bottom: 2.5rem;
    padding-bottom: 1.5rem;
    border-bottom: 1px solid var(--border);
  }

  .logo {
    font-family: var(--mono);
    font-size: 1.6rem;
    font-weight: 700;
    letter-spacing: -0.03em;
    background: linear-gradient(135deg, var(--accent), var(--accent2));
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
  }

  .tagline {
    font-size: 0.8rem;
    color: var(--muted);
    letter-spacing: 0.12em;
    text-transform: uppercase;
    font-weight: 500;
  }

  /* ── Main layout ── */
  .main-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1.5rem;
  }

  @media (max-width: 768px) {
    .main-grid { grid-template-columns: 1fr; }
  }

  /* ── Panel ── */
  .panel {
    background: var(--bg2);
    border: 1px solid var(--border);
    border-radius: 12px;
    overflow: hidden;
  }

  .panel-header {
    padding: 0.75rem 1rem;
    background: var(--bg3);
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-family: var(--mono);
    font-size: 0.72rem;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.1em;
  }

  .dot {
    width: 8px; height: 8px;
    border-radius: 50%;
    background: var(--border);
    flex-shrink: 0;
  }
  .dot.green  { background: var(--green); }
  .dot.accent { background: var(--accent); }
  .dot.warn   { background: var(--warn); }
  .dot.red    { background: var(--red); }

  /* ── Code editor ── */
  .code-area {
    width: 100%;
    min-height: 220px;
    padding: 1rem;
    background: transparent;
    border: none;
    outline: none;
    color: var(--text);
    font-family: var(--mono);
    font-size: 0.8rem;
    line-height: 1.6;
    resize: vertical;
    tab-size: 4;
  }

  .error-area {
    width: 100%;
    padding: 0.75rem 1rem;
    background: transparent;
    border: none;
    border-top: 1px solid var(--border);
    outline: none;
    color: var(--warn);
    font-family: var(--mono);
    font-size: 0.78rem;
    resize: none;
    height: 64px;
  }

  /* ── Presets ── */
  .presets {
    padding: 0.75rem 1rem;
    border-top: 1px solid var(--border);
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
    align-items: center;
  }

  .presets-label {
    font-size: 0.7rem;
    color: var(--muted);
    font-family: var(--mono);
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin-right: 0.25rem;
  }

  .preset-btn {
    padding: 0.25rem 0.6rem;
    border: 1px solid var(--border);
    border-radius: 4px;
    background: var(--bg3);
    color: var(--muted);
    font-size: 0.7rem;
    font-family: var(--mono);
    cursor: pointer;
    transition: all 0.15s;
  }
  .preset-btn:hover {
    border-color: var(--accent);
    color: var(--accent);
  }

  /* ── Run button ── */
  .run-btn {
    width: 100%;
    padding: 0.9rem;
    background: var(--accent);
    border: none;
    border-radius: 0 0 11px 11px;
    color: #fff;
    font-family: var(--mono);
    font-size: 0.85rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    cursor: pointer;
    transition: all 0.2s;
    text-transform: uppercase;
  }
  .run-btn:hover:not(:disabled) {
    background: #7c74ff;
    transform: translateY(-1px);
  }
  .run-btn:disabled {
    background: var(--bg3);
    color: var(--muted);
    cursor: not-allowed;
    transform: none;
  }

  /* ── Agent pipeline ── */
  .pipeline {
    padding: 1rem;
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
  }

  .agent-card {
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 0.75rem 1rem;
    display: grid;
    grid-template-columns: 8px 1fr auto;
    gap: 0.75rem;
    align-items: start;
    transition: border-color 0.3s, background 0.3s;
    background: var(--bg3);
  }

  .agent-card.running {
    border-color: var(--accent);
    background: rgba(108, 99, 255, 0.06);
  }
  .agent-card.done {
    border-color: var(--green);
    background: rgba(0, 200, 150, 0.04);
  }
  .agent-card.error {
    border-color: var(--red);
    background: rgba(255, 71, 87, 0.04);
  }

  .agent-indicator {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: var(--border);
    margin-top: 4px;
    flex-shrink: 0;
    transition: background 0.3s;
  }
  .agent-card.running .agent-indicator {
    background: var(--accent);
    animation: pulse 1s infinite;
  }
  .agent-card.done .agent-indicator { background: var(--green); }
  .agent-card.error .agent-indicator { background: var(--red); }

  @keyframes pulse {
    0%, 100% { opacity: 1; transform: scale(1); }
    50%       { opacity: 0.5; transform: scale(1.4); }
  }

  .agent-name {
    font-family: var(--mono);
    font-size: 0.78rem;
    font-weight: 700;
    color: var(--text);
    letter-spacing: 0.05em;
    text-transform: uppercase;
  }

  .agent-detail {
    font-size: 0.75rem;
    color: var(--muted);
    margin-top: 0.2rem;
    font-family: var(--mono);
    white-space: pre-wrap;
    word-break: break-word;
  }

  .agent-badge {
    font-family: var(--mono);
    font-size: 0.65rem;
    padding: 0.15rem 0.5rem;
    border-radius: 4px;
    border: 1px solid var(--border);
    color: var(--muted);
    white-space: nowrap;
  }
  .agent-card.running .agent-badge {
    border-color: var(--accent);
    color: var(--accent);
  }
  .agent-card.done .agent-badge {
    border-color: var(--green);
    color: var(--green);
  }

  /* ── Score bar ── */
  .score-section {
    padding: 0.75rem 1rem;
    border-top: 1px solid var(--border);
    display: none;
  }
  .score-section.visible { display: block; }

  .score-label {
    font-family: var(--mono);
    font-size: 0.7rem;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin-bottom: 0.4rem;
    display: flex;
    justify-content: space-between;
  }

  .score-bar-bg {
    height: 6px;
    background: var(--border);
    border-radius: 3px;
    overflow: hidden;
  }

  .score-bar-fill {
    height: 100%;
    border-radius: 3px;
    background: linear-gradient(90deg, var(--accent), var(--accent2));
    transition: width 1s ease;
    width: 0%;
  }

  /* ── Output panel ── */
  .output-panel {
    grid-column: 1 / -1;
  }

  .output-tabs {
    display: flex;
    gap: 0;
    padding: 0 1rem;
    border-bottom: 1px solid var(--border);
    background: var(--bg3);
  }

  .tab-btn {
    padding: 0.6rem 1rem;
    background: none;
    border: none;
    border-bottom: 2px solid transparent;
    color: var(--muted);
    font-family: var(--mono);
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    cursor: pointer;
    transition: all 0.15s;
    margin-bottom: -1px;
  }
  .tab-btn.active {
    color: var(--accent);
    border-bottom-color: var(--accent);
  }
  .tab-btn:hover:not(.active) { color: var(--text); }

  .tab-content {
    display: none;
    padding: 1rem;
  }
  .tab-content.active { display: block; }

  .code-block {
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 1rem;
    font-family: var(--mono);
    font-size: 0.78rem;
    line-height: 1.7;
    white-space: pre-wrap;
    word-break: break-word;
    max-height: 340px;
    overflow-y: auto;
    color: var(--accent2);
  }

  .plain-block {
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 1rem;
    font-family: var(--mono);
    font-size: 0.76rem;
    line-height: 1.7;
    white-space: pre-wrap;
    word-break: break-word;
    max-height: 340px;
    overflow-y: auto;
    color: var(--text);
  }

  .meta-row {
    display: flex;
    gap: 1rem;
    margin-bottom: 1rem;
    flex-wrap: wrap;
  }

  .meta-chip {
    padding: 0.3rem 0.7rem;
    border: 1px solid var(--border);
    border-radius: 6px;
    font-family: var(--mono);
    font-size: 0.72rem;
    color: var(--muted);
  }
  .meta-chip span {
    color: var(--accent2);
    font-weight: 700;
  }

  .placeholder {
    color: var(--muted);
    font-family: var(--mono);
    font-size: 0.78rem;
    text-align: center;
    padding: 2rem;
  }

  /* ── Iteration log ── */
  .log-entry {
    display: flex;
    gap: 0.6rem;
    align-items: flex-start;
    padding: 0.3rem 0;
    border-bottom: 1px solid var(--border);
    font-family: var(--mono);
    font-size: 0.72rem;
  }
  .log-entry:last-child { border-bottom: none; }
  .log-time  { color: var(--muted); flex-shrink: 0; width: 55px; }
  .log-agent { color: var(--accent); flex-shrink: 0; width: 65px; }
  .log-msg   { color: var(--text); }
</style>
</head>
<body>
<div class="wrap">

  <header>
    <div class="logo">MultiMind</div>
    <div class="tagline">Multi-Agent Bug Repair System · Live Demo</div>
  </header>

  <div class="main-grid">

    <!-- ── Left: Input ── -->
    <div class="panel">
      <div class="panel-header">
        <div class="dot warn"></div>
        Input — Buggy Python Code
      </div>
      <textarea class="code-area" id="code" spellcheck="false" placeholder="# Paste your buggy Python code here...
def find_max(numbers):
    max_val = numbers[0]
    for i in range(1, len(numbers) + 1):
        if numbers[i] > max_val:
            max_val = numbers[i]
    return max_val"></textarea>
      <textarea class="error-area" id="error" rows="2" placeholder="Error description or traceback..."></textarea>
      <div class="presets">
        <span class="presets-label">Presets:</span>
      </div>
      <button class="run-btn" id="run-btn" onclick="runPipeline()">
        ▶ &nbsp; Run MultiMind
      </button>
    </div>

    <!-- ── Right: Agent pipeline ── -->
    <div class="panel">
      <div class="panel-header">
        <div class="dot accent"></div>
        Agent Pipeline
      </div>
      <div class="pipeline">
        <div class="agent-card" id="card-planner">
          <div class="agent-indicator"></div>
          <div>
            <div class="agent-name">01 · Planner</div>
            <div class="agent-detail" id="detail-planner">Waiting for input...</div>
          </div>
          <div class="agent-badge" id="badge-planner">idle</div>
        </div>
        <div class="agent-card" id="card-coder">
          <div class="agent-indicator"></div>
          <div>
            <div class="agent-name">02 · Coder</div>
            <div class="agent-detail" id="detail-coder">Waiting for plan...</div>
          </div>
          <div class="agent-badge" id="badge-coder">idle</div>
        </div>
        <div class="agent-card" id="card-tester">
          <div class="agent-indicator"></div>
          <div>
            <div class="agent-name">03 · Tester</div>
            <div class="agent-detail" id="detail-tester">Waiting for fix...</div>
          </div>
          <div class="agent-badge" id="badge-tester">idle</div>
        </div>
        <div class="agent-card" id="card-reviewer">
          <div class="agent-indicator"></div>
          <div>
            <div class="agent-name">04 · Reviewer</div>
            <div class="agent-detail" id="detail-reviewer">Waiting for results...</div>
          </div>
          <div class="agent-badge" id="badge-reviewer">idle</div>
        </div>
      </div>
      <div class="score-section" id="score-section">
        <div class="score-label">
          <span>Review Score</span>
          <span id="score-text">—</span>
        </div>
        <div class="score-bar-bg">
          <div class="score-bar-fill" id="score-fill"></div>
        </div>
      </div>
    </div>

    <!-- ── Bottom: Output tabs ── -->
    <div class="panel output-panel">
      <div class="output-tabs">
        <button class="tab-btn active" onclick="switchTab('fixed')">Fixed Code</button>
        <button class="tab-btn" onclick="switchTab('diff')">Diff</button>
        <button class="tab-btn" onclick="switchTab('tests')">Test Results</button>
        <button class="tab-btn" onclick="switchTab('log')">Agent Log</button>
      </div>
      <div class="tab-content active" id="tab-fixed">
        <div class="placeholder" id="placeholder-fixed">Fixed code will appear here after the run.</div>
        <div class="meta-row" id="meta-row" style="display:none"></div>
        <pre class="code-block" id="out-fixed" style="display:none"></pre>
      </div>
      <div class="tab-content" id="tab-diff">
        <pre class="plain-block" id="out-diff"><span style="color:var(--muted)">Diff summary will appear here.</span></pre>
      </div>
      <div class="tab-content" id="tab-tests">
        <pre class="plain-block" id="out-tests"><span style="color:var(--muted)">Test results will appear here.</span></pre>
      </div>
      <div class="tab-content" id="tab-log">
        <div id="out-log" style="font-family:var(--mono);font-size:0.75rem">
          <div class="placeholder">Agent message log will appear here.</div>
        </div>
      </div>
    </div>

  </div>
</div>

<script>
// ── Preset cases ─────────────────────────────────────────────────────────────
const PRESETS = [
  {
    label: "IndexError",
    code: `def find_max(numbers):\n    max_val = numbers[0]\n    for i in range(1, len(numbers) + 1):  # BUG\n        if numbers[i] > max_val:\n            max_val = numbers[i]\n    return max_val\n\nprint(find_max([3, 1, 4, 1, 5, 9]))`,
    error: "IndexError: list index out of range"
  },
  {
    label: "TypeError",
    code: `def greet(name, age):\n    return "Hello " + name + ", you are " + age + " years old."\n\nprint(greet("Alice", 30))`,
    error: "TypeError: can only concatenate str (not 'int') to str"
  },
  {
    label: "KeyError",
    code: `def word_count(words):\n    counts = {}\n    for word in words:\n        counts[word] += 1  # BUG\n    return counts\n\nprint(word_count(["hi", "hello", "hi"]))`,
    error: "KeyError: key does not exist on first access"
  },
  {
    label: "Logic",
    code: `def is_palindrome(s):\n    s = s.lower()\n    for i in range(len(s) // 2):\n        if s[i] != s[i]:  # BUG\n            return False\n    return True\n\nprint(is_palindrome("hello"))`,
    error: "Logic error: always returns True"
  },
  {
    label: "Shallow copy",
    code: `def make_grid(rows, cols):\n    row = [0] * cols\n    grid = [row] * rows  # BUG\n    return grid\n\ng = make_grid(3, 3)\ng[0][0] = 9\nprint(g)`,
    error: "Shallow copy bug: all rows are the same list object"
  },
];

const container = document.querySelector(".presets");
PRESETS.forEach(p => {
  const btn = document.createElement("button");
  btn.className = "preset-btn";
  btn.textContent = p.label;
  btn.onclick = () => {
    document.getElementById("code").value  = p.code;
    document.getElementById("error").value = p.error;
  };
  container.appendChild(btn);
});

// ── Tab switching ─────────────────────────────────────────────────────────────
function switchTab(name) {
  document.querySelectorAll(".tab-btn").forEach((b, i) => {
    const names = ["fixed","diff","tests","log"];
    b.classList.toggle("active", names[i] === name);
  });
  document.querySelectorAll(".tab-content").forEach(c => {
    c.classList.toggle("active", c.id === "tab-"+name);
  });
}

// ── Agent state management ────────────────────────────────────────────────────
function setAgent(name, status, detail) {
  const card   = document.getElementById("card-"+name);
  const det    = document.getElementById("detail-"+name);
  const badge  = document.getElementById("badge-"+name);
  if (!card) return;
  card.className  = "agent-card " + (status === "waiting" ? "" : status);
  det.textContent = detail || (status === "waiting" ? "Waiting..." : "");
  badge.textContent = status;
}

function resetAgents() {
  ["planner","coder","tester","reviewer"].forEach(a => setAgent(a, "idle", "Waiting..."));
  document.getElementById("score-section").classList.remove("visible");
  document.getElementById("score-fill").style.width = "0%";
  document.getElementById("out-fixed").style.display = "none";
  document.getElementById("placeholder-fixed").style.display = "block";
  document.getElementById("meta-row").style.display = "none";
  document.getElementById("out-diff").innerHTML  = '<span style="color:var(--muted)">Diff summary will appear here.</span>';
  document.getElementById("out-tests").innerHTML = '<span style="color:var(--muted)">Test results will appear here.</span>';
  document.getElementById("out-log").innerHTML   = '<div class="placeholder">Running...</div>';
}

// ── Main run function ─────────────────────────────────────────────────────────
let es = null;
const startTime = {};

function runPipeline() {
  const code  = document.getElementById("code").value.trim();
  const error = document.getElementById("error").value.trim();
  if (!code) { alert("Please paste some buggy code first."); return; }

  if (es) { es.close(); es = null; }
  resetAgents();

  const btn = document.getElementById("run-btn");
  btn.disabled   = true;
  btn.textContent = "⟳  Running...";

  startTime.global = Date.now();

  fetch("/run", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({code, error})
  }).then(r => r.json()).then(d => {
    const jobId = d.job_id;
    es = new EventSource("/stream/" + jobId);

    es.onmessage = (evt) => {
      const msg = JSON.parse(evt.data);

      if (msg.agent === "__done__") {
        es.close();
        const result = JSON.parse(msg.detail);
        showResults(result);
        btn.disabled    = false;
        btn.textContent = "▶  Run MultiMind";
        return;
      }

      if (msg.agent === "__error__") {
        es.close();
        setAgent("planner", "error", "Pipeline error: " + msg.detail);
        btn.disabled    = false;
        btn.textContent = "▶  Run MultiMind";
        return;
      }

      setAgent(msg.agent, msg.status, msg.detail);
    };

    es.onerror = () => {
      es.close();
      btn.disabled    = false;
      btn.textContent = "▶  Run MultiMind";
    };
  });
}

function showResults(r) {
  // Score bar
  const score = r.review_score || 0;
  document.getElementById("score-section").classList.add("visible");
  document.getElementById("score-text").textContent = score + " / 10";
  setTimeout(() => {
    document.getElementById("score-fill").style.width = (score * 10) + "%";
  }, 100);

  // Fixed code tab
  document.getElementById("placeholder-fixed").style.display = "none";
  const metaRow = document.getElementById("meta-row");
  metaRow.style.display = "flex";
  metaRow.innerHTML = `
    <div class="meta-chip">Bug type: <span>${r.bug_type || "?"}</span></div>
    <div class="meta-chip">Location: <span>${r.bug_location || "?"}</span></div>
    <div class="meta-chip">Iterations: <span>${r.iterations || 1}</span></div>
    <div class="meta-chip">Status: <span style="color:${r.approved ? 'var(--green)' : 'var(--red)'}">${r.approved ? "APPROVED" : "REJECTED"}</span></div>
  `;
  const fixedEl = document.getElementById("out-fixed");
  fixedEl.style.display = "block";
  fixedEl.textContent = r.fixed_code || "(no fix generated)";

  // Diff tab
  document.getElementById("out-diff").textContent = r.diff_summary || "(no diff)";

  // Tests tab
  document.getElementById("out-tests").textContent = r.test_results || "(no test results)";

  // Log tab
  const logEl = document.getElementById("out-log");
  logEl.innerHTML = "";
  (r.messages || []).forEach((msg, i) => {
    const parts = msg.match(/^\[(\w+)[^\]]*\]\s+(.*)$/) || [null, "agent", msg];
    const elapsed = ((Date.now() - startTime.global) / 1000).toFixed(1);
    logEl.innerHTML += `
      <div class="log-entry">
        <span class="log-time">${elapsed}s</span>
        <span class="log-agent">${parts[1] || "info"}</span>
        <span class="log-msg">${parts[2] || msg}</span>
      </div>`;
  });
}

// keyboard shortcut
document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") runPipeline();
});
</script>
</body>
</html>"""


# ── Routes ────────────────────────────────────────────────────────────────────

_jobs: dict = {}


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/run", methods=["POST"])
def start_run():
    data  = request.json
    code  = data.get("code", "")
    error = data.get("error", "No error description provided.")

    import uuid
    job_id = str(uuid.uuid4())[:8]
    _jobs[job_id] = queue.Queue()

    def target():
        q = _jobs[job_id]
        agents = ["planner", "coder", "tester", "reviewer"]

        def local_emit(agent, status, detail=""):
            q.put({"agent": agent, "status": status, "detail": detail})

        # Temporarily replace the module-level emit
        import eval  # noqa — just to get the module path right
        # Run directly
        local_emit("planner",  "running", "Analyzing bug...")
        local_emit("coder",    "waiting", "")
        local_emit("tester",   "waiting", "")
        local_emit("reviewer", "waiting", "")

        try:
            from graph import run as graph_run
            state = graph_run(code, error, "demo_input.py")

            local_emit("planner",  "done", f"{state.get('bug_type','?')} at {state.get('bug_location','?')}")
            local_emit("coder",    "done", (state.get("diff_summary", "") or "")[:100])
            local_emit("tester",   "done", "PASS" if state.get("tests_passed") else "FAIL")
            local_emit("reviewer", "done", f"Score {state.get('review_score',0)}/10")
            local_emit("__done__", "done", json.dumps({
                "fixed_code":      state.get("fixed_code", ""),
                "diff_summary":    state.get("diff_summary", ""),
                "test_results":    state.get("test_results", ""),
                "review_score":    state.get("review_score", 0),
                "review_feedback": state.get("review_feedback", ""),
                "bug_type":        state.get("bug_type", ""),
                "bug_location":    state.get("bug_location", ""),
                "iterations":      state.get("iteration", 1),
                "approved":        state.get("approved", False),
                "messages":        state.get("messages", []),
            }))
        except Exception as e:
            local_emit("__error__", "error", str(e))

    t = threading.Thread(target=target, daemon=True)
    t.start()

    return jsonify({"job_id": job_id})


@app.route("/stream/<job_id>")
def stream(job_id):
    q = _jobs.get(job_id)
    if not q:
        return Response("data: {}\n\n", mimetype="text/event-stream")

    def generate():
        while True:
            try:
                msg = q.get(timeout=60)
                yield f"data: {json.dumps(msg)}\n\n"
                if msg["agent"] in ("__done__", "__error__"):
                    break
            except queue.Empty:
                yield "data: {\"agent\":\"__error__\",\"status\":\"error\",\"detail\":\"timeout\"}\n\n"
                break

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


if __name__ == "__main__":
    print("\n  MultiMind Demo  →  http://localhost:5000")
    print("  Press Ctrl+C to stop\n")
    app.run(debug=False, host="0.0.0.0", port=5000, threaded=True)