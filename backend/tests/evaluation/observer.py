"""Step and CrewAI LLM event observers for assistant flow evaluation."""

from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from functools import wraps
from threading import Lock
from time import perf_counter_ns
from typing import Any
from unittest.mock import patch

from crewai.events import crewai_event_bus
from crewai.events.types.llm_events import (
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMCallStartedEvent,
)

from apps.ai.flows import assistant

LLM_EVENTS = (LLMCallCompletedEvent, LLMCallFailedEvent, LLMCallStartedEvent)
STEPS = (
    "analyze_query",
    "create_clarification_agent",
    "execute_task",
    "get_fallback_response",
    "handle_collaborative_query",
    "route",
)


def _llm_row(events: dict[str, Any]) -> dict:
    """Build one LLM call row from its started and finished events."""
    start = events.get("llm_call_started")
    end = events.get("llm_call_completed") or events.get("llm_call_failed")
    first: Any = start or end
    usage = getattr(end, "usage", None) or {}

    elapsed_ms = (
        round((end.timestamp - start.timestamp).total_seconds() * 1000, 3)
        if start and end
        else None
    )

    return {
        "agent": first.agent_role,
        "cached_input_tokens": usage.get("cached_prompt_tokens") or 0,
        "elapsed_ms": elapsed_ms,
        "error": getattr(end, "error", None),
        # TODO(Mr-Rahul-Paul): read Bedrock token names (inputTokens, outputTokens).
        "input_tokens": _token_count(usage, "prompt_tokens", "prompt_token_count", "input_tokens"),
        "model": first.model,
        "output_tokens": _token_count(usage, "completion_tokens", "output_tokens"),
    }


def _token_count(usage: dict, *keys: str) -> int | None:
    """Return the token count from whichever provider key is present."""
    return next((usage[key] for key in keys if key in usage), None)


def _wrap_step(name: str, fn: Callable[..., Any], steps: list[dict]) -> Callable[..., Any]:
    """Wrap one assistant flow step to record its order, timing, and error."""

    @wraps(fn)
    def wrapped(*args: Any, **kwargs: Any) -> Any:

        step: dict[str, Any] = {"step": name}
        steps.append(step)
        started = perf_counter_ns()

        try:
            result = fn(*args, **kwargs)
        except Exception as exc:
            step["error"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            step["elapsed_ms"] = round((perf_counter_ns() - started) / 1_000_000, 3)

        if name == "route":
            step["confidence"] = result.get("confidence")
            step["intent"] = result.get("intent")

        return result

    return wrapped


@contextmanager
def capture_llm_calls() -> Iterator[list[dict]]:
    """Capture one telemetry row per LLM call from the CrewAI event bus."""
    events: defaultdict[str, dict[str, Any]] = defaultdict(dict)
    lock = Lock()
    rows: list[dict] = []

    # CrewAI runs handlers on a thread pool, so events can arrive in any order.
    def on_event(_source: object, event: Any) -> None:
        with lock:
            events[event.call_id][event.type] = event

    for event_type in LLM_EVENTS:
        crewai_event_bus.on(event_type)(on_event)
    try:
        yield rows
    finally:
        crewai_event_bus.flush(timeout=5.0)
        for event_type in LLM_EVENTS:
            crewai_event_bus.off(event_type, on_event)
        rows.extend(_llm_row(by_type) for by_type in events.values())


@contextmanager
def observe_steps() -> Iterator[tuple[list[dict], list[dict]]]:
    """Observe assistant flow steps and capture logged errors."""
    steps: list[dict] = []
    errors: list[dict] = []
    orig_exception = assistant.logger.exception

    def record_exception(message: object, *args: Any, **kwargs: Any) -> Any:
        text = str(message) % args if args else str(message)
        errors.append({"message": text})
        return orig_exception(message, *args, **kwargs)

    with ExitStack() as stack:
        stack.enter_context(patch.object(assistant.logger, "exception", new=record_exception))

        for name in STEPS:
            wrapped = _wrap_step(name, getattr(assistant, name), steps)
            stack.enter_context(patch.object(assistant, name, new=wrapped))
        yield steps, errors
