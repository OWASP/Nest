from types import SimpleNamespace

import pytest
from crewai.events import crewai_event_bus
from crewai.events.types.llm_events import (
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMCallStartedEvent,
    LLMCallType,
)

from apps.ai.evaluation.telemetry.usage import capture_llm_usage, reported_usage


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
