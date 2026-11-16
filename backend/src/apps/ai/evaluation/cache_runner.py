"""Check controlled cold misses and reuse of their answers on warm hits."""

from apps.ai.evaluation.cache import CacheExperiment
from apps.ai.evaluation.flow_runner import (
    collect_flow_case,
    get_flow_errors,
    score_flow_case,
)


def run_cache_case(
    case_id: str,
    scenario: str,
    *,
    live: bool,
    cache: CacheExperiment,
    mode: str,
    reference: dict | None = None,
) -> dict:
    """Grade cold execution normally; warm grading checks cache reuse only."""
    if mode not in ("cold", "warm") or scenario != "relevant":
        msg = "Cache comparisons support cold/warm relevant executions only"
        raise ValueError(msg)

    record = collect_flow_case(case_id, scenario, live=live, cache=cache)
    lookups = [event for event in record["events"] if event["stage"] == "cache_lookup"]
    stores = [event for event in record["events"] if event["stage"] == "cache_store"]
    observed_hit = lookups[0].get("hit") if len(lookups) == 1 else None
    failures = []
    if observed_hit is not (mode == "warm"):
        failures.append(f"Expected a cache {'hit' if mode == 'warm' else 'miss'}")

    if mode == "cold":
        result = score_flow_case(record)

        if len(stores) != 1 or not stores[0].get("stored"):
            failures.append("Cold execution did not store one cache entry")
        failures = result["failure_reasons"] + failures
    else:
        reference = reference or {}
        if reference.get("status") != "passed" or any(
            reference.get(key) != record[key] for key in ("case_id", "scenario", "query")
        ):
            failures.append("No passing cold execution for this workload")
        if not record["response"] or record["response"] != reference.get("response"):
            failures.append("Warm response did not exactly reuse the cold response")

        agent_stages = {"analyze_query", "route", "execute_task", "handle_collaborative_query"}

        if (
            record["tool_calls"]
            or stores
            or any(event["stage"] in agent_stages for event in record["events"])
        ):
            failures.append("Warm execution performed agent, tool or cache-store work")
        errors = get_flow_errors(record)

        if errors:
            failures.append("Execution errors were recorded")
        result = record | {
            "scores": [],
            "skipped": [],
            "errors": errors,
            "not_applicable": ["intent", "tool_selection", "response_coverage"],
            "evaluation_basis": "reuse_of_passing_cold_response",
        }

    return result | {
        "cache": {"mode": mode, "observed_hit": observed_hit},
        "status": "failed" if failures else result.get("status", "passed"),
        "failure_reasons": failures,
    }
