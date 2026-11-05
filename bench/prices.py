"""TINY BENCH price table.

Prices are per 1M tokens, read 2026-11-05 from the providers' own pages
(BRIEF.md section 5 in the bench research record). A price is only ever
entered here with a primary source URL and the date it was read. A model
whose price has not been verified carries None and its runs record cost
as null -- the bench never estimates a cost.

Cached-input prices are recorded for reference; bench cost arithmetic
uses the standard input/output rates only, matching the lab sweep.
"""

from __future__ import annotations

from decimal import Decimal

READ_DATE = "2026-11-05"

# model id -> pricing + roster metadata
MODELS: dict[str, dict] = {
    "gpt-6-luna": {
        "provider": "openai",
        "hero": True,
        "input_per_1m": Decimal("0.10"),
        "cached_input_per_1m": Decimal("0.01"),
        "output_per_1m": Decimal("0.50"),
        "source": (
            "https://developers.openai.com/api/docs/pricing and "
            "https://developers.openai.com/api/docs/models"
        ),
        "read_date": READ_DATE,
        "status": "priced",
    },
    "gpt-5-nano": {
        "provider": "openai",
        "hero": False,
        "input_per_1m": Decimal("0.05"),
        "cached_input_per_1m": Decimal("0.005"),
        "output_per_1m": Decimal("0.40"),
        "source": (
            "https://developers.openai.com/api/docs/models/gpt-5 (quick "
            "comparison) and https://developers.openai.com/api/docs/pricing"
        ),
        "read_date": READ_DATE,
        "status": "priced",
    },
    "gpt-5.4-nano": {
        "provider": "openai",
        "hero": False,
        "input_per_1m": Decimal("0.20"),
        "cached_input_per_1m": Decimal("0.02"),
        "output_per_1m": Decimal("1.25"),
        "source": "https://developers.openai.com/api/docs/models/gpt-5.4-nano",
        "read_date": READ_DATE,
        "status": "priced",
    },
    "claude-haiku-5-5": {
        "provider": "anthropic",
        "hero": True,
        # Short-context rate: applies to prompts up to 100,000 tokens.
        # Prompts over 100,000 reprice the whole request to $0.50/$2.50;
        # bench prompts are far under the tier line.
        "input_per_1m": Decimal("0.10"),
        "cached_input_per_1m": None,
        "output_per_1m": Decimal("0.50"),
        "source": (
            "https://platform.claude.com/docs/en/about-claude/pricing and "
            "https://platform.claude.com/docs/en/models/haiku-5-5/overview"
        ),
        "read_date": READ_DATE,
        "status": "priced",
    },
    "claude-haiku-4-5": {
        "provider": "anthropic",
        "hero": False,
        "input_per_1m": Decimal("1.00"),
        "cached_input_per_1m": None,
        "output_per_1m": Decimal("5.00"),
        "source": "https://platform.claude.com/docs/en/about-claude/pricing",
        "read_date": READ_DATE,
        "status": "priced",
    },
    "gpt-6.1-terra": {
        "provider": "openai",
        "hero": False,
        # Named for the roster by Preston 2026-11-05. Price verified
        # 2026-11-05 from the OpenAI pricing page and recorded in the
        # lab sweep record, where its seven cells total $0.005176.
        "input_per_1m": Decimal("1.00"),
        "cached_input_per_1m": Decimal("0.05"),
        "output_per_1m": Decimal("5.00"),
        "source": "https://developers.openai.com/api/docs/pricing",
        "read_date": READ_DATE,
        "status": "priced",
    },
    "qwen-3.8-27b": {
        "provider": "qwen",
        "hero": True,
        # Open-weights model; not reachable through the OpenAI or
        # Anthropic keys. No per-token price exists to record. The slot
        # renders as not-yet-run until a provider route lands.
        "input_per_1m": None,
        "cached_input_per_1m": None,
        "output_per_1m": None,
        "source": None,
        "read_date": None,
        "status": "not-yet-run",
    },
}

HERO_MODELS = [m for m, info in MODELS.items() if info["hero"]]
ROSTER = list(MODELS)


def provider_for(model: str) -> str | None:
    info = MODELS.get(model)
    return info["provider"] if info else None


def cost_usd(model: str, input_tokens, output_tokens):
    """Exact cost from actual token counts, or None.

    Returns None when the model has no verified price or when either
    token count is missing. Never estimates.
    """
    info = MODELS.get(model)
    if info is None:
        return None
    if info["input_per_1m"] is None or info["output_per_1m"] is None:
        return None
    if input_tokens is None or output_tokens is None:
        return None
    return (
        Decimal(input_tokens) * info["input_per_1m"]
        + Decimal(output_tokens) * info["output_per_1m"]
    ) / Decimal(1_000_000)


def cost_arithmetic(model: str, input_tokens, output_tokens) -> str | None:
    """The cost computation as a printable string, or None if cost is None."""
    total = cost_usd(model, input_tokens, output_tokens)
    if total is None:
        return None
    info = MODELS[model]
    return "(%d * $%s / 1,000,000) + (%d * $%s / 1,000,000) = $%s" % (
        input_tokens,
        format(info["input_per_1m"], "f"),
        output_tokens,
        format(info["output_per_1m"], "f"),
        format(total, "f"),
    )
