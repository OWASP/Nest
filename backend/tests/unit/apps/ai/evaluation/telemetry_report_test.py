from copy import deepcopy

import pytest

from apps.ai.evaluation.telemetry.report import summarize_latency


@pytest.mark.parametrize("results", [[], [{"status": "failed"}], [{"telemetry": None}]])
def test_no_measurements_are_unknown(results):
    assert summarize_latency(results) == {
        "measured_runs": 0,
        "unmeasured_runs": len(results),
        "measured_failed_runs": 0,
        "mean_ms": None,
        "p50_ms": None,
        "p95_ms": None,
        "p99_ms": None,
    }


def test_measured_zero_is_distinct_from_missing():
    result = summarize_latency(
        [
            {"status": "passed", "telemetry": {"runner_latency_ms": 0}},
            {"status": "failed"},
        ]
    )
    assert result["measured_runs"] == 1
    assert result["unmeasured_runs"] == 1
    assert result["measured_failed_runs"] == 0
    assert result["mean_ms"] == result["p95_ms"] == 0


def test_latency_summary_includes_failures_and_preserves_input():
    results = [
        {"status": "passed", "telemetry": {"runner_latency_ms": 100}},
        {"status": "failed", "telemetry": {"runner_latency_ms": 300}},
        {"status": "needs_review", "telemetry": {"runner_latency_ms": 200}},
        {"status": "failed"},
    ]
    before = deepcopy(results)
    assert summarize_latency(results) == {
        "measured_runs": 3,
        "unmeasured_runs": 1,
        "measured_failed_runs": 1,
        "mean_ms": 200,
        "p50_ms": 200,
        "p95_ms": 290,
        "p99_ms": 298,
    }
    assert results == before


@pytest.mark.parametrize("value", [True, "100", [], {}])
def test_invalid_latency_types_are_rejected(value):
    with pytest.raises(TypeError, match="must be a number"):
        summarize_latency([{"telemetry": {"runner_latency_ms": value}}])


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf")])
def test_invalid_latency_values_are_rejected(value):
    with pytest.raises(ValueError, match="finite and non-negative"):
        summarize_latency([{"telemetry": {"runner_latency_ms": value}}])
