"""
main.py — Entry point for the SWE-bench baseline pipeline.

Usage:
    python main.py --issue django__django-11001
    python main.py --all
    python main.py --all --dry-run
    python main.py --all --verbose --report
"""

from __future__ import annotations
import json
import os
import sys
import time
from datetime import datetime

import click
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich.text import Text
from rich import box

from config import config
from data.issues import SAMPLE_ISSUES, get_issue, list_issue_ids
from pipeline import BaselinePipeline, PipelineResult, save_result, save_summary

console = Console()


def print_banner():
    console.print()
    console.print(Panel.fit(
        "[bold]SWE-bench Baseline[/bold]\n"
        "[dim]MetaGPT-style Multi-Agent Pipeline · Zhang et al., 2023[/dim]",
        border_style="dim",
    ))
    console.print()


def print_limitations_table():
    """Print the known baseline limitations as a table."""
    table = Table(title="Known Baseline Limitations", box=box.SIMPLE, show_header=True)
    table.add_column("Limitation", style="yellow")
    table.add_column("Why It Happens", style="dim")

    limitations = [
        ("Inconsistent context", "Agents exchange plain text, not structured state"),
        ("Redundancy", "Multiple agents re-analyse the same code independently"),
        ("Cascading errors", "Mistakes early go undetected until Tester stage"),
        ("No dynamic replanning", "Fixed 4-stage pipeline, retry loop only"),
        ("No coordination metrics", "Only pass/fail rate is measured"),
    ]
    for name, why in limitations:
        table.add_row(name, why)

    console.print(table)
    console.print()


def print_result(result: PipelineResult):
    """Pretty-print a single pipeline result."""
    status_color = "green" if result.passed else "red"
    status_text = "PASS" if result.passed else "FAIL"

    console.print()
    console.print(Panel(
        f"[bold {status_color}]{status_text}[/bold {status_color}]  "
        f"[dim]confidence: {result.confidence}[/dim]\n\n"
        f"{result.summary}\n\n"
        f"[dim]Iterations: {result.iterations} · "
        f"Duration: {result.duration}s[/dim]",
        title=f"[bold]{result.issue_id}[/bold]",
        border_style=status_color,
    ))

    if result.limitations_observed:
        console.print("[yellow]  Limitations observed in this run:[/yellow]")
        for lim in result.limitations_observed:
            console.print(f"    [dim]→[/dim] {lim}")
        console.print()

    if result.error:
        console.print(f"[red]  Error: {result.error}[/red]")


def print_summary_table(results: list[PipelineResult]):
    """Print a summary table of all results."""
    console.print()
    table = Table(title="Pipeline Summary", box=box.SIMPLE_HEAD, show_header=True)
    table.add_column("Issue ID", style="cyan", no_wrap=True)
    table.add_column("Result", justify="center")
    table.add_column("Confidence", justify="center")
    table.add_column("Iterations", justify="right")
    table.add_column("Duration", justify="right")
    table.add_column("Summary")

    for r in results:
        status = "[green]PASS[/green]" if r.passed else "[red]FAIL[/red]"
        table.add_row(
            r.issue_id,
            status,
            r.confidence,
            str(r.iterations),
            f"{r.duration}s",
            r.summary[:60] + ("..." if len(r.summary) > 60 else ""),
        )

    console.print(table)

    passed = sum(1 for r in results if r.passed)
    total = len(results)
    resolve_rate = passed / total if total > 0 else 0

    console.print()
    console.print(f"  Resolve rate: [bold]{passed}/{total}[/bold] "
                  f"([{'green' if resolve_rate >= 0.5 else 'red'}]{resolve_rate:.0%}[/])")
    console.print(f"  Avg iterations: {sum(r.iterations for r in results)/total:.1f}")
    console.print(f"  Avg duration:   {sum(r.duration for r in results)/total:.1f}s")
    console.print()
    console.print(
        "[dim]Note: ~40% resolve rate is expected for this baseline. "
        "Baseline limitations (see table above) explain the failures.[/dim]"
    )
    console.print()


@click.command()
@click.option("--issue", "-i", default=None,
              help="Single issue ID to run. e.g. django__django-11001")
@click.option("--all", "run_all", is_flag=True,
              help="Run all 5 sample SWE-bench Lite issues.")
@click.option("--verbose", "-v", is_flag=True,
              help="Print full agent outputs.")
@click.option("--dry-run", "-d", is_flag=True,
              help="Use mock LLM responses (no API calls).")
@click.option("--report", "-r", is_flag=True,
              help="Save results to results/ directory.")
@click.option("--list", "list_issues", is_flag=True,
              help="List available issue IDs and exit.")
def main(issue, run_all, verbose, dry_run, report, list_issues):
    """MetaGPT-style SWE-bench baseline pipeline."""
    print_banner()

    if list_issues:
        console.print("[bold]Available issues:[/bold]")
        for iss in SAMPLE_ISSUES:
            console.print(f"  [cyan]{iss['id']}[/cyan]  [{iss['difficulty']}]  {iss['title']}")
        return

    # Validate config (skip for dry-run)
    if not dry_run:
        try:
            config.validate()
        except EnvironmentError as e:
            console.print(f"[red]Configuration error:[/red] {e}")
            sys.exit(1)

    print_limitations_table()

    # Determine which issues to run
    if run_all:
        issues_to_run = SAMPLE_ISSUES
    elif issue:
        try:
            issues_to_run = [get_issue(issue)]
        except KeyError:
            console.print(f"[red]Issue not found:[/red] {issue}")
            console.print(f"Available: {', '.join(list_issue_ids())}")
            sys.exit(1)
    else:
        console.print("[yellow]No issue specified. Use --issue ID or --all.[/yellow]")
        console.print("  Available issues:")
        for iss in SAMPLE_ISSUES:
            console.print(f"    [cyan]{iss['id']}[/cyan]  {iss['title']}")
        console.print("\nRun with [bold]--dry-run[/bold] to test without API calls.")
        return

    # Set up results directory
    run_dir = None
    if report:
        run_dir = os.path.join(
            config.RESULTS_DIR,
            f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
        )
        os.makedirs(run_dir, exist_ok=True)

    # Initialise pipeline
    pipeline = BaselinePipeline(verbose=verbose, dry_run=dry_run)
    results: list[PipelineResult] = []

    if dry_run:
        console.print("[yellow]DRY-RUN mode — using mock LLM responses[/yellow]\n")

    # Run pipeline for each issue
    for i, iss in enumerate(issues_to_run, 1):
        console.print(
            f"[bold]Running {i}/{len(issues_to_run)}:[/bold] "
            f"[cyan]{iss['id']}[/cyan]  [dim]{iss['title']}[/dim]"
        )

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            TimeElapsedColumn(),
            console=console,
            transient=True,
        ) as progress:
            stages = ["Planner", "Coder", "Executor", "Tester"]
            task = progress.add_task("Planner → analysing issue...", total=None)

            def on_stage(stage_name: str, msg: str):
                idx = stages.index(stage_name) if stage_name in stages else -1
                next_stage = stages[idx + 1] if idx < len(stages) - 1 else "done"
                if next_stage == "done":
                    progress.update(task, description="Tester → verifying...")
                else:
                    progress.update(task, description=f"{stage_name} → {next_stage}...")

            result = pipeline.run(iss, on_stage=on_stage)

        results.append(result)
        print_result(result)

        if report and run_dir:
            path = save_result(result, run_dir)
            console.print(f"  [dim]Saved: {path}[/dim]")

    # Print summary for multi-issue runs
    if len(results) > 1:
        print_summary_table(results)

    # Save summary
    if report and run_dir and results:
        summary_path = save_summary(results, run_dir)
        console.print(f"[dim]Summary saved: {summary_path}[/dim]\n")


if __name__ == "__main__":
    main()
