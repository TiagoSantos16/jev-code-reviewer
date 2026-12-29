"""Command-line entry point for jev-review."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from datetime import datetime

import httpx
from rich.console import Console

from . import __version__, credentials
from .config import DEFAULT_OPENROUTER_BASE_URL, MISSING_KEY_MESSAGE, Settings, load_settings
from .ingest import changed_files
from .local import LocalSetupError, pull_model
from .pipeline import filter_pass, review_pass
from .report import render, write_markdown
from .sarif import write_sarif


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jev-review",
        description="Ultra-low-cost model-routing code reviewer.",
        epilog="Set a key with: jev-review auth <your_openrouter_key>",
    )
    parser.add_argument("path", nargs="?", default=".", help="Directory to scan (default: .)")
    parser.add_argument(
        "--ext",
        help="Comma-separated extensions to scan (default: built-in allowlist).",
    )
    parser.add_argument(
        "--exclude", action="append", default=[], help="Glob to exclude (repeatable)."
    )
    parser.add_argument(
        "--include", action="append", default=[], help="Glob to include (repeatable)."
    )
    parser.add_argument(
        "--since",
        metavar="REF",
        help="Only scan files changed since a git ref (e.g. main or origin/main).",
    )
    parser.add_argument("--jev-threshold", type=float, default=None, help="Flag threshold (0..1).")
    parser.add_argument(
        "--jev-model",
        default=None,
        help=(
            "Jev model slug (default: typesafe/jev-1.13; "
            "use typesafe/jev-latest to track the newest release), or a local model with --local."
        ),
    )
    parser.add_argument(
        "--reviewer-model",
        default=None,
        help=(
            "Model for the deep review pass (default: qwen/qwen-2.5-coder-32b-instruct). "
            "Any OpenRouter slug, or a local model name with --local."
        ),
    )
    parser.add_argument(
        "--filter-only",
        action="store_true",
        help="Run only the Jev filter pass; list flagged files without a second LLM review.",
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help="Run both passes on this machine through Ollama. No key needed.",
    )
    parser.add_argument(
        "--local-jev",
        action="store_true",
        help="Run only the filter locally; flagged chunks still go to OpenRouter.",
    )
    parser.add_argument("--max-concurrency", type=int, default=None, help="Concurrent API calls.")
    parser.add_argument("--chunk-chars", type=int, default=None, help="Max characters per chunk.")
    parser.add_argument(
        "--output",
        default=None,
        help="Markdown report path (default: jev-review/review_report_<date>_<time>.md).",
    )
    parser.add_argument(
        "--no-report", action="store_true", help="Skip writing the markdown report."
    )
    parser.add_argument(
        "--sarif",
        metavar="PATH",
        help="Also write the findings as SARIF, for GitHub code scanning and editors.",
    )
    parser.add_argument(
        "--fail-on-findings",
        action="store_true",
        help="Exit with code 1 when the review reports anything (useful in CI).",
    )
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    parser.add_argument(
        "--health",
        action="store_true",
        help="Check the key and that both model servers are reachable, then exit.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def default_report_path() -> str:
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return os.path.join("jev-review", f"review_report_{stamp}.md")


def _check_local(console: Console, name: str, url: str) -> bool:
    try:
        response = httpx.get(url, timeout=5.0)
    except httpx.HTTPError as exc:
        console.print(f"[red]FAIL: cannot reach the local {name} server at {url}: {exc}[/red]")
        return False
    if response.status_code != 200:
        console.print(f"[red]FAIL: local {name} server returned HTTP {response.status_code}.[/red]")
        return False
    console.print(f"[green]OK: local {name} server is up.[/green]")
    return True


def _check_openrouter(console: Console, settings: Settings) -> bool:
    if not settings.api_key:
        console.print(f"[red]{MISSING_KEY_MESSAGE}[/red]")
        return False
    console.print("[green]OK: API key is present.[/green]")
    try:
        response = httpx.get(
            f"{os.getenv('OPENROUTER_BASE_URL', DEFAULT_OPENROUTER_BASE_URL)}/key",
            headers={"Authorization": f"Bearer {settings.api_key}"},
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        console.print(f"[red]FAIL: cannot reach OpenRouter: {exc}[/red]")
        return False
    if response.status_code == 200:
        console.print("[green]OK: OpenRouter reachable and key accepted.[/green]")
        return True
    if response.status_code == 401:
        console.print("[red]FAIL: OpenRouter rejected the key (401).[/red]")
    else:
        console.print(f"[red]FAIL: OpenRouter returned HTTP {response.status_code}.[/red]")
    return False


def health_check(console: Console, settings: Settings | None = None) -> int:
    console.print("[bold]jev-review health check[/bold]")
    settings = settings or load_settings()
    ok = True
    if settings.local_jev:
        ok &= _check_local(console, "filter", f"{settings.decisions_url.rstrip('/')}/models")
    if settings.local_reviewer:
        ok &= _check_local(console, "reviewer", f"{settings.reviewer_url.rstrip('/')}/models")
    if settings.needs_key:
        ok &= _check_openrouter(console, settings)
    return 0 if ok else 2


def auth_command(argv: list[str], console: Console) -> int:
    if not argv:
        console.print(
            "Usage: [bold]jev-review auth <your_openrouter_key>[/bold] "
            "or [bold]jev-review auth --clear[/bold]"
        )
        return 2

    if argv[0] in ("--clear", "-c"):
        if credentials.clear_api_key():
            console.print("Removed stored API key.")
        else:
            console.print("No stored API key to remove.")
        return 0

    key = argv[0].strip()
    if not key:
        console.print("[red]API key is empty. Nothing was saved.[/red]")
        return 2

    base = os.getenv("OPENROUTER_BASE_URL", DEFAULT_OPENROUTER_BASE_URL)
    try:
        response = httpx.get(
            f"{base}/key",
            headers={"Authorization": f"Bearer {key}"},
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        console.print(
            f"[red]Could not reach OpenRouter to validate the key: {exc}. "
            "Nothing was saved.[/red]"
        )
        return 2

    if response.status_code == 401:
        console.print("[red]OpenRouter rejected the key (401). Nothing was saved.[/red]")
        return 2
    if response.status_code != 200:
        console.print(
            f"[red]OpenRouter returned HTTP {response.status_code}. Nothing was saved.[/red]"
        )
        return 2

    path = credentials.save_api_key(key)
    console.print(f"Saved API key to [bold]{path}[/bold]")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    console = Console()

    if argv and argv[0] == "auth":
        return auth_command(argv[1:], console)

    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )

    local = {"local_jev": args.local or args.local_jev, "local_reviewer": args.local}
    if args.health:
        return health_check(console, load_settings(**local))

    if not os.path.isdir(args.path):
        console.print(f"[red]Not a directory: {args.path}[/red]")
        return 1

    extensions = None
    if args.ext:
        extensions = {
            (e if e.startswith(".") else f".{e}").lower() for e in args.ext.split(",") if e.strip()
        }

    only = None
    if args.since:
        try:
            only = changed_files(args.path, args.since)
        except (OSError, ValueError) as exc:
            console.print(f"[red]Could not list changes since {args.since}: {exc}[/red]")
            return 1
        if not only:
            console.print(f"No changes since {args.since}.")
            return 0

    settings = load_settings(
        **local,
        jev_threshold=args.jev_threshold,
        jev_model=args.jev_model,
        reviewer_model=args.reviewer_model,
        max_concurrency=args.max_concurrency,
        chunk_chars=args.chunk_chars,
    )
    if settings.needs_key and not settings.api_key:
        console.print(f"[red]{MISSING_KEY_MESSAGE}[/red]")
        return 1

    models = []
    if settings.local_jev:
        models.append((settings.decisions_url, settings.jev_model))
    if settings.local_reviewer and not args.filter_only:
        models.append((settings.reviewer_url, settings.reviewer_model))
    try:
        for url, model in models:
            with console.status(f"[bold]Preparing {model} (first run downloads it)...[/bold]"):
                pull_model(url, model)
    except LocalSetupError as exc:
        console.print(f"[red]{exc}[/red]")
        return 1

    filter_name = "the local filter" if settings.local_jev else "Jev"
    with console.status(f"[bold]Scanning with {filter_name}...[/bold]"):
        report = asyncio.run(
            filter_pass(settings, args.path, extensions, args.include, args.exclude, only)
        )
    console.print(
        f"Inspected [bold]{report.files_scanned}[/bold] files and flagged "
        f"[yellow]{report.files_flagged}[/yellow] in {report.jev_seconds:.1f}s."
    )

    if report.chunks_flagged and not args.filter_only:
        with console.status(
            f"[bold]Reviewing {report.chunks_flagged} flagged chunks with "
            f"{settings.reviewer_model}...[/bold]"
        ):
            asyncio.run(review_pass(report, settings))

    render(report, console, settings.reviewer_model)
    if not args.no_report:
        output = args.output or default_report_path()
        parent = os.path.dirname(output)
        if parent:
            os.makedirs(parent, exist_ok=True)
        write_markdown(report, output, settings.reviewer_model)
        console.print(f"\nReport written to [bold]{output}[/bold]")
    if args.sarif:
        count = write_sarif(report, args.sarif)
        console.print(f"SARIF with {count} findings written to [bold]{args.sarif}[/bold]")
    if args.fail_on_findings and any(r.reportable for r in report.reviews):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
