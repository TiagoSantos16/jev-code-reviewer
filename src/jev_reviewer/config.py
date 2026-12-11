"""Runtime configuration loaded from environment, .env, and CLI overrides."""

from __future__ import annotations

import os
from dataclasses import dataclass, replace

from dotenv import find_dotenv, load_dotenv

from . import credentials

DEFAULT_JEV_MODEL = "typesafe/jev-1.13"
DEFAULT_REVIEWER_MODEL = "qwen/qwen-2.5-coder-32b-instruct"
DEFAULT_DECISIONS_URL = "https://openrouter.ai/api/alpha/decisions"
DEFAULT_OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Local mode: both passes on any OpenAI-compatible server (Ollama, llama.cpp, LM Studio)
LOCAL_URL = "http://127.0.0.1:11434/v1"
LOCAL_JEV_MODEL = "qwen2.5-coder:3b"
LOCAL_REVIEWER_MODEL = "qwen2.5-coder:7b"
# Ollama gives most machines a 4k token context, so local chunks stay small
LOCAL_CHUNK_CHARS = 8000

API_KEY_ENV_VAR = "JEV_REVIEWER_API_KEY"
MISSING_KEY_MESSAGE = (
    "API key not found. Please run `jev-review auth <your_openrouter_key>` to set it up."
)


@dataclass(frozen=True)
class Settings:
    api_key: str
    jev_model: str = DEFAULT_JEV_MODEL
    reviewer_model: str = DEFAULT_REVIEWER_MODEL
    decisions_url: str = DEFAULT_DECISIONS_URL
    reviewer_url: str = DEFAULT_OPENROUTER_BASE_URL
    local_jev: bool = False
    local_reviewer: bool = False
    jev_threshold: float = 0.5
    max_concurrency: int = 8
    chunk_chars: int = 32000

    @property
    def needs_key(self) -> bool:
        return not (self.local_jev and self.local_reviewer)


def _resolve_api_key() -> str:
    """Resolve the key in priority order: global config, env var, then .env.

    ``load_settings`` loads .env with ``override=False`` before this runs, so a
    .env value only fills the env var when it is not already set. The global
    config file always wins.
    """
    key = credentials.load_api_key()
    if key:
        return key
    return os.getenv(API_KEY_ENV_VAR, "")


def _flag(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes")


def load_settings(
    local_jev: bool = False, local_reviewer: bool = False, **overrides: object
) -> Settings:
    """Build settings from .env/environment, then apply non-None CLI overrides.

    Local flags only swap the defaults, so explicit URLs and models still win.
    """
    dotenv_path = find_dotenv(usecwd=True)
    if dotenv_path:
        load_dotenv(dotenv_path)

    local_jev = local_jev or _flag("JEV_LOCAL")
    local_reviewer = local_reviewer or _flag("REVIEWER_LOCAL")
    if local_jev:
        decisions_url, jev_model = LOCAL_URL, LOCAL_JEV_MODEL
    else:
        decisions_url, jev_model = DEFAULT_DECISIONS_URL, DEFAULT_JEV_MODEL
    if local_reviewer:
        reviewer_url, reviewer_model = LOCAL_URL, LOCAL_REVIEWER_MODEL
    else:
        reviewer_url = os.getenv("OPENROUTER_BASE_URL", DEFAULT_OPENROUTER_BASE_URL)
        reviewer_model = DEFAULT_REVIEWER_MODEL

    chunk_chars = LOCAL_CHUNK_CHARS if local_jev or local_reviewer else 32000
    values: dict[str, object] = {
        "api_key": _resolve_api_key(),
        "jev_model": os.getenv("JEV_MODEL", jev_model),
        "reviewer_model": os.getenv("REVIEWER_MODEL", reviewer_model),
        "decisions_url": os.getenv("JEV_DECISIONS_URL", decisions_url),
        "reviewer_url": os.getenv("REVIEWER_URL", reviewer_url),
        "local_jev": local_jev,
        "local_reviewer": local_reviewer,
        "jev_threshold": float(os.getenv("JEV_THRESHOLD", "0.5")),
        "max_concurrency": int(os.getenv("MAX_CONCURRENCY", "8")),
        "chunk_chars": int(os.getenv("CHUNK_CHARS", chunk_chars)),
    }

    settings = Settings(**values)  # type: ignore[arg-type]
    clean = {key: value for key, value in overrides.items() if value is not None}
    return replace(settings, **clean)
