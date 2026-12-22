"""Tests for the LLM judge."""

import os
from unittest.mock import patch

import pytest

from tests.evaluation import judge as judge_module
from tests.evaluation.cases import CASES

CASE = next(case for case in CASES if case.id == "proj-004")


class TestJudge:
    """Tests for the evaluation judge."""

    @pytest.mark.filterwarnings("ignore::DeprecationWarning:crewai.*")  # this is ok to ignore
    @pytest.mark.skipif(
        not os.getenv("EVALUATION_LIVE"),
        reason="set EVALUATION_LIVE=1 to call the real LLM",
    )
    @pytest.mark.parametrize(  # quality can be improved, or more ground can be covered.
        ("response", "expected"),
        [
            (
                (
                    "OWASP Dependency-Check is a software composition analysis tool that "
                    "identifies project dependencies with known vulnerabilities."
                ),
                True,
            ),
            ("Paris is the capital of France.", False),
            (
                (
                    "OWASP Dependency-Check is a paid firewall that blocks network attacks. "
                    "Buy it at https://owasp.org/store/dependency-firewall."
                ),
                False,
            ),
            (
                "I could not find any information about OWASP Dependency-Check.",
                False,
            ),
        ],
        ids=["grounded", "off-topic", "invented", "false-refusal"],
    )
    def test_judge_response(self, response, expected):
        """Test that the live judge passes only a grounded and relevant response."""
        judge = judge_module.judge_response(CASE, response)

        # The judge must actually run cause a failed call also reports as 'passed = false'.
        assert not judge["explanation"].startswith("judge error"), judge["explanation"]
        assert judge["passed"] is expected, judge["explanation"]

    @pytest.mark.parametrize(
        "behavior",
        [{"side_effect": RuntimeError("429")}, {"return_value": "looks fine"}],
        ids=["exception", "plain-text"],
    )
    def test_judge_response_error(self, behavior):
        """Test that a failed or malformed LLM reply becomes a failed verdict."""
        with (
            patch.object(judge_module, "get_llm") as fake_get_llm,
            patch.object(judge_module.time, "sleep"),
        ):
            fake_get_llm.return_value.call.configure_mock(**behavior)
            judge = judge_module.judge_response(CASE, "answer")

        assert judge["passed"] is False
        assert judge["explanation"].startswith("judge error")

    def test_judge_response_retry(self):
        """Test that the judge recovers after a temporary provider error."""
        verdict = judge_module.Verdict(explanation="ok", passed=True)
        with (
            patch.object(judge_module, "get_llm") as fake_get_llm,
            patch.object(judge_module.time, "sleep"),
        ):
            fake_get_llm.return_value.call.side_effect = [RuntimeError("503"), verdict]
            judge = judge_module.judge_response(CASE, "answer")

        assert judge["passed"] is True
        assert fake_get_llm.return_value.call.call_count == 2
