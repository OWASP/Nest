import json
from contextlib import contextmanager
from io import StringIO
from unittest.mock import ANY

import pytest
from crewai.events import crewai_event_bus
from crewai.events.types.llm_events import (
    LLMCallCompletedEvent,
    LLMCallFailedEvent,
    LLMCallStartedEvent,
    LLMCallType,
)
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.ai.evaluation.cache import CacheExperiment


@pytest.fixture
def runner(mocker):
    def fake_run(case_id, scenario, *, live):
        assert live is True
        return {
            "case_id": case_id,
            "scenario": scenario,
            "status": "passed" if scenario in ("relevant", "mixed") else "needs_review",
            "response": "Example answer",
        }

    return mocker.patch(
        "apps.ai.management.commands.ai_evaluate.run_rag_case",
        side_effect=fake_run,
    )


def test_command_requires_live_opt_in(runner):
    output = StringIO()

    with pytest.raises(CommandError, match="--live"):
        call_command("ai_evaluate", stdout=output)

    runner.assert_not_called()


def test_mixed_scenario_prints_a_report(runner):
    output = StringIO()

    call_command(
        "ai_evaluate",
        "--live",
        "--scenario",
        "mixed",
        stdout=output,
    )

    runner.assert_called_once_with("rag-002", "mixed", live=True)
    report = json.loads(output.getvalue())

    assert report["summary"] == {
        "total": 1,
        "passed": 1,
        "failed": 0,
        "needs_review": 0,
    }
    assert report["results"][0]["scenario"] == "mixed"


def test_relevant_scenario_prints_a_report(runner):
    output = StringIO()

    call_command("ai_evaluate", "--live", stdout=output)

    runner.assert_called_once_with("rag-002", "relevant", live=True)
    report = json.loads(output.getvalue())

    assert report["scope"] == "rag_agent"
    assert report["summary"] == {
        "total": 1,
        "passed": 1,
        "failed": 0,
        "needs_review": 0,
    }
    assert report["results"][0]["response"] == "Example answer"


@pytest.mark.parametrize("scenario", ["irrelevant", "empty"])
def test_review_required_is_not_reported_as_passing(runner, scenario):
    output = StringIO()

    with pytest.raises(CommandError, match="require review") as error:
        call_command(
            "ai_evaluate",
            "--live",
            "--scenario",
            scenario,
            stdout=output,
        )

    runner.assert_called_once_with("rag-002", scenario, live=True)
    report = json.loads(output.getvalue())

    assert error.value.returncode == 2
    assert report["summary"]["needs_review"] == 1
    assert report["summary"]["passed"] == 0


def test_failures_are_saved_and_remaining_scenarios_run(runner, tmp_path):
    runner.side_effect = [
        RuntimeError("Provider failed"),
        {
            "case_id": "rag-002",
            "scenario": "irrelevant",
            "status": "needs_review",
        },
        {
            "case_id": "rag-002",
            "scenario": "empty",
            "status": "needs_review",
        },
        {
            "case_id": "rag-002",
            "scenario": "mixed",
            "status": "passed",
        },
    ]
    destination = tmp_path / "report.json"
    destination_path = str(destination)
    output = StringIO()

    with pytest.raises(CommandError, match="failed") as error:
        call_command(
            "ai_evaluate",
            "--live",
            "--scenario",
            "all",
            "--output",
            destination_path,
            stdout=output,
        )

    report = json.loads(destination.read_text(encoding="utf-8"))

    assert error.value.returncode == 1
    assert runner.call_count == 4
    assert report == json.loads(output.getvalue())
    assert report["summary"] == {
        "total": 4,
        "passed": 1,
        "failed": 1,
        "needs_review": 2,
    }
    assert report["results"][0]["error"] == "RuntimeError: Provider failed"
    assert [result["scenario"] for result in report["results"]] == [
        "relevant",
        "irrelevant",
        "empty",
        "mixed",
    ]


@pytest.mark.parametrize(
    "arguments",
    [
        ["--case-id", "proj-003"],
        ["--scenario", "unknown"],
        ["--scope", "unknown"],
    ],
)
def test_invalid_selection_is_rejected(runner, arguments):
    output = StringIO()

    with pytest.raises(CommandError, match="invalid choice"):
        call_command("ai_evaluate", "--live", *arguments, stdout=output)

    runner.assert_not_called()


def test_invalid_output_directory_is_rejected_before_running(runner, tmp_path):
    destination = tmp_path / "missing-directory" / "report.json"
    destination_path = str(destination)
    output = StringIO()

    with pytest.raises(CommandError, match="existing directory"):
        call_command(
            "ai_evaluate",
            "--live",
            "--output",
            destination_path,
            stdout=output,
        )

    runner.assert_not_called()


def test_command_runs_selected_case(runner):
    output = StringIO()

    call_command(
        "ai_evaluate",
        "--live",
        "--case-id",
        "rag-003",
        stdout=output,
    )

    runner.assert_called_once_with(
        "rag-003",
        "relevant",
        live=True,
    )
    report = json.loads(output.getvalue())

    assert report["results"][0]["case_id"] == "rag-003"
    assert report["summary"]["passed"] == 1


@pytest.fixture
def flow_runner(mocker, runner):
    """Replace the full-flow runner independently of the direct-agent runner."""
    return mocker.patch(
        "apps.ai.management.commands.ai_evaluate.run_flow_case",
        side_effect=runner.side_effect,
    )


@pytest.mark.parametrize("scope", [None, "rag_agent", "assistant_flow"])
@pytest.mark.parametrize("case_id", ["rag-001", "rag-002", "rag-003"])
def test_scope_selects_exactly_one_runner(runner, flow_runner, scope, case_id):
    output = StringIO()
    arguments = ["--live", "--case-id", case_id]
    if scope is not None:
        arguments.extend(["--scope", scope])
    call_command("ai_evaluate", *arguments, stdout=output)
    selected, other = (flow_runner, runner) if scope == "assistant_flow" else (runner, flow_runner)
    selected.assert_called_once_with(case_id, "relevant", live=True)
    other.assert_not_called()
    report = json.loads(output.getvalue())
    assert report["scope"] == (scope or "rag_agent")
    assert report["results"][0]["case_id"] == case_id


@pytest.mark.parametrize("scope", ["rag_agent", "assistant_flow"])
def test_both_scopes_require_live_opt_in(runner, flow_runner, scope):
    with pytest.raises(CommandError, match="--live"):
        call_command("ai_evaluate", "--scope", scope, stdout=StringIO())
    runner.assert_not_called()
    flow_runner.assert_not_called()


def test_full_flow_rejects_bad_output_before_execution(runner, flow_runner, tmp_path):
    with pytest.raises(CommandError, match="existing directory"):
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            "assistant_flow",
            "--output",
            str(tmp_path / "missing" / "report.json"),
            stdout=StringIO(),
        )
    runner.assert_not_called()
    flow_runner.assert_not_called()


@pytest.mark.parametrize("scope", ["rag_agent", "assistant_flow"])
def test_scope_failure_is_saved_and_remaining_scenarios_continue(
    runner, flow_runner, scope, tmp_path
):
    selected, other = (flow_runner, runner) if scope == "assistant_flow" else (runner, flow_runner)
    selected.side_effect = [
        RuntimeError("Provider failed"),
        {"status": "needs_review"},
        {"status": "needs_review"},
        {"status": "passed"},
    ]
    output = StringIO()
    destination = tmp_path / "report.json"
    with pytest.raises(CommandError) as caught:
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            scope,
            "--scenario",
            "all",
            "--output",
            str(destination),
            stdout=output,
        )
    assert caught.value.returncode == 1
    report = json.loads(destination.read_text())
    assert report == json.loads(output.getvalue())
    assert report["scope"] == scope
    assert report["results"][0] == {
        "scope": scope,
        "case_id": "rag-002",
        "scenario": "relevant",
        "status": "failed",
        "error": "RuntimeError: Provider failed",
        "telemetry": ANY,
        "execution_id": ANY,
        "repetition": ANY,
        "started_at": ANY,
        "finished_at": ANY,
    }
    assert report["summary"] == {"total": 4, "passed": 1, "failed": 1, "needs_review": 2}
    assert [call.args[1] for call in selected.call_args_list] == [
        "relevant",
        "irrelevant",
        "empty",
        "mixed",
    ]
    other.assert_not_called()


@pytest.mark.parametrize("scope", ["rag_agent", "assistant_flow"])
def test_scope_review_report_is_saved_before_exit(runner, flow_runner, scope, tmp_path):
    destination = tmp_path / "review.json"
    output = StringIO()
    with pytest.raises(CommandError) as caught:
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            scope,
            "--scenario",
            "all",
            "--output",
            str(destination),
            stdout=output,
        )
    assert caught.value.returncode == 2
    report = json.loads(destination.read_text())
    assert report == json.loads(output.getvalue())
    assert report["scope"] == scope
    assert report["summary"] == {"total": 4, "passed": 2, "failed": 0, "needs_review": 2}
    selected, other = (flow_runner, runner) if scope == "assistant_flow" else (runner, flow_runner)
    assert selected.call_count == 4
    other.assert_not_called()


def test_full_flow_diagnostics_are_preserved(runner, flow_runner, tmp_path):
    result = {
        "scope": "assistant_flow",
        "case_id": "rag-002",
        "scenario": "relevant",
        "status": "failed",
        "events": [{"stage": "route", "error": "Provider failed"}],
        "scores": [],
        "skipped": [{"evaluator": "intent", "reason": "No route"}],
        "errors": [{"stage": "route", "error": "Provider failed"}],
        "failure_reasons": ["Execution errors were recorded"],
    }
    flow_runner.side_effect = None
    flow_runner.return_value = result
    destination = tmp_path / "diagnostics.json"
    with pytest.raises(CommandError):
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            "assistant_flow",
            "--output",
            str(destination),
            stdout=StringIO(),
        )
    assert json.loads(destination.read_text())["results"] == [
        result
        | {
            "telemetry": ANY,
            "execution_id": ANY,
            "repetition": ANY,
            "started_at": ANY,
            "finished_at": ANY,
        }
    ]
    runner.assert_not_called()


@pytest.mark.parametrize("scenario", ["relevant", "all"])
@pytest.mark.parametrize("case_id", ["proj-001", "proj-004"])
def test_project_flow_runs_only_supported_scenario(
    runner, flow_runner, tmp_path, scenario, case_id
):
    output = StringIO()
    destination = tmp_path / "project.json"
    call_command(
        "ai_evaluate",
        "--live",
        "--scope",
        "assistant_flow",
        "--case-id",
        case_id,
        "--scenario",
        scenario,
        "--output",
        str(destination),
        stdout=output,
    )
    flow_runner.assert_called_once_with(case_id, "relevant", live=True)
    runner.assert_not_called()
    report = json.loads(destination.read_text())
    assert report == json.loads(output.getvalue())
    assert report["scope"] == "assistant_flow"
    assert report["summary"] == {"total": 1, "passed": 1, "failed": 0, "needs_review": 0}
    assert report["results"][0]["case_id"] == case_id
    assert report["results"][0]["scenario"] == "relevant"


@pytest.mark.parametrize("scope", [None, "rag_agent"])
def test_project_case_rejected_in_direct_scope_before_execution(runner, flow_runner, scope):
    arguments = ["--live", "--case-id", "proj-004"]
    if scope is not None:
        arguments.extend(["--scope", scope])
    with pytest.raises(CommandError, match="unsupported in scope 'rag_agent'"):
        call_command("ai_evaluate", *arguments, stdout=StringIO())
    runner.assert_not_called()
    flow_runner.assert_not_called()


@pytest.mark.parametrize("scenario", ["irrelevant", "empty", "mixed"])
def test_project_scenario_rejected_before_execution(runner, flow_runner, scenario):
    with pytest.raises(CommandError, match="unsupported for 'proj-004'"):
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            "assistant_flow",
            "--case-id",
            "proj-004",
            "--scenario",
            scenario,
            stdout=StringIO(),
        )
    runner.assert_not_called()
    flow_runner.assert_not_called()


def test_project_requires_live_opt_in(runner, flow_runner):
    with pytest.raises(CommandError, match="--live"):
        call_command(
            "ai_evaluate",
            "--scope",
            "assistant_flow",
            "--case-id",
            "proj-004",
            stdout=StringIO(),
        )
    runner.assert_not_called()
    flow_runner.assert_not_called()


def test_project_output_guard_runs_before_execution(runner, flow_runner, tmp_path):
    with pytest.raises(CommandError, match="existing directory"):
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            "assistant_flow",
            "--case-id",
            "proj-004",
            "--output",
            str(tmp_path / "missing" / "report.json"),
            stdout=StringIO(),
        )
    runner.assert_not_called()
    flow_runner.assert_not_called()


@pytest.mark.parametrize(("status", "returncode"), [("failed", 1), ("needs_review", 2)])
def test_project_nonpassing_report_saved_before_exit(
    runner, flow_runner, tmp_path, status, returncode
):
    result = {
        "scope": "assistant_flow",
        "case_id": "proj-004",
        "scenario": "relevant",
        "status": status,
        "tool_calls": [{"tool": "Example tool", "error": "No controlled fixture"}],
        "errors": [{"stage": "tool", "error": "No controlled fixture"}],
    }
    flow_runner.side_effect = None
    flow_runner.return_value = result
    output = StringIO()
    destination = tmp_path / "project-result.json"
    with pytest.raises(CommandError) as caught:
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            "assistant_flow",
            "--case-id",
            "proj-004",
            "--output",
            str(destination),
            stdout=output,
        )
    assert caught.value.returncode == returncode
    report = json.loads(destination.read_text())
    assert report == json.loads(output.getvalue())
    assert report["results"] == [
        result
        | {
            "telemetry": ANY,
            "execution_id": ANY,
            "repetition": ANY,
            "started_at": ANY,
            "finished_at": ANY,
        }
    ]
    assert report["summary"][status] == 1
    assert report["summary"]["passed"] == 0
    runner.assert_not_called()


def test_project_runner_exception_is_saved_with_selected_scope(runner, flow_runner, tmp_path):
    flow_runner.side_effect = RuntimeError("Project provider failed")
    destination = tmp_path / "project-error.json"
    with pytest.raises(CommandError) as caught:
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            "assistant_flow",
            "--case-id",
            "proj-004",
            "--scenario",
            "all",
            "--output",
            str(destination),
            stdout=StringIO(),
        )
    assert caught.value.returncode == 1
    assert json.loads(destination.read_text())["results"] == [
        {
            "scope": "assistant_flow",
            "case_id": "proj-004",
            "scenario": "relevant",
            "status": "failed",
            "error": "RuntimeError: Project provider failed",
            "telemetry": ANY,
            "execution_id": ANY,
            "repetition": ANY,
            "started_at": ANY,
            "finished_at": ANY,
        }
    ]
    flow_runner.assert_called_once_with("proj-004", "relevant", live=True)
    runner.assert_not_called()


@pytest.mark.parametrize("scope", ["rag_agent", "assistant_flow"])
@pytest.mark.parametrize("status", ["passed", "failed", "needs_review", "exception"])
def test_cli_records_latency_and_preserves_raw_result(
    mocker, runner, flow_runner, scope, status, tmp_path
):
    mocker.patch(
        "apps.ai.management.commands.ai_evaluate.perf_counter_ns",
        side_effect=[1_000_000_000, 1_125_500_000],
    )
    selected = flow_runner if scope == "assistant_flow" else runner
    raw = {"status": status, "response": "Answer"}
    selected.side_effect = RuntimeError("Timed failure") if status == "exception" else None
    selected.return_value = raw
    destination = tmp_path / "timed.json"
    arguments = ["ai_evaluate", "--live", "--scope", scope, "--output", str(destination)]
    if status == "passed":
        call_command(*arguments, stdout=StringIO())
    else:
        with pytest.raises(CommandError):
            call_command(*arguments, stdout=StringIO())
    report = json.loads(destination.read_text())
    assert report["results"][0]["telemetry"] == {
        "runner_latency_ms": 125.5,
        "data_mode": "fixtures",
        "cache_mode": "bypassed" if scope == "assistant_flow" else "agent_cache_disabled",
        "llm_events": [],
        "usage_events_flushed": True,
        "usage_capture_error": None,
        "usage": ANY,
        "cost": ANY,
        "estimated_cost_usd": None,
    }
    assert report["latency_summary"]["mean_ms"] == 125.5
    assert report["latency_summary"]["measured_failed_runs"] == int(
        status in ("failed", "exception")
    )
    assert "telemetry" not in raw
    assert report["results"][0]["telemetry"]["usage"]["coverage_complete"] is False
    assert report["results"][0]["telemetry"]["usage"]["by_model"] == {}


@pytest.mark.parametrize("scope", ["rag_agent", "assistant_flow"])
@pytest.mark.parametrize("fails", [False, True])
def test_cli_saves_actual_bus_usage_events_even_after_runner_failure(
    runner, flow_runner, scope, fails, tmp_path
):
    selected = flow_runner if scope == "assistant_flow" else runner

    def emit_usage(*_args, **_kwargs):
        crewai_event_bus.emit(None, LLMCallStartedEvent(call_id="test-call", model="test-model"))
        crewai_event_bus.emit(
            None,
            LLMCallCompletedEvent(
                call_id="test-call",
                model="test-model",
                response="Private response",
                call_type=LLMCallType.LLM_CALL,
                usage={"prompt_token_count": 100, "completion_tokens": 20},
            ),
        )
        if fails:
            crewai_event_bus.emit(
                None,
                LLMCallFailedEvent(
                    call_id="failed-call", model="test-model", error="Provider failed"
                ),
            )
            msg = "Runner failed"
            raise RuntimeError(msg)
        return {"status": "passed"}

    selected.side_effect = emit_usage
    destination = tmp_path / "usage.json"
    arguments = ["ai_evaluate", "--live", "--scope", scope, "--output", str(destination)]
    if fails:
        with pytest.raises(CommandError):
            call_command(*arguments, stdout=StringIO())
    else:
        call_command(*arguments, stdout=StringIO())
    report = json.loads(destination.read_text())
    telemetry = report["results"][0]["telemetry"]
    assert telemetry["usage_events_flushed"] is True
    assert len(telemetry["llm_events"]) == (3 if fails else 2)
    completed = next(e for e in telemetry["llm_events"] if e["type"] == "llm_call_completed")
    assert completed["usage"] == {"prompt_token_count": 100, "completion_tokens": 20}
    assert "response" not in completed
    assert telemetry["usage"]["coverage_complete"] is (not fails)
    assert telemetry["usage"]["measured_calls"] == 1
    assert telemetry["usage"]["unmeasured_calls"] == int(fails)
    assert telemetry["usage"]["by_model"]["test-model"]["total_tokens"] == 120
    assert telemetry["estimated_cost_usd"] is None


@pytest.mark.parametrize("scope", ["rag_agent", "assistant_flow"])
@pytest.mark.parametrize("cached", [25, None])
def test_cli_prices_complete_known_usage_and_retains_unknown_cache_reason(
    runner, flow_runner, scope, cached, tmp_path
):
    selected = flow_runner if scope == "assistant_flow" else runner

    def emit_usage(*_args, **_kwargs):
        crewai_event_bus.emit(
            None,
            LLMCallCompletedEvent(
                call_id="priced-call",
                model="gemini/gemini-3.5-flash-lite",
                response="Example",
                call_type=LLMCallType.LLM_CALL,
                usage={
                    "prompt_token_count": 100,
                    "completion_tokens": 20,
                    "cached_prompt_tokens": cached,
                },
            ),
        )
        return {"status": "passed"}

    selected.side_effect = emit_usage
    destination = tmp_path / "cost.json"
    call_command(
        "ai_evaluate", "--live", "--scope", scope, "--output", str(destination), stdout=StringIO()
    )
    telemetry = json.loads(destination.read_text())["results"][0]["telemetry"]
    assert telemetry["usage"]["coverage_complete"] is True
    assert telemetry["estimated_cost_usd"] == telemetry["cost"]["estimated_cost_usd"]
    if cached is None:
        assert telemetry["estimated_cost_usd"] is None
        assert "Cached input usage is unknown" in telemetry["cost"]["reason"]
    else:
        assert telemetry["estimated_cost_usd"] == 0.00007325
        assert telemetry["cost"]["reason"] is None


@pytest.mark.parametrize("scope", ["rag_agent", "assistant_flow"])
def test_repetitions_preserve_every_result_and_pause_between_executions(
    mocker, runner, flow_runner, scope, tmp_path
):
    selected, other = (flow_runner, runner) if scope == "assistant_flow" else (runner, flow_runner)
    timeline = []
    pause = mocker.patch(
        "apps.ai.management.commands.ai_evaluate.sleep",
        side_effect=lambda seconds: timeline.append(("pause", seconds)),
    )

    def execute(case_id, scenario, *, live):
        assert live is True
        timeline.append(("execute", scenario))
        if len(selected.call_args_list) == 1:
            msg = "First execution failed"
            raise RuntimeError(msg)
        return {"scope": scope, "case_id": case_id, "scenario": scenario, "status": "passed"}

    selected.side_effect = execute
    destination = tmp_path / "repeated.json"
    with pytest.raises(CommandError) as caught:
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            scope,
            "--scenario",
            "all",
            "--repeat",
            "3",
            "--pause-seconds",
            "65",
            "--output",
            str(destination),
            stdout=StringIO(),
        )
    report = json.loads(destination.read_text())
    assert caught.value.returncode == 1
    assert report["summary"] == {"total": 12, "passed": 11, "failed": 1, "needs_review": 0}
    assert [result["repetition"] for result in report["results"]] == [1] * 4 + [2] * 4 + [3] * 4
    assert [call.args[1] for call in selected.call_args_list] == [
        "relevant",
        "irrelevant",
        "empty",
        "mixed",
    ] * 3
    assert len({result["execution_id"] for result in report["results"]}) == 12
    assert report["results"][0]["error"] == "RuntimeError: First execution failed"
    assert report["run"]["repeat"] == 3
    assert report["run"]["scope"] == scope
    assert report["latency_summary"]["measured_runs"] == 12
    groups = {(group["scenario"], group["status"]): group for group in report["latency_groups"]}
    assert {key: group["summary"]["measured_runs"] for key, group in groups.items()} == {
        ("relevant", "failed"): 1,
        ("relevant", "passed"): 2,
        ("irrelevant", "passed"): 3,
        ("empty", "passed"): 3,
        ("mixed", "passed"): 3,
    }
    assert all(group["case_id"] == "rag-002" for group in groups.values())
    assert all(group["scope"] == scope for group in groups.values())
    assert all(group["data_mode"] == "fixtures" for group in groups.values())
    expected_cache_mode = "bypassed" if scope == "assistant_flow" else "agent_cache_disabled"
    assert all(group["cache_mode"] == expected_cache_mode for group in groups.values())
    assert pause.call_count == 11
    assert timeline[0] == ("execute", "relevant")
    assert timeline[-1] == ("execute", "mixed")
    assert all(item == ("pause", 65) for item in timeline[1::2])
    other.assert_not_called()


@pytest.mark.parametrize(
    "arguments",
    [
        ["--repeat", "0"],
        ["--repeat", "-1"],
        ["--pause-seconds", "-1"],
        ["--pause-seconds", "nan"],
        ["--pause-seconds", "inf"],
    ],
)
def test_bad_benchmark_options_fail_before_execution(mocker, runner, flow_runner, arguments):
    pause = mocker.patch("apps.ai.management.commands.ai_evaluate.sleep")
    with pytest.raises(CommandError):
        call_command("ai_evaluate", "--live", *arguments, stdout=StringIO())
    runner.assert_not_called()
    flow_runner.assert_not_called()
    pause.assert_not_called()


def test_default_benchmark_has_one_execution_without_pause(mocker, runner):
    pause = mocker.patch("apps.ai.management.commands.ai_evaluate.sleep")
    output = StringIO()
    call_command("ai_evaluate", "--live", stdout=output)
    report = json.loads(output.getvalue())
    assert report["run"]["repeat"] == 1
    assert report["latency_budget"] is None
    assert report["results"][0]["repetition"] == 1
    assert report["results"][0]["started_at"] <= report["results"][0]["finished_at"]
    runner.assert_called_once()
    pause.assert_not_called()


@pytest.mark.parametrize(
    ("quality", "elapsed_ms", "minimum", "budget_status", "returncode"),
    [
        ("passed", 100, 1, "passed", 0),
        ("passed", 101, 1, "failed", 1),
        ("passed", 100, 2, "insufficient_data", 2),
        ("failed", 100, 1, "insufficient_data", 1),
        ("needs_review", 100, 1, "insufficient_data", 2),
    ],
)
def test_budget_report_is_saved_before_exit_and_preserves_quality_results(
    mocker, flow_runner, tmp_path, quality, elapsed_ms, minimum, budget_status, returncode
):
    mocker.patch(
        "apps.ai.management.commands.ai_evaluate.perf_counter_ns",
        side_effect=[0, elapsed_ms * 1_000_000],
    )
    flow_runner.side_effect = None
    flow_runner.return_value = {
        "scope": "assistant_flow",
        "case_id": "rag-002",
        "scenario": "relevant",
        "status": quality,
        "response": "Example answer",
    }
    destination = tmp_path / "budget.json"
    stdout = StringIO()
    arguments = [
        "ai_evaluate",
        "--live",
        "--scope",
        "assistant_flow",
        "--max-p95-ms",
        "100",
        "--min-budget-samples",
        str(minimum),
        "--output",
        str(destination),
    ]
    if returncode:
        with pytest.raises(CommandError) as caught:
            call_command(*arguments, stdout=stdout)
        assert caught.value.returncode == returncode
    else:
        call_command(*arguments, stdout=stdout)
    report = json.loads(destination.read_text())
    assert report == json.loads(stdout.getvalue())
    assert report["latency_budget"]["status"] == budget_status
    assert report["latency_budget"]["max_p95_ms"] == 100
    assert report["latency_budget"]["min_samples"] == minimum
    assert report["results"][0]["status"] == quality
    assert report["summary"][quality] == 1
    assert flow_runner.return_value["status"] == quality


def test_budget_breach_exits_as_failure_even_when_other_answers_need_review(
    mocker, runner, tmp_path
):
    mocker.patch(
        "apps.ai.management.commands.ai_evaluate.perf_counter_ns",
        side_effect=[0, 200_000_000] * 4,
    )
    destination = tmp_path / "mixed-budget.json"
    with pytest.raises(CommandError, match="Latency budget exceeded") as caught:
        call_command(
            "ai_evaluate",
            "--live",
            "--scenario",
            "all",
            "--max-p95-ms",
            "100",
            "--min-budget-samples",
            "1",
            "--output",
            str(destination),
            stdout=StringIO(),
        )
    report = json.loads(destination.read_text())
    assert caught.value.returncode == 1
    assert report["summary"] == {"total": 4, "passed": 2, "failed": 0, "needs_review": 2}
    assert report["latency_budget"]["status"] == "failed"
    assert len(report["latency_budget"]["groups"]) == 2
    assert runner.call_count == 4


@pytest.mark.parametrize(
    "arguments",
    [
        ["--max-p95-ms", "100"],
        ["--min-budget-samples", "1"],
        ["--max-p95-ms", "0", "--min-budget-samples", "1"],
        ["--max-p95-ms", "-1", "--min-budget-samples", "1"],
        ["--max-p95-ms", "nan", "--min-budget-samples", "1"],
        ["--max-p95-ms", "inf", "--min-budget-samples", "1"],
        ["--max-p95-ms", "100", "--min-budget-samples", "0"],
        ["--max-p95-ms", "100", "--min-budget-samples", "-1"],
    ],
)
def test_invalid_budget_options_stop_before_execution(mocker, runner, flow_runner, arguments):
    isolate = mocker.patch("apps.ai.management.commands.ai_evaluate.isolated_semantic_cache")
    with pytest.raises(CommandError, match=r"--max-p95-ms|--min-budget-samples"):
        call_command("ai_evaluate", "--live", *arguments, stdout=StringIO())
    runner.assert_not_called()
    flow_runner.assert_not_called()
    isolate.assert_not_called()


def test_cache_comparison_preserves_pairs_groups_and_unknown_warm_cost(
    mocker, flow_runner, tmp_path
):
    contexts = []

    @contextmanager
    def isolated():
        cache = CacheExperiment()
        contexts.append(cache)
        yield cache

    mocker.patch("apps.ai.management.commands.ai_evaluate.isolated_semantic_cache", isolated)
    mocker.patch("apps.ai.management.commands.ai_evaluate.sleep")

    def execute_cache(case_id, scenario, *, live, cache, mode, reference=None):
        assert live is True
        assert cache is contexts[-1]
        if mode == "warm":
            assert reference["cache"]["mode"] == "cold"
            assert reference["status"] == "passed"
        return {
            "scope": "assistant_flow",
            "case_id": case_id,
            "scenario": scenario,
            "status": "passed",
            "response": "Cached answer",
            "cache": {"mode": mode, "observed_hit": mode == "warm"},
        }

    cache_runner = mocker.patch(
        "apps.ai.management.commands.ai_evaluate.run_cache_case", side_effect=execute_cache
    )
    destination = tmp_path / "cache-comparison.json"
    call_command(
        "ai_evaluate",
        "--live",
        "--scope",
        "assistant_flow",
        "--cache-comparison",
        "--repeat",
        "2",
        "--output",
        str(destination),
        stdout=StringIO(),
    )
    report = json.loads(destination.read_text())
    assert [x["telemetry"]["cache_mode"] for x in report["results"]] == [
        "bypassed",
        "cold",
        "warm",
        "bypassed",
        "cold",
        "warm",
    ]
    assert len(contexts) == 2
    assert contexts[0] is not contexts[1]
    assert flow_runner.call_count == 2
    assert cache_runner.call_count == 4
    assert all(
        call.kwargs["cache"] is contexts[index // 2]
        for index, call in enumerate(cache_runner.call_args_list)
    )
    assert report["summary"] == {"total": 6, "passed": 6, "failed": 0, "needs_review": 0}
    assert report["run"]["cache_experiment"]["isolation"] == "pair_owned_rows_rolled_back"
    warm = [x for x in report["results"] if x["telemetry"]["cache_mode"] == "warm"]
    assert all(x["telemetry"]["usage"]["observed_calls"] == 0 for x in warm)
    assert all(x["telemetry"]["estimated_cost_usd"] is None for x in warm)
    assert {g["cache_mode"]: g["summary"]["measured_runs"] for g in report["latency_groups"]} == {
        "bypassed": 2,
        "cold": 2,
        "warm": 2,
    }


def test_cache_isolation_setup_failure_is_saved_without_running_models(
    mocker, runner, flow_runner, tmp_path
):
    mocker.patch(
        "apps.ai.management.commands.ai_evaluate.isolated_semantic_cache",
        side_effect=RuntimeError("Database unavailable"),
    )
    destination = tmp_path / "isolation-error.json"
    with pytest.raises(CommandError):
        call_command(
            "ai_evaluate",
            "--live",
            "--scope",
            "assistant_flow",
            "--cache-comparison",
            "--output",
            str(destination),
            stdout=StringIO(),
        )
    report = json.loads(destination.read_text())
    assert report["summary"]["failed"] == 1
    assert "Database unavailable" in report["results"][0]["error"]
    assert report["latency_groups"][0]["cache_mode"] == "isolation_error"
    assert report["latency_groups"][0]["summary"]["unmeasured_runs"] == 1
    runner.assert_not_called()
    flow_runner.assert_not_called()


@pytest.mark.parametrize("arguments", [[], ["--scope", "assistant_flow", "--scenario", "all"]])
def test_cache_comparison_rejects_unsupported_workloads_before_execution(
    mocker, runner, flow_runner, arguments
):
    isolate = mocker.patch("apps.ai.management.commands.ai_evaluate.isolated_semantic_cache")
    with pytest.raises(CommandError, match="requires --scope"):
        call_command("ai_evaluate", "--live", "--cache-comparison", *arguments, stdout=StringIO())
    isolate.assert_not_called()
    runner.assert_not_called()
    flow_runner.assert_not_called()
