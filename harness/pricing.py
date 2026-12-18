"""OpenAI prices for the model under test, and the cost of one response.

Source: https://developers.openai.com/api/docs/pricing, "Standard" table, fetched 2026-12-10.
(https://openai.com/api/pricing/ no longer lists per-token API prices; it points to the page above.)

The row, verbatim, with the table's column headings:
  Model | Short context input | Short context output | Short context cached input | Short context 30m write
        | Short context 12h write | Long context input | Long context output | Long context cached input
        | Long context 30m write | Long context 12h write
  gpt-5.5 (<272K context length) | $5.00 | $30.00 | $0.50 | - | - | $10.00 | $45.00 | $1.00 | - | -
  "Prices per 1M tokens."  "Short context: <=272K input tokens. Long context: >272K input tokens."

The page lists no dated snapshot; the snapshot gpt-5.5-2026-04-23 is priced as gpt-5.5.
Usage accounting follows the API's usage object: `input_tokens` includes
`input_tokens_details.cached_tokens`, and `output_tokens` includes
`output_tokens_details.reasoning_tokens`, so reasoning is billed at the output price.
These prices are for the default service tier; a response reporting another tier is flagged.
"""

from __future__ import annotations

PRICING_URL = "https://developers.openai.com/api/docs/pricing"
PRICING_FETCHED = "2026-12-10"
LONG_CONTEXT_THRESHOLD = 272_000  # input tokens; above this the long-context prices apply

# USD per 1M tokens
PRICES = {
    "gpt-5.5": {
        "short": {"input": 5.00, "cached_input": 0.50, "output": 30.00},
        "long": {"input": 10.00, "cached_input": 1.00, "output": 45.00},
    }
}


def price_key(model: str) -> str | None:
    if model == "gpt-5.5" or model.startswith("gpt-5.5-20"):
        return "gpt-5.5"
    return None


def usage_counts(usage: dict | None) -> dict:
    usage = usage or {}
    inp = usage.get("input_tokens") or 0
    out = usage.get("output_tokens") or 0
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens") or 0
    reasoning = (usage.get("output_tokens_details") or {}).get("reasoning_tokens") or 0
    return {
        "input_tokens": inp,
        "cached_input_tokens": cached,
        "uncached_input_tokens": inp - cached,
        "output_tokens": out,
        "reasoning_tokens": reasoning,
        "other_output_tokens": out - reasoning,
    }


def response_cost(model: str, usage: dict | None) -> dict:
    """Cost in USD of one response, from its usage object."""
    c = usage_counts(usage)
    key = price_key(model)
    if key is None:
        return {"usd": 0.0, "priced_as": None, "tier": None, **c}
    tier = "long" if c["input_tokens"] > LONG_CONTEXT_THRESHOLD else "short"
    p = PRICES[key][tier]
    usd = (
        c["uncached_input_tokens"] * p["input"]
        + c["cached_input_tokens"] * p["cached_input"]
        + c["output_tokens"] * p["output"]
    ) / 1_000_000
    return {"usd": usd, "priced_as": key, "tier": tier, **c}
