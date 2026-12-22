"""Offline tests for evaluation checks."""

import pytest

from apps.ai.agents.project.tools import get_flagship_projects
from apps.ai.agents.rag.tools import semantic_search
from apps.ai.common.intent import Intent
from tests.evaluation.cases import EvaluationCase
from tests.evaluation.checks import (
    check_data,
    check_errors,
    check_intent,
    check_response,
    check_tools,
    run_checks,
)


def _case() -> EvaluationCase:
    return EvaluationCase(
        expected_intent=Intent.RAG,
        expected_tools=(semantic_search.name,),
        id="rag-001",
        query="What is OWASP?",
        tool_results={},
    )


class TestChecks:
    """Unit tests for evaluation checks."""

    @pytest.mark.parametrize(
        ("calls", "expected"),
        [
            ([{"result_count": 1}], True),
            ([{"result_count": 0}], False),
            ([{"error": "unavailable", "result_count": 1}], False),
            ([], False),
        ],
    )
    def test_check_data(self, calls, expected):
        """Test that data check requires a non-errored non-empty tool result."""
        assert check_data({"tool_calls": calls})["passed"] is expected

    @pytest.mark.parametrize(
        ("errors", "expected"),
        [([], True), ([{"message": "boom"}], False)],
    )
    def test_check_errors(self, errors, expected):
        """Test that error check passes only when no errors were recorded."""
        assert check_errors({"errors": errors})["passed"] is expected

    @pytest.mark.parametrize(
        ("steps", "expected"),
        [
            ([{"confidence": 0.9, "intent": "rag", "step": "route"}], True),
            ([{"confidence": 0.9, "intent": "project", "step": "route"}], False),
            ([{"step": "analyze_query"}], False),
        ],
    )
    def test_check_intent(self, steps, expected):
        """Test that intent check passes only on matching route intent."""
        assert check_intent(_case(), {"steps": steps})["passed"] is expected

    @pytest.mark.parametrize("expected", [True, False])
    def test_check_response(self, expected):
        """Test that response check follows the judge verdict."""
        record = {"judge": {"explanation": "because", "passed": expected}}

        assert check_response(record) == {
            "name": "response",
            "passed": expected,
            "reason": "because",
        }

    @pytest.mark.parametrize(
        ("calls", "expected"),
        [
            ([{"tool": semantic_search.name}], True),
            ([], False),
            ([{"tool": get_flagship_projects.name}], False),
        ],
    )
    def test_check_tools(self, calls, expected):
        """Test that tool check requires expected tool calls."""
        assert check_tools(_case(), {"tool_calls": calls})["passed"] is expected

    def test_run_checks(self):
        """Test that run_checks returns every check in order."""
        record = {
            "errors": [],
            "judge": {"explanation": "ok", "passed": True},
            "steps": [{"confidence": 0.9, "intent": "rag", "step": "route"}],
            "tool_calls": [{"result_count": 1, "tool": semantic_search.name}],
        }
        checks = run_checks(_case(), record)
        names = [check["name"] for check in checks]
        assert names == ["data", "errors", "intent", "response", "tools"]
