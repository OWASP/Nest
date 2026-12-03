"""Capture provider-reported LLM usage during sequential evaluations."""

from collections.abc import Generator
from contextlib import contextmanager
from threading import Lock

from crewai.events import crewai_event_bus
from crewai.events.types.llm_events import (
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMCallStartedEvent,
)

TOKEN_FIELDS = (
    "prompt_tokens",
    "input_tokens",
    "prompt_token_count",
    "completion_tokens",
    "output_tokens",
    "candidates_token_count",
    "total_tokens",
    "total_token_count",
    "cached_prompt_tokens",
    "reasoning_tokens",
)

INPUT_OUTPUT_FIELDS = (
    "prompt_tokens",
    "input_tokens",
    "prompt_token_count",
    "completion_tokens",
    "output_tokens",
    "candidates_token_count",
)


def reported_usage(raw: dict | None) -> dict | None:
    """Keep reported counters without inventing missing values."""
    if not raw:
        return None

    counts = {
        key: value
        for key in TOKEN_FIELDS
        if isinstance(value := raw.get(key), int) and not isinstance(value, bool) and value >= 0
    }

    if not any(key in counts for key in INPUT_OUTPUT_FIELDS):
        return None

    return counts


@contextmanager
def capture_llm_usage() -> Generator[dict]:
    """Capture call metadata without retaining prompts or responses."""
    events: list[dict] = []
    capture: dict = {"events": events, "flushed": False}
    lock = Lock()
    active = True
    registered = []

    def record_event(_source, event):
        record = {
            "event_id": event.event_id,
            "sequence": event.emission_sequence,
            "type": event.type,
            "call_id": event.call_id,
            "model": event.model,
            "agent_role": event.agent_role or getattr(event.from_agent, "role", None),
            "usage": reported_usage(getattr(event, "usage", None)),
        }

        with lock:
            if active:
                events.append(record)

    try:
        for event_type in (
            LLMCallStartedEvent,
            LLMCallCompletedEvent,
            LLMCallFailedEvent,
        ):
            crewai_event_bus.on(event_type)(record_event)
            registered.append(event_type)

        yield capture
    finally:
        try:
            capture["flushed"] = crewai_event_bus.flush(timeout=5.0)
        except Exception as error:  # noqa: BLE001 - preserve runner errors
            capture["flush_error"] = type(error).__name__
        finally:
            with lock:
                active = False

            for event_type in registered:
                crewai_event_bus.off(event_type, record_event)


def normalize_usage(raw: dict | None) -> dict:
    """Normalize counters without inventing missing usage."""
    raw = raw or {}

    def counter(*names: str) -> int | None:
        values = {
            value
            for name in names
            if isinstance(value := raw.get(name), int)
            and not isinstance(value, bool)
            and value >= 0
        }
        return values.pop() if len(values) == 1 else None

    input_tokens = counter(
        "prompt_tokens",
        "input_tokens",
        "prompt_token_count",
    )
    output_tokens = counter("completion_tokens", "output_tokens")
    reasoning_tokens = counter("reasoning_tokens")
    candidate_tokens = counter("candidates_token_count")

    if output_tokens is None and candidate_tokens is not None and reasoning_tokens is not None:
        output_tokens = candidate_tokens + reasoning_tokens

    total_tokens = (
        input_tokens + output_tokens
        if input_tokens is not None and output_tokens is not None
        else None
    )

    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "cached_input_tokens": counter("cached_prompt_tokens"),
        "reasoning_tokens": reasoning_tokens,
    }


def summarize_usage(capture: dict) -> dict:
    """Sum known usage per model and expose incomplete observations."""
    groups: dict[str, list[dict]] = {}
    seen_event_ids: set[str] = set()
    unassigned_events = 0

    for event in capture["events"]:
        event_id = event.get("event_id")
        call_id = event.get("call_id")

        if not event_id or not call_id:
            unassigned_events += 1
            continue

        if event_id in seen_event_ids:
            continue

        seen_event_ids.add(event_id)
        groups.setdefault(call_id, []).append(event)

    by_model: dict[str, dict] = {}
    measured_calls = 0
    failed_calls = 0
    ambiguous_calls = 0

    for events in groups.values():
        completed = [event for event in events if event["type"] == "llm_call_completed"]
        failed = any(event["type"] == "llm_call_failed" for event in events)
        models = {event["model"] for event in events if event.get("model")}

        ambiguous = len(completed) > 1 or (bool(completed) and failed) or len(models) > 1

        if failed:
            failed_calls += 1

        if ambiguous:
            ambiguous_calls += 1
            continue

        if len(completed) != 1 or failed or len(models) != 1:
            continue

        usage = normalize_usage(completed[0].get("usage"))

        if usage["total_tokens"] is None:
            continue

        model = next(iter(models))
        totals = by_model.setdefault(
            model,
            {
                "cached_input_tokens": 0,
                "input_tokens": 0,
                "measured_calls": 0,
                "output_tokens": 0,
                "total_tokens": 0,
            },
        )

        cached_tokens = usage["cached_input_tokens"]

        if cached_tokens is None or cached_tokens > usage["input_tokens"]:
            totals["cached_input_tokens"] = None
        elif totals["cached_input_tokens"] is not None:
            totals["cached_input_tokens"] += cached_tokens

        totals["measured_calls"] += 1
        totals["input_tokens"] += usage["input_tokens"]
        totals["output_tokens"] += usage["output_tokens"]
        totals["total_tokens"] += usage["total_tokens"]
        measured_calls += 1

    observed_calls = len(groups)
    events_flushed = capture.get("flushed") is True
    capture_ok = events_flushed and not capture.get("flush_error")

    return {
        "scope": "observed_crewai_calls",
        "observed_calls": observed_calls,
        "measured_calls": measured_calls,
        "unmeasured_calls": observed_calls - measured_calls,
        "failed_calls": failed_calls,
        "ambiguous_calls": ambiguous_calls,
        "unassigned_events": unassigned_events,
        "events_flushed": events_flushed,
        "coverage_complete": (
            bool(observed_calls)
            and measured_calls == observed_calls
            and unassigned_events == 0
            and capture_ok
        ),
        "by_model": by_model,
    }
