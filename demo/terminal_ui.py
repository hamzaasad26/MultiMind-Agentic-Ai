"""
demo/terminal_ui.py — MultiMind Terminal Demo (Rich TUI)
Beautiful live terminal display for poster presentations.

Install:  pip install rich
Run:      python demo/terminal_ui.py
          python demo/terminal_ui.py --preset 1
          python demo/terminal_ui.py --file my_bug.py --error "TypeError..."
"""

import sys
import os
import time
import argparse
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.columns import Columns
from rich.syntax import Syntax
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.live import Live
from rich.layout import Layout
from rich.text import Text
from rich import box

console = Console()

# ── Presets ───────────────────────────────────────────────────────────────────

PRESETS = {
    1: {
        "label": "Off-by-one IndexError",
        "code": """def find_max(numbers):
    max_val = numbers[0]
    for i in range(1, len(numbers) + 1):  # BUG: +1
        if numbers[i] > max_val:
            max_val = numbers[i]
    return max_val

print(find_max([3, 1, 4, 1, 5, 9, 2, 6]))""",
        "error": "IndexError: list index out of range"
    },
    2: {
        "label": "Shallow Copy Mutation",
        "code": """def make_grid(rows, cols):
    row = [0] * cols
    grid = [row] * rows   # BUG: all rows same object
    return grid

grid = make_grid(3, 3)
grid[0][0] = 9
print(grid)   # Expected [[9,0,0],[0,0,0],[0,0,0]]""",
        "error": "Shallow copy bug: mutating one row mutates all rows"
    },
    3: {
        "label": "Late Binding Closure",
        "code": """def make_multipliers():
    multipliers = []
    for i in range(5):
        multipliers.append(lambda x: x * i)  # BUG: i by reference
    return multipliers

fns = make_multipliers()
print([f(2) for f in fns])   # Expected [0,2,4,6,8]""",
        "error": "Late binding: all lambdas see i=4 (final value)"
    },
}

# ── Agent state tracking ──────────────────────────────────────────────────────

class AgentState:
    def __init__(self):
        self.agents = {
            "planner":  {"status": "idle",    "detail": ""},
            "coder":    {"status": "idle",    "detail": ""},
            "tester":   {"status": "idle",    "detail": ""},
            "reviewer": {"status": "idle",    "detail": ""},
        }
        self.result = None
        self.done   = False
        self.error  = None
        self.start  = time.time()

    def update(self, agent, status, detail=""):
        if agent in self.agents:
            self.agents[agent] = {"status": status, "detail": detail}

    def elapsed(self):
        return time.time() - self.start


STATUS_STYLE = {
    "idle":    ("dim", "○"),
    "running": ("bold yellow", "◉"),
    "done":    ("bold green", "●"),
    "waiting": ("dim", "○"),
    "error":   ("bold red", "✗"),
}

AGENT_ROLES = {
    "planner":  "Reads code · Diagnoses bug · Writes plan",
    "coder":    "Applies fix · Validates syntax",
    "tester":   "Executes code · Checks output",
    "reviewer": "Scores fix · Approve or retry",
}


def build_pipeline_table(state: AgentState) -> Table:
    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 1))
    table.add_column("Ind", width=3)
    table.add_column("Agent", width=12, style="bold")
    table.add_column("Role", width=38, style="dim")
    table.add_column("Status", width=10)
    table.add_column("Detail", style="dim")

    for name, info in state.agents.items():
        s = info["status"]
        style, icon = STATUS_STYLE.get(s, ("dim", "○"))
        detail = info["detail"][:55] + "…" if len(info["detail"]) > 55 else info["detail"]
        table.add_row(
            Text(icon, style=style),
            Text(name.upper(), style=style),
            AGENT_ROLES[name],
            Text(s, style=style),
            detail,
        )
    return table


def build_result_panel(state: AgentState) -> Panel:
    if not state.result:
        return Panel("[dim]Waiting for results...[/dim]", title="Output", border_style="dim")

    r = state.result
    score = r.get("review_score", 0)
    approved = r.get("approved", False)
    bar = "█" * score + "░" * (10 - score)

    lines = [
        f"[bold]Bug type:[/bold]   {r.get('bug_type','?')}",
        f"[bold]Location:[/bold]   {r.get('bug_location','?')}",
        f"[bold]Iterations:[/bold] {r.get('iterations', 1)}",
        f"[bold]Score:[/bold]      [{'green' if score >= 7 else 'yellow'}]{bar}[/] {score}/10",
        f"[bold]Status:[/bold]     [{'green' if approved else 'red'}]{'✓ APPROVED' if approved else '✗ REJECTED'}[/]",
        "",
        "[bold dim]Diff Summary:[/bold dim]",
    ]
    diff = r.get("diff_summary", "")
    for line in diff.splitlines()[:8]:
        if line.startswith("+"):
            lines.append(f"[green]{line}[/green]")
        elif line.startswith("-"):
            lines.append(f"[red]{line}[/red]")
        else:
            lines.append(f"[dim]{line}[/dim]")

    return Panel(
        "\n".join(lines),
        title="[bold green]Repair Report[/bold green]" if approved else "[bold red]Repair Report[/bold red]",
        border_style="green" if approved else "red",
    )


def run_pipeline_bg(code: str, error: str, state: AgentState):
    """Run the pipeline in a background thread, updating state as it goes."""
    state.update("planner",  "running", "Analyzing...")
    state.update("coder",    "waiting", "")
    state.update("tester",   "waiting", "")
    state.update("reviewer", "waiting", "")

    try:
        from graph import run as graph_run
        result_state = graph_run(code, error, "demo_input.py")

        state.update("planner",  "done",
            f"{result_state.get('bug_type','?')} @ {result_state.get('bug_location','?')}")
        state.update("coder",    "done",
            "Syntax OK — fix applied")
        state.update("tester",   "done",
            "PASS" if result_state.get("tests_passed") else "FAIL")
        state.update("reviewer", "done",
            f"Score {result_state.get('review_score',0)}/10 — "
            f"{'APPROVED' if result_state.get('approved') else 'RETRY'}")

        state.result = result_state
    except Exception as e:
        state.error = str(e)
        state.update("planner", "error", str(e)[:80])

    state.done = True


def run_interactive(code: str, error: str, label: str = "custom"):
    state = AgentState()

    console.print()
    console.rule("[bold cyan]MultiMind — Multi-Agent Bug Repair[/bold cyan]")
    console.print()

    # Show input
    console.print(Panel(
        Syntax(code, "python", theme="monokai", line_numbers=True),
        title=f"[bold yellow]Buggy Code — {label}[/bold yellow]",
        border_style="yellow",
    ))
    console.print(f"[dim]Error:[/dim] [bold red]{error}[/bold red]\n")

    # Launch background run
    t = threading.Thread(target=run_pipeline_bg, args=(code, error, state), daemon=True)
    t.start()

    # Live display
    with Live(refresh_per_second=4, console=console) as live:
        while not state.done:
            elapsed = f"{state.elapsed():.1f}s"
            content = "\n".join([
                f"[dim]Elapsed: {elapsed}[/dim]\n",
                str(build_pipeline_table(state)),
            ])
            live.update(Panel(content, title="[bold cyan]Agent Pipeline[/bold cyan]", border_style="cyan"))
            time.sleep(0.25)

        # Final pipeline state
        live.update(Panel(
            str(build_pipeline_table(state)),
            title=f"[bold cyan]Agent Pipeline — {state.elapsed():.1f}s[/bold cyan]",
            border_style="cyan",
        ))

    console.print()

    if state.error:
        console.print(Panel(f"[red]{state.error}[/red]", title="Error", border_style="red"))
        return

    r = state.result
    if not r:
        return

    # Show fixed code
    fixed = r.get("fixed_code", "")
    if fixed:
        console.print(Panel(
            Syntax(fixed, "python", theme="monokai", line_numbers=True),
            title="[bold green]Fixed Code[/bold green]",
            border_style="green",
        ))

    # Show report
    console.print(build_result_panel(state))

    # Show agent message log
    messages = r.get("messages", [])
    if messages:
        log_table = Table(box=box.SIMPLE, show_header=True, header_style="dim")
        log_table.add_column("#",      width=3,  style="dim")
        log_table.add_column("Agent",  width=10, style="cyan")
        log_table.add_column("Message")
        for i, msg in enumerate(messages):
            parts = msg.split("]", 1)
            agent = parts[0].lstrip("[").split("|")[0].strip() if parts else "?"
            body  = parts[1].strip() if len(parts) > 1 else msg
            log_table.add_row(str(i+1), agent, body)
        console.print(Panel(log_table, title="[dim]Agent Message Log[/dim]", border_style="dim"))

    console.rule("[bold green]Done[/bold green]")
    console.print()


# ── CLI ───────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="MultiMind Terminal Demo")
    parser.add_argument("--preset", type=int, choices=[1, 2, 3],
                        help="Use a preset case (1=IndexError, 2=ShallowCopy, 3=Closure)")
    parser.add_argument("--file",   help="Path to a buggy Python file")
    parser.add_argument("--error",  help="Error description", default="See code comments for bug")
    parser.add_argument("--list",   action="store_true", help="List presets")
    args = parser.parse_args()

    if args.list:
        console.print("\n[bold]Available presets:[/bold]")
        for k, v in PRESETS.items():
            console.print(f"  [cyan]--preset {k}[/cyan]  {v['label']}")
        console.print()
        return

    if args.file:
        with open(args.file) as f:
            code = f.read()
        run_interactive(code, args.error, label=args.file)
        return

    if args.preset:
        p = PRESETS[args.preset]
        run_interactive(p["code"], p["error"], label=p["label"])
        return

    # Interactive mode: prompt for code
    console.print("\n[bold cyan]MultiMind Interactive Mode[/bold cyan]")
    console.print("[dim]Paste your buggy Python code. Type END on a blank line when done.[/dim]\n")
    lines = []
    while True:
        try:
            line = input()
            if line.strip() == "END":
                break
            lines.append(line)
        except EOFError:
            break
    code  = "\n".join(lines)
    error = input("\nError description: ")
    run_interactive(code, error)


if __name__ == "__main__":
    main()