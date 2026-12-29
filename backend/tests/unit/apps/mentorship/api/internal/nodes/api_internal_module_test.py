from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import strawberry
from strawberry.relay import GlobalID

from apps.github.api.internal.nodes.issue import MERGED_PULL_REQUESTS_PREFETCH
from apps.mentorship.api.internal.nodes.enum import ExperienceLevelEnum
from apps.mentorship.api.internal.nodes.module import (
    CreateModuleInput,
    ModuleNode,
    UpdateModuleInput,
)


def _call_module_resolver(instance: object, name: str, *args: object, **kwargs: object) -> Any:
    """Call a ModuleNode field resolver by name without invoking StrawberryField.__call__."""
    definition = getattr(ModuleNode, "__strawberry_definition__", None)
    assert definition is not None
    field = next((f for f in definition.fields if f.name == name), None)
    assert field is not None
    assert field.base_resolver is not None
    return field.base_resolver.wrapped_func(instance, *args, **kwargs)


class FakeModuleNode:
    """Minimal ModuleNode-like object for testing."""

    def __init__(self):
        self.id = strawberry.ID("1")
        self.key = "test-module"
        self.name = "Test Module"
        self.description = "A test mentorship module."
        self.domains = ["web", "mobile"]
        self.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        self.experience_level = ExperienceLevelEnum.INTERMEDIATE
        self.labels = ["django", "react"]
        self.program = MagicMock()
        self.program.id = strawberry.ID("program-1")
        self.program.key = "test-program"
        self.project_id = strawberry.ID("project-1")
        self.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        self.tags = ["backend", "frontend"]

        self.mentors = MagicMock()
        self.menteemodule_set = MagicMock()
        self.issues = MagicMock()
        self.project = MagicMock()
        self.project.name = "Test Project"
        self.has_mentor = MagicMock(return_value=True)
        self.has_mentee = MagicMock(return_value=False)

    async def mock_mentors(self):
        return await _call_module_resolver(self, "mentors")

    async def mock_mentees(self):
        return await _call_module_resolver(self, "mentees")

    async def mock_issue_mentees(self, issue_id: GlobalID):
        return await _call_module_resolver(self, "issue_mentees", issue_id=issue_id)

    async def mock_project_name(self):
        return await _call_module_resolver(self, "project_name")

    async def mock_issues(self, limit: int = 20, offset: int = 0, label: str | None = None):
        info = MagicMock()
        info.context.request.auser = AsyncMock(return_value=MagicMock())
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None
        return await _call_module_resolver(
            self, "issues", info, limit=limit, offset=offset, label=label
        )

    async def mock_issues_count(self, label: str | None = None):
        info = MagicMock()
        info.context.request.auser = AsyncMock(return_value=MagicMock())
        return await _call_module_resolver(self, "issues_count", info, label=label)

    async def mock_available_labels(self):
        return await _call_module_resolver(self, "available_labels")

    async def mock_issue_by_id(self, issue_id: GlobalID):
        info = MagicMock()
        info.context.request.auser = AsyncMock(return_value=MagicMock())
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None
        return await _call_module_resolver(self, "issue_by_id", info, issue_id=issue_id)

    async def mock_interested_users(self, issue_id: GlobalID):
        return await _call_module_resolver(self, "interested_users", issue_id=issue_id)

    async def mock_task_deadline(self, issue_id: GlobalID):
        info = MagicMock()
        info.context.task_deadlines_by_issue = None
        return await _call_module_resolver(self, "task_deadline", info, issue_id=issue_id)

    async def mock_task_assigned_at(self, issue_id: GlobalID):
        info = MagicMock()
        info.context.task_assigned_at_by_issue = None
        return await _call_module_resolver(self, "task_assigned_at", info, issue_id=issue_id)


@pytest.fixture
def mock_module_node():
    """Fixture for a mock ModuleNode instance."""
    m = FakeModuleNode()
    mentor1 = MagicMock()
    mentor2 = MagicMock()

    async def _mentors_async_iter():
        yield mentor1
        yield mentor2

    m.mentors.order_by.return_value = _mentors_async_iter()

    async def _values_list_async_iter():
        for item in ["github_user_id_1", "github_user_id_2"]:
            yield item

    values_list_mock = (
        m.menteemodule_set.select_related.return_value.filter.return_value.values_list
    )
    values_list_mock.return_value = _values_list_async_iter()

    async def _issues_values_list_async_iter():
        yield "issue_id_1"

    m.issues.filter.return_value.values_list.return_value = _issues_values_list_async_iter()
    mocked_query_prefetch = m.issues.select_related.return_value.prefetch_related.return_value
    mocked_query_prefetch.filter.return_value.order_by.return_value = [MagicMock()]
    m.issues.acount = AsyncMock(return_value=5)
    mocked_query_prefetch = m.issues.select_related.return_value.prefetch_related.return_value
    mocked_query_prefetch.filter.return_value.afirst = AsyncMock(return_value=MagicMock())

    return m


class TestModuleNodeFields:
    def test_module_node_fields(self, mock_module_node):
        """Test that ModuleNode fields are correctly assigned."""
        assert mock_module_node.id == "1"
        assert mock_module_node.key == "test-module"
        assert mock_module_node.name == "Test Module"
        assert mock_module_node.description == "A test mentorship module."
        assert mock_module_node.domains == ["web", "mobile"]
        assert mock_module_node.ended_at == datetime(2025, 12, 31, tzinfo=UTC)
        assert mock_module_node.experience_level == ExperienceLevelEnum.INTERMEDIATE
        assert mock_module_node.labels == ["django", "react"]
        assert str(mock_module_node.program.id) == "program-1"
        assert mock_module_node.program.key == "test-program"
        assert str(mock_module_node.project_id) == "project-1"
        assert mock_module_node.started_at == datetime(2025, 1, 1, tzinfo=UTC)
        assert mock_module_node.tags == ["backend", "frontend"]


class TestModuleNodeResolvers:
    @pytest.mark.asyncio
    async def test_module_node_mentors(self, mock_module_node):
        """Test the mentors resolver."""
        mentors = await mock_module_node.mock_mentors()
        assert len(mentors) == 2
        mock_module_node.mentors.order_by.assert_called_once_with("github_user__login")

    @pytest.mark.asyncio
    async def test_module_node_mentees(self, mock_module_node):
        """Test the mentees resolver."""

        async def _async_users_iter():
            yield MagicMock()
            yield MagicMock()

        with patch("apps.github.models.user.User.objects") as mock_user_objects:
            mock_user_objects.filter.return_value.order_by.return_value = _async_users_iter()

            mentees = await mock_module_node.mock_mentees()
            assert len(mentees) == 2
            mock_module_node.menteemodule_set.select_related.assert_called_once_with(
                "mentee__github_user"
            )
            mock_user_objects.filter.assert_called_once_with(
                id__in=["github_user_id_1", "github_user_id_2"]
            )
            mock_user_objects.filter.return_value.order_by.assert_called_once_with("login")

    @pytest.mark.asyncio
    async def test_module_node_issue_mentees(self, mock_module_node):
        """Test the issue_mentees resolver."""
        with (
            patch("apps.mentorship.models.task.Task.objects") as mock_task_objects,
            patch("apps.github.models.user.User.objects") as mock_user_objects,
        ):
            mock_task_filter_related = (
                mock_task_objects.filter.return_value.select_related.return_value
            )

            async def _async_iter():
                yield "assignee_id_1"

            mock_task_filter_related.values_list.return_value.distinct.return_value = _async_iter()

            async def _async_users_iter():
                yield MagicMock()

            mock_user_objects.filter.return_value.order_by.return_value = _async_users_iter()

            mentees = await mock_module_node.mock_issue_mentees(
                issue_id=GlobalID("IssueNode", "123")
            )
            assert len(mentees) == 1
            mock_module_node.issues.filter.assert_called_once_with(pk=123)
            mock_task_objects.filter.assert_called_once_with(
                module=mock_module_node, issue_id__in=["issue_id_1"], assignee__isnull=False
            )
            mock_user_objects.filter.assert_called_once_with(id__in=["assignee_id_1"])
            mock_user_objects.filter.return_value.order_by.assert_called_once_with("login")

    @pytest.mark.asyncio
    async def test_module_node_issue_mentees_no_issue(self, mock_module_node):
        """Test issue_mentees when no issue is found."""

        async def _empty_values_iter():
            if False:
                yield

        mock_module_node.issues.filter.return_value.values_list.return_value = _empty_values_iter()
        mentees = await mock_module_node.mock_issue_mentees(issue_id=GlobalID("IssueNode", "123"))
        assert mentees == []

    @pytest.mark.asyncio
    async def test_module_node_project_name(self, mock_module_node):
        """Test the project_name resolver."""
        assert await mock_module_node.mock_project_name() == "Test Project"

    @pytest.mark.asyncio
    async def test_module_node_project_name_no_project(self):
        """Test project_name when no project is associated."""
        mock = FakeModuleNode()
        mock.project = None
        assert await mock.mock_project_name() is None

    @pytest.mark.asyncio
    async def test_module_node_issues_with_label(self, mock_module_node):
        """Test the issues resolver with a label filter."""

        async def _empty_task_iter():
            if False:
                yield

        async def _issues_iter():
            yield MagicMock()

        mock_qs = MagicMock()
        mock_qs.select_related = MagicMock(return_value=mock_qs)
        mock_qs.prefetch_related = MagicMock(return_value=mock_qs)
        mock_qs.filter = MagicMock(return_value=mock_qs)
        order_by_result = MagicMock()
        order_by_result.__getitem__.return_value = _issues_iter()
        mock_qs.order_by = MagicMock(return_value=order_by_result)
        mock_module_node.issues = mock_qs

        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_objects.filter.return_value.order_by.return_value.values.return_value = (
                _empty_task_iter()
            )
            issues_list = await mock_module_node.mock_issues(label="bug")
        assert len(issues_list) == 1
        mock_module_node.issues.select_related.assert_called_once_with("repository", "author")
        mock_module_node.issues.select_related.return_value.prefetch_related.assert_called_once_with(
            "assignees", "labels", MERGED_PULL_REQUESTS_PREFETCH
        )
        mock_module_node.issues.select_related.return_value.prefetch_related.return_value.filter.assert_called_once_with(
            labels__name="bug"
        )

    @pytest.mark.asyncio
    async def test_module_node_issues_count(self, mock_module_node):
        """Test the issues_count resolver."""
        count = await mock_module_node.mock_issues_count()
        assert count == 5
        mock_module_node.issues.acount.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_module_node_issues_count_with_label(self, mock_module_node):
        """Test issues_count with a label filter."""
        mock_module_node.issues.filter.return_value.acount = AsyncMock(return_value=2)
        count = await mock_module_node.mock_issues_count(label="feature")
        assert count == 2
        mock_module_node.issues.filter.assert_called_once_with(labels__name="feature")

    @pytest.mark.asyncio
    async def test_module_node_available_labels(self, mock_module_node):
        """Test the available_labels resolver."""

        async def _labels_async_iter():
            yield "label1"
            yield "label2"

        with patch("apps.github.models.Label.objects") as mock_label_objects:
            label_chain = mock_label_objects.filter.return_value.values_list.return_value
            label_chain.distinct.return_value = _labels_async_iter()

            labels = await mock_module_node.mock_available_labels()
            assert labels == ["label1", "label2"]
            mock_label_objects.filter.assert_called_once_with(
                issue__mentorship_modules=mock_module_node
            )

    @pytest.mark.asyncio
    async def test_module_node_issue_by_id(self, mock_module_node):
        """Test the issue_by_id resolver."""
        issue = await mock_module_node.mock_issue_by_id(issue_id=GlobalID("IssueNode", "456"))
        assert issue is not None
        mock_module_node.issues.select_related.assert_called_once_with("repository", "author")
        mock_module_node.issues.select_related.return_value.prefetch_related.assert_called_once_with(
            "assignees", "labels", MERGED_PULL_REQUESTS_PREFETCH
        )
        mock_module_node_qs_related = mock_module_node.issues.select_related.return_value
        mock_module_node_qs_related.prefetch_related.return_value.filter.assert_called_once_with(
            pk=456
        )
        mock_node_related = mock_module_node.issues.select_related.return_value
        mock_node_related.prefetch_related.return_value.filter.return_value.afirst.assert_awaited_once()

    @pytest.mark.parametrize("selected_pk", [101, 102])
    @pytest.mark.asyncio
    async def test_issue_by_id_with_overlapping_numbers(self, mock_module_node, selected_pk):
        """Each repository's issue remains accessible when GitHub numbers overlap."""
        issues = {pk: MagicMock(pk=pk, number=42) for pk in (101, 102)}
        queryset = (
            mock_module_node.issues.select_related.return_value.prefetch_related.return_value
        )
        queryset.filter.side_effect = lambda **filters: MagicMock(
            afirst=AsyncMock(return_value=issues.get(filters["pk"]))
        )

        selected = await mock_module_node.mock_issue_by_id(
            issue_id=GlobalID("IssueNode", str(selected_pk))
        )

        assert selected is issues[selected_pk]

    @pytest.mark.asyncio
    async def test_module_node_interested_users(self, mock_module_node):
        """Test the interested_users resolver."""

        async def _async_values_iter():
            yield "issue_id_1"

        mock_module_node.issues.filter.return_value.values_list.return_value = _async_values_iter()

        with patch(
            "apps.mentorship.models.issue_user_interest.IssueUserInterest.objects"
        ) as mock_issue_user_interest_objects:
            mock_interest1 = MagicMock()
            mock_interest1.user = MagicMock(login="user1")
            mock_interest2 = MagicMock()
            mock_interest2.user = MagicMock(login="user2")
            mock_user_interests = mock_issue_user_interest_objects.select_related.return_value

            async def _interests_async_iter():
                yield mock_interest1
                yield mock_interest2

            mock_user_interests.filter.return_value.order_by.return_value = _interests_async_iter()

            users = await mock_module_node.mock_interested_users(
                issue_id=GlobalID("IssueNode", "789")
            )
            assert len(users) == 2
            assert users[0].login == "user1"
            assert users[1].login == "user2"
            mock_module_node.issues.filter.assert_called_once_with(pk=789)
            mock_issue_user_interest_objects.select_related.assert_called_once_with("user")
            mock_issue_user_interest_objects.select_related.return_value.filter.assert_called_once_with(
                module=mock_module_node, issue_id__in=["issue_id_1"]
            )

    @pytest.mark.asyncio
    async def test_module_node_interested_users_no_issue(self, mock_module_node):
        """Test interested_users when no issue is found."""

        async def _empty_async_iter():
            if False:
                yield

        mock_module_node.issues.filter.return_value.values_list.return_value = _empty_async_iter()
        users = await mock_module_node.mock_interested_users(issue_id=GlobalID("IssueNode", "789"))
        assert users == []

    @pytest.mark.asyncio
    async def test_module_node_task_deadline(self, mock_module_node):
        """Test task_deadline method."""
        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_order_by = mock_task_objects.filter.return_value.order_by.return_value
            mock_task_order_by.values_list.return_value.afirst = AsyncMock(
                return_value=datetime(2025, 10, 26, tzinfo=UTC)
            )

            deadline = await mock_module_node.mock_task_deadline(
                issue_id=GlobalID("IssueNode", "101")
            )
            assert deadline == datetime(2025, 10, 26, tzinfo=UTC)
            mock_task_objects.filter.assert_called_once_with(
                module=mock_module_node, issue_id=101, deadline_at__isnull=False
            )

    @pytest.mark.asyncio
    async def test_module_node_task_deadline_none(self, mock_module_node):
        """Test task_deadline when no deadline is found."""
        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_order_by = mock_task_objects.filter.return_value.order_by
            mock_task_order_by.return_value.values_list.return_value.afirst = AsyncMock(
                return_value=None
            )

            deadline = await mock_module_node.mock_task_deadline(
                issue_id=GlobalID("IssueNode", "101")
            )
            assert deadline is None

    @pytest.mark.asyncio
    async def test_module_node_task_deadline_with_bulk_load(self, mock_module_node):
        """Test task_deadline with pre-loaded mapping from bulk load."""
        expected_deadline = datetime(2025, 10, 26, tzinfo=UTC)

        info = MagicMock()
        info.context.task_deadlines_by_issue = {101: expected_deadline}

        deadline = await _call_module_resolver(
            mock_module_node, "task_deadline", info, issue_id=GlobalID("IssueNode", "101")
        )
        assert deadline == expected_deadline

    @pytest.mark.asyncio
    async def test_module_node_task_deadline_with_bulk_load_not_found(self, mock_module_node):
        """Test task_deadline with bulk load but issue not in mapping."""
        info = MagicMock()
        info.context.task_deadlines_by_issue = {102: datetime(2025, 10, 26, tzinfo=UTC)}

        deadline = await _call_module_resolver(
            mock_module_node, "task_deadline", info, issue_id=GlobalID("IssueNode", "101")
        )
        assert deadline is None

    @pytest.mark.asyncio
    async def test_module_node_task_assigned_at(self, mock_module_node):
        """Test task_assigned_at method."""
        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_order_by = mock_task_objects.filter.return_value.order_by
            mock_task_order_by.return_value.values_list.return_value.afirst = AsyncMock(
                return_value=datetime(2025, 9, 15, tzinfo=UTC)
            )

            assigned_at = await mock_module_node.mock_task_assigned_at(
                issue_id=GlobalID("IssueNode", "202")
            )
            assert assigned_at == datetime(2025, 9, 15, tzinfo=UTC)
            mock_task_objects.filter.assert_called_once_with(
                module=mock_module_node, issue_id=202, assigned_at__isnull=False
            )

    @pytest.mark.asyncio
    async def test_module_node_task_assigned_at_none(self, mock_module_node):
        """Test task_assigned_at when no assignment timestamp is found."""
        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_order_by = mock_task_objects.filter.return_value.order_by.return_value
            mock_task_order_by.values_list.return_value.afirst = AsyncMock(return_value=None)

            assigned_at = await mock_module_node.mock_task_assigned_at(
                issue_id=GlobalID("IssueNode", "202")
            )
            assert assigned_at is None

    @pytest.mark.asyncio
    async def test_module_node_task_assigned_at_with_bulk_load(self, mock_module_node):
        """Test task_assigned_at with pre-loaded mapping from bulk load."""
        expected_assigned_at = datetime(2025, 9, 15, tzinfo=UTC)

        info = MagicMock()
        info.context.task_assigned_at_by_issue = {202: expected_assigned_at}

        assigned_at = await _call_module_resolver(
            mock_module_node, "task_assigned_at", info, issue_id=GlobalID("IssueNode", "202")
        )
        assert assigned_at == expected_assigned_at

    @pytest.mark.asyncio
    async def test_module_node_task_assigned_at_with_bulk_load_not_found(self, mock_module_node):
        """Test task_assigned_at with bulk load but issue not in mapping."""
        info = MagicMock()
        info.context.task_assigned_at_by_issue = {203: datetime(2025, 9, 15, tzinfo=UTC)}

        assigned_at = await _call_module_resolver(
            mock_module_node, "task_assigned_at", info, issue_id=GlobalID("IssueNode", "202")
        )
        assert assigned_at is None

    @pytest.mark.asyncio
    async def test_module_node_issues_invalid_limit(self, mock_module_node):
        """Test the issues resolver returns [] when limit is invalid."""

        async def _empty_task_iter():
            if False:
                yield

        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_objects.filter.return_value.order_by.return_value.values.return_value = (
                _empty_task_iter()
            )
            issues_list = await mock_module_node.mock_issues(limit=0)
        assert issues_list == []

    @pytest.mark.parametrize(
        ("offset", "expected_start"),
        [(-5, 0), (-1, 0), (0, 0), (3, 3)],
    )
    @pytest.mark.asyncio
    async def test_module_node_issues_offset(self, mock_module_node, offset, expected_start):
        """Test the issues resolver clamps a negative offset to zero before slicing."""

        async def _empty_task_iter():
            if False:
                yield

        async def _issues_iter():
            yield MagicMock()

        mock_qs = mock_module_node.issues.select_related.return_value.prefetch_related.return_value
        ordered = mock_qs.order_by.return_value
        ordered.__getitem__.return_value = _issues_iter()

        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_objects.filter.return_value.order_by.return_value.values.return_value = (
                _empty_task_iter()
            )
            issues_list = await mock_module_node.mock_issues(limit=10, offset=offset)

        assert len(issues_list) == 1
        ordered.__getitem__.assert_called_once_with(slice(expected_start, expected_start + 10))

    @pytest.mark.asyncio
    async def test_module_node_issues_no_label(self, mock_module_node):
        """Test the issues resolver without label filter."""

        async def _empty_task_iter():
            if False:
                yield

        async def _issues_iter():
            yield MagicMock()

        mock_qs = mock_module_node.issues.select_related.return_value.prefetch_related.return_value
        mock_qs.order_by.return_value.__getitem__.return_value = _issues_iter()

        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_objects.filter.return_value.order_by.return_value.values.return_value = (
                _empty_task_iter()
            )
            issues_list = await mock_module_node.mock_issues()
        assert len(issues_list) == 1
        mock_qs.filter.assert_not_called()

    @pytest.mark.asyncio
    async def test_module_node_issues_label_all(self, mock_module_node):
        """Test the issues resolver with label='all' does not filter."""

        async def _empty_task_iter():
            if False:
                yield

        async def _issues_iter():
            yield MagicMock()

        mock_qs = mock_module_node.issues.select_related.return_value.prefetch_related.return_value
        mock_qs.order_by.return_value.__getitem__.return_value = _issues_iter()

        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_objects.filter.return_value.order_by.return_value.values.return_value = (
                _empty_task_iter()
            )
            issues_list = await mock_module_node.mock_issues(label="all")
        assert len(issues_list) == 1

    @pytest.mark.asyncio
    async def test_module_node_issues_bulk_load_with_duplicates(self, mock_module_node):
        """Test issues resolver properly handles duplicate deadlines during bulk load."""

        async def _deadline_async_iter():
            for row in [
                {"issue_id": 101, "deadline_at": datetime(2025, 10, 26, tzinfo=UTC)},
                {
                    "issue_id": 101,
                    "deadline_at": datetime(2025, 10, 27, tzinfo=UTC),
                },
                {"issue_id": 102, "deadline_at": datetime(2025, 10, 28, tzinfo=UTC)},
            ]:
                yield row

        async def _assigned_async_iter():
            for row in [
                {"issue_id": 101, "assigned_at": datetime(2025, 9, 15, tzinfo=UTC)},
                {
                    "issue_id": 101,
                    "assigned_at": datetime(2025, 9, 16, tzinfo=UTC),
                },
                {"issue_id": 102, "assigned_at": datetime(2025, 9, 17, tzinfo=UTC)},
            ]:
                yield row

        async def _issues_iter():
            yield MagicMock(number=101)
            yield MagicMock(number=102)

        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_qs = (
                mock_module_node.issues.select_related.return_value.prefetch_related.return_value
            )
            mock_qs.order_by.return_value.__getitem__.return_value = _issues_iter()

            filter_mock = mock_task_objects.filter
            filter_mock.side_effect = [
                MagicMock(
                    order_by=MagicMock(
                        return_value=MagicMock(
                            values=MagicMock(return_value=_deadline_async_iter())
                        )
                    )
                ),
                MagicMock(
                    order_by=MagicMock(
                        return_value=MagicMock(
                            values=MagicMock(return_value=_assigned_async_iter())
                        )
                    )
                ),
            ]

            info = MagicMock()
            info.context.request.auser = AsyncMock(return_value=MagicMock())
            info.context.task_deadlines_by_issue = {}
            info.context.task_assigned_at_by_issue = {}

            issues_list = await _call_module_resolver(
                mock_module_node, "issues", info, limit=20, offset=0, label=None
            )
            assert len(issues_list) == 2

            assert info.context.task_deadlines_by_issue[101] == datetime(2025, 10, 26, tzinfo=UTC)
            assert info.context.task_deadlines_by_issue[102] == datetime(2025, 10, 28, tzinfo=UTC)
            assert info.context.task_assigned_at_by_issue[101] == datetime(2025, 9, 15, tzinfo=UTC)
            assert info.context.task_assigned_at_by_issue[102] == datetime(2025, 9, 17, tzinfo=UTC)

    @pytest.mark.asyncio
    async def test_module_node_recent_pull_requests(self, mock_module_node):
        """Test the recent_pull_requests resolver."""

        async def _async_values_iter():
            yield 1
            yield 2

        async def _pr_async_iter():
            yield MagicMock()
            yield MagicMock()

        with patch(
            "apps.mentorship.api.internal.nodes.module.PullRequest.objects"
        ) as mock_pr_objects:
            pr_chain = mock_pr_objects.filter.return_value.select_related.return_value
            pr_chain.distinct.return_value.order_by.return_value.__getitem__.return_value = (
                _pr_async_iter()
            )
            mock_module_node.issues.values_list.return_value = _async_values_iter()
            result = await _call_module_resolver(mock_module_node, "recent_pull_requests", limit=5)
            assert len(result) == 2

    @pytest.mark.asyncio
    async def test_module_node_recent_pull_requests_invalid_limit(self, mock_module_node):
        """Test recent_pull_requests returns [] with invalid limit."""
        result = await _call_module_resolver(mock_module_node, "recent_pull_requests", limit=0)
        assert result == []

    @pytest.mark.asyncio
    async def test_module_node_issues_unauthorized(self, mock_module_node):
        """Test issues resolver returns empty list for unauthorized user."""
        info = MagicMock()
        info.context.request.user = MagicMock()
        info.context.request.auser = AsyncMock(return_value=info.context.request.user)
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None

        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False

        result = await _call_module_resolver(
            mock_module_node, "issues", info, limit=20, offset=0, label=None
        )
        assert result == []
        mock_module_node.program.has_admin.assert_called_once_with(info.context.request.user)
        mock_module_node.has_mentor.assert_called_once_with(info.context.request.user)

    @pytest.mark.asyncio
    async def test_module_node_issue_by_id_unauthorized(self, mock_module_node):
        """Test issue_by_id resolver returns None for unauthorized user."""
        info = MagicMock()
        info.context.request.user = MagicMock()
        info.context.request.auser = AsyncMock(return_value=info.context.request.user)
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None

        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False

        result = await _call_module_resolver(
            mock_module_node, "issue_by_id", info, issue_id=GlobalID("IssueNode", "456")
        )
        assert result is None
        mock_module_node.program.has_admin.assert_called_once_with(info.context.request.user)
        mock_module_node.has_mentor.assert_called_once_with(info.context.request.user)


class TestModuleNodeInput:
    def test_create_update_input_defaults(self):
        create_input = CreateModuleInput(
            name="Test",
            description="Desc",
            ended_at=datetime.now(UTC),
            experience_level=ExperienceLevelEnum.BEGINNER,
            program_key="key",
            project_name="Project",
            project_id="id",
            started_at=datetime.now(UTC),
        )
        assert create_input.domains == []
        assert create_input.labels == []
        assert create_input.tags == []

        update_input = UpdateModuleInput(
            key="test-key",
            program_key="key",
            name="Test",
            description="Desc",
            ended_at=datetime.now(UTC),
            experience_level=ExperienceLevelEnum.BEGINNER,
            project_id="id",
            project_name="Project",
            started_at=datetime.now(UTC),
        )
        assert update_input.domains == []
        assert update_input.labels == []
        assert update_input.tags == []


class TestModuleNodeMenteeAccess:
    """Tests for mentee-specific access in ModuleNode resolvers."""

    @pytest.mark.asyncio
    async def test_issues_mentee_sees_only_assigned_issues(self):
        """Mentee can only see issues assigned to them."""
        m = FakeModuleNode()
        m.program.has_admin.return_value = False
        m.has_mentor.return_value = False
        m.has_mentee.return_value = True

        github_user = MagicMock()
        user = MagicMock()
        user.github_user = github_user

        info = MagicMock()
        info.context.request.auser = AsyncMock(return_value=user)
        info.context.task_deadlines_by_issue = {}
        info.context.task_assigned_at_by_issue = {}

        async def _empty_iter():
            if False:
                yield

        with patch("apps.mentorship.models.task.Task.objects") as mock_task:
            mock_task.objects.filter.return_value.order_by.return_value.values.return_value = (
                _empty_iter()
            )
            result = await _call_module_resolver(m, "issues", info, limit=20, offset=0, label=None)

        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_issues_mentee_no_github_user_returns_empty(self):
        """Mentee with no github_user gets empty list."""
        m = FakeModuleNode()
        m.program.has_admin.return_value = False
        m.has_mentor.return_value = False
        m.has_mentee.return_value = True

        user = MagicMock()
        user.github_user = None

        info = MagicMock()
        info.context.request.auser = AsyncMock(return_value=user)
        info.context.task_deadlines_by_issue = {}
        info.context.task_assigned_at_by_issue = {}

        async def _empty_iter():
            if False:
                yield

        with patch("apps.mentorship.models.task.Task.objects") as mock_task:
            mock_task.objects.filter.return_value.order_by.return_value.values.return_value = (
                _empty_iter()
            )
            result = await _call_module_resolver(m, "issues", info, limit=20, offset=0, label=None)

        assert result == []

    @pytest.mark.asyncio
    async def test_issue_by_id_mentee_sees_only_assigned(self):
        """Mentee can only see issue_by_id when assigned to that issue."""
        m = FakeModuleNode()
        m.program.has_admin.return_value = False
        m.has_mentor.return_value = False
        m.has_mentee.return_value = True

        github_user = MagicMock()
        user = MagicMock()
        user.github_user = github_user

        info = MagicMock()
        info.context.request.auser = AsyncMock(return_value=user)
        info.context.current_module = m

        mock_issue = MagicMock()
        mock_qs = m.issues.select_related.return_value.prefetch_related.return_value
        mock_qs.filter.return_value.filter.return_value.afirst = AsyncMock(return_value=mock_issue)

        result = await _call_module_resolver(
            m, "issue_by_id", info, issue_id=GlobalID("IssueNode", "42")
        )

        mock_qs.filter.assert_called_once_with(pk=42)
        mock_qs.filter.return_value.filter.assert_called_once_with(assignees=github_user)
        assert result is not None

    @pytest.mark.asyncio
    async def test_issue_by_id_mentee_no_github_user_returns_none(self):
        """Mentee with no github_user gets None from issue_by_id."""
        m = FakeModuleNode()
        m.program.has_admin.return_value = False
        m.has_mentor.return_value = False
        m.has_mentee.return_value = True

        user = MagicMock()
        user.github_user = None

        info = MagicMock()
        info.context.request.auser = AsyncMock(return_value=user)
        info.context.current_module = m

        result = await _call_module_resolver(
            m, "issue_by_id", info, issue_id=GlobalID("IssueNode", "42")
        )

        assert result is None
