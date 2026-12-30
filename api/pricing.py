"""Model pricing table (per 1M tokens) and cost calculators.

Official Google AI Studio Paid Tier rates (USD per 1M tokens).
Output rate includes thinking/reasoning tokens (`thoughtsTokenCount`).
"""

from typing import Tuple

USD_TO_INR = 84.0

MODEL_PRICING_USD_PER_1M: dict[str, Tuple[float, float]] = {
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.1-flash-lite-preview": (0.25, 1.50),
    "gemini-3.5-flash-lite": (0.25, 1.50),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-embedding-001": (0.15, 0.00),
    "deterministic-fallback": (0.00, 0.00),
}

# Primary (Alumnx FDE Talent Hunt credit proxy)
ALUMNX_CHAT_MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"]

# Backup (direct Google AI Studio key)
GOOGLE_CHAT_MODELS = ["gemini-3.1-flash-lite-preview", "gemini-2.5-flash"]

DEFAULT_CHAT_MODEL = "gemini-3.1-flash-lite"
BACKUP_CHAT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_EMBED_MODEL = "gemini-embedding-001"
DEFAULT_EMBED_DIMS = 256


def estimate_tokens(text: str) -> int:
    """Rough fallback token estimate (~4 chars/token) when API metadata is missing."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def calculate_cost_usd(model: str, tokens_in: int, tokens_out: int) -> float:
    key = (model or "").strip().lower()
    in_rate, out_rate = MODEL_PRICING_USD_PER_1M.get(key, (0.25, 1.50))
    cost = (max(0, tokens_in) * in_rate + max(0, tokens_out) * out_rate) / 1_000_000.0
    return round(cost, 8)


def usd_to_inr(amount_usd: float) -> float:
    return round(amount_usd * USD_TO_INR, 6)
