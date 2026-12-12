"""Test cases for the search_reindex command."""

from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.common.management.commands import search_reindex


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
        with pytest.raises(CommandError) as exc_info:
            call_command("search_reindex", "chapters")

        assert "SEARCH_BACKEND is 'algolia'" in str(exc_info.value)

    @override_settings(SEARCH_BACKEND="meilisearch")
    def test_keeps_the_supported_indexes_in_step_with_the_indexers(self):
        assert search_reindex.SUPPORTED_INDEXES == ("chapters", "projects")
