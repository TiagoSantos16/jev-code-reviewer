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
    openrouter_base_url: str = DEFAULT_OPENROUTER_BASE_URL
    jev_threshold: float = 0.5
    max_concurrency: int = 8
    chunk_chars: int = 32000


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


def load_settings(**overrides: object) -> Settings:
    """Build settings from .env/environment, then apply non-None CLI overrides."""
    dotenv_path = find_dotenv(usecwd=True)
    if dotenv_path:
        load_dotenv(dotenv_path)

    values: dict[str, object] = {
        "api_key": _resolve_api_key(),
        "jev_model": os.getenv("JEV_MODEL", DEFAULT_JEV_MODEL),
        "reviewer_model": os.getenv("REVIEWER_MODEL", DEFAULT_REVIEWER_MODEL),
        "decisions_url": os.getenv("JEV_DECISIONS_URL", DEFAULT_DECISIONS_URL),
        "openrouter_base_url": os.getenv("OPENROUTER_BASE_URL", DEFAULT_OPENROUTER_BASE_URL),
        "jev_threshold": float(os.getenv("JEV_THRESHOLD", "0.5")),
        "max_concurrency": int(os.getenv("MAX_CONCURRENCY", "8")),
        "chunk_chars": int(os.getenv("CHUNK_CHARS", "32000")),
    }

    settings = Settings(**values)  # type: ignore[arg-type]
    clean = {key: value for key, value in overrides.items() if value is not None}
    return replace(settings, **clean)
