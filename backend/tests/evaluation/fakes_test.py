"""Offline tests for evaluation fake tools."""

from apps.ai.agents.rag.tools import semantic_search
from apps.ai.flows import assistant
from tests.evaluation.cases import CASES
from tests.evaluation.fakes import fake_tool, use_fake_agent


class TestFakes:
    """Unit tests for evaluation fake tools."""

    def test_fake_tool(self):
        """Test that fake_tool preserves tool name, limits results, and logs calls."""
        calls: list[dict] = []
        tool = fake_tool(semantic_search, [{"text": "one"}, {"text": "two"}], calls)

        result = tool.run(limit=1, query="bylaws")

        assert tool.name == semantic_search.name
        assert result == [{"text": "one"}]
        assert calls == [
            {
                "arguments": {"limit": 1, "query": "bylaws"},
                "result_count": 1,
                "tool": semantic_search.name,
            }
        ]

    def test_use_fake_agent_bypasses_cache(self):
        """Test that use_fake_agent disables the response cache."""
        with use_fake_agent(CASES[0], []):
            assert assistant.get_cached_response("q") is None
