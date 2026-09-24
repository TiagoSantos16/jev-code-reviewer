"""Known OpenRouter model prices (USD per token) used for savings estimates.

Only models listed here get an "estimated cost avoided" line; when the reviewer
model is unknown we fall back to the cost the API reports for actual calls.
"""

from __future__ import annotations

MODEL_PRICING: dict[str, tuple[float, float]] = {
    "qwen/qwen-2.5-coder-32b-instruct": (0.00000066, 0.000001),
}


def price_for(model: str) -> tuple[float, float] | None:
    """Return (prompt_price, completion_price) per token, or None if unknown."""
    return MODEL_PRICING.get(model)
