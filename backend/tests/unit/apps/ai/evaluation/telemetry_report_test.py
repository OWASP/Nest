from copy import deepcopy

import pytest

from apps.ai.evaluation.telemetry.report import (
    assess_latency_budget,
    summarize_latency,
    summarize_latency_groups,
)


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


@pytest.mark.parametrize(
    ("field", "other_value"),
    [
        ("scope", "rag_agent"),
        ("case_id", "rag-003"),
        ("scenario", "empty"),
        ("data_mode", "live_retrieval"),
        ("cache_mode", "warm"),
        ("status", "failed"),
    ],
)
def test_latency_groups_keep_different_workloads_and_outcomes_separate(field, other_value):
    base = {
        "scope": "assistant_flow",
        "case_id": "rag-002",
        "scenario": "relevant",
        "status": "passed",
        "telemetry": {
            "data_mode": "fixtures",
            "cache_mode": "bypassed",
            "runner_latency_ms": 100,
        },
    }
    repeat = deepcopy(base)
    repeat["telemetry"]["runner_latency_ms"] = 300
    missing = deepcopy(base)
    missing["telemetry"].pop("runner_latency_ms")
    different = deepcopy(base)
    different["telemetry"]["runner_latency_ms"] = 5
    if field in ("data_mode", "cache_mode"):
        different["telemetry"][field] = other_value
    else:
        different[field] = other_value

    results = [base, different, missing, repeat]
    groups = summarize_latency_groups(results)
    assert len(groups) == 2
    original = next(group for group in groups if group[field] != other_value)
    changed = next(group for group in groups if group[field] == other_value)
    assert original["summary"] == {
        "measured_runs": 2,
        "unmeasured_runs": 1,
        "measured_failed_runs": 0,
        "mean_ms": 200,
        "p50_ms": 200,
        "p95_ms": 290,
        "p99_ms": 298,
    }
    assert changed["summary"]["measured_runs"] == 1
    assert changed["summary"]["mean_ms"] == 5
    assert changed["summary"]["measured_failed_runs"] == int(field == "status")
    assert summarize_latency_groups(list(reversed(results))) == groups


def test_latency_groups_preserve_unknown_dimensions_and_missing_measurements():
    assert summarize_latency_groups([]) == []
    groups = summarize_latency_groups([{}, {"telemetry": None}])
    assert len(groups) == 1
    assert groups[0] == {
        "scope": "unknown",
        "case_id": "unknown",
        "scenario": "unknown",
        "data_mode": "unknown",
        "cache_mode": "unknown",
        "status": "unknown",
        "summary": {
            "measured_runs": 0,
            "unmeasured_runs": 2,
            "measured_failed_runs": 0,
            "mean_ms": None,
            "p50_ms": None,
            "p95_ms": None,
            "p99_ms": None,
        },
    }


def test_budget_cannot_hide_a_slow_group_or_change_quality_status():
    results = [
        {
            "status": "passed",
            "telemetry": {"cache_mode": mode, "runner_latency_ms": elapsed},
        }
        for mode, elapsed in [("warm", 10)] * 3 + [("cold", 200)] * 3
    ]
    results.append({"status": "failed", "telemetry": {"runner_latency_ms": 1}})
    groups = summarize_latency_groups(results)
    budget = assess_latency_budget(groups, max_p95_ms=100, min_samples=3)
    assert budget["status"] == "failed"
    assert {item["cache_mode"]: item["budget_status"] for item in budget["groups"]} == {
        "cold": "failed",
        "warm": "passed",
    }
    assert all(item["status"] == "passed" for item in budget["groups"])
    assert all("budget_status" not in group for group in groups)


@pytest.mark.parametrize(("limit", "expected"), [(100, "passed"), (99.99, "failed")])
def test_latency_budget_includes_the_configured_boundary(limit, expected):
    groups = summarize_latency_groups(
        [{"status": "passed", "telemetry": {"runner_latency_ms": 100}}] * 3
    )
    budget = assess_latency_budget(groups, max_p95_ms=limit, min_samples=3)
    assert budget["status"] == expected
    assert budget["max_p95_ms"] == limit
    assert budget["min_samples"] == 3


@pytest.mark.parametrize(
    "results",
    [
        [],
        [{"status": "failed"}, {"status": "needs_review"}],
        [{"status": "passed", "telemetry": {"runner_latency_ms": 1}}],
        [{"status": "passed", "telemetry": {"runner_latency_ms": 1}}] * 2 + [{"status": "passed"}],
    ],
)
def test_budget_cannot_pass_without_complete_sufficient_successful_measurements(results):
    budget = assess_latency_budget(
        summarize_latency_groups(results), max_p95_ms=100, min_samples=2
    )
    assert budget["status"] == "insufficient_data"


def test_budget_breach_takes_precedence_over_an_under_sampled_group():
    groups = summarize_latency_groups(
        [
            {"scenario": "relevant", "status": "passed", "telemetry": {"runner_latency_ms": 200}},
        ]
        * 2
        + [{"scenario": "mixed", "status": "passed", "telemetry": {"runner_latency_ms": 1}}]
    )
    budget = assess_latency_budget(groups, max_p95_ms=100, min_samples=2)
    assert budget["status"] == "failed"
    assert {group["budget_status"] for group in budget["groups"]} == {
        "failed",
        "insufficient_data",
    }
