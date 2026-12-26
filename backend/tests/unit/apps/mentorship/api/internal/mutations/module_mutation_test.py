"""Tests for mentorship module mutations."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db.models import Q
from django.db.utils import IntegrityError
from django.utils import timezone
from graphql import GraphQLError
from strawberry.relay import GlobalID

from apps.mentorship.api.internal.mutations.module import (
    KEY_MAX_LENGTH,
    NAME_MAX_LENGTH,
    ModuleMutation,
    _validate_module_dates,
    resolve_mentors_from_logins,
)
from apps.mentorship.models import Module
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
        """Test ValueError when GitHub user not found."""
        mock_github_user.DoesNotExist = Exception
        mock_github_user.objects.get.side_effect = mock_github_user.DoesNotExist

        with pytest.raises(ValueError, match="GitHub user 'bad_user' not found"):
            resolve_mentors_from_logins(["bad_user"])

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.GithubUser")
    def test_resolve_mentors_empty_list(self, mock_github_user, mock_mentor):
        """Test with empty list returns empty set."""
        result = resolve_mentors_from_logins([])
        assert result == set()


class TestValidateModuleDates:
    """Tests for _validate_module_dates."""

    def test_none_started_at(self):
        """Test raises when started_at is None."""
        with pytest.raises(ValidationError, match="Both start and end dates are required"):
            _validate_module_dates(
                None,
                datetime(2025, 6, 30, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
            )

    def test_none_ended_at(self):
        """Test raises when ended_at is None."""
        with pytest.raises(ValidationError, match="Both start and end dates are required"):
            _validate_module_dates(
                datetime(2025, 1, 1, tzinfo=UTC),
                None,
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
            )

    def test_end_before_start(self):
        """Test raises when end date is before start date."""
        with pytest.raises(ValidationError, match="End date must be after start date"):
            _validate_module_dates(
                datetime(2025, 6, 30, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
            )

    def test_end_equals_start(self):
        """Test raises when end date equals start date."""
        with pytest.raises(ValidationError, match="End date must be after start date"):
            _validate_module_dates(
                datetime(2025, 3, 1, tzinfo=UTC),
                datetime(2025, 3, 1, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
            )

    def test_start_before_program_start(self):
        """Test raises when module start is before program start."""
        with pytest.raises(
            ValidationError, match="Module start date cannot be before program start date"
        ):
            _validate_module_dates(
                datetime(2024, 12, 1, tzinfo=UTC),
                datetime(2025, 6, 30, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
            )

    def test_end_after_program_end(self):
        """Test raises when module end is after program end."""
        with pytest.raises(
            ValidationError, match="Module end date cannot be after program end date"
        ):
            _validate_module_dates(
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2026, 1, 1, tzinfo=UTC),
                datetime(2025, 1, 1, tzinfo=UTC),
                datetime(2025, 12, 31, tzinfo=UTC),
            )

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
        # MagicMock(name=...) sets the mock's repr name, so assign the attribute afterwards.
        name = defaults.pop("name")
        input_data = MagicMock(**defaults)
        input_data.name = name
        return input_data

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
        mock_module.objects.filter.return_value.values_list.return_value.first.return_value = None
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
        """Test ObjectDoesNotExist when program not found."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_program.DoesNotExist = ObjectDoesNotExist
        mock_project.DoesNotExist = ObjectDoesNotExist
        mock_program.objects.get.side_effect = ObjectDoesNotExist("not found")

        mutation = ModuleMutation()
        with pytest.raises(ObjectDoesNotExist):
            mutation.create_module(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    def test_create_module_not_admin(self, mock_mentor, mock_program, mock_project):
        """Test PermissionDenied when mentor is not program admin."""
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
        with pytest.raises(PermissionDenied):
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
        mock_module.objects.filter.return_value.values_list.return_value.first.return_value = None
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
        mock_module.objects.filter.return_value.values_list.return_value.first.return_value = None
        mock_module.objects.create.return_value = mock_mod

        mock_resolve.return_value = set()

        mutation = ModuleMutation()
        result = mutation.create_module(info, input_data)

        assert result == mock_mod
        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_duplicate_name(
        self, mock_validate, mock_program, mock_project, mock_module
    ):
        """Test GraphQLError when a module with the exact same name exists in the program."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="Web Security")

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_module.objects.filter.return_value.values_list.return_value.first.return_value = (
            "Web Security"
        )

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.create_module(info, input_data)

        assert "This module name already exists in this program." in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_module.objects.filter.assert_called_once_with(
            Q(name="Web Security") | Q(key="web-security"), program=mock_prog
        )
        mock_module.objects.filter.return_value.exclude.assert_not_called()
        mock_module.objects.create.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_slug_collision(
        self, mock_validate, mock_program, mock_project, mock_module
    ):
        """Test GraphQLError when a different module name is too similar in the program."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="Web-Security")

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_module.objects.filter.return_value.values_list.return_value.first.return_value = (
            "Web Security"
        )

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.create_module(info, input_data)

        assert (
            "This name is too similar to an existing module's name in this program. "
            "Please choose a different one."
        ) in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_module.objects.filter.assert_called_once_with(
            Q(name="Web-Security") | Q(key="web-security"), program=mock_prog
        )
        mock_module.objects.filter.return_value.exclude.assert_not_called()
        mock_module.objects.create.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_empty_slug(self, mock_validate, mock_program, mock_project):
        """Test GraphQLError when module name produces an empty slug."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="---")

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.create_module(info, input_data)

        assert "must include at least one A-Z letter or 0-9 digit" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_name_too_long_with_short_slug(
        self, mock_validate, mock_program, mock_project, mock_module
    ):
        """Test GraphQLError when module name exceeds column limit even if slug is shorter."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="a" * 199 + "!" * 50)

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.create_module(info, input_data)

        assert "Module name is too long." in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_module.objects.create.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_key_too_long(
        self, mock_validate, mock_program, mock_project, mock_module
    ):
        """Test GraphQLError when the generated key exceeds the key field length."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="\ufb03" * 70)

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.create_module(info, input_data)

        assert "too long" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_module.objects.create.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_key_integrity_error(
        self, mock_validate, mock_program, mock_project, mock_module
    ):
        """Test GraphQLError fallback when module create hits DB key constraint."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="Web-Security")

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_module.objects.filter.return_value.values_list.return_value.first.return_value = None
        mock_module.objects.create.side_effect = IntegrityError(
            'duplicate key value violates unique constraint "unique_module_key_in_program"'
        )

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.create_module(info, input_data)

        assert (
            "This name is too similar to an existing module's name in this program. "
            "Please choose a different one."
        ) in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_create_module_unrecognized_integrity_error_re_raises(
        self, mock_validate, mock_program, mock_project, mock_module
    ):
        """Test unrecognized IntegrityError is re-raised on create_module."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="Web Security")

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.get.return_value = mock_prog
        mock_project.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_module.objects.filter.return_value.values_list.return_value.first.return_value = None
        mock_module.objects.create.side_effect = IntegrityError("other db failure")

        mutation = ModuleMutation()
        with pytest.raises(IntegrityError, match="other db failure"):
            mutation.create_module(info, input_data)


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
        """Test ObjectDoesNotExist when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            None
        )

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(ObjectDoesNotExist, match="Module not found"):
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
        """Test PermissionDenied when user is not a mentor."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mod.has_mentor.return_value = False

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(PermissionDenied, match="Only mentors of this module can assign"):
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
        """Test ObjectDoesNotExist when assignee not found."""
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
        with pytest.raises(ObjectDoesNotExist, match="Assignee not found"):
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
        """Test ObjectDoesNotExist when issue not found."""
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
        with pytest.raises(ObjectDoesNotExist, match="Issue not found in this module"):
            mutation.assign_issue_to_user(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                user_login="testuser",
            )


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
        """Test ObjectDoesNotExist when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            None
        )

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(ObjectDoesNotExist, match="Module not found"):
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
        """Test PermissionDenied when user is not a mentor."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mod.has_mentor.return_value = False

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(PermissionDenied):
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
        """Test ObjectDoesNotExist when user not found."""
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
        with pytest.raises(ObjectDoesNotExist, match="Assignee not found"):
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
        """Test ObjectDoesNotExist when issue not found."""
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
        with pytest.raises(ObjectDoesNotExist, match="Issue not found in this module"):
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
        """Test ObjectDoesNotExist when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            None
        )

        mutation = ModuleMutation()
        with pytest.raises(ObjectDoesNotExist, match="Module not found"):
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
        """Test PermissionDenied when user is not a mentor."""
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
        with pytest.raises(PermissionDenied, match="Only mentors of this module can set"):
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
        """Test ObjectDoesNotExist when issue not found."""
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
        with pytest.raises(ObjectDoesNotExist, match="Issue not found in this module"):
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
        """Test ValidationError when issue has no assignees."""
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
        with pytest.raises(ValidationError, match="Cannot set deadline: issue has no assignees"):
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

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.timezone")
    def test_set_deadline_before_module_start(self, mock_tz, mock_module, mock_mentor):
        """Test ValidationError when deadline is before the module's start date."""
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

        early_deadline = datetime(2024, 12, 31, tzinfo=UTC)
        mock_tz.is_naive.return_value = False
        mock_tz.now.return_value = datetime(2025, 6, 1, tzinfo=UTC)

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(ValidationError, match="within the module's start and end dates"):
            mutation.set_task_deadline(
                info,
                module_key="mod-1",
                program_key="prog-1",
                issue_id=issue_id,
                deadline_at=early_deadline,
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.timezone")
    def test_set_deadline_after_module_end(self, mock_tz, mock_module, mock_mentor):
        """Test ValidationError when deadline is after the module's end date."""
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
        with pytest.raises(ValidationError, match="within the module's start and end dates"):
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
        """Test ObjectDoesNotExist when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            None
        )

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(ObjectDoesNotExist, match="Module not found"):
            mutation.clear_task_deadline(
                info, module_key="bad", program_key="bad", issue_id=issue_id
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_not_mentor(self, mock_module, mock_mentor):
        """Test PermissionDenied when user is not a mentor."""
        user = MagicMock()
        info = self._make_info(user)
        mock_mod = MagicMock()
        mock_module.objects.select_related.return_value.filter.return_value.first.return_value = (
            mock_mod
        )
        mock_mod.has_mentor.return_value = False

        mutation = ModuleMutation()
        issue_id = GlobalID("IssueNode", "1")
        with pytest.raises(PermissionDenied, match="Only mentors of this module can clear"):
            mutation.clear_task_deadline(
                info, module_key="mod-1", program_key="prog-1", issue_id=issue_id
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_issue_not_found(self, mock_module, mock_mentor):
        """Test ObjectDoesNotExist when issue not found."""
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
        with pytest.raises(ObjectDoesNotExist, match="Issue not found in this module"):
            mutation.clear_task_deadline(
                info, module_key="mod-1", program_key="prog-1", issue_id=issue_id
            )

    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_clear_deadline_no_assignees(self, mock_module, mock_mentor):
        """Test ValidationError when issue has no assignees."""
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
        with pytest.raises(ValidationError, match="Cannot clear deadline: issue has no assignees"):
            mutation.clear_task_deadline(
                info, module_key="mod-1", program_key="prog-1", issue_id=issue_id
            )


class TestModuleMutationUpdateModule:
    """Tests for ModuleMutation.update_module."""

    def _make_info(self, user):
        info = MagicMock()
        info.context.request.user = user
        return info

    def _mock_conflict(self, mock_module, value=None):
        exclude_qs = mock_module.objects.filter.return_value.exclude.return_value
        exclude_qs.values_list.return_value.first.return_value = value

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
        # MagicMock(name=...) sets the mock's repr name, so assign the attribute afterwards.
        name = defaults.pop("name")
        input_data = MagicMock(**defaults)
        input_data.name = name
        return input_data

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
        self._mock_conflict(mock_module)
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
        """Test ObjectDoesNotExist when module not found."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()
        mock_module.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.side_effect = mock_module.DoesNotExist

        mutation = ModuleMutation()
        with pytest.raises(ObjectDoesNotExist, match="Module not found"):
            mutation.update_module(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Mentor")
    def test_update_module_not_admin_nor_mentor(self, mock_mentor, mock_module):
        """Test PermissionDenied when user is neither admin nor mentor."""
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
            PermissionDenied,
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
        """Test ObjectDoesNotExist when project not found."""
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
        with pytest.raises(ObjectDoesNotExist, match=r"Project with id .* not found"):
            mutation.update_module(info, input_data)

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
        self._mock_conflict(mock_module)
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
        self._mock_conflict(mock_module)
        mock_module.objects.filter.return_value.exclude.return_value.exists.return_value = False

        mock_mentor.objects.get.return_value = MagicMock()
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.objects.get.return_value = MagicMock()

        mutation = ModuleMutation()
        mutation.update_module(info, input_data)

        assert "advanced" in mock_mod.program.experience_levels
        mock_mod.program.save.assert_called_once_with(update_fields=["experience_levels"])

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_slug_collision(self, mock_validate, mock_module, mock_project):
        """Test GraphQLError when updated module name collides on key in same program."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="Web-Security", mentor_logins=["mentor1"])

        mock_mod = MagicMock()
        mock_mod.id = 1
        mock_mod.pk = 1
        mock_mod.program.has_admin.return_value = True
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.objects.get.return_value = MagicMock()
        self._mock_conflict(mock_module, "Web Security")

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.update_module(info, input_data)

        assert (
            "This name is too similar to an existing module's name in this program. "
            "Please choose a different one."
        ) in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_module.objects.filter.assert_called_once_with(
            Q(name="Web-Security") | Q(key="web-security"), program=mock_mod.program
        )
        mock_module.objects.filter.return_value.exclude.assert_called_once_with(pk=1)
        mock_mod.mentors.set.assert_not_called()
        mock_mod.save.assert_not_called()

    def _setup_update(self, mock_validate, mock_module, mock_project, input_data):
        mock_mod = MagicMock()
        mock_mod.id = 1
        mock_mod.pk = 1
        mock_mod.program.has_admin.return_value = True
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.objects.get.return_value = MagicMock()
        return mock_mod

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_duplicate_name(self, mock_validate, mock_module, mock_project):
        """Test GraphQLError when updated module name exactly matches another module."""
        info = self._make_info(MagicMock())
        input_data = self._make_input_data(name="Web Security", mentor_logins=["mentor1"])
        mock_mod = self._setup_update(mock_validate, mock_module, mock_project, input_data)
        self._mock_conflict(mock_module, "Web Security")

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.update_module(info, input_data)

        assert "This module name already exists in this program." in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_module.objects.filter.assert_called_once_with(
            Q(name="Web Security") | Q(key="web-security"), program=mock_mod.program
        )
        mock_module.objects.filter.return_value.exclude.assert_called_once_with(pk=1)
        mock_mod.mentors.set.assert_not_called()
        mock_mod.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_empty_slug(self, mock_validate, mock_module, mock_project):
        """Test GraphQLError when updated module name produces an empty slug."""
        info = self._make_info(MagicMock())
        input_data = self._make_input_data(name="---")
        mock_mod = self._setup_update(mock_validate, mock_module, mock_project, input_data)

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.update_module(info, input_data)

        assert "must include at least one A-Z letter or 0-9 digit" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_mod.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_non_ascii_name_rejected(self, mock_validate, mock_module, mock_project):
        """Names with only non-ASCII letters yield an empty slug and a clear message."""
        info = self._make_info(MagicMock())
        input_data = self._make_input_data(name="\u0938\u0941\u0930\u0915\u094d\u0937\u093e")
        mock_mod = self._setup_update(mock_validate, mock_module, mock_project, input_data)

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.update_module(info, input_data)

        assert "must include at least one A-Z letter or 0-9 digit" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_mod.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_name_too_long_with_short_slug(
        self, mock_validate, mock_module, mock_project
    ):
        """Test GraphQLError when updated module name exceeds column limit."""
        info = self._make_info(MagicMock())
        input_data = self._make_input_data(name="a" * 199 + "!" * 50)
        mock_mod = self._setup_update(mock_validate, mock_module, mock_project, input_data)

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.update_module(info, input_data)

        assert "Module name is too long." in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_mod.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_key_too_long(self, mock_validate, mock_module, mock_project):
        """Test GraphQLError when updated module name generates an oversized key."""
        info = self._make_info(MagicMock())
        input_data = self._make_input_data(name="\ufb03" * 70)
        mock_mod = self._setup_update(mock_validate, mock_module, mock_project, input_data)

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.update_module(info, input_data)

        assert "too long" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_mod.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    @patch("apps.mentorship.api.internal.mutations.module.validate_module_name")
    def test_update_module_unchanged_name_skips_name_validation(
        self, mock_name_validate, mock_validate, mock_module, mock_project
    ):
        """Test unchanged-name updates for legacy modules with an empty key."""
        info = self._make_info(MagicMock())
        input_data = self._make_input_data(name="日本")
        mock_mod = self._setup_update(mock_validate, mock_module, mock_project, input_data)
        mock_mod.name = "日本"
        mock_mod.key = ""
        mock_mod.program.experience_levels = ["advanced"]

        mutation = ModuleMutation()
        mutation.update_module(info, input_data)

        mock_name_validate.assert_not_called()
        mock_mod.save.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_excludes_current_module(self, mock_validate, mock_module, mock_project):
        """Test the uniqueness check excludes the module being updated."""
        info = self._make_info(MagicMock())
        input_data = self._make_input_data(name="Updated Module")
        mock_mod = self._setup_update(mock_validate, mock_module, mock_project, input_data)
        mock_mod.program.experience_levels = ["advanced"]
        self._mock_conflict(mock_module)

        mutation = ModuleMutation()
        mutation.update_module(info, input_data)

        mock_module.objects.filter.return_value.exclude.assert_called_once_with(pk=1)
        mock_mod.save.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.module.Project")
    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module._validate_module_dates")
    def test_update_module_key_integrity_error(self, mock_validate, mock_module, mock_project):
        """Test GraphQLError fallback when update_module save hits unique_module_key_in_program."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(name="Web-Security", mentor_logins=None)

        mock_mod = MagicMock()
        mock_mod.id = 1
        mock_mod.pk = 1
        mock_mod.program.has_admin.return_value = True
        mod_qs = mock_module.objects.select_related.return_value
        mod_qs.select_for_update.return_value.get.return_value = mock_mod
        mock_validate.return_value = (input_data.started_at, input_data.ended_at)
        mock_project.objects.get.return_value = MagicMock()
        self._mock_conflict(mock_module)
        mock_mod.save.side_effect = IntegrityError(
            'duplicate key value violates unique constraint "unique_module_key_in_program"'
        )

        mutation = ModuleMutation()
        with pytest.raises(GraphQLError) as raised:
            mutation.update_module(info, input_data)

        assert (
            "This name is too similar to an existing module's name in this program. "
            "Please choose a different one."
        ) in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}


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
        mock_module.DoesNotExist = ObjectDoesNotExist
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
        mock_module.DoesNotExist = ObjectDoesNotExist
        mock_module.objects.filter.return_value.exclude.return_value.exists.return_value = True

        mutation = ModuleMutation()
        result = mutation.delete_module(info, program_key="prog-1", module_key="mod-1")

        assert result == "Module 'Test Module' has been deleted successfully."
        mock_mod.delete.assert_called_once()
        assert "beginner" in mock_mod.program.experience_levels

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_delete_module_not_found(self, mock_module):
        """Test ObjectDoesNotExist when module is not found."""
        user = MagicMock()
        info = self._make_info(user)

        mock_module.DoesNotExist = ObjectDoesNotExist
        mock_module.objects.select_related.return_value.get.side_effect = ObjectDoesNotExist(
            "not found"
        )

        mutation = ModuleMutation()
        with pytest.raises(ObjectDoesNotExist):
            mutation.delete_module(info, program_key="prog-1", module_key="mod-1")

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    def test_delete_module_not_admin(self, mock_module):
        """Test PermissionDenied when user is not a program admin."""
        user = MagicMock()
        info = self._make_info(user)

        mock_mod = MagicMock()
        mock_mod.program.has_admin.return_value = False

        mock_module.objects.select_related.return_value.get.return_value = mock_mod
        mock_module.DoesNotExist = ObjectDoesNotExist

        mutation = ModuleMutation()
        with pytest.raises(PermissionDenied):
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

    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_reorder_modules_not_admin(self, mock_program):
        """Test PermissionDenied when user is not a program admin."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_prog = MagicMock()
        mock_program.objects.get.return_value = mock_prog
        mock_prog.has_admin.return_value = False

        mutation = ModuleMutation()
        with pytest.raises(PermissionDenied):
            mutation.reorder_modules(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_reorder_modules_program_not_found(self, mock_program):
        """Test ObjectDoesNotExist when program not found."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data()

        mock_program.DoesNotExist = ObjectDoesNotExist
        mock_program.objects.get.side_effect = ObjectDoesNotExist("not found")

        mutation = ModuleMutation()
        with pytest.raises(ObjectDoesNotExist):
            mutation.reorder_modules(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_reorder_modules_duplicate_keys(self, mock_program):
        """Test ValidationError when duplicate module keys are provided."""
        user = MagicMock()
        info = self._make_info(user)
        input_data = self._make_input_data(module_keys=["key-a", "key-a", "key-c"])

        mock_prog = MagicMock()
        mock_program.objects.get.return_value = mock_prog
        mock_prog.has_admin.return_value = True

        mutation = ModuleMutation()
        with pytest.raises(ValidationError, match=r"Duplicate module keys are not allowed."):
            mutation.reorder_modules(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.module.Module")
    @patch("apps.mentorship.api.internal.mutations.module.Program")
    def test_reorder_modules_mismatched_keys(self, mock_program, mock_module):
        """Test ValidationError when provided keys do not match the program's modules."""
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
            ValidationError, match=r"Provided module keys do not match the program's modules."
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
        with pytest.raises(PermissionDenied, match="Only mentors of this module can set"):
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
        with pytest.raises(PermissionDenied, match="You can only set deadlines"):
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

        with pytest.raises(PermissionDenied, match="multiple assignees can only be set"):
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

        with pytest.raises(PermissionDenied, match="You can only set deadlines"):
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


def test_module_key_max_length_matches_model():
    """The validation limits follow the model's key and name fields."""
    assert Module.key.field.max_length == KEY_MAX_LENGTH
    assert Module.name.field.max_length == NAME_MAX_LENGTH
