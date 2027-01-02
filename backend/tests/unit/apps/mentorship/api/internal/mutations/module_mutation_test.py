"""Tests for mentorship module mutations."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from django.db import IntegrityError
from django.utils import timezone
from strawberry.relay import GlobalID

from apps.mentorship.api.internal.graphql_errors import (
    MentorshipNotFoundError,
    MentorshipPermissionDeniedError,
    MentorshipValidationError,
)
from apps.mentorship.api.internal.mutations.module import (
    MAX_MODULE_NAME_LENGTH,
    ModuleMutation,
    _validate_module_dates,
    _validate_module_name,
    resolve_mentors_from_logins,
)
from apps.mentorship.models.module import Module
from apps.mentorship.models.task import Task


@pytest.fixture(autouse=True)
def _mock_transaction_atomic():
    """Disable transaction.atomic decorator for all tests."""
    with (
        patch("django.db.transaction.Atomic.__enter__", return_value=None),
        patch("django.db.transaction.Atomic.__exit__", return_value=False),
    ):
        yield


class TestResolveMentorsFromLogins:
    """Tests for resolve_mentors_from_logins."""

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    def test_resolve_mentors_success(self, mock_github_user, mock_mentor):
        """Test successful resolution of mentor logins."""
        mock_gh_user = MagicMock()
        mock_github_user.objects.get.return_value = mock_gh_user
        mock_mentor_obj1 = MagicMock()
        mock_mentor_obj2 = MagicMock()
        mock_mentor.objects.get_or_create.side_effect = [
            (mock_mentor_obj1, True),
            (mock_mentor_obj2, True),
        ]

        result = resolve_mentors_from_logins(["user1", "user2"])

        assert len(result) == 2
        assert mock_mentor_obj1 in result
        assert mock_mentor_obj2 in result
        assert mock_github_user.objects.get.call_count == 2

    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    def test_resolve_mentors_user_not_found(self, mock_github_user):
        """Test MentorshipValidationError when GitHub user not found."""
        mock_github_user.DoesNotExist = Exception
        mock_github_user.objects.get.side_effect = mock_github_user.DoesNotExist

        with pytest.raises(MentorshipValidationError) as exc_info:
            resolve_mentors_from_logins(["bad_user"])

        assert "GitHub user 'bad_user' not found" in str(exc_info.value)
        assert exc_info.value.extensions.get("code") == "VALIDATION_ERROR"
        assert exc_info.value.extensions.get("field") == "mentorLogins"

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    def test_resolve_mentors_empty_list(self, mock_github_user, mock_mentor):
        """Test with empty list returns empty set."""
        result = resolve_mentors_from_logins([])
        assert result == set()


class TestValidateModuleName:
    """Tests for _validate_module_name."""

    def test_max_length_matches_model_fields(self):
        """Ensure MAX_MODULE_NAME_LENGTH matches Module.name and Module.key max_length."""
        assert Module._meta.get_field("name").max_length == MAX_MODULE_NAME_LENGTH
        assert Module._meta.get_field("key").max_length == MAX_MODULE_NAME_LENGTH

    def test_valid_max_length_name(self):
        """Allow module names up to Module.name max_length characters."""
        max_len = Module._meta.get_field("name").max_length
        _validate_module_name("a" * max_len)

    def test_name_exceeding_max_length_raises_validation_error(self):
        """Raise MentorshipValidationError when module name exceeds Module.name max_length."""
        max_len = Module._meta.get_field("name").max_length
        with pytest.raises(
            MentorshipValidationError,
            match=rf"Module name must be {max_len} characters or less\.",
        ) as exc:
            _validate_module_name("a" * (max_len + 1))

        assert exc.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    def test_name_with_expanded_slug_exceeding_max_length_raises_validation_error(self):
        """Raise MentorshipValidationError when derived slug exceeds max_length."""
        max_key_len = Module._meta.get_field("key").max_length
        with pytest.raises(
            MentorshipValidationError,
            match=rf"Module name slug must be {max_key_len} characters or less\.",
        ) as exc:
            _validate_module_name("ﬀ" * (max_key_len // 2 + 1))

        assert exc.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}


class TestValidateModuleDates:
    """Tests for _validate_module_dates."""

    @pytest.mark.parametrize(
        ("started_at", "ended_at", "prog_start", "prog_end", "match", "expected_field"),
        [
            (
                None,
                datetime(2025, 6, 30, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
                "Both start and end dates are required",
                "startedAt",
            ),
            (
                datetime(2025, 1, 1, tzinfo=UTC),
                None,
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
                "Both start and end dates are required",
                "endedAt",
            ),
            (
                datetime(2025, 6, 30, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
                "End date must be after start date",
                "endedAt",
            ),
            (
                datetime(2025, 3, 1, tzinfo=UTC),
                datetime(2025, 3, 1, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
                "End date must be after start date",
                "endedAt",
            ),
            (
                datetime(2024, 12, 1, tzinfo=UTC),
                datetime(2025, 6, 30, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
                "Module start date cannot be before program start date",
                "startedAt",
            ),
            (
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2026, 1, 1, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
                "Module end date cannot be after program end date",
                "endedAt",
            ),
        ],
    )
    def test_invalid_dates(
        self, started_at, ended_at, prog_start, prog_end, match, expected_field
    ):
        """Test raises MentorshipValidationError for invalid date inputs."""
        with pytest.raises(MentorshipValidationError, match=match) as exc_info:
            _validate_module_dates(started_at, ended_at, prog_start, prog_end)

        assert exc_info.value.extensions.get("code") == "VALIDATION_ERROR"
        assert exc_info.value.extensions.get("field") == expected_field

    def test_valid_dates(self):
        """Test valid dates return normalized values."""
        result = _validate_module_dates(
            datetime(2025, 2, 1, tzinfo=UTC),
            datetime(2025, 6, 30, tzinfo=UTC),
            datetime(2025, 1, 1, tzinfo=UTC),
            datetime(2025, 12, 31, tzinfo=UTC),
        )
        assert result[0] == datetime(2025, 2, 1, tzinfo=UTC)
        assert result[1] == datetime(2025, 6, 30, tzinfo=UTC)

    def test_naive_dates_made_aware(self):
        """Test that naive dates are made timezone-aware."""
        result = _validate_module_dates(
            datetime(2025, 2, 1),  # noqa: DTZ001
            datetime(2025, 6, 30),  # noqa: DTZ001
            datetime(2025, 1, 1, tzinfo=UTC),
            datetime(2025, 12, 31, tzinfo=UTC),
        )

        assert not timezone.is_naive(result[0])
        assert not timezone.is_naive(result[1])


class TestModuleMutationCreateModule:
    """Tests for ModuleMutation.create_module."""

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    def _make_input_data(self, **overrides):
        defaults = {
            "program_key": "test-program",
            "project_id": "1",
            "name": "Test Module",
            "description": "Test",
            "experience_level": MagicMock(value="intermediate"),
            "started_at": datetime(2025, 3, 1, tzinfo=UTC),
            "ended_at": datetime(2025, 6, 30, tzinfo=UTC),
            "domains": [],
            "labels": [],
            "tags": [],
            "mentor_logins": None,
            "project_name": "Project",
        }
        defaults.update(overrides)
        name = defaults.pop("name")
        mock_input = MagicMock(**defaults)
        mock_input.name = name
        return mock_input

    @patch("apps.mentorship.api.internal.mutations.module.resolve_mentors_from_logins")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_success(
        self,
        mock_validate,
        mock_mentor,
        mock_program,
        mock_project,
        mock_module,
        mock_resolve,
    ):
        """Test successful module creation."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(mentor_logins=["mentor1"])

        mock_prog = MagicMock()
        mock_prog.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_prog.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_prog.experience_levels = []
        mock_program.objects.get.return_value = mock_prog

        mock_proj = MagicMock()
        mock_project.objects.get.return_value = mock_proj

        mock_creator = MagicMock()
        mock_mentor.objects.get.return_value = mock_creator
        mock_prog.has_admin.return_value = True

        mock_validate.return_value = (input_data.started_at, input_data.ended_at)

        mock_mod = MagicMock()
        mock_mod.experience_level = "intermediate"
        mock_module.objects.create.return_value = mock_mod

        mock_resolve.return_value = set()

        mutation = ModuleMutation()
        result = mutation.create_module(info, input_data)

        assert result == mock_mod
        mock_module.objects.create.assert_called_once()
        mock_mod.mentors.set.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_create_module_program_not_found(self, mock_program, mock_project):
        """Test MentorshipNotFoundError when program not found."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_program.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_project.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_program.objects.get.side_effect = mock_program.DoesNotExist

        mutation = ModuleMutation()
        with pytest.raises(MentorshipNotFoundError):
            mutation.create_module(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_create_module_project_not_found(self, mock_program, mock_project):
        """Test MentorshipNotFoundError with projectId field when project not found."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_program.objects.get.return_value = MagicMock()
        mock_project.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_project.objects.get.side_effect = mock_project.DoesNotExist

        mutation = ModuleMutation()
        with pytest.raises(MentorshipNotFoundError, match=r"Project with id .* not found") as exc:
            mutation.create_module(info, input_data)

        assert exc.value.extensions == {"code": "NOT_FOUND", "field": "projectId"}

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_create_module_invalid_project_id(self, mock_program, mock_project):
        """Test MentorshipValidationError with projectId field when project id is invalid."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(project_id="not-an-int")

        mock_program.objects.get.return_value = MagicMock()
        mock_project.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_project.objects.get.side_effect = ValueError("Field 'id' expected a number")

        mutation = ModuleMutation()
        with pytest.raises(
            MentorshipValidationError, match=r"Invalid project id 'not-an-int'\."
        ) as exc:
            mutation.create_module(info, input_data)

        assert exc.value.extensions == {"code": "VALIDATION_ERROR", "field": "projectId"}

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_create_module_name_too_long(self, mock_program, mock_project):
        """Test MentorshipValidationError with name field when module name exceeds max length."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="a" * (MAX_MODULE_NAME_LENGTH + 1))

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()

        mutation = ModuleMutation()
        with pytest.raises(
            MentorshipValidationError,
            match=rf"Module name must be {MAX_MODULE_NAME_LENGTH} characters or less\.",
        ) as exc:
            mutation.create_module(info, input_data)

        assert exc.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @pytest.mark.parametrize(
        ("db_error", "expected_exc", "expected_field"),
        [
            ("unique_module_key_in_program", MentorshipValidationError, "name"),
            ("some_other_constraint", IntegrityError, None),
        ],
    )
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_integrity_error(
        self,
        mock_validate,
        mock_program,
        mock_project,
        mock_module,
        db_error,
        expected_exc,
        expected_field,
    ):
        """Test IntegrityError handling during module creation."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_prog = MagicMock()
        mock_prog.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_prog.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_prog.has_admin.return_value = True
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_module.objects.create.side_effect = IntegrityError(db_error)

        mutation = ModuleMutation()
        with pytest.raises(expected_exc) as exc_info:
            mutation.create_module(info, input_data)

        if expected_field:
            assert exc_info.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    def test_create_module_not_admin(self, mock_mentor, mock_program, mock_project):
        """Test MentorshipPermissionDeniedError when user is not program admin."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_prog = MagicMock()
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()
        mock_creator = MagicMock()
        mock_mentor.objects.get.return_value = mock_creator
        mock_prog.has_admin.return_value = False

        mutation = ModuleMutation()
        with pytest.raises(MentorshipPermissionDeniedError):
            mutation.create_module(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.resolve_mentors_from_logins")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_adds_experience_level_to_program(
        self,
        mock_validate,
        mock_mentor,
        mock_program,
        mock_project,
        mock_module,
        mock_resolve,
    ):
        """Test that creating a module adds its experience level to the program if not present."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_prog = MagicMock()
        mock_prog.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_prog.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_prog.experience_levels = ["beginner"]
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()

        mock_creator = MagicMock()
        mock_mentor.objects.get.return_value = mock_creator
        mock_prog.admins.filter.return_value.exists.return_value = True

        mock_validate.return_value = (input_data.started_at, input_data.ended_at)

        mock_mod = MagicMock()
        mock_mod.experience_level = "advanced"
        mock_module.objects.create.return_value = mock_mod

        mock_resolve.return_value = set()

        mutation = ModuleMutation()
        mutation.create_module(info, input_data)

        assert "advanced" in mock_prog.experience_levels
        mock_prog.save.assert_called_once_with(update_fields=["experience_levels"])

    @patch("apps.mentorship.api.internal.mutations.module.resolve_mentors_from_logins")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_experience_level_already_in_program(
        self,
        mock_validate,
        mock_mentor,
        mock_program,
        mock_project,
        mock_module,
        mock_resolve,
    ):
        """Test creating a module when experience_level is already in program levels."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_prog = MagicMock()
        mock_prog.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_prog.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_prog.experience_levels = ["intermediate", "beginner"]
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()

        mock_creator = MagicMock()
        mock_mentor.objects.get.return_value = mock_creator
        mock_prog.admins.filter.return_value.exists.return_value = True

        mock_validate.return_value = (input_data.started_at, input_data.ended_at)

        mock_mod = MagicMock()
        mock_mod.experience_level = "intermediate"
        mock_module.objects.create.return_value = mock_mod

        mock_resolve.return_value = set()

        mutation = ModuleMutation()
        result = mutation.create_module(info, input_data)

        assert result == mock_mod
        mock_prog.save.assert_not_called()


class TestModuleMutationAssignIssue:
    """Tests for ModuleMutation.assign_issue_to_user."""

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    @patch("apps.mentorship.api.internal.mutations.module.IssueUserInterest")
    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_assign_issue_success(self, mock_module, mock_mentor, mock_gh_user, mock_interest):
        """Test successful issue assignment."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )

        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_gh = MagicMock()
        mock_gh_user.objects.filter.return_value.first.return_value = mock_gh

        mock_issue = MagicMock()
        mock_mod.issues.filter.return_value.first.return_value = mock_issue

        mutation = ModuleMutation()
        result = mutation.assign_issue_to_user(
            info,
            module_key="mod-1",
            program_key="prog-1",
            issue_id=GlobalID("IssueNode", "1"),
            user_login="testuser",
        )

        assert result == mock_mod
        mock_issue.assignees.add.assert_called_once_with(mock_gh)
        mock_interest.objects.filter.return_value.delete.assert_called_once()

    @pytest.mark.parametrize("selected_pk", [101, 102])
    @patch("apps.mentorship.api.internal.mutations.module.IssueUserInterest")
    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_assign_issue_with_overlapping_numbers(
        self, mock_module, mock_gh_user, mock_interest, selected_pk
    ):
        """Assignment affects only the selected issue when GitHub numbers overlap."""
        module = (
            mock_module.objects.select_related.return_value.filter.return_value.first.return_value
        )
        issues = {pk: MagicMock(pk=pk, number=42) for pk in (101, 102)}
        module.issues.filter.side_effect = lambda **filters: MagicMock(
            first=lambda: issues.get(filters["pk"])
        )
        assignee = mock_gh_user.objects.filter.return_value.first.return_value

        ModuleMutation().assign_issue_to_user(
            self._make_info(MagicMock()),
            module_key="mod-1",
            program_key="prog-1",
            issue_id=GlobalID("IssueNode", str(selected_pk)),
            user_login="testuser",
        )

        issues[selected_pk].assignees.add.assert_called_once_with(assignee)
        other_pk = 102 if selected_pk == 101 else 101
        issues[other_pk].assignees.add.assert_not_called()
        mock_interest.objects.filter.assert_called_once_with(
            module=module, issue_id=issues[selected_pk].id, user=assignee
        )

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_assign_issue_module_not_found(self, mock_module):
        """Test MentorshipNotFoundError when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            None
        )

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(MentorshipNotFoundError, match="Module not found"):
            mutation.assign_issue_to_user(
                info,
                module_key="bad",
                program_key="bad",
                issue_id=issue_id,
                user_login="testuser",
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_assign_issue_not_mentor(self, mock_module, mock_mentor):
        """Test MentorshipPermissionDeniedError when user is not a mentor."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mod.has_mentor.return_value = False

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(
            MentorshipPermissionDeniedError, match="Only mentors of this module can assign"
        ):
            mutation.assign_issue_to_user(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                user_login="testuser",
            )

    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_assign_issue_user_not_found(self, mock_module, mock_mentor, mock_gh):
        """Test MentorshipNotFoundError when assignee not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True
        mock_gh.objects.filter.return_value.first.return_value = None

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(MentorshipNotFoundError, match="Assignee not found"):
            mutation.assign_issue_to_user(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                user_login="testuser",
            )

    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_assign_issue_issue_not_found(self, mock_module, mock_mentor, mock_gh):
        """Test MentorshipNotFoundError when issue not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True
        mock_gh.objects.filter.return_value.first.return_value = MagicMock()
        mock_mod.issues.filter.return_value.first.return_value = None

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(MentorshipNotFoundError, match="Issue not found in this module"):
            mutation.assign_issue_to_user(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                user_login="testuser",
            )

    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_assign_issue_invalid_issue_id(self, mock_module, mock_gh):
        """Test MentorshipValidationError when issue_id is malformed."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mod.has_mentor.return_value = True
        mock_gh.objects.filter.return_value.first.return_value = MagicMock()

        mutation = ModuleMutation()
        issue_id = GlobalID("UserNode", "1")
        with pytest.raises(MentorshipValidationError, match="Invalid issue ID") as exc:
            mutation.assign_issue_to_user(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                user_login="testuser",
            )

        assert exc.value.extensions == {"code": "VALIDATION_ERROR", "field": "issueId"}


class TestModuleMutationUnassignIssue:
    """Tests for ModuleMutation.unassign_issue_from_user."""

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    @pytest.mark.parametrize("selected_pk", [101, 102])
    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_unassign_issue_success(self, mock_module, mock_mentor, mock_gh_user, selected_pk):
        """Unassign only the selected issue when GitHub numbers overlap."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True
        mock_gh = MagicMock()
        mock_gh_user.objects.filter.return_value.first.return_value = mock_gh
        issues = {pk: MagicMock(pk=pk, number=42) for pk in (101, 102)}
        mock_issue = issues[selected_pk]
        mock_mod.issues.filter.side_effect = lambda **filters: MagicMock(
            first=lambda: issues.get(filters["pk"])
        )

        mutation = ModuleMutation()
        result = mutation.unassign_issue_from_user(
            info,
            module_key="mod-1",
            program_key="prog-1",
            issue_id=GlobalID("IssueNode", str(selected_pk)),
            user_login="testuser",
        )

        assert result == mock_mod
        mock_issue.assignees.remove.assert_called_once_with(mock_gh)
        other_pk = 102 if selected_pk == 101 else 101
        issues[other_pk].assignees.remove.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_unassign_module_not_found(self, mock_module):
        """Test MentorshipNotFoundError when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            None
        )

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(MentorshipNotFoundError, match="Module not found"):
            mutation.unassign_issue_from_user(
                info,
                module_key="bad",
                program_key="bad",
                issue_id=issue_id,
                user_login="testuser",
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_unassign_not_mentor(self, mock_module, mock_mentor):
        """Test MentorshipPermissionDeniedError when user is not a mentor."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mod.has_mentor.return_value = False

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(MentorshipPermissionDeniedError):
            mutation.unassign_issue_from_user(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                user_login="testuser",
            )

    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_unassign_user_not_found(self, mock_module, mock_mentor, mock_gh):
        """Test MentorshipNotFoundError when user not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True
        mock_gh.objects.filter.return_value.first.return_value = None

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(MentorshipNotFoundError, match="Assignee not found"):
            mutation.unassign_issue_from_user(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                user_login="testuser",
            )

    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_unassign_issue_not_found(self, mock_module, mock_mentor, mock_gh):
        """Test MentorshipNotFoundError when issue not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True
        mock_gh.objects.filter.return_value.first.return_value = MagicMock()
        mock_mod.issues.filter.return_value.first.return_value = None

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "42")
        with pytest.raises(MentorshipNotFoundError, match="Issue not found in this module"):
            mutation.unassign_issue_from_user(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                user_login="testuser",
            )


class TestModuleMutationSetTaskDeadline:
    """Tests for ModuleMutation.set_task_deadline."""

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    @pytest.mark.parametrize("selected_pk", [101, 102])
    @patch("apps.mentorship.api.internal.mutations.module.Task")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.timezone")
    def test_set_task_deadline_success(
        self, mock_tz, mock_module, mock_mentor, mock_task, selected_pk
    ):
        """Set a deadline only for the selected issue when GitHub numbers overlap."""
        user = MagicMock()
        info = self._make_info(user)
        mock_task.Status = Task.Status

        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_mod.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        issues = {pk: MagicMock(pk=pk, number=42) for pk in (101, 102)}
        mock_issue = issues[selected_pk]
        assignee = MagicMock()
        assignees_qs = MagicMock()
        assignees_qs.exists.return_value = True
        assignees_qs.__iter__ = MagicMock(return_value=iter([assignee]))
        mock_issue.assignees.all.return_value = assignees_qs
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.side_effect = lambda **filters: MagicMock(
            first=lambda: issues.get(filters["pk"])
        )

        deadline = datetime(2025, 12, 1, tzinfo=UTC)
        mock_tz.is_naive.return_value = False
        mock_tz.now.return_value = datetime(2025, 6, 1, tzinfo=UTC)

        mock_task_obj = MagicMock()
        mock_task_obj.assigned_at = None
        mock_task.objects.get_or_create.return_value = (mock_task_obj, True)

        mutation = ModuleMutation()
        result = mutation.set_task_deadline(
            info,
            module_key="mod-1",
            program_key="prog-1",
            issue_id=GlobalID("IssueNode", str(selected_pk)),
            deadline_at=deadline,
        )

        assert result == mock_mod
        mock_task.objects.get_or_create.assert_called_once_with(
            module=mock_mod, issue=mock_issue, assignee=assignee
        )
        other_pk = 102 if selected_pk == 101 else 101
        issues[other_pk].assignees.all.assert_not_called()
        mock_task.objects.bulk_update.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_set_deadline_module_not_found(self, mock_module):
        """Test MentorshipNotFoundError when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            None
        )

        mutation = ModuleMutation()
        with pytest.raises(MentorshipNotFoundError, match="Module not found"):
            mutation.set_task_deadline(
                info,
                module_key="bad",
                program_key="bad",
                issue_id=GlobalID("IssueNode", "1"),
                deadline_at=datetime(2025, 12, 1, tzinfo=UTC),
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_set_deadline_not_mentor(self, mock_module, mock_mentor):
        """Test MentorshipPermissionDeniedError when user is not a mentor."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mod.has_mentor.return_value = False
        mock_mod.has_mentee.return_value = False
        mock_mod.program.has_admin.return_value = False

        mutation = ModuleMutation()
        with pytest.raises(
            MentorshipPermissionDeniedError, match="Only mentors of this module can set"
        ):
            mutation.set_task_deadline(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=GlobalID("IssueNode", "1"),
                deadline_at=datetime(2025, 12, 1, tzinfo=UTC),
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_set_deadline_issue_not_found(self, mock_module, mock_mentor):
        """Test MentorshipNotFoundError when issue not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = None

        mutation = ModuleMutation()
        with pytest.raises(MentorshipNotFoundError, match="Issue not found in this module"):
            mutation.set_task_deadline(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=GlobalID("IssueNode", "1"),
                deadline_at=datetime(2025, 12, 1, tzinfo=UTC),
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_set_deadline_no_assignees(self, mock_module, mock_mentor):
        """Test MentorshipValidationError when issue has no assignees."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_issue = MagicMock()
        mock_issue.assignees.all.return_value.exists.return_value = False
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = mock_issue

        mutation = ModuleMutation()
        with pytest.raises(
            MentorshipValidationError, match="Cannot set deadline: issue has no assignees"
        ):
            mutation.set_task_deadline(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=GlobalID("IssueNode", "1"),
                deadline_at=datetime(2025, 12, 1, tzinfo=UTC),
            )

    @patch("apps.mentorship.api.internal.mutations.module.Task")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.timezone")
    def test_set_deadline_naive_deadline(self, mock_tz, mock_module, mock_mentor, mock_task):
        """Test naive deadline is made aware."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_mod.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_issue = MagicMock()
        assignee = MagicMock()
        assignees_qs = MagicMock()
        assignees_qs.exists.return_value = True
        assignees_qs.__iter__ = MagicMock(return_value=iter([assignee]))
        mock_issue.assignees.all.return_value = assignees_qs
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = mock_issue

        naive_deadline = datetime(2025, 12, 1)  # noqa: DTZ001
        aware_deadline = datetime(2025, 12, 1, tzinfo=UTC)

        mock_tz.is_naive.return_value = True
        mock_tz.make_aware.return_value = aware_deadline
        mock_tz.now.return_value = datetime(2025, 6, 1, tzinfo=UTC)

        mock_task_obj = MagicMock()
        mock_task_obj.assigned_at = datetime(2025, 5, 1, tzinfo=UTC)
        mock_task.objects.get_or_create.return_value = (mock_task_obj, False)

        mutation = ModuleMutation()
        result = mutation.set_task_deadline(
            info,
            module_key="mod-1",
            program_key="prog-1",
            issue_id=GlobalID("IssueNode", "1"),
            deadline_at=naive_deadline,
        )

        assert result == mock_mod
        mock_tz.make_aware.assert_called_once_with(naive_deadline)

    @patch("apps.mentorship.api.internal.mutations.module.Task")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.timezone")
    def test_set_deadline_past_within_range(self, mock_tz, mock_module, mock_mentor, mock_task):
        """Test a past deadline succeeds when it falls within the module's range."""
        user = MagicMock()
        info = self._make_info(user)
        mock_task.Status = Task.Status

        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_mod.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_issue = MagicMock()
        assignee = MagicMock()
        assignees_qs = MagicMock()
        assignees_qs.exists.return_value = True
        assignees_qs.__iter__ = MagicMock(return_value=iter([assignee]))
        mock_issue.assignees.all.return_value = assignees_qs
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = mock_issue

        # Deadline is in the past relative to "now" but still inside the module window.
        past_deadline = datetime(2025, 3, 1, tzinfo=UTC)
        mock_tz.is_naive.return_value = False
        mock_tz.now.return_value = datetime(2025, 6, 1, tzinfo=UTC)

        mock_task_obj = MagicMock()
        mock_task_obj.assigned_at = None
        mock_task.objects.get_or_create.return_value = (mock_task_obj, True)

        mutation = ModuleMutation()
        result = mutation.set_task_deadline(
            info,
            module_key="mod-1",
            program_key="prog-1",
            issue_id=GlobalID("IssueNode", "1"),
            deadline_at=past_deadline,
        )

        assert result == mock_mod
        mock_task.objects.bulk_update.assert_called_once()

    @pytest.mark.parametrize(
        "deadline",
        [
            datetime(2024, 12, 31, tzinfo=UTC),
        ],
    )
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.timezone")
    def test_set_deadline_before_module_start(self, mock_tz, mock_module, mock_mentor, deadline):
        """Test MentorshipValidationError when deadline is before the module's start date."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_mod.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_issue = MagicMock()
        mock_issue.assignees.all.return_value.exists.return_value = True
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = mock_issue

        mock_tz.is_naive.return_value = False
        mock_tz.now.return_value = datetime(2025, 6, 1, tzinfo=UTC)

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(
            MentorshipValidationError, match="within the module's start and end dates"
        ):
            mutation.set_task_deadline(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                deadline_at=deadline,
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.timezone")
    def test_set_deadline_after_module_end(self, mock_tz, mock_module, mock_mentor):
        """Test MentorshipValidationError when deadline is after the module's end date."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_mod.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_issue = MagicMock()
        mock_issue.assignees.all.return_value.exists.return_value = True
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = mock_issue

        late_deadline = datetime(2026, 1, 1, tzinfo=UTC)
        mock_tz.is_naive.return_value = False
        mock_tz.now.return_value = datetime(2025, 6, 1, tzinfo=UTC)

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(
            MentorshipValidationError, match="within the module's start and end dates"
        ):
            mutation.set_task_deadline(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                deadline_at=late_deadline,
            )


class TestModuleMutationClearTaskDeadline:
    """Tests for ModuleMutation.clear_task_deadline."""

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    @pytest.mark.parametrize("selected_pk", [101, 102])
    @patch("apps.mentorship.api.internal.mutations.module.Task")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_single_task(self, mock_module, mock_mentor, mock_task, selected_pk):
        """Clear a deadline only for the selected issue when GitHub numbers overlap."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        issues = {pk: MagicMock(pk=pk, number=42) for pk in (101, 102)}
        mock_issue = issues[selected_pk]
        assignee = MagicMock()
        assignees_qs = MagicMock()
        assignees_qs.exists.return_value = True
        assignees_qs.__iter__ = MagicMock(return_value=iter([assignee]))
        mock_issue.assignees.all.return_value = assignees_qs
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.side_effect = lambda **filters: MagicMock(
            first=lambda: issues.get(filters["pk"])
        )

        task_obj = MagicMock()
        task_obj.deadline_at = datetime(2025, 12, 1, tzinfo=UTC)
        mock_task.objects.filter.return_value.first.return_value = task_obj

        mutation = ModuleMutation()
        result = mutation.clear_task_deadline(
            info,
            module_key="mod-1",
            program_key="prog-1",
            issue_id=GlobalID("IssueNode", str(selected_pk)),
        )

        assert result == mock_mod
        mock_task.objects.filter.assert_called_once_with(
            module=mock_mod, issue=mock_issue, assignee=assignee
        )
        other_pk = 102 if selected_pk == 101 else 101
        issues[other_pk].assignees.all.assert_not_called()
        assert task_obj.deadline_at is None
        task_obj.save.assert_called_once_with(update_fields=["deadline_at"])

    @patch("apps.mentorship.api.internal.mutations.module.Task")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_multiple_tasks(self, mock_module, mock_mentor, mock_task):
        """Test clearing deadline for multiple tasks uses bulk_update."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_issue = MagicMock()
        assignee1 = MagicMock()
        assignee2 = MagicMock()
        assignees_qs = MagicMock()
        assignees_qs.exists.return_value = True
        assignees_qs.__iter__ = MagicMock(return_value=iter([assignee1, assignee2]))
        mock_issue.assignees.all.return_value = assignees_qs
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = mock_issue

        task1 = MagicMock()
        task1.deadline_at = datetime(2025, 12, 1, tzinfo=UTC)
        task2 = MagicMock()
        task2.deadline_at = datetime(2025, 12, 1, tzinfo=UTC)
        mock_task.objects.filter.return_value.first.side_effect = [task1, task2]

        mutation = ModuleMutation()
        result = mutation.clear_task_deadline(
            info, module_key="mod-1", program_key="prog-1", issue_id=GlobalID("IssueNode", "1")
        )

        assert result == mock_mod
        mock_task.objects.bulk_update.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.module.Task")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_no_tasks_with_deadline(self, mock_module, mock_mentor, mock_task):
        """Test when no tasks have deadlines."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_issue = MagicMock()
        assignee = MagicMock()
        assignees_qs = MagicMock()
        assignees_qs.exists.return_value = True
        assignees_qs.__iter__ = MagicMock(return_value=iter([assignee]))
        mock_issue.assignees.all.return_value = assignees_qs
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = mock_issue

        task_obj = MagicMock()
        task_obj.deadline_at = None
        mock_task.objects.filter.return_value.first.return_value = task_obj

        mutation = ModuleMutation()
        result = mutation.clear_task_deadline(
            info, module_key="mod-1", program_key="prog-1", issue_id=GlobalID("IssueNode", "1")
        )

        assert result == mock_mod
        mock_task.objects.bulk_update.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Task")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_task_not_found(self, mock_module, mock_mentor, mock_task):
        """Test when task object is None (no task exists for assignee)."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_issue = MagicMock()
        assignee = MagicMock()
        assignees_qs = MagicMock()
        assignees_qs.exists.return_value = True
        assignees_qs.__iter__ = MagicMock(return_value=iter([assignee]))
        mock_issue.assignees.all.return_value = assignees_qs
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = mock_issue

        mock_task.objects.filter.return_value.first.return_value = None

        mutation = ModuleMutation()
        result = mutation.clear_task_deadline(
            info, module_key="mod-1", program_key="prog-1", issue_id=GlobalID("IssueNode", "1")
        )

        assert result == mock_mod

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_module_not_found(self, mock_module):
        """Test MentorshipNotFoundError when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            None
        )

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(MentorshipNotFoundError, match="Module not found"):
            mutation.clear_task_deadline(
                info, module_key="bad", program_key="bad", issue_id=issue_id
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_not_mentor(self, mock_module, mock_mentor):
        """Test MentorshipPermissionDeniedError when user is not a mentor."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mod.has_mentor.return_value = False

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(
            MentorshipPermissionDeniedError, match="Only mentors of this module can clear"
        ):
            mutation.clear_task_deadline(
                info, module_key="mod-1", program_key="prog-1", issue_id=issue_id
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_issue_not_found(self, mock_module, mock_mentor):
        """Test MentorshipNotFoundError when issue not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = None

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(MentorshipNotFoundError, match="Issue not found in this module"):
            mutation.clear_task_deadline(
                info, module_key="mod-1", program_key="prog-1", issue_id=issue_id
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_no_assignees(self, mock_module, mock_mentor):
        """Test MentorshipValidationError when issue has no assignees."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mentor.objects.filter.return_value.exists.return_value = True

        mock_issue = MagicMock()
        mock_issue.assignees.all.return_value.exists.return_value = False
        issue_qs = mock_mod.issues.select_related.return_value
        issue_qs.prefetch_related.return_value.filter.return_value.first.return_value = mock_issue

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(
            MentorshipValidationError, match="Cannot clear deadline: issue has no assignees"
        ):
            mutation.clear_task_deadline(
                info, module_key="mod-1", program_key="prog-1", issue_id=issue_id
            )


class TestModuleMutationUpdateModule:
    """Tests for ModuleMutation.update_module."""

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    def _make_input_data(self, **overrides):
        defaults = {
            "key": "mod-1",
            "program_key": "prog-1",
            "name": "Updated Module",
            "description": "Updated",
            "experience_level": MagicMock(value="advanced"),
            "started_at": datetime(2025, 3, 1, tzinfo=UTC),
            "ended_at": datetime(2025, 6, 30, tzinfo=UTC),
            "domains": [],
            "labels": [],
            "tags": [],
            "mentor_logins": None,
            "project_id": "1",
            "project_name": "Project",
        }
        defaults.update(overrides)
        name = defaults.pop("name")
        mock_input = MagicMock(**defaults)
        mock_input.name = name
        return mock_input

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.resolve_mentors_from_logins")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_success(
        self, mock_validate, mock_mentor, mock_module, mock_resolve, mock_project
    ):
        """Test successful module update."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(mentor_logins=["mentor1"])

        mock_mod = MagicMock()
        mock_mod.experience_level = "intermediate"
        mock_mod.program.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.program.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_mod.program.experience_levels = ["intermediate"]
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_module.objects.filter.return_value.exclude.return_value.exists.return_value = False

        mock_creator = MagicMock()
        mock_mentor.objects.get.return_value = mock_creator

        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.objects.get.return_value = MagicMock()
        mock_resolve.return_value = {MagicMock()}

        mutation = ModuleMutation()
        result = mutation.update_module(info, input_data)

        assert result == mock_mod
        mock_mod.save.assert_called_once()
        mock_mod.mentors.set.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_update_module_not_found(self, mock_module):
        """Test MentorshipNotFoundError when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()
        mock_module.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.side_effect = mock_module.DoesNotExist

        mutation = ModuleMutation()
        with pytest.raises(MentorshipNotFoundError, match="Module not found"):
            mutation.update_module(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    def test_update_module_not_admin_nor_mentor(self, mock_mentor, mock_module):
        """Test MentorshipPermissionDeniedError when user is neither admin nor mentor."""
        user = MagicMock()
        user.username = "testuser"
        info = self._make_info(user)
        input_data = self._make_input_data()
        mock_mod = MagicMock()
        mock_mod.program.has_admin.return_value = False
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_mod.has_mentor.return_value = False

        mutation = ModuleMutation()
        with pytest.raises(
            MentorshipPermissionDeniedError,
            match="Only admins of the program or mentors of this module can edit",
        ):
            mutation.update_module(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_project_not_found(
        self, mock_validate, mock_mentor, mock_module, mock_project
    ):
        """Test MentorshipNotFoundError when project not found."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_mod = MagicMock()
        mock_mod.experience_level = "intermediate"
        mock_mod.program.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.program.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_mod.program.experience_levels = ["intermediate"]
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_mentor.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_project.objects.get.side_effect = mock_project.DoesNotExist

        mutation = ModuleMutation()
        with pytest.raises(MentorshipNotFoundError, match=r"Project with id .* not found") as exc:
            mutation.update_module(info, input_data)

        assert exc.value.extensions == {"code": "NOT_FOUND", "field": "projectId"}

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_invalid_project_id(self, mock_validate, mock_module, mock_project):
        """Test MentorshipValidationError with projectId field when project id is invalid."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(project_id="not-an-int")

        mock_mod = MagicMock()
        mock_mod.program.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.program.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_mod.program.experience_levels = ["intermediate"]
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_project.objects.get.side_effect = ValueError("Field 'id' expected a number")

        mutation = ModuleMutation()
        with pytest.raises(
            MentorshipValidationError, match=r"Invalid project id 'not-an-int'\."
        ) as exc:
            mutation.update_module(info, input_data)

        assert exc.value.extensions == {"code": "VALIDATION_ERROR", "field": "projectId"}

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_update_module_name_too_long(self, mock_module):
        """Test MentorshipValidationError with name field when updated module name is too long."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="a" * (MAX_MODULE_NAME_LENGTH + 1))

        mock_mod = MagicMock()
        mock_mod.program.has_admin.return_value = True
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod

        mutation = ModuleMutation()
        with pytest.raises(
            MentorshipValidationError,
            match=rf"Module name must be {MAX_MODULE_NAME_LENGTH} characters or less\.",
        ) as exc:
            mutation.update_module(info, input_data)

        assert exc.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_duplicate_name_integrity_error(
        self, mock_validate, mock_module, mock_project
    ):
        """Test MentorshipValidationError on duplicate module name during update."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(mentor_logins=None)

        mock_mod = MagicMock()
        mock_mod.program.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.program.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_mod.program.has_admin.return_value = True
        mock_mod.save.side_effect = IntegrityError("unique_module_key_in_program")
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.objects.get.return_value = MagicMock()

        mutation = ModuleMutation()
        with pytest.raises(MentorshipValidationError) as exc_info:
            mutation.update_module(info, input_data)

        assert exc_info.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_no_mentor_logins(
        self, mock_validate, mock_mentor, mock_module, mock_project
    ):
        """Test update without updating mentor logins."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(mentor_logins=None)

        mock_mod = MagicMock()
        mock_mod.experience_level = "intermediate"
        mock_mod.program.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.program.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_mod.program.experience_levels = ["intermediate", "advanced"]
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_module.objects.filter.return_value.exclude.return_value.exists.return_value = True

        mock_mentor.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.objects.get.return_value = MagicMock()

        mutation = ModuleMutation()
        result = mutation.update_module(info, input_data)

        assert result == mock_mod
        mock_mod.mentors.set.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_removes_old_experience_level(
        self, mock_validate, mock_mentor, mock_module, mock_project
    ):
        """Test old experience level removed when no other module uses it."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()
        input_data.experience_level.value = "advanced"

        mock_mod = MagicMock()
        mock_mod.experience_level = "intermediate"
        mock_mod.program.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.program.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_mod.program.experience_levels = ["intermediate"]
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_module.objects.filter.return_value.exclude.return_value.exists.return_value = False

        mock_mentor.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.objects.get.return_value = MagicMock()

        mutation = ModuleMutation()
        mutation.update_module(info, input_data)

        assert "advanced" in mock_mod.program.experience_levels
        mock_mod.program.save.assert_called_once_with(update_fields=["experience_levels"])


class TestModuleMutationDeleteModule:
    """Tests for ModuleMutation.delete_module."""

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_delete_module_success_removes_unique_experience_level(self, mock_module):
        """Test successful deletion removes experience level when no other module uses it."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.name = "Test Module"
        mock_mod.experience_level = "intermediate"
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_mod.program.experience_levels = ["beginner", "intermediate"]

        mock_module.objects.select_related.return_value.get.return_value = mock_mod
        mock_module.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_module.objects.filter.return_value.exclude.return_value.exists.return_value = False

        mutation = ModuleMutation()
        result = mutation.delete_module(info, program_key="prog-1", module_key="mod-1")

        assert result == "Module 'Test Module' has been deleted successfully."
        mock_mod.delete.assert_called_once()
        mock_mod.program.save.assert_called_once_with(update_fields=["experience_levels"])
        assert "intermediate" not in mock_mod.program.experience_levels

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_delete_module_success_keeps_shared_experience_level(self, mock_module):
        """Test successful deletion keeps experience level when other modules use it."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.name = "Test Module"
        mock_mod.experience_level = "beginner"
        mock_mod.program.admins.filter.return_value.exists.return_value = True
        mock_mod.program.experience_levels = ["beginner", "advanced"]

        mock_module.objects.select_related.return_value.get.return_value = mock_mod
        mock_module.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_module.objects.filter.return_value.exclude.return_value.exists.return_value = True

        mutation = ModuleMutation()
        result = mutation.delete_module(info, program_key="prog-1", module_key="mod-1")

        assert result == "Module 'Test Module' has been deleted successfully."
        mock_mod.delete.assert_called_once()
        assert "beginner" in mock_mod.program.experience_levels

    @pytest.mark.parametrize(
        ("is_missing", "expected_err"),
        [
            (True, MentorshipNotFoundError),
            (False, MentorshipPermissionDeniedError),
        ],
    )
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_delete_module_errors(self, mock_module, is_missing, expected_err):
        """Test error conditions for delete_module."""
        user = MagicMock()
        info = self._make_info(user)
        mock_module.DoesNotExist = type("DoesNotExist", (Exception,), {})

        if is_missing:
            mock_module.objects.select_related.return_value.get.side_effect = (
                mock_module.DoesNotExist
            )
        else:
            mock_mod = MagicMock()
            mock_mod.program.has_admin.return_value = False
            mock_module.objects.select_related.return_value.get.return_value = mock_mod

        mutation = ModuleMutation()
        with pytest.raises(expected_err):
            mutation.delete_module(info, program_key="prog-1", module_key="mod-1")


class TestModuleMutationReorderModules:
    """Tests for ModuleMutation.reorder_modules."""

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    def _make_input_data(self, **overrides):
        defaults = {
            "program_key": "test-program",
            "module_keys": ["mod-b", "mod-a", "mod-c"],
        }
        defaults.update(overrides)
        return MagicMock(**defaults)

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_reorder_modules_success(self, mock_program, mock_module):
        """Test successful module reordering by admin."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_prog = MagicMock()
        mock_program.objects.get.return_value = mock_prog
        mock_prog.admins.filter.return_value.exists.return_value = True

        mod_a = MagicMock()
        mod_a.key = "mod-a"
        mod_b = MagicMock()
        mod_b.key = "mod-b"
        mod_c = MagicMock()
        mod_c.key = "mod-c"

        mock_module.objects.filter.return_value.count.return_value = 3
        mock_module.objects.filter.return_value.select_for_update.return_value = [
            mod_a,
            mod_b,
            mod_c,
        ]

        mock_result_qs = MagicMock()
        mock_qs = mock_module.objects.filter.return_value.select_related.return_value
        mock_qs.prefetch_related.return_value.order_by.return_value = mock_result_qs

        mutation = ModuleMutation()
        mutation.reorder_modules(info, input_data)

        assert mod_b.order == 0
        assert mod_a.order == 1
        assert mod_c.order == 2
        mock_module.objects.bulk_update.assert_called_once()

    @pytest.mark.parametrize(
        ("is_missing", "expected_err"),
        [
            (False, MentorshipPermissionDeniedError),
            (True, MentorshipNotFoundError),
        ],
    )
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_reorder_modules_errors(self, mock_program, is_missing, expected_err):
        """Test MentorshipPermissionDeniedError and MentorshipNotFoundError for reorder_modules."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_program.DoesNotExist = type("DoesNotExist", (Exception,), {})
        if is_missing:
            mock_program.objects.get.side_effect = mock_program.DoesNotExist
        else:
            mock_prog = MagicMock()
            mock_program.objects.get.return_value = mock_prog
            mock_prog.has_admin.return_value = False

        mutation = ModuleMutation()
        with pytest.raises(expected_err):
            mutation.reorder_modules(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_reorder_modules_duplicate_keys(self, mock_program):
        """Test MentorshipValidationError when duplicate module keys are provided."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(module_keys=["key-a", "key-a", "key-c"])

        mock_prog = MagicMock()
        mock_program.objects.get.return_value = mock_prog
        mock_prog.has_admin.return_value = True

        mutation = ModuleMutation()
        with pytest.raises(
            MentorshipValidationError, match=r"Duplicate module keys are not allowed."
        ):
            mutation.reorder_modules(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_reorder_modules_mismatched_keys(self, mock_program, mock_module):
        """Test MentorshipValidationError when provided keys do not match the program's modules."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(module_keys=["key-a", "key-b"])

        mock_prog = MagicMock()
        mock_program.objects.get.return_value = mock_prog
        mock_prog.admins.filter.return_value.exists.return_value = True

        mod_a = MagicMock(key="key-a")
        mock_module.objects.filter.return_value.count.return_value = 1
        mock_module.objects.filter.return_value.select_for_update.return_value = [mod_a]

        mutation = ModuleMutation()
        with pytest.raises(
            MentorshipValidationError,
            match=r"Provided module keys do not match the program's modules.",
        ):
            mutation.reorder_modules(info, input_data)


class TestModuleMutationMenteeDeadline:
    """Tests for mentee-specific deadline permission in set_task_deadline."""

    DEADLINE = datetime(2025, 12, 1, tzinfo=UTC)

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_mentee_blocked_when_setting_disabled(self, mock_module):
        """Mentee cannot set deadline when mentee_can_manage_deadlines is False."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_mod.has_mentor.return_value = False
        mock_mod.has_mentee.return_value = True
        mock_mod.mentee_can_manage_deadlines = False
        mock_mod.program.has_admin.return_value = False
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )

        mutation = ModuleMutation()
        deadline_at = datetime(2025, 12, 1, tzinfo=UTC)
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(
            MentorshipPermissionDeniedError, match="Only mentors of this module can set"
        ):
            mutation.set_task_deadline(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                deadline_at=deadline_at,
            )

    @patch("apps.mentorship.api.internal.mutations.module.Task")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.timezone")
    def test_mentee_blocked_when_not_assignee(self, mock_tz, mock_module, mock_task):
        """Mentee cannot set deadline for issue they are not assigned to."""
        github_user = MagicMock()
        user = MagicMock()
        user.github_user = github_user
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.has_mentor.return_value = False
        mock_mod.has_mentee.return_value = True
        mock_mod.mentee_can_manage_deadlines = True
        mock_mod.program.has_admin.return_value = False
        mock_mod.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )

        mock_issue = MagicMock()
        assignees_qs = MagicMock()
        assignees_qs.exists.return_value = True
        assignees_qs.filter.return_value.exists.return_value = False
        mock_issue.assignees.all.return_value = assignees_qs
        (
            mock_mod.issues.select_related.return_value.prefetch_related.return_value.filter.return_value.first.return_value
        ) = mock_issue

        mock_tz.is_naive.return_value = False

        mutation = ModuleMutation()
        deadline_at = datetime(2025, 12, 1, tzinfo=UTC)
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(MentorshipPermissionDeniedError, match="You can only set deadlines"):
            mutation.set_task_deadline(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                deadline_at=deadline_at,
            )

    @pytest.fixture
    def deadline_mocks(self):
        """Patch Module, Task and timezone for set_task_deadline tests."""
        path = "apps.mentorship.api.internal.mutations.module"
        with (
            patch(f"{path}.Module") as mock_module,
            patch(f"{path}.Task") as mock_task,
            patch(f"{path}.timezone") as mock_tz,
        ):
            mock_tz.is_naive.return_value = False
            mock_task.objects.get_or_create.side_effect = lambda **_: (MagicMock(), True)
            yield mock_module, mock_task

    def _setup_module(self, mock_module, *, assignees, is_mentor=False, is_mentee=True):
        """Return a module (mentee deadlines enabled) and an issue with the given assignees."""
        mock_mod = MagicMock()
        mock_mod.has_mentor.return_value = is_mentor
        mock_mod.has_mentee.return_value = is_mentee
        mock_mod.mentee_can_manage_deadlines = True
        mock_mod.program.has_admin.return_value = False
        mock_mod.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        mock_mod.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )

        assignees_qs = MagicMock()
        assignees_qs.exists.return_value = True
        assignees_qs.__iter__.side_effect = lambda: iter(assignees)
        mock_issue = MagicMock()
        mock_issue.assignees.all.return_value = assignees_qs
        issues_qs = mock_mod.issues.select_related.return_value.prefetch_related.return_value
        issues_qs.filter.return_value.first.return_value = mock_issue
        return mock_mod, mock_issue

    def _set_deadline(self, user):
        return ModuleMutation().set_task_deadline(
            self._make_info(user),
            module_key="mod-1",
            program_key="prog-1",
            issue_id=GlobalID("IssueNode", "1"),
            deadline_at=self.DEADLINE,
        )

    def test_mentee_can_set_deadline_when_assignee(self, deadline_mocks):
        """Verify that a mentee can set the deadline when they are the sole assignee."""
        mock_module, mock_task = deadline_mocks
        mentee = MagicMock(name="mentee")
        mock_mod, mock_issue = self._setup_module(mock_module, assignees=[mentee])

        assert self._set_deadline(MagicMock(github_user=mentee)) is mock_mod
        mock_task.objects.get_or_create.assert_called_once_with(
            module=mock_mod, issue=mock_issue, assignee=mentee
        )
        mock_task.objects.bulk_update.assert_called_once()

    def test_mentee_refused_on_issue_with_multiple_assignees(self, deadline_mocks):
        """Verify that a mentee cannot set a deadline on an issue shared with other assignees."""
        mock_module, mock_task = deadline_mocks
        mentee = MagicMock(name="mentee")
        self._setup_module(mock_module, assignees=[mentee, MagicMock(name="co_assignee")])

        with pytest.raises(
            MentorshipPermissionDeniedError, match="multiple assignees can only be set"
        ):
            self._set_deadline(MagicMock(github_user=mentee))
        mock_task.objects.get_or_create.assert_not_called()
        mock_task.objects.bulk_update.assert_not_called()

    def test_mentee_membership_checked_against_loaded_assignees(self, deadline_mocks):
        """Verify that a mentee missing from the loaded assignees is refused."""
        mock_module, mock_task = deadline_mocks
        mentee = MagicMock(name="mentee")
        _, mock_issue = self._setup_module(mock_module, assignees=[MagicMock(name="other")])
        # Simulate a concurrent assignment that only a new query would see.
        mock_issue.assignees.all.return_value.filter.return_value.exists.return_value = True

        with pytest.raises(MentorshipPermissionDeniedError, match="You can only set deadlines"):
            self._set_deadline(MagicMock(github_user=mentee))
        mock_task.objects.get_or_create.assert_not_called()

    def test_mentor_sets_deadline_for_every_assignee(self, deadline_mocks):
        """Verify that a mentor setting a shared issue deadline updates every assignee."""
        mock_module, mock_task = deadline_mocks
        assignees = [MagicMock(name="assignee_a"), MagicMock(name="assignee_b")]
        self._setup_module(mock_module, assignees=assignees, is_mentor=True, is_mentee=False)

        self._set_deadline(MagicMock())
        called = [c.kwargs["assignee"] for c in mock_task.objects.get_or_create.call_args_list]
        assert called == assignees
        updated_tasks, updated_fields = mock_task.objects.bulk_update.call_args.args
        assert [task.deadline_at for task in updated_tasks] == [self.DEADLINE, self.DEADLINE]
        assert "deadline_at" in updated_fields
