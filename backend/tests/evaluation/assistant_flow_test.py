"""Live assistant flow evaluation tests."""

import os
import time

import pytest

from tests.evaluation.cases import CASES
from tests.evaluation.record import run_case


@pytest.mark.filterwarnings("ignore::DeprecationWarning:crewai.*")  # this is ok to ignore
@pytest.mark.skipif(
    not os.getenv("EVALUATION_LIVE"),
    reason="set EVALUATION_LIVE=1 to call the real LLM",
)
class TestAssistantFlow:
    """Live evaluation tests for the assistant flow."""

    # prevent rate limits if anyone who runs these tests on a free tier LLM provider
    @pytest.fixture(autouse=True)
    def _pause_after_case(self):
        """Pause after each live case to stay under provider rate limits."""
        yield
        time.sleep(float(os.getenv("EVALUATION_DELAY_SECONDS", "0")))

    @pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
    def test_assistant_flow(self, case, evaluation_report):
        """Test one evaluation case against the live assistant flow."""
        record = run_case(case)
        evaluation_report.append(record)
        failures = [
            f"{check['name']}: {check['reason']}"
            for check in record["checks"]
            if not check["passed"]
        ]
        assert record["status"] == "passed", "; ".join(failures)
