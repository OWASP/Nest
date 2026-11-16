from copy import deepcopy
from decimal import Decimal

import pytest

from apps.ai.evaluation.telemetry.cost_estimate import estimate_token_cost
from apps.ai.evaluation.telemetry.pricing import TokenPrice


@pytest.fixture
def prices(mocker):
    price = TokenPrice(
        input_per_million=Decimal(2),
        cached_input_per_million=Decimal("0.5"),
        output_per_million=Decimal(4),
        source_url="https://example.com/pricing",
        checked_on="2026-11-16",
    )
    mocker.patch("apps.ai.evaluation.telemetry.cost_estimate.TOKEN_PRICES", {"test-model": price})


def usage_summary(model="test-model", cached=25):
    return {
        "coverage_complete": True,
        "by_model": {
            model: {"input_tokens": 100, "output_tokens": 20, "cached_input_tokens": cached}
        },
    }


@pytest.mark.usefixtures("prices")
@pytest.mark.parametrize("model", ["test-model", "gemini/test-model"])
def test_cache_is_discounted_as_input_subset_and_metadata_preserved(model):
    summary = usage_summary(model)
    before = deepcopy(summary)
    result = estimate_token_cost(summary)
    assert result["estimated_cost_usd"] == 0.0002425
    assert result["reason"] is None
    assert result["basis"] == "standard_paid_token_estimate"
    assert result["currency"] == "USD"
    assert result["by_model"][model]["source_url"] == "https://example.com/pricing"
    assert result["by_model"][model]["price_checked_on"] == "2026-11-16"
    assert summary == before


@pytest.mark.usefixtures("prices")
@pytest.mark.parametrize(("cached", "expected"), [(0, 0.00028), (100, 0.00013)])
def test_uncached_and_fully_cached_input(cached, expected):
    assert estimate_token_cost(usage_summary(cached=cached))["estimated_cost_usd"] == expected


@pytest.mark.usefixtures("prices")
@pytest.mark.parametrize("cached", [None, -1, 101])
def test_unknown_or_invalid_cache_count_does_not_become_zero(cached):
    result = estimate_token_cost(usage_summary(cached=cached))
    assert result["estimated_cost_usd"] is None
    assert "Cached input usage" in result["reason"]


@pytest.mark.usefixtures("prices")
def test_incomplete_usage_does_not_price_only_the_known_subset():
    summary = usage_summary()
    summary["coverage_complete"] = False
    assert estimate_token_cost(summary)["estimated_cost_usd"] is None


@pytest.mark.usefixtures("prices")
def test_empty_model_usage_is_unknown():
    result = estimate_token_cost({"coverage_complete": True, "by_model": {}})
    assert result["estimated_cost_usd"] is None
    assert result["reason"] == "No measured model usage"


@pytest.mark.usefixtures("prices")
def test_unknown_model_does_not_use_default_prices_or_report_partial_total():
    summary = usage_summary()
    summary["by_model"]["unknown-model"] = dict(summary["by_model"]["test-model"])
    result = estimate_token_cost(summary)
    assert result["estimated_cost_usd"] is None
    assert result["by_model"] == {}
    assert "unknown-model" in result["reason"]


@pytest.mark.usefixtures("prices")
def test_model_totals_are_summed_without_adding_reasoning_twice():
    summary = usage_summary()
    summary["by_model"]["test-model"]["reasoning_tokens"] = 10
    summary["by_model"]["gemini/test-model"] = dict(summary["by_model"]["test-model"])
    result = estimate_token_cost(summary)
    assert result["estimated_cost_usd"] == 0.000485


@pytest.mark.usefixtures("prices")
def test_measured_zero_usage_can_produce_zero_cost():
    summary = usage_summary(cached=0)
    summary["by_model"]["test-model"].update(input_tokens=0, output_tokens=0)
    assert estimate_token_cost(summary)["estimated_cost_usd"] == 0
