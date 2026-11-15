import json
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
    assert json.loads(destination.read_text())["results"] == [result | {"telemetry": ANY}]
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
    assert report["results"] == [result | {"telemetry": ANY}]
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
        "usage": None,
        "estimated_cost_usd": None,
    }
    assert report["latency_summary"]["mean_ms"] == 125.5
    assert report["latency_summary"]["measured_failed_runs"] == int(
        status in ("failed", "exception")
    )
    assert "telemetry" not in raw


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
    assert telemetry["usage"] is None
    assert telemetry["estimated_cost_usd"] is None
