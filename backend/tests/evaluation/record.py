"""Cost estimation, record construction, and case runner for evaluation."""

from decimal import Decimal
from time import perf_counter_ns
from typing import Any

from apps.ai.flows import assistant
from tests.evaluation.cases import EvaluationCase
from tests.evaluation.checks import run_checks
from tests.evaluation.fakes import use_fake_agent
from tests.evaluation.judge import judge_response
from tests.evaluation.observer import capture_llm_calls, observe_steps

# TODO(Mr-Rahul-Paul): replace hardcoded prices with a maintained source.
# Source: https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite
PRICES = {
    "gemini-3.5-flash-lite": {
        "cached_input": Decimal("0.03"),
        "input": Decimal("0.30"),
        "output": Decimal("2.50"),
    },
}


def build_record(
    case: EvaluationCase,
    response: str | None,
    steps: list[dict],
    errors: list[dict],
    tool_calls: list[dict],
    llm_calls: list[dict],
    elapsed_ms: float,
    judge: dict,
) -> dict:
    """Assemble the complete evaluation record for one executed case."""
    cost, cost_note = estimate_cost(llm_calls)
    record: dict[str, Any] = {
        "case_id": case.id,
        "errors": errors,
        "judge": judge,
        "llm_calls": llm_calls,
        "query": case.query,
        "response": response,
        "steps": steps,
        "tool_calls": tool_calls,
        "totals": {
            "cost_note": cost_note,
            "elapsed_ms": elapsed_ms,
            "estimated_cost_usd": cost,
            "input_tokens": sum(call.get("input_tokens") or 0 for call in llm_calls),
            "llm_calls": len(llm_calls),
            "output_tokens": sum(call.get("output_tokens") or 0 for call in llm_calls),
        },
    }
    record["checks"] = run_checks(case, record)
    record["status"] = "passed" if all(check["passed"] for check in record["checks"]) else "failed"
    return record


def estimate_cost(llm_calls: list[dict]) -> tuple[float | None, str | None]:
    """Estimate USD cost for observed LLM calls using configured token prices."""
    total = Decimal(0)
    for call in llm_calls:
        if call.get("error"):
            continue
        input_tokens = call.get("input_tokens")
        output_tokens = call.get("output_tokens")

        if input_tokens is None or output_tokens is None:
            return None, "Missing token usage"

        model = (call.get("model") or "").rsplit("/", 1)[-1]
        price = PRICES.get(model)

        if price is None:
            return None, f"No price for {model}"

        cached = call.get("cached_input_tokens") or 0
        uncached = max(0, input_tokens - cached)
        # formula for price
        total += (
            Decimal(uncached) * price["input"]
            + Decimal(cached) * price["cached_input"]
            + Decimal(output_tokens) * price["output"]
        ) / Decimal(1_000_000)  # per million token
    return round(float(total), 6), None


def run_case(case: EvaluationCase) -> dict:
    """Execute one evaluation case against the assistant flow with fake tools."""
    tool_calls: list[dict] = []
    start = perf_counter_ns()
    with (
        use_fake_agent(case, tool_calls),
        observe_steps() as (steps, errors),
        capture_llm_calls() as llm_calls,
    ):
        response = assistant.process_query(case.query)

    elapsed_ms = round((perf_counter_ns() - start) / 1_000_000, 3)

    judge = judge_response(case, response)

    return build_record(case, response, steps, errors, tool_calls, llm_calls, elapsed_ms, judge)
