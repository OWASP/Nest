from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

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


def _call_module_resolver(instance: object, name: str, *args: object, **kwargs: object) -> object:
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

    def mock_mentors(self):
        return _call_module_resolver(self, "mentors")

    def mock_mentees(self):
        return _call_module_resolver(self, "mentees")

    def mock_issue_mentees(self, issue_id: GlobalID):
        info = MagicMock()
        return _call_module_resolver(self, "issue_mentees", info, issue_id=issue_id)

    def mock_project_name(self):
        return _call_module_resolver(self, "project_name")

    def mock_issues(self, limit: int = 20, offset: int = 0, label: str | None = None):
        info = MagicMock()
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None
        return _call_module_resolver(self, "issues", info, limit=limit, offset=offset, label=label)

    def mock_issues_count(self, label: str | None = None):
        info = MagicMock()
        info.context.request.user = MagicMock()
        return _call_module_resolver(self, "issues_count", info, label=label)

    def mock_available_labels(self):
        return _call_module_resolver(self, "available_labels")

    def mock_issue_by_id(self, issue_id: GlobalID):
        info = MagicMock()
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None
        return _call_module_resolver(self, "issue_by_id", info, issue_id=issue_id)

    def mock_interested_users(self, issue_id: GlobalID):
        info = MagicMock()
        return _call_module_resolver(self, "interested_users", info, issue_id=issue_id)

    def mock_task_deadline(self, issue_id: GlobalID):
        info = MagicMock()
        info.context.task_deadlines_by_issue = None
        return _call_module_resolver(self, "task_deadline", info, issue_id=issue_id)

    def mock_task_assigned_at(self, issue_id: GlobalID):
        info = MagicMock()
        info.context.task_assigned_at_by_issue = None
        return _call_module_resolver(self, "task_assigned_at", info, issue_id=issue_id)


@pytest.fixture
def mock_module_node():
    """Fixture for a mock ModuleNode instance."""
    m = FakeModuleNode()
    mentor1 = MagicMock()
    mentor2 = MagicMock()

    m.mentors.order_by.return_value = [mentor1, mentor2]
    m.menteemodule_set.select_related.return_value.filter.return_value.values_list.return_value = [
        "github_user_id_1",
        "github_user_id_2",
    ]
    m.issues.filter.return_value.values_list.return_value = ["issue_id_1"]
    mocked_query_prefetch = m.issues.select_related.return_value.prefetch_related.return_value
    mocked_query_prefetch.filter.return_value.order_by.return_value = [MagicMock()]
    m.issues.count.return_value = 5
    mocked_query_prefetch = m.issues.select_related.return_value.prefetch_related.return_value
    mocked_query_prefetch.filter.return_value.first.return_value = MagicMock()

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
    def test_module_node_mentors(self, mock_module_node):
        """Test the mentors resolver."""
        mentors = mock_module_node.mock_mentors()
        assert len(mentors) == 2
        mock_module_node.mentors.order_by.assert_called_once_with("github_user__login")

    def test_module_node_mentees(self, mock_module_node):
        """Test the mentees resolver."""
        with patch("apps.github.models.user.User.objects") as mock_user_objects:
            mock_user_objects.filter.return_value.order_by.return_value = [
                MagicMock(),
                MagicMock(),
            ]

            mentees = mock_module_node.mock_mentees()
            assert len(mentees) == 2
            mock_module_node.menteemodule_set.select_related.assert_called_once_with(
                "mentee__github_user"
            )
            mock_user_objects.filter.assert_called_once_with(
                id__in=["github_user_id_1", "github_user_id_2"]
            )
            mock_user_objects.filter.return_value.order_by.assert_called_once_with("login")

    def test_module_node_issue_mentees(self, mock_module_node):
        """Test the issue_mentees resolver."""
        with (
            patch("apps.mentorship.models.task.Task.objects") as mock_task_objects,
            patch("apps.github.models.user.User.objects") as mock_user_objects,
        ):
            mock_task_filter_related = (
                mock_task_objects.filter.return_value.select_related.return_value
            )
            mock_task_filter_related.values_list.return_value.distinct.return_value = [
                "assignee_id_1"
            ]
            mock_user_objects.filter.return_value.order_by.return_value = [MagicMock()]

            mentees = mock_module_node.mock_issue_mentees(issue_id=GlobalID("IssueNode", "123"))
            assert len(mentees) == 1
            mock_module_node.issues.filter.assert_called_once_with(pk=123)
            mock_task_objects.filter.assert_called_once_with(
                module=mock_module_node, issue_id__in=["issue_id_1"], assignee__isnull=False
            )
            mock_user_objects.filter.assert_called_once_with(id__in=["assignee_id_1"])
            mock_user_objects.filter.return_value.order_by.assert_called_once_with("login")

    def test_module_node_issue_mentees_no_issue(self, mock_module_node):
        """Test issue_mentees when no issue is found."""
        mock_module_node.issues.filter.return_value.values_list.return_value = []
        mentees = mock_module_node.mock_issue_mentees(issue_id=GlobalID("IssueNode", "123"))
        assert mentees == []

    def test_module_node_project_name(self, mock_module_node):
        """Test the project_name resolver."""
        assert mock_module_node.mock_project_name() == "Test Project"

    def test_module_node_project_name_no_project(self):
        """Test project_name when no project is associated."""
        mock = FakeModuleNode()
        mock.project = None
        assert mock.mock_project_name() is None

    def test_module_node_issues_with_label(self, mock_module_node):
        """Test the issues resolver with a label filter."""
        with patch("apps.mentorship.models.task.Task.objects"):
            issues_list = mock_module_node.mock_issues(label="bug")
        assert len(issues_list) == 1
        mock_module_node_qs_related = mock_module_node.issues.select_related.return_value
        mock_module_node_qs_related.prefetch_related.return_value.filter.assert_called_once_with(
            labels__name="bug"
        )

    def test_module_node_issues_count(self, mock_module_node):
        """Test the issues_count resolver."""
        count = mock_module_node.mock_issues_count()
        assert count == 5
        mock_module_node.issues.count.assert_called_once()

    def test_module_node_issues_count_with_label(self, mock_module_node):
        """Test issues_count with a label filter."""
        mock_module_node.issues.filter.return_value.count.return_value = 2
        count = mock_module_node.mock_issues_count(label="feature")
        assert count == 2
        mock_module_node.issues.filter.assert_called_once_with(labels__name="feature")

    def test_module_node_available_labels(self, mock_module_node):
        """Test the available_labels resolver."""
        with patch("apps.github.models.Label.objects") as mock_label_objects:
            label_chain = mock_label_objects.filter.return_value.values_list.return_value
            label_chain.distinct.return_value = [
                "label1",
                "label2",
            ]

            labels = mock_module_node.mock_available_labels()
            assert labels == ["label1", "label2"]
            mock_label_objects.filter.assert_called_once_with(
                issue__mentorship_modules=mock_module_node
            )

    def test_module_node_issue_by_id(self, mock_module_node):
        """Test the issue_by_id resolver."""
        issue = mock_module_node.mock_issue_by_id(issue_id=GlobalID("IssueNode", "456"))
        assert issue is not None
        assert issue.current_module is mock_module_node
        mock_module_node.issues.select_related.assert_called_once_with("repository", "author")
        mock_module_node.issues.select_related.return_value.prefetch_related.assert_called_once_with(
            "assignees", "labels", MERGED_PULL_REQUESTS_PREFETCH
        )
        mock_module_node_qs_related = mock_module_node.issues.select_related.return_value
        mock_module_node_qs_related.prefetch_related.return_value.filter.assert_called_once_with(
            pk=456
        )
        mock_node_related = mock_module_node.issues.select_related.return_value
        mock_node_related.prefetch_related.return_value.filter.return_value.first.assert_called_once()

    @pytest.mark.parametrize("selected_pk", [101, 102])
    def test_issue_by_id_with_overlapping_numbers(self, mock_module_node, selected_pk):
        """Each repository's issue remains accessible when GitHub numbers overlap."""
        issues = {pk: MagicMock(pk=pk, number=42) for pk in (101, 102)}
        queryset = (
            mock_module_node.issues.select_related.return_value.prefetch_related.return_value
        )
        queryset.filter.side_effect = lambda **filters: MagicMock(
            first=lambda: issues.get(filters["pk"])
        )

        selected = mock_module_node.mock_issue_by_id(
            issue_id=GlobalID("IssueNode", str(selected_pk))
        )

        assert selected is issues[selected_pk]

    def test_module_node_interested_users(self, mock_module_node):
        """Test the interested_users resolver."""
        with patch(
            "apps.mentorship.models.issue_user_interest.IssueUserInterest.objects"
        ) as mock_issue_user_interest_objects:
            mock_interest1 = MagicMock()
            mock_interest1.user = MagicMock(login="user1")
            mock_interest2 = MagicMock()
            mock_interest2.user = MagicMock(login="user2")
            mock_user_interests = mock_issue_user_interest_objects.select_related.return_value
            mock_user_interests.filter.return_value.order_by.return_value = [
                mock_interest1,
                mock_interest2,
            ]

            users = mock_module_node.mock_interested_users(issue_id=GlobalID("IssueNode", "789"))
            assert len(users) == 2
            assert users[0].login == "user1"
            assert users[1].login == "user2"
            mock_module_node.issues.filter.assert_called_once_with(pk=789)
            mock_issue_user_interest_objects.select_related.assert_called_once_with("user")
            mock_issue_user_interest_objects.select_related.return_value.filter.assert_called_once_with(
                module=mock_module_node, issue_id__in=["issue_id_1"]
            )

    def test_module_node_interested_users_no_issue(self, mock_module_node):
        """Test interested_users when no issue is found."""
        mock_module_node.issues.filter.return_value.values_list.return_value = []
        users = mock_module_node.mock_interested_users(issue_id=GlobalID("IssueNode", "789"))
        assert users == []

    def test_module_node_task_deadline(self, mock_module_node):
        """Test task_deadline method."""
        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_order_by = mock_task_objects.filter.return_value.order_by.return_value
            mock_task_order_by.values_list.return_value.first.return_value = datetime(
                2025, 10, 26, tzinfo=UTC
            )

            deadline = mock_module_node.mock_task_deadline(issue_id=GlobalID("IssueNode", "101"))
            assert deadline == datetime(2025, 10, 26, tzinfo=UTC)
            mock_task_objects.filter.assert_called_once_with(
                module=mock_module_node, issue_id=101, deadline_at__isnull=False
            )

    def test_module_node_task_deadline_none(self, mock_module_node):
        """Test task_deadline when no deadline is found."""
        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_order_by = mock_task_objects.filter.return_value.order_by
            mock_task_order_by.return_value.values_list.return_value.first.return_value = None

            deadline = mock_module_node.mock_task_deadline(issue_id=GlobalID("IssueNode", "101"))
            assert deadline is None

    def test_module_node_task_deadline_with_bulk_load(self, mock_module_node):
        """Test task_deadline with pre-loaded mapping from bulk load."""
        expected_deadline = datetime(2025, 10, 26, tzinfo=UTC)

        info = MagicMock()
        info.context.current_module = mock_module_node
        info.context.task_deadlines_by_issue = {101: expected_deadline}

        deadline = _call_module_resolver(
            mock_module_node, "task_deadline", info, issue_id=GlobalID("IssueNode", "101")
        )
        assert deadline == expected_deadline

    def test_module_node_task_deadline_with_bulk_load_not_found(self, mock_module_node):
        """Test task_deadline with bulk load but issue not in mapping."""
        info = MagicMock()
        info.context.current_module = mock_module_node
        info.context.task_deadlines_by_issue = {102: datetime(2025, 10, 26, tzinfo=UTC)}

        deadline = _call_module_resolver(
            mock_module_node, "task_deadline", info, issue_id=GlobalID("IssueNode", "101")
        )
        assert deadline is None

    def test_module_node_task_assigned_at(self, mock_module_node):
        """Test task_assigned_at method."""
        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_order_by = mock_task_objects.filter.return_value.order_by
            mock_task_order_by.return_value.values_list.return_value.first.return_value = datetime(
                2025, 9, 15, tzinfo=UTC
            )

            assigned_at = mock_module_node.mock_task_assigned_at(
                issue_id=GlobalID("IssueNode", "202")
            )
            assert assigned_at == datetime(2025, 9, 15, tzinfo=UTC)
            mock_task_objects.filter.assert_called_once_with(
                module=mock_module_node, issue_id=202, assigned_at__isnull=False
            )

    def test_module_node_task_assigned_at_none(self, mock_module_node):
        """Test task_assigned_at when no assignment timestamp is found."""
        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_task_order_by = mock_task_objects.filter.return_value.order_by.return_value
            mock_task_order_by.values_list.return_value.first.return_value = None

            assigned_at = mock_module_node.mock_task_assigned_at(
                issue_id=GlobalID("IssueNode", "202")
            )
            assert assigned_at is None

    def test_module_node_task_assigned_at_with_bulk_load(self, mock_module_node):
        """Test task_assigned_at with pre-loaded mapping from bulk load."""
        expected_assigned_at = datetime(2025, 9, 15, tzinfo=UTC)

        info = MagicMock()
        info.context.current_module = mock_module_node
        info.context.task_assigned_at_by_issue = {202: expected_assigned_at}

        assigned_at = _call_module_resolver(
            mock_module_node, "task_assigned_at", info, issue_id=GlobalID("IssueNode", "202")
        )
        assert assigned_at == expected_assigned_at

    def test_module_node_task_assigned_at_with_bulk_load_not_found(self, mock_module_node):
        """Test task_assigned_at with bulk load but issue not in mapping."""
        info = MagicMock()
        info.context.current_module = mock_module_node
        info.context.task_assigned_at_by_issue = {203: datetime(2025, 9, 15, tzinfo=UTC)}

        assigned_at = _call_module_resolver(
            mock_module_node, "task_assigned_at", info, issue_id=GlobalID("IssueNode", "202")
        )
        assert assigned_at is None

    def test_module_node_issues_invalid_limit(self, mock_module_node):
        """Test the issues resolver returns [] when limit is invalid."""
        with patch("apps.mentorship.models.task.Task.objects"):
            issues_list = mock_module_node.mock_issues(limit=0)
        assert issues_list == []

    @pytest.mark.parametrize(
        ("offset", "expected_start"),
        [(-5, 0), (-1, 0), (0, 0), (3, 3)],
    )
    def test_module_node_issues_offset(self, mock_module_node, offset, expected_start):
        """Test the issues resolver clamps a negative offset to zero before slicing."""
        mock_qs = mock_module_node.issues.select_related.return_value.prefetch_related.return_value
        ordered = mock_qs.order_by.return_value
        ordered.__getitem__.return_value = [MagicMock()]

        with patch("apps.mentorship.models.task.Task.objects"):
            issues_list = mock_module_node.mock_issues(limit=10, offset=offset)

        assert len(issues_list) == 1
        ordered.__getitem__.assert_called_once_with(slice(expected_start, expected_start + 10))

    def test_module_node_issues_no_label(self, mock_module_node):
        """Test the issues resolver without label filter."""
        mock_qs = mock_module_node.issues.select_related.return_value.prefetch_related.return_value
        mock_qs.order_by.return_value.__getitem__.return_value = [MagicMock()]

        with patch("apps.mentorship.models.task.Task.objects"):
            issues_list = mock_module_node.mock_issues()
        assert len(issues_list) == 1
        assert issues_list[0].current_module is mock_module_node
        mock_qs.filter.assert_not_called()

    def test_module_node_issues_label_all(self, mock_module_node):
        """Test the issues resolver with label='all' does not filter."""
        mock_qs = mock_module_node.issues.select_related.return_value.prefetch_related.return_value
        mock_qs.order_by.return_value.__getitem__.return_value = [MagicMock()]

        with patch("apps.mentorship.models.task.Task.objects"):
            issues_list = mock_module_node.mock_issues(label="all")
        assert len(issues_list) == 1

    def test_module_node_issues_bulk_load_with_duplicates(self, mock_module_node):
        """Test issues resolver properly handles duplicate deadlines during bulk load."""
        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            deadline_data = [
                {"issue_id": 101, "deadline_at": datetime(2025, 10, 26, tzinfo=UTC)},
                {
                    "issue_id": 101,
                    "deadline_at": datetime(2025, 10, 27, tzinfo=UTC),
                },
                {"issue_id": 102, "deadline_at": datetime(2025, 10, 28, tzinfo=UTC)},
            ]
            assigned_data = [
                {"issue_id": 101, "assigned_at": datetime(2025, 9, 15, tzinfo=UTC)},
                {
                    "issue_id": 101,
                    "assigned_at": datetime(2025, 9, 16, tzinfo=UTC),
                },
                {"issue_id": 102, "assigned_at": datetime(2025, 9, 17, tzinfo=UTC)},
            ]

            mock_task_objects.filter.return_value.order_by.return_value.values.return_value = (
                deadline_data
            )

            mock_qs = (
                mock_module_node.issues.select_related.return_value.prefetch_related.return_value
            )
            mock_qs.order_by.return_value.__getitem__.return_value = [
                MagicMock(number=101),
                MagicMock(number=102),
            ]

            filter_mock = mock_task_objects.filter
            filter_mock.side_effect = [
                MagicMock(
                    order_by=MagicMock(
                        return_value=MagicMock(values=MagicMock(return_value=deadline_data))
                    )
                ),
                MagicMock(
                    order_by=MagicMock(
                        return_value=MagicMock(values=MagicMock(return_value=assigned_data))
                    )
                ),
            ]

            info = MagicMock()
            info.context.task_deadlines_by_issue = {}
            info.context.task_assigned_at_by_issue = {}

            issues_list = _call_module_resolver(
                mock_module_node, "issues", info, limit=20, offset=0, label=None
            )
            assert len(issues_list) == 2

            assert info.context.task_deadlines_by_issue[101] == datetime(2025, 10, 26, tzinfo=UTC)
            assert info.context.task_deadlines_by_issue[102] == datetime(2025, 10, 28, tzinfo=UTC)
            assert info.context.task_assigned_at_by_issue[101] == datetime(2025, 9, 15, tzinfo=UTC)
            assert info.context.task_assigned_at_by_issue[102] == datetime(2025, 9, 17, tzinfo=UTC)

    def test_module_node_recent_pull_requests(self, mock_module_node):
        """Test the recent_pull_requests resolver."""
        with patch(
            "apps.mentorship.api.internal.nodes.module.PullRequest.objects"
        ) as mock_pr_objects:
            pr_chain = mock_pr_objects.filter.return_value.select_related.return_value
            pr_chain.distinct.return_value.order_by.return_value.__getitem__.return_value = [
                MagicMock(),
                MagicMock(),
            ]
            mock_module_node.issues.values_list.return_value = [1, 2]
            result = _call_module_resolver(mock_module_node, "recent_pull_requests", limit=5)
            assert len(result) == 2

    def test_module_node_recent_pull_requests_invalid_limit(self, mock_module_node):
        """Test recent_pull_requests returns [] with invalid limit."""
        result = _call_module_resolver(mock_module_node, "recent_pull_requests", limit=0)
        assert result == []

    def test_module_node_issues_unauthorized(self, mock_module_node):
        """Test issues resolver returns empty list for unauthorized user."""
        info = MagicMock()
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None
        info.context.request.user = MagicMock()

        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False

        result = _call_module_resolver(
            mock_module_node, "issues", info, limit=20, offset=0, label=None
        )
        assert result == []
        mock_module_node.program.has_admin.assert_called_once_with(info.context.request.user)
        mock_module_node.has_mentor.assert_called_once_with(info.context.request.user)

    def test_module_node_issue_by_id_unauthorized(self, mock_module_node):
        """Test issue_by_id resolver returns None for unauthorized user."""
        info = MagicMock()
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None
        info.context.request.user = MagicMock()

        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False

        result = _call_module_resolver(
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

    def test_issues_mentee_sees_only_assigned_issues(self):
        """Mentee can only see issues assigned to them."""
        m = FakeModuleNode()
        m.program.has_admin.return_value = False
        m.has_mentor.return_value = False
        m.has_mentee.return_value = True

        github_user = MagicMock()
        user = MagicMock()
        user.github_user = github_user

        info = MagicMock()
        info.context.request.user = user
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None

        mock_qs = m.issues.select_related.return_value.prefetch_related.return_value
        mock_filtered = mock_qs.filter.return_value
        mock_filtered.order_by.return_value.__getitem__.return_value = [MagicMock()]

        with patch("apps.mentorship.models.task.Task.objects"):
            result = _call_module_resolver(m, "issues", info, limit=20, offset=0, label=None)

        mock_qs.filter.assert_called_once_with(assignees=github_user)
        assert isinstance(result, list)
        assert len(result) == 1

    def test_issues_mentee_no_github_user_returns_empty(self):
        """Mentee with no github_user gets empty list."""
        m = FakeModuleNode()
        m.program.has_admin.return_value = False
        m.has_mentor.return_value = False
        m.has_mentee.return_value = True

        user = MagicMock()
        user.github_user = None

        info = MagicMock()
        info.context.request.user = user
        info.context.task_deadlines_by_issue = None
        info.context.task_assigned_at_by_issue = None

        with patch("apps.mentorship.models.task.Task.objects"):
            result = _call_module_resolver(m, "issues", info, limit=20, offset=0, label=None)

        assert result == []

    def test_issue_by_id_mentee_sees_only_assigned(self):
        """Mentee can only see issue_by_id when assigned to that issue."""
        m = FakeModuleNode()
        m.program.has_admin.return_value = False
        m.has_mentor.return_value = False
        m.has_mentee.return_value = True

        github_user = MagicMock()
        user = MagicMock()
        user.github_user = github_user

        info = MagicMock()
        info.context.request.user = user

        mock_qs = m.issues.select_related.return_value.prefetch_related.return_value
        mock_qs.filter.return_value.filter.return_value.first.return_value = MagicMock()

        result = _call_module_resolver(
            m, "issue_by_id", info, issue_id=GlobalID("IssueNode", "42")
        )

        mock_qs.filter.assert_called_once_with(pk=42)
        mock_qs.filter.return_value.filter.assert_called_once_with(assignees=github_user)
        assert result is not None

    def test_issue_by_id_mentee_no_github_user_returns_none(self):
        """Mentee with no github_user gets None from issue_by_id."""
        m = FakeModuleNode()
        m.program.has_admin.return_value = False
        m.has_mentor.return_value = False
        m.has_mentee.return_value = True

        user = MagicMock()
        user.github_user = None

        info = MagicMock()
        info.context.request.user = user

        result = _call_module_resolver(
            m, "issue_by_id", info, issue_id=GlobalID("IssueNode", "42")
        )

        assert result is None


class TestModuleNodeSubResolverAuthorization:
    """Tests for authorization and context scoping on ModuleNode sub-resolvers."""

    @pytest.mark.parametrize("has_mentee", [True, False])
    def test_interested_users_denied_for_unauthorized_and_mentee(
        self, mock_module_node, has_mentee
    ):
        """Only program admins and module mentors may view interested_users."""
        info = MagicMock()
        info.context.request.user = MagicMock()
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False
        mock_module_node.has_mentee.return_value = has_mentee

        result = _call_module_resolver(
            mock_module_node, "interested_users", info, issue_id=GlobalID("IssueNode", "10")
        )

        assert result == []
        mock_module_node.issues.filter.assert_not_called()

    def test_interested_users_allowed_for_program_admin(self, mock_module_node):
        """Program admins can view interested_users even if not a module mentor."""
        info = MagicMock()
        info.context.request.user = MagicMock()
        mock_module_node.program.has_admin.return_value = True
        mock_module_node.has_mentor.return_value = False

        with patch(
            "apps.mentorship.models.issue_user_interest.IssueUserInterest.objects"
        ) as mock_interest_objects:
            interest = MagicMock(user=MagicMock(login="applicant1"))
            mock_interests = mock_interest_objects.select_related.return_value
            mock_interests.filter.return_value.order_by.return_value = [interest]
            result = _call_module_resolver(
                mock_module_node, "interested_users", info, issue_id=GlobalID("IssueNode", "10")
            )

        assert result == [interest.user]

    def test_interested_users_allowed_for_mentor_only(self, mock_module_node):
        """Module mentors can view interested_users even when not a program admin."""
        info = MagicMock()
        info.context.request.user = MagicMock()
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = True
        mock_module_node.has_mentee.return_value = False

        with patch(
            "apps.mentorship.models.issue_user_interest.IssueUserInterest.objects"
        ) as mock_interest_objects:
            interest = MagicMock(user=MagicMock(login="applicant1"))
            mock_interests = mock_interest_objects.select_related.return_value
            mock_interests.filter.return_value.order_by.return_value = [interest]
            result = _call_module_resolver(
                mock_module_node, "interested_users", info, issue_id=GlobalID("IssueNode", "10")
            )

        assert result == [interest.user]

    def test_issue_mentees_allowed_for_mentor_only(self, mock_module_node):
        """Module mentors can view issue_mentees even when not a program admin."""
        info = MagicMock()
        info.context.request.user = MagicMock()
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = True
        mock_module_node.has_mentee.return_value = False

        with (
            patch("apps.mentorship.models.task.Task.objects") as mock_task_objects,
            patch("apps.github.models.user.User.objects") as mock_user_objects,
        ):
            mock_task_filter = mock_task_objects.filter.return_value.select_related.return_value
            mock_task_filter.values_list.return_value.distinct.return_value = ["assignee_id_1"]
            mock_user_objects.filter.return_value.order_by.return_value = [MagicMock()]

            result = _call_module_resolver(
                mock_module_node, "issue_mentees", info, issue_id=GlobalID("IssueNode", "123")
            )

        assert len(result) == 1
        mock_module_node.issues.filter.assert_called_once_with(pk=123)

    @pytest.mark.parametrize(
        ("field_name", "expected"),
        [
            ("task_deadline", datetime(2025, 10, 26, tzinfo=UTC)),
            ("task_assigned_at", datetime(2025, 9, 15, tzinfo=UTC)),
        ],
    )
    def test_task_timestamps_allowed_for_mentor_only(self, mock_module_node, field_name, expected):
        """Module mentors can read task timestamps even when not a program admin."""
        info = MagicMock()
        info.context.request.user = MagicMock()
        info.context.current_module = mock_module_node
        info.context.task_deadlines_by_issue = {101: datetime(2025, 10, 26, tzinfo=UTC)}
        info.context.task_assigned_at_by_issue = {101: datetime(2025, 9, 15, tzinfo=UTC)}
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = True
        mock_module_node.has_mentee.return_value = False

        result = _call_module_resolver(
            mock_module_node, field_name, info, issue_id=GlobalID("IssueNode", "101")
        )

        assert result == expected

    def test_issue_mentees_unauthorized_returns_empty(self, mock_module_node):
        """Unauthorized callers receive [] from issue_mentees."""
        info = MagicMock()
        info.context.request.user = MagicMock()
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False
        mock_module_node.has_mentee.return_value = False

        result = _call_module_resolver(
            mock_module_node, "issue_mentees", info, issue_id=GlobalID("IssueNode", "123")
        )

        assert result == []
        mock_module_node.issues.filter.assert_not_called()

    def test_issue_mentees_mentee_scoped_to_assigned_issues(self, mock_module_node):
        """Mentees can only inspect issue_mentees for issues assigned to them."""
        github_user = MagicMock()
        user = MagicMock(github_user=github_user)
        info = MagicMock()
        info.context.request.user = user
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False
        mock_module_node.has_mentee.return_value = True

        with (
            patch("apps.mentorship.models.task.Task.objects") as mock_task_objects,
            patch("apps.github.models.user.User.objects") as mock_user_objects,
        ):
            mock_task_filter = mock_task_objects.filter.return_value.select_related.return_value
            mock_task_filter.values_list.return_value.distinct.return_value = ["assignee_id_1"]
            mock_user_objects.filter.return_value.order_by.return_value = [MagicMock()]

            result = _call_module_resolver(
                mock_module_node, "issue_mentees", info, issue_id=GlobalID("IssueNode", "123")
            )

        assert len(result) == 1
        mock_module_node.issues.filter.assert_called_once_with(pk=123, assignees=github_user)

    def test_issue_mentees_mentee_without_github_user_returns_empty(self, mock_module_node):
        """Mentees without a linked github_user receive [] from issue_mentees."""
        info = MagicMock()
        info.context.request.user = MagicMock(github_user=None)
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False
        mock_module_node.has_mentee.return_value = True

        result = _call_module_resolver(
            mock_module_node, "issue_mentees", info, issue_id=GlobalID("IssueNode", "123")
        )

        assert result == []
        mock_module_node.issues.filter.assert_not_called()

    @pytest.mark.parametrize("field_name", ["task_deadline", "task_assigned_at"])
    def test_task_timestamps_unauthorized_returns_none_even_with_context_cache(
        self, mock_module_node, field_name
    ):
        """Unauthorized callers receive None even when context cache is populated."""
        info = MagicMock()
        info.context.request.user = MagicMock()
        info.context.current_module = mock_module_node
        info.context.task_deadlines_by_issue = {101: datetime(2025, 10, 26, tzinfo=UTC)}
        info.context.task_assigned_at_by_issue = {101: datetime(2025, 9, 15, tzinfo=UTC)}
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False
        mock_module_node.has_mentee.return_value = False

        result = _call_module_resolver(
            mock_module_node, field_name, info, issue_id=GlobalID("IssueNode", "101")
        )

        assert result is None

    @pytest.mark.parametrize("field_name", ["task_deadline", "task_assigned_at"])
    def test_task_timestamps_mentee_denied_for_unassigned_issue(
        self, mock_module_node, field_name
    ):
        """Mentees cannot query task_deadline or task_assigned_at for unassigned issues."""
        github_user = MagicMock()
        info = MagicMock()
        info.context.request.user = MagicMock(github_user=github_user)
        info.context.current_module = mock_module_node
        info.context.task_deadlines_by_issue = {101: datetime(2025, 10, 26, tzinfo=UTC)}
        info.context.task_assigned_at_by_issue = {101: datetime(2025, 9, 15, tzinfo=UTC)}
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False
        mock_module_node.has_mentee.return_value = True
        mock_module_node.issues.filter.return_value.exists.return_value = False

        result = _call_module_resolver(
            mock_module_node, field_name, info, issue_id=GlobalID("IssueNode", "101")
        )

        assert result is None
        mock_module_node.issues.filter.assert_called_once_with(pk=101, assignees=github_user)

    @pytest.mark.parametrize(
        ("field_name", "expected"),
        [
            ("task_deadline", datetime(2025, 10, 26, tzinfo=UTC)),
            ("task_assigned_at", datetime(2025, 9, 15, tzinfo=UTC)),
        ],
    )
    def test_task_timestamps_mentee_allowed_for_assigned_issue(
        self, mock_module_node, field_name, expected
    ):
        """Mentees assigned to an issue can read its task timestamp."""
        github_user = MagicMock()
        info = MagicMock()
        info.context.request.user = MagicMock(github_user=github_user)
        info.context.current_module = mock_module_node
        info.context.task_deadlines_by_issue = {101: datetime(2025, 10, 26, tzinfo=UTC)}
        info.context.task_assigned_at_by_issue = {101: datetime(2025, 9, 15, tzinfo=UTC)}
        mock_module_node.program.has_admin.return_value = False
        mock_module_node.has_mentor.return_value = False
        mock_module_node.has_mentee.return_value = True
        mock_module_node.issues.filter.return_value.exists.return_value = True

        result = _call_module_resolver(
            mock_module_node, field_name, info, issue_id=GlobalID("IssueNode", "101")
        )

        assert result == expected
        mock_module_node.issues.filter.assert_called_once_with(pk=101, assignees=github_user)

    @pytest.mark.parametrize(
        ("field_name", "context_attr", "db_field"),
        [
            ("task_deadline", "task_deadlines_by_issue", "deadline_at"),
            ("task_assigned_at", "task_assigned_at_by_issue", "assigned_at"),
        ],
    )
    def test_task_timestamps_ignore_cache_from_other_module(
        self, mock_module_node, field_name, context_attr, db_field
    ):
        """Cached mappings from another module must not be reused across modules."""
        stale_dt = datetime(2025, 1, 1, tzinfo=UTC)
        actual_dt = datetime(2025, 11, 2, tzinfo=UTC)
        other_module = FakeModuleNode()
        other_module.id = strawberry.ID("2")
        mock_module_node.program.has_admin.return_value = True
        mock_module_node.has_mentor.return_value = False

        info = MagicMock()
        info.context.current_module = other_module
        setattr(info.context, context_attr, {101: stale_dt})

        with patch("apps.mentorship.models.task.Task.objects") as mock_task_objects:
            mock_order_by = mock_task_objects.filter.return_value.order_by.return_value
            mock_order_by.values_list.return_value.first.return_value = actual_dt
            result = _call_module_resolver(
                mock_module_node, field_name, info, issue_id=GlobalID("IssueNode", "101")
            )

        assert result == actual_dt
        mock_task_objects.filter.assert_called_once_with(
            module=mock_module_node, issue_id=101, **{f"{db_field}__isnull": False}
        )

    def test_issue_by_id_clears_stale_context_cache_for_different_module(self, mock_module_node):
        """issue_by_id resets cached task maps when switching current_module."""
        other_module = FakeModuleNode()
        other_module.id = strawberry.ID("2")
        mock_module_node.program.has_admin.return_value = True
        mock_module_node.has_mentor.return_value = False

        info = MagicMock()
        info.context.current_module = other_module
        info.context.task_deadlines_by_issue = {101: datetime(2025, 1, 1, tzinfo=UTC)}
        info.context.task_assigned_at_by_issue = {101: datetime(2025, 1, 1, tzinfo=UTC)}

        _call_module_resolver(
            mock_module_node, "issue_by_id", info, issue_id=GlobalID("IssueNode", "42")
        )

        assert info.context.current_module is mock_module_node
        assert info.context.task_deadlines_by_issue is None
        assert info.context.task_assigned_at_by_issue is None
