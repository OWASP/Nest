from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
import strawberry
from django.db.models import OuterRef, Q

from apps.github.models import User as GithubUser
from apps.mentorship.api.internal.nodes.mentee import MenteeNode
from apps.mentorship.api.internal.queries import mentorship
from apps.mentorship.api.internal.queries.mentorship import (
    MenteeIssueDeadlineCategory,
    MenteeIssuePage,
    MenteeIssueStatus,
    MentorshipQuery,
)
from apps.mentorship.models import Mentee, Module, Program, Task


@pytest.fixture
def api_mentorship_queries() -> MentorshipQuery:
    """Pytest fixture to return an instance of the query resolver class."""
    return MentorshipQuery()


@pytest.fixture
def mock_info() -> MagicMock:
    """Return a mock strawberry.Info object with an authenticated user."""
    mock_github_user = MagicMock(spec=GithubUser, id=1, login="testuser")
    mock_user = MagicMock(id=1)
    mock_user.github_user = mock_github_user
    mock_user.is_authenticated = True
    mock_request = MagicMock()
    mock_request.user = mock_user
    info = MagicMock(spec=strawberry.Info)
    info.context.request = mock_request
    return info


@pytest.fixture
def mock_anonymous_info() -> MagicMock:
    """Return a mock strawberry.Info object with an anonymous user."""
    mock_user = MagicMock(id=None)
    mock_user.is_authenticated = False
    mock_user.github_user = None
    mock_request = MagicMock()
    mock_request.user = mock_user
    info = MagicMock(spec=strawberry.Info)
    info.context.request = mock_request
    return info


def build_mock_module(*, is_accessible: bool = True) -> MagicMock:
    """Create a mock Module with an attached Program of the given accessibility."""
    mock_program = MagicMock(spec=Program)
    mock_program.is_accessible_by.return_value = is_accessible
    return MagicMock(spec=Module, id=1, program=mock_program)


class TestIsAdmin:
    @pytest.mark.parametrize("is_member", [True, False])
    @patch("apps.mentorship.api.internal.queries.mentorship.ProgramAdmin.objects.filter")
    def test_program_membership(self, mock_filter, is_member, api_mentorship_queries):
        mock_filter.return_value.exists.return_value = is_member

        assert api_mentorship_queries.is_admin(login=" invited-admin ") is is_member
        mock_filter.assert_called_once_with(admin__github_user__login="invited-admin")

    @patch("apps.mentorship.api.internal.queries.mentorship.ProgramAdmin.objects.filter")
    def test_blank_login(self, mock_filter, api_mentorship_queries):
        assert not api_mentorship_queries.is_admin(login="  ")
        mock_filter.assert_not_called()


class TestIsMentor:
    """Tests for the is_mentor query."""

    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.get")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentor.objects.filter")
    def test_is_mentor_true(
        self,
        mock_mentor_filter: MagicMock,
        mock_github_user_get: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test that is_mentor returns True when the user is a mentor."""
        mock_github_user_get.return_value = MagicMock(spec=GithubUser)
        mock_mentor_filter.return_value.exists.return_value = True

        is_mentor = api_mentorship_queries.is_mentor
        result = is_mentor(login="testuser")

        assert result
        mock_github_user_get.assert_called_once_with(login="testuser")
        mock_mentor_filter.assert_called_once()
        mock_mentor_filter.return_value.exists.assert_called_once()

    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.get")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentor.objects.filter")
    def test_is_mentor_false_not_mentor(
        self,
        mock_mentor_filter: MagicMock,
        mock_github_user_get: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test that is_mentor returns False when the user is not a mentor."""
        mock_github_user_get.return_value = MagicMock(spec=GithubUser)
        mock_mentor_filter.return_value.exists.return_value = False

        is_mentor = api_mentorship_queries.is_mentor
        result = is_mentor(login="testuser")

        assert not result
        mock_github_user_get.assert_called_once_with(login="testuser")
        mock_mentor_filter.assert_called_once()
        mock_mentor_filter.return_value.exists.assert_called_once()

    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.get")
    def test_is_mentor_false_no_github_user(
        self, mock_github_user_get: MagicMock, api_mentorship_queries
    ) -> None:
        """Test that is_mentor returns False when the GitHub user does not exist."""
        mock_github_user_get.side_effect = GithubUser.DoesNotExist

        is_mentor = api_mentorship_queries.is_mentor
        result = is_mentor(login="non_existent_user")

        assert not result
        mock_github_user_get.assert_called_once_with(login="non_existent_user")

    @pytest.mark.parametrize("login", ["", "   ", None])
    def test_is_mentor_false_empty_login(self, login: str | None, api_mentorship_queries) -> None:
        """Test that is_mentor returns False for empty or whitespace login."""
        is_mentor = api_mentorship_queries.is_mentor
        result = is_mentor(login=login)

        assert not result


class TestIsMentee:
    """Tests for the is_mentee query."""

    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.get")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.filter")
    def test_is_mentee_true(
        self,
        mock_mentee_filter: MagicMock,
        mock_github_user_get: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test that is_mentee returns True when the user is a mentee."""
        mock_github_user_get.return_value = MagicMock(spec=GithubUser)
        mock_mentee_filter.return_value.exists.return_value = True

        is_mentee = api_mentorship_queries.is_mentee
        result = is_mentee(login="testuser")

        assert result
        mock_github_user_get.assert_called_once_with(login="testuser")
        mock_mentee_filter.assert_called_once()
        mock_mentee_filter.return_value.exists.assert_called_once()

    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.get")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.filter")
    def test_is_mentee_false_not_mentee(
        self,
        mock_mentee_filter: MagicMock,
        mock_github_user_get: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test that is_mentee returns False when the user is not a mentee."""
        mock_github_user_get.return_value = MagicMock(spec=GithubUser)
        mock_mentee_filter.return_value.exists.return_value = False

        is_mentee = api_mentorship_queries.is_mentee
        result = is_mentee(login="testuser")

        assert not result
        mock_github_user_get.assert_called_once_with(login="testuser")
        mock_mentee_filter.assert_called_once()
        mock_mentee_filter.return_value.exists.assert_called_once()

    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.get")
    def test_is_mentee_false_no_github_user(
        self, mock_github_user_get: MagicMock, api_mentorship_queries
    ) -> None:
        """Test that is_mentee returns False when the GitHub user does not exist."""
        mock_github_user_get.side_effect = GithubUser.DoesNotExist

        is_mentee = api_mentorship_queries.is_mentee
        result = is_mentee(login="non_existent_user")

        assert not result
        mock_github_user_get.assert_called_once_with(login="non_existent_user")

    @pytest.mark.parametrize("login", ["", "   ", None])
    def test_is_mentee_false_empty_login(self, login: str | None, api_mentorship_queries) -> None:
        """Test that is_mentee returns False for empty or whitespace login."""
        is_mentee = api_mentorship_queries.is_mentee
        result = is_mentee(login=login)

        assert not result


class TestGetMenteeDetails:
    """Tests for the get_mentee_details query."""

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.MenteeModule.objects.filter")
    def test_get_mentee_details_success(
        self,
        mock_mentee_module_filter: MagicMock,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test successful retrieval of mentee details."""
        mock_module = build_mock_module()
        mock_module_only = mock_module_select_related.return_value.only
        mock_module_only.return_value.get.return_value = mock_module

        mock_github_user = MagicMock(spec=GithubUser)
        mock_github_user.login = "test_mentee"
        mock_github_user.name = "Test_Mentee"
        mock_github_user.avatar_url = "url"
        mock_github_user.bio = "bio"

        mock_github_user_only.return_value.get.return_value = mock_github_user

        mock_mentee = MagicMock(spec=Mentee)
        mock_mentee.id = 2
        mock_mentee.experience_level = "Mid"
        mock_mentee.domains = ["Web"]
        mock_mentee.tags = ["Python"]
        mock_mentee_only.return_value.get.return_value = mock_mentee

        mock_mentee_module_filter.return_value.exists.return_value = True

        get_mentee_details = api_mentorship_queries.get_mentee_details
        result = get_mentee_details(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="test_mentee",
        )

        assert isinstance(result, MenteeNode)
        assert result.login == "test_mentee"
        assert result.name == "Test_Mentee"
        assert result.experience_level == "Mid"
        assert "Python" in result.tags

        mock_module_select_related.assert_called_once_with("program")
        mock_module_only.assert_called_once_with("id", "program__id", "program__status")
        mock_module_only.return_value.get.assert_called_once_with(
            key="module", program__key="program"
        )
        mock_github_user_only.assert_called_once_with("login", "name", "avatar_url", "bio")
        mock_github_user_only.return_value.get.assert_called_once_with(login="test_mentee")
        mock_mentee_only.assert_called_once_with("id", "experience_level", "domains", "tags")
        mock_mentee_only.return_value.get.assert_called_once_with(github_user=mock_github_user)
        mock_mentee_module_filter.assert_called_once_with(mentee=mock_mentee, module=mock_module)
        mock_mentee_module_filter.return_value.exists.assert_called_once()

    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    def test_get_mentee_details_hidden_for_draft_program(
        self,
        mock_module_select_related: MagicMock,
        mock_github_user_only: MagicMock,
        mock_anonymous_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test that draft program mentee details are hidden from unauthorized users."""
        mock_module = build_mock_module(is_accessible=False)
        mock_module_select_related.return_value.only.return_value.get.return_value = mock_module

        result = api_mentorship_queries.get_mentee_details(
            info=mock_anonymous_info,
            program_key="draft-program",
            module_key="module",
            mentee_key="test_mentee",
        )

        assert result is None
        mock_module.program.is_accessible_by.assert_called_once_with(
            mock_anonymous_info.context.request.user
        )
        mock_github_user_only.assert_not_called()

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.MenteeModule.objects.filter")
    def test_get_mentee_details_allowed_for_draft_program_member(
        self,
        mock_mentee_module_filter: MagicMock,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test that authorized program members can view draft program mentee details."""
        mock_module = build_mock_module(is_accessible=True)
        mock_module_select_related.return_value.only.return_value.get.return_value = mock_module

        mock_github_user = MagicMock(
            spec=GithubUser, login="test_mentee", name="Test Mentee", avatar_url="url", bio="bio"
        )
        mock_github_user_only.return_value.get.return_value = mock_github_user

        mock_mentee = MagicMock(
            spec=Mentee, id=2, experience_level="Mid", domains=["Web"], tags=["Python"]
        )
        mock_mentee_only.return_value.get.return_value = mock_mentee
        mock_mentee_module_filter.return_value.exists.return_value = True

        result = api_mentorship_queries.get_mentee_details(
            info=mock_info,
            program_key="draft-program",
            module_key="module",
            mentee_key="test_mentee",
        )

        assert isinstance(result, MenteeNode)
        assert result.login == "test_mentee"
        mock_module.program.is_accessible_by.assert_called_once_with(
            mock_info.context.request.user
        )

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    def test_get_mentee_details_module_does_not_exist(
        self, mock_module_select_related: MagicMock, mock_info: MagicMock, api_mentorship_queries
    ) -> None:
        """Test when the module does not exist."""
        mock_module_select_related.return_value.only.return_value.get.side_effect = (
            Module.DoesNotExist
        )

        get_mentee_details = api_mentorship_queries.get_mentee_details
        result = get_mentee_details(
            info=mock_info,
            program_key="program",
            module_key="nonexistent",
            mentee_key="test_mentee",
        )
        assert result is None

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    def test_get_mentee_details_github_user_does_not_exist(
        self,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test when the GitHub user does not exist."""
        mock_module_select_related.return_value.only.return_value.get.return_value = (
            build_mock_module()
        )
        mock_github_user_only.return_value.get.side_effect = GithubUser.DoesNotExist

        get_mentee_details = api_mentorship_queries.get_mentee_details
        result = get_mentee_details(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="nonexistent",
        )
        assert result is None

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    def test_get_mentee_details_mentee_does_not_exist(
        self,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test when the mentee does not exist."""
        mock_module_select_related.return_value.only.return_value.get.return_value = (
            build_mock_module()
        )
        mock_github_user_only.return_value.get.return_value = MagicMock(
            spec=GithubUser, login="test_mentee"
        )
        mock_mentee_only.return_value.get.side_effect = Mentee.DoesNotExist

        get_mentee_details = api_mentorship_queries.get_mentee_details
        result = get_mentee_details(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="test_mentee",
        )
        assert result is None

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.MenteeModule.objects.filter")
    def test_get_mentee_details_not_enrolled(
        self,
        mock_mentee_module_filter: MagicMock,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test when the mentee is not enrolled in the module."""
        mock_module_select_related.return_value.only.return_value.get.return_value = (
            build_mock_module()
        )
        mock_github_user_only.return_value.get.return_value = MagicMock(
            spec=GithubUser, login="test_mentee"
        )
        mock_mentee_only.return_value.get.return_value = MagicMock(spec=Mentee, id=2)
        mock_mentee_module_filter.return_value.exists.return_value = False

        get_mentee_details = api_mentorship_queries.get_mentee_details
        result = get_mentee_details(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="test_mentee",
        )
        assert result is None


class TestGetMenteeModuleIssues:
    """Tests for the get_mentee_module_issues query."""

    @patch("apps.mentorship.api.internal.queries.mentorship.Prefetch")
    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.MenteeModule.objects.filter")
    def test_get_mentee_module_issues_success(
        self,
        mock_mentee_module_filter: MagicMock,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_prefetch: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test successful retrieval of mentee module issues."""
        mock_prefetch.return_value = MagicMock()
        mock_module = build_mock_module()
        mock_module_only = mock_module_select_related.return_value.only
        mock_module_only.return_value.get.return_value = mock_module

        mock_github_user = MagicMock(spec=GithubUser, id=1, login="test_mentee")
        mock_github_user_only.return_value.get.return_value = mock_github_user

        mock_mentee = MagicMock(spec=Mentee, id=2)
        mock_mentee_only.return_value.get.return_value = mock_mentee

        mock_mentee_module_filter.return_value.exists.return_value = True

        mock_issue1 = MagicMock(
            id=1, number=1, title="Issue 1", state="open", created_at="", url=""
        )
        mock_issue2 = MagicMock(
            id=2, number=2, title="Issue 2", state="closed", created_at="", url=""
        )

        mock_issues_qs = MagicMock()
        mock_issues_qs.__getitem__.return_value = [mock_issue1, mock_issue2]

        mock_module_filter = (
            mock_module.issues.filter.return_value.only.return_value.prefetch_related
        )
        mock_module_filter.return_value.order_by.return_value = mock_issues_qs

        get_mentee_module_issues = api_mentorship_queries.get_mentee_module_issues
        result = get_mentee_module_issues(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="test_mentee",
        )

        assert len(result) == 2
        assert result[0].title == "Issue 1"
        assert result[1].title == "Issue 2"

        mock_module_select_related.assert_called_once_with("program")
        mock_module_only.assert_called_once_with("id", "program__id", "program__status")
        mock_module_only.return_value.get.assert_called_once_with(
            key="module", program__key="program"
        )
        mock_github_user_only.return_value.get.assert_called_once_with(login="test_mentee")
        mock_mentee_only.assert_called_once_with("id")
        mock_mentee_only.return_value.get.assert_called_once_with(github_user=mock_github_user)
        mock_mentee_module_filter.assert_called_once_with(mentee=mock_mentee, module=mock_module)
        mock_mentee_module_filter.return_value.exists.assert_called_once()
        mock_module.issues.filter.assert_called_once_with(assignees=mock_github_user)
        mock_module_filter.return_value.order_by.assert_called_once_with("-created_at", "-pk")

    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    def test_get_mentee_module_issues_hidden_for_draft_program(
        self,
        mock_module_select_related: MagicMock,
        mock_github_user_only: MagicMock,
        mock_anonymous_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test that draft program mentee issues are hidden from unauthorized users."""
        mock_module = build_mock_module(is_accessible=False)
        mock_module_select_related.return_value.only.return_value.get.return_value = mock_module

        result = api_mentorship_queries.get_mentee_module_issues(
            info=mock_anonymous_info,
            program_key="draft-program",
            module_key="module",
            mentee_key="test_mentee",
        )

        assert result == []
        mock_module.program.is_accessible_by.assert_called_once_with(
            mock_anonymous_info.context.request.user
        )
        mock_github_user_only.assert_not_called()

    @patch("apps.mentorship.api.internal.queries.mentorship.Prefetch")
    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.MenteeModule.objects.filter")
    def test_get_mentee_module_issues_allowed_for_draft_program_member(
        self,
        mock_mentee_module_filter: MagicMock,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_prefetch: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test that authorized program members can view draft program mentee issues."""
        mock_prefetch.return_value = MagicMock()
        mock_module = build_mock_module(is_accessible=True)
        mock_module_select_related.return_value.only.return_value.get.return_value = mock_module

        mock_github_user = MagicMock(spec=GithubUser, id=1, login="test_mentee")
        mock_github_user_only.return_value.get.return_value = mock_github_user
        mock_mentee_only.return_value.get.return_value = MagicMock(spec=Mentee, id=2)
        mock_mentee_module_filter.return_value.exists.return_value = True

        mock_issue1 = MagicMock(
            id=1, number=1, title="Draft Issue", state="open", created_at="", url=""
        )
        mock_issues_qs = MagicMock()
        mock_issues_qs.__getitem__.return_value = [mock_issue1]
        mock_module_filter = (
            mock_module.issues.filter.return_value.only.return_value.prefetch_related
        )
        mock_module_filter.return_value.order_by.return_value = mock_issues_qs

        result = api_mentorship_queries.get_mentee_module_issues(
            info=mock_info,
            program_key="draft-program",
            module_key="module",
            mentee_key="test_mentee",
        )

        assert result == [mock_issue1]
        mock_module.program.is_accessible_by.assert_called_once_with(
            mock_info.context.request.user
        )

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    def test_get_mentee_module_issues_module_does_not_exist(
        self, mock_module_select_related: MagicMock, mock_info: MagicMock, api_mentorship_queries
    ) -> None:
        """Test when the module does not exist."""
        mock_module_select_related.return_value.only.return_value.get.side_effect = (
            Module.DoesNotExist
        )

        get_mentee_module_issues = api_mentorship_queries.get_mentee_module_issues
        result = get_mentee_module_issues(
            info=mock_info,
            program_key="program",
            module_key="nonexistent",
            mentee_key="test_mentee",
        )
        assert result == []

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    def test_get_mentee_module_issues_github_user_does_not_exist(
        self,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test when the GitHub user does not exist."""
        mock_module_select_related.return_value.only.return_value.get.return_value = (
            build_mock_module()
        )
        mock_github_user_only.return_value.get.side_effect = GithubUser.DoesNotExist

        get_mentee_module_issues = api_mentorship_queries.get_mentee_module_issues
        result = get_mentee_module_issues(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="nonexistent",
        )
        assert result == []

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    def test_get_mentee_module_issues_mentee_does_not_exist(
        self,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test when the mentee does not exist."""
        mock_module_select_related.return_value.only.return_value.get.return_value = (
            build_mock_module()
        )
        mock_github_user_only.return_value.get.return_value = MagicMock(
            spec=GithubUser, login="test_mentee"
        )
        mock_mentee_only.return_value.get.side_effect = Mentee.DoesNotExist

        get_mentee_module_issues = api_mentorship_queries.get_mentee_module_issues
        result = get_mentee_module_issues(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="nonexistent",
        )
        assert result == []

    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.MenteeModule.objects.filter")
    def test_get_mentee_module_issues_not_enrolled(
        self,
        mock_mentee_module_filter: MagicMock,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test when the mentee is not enrolled in the module."""
        mock_module_select_related.return_value.only.return_value.get.return_value = (
            build_mock_module()
        )
        mock_github_user_only.return_value.get.return_value = MagicMock(
            spec=GithubUser, login="test_mentee"
        )
        mock_mentee_only.return_value.get.return_value = MagicMock(spec=Mentee, id=2)
        mock_mentee_module_filter.return_value.exists.return_value = False

        get_mentee_module_issues = api_mentorship_queries.get_mentee_module_issues
        result = get_mentee_module_issues(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="nonexistent",
        )
        assert result == []

    @patch("apps.mentorship.api.internal.queries.mentorship.Prefetch")
    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.MenteeModule.objects.filter")
    def test_get_mentee_module_issues_pagination(
        self,
        mock_mentee_module_filter: MagicMock,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_prefetch: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """Test pagination for mentee module issues."""
        mock_prefetch.return_value = MagicMock()
        mock_module = build_mock_module()
        mock_module_select_related.return_value.only.return_value.get.return_value = mock_module

        mock_github_user = MagicMock(spec=GithubUser, id=1, login="test_mentee")
        mock_github_user_only.return_value.get.return_value = mock_github_user

        mock_mentee = MagicMock(spec=Mentee, id=2)
        mock_mentee_only.return_value.get.return_value = mock_mentee

        mock_mentee_module_filter.return_value.exists.return_value = True

        mock_issue2 = MagicMock(
            id=2, number=2, title="Issue 2", state="closed", created_at="", url=""
        )

        mock_issues_qs_slice = [mock_issue2]

        mock_issues_qs = MagicMock()
        mock_issues_qs.__getitem__.return_value = mock_issues_qs_slice

        mock_module_filter = (
            mock_module.issues.filter.return_value.only.return_value.prefetch_related
        )
        mock_module_filter.return_value.order_by.return_value = mock_issues_qs

        get_mentee_module_issues = api_mentorship_queries.get_mentee_module_issues
        result = get_mentee_module_issues(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="test_mentee",
            limit=1,
            offset=1,
        )

        assert len(result) == 1
        assert result[0].title == "Issue 2"

        mock_module.issues.filter.assert_called_once_with(assignees=mock_github_user)

    @patch("apps.mentorship.api.internal.queries.mentorship.Prefetch")
    @patch("apps.mentorship.api.internal.queries.mentorship.Module.objects.select_related")
    @patch("apps.mentorship.api.internal.queries.mentorship.GithubUser.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.Mentee.objects.only")
    @patch("apps.mentorship.api.internal.queries.mentorship.MenteeModule.objects.filter")
    def test_get_mentee_module_issues_pagination_out_of_range(
        self,
        mock_mentee_module_filter: MagicMock,
        mock_mentee_only: MagicMock,
        mock_github_user_only: MagicMock,
        mock_module_select_related: MagicMock,
        mock_prefetch: MagicMock,
        mock_info: MagicMock,
        api_mentorship_queries,
    ) -> None:
        """If offset is beyond available issues, expect an empty list (current behavior)."""
        mock_prefetch.return_value = MagicMock()
        mock_module = build_mock_module()
        mock_module_select_related.return_value.only.return_value.get.return_value = mock_module

        mock_github_user = MagicMock(spec=GithubUser, id=1, login="test_mentee")
        mock_github_user_only.return_value.get.return_value = mock_github_user

        mock_mentee = MagicMock(spec=Mentee, id=2)
        mock_mentee_only.return_value.get.return_value = mock_mentee

        mock_mentee_module_filter.return_value.exists.return_value = True

        mock_issues_qs = MagicMock()
        mock_issues_qs.__getitem__.return_value = []

        mock_module_filter = (
            mock_module.issues.filter.return_value.only.return_value.prefetch_related
        )
        mock_module_filter.return_value.order_by.return_value = mock_issues_qs

        get_mentee_module_issues = api_mentorship_queries.get_mentee_module_issues
        result = get_mentee_module_issues(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="test_mentee",
            limit=10,
            offset=1000,
        )

        assert result == []

    def test_get_mentee_module_issues_invalid_limit(
        self, mock_info: MagicMock, api_mentorship_queries
    ) -> None:
        """Test that invalid limit (0) returns empty list."""
        get_mentee_module_issues = api_mentorship_queries.get_mentee_module_issues
        result = get_mentee_module_issues(
            info=mock_info,
            program_key="program",
            module_key="module",
            mentee_key="test_mentee",
            limit=0,
        )
        assert result == []


class TestGetMenteeModuleIssuesPage:
    """Unit coverage for the paginated mentee assignment resolver."""

    @pytest.mark.parametrize("limit", [0, -1])
    def test_invalid_limit_skips_module_lookup(self, api_mentorship_queries, mock_info, limit):
        """Return an empty page for a nonpositive limit without looking up the module."""
        with patch.object(Module.objects, "select_related") as select_module:
            result = api_mentorship_queries.get_mentee_module_issues_page(
                mock_info, "program", "module", "mentee", limit=limit
            )

        assert result == MenteeIssuePage()
        select_module.assert_not_called()

    @pytest.mark.parametrize("missing", [True, False])
    def test_unavailable_module_returns_empty_page(
        self, api_mentorship_queries, mock_info, missing
    ):
        """Return no assignments or counts for missing or inaccessible modules."""
        module = build_mock_module(is_accessible=False)
        with patch.object(Module.objects, "select_related") as select_module:
            get_module = select_module.return_value.only.return_value.get
            get_module.return_value = module
            if missing:
                get_module.side_effect = Module.DoesNotExist
            result = api_mentorship_queries.get_mentee_module_issues_page(
                mock_info, "program", "module", "mentee"
            )

        assert result == MenteeIssuePage()
        module.issues.filter.assert_not_called()
        if not missing:
            module.program.is_accessible_by.assert_called_once_with(mock_info.context.request.user)

    @pytest.mark.parametrize(
        ("status", "deadline_category", "offset", "expected_slice", "matching_count"),
        [
            (None, None, 20, slice(20, 40), 51),
            (MenteeIssueStatus.OPEN, None, -5, slice(0, 20), 3),
            (
                MenteeIssueStatus.OPEN,
                MenteeIssueDeadlineCategory.OVERDUE,
                0,
                slice(0, 20),
                1,
            ),
        ],
    )
    def test_page_uses_filtered_rows_and_separate_counts(
        self,
        api_mentorship_queries,
        mock_info,
        status,
        deadline_category,
        offset,
        expected_slice,
        matching_count,
    ):
        """Keep full counts while filtering and ordering rows before slicing."""
        module = build_mock_module()
        github_user = GithubUser(pk=1)
        assignments = module.issues.filter.return_value
        assignments.aggregate.return_value = {
            "total_count": 51,
            "open_count": 3,
            "closed_count": 48,
        }
        matching = assignments.annotate.return_value
        page_query = matching
        if status:
            page_query = page_query.filter.return_value
        if deadline_category:
            page_query = page_query.filter.return_value

        page_query.count.return_value = 1
        deadline = datetime(2026, 12, 18, tzinfo=UTC)
        issue = MagicMock(profile_deadline=deadline)
        ordered = page_query.only.return_value.prefetch_related.return_value.order_by
        ordered.return_value.__getitem__.return_value = [issue]

        with (
            patch.object(mentorship, "_get_mentee_module", return_value=(module, github_user)),
            patch.object(Task.objects, "filter", return_value=Task.objects.none()) as task_filter,
            patch.object(
                mentorship.timezone, "now", return_value=datetime(2026, 12, 20, tzinfo=UTC)
            ),
        ):
            result = api_mentorship_queries.get_mentee_module_issues_page(
                mock_info,
                "program",
                "module",
                "mentee",
                offset=offset,
                status=status,
                deadline_category=deadline_category,
            )

        module.issues.filter.assert_called_once_with(assignees=github_user)
        task_filter.assert_called_once_with(
            issue_id=OuterRef("pk"), module=module, assignee=github_user
        )
        if status:
            matching.filter.assert_called_once_with(state="open")
        if deadline_category:
            matching.filter.return_value.filter.assert_called_once_with(
                Q(profile_deadline__lt=datetime(2026, 12, 20, tzinfo=UTC))
            )
            page_query.count.assert_called_once_with()
        else:
            page_query.count.assert_not_called()
        ordered.assert_called_once_with("-created_at", "-pk")
        ordered.return_value.__getitem__.assert_called_once_with(expected_slice)
        assert (result.total_count, result.open_count, result.closed_count) == (51, 3, 48)
        assert result.matching_count == matching_count
        assert len(result.items) == 1
        assert result.items[0].issue is issue
        assert result.items[0].task_deadline == deadline


@pytest.mark.parametrize(
    ("category", "expected"),
    [
        (
            MenteeIssueDeadlineCategory.OVERDUE,
            Q(profile_deadline__lt=datetime(2026, 12, 20, tzinfo=UTC)),
        ),
        (
            MenteeIssueDeadlineCategory.DUE_SOON,
            Q(
                profile_deadline__gte=datetime(2026, 12, 20, tzinfo=UTC),
                profile_deadline__lt=datetime(2026, 12, 28, tzinfo=UTC),
            ),
        ),
        (
            MenteeIssueDeadlineCategory.UPCOMING,
            Q(profile_deadline__gte=datetime(2026, 12, 28, tzinfo=UTC)),
        ),
        (MenteeIssueDeadlineCategory.NO_DEADLINE, Q(profile_deadline__isnull=True)),
    ],
)
def test_deadline_filter_uses_utc_calendar_days(category, expected):
    """Use UTC midnight even when the local date is already the next day."""
    local_now = datetime(2026, 12, 21, 2, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    with patch.object(mentorship.timezone, "now", return_value=local_now):
        assert mentorship._deadline_filter(category) == expected
