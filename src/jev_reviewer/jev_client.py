"""Jev (TypeSafe System One) classifier client via the OpenRouter Decisions API.

Jev does not return prose. Each answer is a typed object; for a `noul` question
the yes-probability lives under the `"noul"` key (float 0..1). There is no
`confidence` field and no text content to read.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from .config import Settings
from .models import Chunk, JevVerdict
from .prompts import CATEGORY_KEYS, compile_jev_questions

logger = logging.getLogger("jev_reviewer.jev")


class JevError(RuntimeError):
    """Transient failure while calling the Jev Decisions API."""


@retry(
    retry=retry_if_exception_type(JevError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    reraise=True,
)
async def _post(
    client: httpx.AsyncClient, settings: Settings, body: dict[str, Any]
) -> dict[str, Any]:
    response = await client.post(
        settings.decisions_url,
        headers={
            "Authorization": f"Bearer {settings.api_key}",
            "Content-Type": "application/json",
        },
        json=body,
    )
    if response.status_code >= 500 or response.status_code == 429:
        raise JevError(f"Jev transient error {response.status_code}: {response.text[:200]}")
    response.raise_for_status()
    return response.json()


def _noul(answer: Any) -> float:
    """Read the yes-probability from a typed noul answer.

    Raises ``JevError`` on malformed data so callers can fail open in one place
    instead of letting a ``TypeError``/``ValueError`` abort the whole run.
    """
    if not isinstance(answer, dict):
        raise JevError(f"malformed noul answer: {answer!r}")
    value = answer.get("noul", 0.0)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise JevError(f"noul value is not a number: {value!r}")
    return float(value)


async def classify(
    client: httpx.AsyncClient, chunk: Chunk, settings: Settings
) -> JevVerdict:
    body = {
        "model": settings.jev_model,
        "state": {
            "path": chunk.file.rel_path,
            "language": chunk.file.language,
            "part": chunk.part,
            "content": chunk.text,
        },
        "questions": compile_jev_questions(),
    }
    try:
        data = await _post(client, settings, body)
        answers = data.get("answers", {}) or {}
        probability = _noul(answers.get("needs_review", {}))
        categories = {key: _noul(answers.get(key, {})) for key in CATEGORY_KEYS}
        usage = data.get("usage", {}) or {}
        cost = float(usage.get("cost", 0.0) or 0.0)
        input_tokens = int(usage.get("input_tokens", 0) or 0)
    except Exception as exc:  # noqa: BLE001 - fail open; a bad response must not abort the run
        logger.debug("Jev failed for %s (%s): %s", chunk.file.rel_path, chunk.part, exc)
        return JevVerdict(
            rel_path=chunk.file.rel_path,
            chunk=chunk,
            needs_review=False,
            probability=0.0,
            categories={key: 0.0 for key in CATEGORY_KEYS},
            failed=True,
        )

    return JevVerdict(
        rel_path=chunk.file.rel_path,
        chunk=chunk,
        needs_review=probability >= settings.jev_threshold,
        probability=probability,
        categories=categories,
        cost=cost,
        input_tokens=input_tokens,
    )
