"""Colored terminal summary and markdown report generation."""

from __future__ import annotations

from datetime import datetime

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from .models import ScanReport
from .pricing import price_for


def _cost_avoided(report: ScanReport, reviewer_model: str) -> float | None:
    price = price_for(reviewer_model)
    if price is None:
        return None
    return report.tokens_saved * price[0]


def _reviewer_cost(report: ScanReport, reviewer_model: str) -> float | None:
    if report.reviewer_cost_known:
        return report.reviewer_cost
    price = price_for(reviewer_model)
    if price is None:
        return None
    return report.reviewer_input_tokens * price[0] + report.reviewer_output_tokens * price[1]


def _names(report: ScanReport) -> tuple[str, str]:
    """How to call the filter pass: by Jev's name, or as a local filter."""
    return ("the local filter", "Filter") if report.local_filter else ("Jev", "Jev")


def render(
    report: ScanReport, console: Console | None = None, reviewer_model: str = ""
) -> None:
    console = console or Console()
    flagged_by, name = _names(report)

    summary = Table(title="jev-review summary", show_header=False, box=None)
    summary.add_column(style="bold cyan")
    summary.add_column()
    summary.add_row("Files scanned", str(report.files_scanned))
    summary.add_row("Chunks scanned", str(report.chunks_scanned))
    summary.add_row(f"Files flagged by {flagged_by}", f"[yellow]{report.files_flagged}[/yellow]")
    flagged_for_label = any(v.needs_review for v in report.verdicts)
    chunks_label = (
        "Chunks flagged (would review)"
        if not report.reviews and flagged_for_label
        else "Chunks sent to reviewer"
    )
    summary.add_row(chunks_label, str(report.chunks_flagged))
    summary.add_row("Estimated tokens saved", f"[green]{report.tokens_saved:,}[/green]")
    summary.add_row(f"{name} input tokens", f"{report.jev_input_tokens:,}")
    summary.add_row(f"{name} cost", f"${report.jev_cost:.6f}")

    avoided = _cost_avoided(report, reviewer_model)
    if avoided is not None:
        summary.add_row("Estimated cost avoided", f"[green]${avoided:.6f}[/green]")

    reviewer_cost = _reviewer_cost(report, reviewer_model)
    if reviewer_cost is not None:
        summary.add_row("Reviewer cost", f"${reviewer_cost:.6f}")

    summary.add_row(
        "Reviewer tokens (in/out)",
        f"{report.reviewer_input_tokens:,} / {report.reviewer_output_tokens:,}",
    )
    summary.add_row(f"{name} time", f"{report.jev_seconds:.1f}s")
    if report.review_seconds:
        summary.add_row("Review time", f"{report.review_seconds:.1f}s")
    summary.add_row("Total time", f"{report.total_seconds:.1f}s")
    if report.skipped:
        summary.add_row("Skipped", str(len(report.skipped)))
    console.print(summary)

    shown = [r for r in report.reviews if r.reportable]
    if shown:
        for result in shown:
            title = f"{result.rel_path} (part {result.chunk.part})"
            console.print(Panel(Markdown(result.markdown or "_(empty review)_"), title=title))
        return
    if report.reviews:
        console.print("\n[green]Reviewer found nothing to add for the flagged chunks.[/green]")
        return

    flagged = [v for v in report.verdicts if v.needs_review]
    if not flagged:
        console.print("\n[green]No files flagged. Nothing to review.[/green]")
        return

    table = Table(title="Flagged files (filter-only)", show_lines=False)
    table.add_column("File", style="yellow")
    table.add_column("Part")
    table.add_column("needs_review", justify="right")
    table.add_column("security")
    table.add_column("performance")
    table.add_column("robustness")
    table.add_column("architecture")
    for verdict in sorted(flagged, key=lambda v: (-v.probability, v.rel_path)):
        table.add_row(
            verdict.rel_path,
            verdict.chunk.part,
            f"{verdict.probability:.2f}",
            f"{verdict.categories.get('security', 0.0):.2f}",
            f"{verdict.categories.get('performance', 0.0):.2f}",
            f"{verdict.categories.get('robustness', 0.0):.2f}",
            f"{verdict.categories.get('architecture', 0.0):.2f}",
        )
    console.print(table)


def write_markdown(report: ScanReport, path: str, reviewer_model: str = "") -> None:
    flagged_by, name = _names(report)
    lines: list[str] = [
        "# Code Review Report",
        "",
        f"Root: `{report.root}`",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    lines += [
        "## Summary",
        "",
        f"- Files scanned: {report.files_scanned}",
        f"- Chunks scanned: {report.chunks_scanned}",
        f"- Files flagged by {flagged_by}: {report.files_flagged}",
        f"- Chunks sent to reviewer: {report.chunks_flagged}",
        f"- Estimated tokens saved: {report.tokens_saved:,}",
        f"- {name} input tokens: {report.jev_input_tokens:,}",
        f"- {name} cost: ${report.jev_cost:.6f}",
    ]

    avoided = _cost_avoided(report, reviewer_model)
    if avoided is not None:
        lines.append(
            f"- Estimated cost avoided (input tokens at `{reviewer_model}` price): ${avoided:.6f}"
        )

    reviewer_cost = _reviewer_cost(report, reviewer_model)
    if reviewer_cost is not None:
        lines.append(f"- Reviewer cost: ${reviewer_cost:.6f}")

    lines += [
        f"- Reviewer tokens (in/out): {report.reviewer_input_tokens:,} / "
        f"{report.reviewer_output_tokens:,}",
        f"- {name} time: {report.jev_seconds:.1f}s",
        f"- Review time: {report.review_seconds:.1f}s",
        f"- Total time: {report.total_seconds:.1f}s",
        "",
    ]

    if report.skipped:
        lines += ["## Skipped", ""]
        lines += [f"- {item}" for item in report.skipped]
        lines += [""]

    lines += ["## Flagged files", ""]
    flagged = sorted({v.rel_path for v in report.verdicts if v.needs_review})
    if flagged:
        lines += [f"- {name}" for name in flagged]
    else:
        lines.append("_None._")
    lines += ["", "## Reviews", ""]

    shown = [r for r in report.reviews if r.reportable]
    if shown:
        for result in shown:
            lines += [f"### {result.rel_path} (part {result.chunk.part})", ""]
            probs = ", ".join(f"{k}={v:.2f}" for k, v in result.categories.items())
            lines += [f"_Category probabilities: {probs}_", "", result.markdown, ""]
    elif report.reviews:
        lines.append("_Reviewer found nothing to add for the flagged chunks._")
    elif flagged:
        lines.append(
            "_Filter-only run: no deep review was generated. See the flagged files above._"
        )
    else:
        lines.append("_No files were flagged._")

    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines).rstrip() + "\n")
