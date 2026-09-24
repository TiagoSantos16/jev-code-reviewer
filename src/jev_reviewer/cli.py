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
from .config import DEFAULT_OPENROUTER_BASE_URL, MISSING_KEY_MESSAGE, load_settings
from .pipeline import filter_pass, review_pass
from .report import render, write_markdown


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
    parser.add_argument("--jev-threshold", type=float, default=None, help="Flag threshold (0..1).")
    parser.add_argument(
        "--jev-model",
        default=None,
        help=(
            "Jev model slug (default: typesafe/jev-1.13; "
            "use typesafe/jev-latest to track the newest release)."
        ),
    )
    parser.add_argument(
        "--reviewer-model",
        default=None,
        help=(
            "Model for the deep review pass (default: qwen/qwen-2.5-coder-32b-instruct). "
            "Any OpenRouter chat model slug."
        ),
    )
    parser.add_argument(
        "--filter-only",
        action="store_true",
        help="Run only the Jev filter pass; list flagged files without a second LLM review.",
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
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging.")
    parser.add_argument(
        "--health",
        action="store_true",
        help="Check the API key and OpenRouter connectivity, then exit.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def default_report_path() -> str:
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    return os.path.join("jev-review", f"review_report_{stamp}.md")


def health_check(console: Console) -> int:
    console.print("[bold]jev-review health check[/bold]")
    settings = load_settings()
    if not settings.api_key:
        console.print(f"[red]{MISSING_KEY_MESSAGE}[/red]")
        return 2
    console.print("[green]OK: API key is present.[/green]")

    url = f"{settings.openrouter_base_url}/key"
    try:
        response = httpx.get(
            url,
            headers={"Authorization": f"Bearer {settings.api_key}"},
            timeout=15.0,
        )
    except httpx.HTTPError as exc:
        console.print(f"[red]FAIL: cannot reach OpenRouter: {exc}[/red]")
        return 2

    if response.status_code == 200:
        console.print("[green]OK: OpenRouter reachable and key accepted.[/green]")
        return 0
    if response.status_code == 401:
        console.print("[red]FAIL: OpenRouter rejected the key (401).[/red]")
        return 2
    console.print(f"[red]FAIL: OpenRouter returned HTTP {response.status_code}.[/red]")
    return 2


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

    if args.health:
        return health_check(console)

    if not os.path.isdir(args.path):
        console.print(f"[red]Not a directory: {args.path}[/red]")
        return 1

    extensions = None
    if args.ext:
        extensions = {
            (e if e.startswith(".") else f".{e}").lower() for e in args.ext.split(",") if e.strip()
        }

    settings = load_settings(
        jev_threshold=args.jev_threshold,
        jev_model=args.jev_model,
        reviewer_model=args.reviewer_model,
        max_concurrency=args.max_concurrency,
        chunk_chars=args.chunk_chars,
    )
    if not settings.api_key:
        console.print(f"[red]{MISSING_KEY_MESSAGE}[/red]")
        return 1

    with console.status("[bold]Scanning with Jev...[/bold]"):
        report = asyncio.run(
            filter_pass(settings, args.path, extensions, args.include, args.exclude)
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
