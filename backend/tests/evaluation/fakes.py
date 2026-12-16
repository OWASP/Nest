"""Fake tools and isolated expert-agent patching for evaluation."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import patch

from crewai import Agent
from crewai.tools import BaseTool

from apps.ai.agents.project.tools import get_flagship_projects, search_projects
from apps.ai.agents.project.tools.formatters import format_project_results
from apps.ai.common.utils import get_intent_to_agent_map
from apps.ai.flows import assistant, collaborative
from tests.evaluation.cases import EvaluationCase

FORMATTERS: dict[str, Callable[[list[dict]], Any]] = {
    get_flagship_projects.name: lambda records: format_project_results(records, "Flagship"),
    search_projects.name: format_project_results,
}


def fake_tool(tool: BaseTool, results: list[dict], calls: list[dict]) -> BaseTool:
    """Return a copy of a tool backed by fixed evaluation records."""

    def fake(**kwargs: Any) -> Any:
        limit = kwargs.get("limit")
        records = results[:limit] if limit is not None else results
        calls.append({"arguments": kwargs, "result_count": len(records), "tool": tool.name})
        formatter = FORMATTERS.get(tool.name)

        return formatter(records) if formatter else records

    return tool.model_copy(update={"func": fake})


def unavailable_tool(tool: BaseTool, calls: list[dict]) -> BaseTool:
    """Return a copy of a tool that records calls and raises ValueError."""

    def unavailable(*_args: Any, **kwargs: Any) -> Any:
        msg = f"Tool '{tool.name}' is unavailable in evaluation"
        calls.append({"arguments": kwargs, "error": msg, "tool": tool.name})
        raise ValueError(msg)

    return tool.model_copy(update={"func": unavailable})


@contextmanager
def use_fake_agent(case: EvaluationCase, calls: list[dict]) -> Iterator[None]:
    """Bypass the response cache and run only the case expert agent with fake tools."""
    original_factory = get_intent_to_agent_map()[case.expected_intent.value]

    def factory() -> Agent:
        agent = original_factory()
        # CrewAI's tool cache would skip the fake and under-count calls.
        agent.cache = False
        agent.tools = [
            fake_tool(tool, case.tool_results[tool.name], calls)
            if tool.name in case.tool_results
            else unavailable_tool(tool, calls)
            for tool in agent.tools
        ]
        return agent

    intent_map = {case.expected_intent.value: factory}
    with (
        patch.object(assistant, "get_cached_response", return_value=None),
        patch.object(assistant, "store_cached_response", return_value=None),
        patch.object(assistant, "get_intent_to_agent_map", return_value=intent_map),
        patch.object(collaborative, "get_intent_to_agent_map", return_value=intent_map),
    ):
        yield
