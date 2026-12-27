"""Orchestrates the two-pass pipeline: Jev filter, then Qwen deep review."""

from __future__ import annotations

import asyncio
import logging
import time

import httpx

from . import reviewer_client
from .chunker import chunk_file
from .config import Settings
from .ingest import discover
from .jev_client import classify
from .models import Chunk, JevVerdict, ScanReport

logger = logging.getLogger("jev_reviewer.pipeline")


async def _classify_all(chunks: list[Chunk], settings: Settings) -> list[JevVerdict]:
    semaphore = asyncio.Semaphore(settings.max_concurrency)
    # Local servers queue requests, so give them longer
    timeout = 600.0 if settings.local_jev else 120.0
    async with httpx.AsyncClient(timeout=timeout) as client:

        async def worker(chunk: Chunk) -> JevVerdict:
            async with semaphore:
                return await classify(client, chunk, settings)

        return list(await asyncio.gather(*(worker(chunk) for chunk in chunks)))


async def filter_pass(
    settings: Settings,
    root: str,
    extensions: set[str] | None = None,
    include: list[str] | None = None,
    exclude: list[str] | None = None,
    only: set[str] | None = None,
) -> ScanReport:
    started = time.perf_counter()
    files, skipped = discover(root, extensions, include, exclude, only)
    chunks: list[Chunk] = []
    for file in files:
        chunks.extend(chunk_file(file, settings.chunk_chars))

    report = ScanReport(
        root=root, files_scanned=len(files), skipped=skipped, local_filter=settings.local_jev
    )
    verdicts = await _classify_all(chunks, settings)

    for verdict in verdicts:
        if verdict.failed:
            verdict.needs_review = True

    report.verdicts = verdicts
    report.chunks_scanned = len(chunks)
    report.jev_cost = sum(v.cost for v in verdicts)
    report.jev_input_tokens = sum(v.input_tokens for v in verdicts)
    report.chunks_flagged = sum(1 for v in verdicts if v.needs_review)
    report.files_flagged = len({v.rel_path for v in verdicts if v.needs_review})
    report.jev_failures = sum(1 for v in verdicts if v.failed)
    report.failed_files = sorted({v.rel_path for v in verdicts if v.failed})
    if report.jev_failures:
        logger.debug(
            "Jev could not classify %d chunk(s) across %d file(s); escalating them to review.",
            report.jev_failures,
            len(report.failed_files),
        )
    report.jev_seconds = time.perf_counter() - started
    return report


async def review_pass(report: ScanReport, settings: Settings) -> None:
    flagged = [v for v in report.verdicts if v.needs_review]
    if not flagged:
        return

    started = time.perf_counter()
    reviewer = reviewer_client.build_client(settings)
    semaphore = asyncio.Semaphore(settings.max_concurrency)

    async def worker(verdict: JevVerdict):
        async with semaphore:
            return await reviewer_client.review(reviewer, verdict, settings)

    try:
        results = await asyncio.gather(*(worker(v) for v in flagged))
        for result, (prompt_tokens, completion_tokens, cost) in results:
            report.reviews.append(result)
            report.reviewer_input_tokens += prompt_tokens
            report.reviewer_output_tokens += completion_tokens
            if cost is not None:
                report.reviewer_cost += cost
                report.reviewer_cost_known = True
    finally:
        await reviewer.close()
    report.review_seconds = time.perf_counter() - started


async def run(
    settings: Settings,
    root: str,
    extensions: set[str] | None = None,
    include: list[str] | None = None,
    exclude: list[str] | None = None,
    review: bool = True,
    only: set[str] | None = None,
) -> ScanReport:
    report = await filter_pass(settings, root, extensions, include, exclude, only)
    if review:
        await review_pass(report, settings)
    return report
