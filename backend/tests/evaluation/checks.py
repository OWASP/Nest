"""Checks for NestBot evaluation records."""

from tests.evaluation.cases import EvaluationCase


def check_data(record: dict) -> dict:
    """Check whether at least one tool call returned data without error."""
    has_data = any(
        call.get("result_count", 0) > 0 and not call.get("error") for call in record["tool_calls"]
    )
    reason = "tool returned supporting data" if has_data else "no tool call returned data"
    return {"name": "data", "passed": has_data, "reason": reason}


def check_errors(record: dict) -> dict:
    """Check whether no execution or logged errors occurred."""
    errors = record["errors"]
    reason = "no errors" if not errors else "; ".join(error["message"] for error in errors)
    return {"name": "errors", "passed": not errors, "reason": reason}


def check_intent(case: EvaluationCase, record: dict) -> dict:
    """Check whether the last routed intent matches the expected intent."""
    # TODO(Mr-Rahul-Paul): use the analyzer intents when a split question skips the router.
    intents = [step["intent"] for step in record["steps"] if "intent" in step]
    actual = intents[-1] if intents else None
    return {
        "name": "intent",
        "passed": actual == case.expected_intent,
        "reason": f"expected {case.expected_intent.value}, got {actual}",
    }


def check_response(record: dict) -> dict:
    """Check whether the judge passed the response."""
    judge = record["judge"]
    return {"name": "response", "passed": judge["passed"], "reason": judge["explanation"]}


def check_tools(case: EvaluationCase, record: dict) -> dict:
    """Check whether every expected tool was called."""
    called = sorted({call["tool"] for call in record["tool_calls"]})
    missing = sorted(set(case.expected_tools) - set(called))
    reason = f"missing expected tools: {missing}" if missing else f"called {called}"
    return {"name": "tools", "passed": not missing, "reason": reason}


def run_checks(case: EvaluationCase, record: dict) -> list[dict]:
    """Run all evaluation checks on a case record."""
    return [
        check_data(record),
        check_errors(record),
        check_intent(case, record),
        check_response(record),
        check_tools(case, record),
    ]
