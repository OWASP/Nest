from types import SimpleNamespace

import pytest

from apps.ai.evaluation.flow_observer import observe_flow, observe_stage
from apps.ai.flows import assistant


@pytest.fixture(autouse=True)
def clock(mocker):
    return mocker.patch("apps.ai.evaluation.flow_observer.perf_counter_ns", return_value=0)


# test fake flow (flow observer)
def test_observer_records_calls_bypasses_cache_and_restores_functions(mocker):
    analysis = {"complexity": "simple"}

    analyze = mocker.patch.object(
        assistant,
        "analyze_query",
        return_value=analysis,
    )
    cache_read = mocker.patch.object(assistant, "get_cached_response")
    cache_write = mocker.patch.object(assistant, "store_cached_response")

    def fake_process_query(query):
        assistant.analyze_query(query)
        return "Test answer"

    mocker.patch.object(
        assistant,
        "process_query",
        new=fake_process_query,
    )

    names = (
        "process_query",
        "analyze_query",
        "route",
        "handle_collaborative_query",
        "execute_task",
        "get_cached_response",
        "store_cached_response",
    )
    originals = {name: getattr(assistant, name) for name in names}

    with observe_flow() as events:
        assert assistant.get_cached_response("Test question") is None
        assert assistant.store_cached_response("Test question", "Test answer") is None
        response = assistant.process_query("Test question")

    assert response == "Test answer"
    analyze.assert_called_once_with("Test question")
    cache_read.assert_not_called()
    cache_write.assert_not_called()

    assert events == [
        {"stage": "process_query", "elapsed_ms": 0.0, "result": "Test answer"},
        {"stage": "analyze_query", "elapsed_ms": 0.0, "result": {"complexity": "simple"}},
    ]

    analysis["complexity"] = "changed"
    assert events[1]["result"] == {"complexity": "simple"}

    for name, original in originals.items():
        assert getattr(assistant, name) is original


def test_observer_records_and_propagates_errors(mocker):
    failure = RuntimeError("Provider failed")
    process = mocker.patch.object(
        assistant,
        "process_query",
        side_effect=failure,
    )
    original_cache_read = assistant.get_cached_response

    with (
        pytest.raises(RuntimeError, match="Provider failed") as caught,
        observe_flow() as events,
    ):
        assistant.process_query("Test question")

    assert caught.value is failure
    assert events == [
        {
            "stage": "process_query",
            "elapsed_ms": 0.0,
            "error": "RuntimeError: Provider failed",
        },
    ]
    assert assistant.process_query is process
    assert assistant.get_cached_response is original_cache_read


def test_observer_records_errors_even_when_flow_returns_fallback(mocker):
    log_exception = mocker.patch.object(assistant.logger, "exception")
    provider = mocker.Mock(side_effect=RuntimeError("Provider failed"))

    def fake_process_query(query):
        try:
            provider()
        except RuntimeError:
            assistant.logger.exception("Agent execution failed")
            return f"Fallback for {query}"

    mocker.patch.object(
        assistant,
        "process_query",
        new=fake_process_query,
    )

    with observe_flow() as events:
        response = assistant.process_query("Test question")

    assert response == "Fallback for Test question"
    assert events == [
        {
            "stage": "process_query",
            "elapsed_ms": 0.0,
            "result": "Fallback for Test question",
        },
        {
            "stage": "logged_error",
            "message": "Agent execution failed",
            "error": "RuntimeError: Provider failed",
        },
    ]
    log_exception.assert_called_once_with("Agent execution failed")
    assert assistant.logger.exception is log_exception


@pytest.mark.parametrize("use_keywords", [False, True])
def test_observer_records_executing_agent(mocker, use_keywords):
    agent = SimpleNamespace(
        role="RAG Agent",
        llm=SimpleNamespace(model="test-model"),
    )
    execute = mocker.patch.object(
        assistant,
        "execute_task",
        return_value="Test answer",
    )

    if use_keywords:
        args = ()
        kwargs = {"agent": agent, "query": "Test question"}
    else:
        args = (agent, "Test question")
        kwargs = {}

    with observe_flow() as events:
        response = assistant.execute_task(*args, **kwargs)

    assert response == "Test answer"
    execute.assert_called_once_with(*args, **kwargs)
    assert assistant.execute_task is execute
    assert events == [
        {
            "stage": "execute_task",
            "elapsed_ms": 0.0,
            "role": "RAG Agent",
            "model": "test-model",
            "query": "Test question",
            "result": "Test answer",
        },
    ]


def test_observer_records_real_single_agent_flow(mocker):
    """Record routing and execution through the real assistant flow."""
    query = "What is the OWASP trademark policy?"
    analysis = {"is_simple": True, "sub_queries": []}
    routing = {"intent": "rag", "confidence": 0.95}
    agent = SimpleNamespace(
        role="OWASP Knowledge Specialist",
        llm=SimpleNamespace(model="test-model"),
    )

    mocker.patch.object(
        assistant,
        "analyze_query",
        return_value=analysis,
    )
    mocker.patch.object(
        assistant,
        "route",
        return_value=routing,
    )
    factory = mocker.Mock(return_value=agent)
    mocker.patch.object(
        assistant,
        "get_intent_to_agent_map",
        return_value={"rag": factory},
    )
    execute = mocker.patch.object(
        assistant,
        "execute_task",
        return_value="Policy answer",
    )

    with observe_flow() as events:
        response = assistant.process_query(query)

    assert response == "Policy answer"
    factory.assert_called_once_with()
    execute.assert_called_once_with(agent, query)

    assert [event["stage"] for event in events] == [
        "process_query",
        "analyze_query",
        "route",
        "execute_task",
    ]
    assert events[0]["result"] == "Policy answer"
    assert events[1]["result"] == analysis
    assert events[2]["result"] == routing
    assert events[3]["role"] == agent.role


def test_observer_records_collaborative_flow_without_router(mocker):
    """Record collaboration without inventing a router decision."""
    query = "Find chapters in Germany and projects about API security."
    analysis = {
        "is_simple": False,
        "sub_queries": [
            {"query": "Find chapters in Germany", "intent": "chapter"},
            {"query": "Find API security projects", "intent": "project"},
        ],
    }

    mocker.patch.object(
        assistant,
        "analyze_query",
        return_value=analysis,
    )
    route = mocker.patch.object(assistant, "route")
    collaborate = mocker.patch.object(
        assistant,
        "handle_collaborative_query",
        return_value="Combined answer",
    )

    with observe_flow() as events:
        response = assistant.process_query(query)

    assert response == "Combined answer"
    route.assert_not_called()
    collaborate.assert_called_once_with(query, analysis["sub_queries"])

    assert [event["stage"] for event in events] == [
        "process_query",
        "analyze_query",
        "handle_collaborative_query",
    ]
    assert events[1]["result"] == analysis
    assert events[2]["result"] == "Combined answer"


@pytest.mark.parametrize("fails", [False, True])
def test_stage_measures_elapsed_time_and_preserves_exceptions(clock, fails):
    clock.side_effect = [1_000_000_000, 1_025_125_000]
    events = []
    failure = RuntimeError("Measured failure")

    def execute():
        if fails:
            raise failure
        return "Measured answer"

    wrapped = observe_stage("route", execute, events)
    if fails:
        with pytest.raises(RuntimeError) as caught:
            wrapped()
        assert caught.value is failure
        assert events[0]["error"] == "RuntimeError: Measured failure"
    else:
        assert wrapped() == "Measured answer"
        assert events[0]["result"] == "Measured answer"
    assert events[0]["elapsed_ms"] == 25.125


def test_nested_timings_are_inclusive(clock):
    clock.side_effect = [0, 10_000_000, 30_000_000, 50_000_000]
    events = []
    child = observe_stage("route", lambda: "routed", events)
    parent = observe_stage("process_query", child, events)
    assert parent() == "routed"
    assert [event["elapsed_ms"] for event in events] == [50, 20]
