"""Dated standard paid token prices, not an account billing configuration.

Gemini Developer API Standard pricing checked 2026-11-16:
https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite

Rates exclude free-tier allowances, discounts, cache storage, grounding tools,
taxes and other services. Output pricing includes thinking tokens.
"""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class TokenPrice:
    """USD per million tokens for one explicitly supported model."""

    input_per_million: Decimal
    cached_input_per_million: Decimal
    output_per_million: Decimal
    source_url: str
    checked_on: str


TOKEN_PRICES = {
    "gemini-3.5-flash-lite": TokenPrice(
        input_per_million=Decimal("0.30"),
        cached_input_per_million=Decimal("0.03"),
        output_per_million=Decimal("2.50"),
        source_url="https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite",
        checked_on="2026-11-16",
    ),
}
