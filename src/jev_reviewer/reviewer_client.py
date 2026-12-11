"""Deep-review client: a cheap coder model over any OpenAI-compatible chat API."""

from __future__ import annotations

from typing import Any

from openai import AsyncOpenAI

from .config import Settings
from .models import JevVerdict, ReviewResult
from .prompts import CATEGORY_DEFINITIONS, QWEN_SYSTEM_PROMPT


def build_client(settings: Settings) -> AsyncOpenAI:
    # Local servers ignore the key, but the client refuses an empty one
    key = "local" if settings.local_reviewer else settings.api_key
    return AsyncOpenAI(api_key=key, base_url=settings.reviewer_url)


def _user_message(verdict: JevVerdict) -> str:
    lines = [
        f"File: {verdict.rel_path} (part {verdict.chunk.part})",
        "",
        "A cheap classifier flagged this chunk for review. The scores below are weak "
        "hints, not findings - treat them as candidates to confirm or dismiss, and "
        "concluding that nothing is wrong is a valid result.",
        f"- needs_review: {verdict.probability:.2f}",
    ]
    for name, value in verdict.categories.items():
        definition = CATEGORY_DEFINITIONS.get(name, "")
        lines.append(f"- {name}: {value:.2f} - {definition}")
    lines += [
        "",
        "Review this chunk independently:",
        "",
        f"```{verdict.chunk.file.language}",
        verdict.chunk.text,
        "```",
    ]
    return "\n".join(lines)


STATUS_TOKENS = {"NOTHING_TO_REPORT", "FINDINGS", "CONSIDERATIONS"}


def parse_review(text: str) -> tuple[bool, str]:
    """Split the model reply into (reportable, body) from its status line."""
    lines = text.splitlines()
    first = next((i for i, line in enumerate(lines) if line.strip()), None)
    if first is None:
        return True, text
    token = lines[first].strip().strip("`*# ").upper()
    if token not in STATUS_TOKENS:
        return True, text
    if token == "NOTHING_TO_REPORT":
        return False, ""
    body = "\n".join(lines[first + 1 :]).strip()
    return True, body or text


async def review(
    client: AsyncOpenAI, verdict: JevVerdict, settings: Settings
) -> tuple[ReviewResult, tuple[int, int, float | None]]:
    completion = await client.chat.completions.create(
        model=settings.reviewer_model,
        messages=[
            {"role": "system", "content": QWEN_SYSTEM_PROMPT},
            {"role": "user", "content": _user_message(verdict)},
        ],
    )
    raw = (completion.choices[0].message.content or "").strip()
    reportable, markdown = parse_review(raw)
    usage = getattr(completion, "usage", None)
    return ReviewResult(
        rel_path=verdict.rel_path,
        chunk=verdict.chunk,
        categories=verdict.categories,
        markdown=markdown,
        reportable=reportable,
    ), _usage_counts(usage)


def _usage_counts(usage: Any) -> tuple[int, int, float | None]:
    if usage is None:
        return 0, 0, None
    prompt = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion = int(getattr(usage, "completion_tokens", 0) or 0)
    extra = getattr(usage, "model_extra", None) or {}
    raw_cost = extra.get("cost") if isinstance(extra, dict) else None
    cost = float(raw_cost) if isinstance(raw_cost, (int, float)) else None
    return prompt, completion, cost
