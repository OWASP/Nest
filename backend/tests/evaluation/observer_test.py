"""Offline tests for flow step and CrewAI LLM call observers."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from crewai.events import crewai_event_bus
from crewai.events.types.llm_events import (
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMCallStartedEvent,
    LLMCallType,
)

from apps.ai.flows import assistant
from tests.evaluation.observer import capture_llm_calls, observe_steps


class TestObserver:
    """Unit tests for step and LLM event observers."""

    def test_capture_llm_calls(self):
        """Test that capture_llm_calls builds telemetry rows from bus events."""
        t0 = datetime(2026, 11, 16, 12, 0, tzinfo=UTC)
        t1 = t0 + timedelta(milliseconds=250)
        t2 = t0 + timedelta(milliseconds=500)
        with capture_llm_calls() as llm_calls:
            crewai_event_bus.emit(
                None,
                LLMCallStartedEvent(
                    agent_role="Intent Classifier",
                    call_id="call-1",
                    model="gemini/gemini-3.5-flash-lite",
                    timestamp=t0,
                ),
            )
            crewai_event_bus.emit(
                None,
                LLMCallCompletedEvent(
                    agent_role="Intent Classifier",
                    call_id="call-1",
                    call_type=LLMCallType.LLM_CALL,
                    model="gemini/gemini-3.5-flash-lite",
                    response="intent: rag",
                    timestamp=t1,
                    usage={
                        "cached_prompt_tokens": 10,
                        "completion_tokens": 20,
                        "prompt_token_count": 100,
                    },
                ),
            )
            crewai_event_bus.emit(
                None,
                LLMCallStartedEvent(
                    agent_role="RAG Expert",
                    call_id="call-2",
                    model="gemini/gemini-3.5-flash-lite",
                    timestamp=t0,
                ),
            )
            crewai_event_bus.emit(
                None,
                LLMCallFailedEvent(
                    agent_role="RAG Expert",
                    call_id="call-2",
                    error="429",
                    model="gemini/gemini-3.5-flash-lite",
                    timestamp=t2,
                ),
            )

        rows = {row["error"]: row for row in llm_calls}
        assert len(llm_calls) == 2
        assert rows[None] == {
            "agent": "Intent Classifier",
            "cached_input_tokens": 10,
            "elapsed_ms": 250.0,
            "error": None,
            "input_tokens": 100,
            "model": "gemini/gemini-3.5-flash-lite",
            "output_tokens": 20,
        }
        assert rows["429"] == {
            "agent": "RAG Expert",
            "cached_input_tokens": 0,
            "elapsed_ms": 500.0,
            "error": "429",
            "input_tokens": None,
            "model": "gemini/gemini-3.5-flash-lite",
            "output_tokens": None,
        }

    def test_observe_steps(self):
        """Test that observe_steps records step order, route intent, and logged errors."""
        with (
            patch.object(assistant, "analyze_query", return_value={"is_simple": True}),
            patch.object(assistant, "route", return_value={"confidence": 0.9, "intent": "rag"}),
            patch.object(assistant, "execute_task", return_value="answer"),
            patch.object(assistant.logger, "exception"),
            observe_steps() as (steps, errors),
        ):
            assistant.analyze_query("q")
            assistant.route("q")
            assistant.execute_task("agent", "q")
            assistant.logger.exception("boom %s", "x")

        assert [step["step"] for step in steps] == ["analyze_query", "route", "execute_task"]
        assert steps[1]["intent"] == "rag"
        assert errors == [{"message": "boom x"}]
