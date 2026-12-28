"""Test cases for the search_reindex command."""

from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.common.management.commands import search_reindex
from apps.common.search.backends.base import SearchBackendError


@pytest.fixture(autouse=True)
def mock_clear_index_cache():
    """Patch the cache clear, which needs django-redis and not the test cache."""
    with patch(
        "apps.common.management.commands.search_reindex.clear_index_cache",
    ) as clear_cache:
        yield clear_cache


def failing_indexer() -> int:
    """Fail the way an unconfigured backend does."""
    message = "MEILISEARCH_URL is not set."
    raise SearchBackendError(message)


class TestSearchReindexCommand:
    """Test cases for the search_reindex command."""

    @override_settings(SEARCH_BACKEND="meilisearch")
    def test_indexes_the_requested_index(self):
        with patch(
            "apps.common.management.commands.search_reindex.INDEXERS",
            {"chapters": lambda: 7},
        ):
            stdout = StringIO()
            call_command("search_reindex", "chapters", stdout=stdout)

        assert " 7 documents sent to Meilisearch." in stdout.getvalue()

    @override_settings(SEARCH_BACKEND="meilisearch")
    def test_reports_the_project_count(self):
        with patch(
            "apps.common.management.commands.search_reindex.INDEXERS",
            {"projects": lambda: 12},
        ):
            stdout = StringIO()
            call_command("search_reindex", "projects", stdout=stdout)

        assert " 12 documents sent to Meilisearch." in stdout.getvalue()

    def test_rejects_an_unsupported_index(self):
        with pytest.raises(CommandError) as exc_info:
            call_command("search_reindex", "issues")

        assert "not supported by this proof of concept" in str(exc_info.value)

    @override_settings(SEARCH_BACKEND="algolia")
    def test_refuses_to_index_while_algolia_is_selected(self):
        with (
            patch(
                "apps.common.management.commands.search_reindex.INDEXERS",
                {"chapters": lambda: pytest.fail("the indexer must not run")},
            ),
            pytest.raises(CommandError) as exc_info,
        ):
            call_command("search_reindex", "chapters")

        assert "SEARCH_BACKEND is 'algolia'" in str(exc_info.value)

    @override_settings(SEARCH_BACKEND="MeiliSearch")
    def test_accepts_a_case_variant_of_the_backend_name(self):
        with patch(
            "apps.common.management.commands.search_reindex.INDEXERS",
            {"chapters": lambda: 2},
        ):
            stdout = StringIO()
            call_command("search_reindex", "chapters", stdout=stdout)

        assert " 2 documents sent to Meilisearch." in stdout.getvalue()

    @override_settings(SEARCH_BACKEND="meilisearch")
    def test_reports_a_backend_failure_as_a_command_error(self, mock_clear_index_cache):
        with (
            patch(
                "apps.common.management.commands.search_reindex.INDEXERS",
                {"chapters": failing_indexer},
            ),
            pytest.raises(CommandError) as exc_info,
        ):
            call_command("search_reindex", "chapters")

        assert "MEILISEARCH_URL is not set." in str(exc_info.value)
        mock_clear_index_cache.assert_called_once_with("chapters")

    @override_settings(SEARCH_BACKEND="meilisearch")
    def test_keeps_the_supported_indexes_in_step_with_the_indexers(self):
        assert search_reindex.SUPPORTED_INDEXES == ("chapters", "projects")

    @override_settings(SEARCH_BACKEND="meilisearch")
    def test_clears_the_index_cache_after_a_reindex(self, mock_clear_index_cache):
        with patch(
            "apps.common.management.commands.search_reindex.INDEXERS",
            {"chapters": lambda: 3},
        ):
            call_command("search_reindex", "chapters", stdout=StringIO())

        mock_clear_index_cache.assert_called_once_with("chapters")
