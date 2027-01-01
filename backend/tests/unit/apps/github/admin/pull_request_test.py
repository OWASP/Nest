from unittest.mock import MagicMock

import pytest
from django.contrib.admin.sites import AdminSite

from apps.github.admin.pull_request import PullRequestAdmin
from apps.github.models.pull_request import PullRequest


@pytest.fixture
def pull_request_admin_instance():
    return PullRequestAdmin(model=PullRequest, admin_site=AdminSite())


class TestPullRequestAdmin:
    """Test suite for the PullRequestAdmin class."""

    def test_custom_field_github_url(self, pull_request_admin_instance):
        """Test that custom_field_github_url generates the correct HTML link."""
        mock_pull_request = MagicMock()
        mock_pull_request.url = "https://github.com/mock-org/mock-repo/pull/42"

        result = pull_request_admin_instance.custom_field_github_url(mock_pull_request)

        expected_html = (
            "<a href='https://github.com/mock-org/mock-repo/pull/42' target='_blank'>↗️</a>"
        )

        assert result == expected_html

    def test_list_display_contains_custom_field(self, pull_request_admin_instance):
        """Test that the list_display includes custom fields."""
        assert "custom_field_github_url" in pull_request_admin_instance.list_display

    def test_save_related_preserves_manual_and_automatic_issues(
        self, pull_request_admin_instance, mocker
    ):
        """Test that saving manual associations preserves automatic issue links."""
        pr = MagicMock()
        form = MagicMock()
        form.instance = pr
        request = MagicMock()
        formsets = []
        change = True

        manual_queryset = MagicMock()
        automatic_queryset = MagicMock()
        combined_queryset = MagicMock()

        manual_queryset.__or__.return_value = combined_queryset
        pr.manually_related_issues.all.return_value = manual_queryset
        pr.closing_keyword_issues.all.return_value = automatic_queryset

        save_related_mock = mocker.patch(
            "django.contrib.admin.options.ModelAdmin.save_related"
        )

        pull_request_admin_instance.save_related(
            request, form, formsets, change
        )

        save_related_mock.assert_called_once_with(
            request, form, formsets, change
        )
        manual_queryset.__or__.assert_called_once_with(automatic_queryset)
        pr.related_issues.set.assert_called_once_with(combined_queryset)
