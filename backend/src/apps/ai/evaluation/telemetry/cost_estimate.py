"""Estimate standard paid token cost from complete observed usage."""

from decimal import Decimal

from apps.ai.evaluation.telemetry.pricing import TOKEN_PRICES


def estimate_token_cost(usage_summary: dict) -> dict:
    """Return a token-only estimate or an explicit unknown reason."""
    result: dict = {
        "basis": "standard_paid_token_estimate",
        "currency": "USD",
        "estimated_cost_usd": None,
        "reason": None,
        "by_model": {},
    }

    if not usage_summary.get("coverage_complete"):
        return result | {"reason": "Observed token usage is incomplete"}

    models = usage_summary.get("by_model") or {}

    if not models:
        return result | {"reason": "No measured model usage"}

    total = Decimal(0)
    by_model = {}

    for model, counts in models.items():
        model_id = model.removeprefix("gemini/")
        price = TOKEN_PRICES.get(model_id)

        if price is None:
            return result | {"reason": f"No verified price profile for {model}"}

        cached_tokens = counts.get("cached_input_tokens")

        if cached_tokens is None:
            return result | {"reason": f"Cached input usage is unknown for {model}"}

        input_tokens = counts["input_tokens"]
        output_tokens = counts["output_tokens"]

        if not 0 <= cached_tokens <= input_tokens:
            return result | {"reason": f"Cached input usage is invalid for {model}"}

        uncached_tokens = input_tokens - cached_tokens

        amount = (
            Decimal(uncached_tokens) * price.input_per_million
            + Decimal(cached_tokens) * price.cached_input_per_million
            + Decimal(output_tokens) * price.output_per_million
        ) / Decimal(1_000_000)

        total += amount

        by_model[model] = {
            "estimated_cost_usd": round(float(amount), 9),
            "price_checked_on": price.checked_on,
            "source_url": price.source_url,
            "rates_usd_per_million": {
                "input": str(price.input_per_million),
                "cached_input": str(price.cached_input_per_million),
                "output": str(price.output_per_million),
            },
        }

    return result | {
        "estimated_cost_usd": round(float(total), 9),
        "by_model": by_model,
    }
