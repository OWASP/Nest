from types import SimpleNamespace

import pytest
from crewai.events import crewai_event_bus
from crewai.events.types.llm_events import (
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMCallStartedEvent,
    LLMCallType,
)

from apps.ai.evaluation.telemetry.usage import (
    capture_llm_usage,
    normalize_usage,
    reported_usage,
    summarize_usage,
)


@pytest.mark.parametrize("raw", [None, {}, {"total_tokens": 0}, {"total_tokens": 100}])
def test_total_only_usage_does_not_claim_measured_input_output(raw):
    assert reported_usage(raw) is None


def test_usage_preserves_known_zero_and_partial_counts_without_filling_gaps():
    assert reported_usage({"prompt_token_count": 0}) == {"prompt_token_count": 0}
    assert reported_usage({"completion_tokens": 15, "reasoning_tokens": 5}) == {
        "completion_tokens": 15,
        "reasoning_tokens": 5,
    }


@pytest.mark.parametrize("bad", [True, -1, 2.5, "20", None])
def test_invalid_counters_and_unrelated_fields_are_excluded(bad):
    raw = {"prompt_tokens": 20, "completion_tokens": bad, "messages": "private content"}
    assert reported_usage(raw) == {"prompt_tokens": 20}
    assert raw["messages"] == "private content"


def test_actual_bus_delivers_all_event_types_without_private_content():
    with capture_llm_usage() as capture:
        crewai_event_bus.emit(
            None,
            LLMCallStartedEvent(
                call_id="first",
                model="test-model",
                messages="private prompt",
            ),
        )
        crewai_event_bus.emit(
            None,
            LLMCallCompletedEvent(
                call_id="first",
                model="test-model",
                response="private answer",
                call_type=LLMCallType.LLM_CALL,
                usage={"prompt_token_count": 100, "completion_tokens": 30, "reasoning_tokens": 10},
                from_agent=SimpleNamespace(id="router-id", role="Test router"),
            ),
        )
        crewai_event_bus.emit(
            None,
            LLMCallFailedEvent(
                call_id="second",
                model="test-model",
                error="private provider error",
            ),
        )
    assert capture["flushed"] is True
    assert len(capture["events"]) == 3
    records = {event["type"]: event for event in capture["events"]}
    completed = records["llm_call_completed"]
    assert completed["usage"] == {
        "prompt_token_count": 100,
        "completion_tokens": 30,
        "reasoning_tokens": 10,
    }
    assert completed["agent_role"] == "Test router"
    assert records["llm_call_failed"]["usage"] is None
    assert records["llm_call_started"]["usage"] is None
    for event in records.values():
        assert set(event) == {
            "event_id",
            "sequence",
            "type",
            "call_id",
            "model",
            "agent_role",
            "usage",
        }


def test_capture_preserves_other_handlers_and_removes_its_own():
    observed = []

    def observer(_source, event):
        observed.append(event.call_id)

    crewai_event_bus.on(LLMCallStartedEvent)(observer)
    try:
        with capture_llm_usage() as capture:
            crewai_event_bus.emit(None, LLMCallStartedEvent(call_id="inside"))
        crewai_event_bus.emit(None, LLMCallStartedEvent(call_id="outside"))
        assert crewai_event_bus.flush(timeout=5)
        assert observed == ["inside", "outside"]
        assert [event["call_id"] for event in capture["events"]] == ["inside"]
    finally:
        crewai_event_bus.off(LLMCallStartedEvent, observer)


@pytest.fixture
def fake_bus(mocker):
    bus = mocker.Mock()
    handlers = {}

    def on(event_type):
        def register(handler):
            handlers[event_type] = handler
            return handler

        return register

    bus.on.side_effect = on
    bus.flush.return_value = True
    mocker.patch("apps.ai.evaluation.telemetry.usage.crewai_event_bus", bus)
    return bus, handlers


@pytest.mark.parametrize("flush_raises", [False, True])
def test_timeout_or_flush_error_preserves_runner_exception_and_blocks_late_writes(
    fake_bus, flush_raises
):
    bus, handlers = fake_bus
    if flush_raises:
        bus.flush.side_effect = RuntimeError("Flush failed")
    else:
        bus.flush.return_value = False
    failure = ValueError("Runner failed")
    with (
        pytest.raises(ValueError, match="Runner failed") as caught,
        capture_llm_usage() as capture,
    ):
        raise failure
    assert caught.value is failure
    assert capture["flushed"] is False
    if flush_raises:
        assert capture["flush_error"] == "RuntimeError"
    else:
        assert "flush_error" not in capture
    assert bus.off.call_count == 3
    late = LLMCallStartedEvent(call_id="late")
    handlers[LLMCallStartedEvent](None, late)
    assert capture["events"] == []


def test_partial_registration_failure_cleans_up_existing_registrations(fake_bus):
    bus, _handlers = fake_bus
    register = bus.on.side_effect

    def broken_registration(event_type):
        if event_type is LLMCallCompletedEvent:
            msg = "Registration failed"
            raise RuntimeError(msg)
        return register(event_type)

    bus.on.side_effect = broken_registration
    with pytest.raises(RuntimeError, match="Registration failed"), capture_llm_usage():
        pytest.fail("Scope must not be entered")
    assert bus.off.call_count == 1
    assert bus.off.call_args.args[0] is LLMCallStartedEvent


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"prompt_tokens": 100, "completion_tokens": 20}, (100, 20, 120)),
        ({"input_tokens": 0, "output_tokens": 0}, (0, 0, 0)),
        (
            {"prompt_token_count": 100, "completion_tokens": 30, "reasoning_tokens": 10},
            (100, 30, 130),
        ),
        (
            {"prompt_token_count": 100, "candidates_token_count": 20, "reasoning_tokens": 10},
            (100, 30, 130),
        ),
        ({"prompt_token_count": 100, "candidates_token_count": 20}, (100, None, None)),
        ({"prompt_tokens": 100, "input_tokens": 101, "completion_tokens": 20}, (None, 20, None)),
        ({"prompt_tokens": 100, "input_tokens": 100, "completion_tokens": 20}, (100, 20, 120)),
        ({"prompt_tokens": True, "completion_tokens": 20}, (None, 20, None)),
        (None, (None, None, None)),
    ],
)
def test_normalized_usage_handles_aliases_unknowns_and_reasoning(raw, expected):
    result = normalize_usage(raw)
    assert (result["input_tokens"], result["output_tokens"], result["total_tokens"]) == expected


def test_cached_tokens_are_a_subset_not_additional_tokens():
    result = normalize_usage(
        {"prompt_tokens": 100, "completion_tokens": 20, "cached_prompt_tokens": 50}
    )
    assert result["total_tokens"] == 120
    assert result["cached_input_tokens"] == 50


def usage_event(event_id, call_id, kind="llm_call_completed", model="model-a", usage=None):
    return {"event_id": event_id, "call_id": call_id, "type": kind, "model": model, "usage": usage}


def test_summary_is_order_independent_deduplicates_and_separates_models():
    completed = usage_event("done-a", "a", usage={"prompt_tokens": 100, "completion_tokens": 30})
    events = [
        completed,
        usage_event("start-a", "a", "llm_call_started"),
        completed.copy(),
        usage_event("done-b", "b", usage={"input_tokens": 50, "output_tokens": 10}),
        usage_event(
            "done-c", "c", model="model-b", usage={"input_tokens": 20, "output_tokens": 5}
        ),
    ]
    summary = summarize_usage({"events": events, "flushed": True})
    assert summary == summarize_usage({"events": list(reversed(events)), "flushed": True})
    assert summary["observed_calls"] == summary["measured_calls"] == 3
    assert summary["coverage_complete"] is True
    assert summary["by_model"] == {
        "model-a": {
            "cached_input_tokens": None,
            "measured_calls": 2,
            "input_tokens": 150,
            "output_tokens": 40,
            "total_tokens": 190,
        },
        "model-b": {
            "cached_input_tokens": None,
            "measured_calls": 1,
            "input_tokens": 20,
            "output_tokens": 5,
            "total_tokens": 25,
        },
    }


@pytest.mark.parametrize(
    ("events", "failed", "ambiguous"),
    [
        ([usage_event("s", "a", "llm_call_started")], 0, 0),
        ([usage_event("f", "a", "llm_call_failed")], 1, 0),
        ([usage_event("c", "a", usage={"prompt_tokens": 100})], 0, 0),
        (
            [
                usage_event(
                    "c", "a", model=None, usage={"prompt_tokens": 100, "completion_tokens": 20}
                )
            ],
            0,
            0,
        ),
        ([usage_event("c1", "a"), usage_event("c2", "a")], 0, 1),
        ([usage_event("c", "a"), usage_event("f", "a", "llm_call_failed")], 1, 1),
        ([usage_event("s", "a", "llm_call_started"), usage_event("c", "a", model="other")], 0, 1),
    ],
)
def test_unknown_failed_or_ambiguous_calls_are_not_zero_usage(events, failed, ambiguous):
    summary = summarize_usage({"events": events, "flushed": True})
    assert summary["coverage_complete"] is False
    assert summary["unmeasured_calls"] == 1
    assert summary["measured_calls"] == 0
    assert summary["failed_calls"] == failed
    assert summary["ambiguous_calls"] == ambiguous
    assert summary["by_model"] == {}


@pytest.mark.parametrize(
    "metadata", [{"flushed": False}, {"flushed": True, "flush_error": "RuntimeError"}]
)
def test_flush_problems_keep_known_subtotals_but_prevent_complete_coverage(metadata):
    event = usage_event("c", "a", usage={"input_tokens": 100, "output_tokens": 20})
    summary = summarize_usage({"events": [event], **metadata})
    assert summary["measured_calls"] == 1
    assert summary["by_model"]["model-a"]["total_tokens"] == 120
    assert summary["coverage_complete"] is False


@pytest.mark.parametrize("events", [[], [usage_event(None, "a")], [usage_event("c", None)]])
def test_empty_or_unassigned_capture_is_incomplete(events):
    summary = summarize_usage({"events": events, "flushed": True})
    assert summary["coverage_complete"] is False
    assert summary["by_model"] == {}
    assert summary["unassigned_events"] == len(events)


@pytest.mark.parametrize(
    ("cache_counts", "expected"),
    [([10, 20], 30), ([0, 0], 0), ([None, 20], None), ([20, None], None), ([101, 0], None)],
)
def test_cache_aggregation_keeps_unknown_counts_unknown(cache_counts, expected):
    events = [
        usage_event(
            f"event-{index}",
            f"call-{index}",
            usage={"input_tokens": 100, "output_tokens": 20, "cached_prompt_tokens": cached},
        )
        for index, cached in enumerate(cache_counts)
    ]
    summary = summarize_usage({"events": events, "flushed": True})
    assert summary["coverage_complete"] is True
    assert summary["by_model"]["model-a"]["cached_input_tokens"] == expected
    assert summary["by_model"]["model-a"]["input_tokens"] == 200
