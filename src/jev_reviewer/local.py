"""Prepare Ollama so `--local` works out of the box."""

from __future__ import annotations

from urllib.parse import urlsplit

import httpx

# Pulling a model can take a while on a slow connection
PULL_TIMEOUT = 1800.0


class LocalSetupError(RuntimeError):
    pass


def pull_model(url: str, model: str) -> None:
    """Make sure Ollama has the model, pulling it on first use."""
    parts = urlsplit(url)
    root = f"{parts.scheme}://{parts.netloc}"
    try:
        tags = httpx.get(f"{root}/api/tags", timeout=5.0)
    except httpx.HTTPError as exc:
        raise LocalSetupError(
            f"Ollama is not running at {root}. Install it from https://ollama.com and start it."
        ) from exc
    if tags.status_code != 200:
        # Not Ollama (LM Studio, llama.cpp...), so the model is managed there
        return

    names = {entry.get("name") for entry in tags.json().get("models", [])}
    if model in names or f"{model}:latest" in names:
        return
    response = httpx.post(
        f"{root}/api/pull", json={"model": model, "stream": False}, timeout=PULL_TIMEOUT
    )
    if response.status_code != 200:
        raise LocalSetupError(f"Ollama could not pull {model}: {response.text[:200]}")
