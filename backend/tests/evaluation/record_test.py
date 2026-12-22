"""Offline tests for cost estimation and record assembly."""

import pytest

from apps.ai.agents.rag.tools import semantic_search
from apps.ai.common.intent import Intent
from tests.evaluation.cases import EvaluationCase
from tests.evaluation.record import build_record, estimate_cost


def _llm_call(
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
    cached: int = 0,
    error: str | None = None,
) -> dict:
    return {
        "cached_input_tokens": cached,
        "error": error,
        "input_tokens": input_tokens,
        "model": model,
        "output_tokens": output_tokens,
    }


class TestRecord:
    """Unit tests for evaluation records and pricing."""

    @pytest.mark.parametrize(
        ("steps", "tool_calls", "expected_status"),
        [
            (
                [
                    {"step": "analyze_query"},
                    {"confidence": 0.4, "intent": "project", "step": "route"},
                    {"confidence": 0.9, "intent": "rag", "step": "route"},
                    {"step": "execute_task"},
                ],
                [{"result_count": 1, "tool": semantic_search.name}],
                "passed",
            ),
            (
                [{"step": "analyze_query"}, {"step": "handle_collaborative_query"}],
                [{"result_count": 1, "tool": semantic_search.name}],
                "failed",
            ),
        ],
    )
    def test_build_record(self, steps, tool_calls, expected_status):
        """Test record checks and pass/fail status."""
        case = EvaluationCase(
            expected_intent=Intent.RAG,
            expected_tools=(semantic_search.name,),
            id="rag-001",
            query="What is OWASP?",
            tool_results={},
        )
        judge = {"evidence": {}, "explanation": "ok", "passed": True}
        record = build_record(case, "ok", steps, [], tool_calls, [], 10.0, judge)
        assert record["status"] == expected_status

    @pytest.mark.parametrize(
        ("llm_calls", "expected_cost", "expected_note"),
        [
            ([_llm_call("gemini/gemini-3.5-flash-lite", 1_000_000, 100_000)], 0.55, None),
            ([_llm_call("gemini/gemini-3.5-flash-lite", 1_000_000, 0, 500_000)], 0.165, None),
            ([_llm_call("openai/gpt-4.1-mini", 100, 10)], None, "No price for gpt-4.1-mini"),
            ([_llm_call("gemini/gemini-3.5-flash-lite", None, 10)], None, "Missing token usage"),
            (
                [
                    _llm_call("gemini/gemini-3.5-flash-lite", None, None, error="429"),
                    _llm_call("gemini/gemini-3.5-flash-lite", 1_000_000, 100_000),
                ],
                0.55,
                None,
            ),
        ],
    )
    def test_estimate_cost(self, llm_calls, expected_cost, expected_note):
        """Test token pricing for known, cached, unknown, and missing usage."""
        assert estimate_cost(llm_calls) == (expected_cost, expected_note)
