"""Test cases for IssueNode."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock, patch

import pytest

from apps.github.api.internal.dataloaders.pull_request import PULL_REQUESTS_BY_ISSUE_ID_LOADER
from apps.github.api.internal.nodes.issue import IssueNode
from apps.mentorship.api.internal.dataloaders.interested_users import (
    INTERESTED_USERS_BY_ISSUE_ID_LOADER,
)
from apps.mentorship.api.internal.dataloaders.tasks import TASK_DEADLINES_BY_ISSUE_ID_LOADER
from tests.unit.apps.common.graphql_node_base_test import GraphQLNodeBaseTest


class TestIssueNode(GraphQLNodeBaseTest):
    """Test cases for IssueNode class."""

    def test_issue_node_type(self):
        assert hasattr(IssueNode, "__strawberry_definition__")

    def test_issue_node_fields(self):
        field_names = {field.name for field in IssueNode.__strawberry_definition__.fields}
        expected_field_names = {
            "_id",
            "assignees",
            "author",
            "body",
            "created_at",
            "interested_users",
            "is_merged",
            "labels",
            "number",
            "organization_name",
            "pull_requests",
            "repository_name",
            "state",
            "task_deadline",
            "title",
            "url",
        }
        assert field_names == expected_field_names

    def test_organization_name_with_organization(self):
        """Test organization_name field when organization exists."""
        mock_issue = Mock()
        mock_repository = Mock()
        mock_organization = Mock()
        mock_organization.login = "test-org"
        mock_repository.organization = mock_organization
        mock_issue.repository = mock_repository

        field = self._get_field_by_name("organization_name", IssueNode)
        result = field.base_resolver.wrapped_func(None, mock_issue)
        assert result == "test-org"

    def test_organization_name_without_organization(self):
        """Test organization_name field when organization doesn't exist."""
        mock_issue = Mock()
        mock_repository = Mock()
        mock_repository.organization = None
        mock_issue.repository = mock_repository

        field = self._get_field_by_name("organization_name", IssueNode)
        result = field.base_resolver.wrapped_func(None, mock_issue)
        assert result is None

    def test_organization_name_without_repository(self):
        """Test organization_name field when repository doesn't exist."""
        mock_issue = Mock()
        mock_issue.repository = None

        field = self._get_field_by_name("organization_name", IssueNode)
        result = field.base_resolver.wrapped_func(None, mock_issue)
        assert result is None

    def test_repository_name_with_repository(self):
        """Test repository_name field when repository exists."""
        mock_issue = Mock()
        mock_repository = Mock()
        mock_repository.name = "test-repo"
        mock_issue.repository = mock_repository

        field = self._get_field_by_name("repository_name", IssueNode)
        result = field.base_resolver.wrapped_func(None, mock_issue)
        assert result == "test-repo"

    def test_repository_name_without_repository(self):
        """Test repository_name field when repository doesn't exist."""
        mock_issue = Mock()
        mock_issue.repository = None

        field = self._get_field_by_name("repository_name", IssueNode)
        result = field.base_resolver.wrapped_func(None, mock_issue)
        assert result is None

    @pytest.mark.asyncio
    async def test_pull_requests_resolver(self):
        """Test pull_requests field resolver returns pull requests from the dataloader."""
        mock_issue = Mock()
        mock_issue.pk = 123
        pr1 = Mock()
        pr2 = Mock()

        mock_loader = Mock()
        mock_loader.load = AsyncMock(return_value=[pr1, pr2])

        mock_info = Mock()
        mock_info.context = Mock()
        mock_info.context.github_dataloaders = {PULL_REQUESTS_BY_ISSUE_ID_LOADER: mock_loader}

        field = self._get_field_by_name("pull_requests", IssueNode)
        result = await field.base_resolver.wrapped_func(None, mock_issue, mock_info)

        assert result == [pr1, pr2]
        mock_loader.load.assert_awaited_once_with((123, 4, 0))

    @pytest.mark.asyncio
    async def test_pull_requests_resolver_with_pagination(self):
        """Test pull_requests field resolver passes limit and offset to the dataloader."""
        mock_issue = Mock()
        mock_issue.pk = 123

        mock_loader = Mock()
        mock_loader.load = AsyncMock(return_value=[])

        mock_info = Mock()
        mock_info.context = Mock()
        mock_info.context.github_dataloaders = {PULL_REQUESTS_BY_ISSUE_ID_LOADER: mock_loader}

        field = self._get_field_by_name("pull_requests", IssueNode)
        result = await field.base_resolver.wrapped_func(
            None, mock_issue, mock_info, limit=2, offset=2
        )

        assert result == []
        mock_loader.load.assert_awaited_once_with((123, 2, 2))

    @pytest.mark.asyncio
    async def test_pull_requests_resolver_with_negative_offset(self):
        """Test pull_requests field resolver clamps negative offsets to zero."""
        mock_issue = Mock()
        mock_issue.pk = 123

        mock_loader = Mock()
        mock_loader.load = AsyncMock(return_value=[])

        mock_info = Mock()
        mock_info.context = Mock()
        mock_info.context.github_dataloaders = {PULL_REQUESTS_BY_ISSUE_ID_LOADER: mock_loader}

        field = self._get_field_by_name("pull_requests", IssueNode)
        await field.base_resolver.wrapped_func(None, mock_issue, mock_info, offset=-5)

        mock_loader.load.assert_awaited_once_with((123, 4, 0))

    @pytest.mark.asyncio
    @patch("apps.github.api.internal.nodes.issue.normalize_limit")
    async def test_pull_requests_resolver_invalid_limit(self, mock_normalize_limit):
        """Test pull_requests field returns an empty list for invalid limit."""
        mock_issue = Mock()

        mock_info = Mock()
        mock_info.context = Mock()
        mock_info.context.github_dataloaders = {}

        mock_normalize_limit.return_value = None
        field = self._get_field_by_name("pull_requests", IssueNode)

        result = await field.base_resolver.wrapped_func(None, mock_issue, mock_info, limit=999999)
        assert result == []
        mock_normalize_limit.assert_called()

    def test_labels(self):
        """Test labels field returns list of label names."""
        mock_issue = Mock()
        mock_label1 = Mock()
        mock_label1.name = "bug"
        mock_label2 = Mock()
        mock_label2.name = "enhancement"
        mock_issue.labels.all.return_value = [mock_label1, mock_label2]

        field = self._get_field_by_name("labels", IssueNode)
        result = field.base_resolver.wrapped_func(None, mock_issue)
        assert result == ["bug", "enhancement"]

    def test_is_merged_true(self):
        """Test is_merged field when issue has merged pull requests."""
        mock_issue = Mock()
        mock_issue.merged_pull_requests = [Mock()]

        field = self._get_field_by_name("is_merged", IssueNode)
        result = field.base_resolver.wrapped_func(None, mock_issue)
        assert result

    def test_is_merged_false(self):
        """Test is_merged field when issue has no merged pull requests."""
        mock_issue = Mock()
        mock_issue.merged_pull_requests = None

        field = self._get_field_by_name("is_merged", IssueNode)
        result = field.base_resolver.wrapped_func(None, mock_issue)
        assert not result

    @pytest.mark.asyncio
    async def test_interested_users(self):
        """Test interested_users field returns users from the interested users dataloader."""
        mock_issue = Mock()
        mock_issue.pk = 123
        mock_user1 = Mock()
        mock_user1.login = "user1"
        mock_user2 = Mock()
        mock_user2.login = "user2"

        mock_loader = Mock()
        mock_loader.load = AsyncMock(return_value=[mock_user1, mock_user2])

        mock_info = Mock()
        mock_info.context = Mock()
        mock_info.context.mentorship_dataloaders = {
            INTERESTED_USERS_BY_ISSUE_ID_LOADER: mock_loader
        }

        field = self._get_field_by_name("interested_users", IssueNode)
        result = await field.base_resolver.wrapped_func(None, mock_issue, mock_info)

        assert result == [mock_user1, mock_user2]
        mock_loader.load.assert_awaited_once_with(mock_issue.pk)

    @pytest.mark.asyncio
    async def test_task_deadline_with_bulk_load_mapping(self):
        """Test task_deadline field when mapping exists with issue deadline."""
        expected_date = datetime(2025, 10, 26, tzinfo=UTC)
        mock_issue = Mock()
        mock_issue.number = 42
        mock_issue.pk = 123

        mock_info = Mock()
        mock_info.context = Mock()
        mock_info.context.task_deadlines_by_issue = {123: expected_date}

        field = self._get_field_by_name("task_deadline", IssueNode)
        result = await field.base_resolver.wrapped_func(None, mock_issue, mock_info)
        assert result == expected_date

    @pytest.mark.asyncio
    async def test_task_deadline_with_bulk_load_mapping_no_deadline(self):
        """Test task_deadline field when mapping exists but issue not in mapping."""
        mock_issue = Mock()
        mock_issue.number = 42
        mock_issue.pk = 123

        mock_info = Mock()
        mock_info.context = Mock()
        mock_info.context.task_deadlines_by_issue = {456: datetime(2025, 10, 26, tzinfo=UTC)}

        field = self._get_field_by_name("task_deadline", IssueNode)
        result = await field.base_resolver.wrapped_func(None, mock_issue, mock_info)
        assert result is None

    @pytest.mark.asyncio
    async def test_task_deadline_without_bulk_load_mapping(self):
        """Test task_deadline field falls back to the dataloader when no mapping exists."""
        expected_date = datetime(2025, 10, 26, tzinfo=UTC)
        mock_issue = Mock()
        mock_issue.number = 42
        mock_issue.pk = 123

        mock_loader = Mock()
        mock_loader.load = AsyncMock(return_value=expected_date)

        mock_info = Mock()
        mock_info.context = Mock()
        mock_info.context.task_deadlines_by_issue = None
        mock_info.context.mentorship_dataloaders = {TASK_DEADLINES_BY_ISSUE_ID_LOADER: mock_loader}

        field = self._get_field_by_name("task_deadline", IssueNode)
        result = await field.base_resolver.wrapped_func(None, mock_issue, mock_info)

        assert result == expected_date
        mock_loader.load.assert_awaited_once_with(mock_issue.pk)
