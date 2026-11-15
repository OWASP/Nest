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
        if isinstance(value := raw.get(key), int)
        and not isinstance(value, bool)
        and value >= 0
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
            "agent_role": event.agent_role
            or getattr(event.from_agent, "role", None),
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