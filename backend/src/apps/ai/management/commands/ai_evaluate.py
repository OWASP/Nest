"""Evaluate RAG agents or assistant flows against controlled tool fixtures."""

import json
from datetime import UTC, datetime
from functools import partial
from itertools import product
from math import isfinite
from pathlib import Path
from time import perf_counter_ns, sleep
from uuid import uuid4

from django.core.management.base import BaseCommand, CommandError

from apps.ai.evaluation.benchmark import create_run_metadata
from apps.ai.evaluation.cache import isolated_semantic_cache
from apps.ai.evaluation.cache_runner import run_cache_case
from apps.ai.evaluation.datasets.project_fixtures import PROJECT_FIXTURES
from apps.ai.evaluation.datasets.rag_fixtures import RAG_FIXTURES
from apps.ai.evaluation.flow_runner import run_flow_case
from apps.ai.evaluation.rag_runner import run_rag_case
from apps.ai.evaluation.telemetry.cost_estimate import estimate_token_cost
from apps.ai.evaluation.telemetry.report import (
    assess_latency_budget,
    summarize_latency,
    summarize_latency_groups,
)
from apps.ai.evaluation.telemetry.usage import (
    capture_llm_usage,
    summarize_usage,
)


class Command(BaseCommand):
    help = "Evaluate RAG-agent or assistant-flow responses using controlled tool fixtures."
    requires_system_checks: list[str] = []

    def add_arguments(self, parser):
        parser.add_argument("--live", action="store_true")
        parser.add_argument(
            "--case-id",
            choices=tuple(RAG_FIXTURES) + tuple(PROJECT_FIXTURES),
            default="rag-002",
        )
        parser.add_argument(
            "--scenario",
            choices=("relevant", "irrelevant", "empty", "mixed", "all"),
            default="relevant",
        )
        parser.add_argument("--output", help="Optional JSON report path.")

        parser.add_argument(
            "--scope",
            choices=("rag_agent", "assistant_flow"),
            default="rag_agent",
        )
        parser.add_argument("--repeat", type=int, default=1)
        parser.add_argument("--pause-seconds", type=float, default=0.0)
        parser.add_argument(
            "--max-p95-ms", type=float, help="Maximum p95 runner latency per passed group."
        )
        parser.add_argument(
            "--min-budget-samples", type=int, help="Minimum measured executions per budget group."
        )
        parser.add_argument(
            "--cache-comparison",
            action="store_true",
            help="Compare bypassed/cold/warm runs using temporary isolated cache rows.",
        )

    def handle(self, *args, **options):
        if not options["live"]:
            msg = "Use --live to enable LLM evaluations."
            raise CommandError(msg)

        repeat = options["repeat"]
        pause_seconds = options["pause_seconds"]

        if repeat < 1:
            msg = "--repeat must be at least 1"
            raise CommandError(msg)

        if not isfinite(pause_seconds) or pause_seconds < 0:
            msg = "--pause-seconds must be finite and non-negative"
            raise CommandError(msg)

        budget_ms = options["max_p95_ms"]
        budget_samples = options["min_budget_samples"]
        if (budget_ms is None) != (budget_samples is None):
            msg = "Supply both --max-p95-ms and --min-budget-samples"
            raise CommandError(msg)
        if budget_ms is not None and (not isfinite(budget_ms) or budget_ms <= 0):
            msg = "--max-p95-ms must be finite and positive"
            raise CommandError(msg)
        if budget_samples is not None and budget_samples < 1:
            msg = "--min-budget-samples must be at least 1"
            raise CommandError(msg)

        output_path = Path(options["output"]) if options["output"] else None
        if output_path is not None and (output_path.is_dir() or not output_path.parent.is_dir()):
            msg = "Output must be a file path inside an existing directory."
            raise CommandError(msg)

        case_id = options["case_id"]

        scope = options["scope"]
        cache_comparison = options["cache_comparison"]
        if cache_comparison and (scope != "assistant_flow" or options["scenario"] != "relevant"):
            msg = "--cache-comparison requires --scope assistant_flow --scenario relevant"
            raise CommandError(msg)

        if case_id in RAG_FIXTURES:
            supported_scenarios = tuple(RAG_FIXTURES[case_id])
        elif scope == "assistant_flow" and case_id in PROJECT_FIXTURES:
            supported_scenarios = ("relevant",)
        else:
            msg = f"Case '{case_id}' is unsupported in scope '{scope}'"
            raise CommandError(msg)

        requested_scenario = options["scenario"]
        if requested_scenario != "all" and requested_scenario not in supported_scenarios:
            msg = f"Scenario '{requested_scenario}' is unsupported for '{case_id}'"
            raise CommandError(msg)

        scenarios = (
            list(supported_scenarios) if requested_scenario == "all" else [requested_scenario]
        )

        runner = run_flow_case if scope == "assistant_flow" else run_rag_case

        run_metadata = create_run_metadata(
            case_id=case_id,
            scope=scope,
            scenarios=scenarios,
            repeat=repeat,
            pause_seconds=pause_seconds,
        )
        if cache_comparison:
            run_metadata["cache_experiment"] = {
                "phases": ["bypassed", "cold", "warm"],
                "isolation": "pair_owned_rows_rolled_back",
                "warmup_runs": 0,
                "embedding_usage": "unmeasured; token estimates exclude cache embeddings",
                "cold_definition": "no entries from this pair; not a cold database or process",
            }

        results = []

        def execute(selected_runner, repetition, scenario, cache_mode):
            if results and pause_seconds:
                sleep(pause_seconds)

            started_at = datetime.now(UTC).isoformat()
            with capture_llm_usage() as usage_capture:
                started_ns = perf_counter_ns()

                try:
                    result = selected_runner(case_id, scenario, live=True)
                except Exception as error:  # noqa: BLE001 - preserve failures and continue
                    result = {
                        "scope": scope,
                        "case_id": case_id,
                        "scenario": scenario,
                        "status": "failed",
                        "error": f"{type(error).__name__}: {error}",
                    }

                elapsed_ms = (perf_counter_ns() - started_ns) / 1_000_000

            finished_at = datetime.now(UTC).isoformat()
            usage_summary = summarize_usage(usage_capture)
            cost_summary = estimate_token_cost(usage_summary)

            results.append(
                result
                | {
                    "execution_id": uuid4().hex,
                    "repetition": repetition,
                    "started_at": started_at,
                    "finished_at": finished_at,
                    "telemetry": {
                        "runner_latency_ms": round(elapsed_ms, 3),
                        "data_mode": "fixtures",
                        "cache_mode": cache_mode,
                        "llm_events": usage_capture["events"],
                        "usage_events_flushed": usage_capture["flushed"],
                        "usage_capture_error": usage_capture.get("flush_error"),
                        "usage": usage_summary,
                        "cost": cost_summary,
                        "estimated_cost_usd": cost_summary["estimated_cost_usd"],
                    },
                }
            )
            return result

        for repetition, scenario in product(range(1, repeat + 1), scenarios):
            if not cache_comparison:
                execute(
                    runner,
                    repetition,
                    scenario,
                    "bypassed" if scope == "assistant_flow" else "agent_cache_disabled",
                )
                continue

            try:
                with isolated_semantic_cache() as cache:
                    execute(runner, repetition, scenario, "bypassed")
                    reference = execute(
                        partial(run_cache_case, cache=cache, mode="cold"),
                        repetition,
                        scenario,
                        "cold",
                    )
                    execute(
                        partial(run_cache_case, cache=cache, mode="warm", reference=reference),
                        repetition,
                        scenario,
                        "warm",
                    )
            except Exception as error:  # noqa: BLE001 - preserve isolation failures in report
                results.append(
                    {
                        "scope": scope,
                        "case_id": case_id,
                        "scenario": scenario,
                        "repetition": repetition,
                        "execution_id": uuid4().hex,
                        "status": "failed",
                        "error": f"Cache isolation failed: {type(error).__name__}: {error}",
                        "telemetry": {
                            "cache_mode": "isolation_error",
                            "data_mode": "fixtures",
                            "runner_latency_ms": None,
                        },
                    }
                )

        summary = {"total": len(results)}
        for status in ("passed", "failed", "needs_review"):
            summary[status] = sum(result["status"] == status for result in results)

        latency_groups = summarize_latency_groups(results)
        budget = (
            assess_latency_budget(latency_groups, max_p95_ms=budget_ms, min_samples=budget_samples)
            if budget_ms is not None
            else None
        )
        report = {
            "run": run_metadata,
            "scope": scope,
            "summary": summary,
            "latency_summary": summarize_latency(results),
            "latency_groups": latency_groups,
            "latency_budget": budget,
            "results": results,
        }
        serialized = json.dumps(report, indent=2, ensure_ascii=False)
        self.stdout.write(serialized)

        if output_path is not None:
            try:
                output_path.write_text(serialized + "\n", encoding="utf-8")
            except OSError as error:
                msg = f"Could not write report: {error}"
                raise CommandError(msg) from error

        if summary["failed"]:
            msg = f"{summary['failed']} evaluation run(s) failed."
            raise CommandError(msg)

        if budget is not None and budget["status"] == "failed":
            msg = "Latency budget exceeded; see latency_budget in the report"
            raise CommandError(msg)

        if summary["needs_review"]:
            msg = f"{summary['needs_review']} evaluation run(s) require review."
            raise CommandError(msg, returncode=2)

        if budget is not None and budget["status"] == "insufficient_data":
            msg = "Insufficient latency samples for the configured budget"
            raise CommandError(msg, returncode=2)
