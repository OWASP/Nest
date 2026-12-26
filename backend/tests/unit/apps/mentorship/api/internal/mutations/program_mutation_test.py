"""Tests for mentorship program mutations."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.utils import timezone
from graphql import GraphQLError

from apps.mentorship.api.internal.mutations.program import (
    KEY_MAX_LENGTH,
    NAME_MAX_LENGTH,
    ProgramMutation,
    resolve_admins_from_logins,
)
from apps.mentorship.api.internal.nodes.enum import ProgramStatusEnum
from apps.mentorship.models import Program


@pytest.fixture(autouse=True)
def _mock_transaction_atomic():
    """Disable transaction.atomic decorator for all tests."""
    with (
        patch("django.db.transaction.Atomic.__enter__", return_value=None),
        patch("django.db.transaction.Atomic.__exit__", return_value=False),
    ):
        yield


@pytest.fixture
def mutation():
    return ProgramMutation()


def _make_info(user):
    info = MagicMock()
    info.context.request.user = user
    return info


def _mock_program_conflict(mock_program, value=None, *, exclude=False):
    queryset = mock_program.objects.filter.return_value
    if exclude:
        queryset = queryset.exclude.return_value
    queryset.values_list.return_value.first.return_value = value


class TestResolveAdminsFromLogins:
    """Tests for resolve_admins_from_logins helper function."""

    @patch("apps.mentorship.api.internal.mutations.program.get_user_model")
    @patch("apps.mentorship.api.internal.mutations.program.Admin")
    @patch("apps.mentorship.api.internal.mutations.program.GithubUser")
    def test_resolve_success_with_nest_user(self, mock_gh, mock_admin, mock_get_user_model):
        """Test resolving logins when admin already has a nest_user."""
        mock_github_user = MagicMock()
        mock_gh.objects.get.return_value = mock_github_user

        mock_admin_obj = MagicMock()
        mock_admin_obj.nest_user = MagicMock()  # Already set
        mock_admin.objects.get_or_create.return_value = (mock_admin_obj, False)

        result = resolve_admins_from_logins(["admin1"])

        assert mock_admin_obj in result
        mock_admin_obj.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.get_user_model")
    @patch("apps.mentorship.api.internal.mutations.program.Admin")
    @patch("apps.mentorship.api.internal.mutations.program.GithubUser")
    def test_resolve_links_nest_user(self, mock_gh, mock_admin, mock_get_user_model):
        """Test resolving logins links nest_user when missing."""
        mock_user = mock_get_user_model.return_value
        mock_github_user = MagicMock()
        mock_gh.objects.get.return_value = mock_github_user

        mock_admin_obj = MagicMock()
        mock_admin_obj.nest_user = None
        mock_admin.objects.get_or_create.return_value = (mock_admin_obj, True)

        mock_nest_user = MagicMock()
        mock_user.objects.get.return_value = mock_nest_user

        result = resolve_admins_from_logins(["New_Admin"])

        assert mock_admin_obj in result
        assert mock_admin_obj.nest_user == mock_nest_user
        mock_admin_obj.save.assert_called_once_with(update_fields=["nest_user"])
        mock_gh.objects.get.assert_called_once_with(login__iexact="new_admin")

    @patch("apps.mentorship.api.internal.mutations.program.get_user_model")
    @patch("apps.mentorship.api.internal.mutations.program.Admin")
    @patch("apps.mentorship.api.internal.mutations.program.GithubUser")
    def test_resolve_nest_user_not_found(self, mock_gh, mock_admin, mock_get_user_model):
        """Test resolving logins when Nest user does not exist."""
        mock_user = mock_get_user_model.return_value
        mock_github_user = MagicMock(login="ghost")
        mock_gh.objects.get.return_value = mock_github_user

        mock_admin_obj = MagicMock()
        mock_admin_obj.nest_user = None
        mock_admin.objects.get_or_create.return_value = (mock_admin_obj, True)

        mock_user.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_user.objects.get.side_effect = mock_user.DoesNotExist

        result = resolve_admins_from_logins(["ghost"])

        assert mock_admin_obj in result
        assert mock_admin_obj.nest_user is None

    @patch("apps.mentorship.api.internal.mutations.program.GithubUser")
    def test_resolve_github_user_not_found(self, mock_gh):
        """Test GraphQLError when GitHub user not found."""
        mock_gh.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_gh.objects.get.side_effect = mock_gh.DoesNotExist

        with pytest.raises(GraphQLError) as exc_info:
            resolve_admins_from_logins(["unknown"])

        assert "GitHub user 'unknown' not found." in str(exc_info.value)
        assert exc_info.value.extensions == {"code": "VALIDATION_ERROR", "field": "adminLogins"}

    def test_resolve_empty_logins(self):
        """Test resolving empty list returns empty set."""
        result = resolve_admins_from_logins([])
        assert result == set()


class TestCreateProgram:
    """Tests for ProgramMutation.create_program."""

    @patch("apps.mentorship.api.internal.mutations.program.ProgramAdmin")
    @patch("apps.mentorship.api.internal.mutations.program.Program")
    @patch("apps.mentorship.api.internal.mutations.program.Admin")
    def test_create_program_success(self, mock_admin, mock_program, mock_program_admin, mutation):
        """Test successful program creation."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Test Program"
        input_data.description = "Test"
        input_data.mentees_limit = 10
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.domains = []
        input_data.tags = []

        mock_admin_obj = MagicMock()
        mock_admin.objects.get_or_create.return_value = (mock_admin_obj, False)
        _mock_program_conflict(mock_program)

        mock_prog = MagicMock()
        mock_program.objects.create.return_value = mock_prog

        result = mutation.create_program(info, input_data)

        assert result == mock_prog
        mock_program.objects.create.assert_called_once()
        mock_program_admin.objects.create.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.program.ProgramAdmin")
    @patch("apps.mentorship.api.internal.mutations.program.Program")
    @patch("apps.mentorship.api.internal.mutations.program.Admin")
    def test_create_program_new_admin(
        self, mock_admin, mock_program, mock_program_admin, mutation
    ):
        """Test program creation with newly created admin profile."""
        user = MagicMock()
        user.username = "newuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Program"
        input_data.description = "Desc"
        input_data.mentees_limit = 5
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.domains = []
        input_data.tags = []

        mock_admin_obj = MagicMock()
        mock_admin.objects.get_or_create.return_value = (mock_admin_obj, True)
        _mock_program_conflict(mock_program)
        mock_program.objects.create.return_value = MagicMock()

        result = mutation.create_program(info, input_data)
        assert result is not None

    @patch("apps.mentorship.api.internal.mutations.program.ProgramAdmin")
    @patch("apps.mentorship.api.internal.mutations.program.Program")
    @patch("apps.mentorship.api.internal.mutations.program.Admin")
    def test_create_program_sets_admin_nest_user(
        self, mock_admin, mock_program, mock_program_admin, mutation
    ):
        """Test create_program sets admin.nest_user when it is unset."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Program"
        input_data.description = "Desc"
        input_data.mentees_limit = 5
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.domains = []
        input_data.tags = []

        mock_admin_obj = MagicMock()
        mock_admin_obj.nest_user = None  # No nest_user yet
        mock_admin.objects.get_or_create.return_value = (mock_admin_obj, True)
        _mock_program_conflict(mock_program)
        mock_program.objects.create.return_value = MagicMock()

        mutation.create_program(info, input_data)

        assert mock_admin_obj.nest_user == user
        mock_admin_obj.save.assert_called_once_with(update_fields=["nest_user"])

    def test_create_program_not_project_leader(self, mutation):
        """Test PermissionDenied when user is not a project leader."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = False
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Program"
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)

        with pytest.raises(
            PermissionDenied,
            match=r"You must be a project leader to create a program\.",
        ):
            mutation.create_program(info, input_data)

    def test_create_program_no_github_user(self, mutation):
        """Test PermissionDenied when nest user has no linked GitHub user."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = None
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Program"
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)

        with pytest.raises(
            PermissionDenied,
            match=r"You must be a project leader to create a program\.",
        ):
            mutation.create_program(info, input_data)

    def test_create_program_end_before_start(self, mutation):
        """Test ValidationError when end date is before start date."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Program"
        input_data.started_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 1, 1, tzinfo=UTC)

        with pytest.raises(ValidationError, match="End date must be after start date"):
            mutation.create_program(info, input_data)

    def test_create_program_end_equals_start(self, mutation):
        """Test ValidationError when end date equals start date."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Program"
        same_date = datetime(2025, 6, 1, tzinfo=UTC)
        input_data.started_at = same_date
        input_data.ended_at = same_date

        with pytest.raises(ValidationError, match="End date must be after start date"):
            mutation.create_program(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_create_program_duplicate_name(self, mock_program, mutation):
        """Test GraphQLError when a program with the exact same name already exists."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Web Security"
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)

        _mock_program_conflict(mock_program, "Web Security")

        with pytest.raises(GraphQLError) as raised:
            mutation.create_program(info, input_data)

        assert "A program with this name already exists." in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_program.objects.filter.assert_called_once_with(
            Q(name="Web Security") | Q(key="web-security")
        )
        mock_program.objects.filter.return_value.exclude.assert_not_called()
        mock_program.objects.create.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_create_program_slug_collision(self, mock_program, mutation):
        """Test GraphQLError when a different name is too similar to an existing program."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Web-Security"
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)

        _mock_program_conflict(mock_program, "Web Security")

        with pytest.raises(GraphQLError) as raised:
            mutation.create_program(info, input_data)

        assert (
            "This name is too similar to an existing program's name. "
            "Please choose a different one."
        ) in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_program.objects.filter.assert_called_once_with(
            Q(name="Web-Security") | Q(key="web-security")
        )
        mock_program.objects.filter.return_value.exclude.assert_not_called()
        mock_program.objects.create.assert_not_called()

    def test_create_program_empty_slug(self, mutation):
        """Test GraphQLError when program name produces an empty slug."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "---"
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)

        with pytest.raises(GraphQLError) as raised:
            mutation.create_program(info, input_data)

        assert "must include at least one A-Z letter or 0-9 digit" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    def test_create_program_name_too_long_with_short_slug(self, mutation):
        """Test GraphQLError when name exceeds column limit even if slug is shorter."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "a" * 199 + "!" * 50
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)

        with pytest.raises(GraphQLError) as raised:
            mutation.create_program(info, input_data)

        assert "Program name is too long." in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    def test_create_program_key_too_long(self, mutation):
        """Test GraphQLError when the generated key exceeds the key field length."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "\ufb03" * 70
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)

        with pytest.raises(GraphQLError) as raised:
            mutation.create_program(info, input_data)

        assert "too long" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_create_program_negative_mentees_limit(self, mock_program, mutation):
        """Test ValidationError when mentees limit is negative."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Program"
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.mentees_limit = -5

        _mock_program_conflict(mock_program)

        with pytest.raises(ValidationError, match="Mentees limit cannot be negative"):
            mutation.create_program(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_create_program_name_integrity_error(self, mock_program, mutation):
        """Test GraphQLError fallback when create violates name uniqueness at DB level."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Web Security"
        input_data.description = "Desc"
        input_data.mentees_limit = 5
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.domains = []
        input_data.tags = []

        _mock_program_conflict(mock_program)
        mock_program.objects.create.side_effect = IntegrityError(
            'duplicate key value violates unique constraint "mentorship_programs_name_key"'
        )

        with pytest.raises(GraphQLError) as raised:
            mutation.create_program(info, input_data)

        assert "A program with this name already exists." in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_create_program_key_integrity_error(self, mock_program, mutation):
        """Test GraphQLError fallback when create violates key uniqueness at DB level."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Web-Security"
        input_data.description = "Desc"
        input_data.mentees_limit = 5
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.domains = []
        input_data.tags = []

        _mock_program_conflict(mock_program)
        mock_program.objects.create.side_effect = IntegrityError(
            'duplicate key value violates unique constraint "mentorship_programs_key_key"'
        )

        with pytest.raises(GraphQLError) as raised:
            mutation.create_program(info, input_data)

        assert (
            "This name is too similar to an existing program's name. "
            "Please choose a different one."
        ) in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @patch("apps.mentorship.api.internal.mutations.program.logger")
    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_create_program_unrecognized_integrity_error(
        self, mock_program, mock_logger, mutation
    ):
        """Test that unrecognized integrity errors return a generic GraphQLError."""
        user = MagicMock()
        user.username = "testuser"
        user.github_user = MagicMock()
        user.github_user.is_project_leader = True
        info = _make_info(user)

        input_data = MagicMock()
        input_data.name = "Program"
        input_data.description = "desc"
        input_data.mentees_limit = 5
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.domains = []
        input_data.tags = []

        _mock_program_conflict(mock_program)
        integrity_error = IntegrityError(
            'new row violates check constraint "mentorship_programs_mentees_limit_check"'
        )
        mock_program.objects.create.side_effect = integrity_error

        with pytest.raises(GraphQLError) as raised:
            mutation.create_program(info, input_data)

        assert str(raised.value.message) == "Invalid input."
        assert raised.value.extensions.get("code") == "VALIDATION_ERROR"
        assert "mentees_limit_check" not in str(raised.value)
        mock_logger.error.assert_called_once_with(
            "Unhandled integrity error while saving program.", exc_info=integrity_error
        )


class TestUpdateProgram:
    """Tests for ProgramMutation.update_program."""

    @patch("apps.mentorship.api.internal.mutations.program.resolve_admins_from_logins")
    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_success(self, mock_program, mock_resolve, mutation):
        """Test successful program update."""
        user = MagicMock()
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = "Updated"
        input_data.description = "Updated desc"
        input_data.mentees_limit = 20
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.domains = ["web"]
        input_data.tags = ["python"]
        input_data.status = ProgramStatusEnum.PUBLISHED
        input_data.admin_logins = ["admin1"]

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog
        _mock_program_conflict(mock_program, exclude=True)
        mock_resolve.return_value = {MagicMock()}

        result = mutation.update_program(info, input_data)

        assert result == mock_prog
        mock_prog.save.assert_called_once()
        mock_prog.admins.set.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_not_found(self, mock_program, mutation):
        """Test ObjectDoesNotExist when program not found."""
        user = MagicMock()
        info = _make_info(user)
        input_data = MagicMock()
        input_data.key = "bad"

        mock_program.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_program.objects.select_for_update.return_value.get.side_effect = (
            mock_program.DoesNotExist
        )

        with pytest.raises(ObjectDoesNotExist, match="Program with key 'bad' not found"):
            mutation.update_program(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_not_admin(self, mock_program, mutation):
        """Test PermissionDenied when user is not an admin."""
        user = MagicMock()
        user.username = "testuser"
        info = _make_info(user)
        input_data = MagicMock()
        input_data.key = "prog-1"

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = False
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(
            PermissionDenied, match="You must be an admin of this program to update it"
        ):
            mutation.update_program(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_invalid_dates(self, mock_program, mutation):
        """Test ValidationError when end date is before start date."""
        user = MagicMock()
        user.username = "testuser"
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.started_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 1, 1, tzinfo=UTC)

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(ValidationError, match="End date must be after start date"):
            mutation.update_program(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_duplicate_name_integrity_error(self, mock_program, mutation):
        """GraphQLError when save violates unique name/key (another program)."""
        user = MagicMock()
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = "Existing Program Name"
        input_data.description = "Updated desc"
        input_data.mentees_limit = 10
        input_data.started_at = None
        input_data.ended_at = None
        input_data.domains = None
        input_data.tags = None
        input_data.status = None
        input_data.admin_logins = None

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog
        _mock_program_conflict(mock_program, exclude=True)
        mock_prog.save.side_effect = IntegrityError(
            'duplicate key value violates unique constraint "mentorship_programs_name_key"'
        )

        with pytest.raises(GraphQLError) as raised:
            mutation.update_program(info, input_data)

        assert "name already exists" in str(raised.value)
        assert raised.value.extensions.get("code") == "VALIDATION_ERROR"
        assert raised.value.extensions.get("field") == "name"

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_slug_collision(self, mock_program, mutation):
        """GraphQLError when updated name generates a key used by another program."""
        user = MagicMock()
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = "Web-Security"
        input_data.description = "Updated desc"
        input_data.mentees_limit = 10
        input_data.started_at = None
        input_data.ended_at = None
        input_data.domains = None
        input_data.tags = None
        input_data.status = None
        input_data.admin_logins = None

        mock_prog = MagicMock()
        mock_prog.pk = 1
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog
        _mock_program_conflict(mock_program, "Web Security", exclude=True)

        with pytest.raises(GraphQLError) as raised:
            mutation.update_program(info, input_data)

        assert (
            "This name is too similar to an existing program's name. "
            "Please choose a different one."
        ) in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_program.objects.filter.assert_called_once_with(
            Q(name="Web-Security") | Q(key="web-security")
        )
        mock_program.objects.filter.return_value.exclude.assert_called_once_with(pk=1)
        mock_prog.save.assert_not_called()

    def _make_update_input(self, name):
        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = name
        input_data.description = "Updated desc"
        input_data.mentees_limit = 10
        input_data.started_at = None
        input_data.ended_at = None
        input_data.domains = None
        input_data.tags = None
        input_data.status = None
        input_data.admin_logins = None
        return input_data

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_duplicate_name(self, mock_program, mutation):
        """GraphQLError when updated name exactly matches another program (pre-check)."""
        info = _make_info(MagicMock())
        input_data = self._make_update_input("Web Security")

        mock_prog = MagicMock()
        mock_prog.pk = 1
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog
        _mock_program_conflict(mock_program, "Web Security", exclude=True)

        with pytest.raises(GraphQLError) as raised:
            mutation.update_program(info, input_data)

        assert "A program with this name already exists." in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_program.objects.filter.assert_called_once_with(
            Q(name="Web Security") | Q(key="web-security")
        )
        mock_program.objects.filter.return_value.exclude.assert_called_once_with(pk=1)
        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_empty_slug(self, mock_program, mutation):
        """GraphQLError when updated name produces an empty slug."""
        info = _make_info(MagicMock())
        input_data = self._make_update_input("---")

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(GraphQLError) as raised:
            mutation.update_program(info, input_data)

        assert "must include at least one A-Z letter or 0-9 digit" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_non_ascii_name_rejected(self, mock_program, mutation):
        """Names with only non-ASCII letters yield an empty slug and a clear message."""
        info = _make_info(MagicMock())
        input_data = self._make_update_input("\u0938\u0941\u0930\u0915\u094d\u0937\u093e")

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(GraphQLError) as raised:
            mutation.update_program(info, input_data)

        assert "must include at least one A-Z letter or 0-9 digit" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_name_too_long_with_short_slug(self, mock_program, mutation):
        """GraphQLError when updated name exceeds column limit even if slug is shorter."""
        info = _make_info(MagicMock())
        input_data = self._make_update_input("a" * 199 + "!" * 50)

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(GraphQLError) as raised:
            mutation.update_program(info, input_data)

        assert "Program name is too long." in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_key_too_long(self, mock_program, mutation):
        """GraphQLError when updated name generates an oversized key."""
        info = _make_info(MagicMock())
        input_data = self._make_update_input("\ufb03" * 70)

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(GraphQLError) as raised:
            mutation.update_program(info, input_data)

        assert "too long" in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}
        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_duplicate_key_integrity_error(self, mock_program, mutation):
        """GraphQLError when update save violates unique key constraint."""
        user = MagicMock()
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = "Web-Security"
        input_data.description = "Updated desc"
        input_data.mentees_limit = 10
        input_data.started_at = None
        input_data.ended_at = None
        input_data.domains = None
        input_data.tags = None
        input_data.status = None
        input_data.admin_logins = None

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog
        _mock_program_conflict(mock_program, exclude=True)
        mock_prog.save.side_effect = IntegrityError(
            'duplicate key value violates unique constraint "mentorship_programs_key_key"'
        )

        with pytest.raises(GraphQLError) as raised:
            mutation.update_program(info, input_data)

        assert (
            "This name is too similar to an existing program's name. "
            "Please choose a different one."
        ) in str(raised.value)
        assert raised.value.extensions == {"code": "VALIDATION_ERROR", "field": "name"}

    @patch("apps.mentorship.api.internal.mutations.program.validate_program_name")
    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_unchanged_name_skips_name_validation(
        self, mock_program, mock_validate, mutation
    ):
        """Verify unchanged-name edits succeed for legacy programs with an empty key."""
        info = _make_info(MagicMock())
        input_data = self._make_update_input("日本")

        mock_prog = MagicMock()
        mock_prog.name = "日本"
        mock_prog.key = ""
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        result = mutation.update_program(info, input_data)

        assert result == mock_prog
        mock_validate.assert_not_called()
        mock_prog.save.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_with_none_dates(self, mock_program, mutation):
        """Test update succeeds when dates are None (no validation triggered)."""
        user = MagicMock()
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = "Updated"
        input_data.description = "Updated desc"
        input_data.mentees_limit = 10
        input_data.started_at = None
        input_data.ended_at = None
        input_data.domains = None
        input_data.tags = None
        input_data.status = None
        input_data.admin_logins = None

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog
        _mock_program_conflict(mock_program, exclude=True)

        result = mutation.update_program(info, input_data)

        assert result == mock_prog
        mock_prog.save.assert_called_once()
        mock_prog.admins.set.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_only_ended_at_before_existing_started_at(self, mock_program, mutation):
        """Test ValidationError when updating only ended_at to <= existing started_at."""
        info = _make_info(MagicMock())
        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.started_at = None
        input_data.ended_at = datetime(2025, 1, 1, tzinfo=UTC)

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_prog.started_at = datetime(2025, 6, 1, tzinfo=UTC)
        mock_prog.ended_at = datetime(2025, 8, 1, tzinfo=UTC)
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(ValidationError, match="End date must be after start date"):
            mutation.update_program(info, input_data)

        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_only_started_at_after_existing_ended_at(self, mock_program, mutation):
        """Test ValidationError when updating only started_at to >= existing ended_at."""
        info = _make_info(MagicMock())
        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.started_at = datetime(2025, 9, 1, tzinfo=UTC)
        input_data.ended_at = None

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_prog.started_at = datetime(2025, 6, 1, tzinfo=UTC)
        mock_prog.ended_at = datetime(2025, 8, 1, tzinfo=UTC)
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(ValidationError, match="End date must be after start date"):
            mutation.update_program(info, input_data)

        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_only_ended_at_valid_after_existing_started_at(
        self, mock_program, mutation
    ):
        """Test updating only ended_at succeeds when it remains after existing started_at."""
        info = _make_info(MagicMock())
        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = None
        input_data.description = None
        input_data.mentees_limit = None
        input_data.started_at = None
        input_data.ended_at = datetime(2025, 10, 1, tzinfo=UTC)
        input_data.domains = None
        input_data.tags = None
        input_data.status = None
        input_data.admin_logins = None

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_prog.started_at = datetime(2025, 6, 1, tzinfo=UTC)
        mock_prog.ended_at = datetime(2025, 8, 1, tzinfo=UTC)
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        result = mutation.update_program(info, input_data)

        assert result == mock_prog
        assert mock_prog.ended_at == datetime(2025, 10, 1, tzinfo=UTC)
        mock_prog.save.assert_called_once()

    @pytest.mark.parametrize(
        ("started_at", "ended_at"),
        [
            (None, datetime(2025, 6, 1, tzinfo=UTC)),
            (datetime(2025, 8, 1, tzinfo=UTC), None),
        ],
    )
    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_partial_equal_dates_raises_validation_error(
        self, mock_program, mutation, started_at, ended_at
    ):
        """Test ValidationError when a partial date update equals the existing boundary."""
        info = _make_info(MagicMock())
        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.started_at = started_at
        input_data.ended_at = ended_at

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_prog.started_at = datetime(2025, 6, 1, tzinfo=UTC)
        mock_prog.ended_at = datetime(2025, 8, 1, tzinfo=UTC)
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(ValidationError, match="End date must be after start date"):
            mutation.update_program(info, input_data)

        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_normalizes_naive_input_date(self, mock_program, mutation):
        """Test naive input_data dates are normalized before comparing with aware stored dates."""
        info = _make_info(MagicMock())
        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = None
        input_data.description = None
        input_data.mentees_limit = None
        input_data.started_at = None
        input_data.ended_at = datetime(2025, 10, 1)  # noqa: DTZ001
        input_data.domains = None
        input_data.tags = None
        input_data.status = None
        input_data.admin_logins = None

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_prog.started_at = datetime(2025, 6, 1, tzinfo=UTC)
        mock_prog.ended_at = datetime(2025, 8, 1, tzinfo=UTC)
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with timezone.override("UTC"):
            result = mutation.update_program(info, input_data)

        assert result == mock_prog
        assert mock_prog.ended_at == datetime(2025, 10, 1, tzinfo=UTC)
        mock_prog.save.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.program.resolve_admins_from_logins")
    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_empty_admin_logins_raises_graphql_error(
        self, mock_program, mock_resolve, mutation
    ):
        """GraphQLError when update_program leaves program without admins."""
        user = MagicMock()
        info = _make_info(user)
        input_data = self._make_update_input("Updated Program")
        input_data.admin_logins = []

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog
        _mock_program_conflict(mock_program, exclude=True)
        mock_resolve.return_value = set()

        with pytest.raises(GraphQLError) as exc_info:
            mutation.update_program(info, input_data)

        assert "A mentorship program must retain at least one administrator." in str(
            exc_info.value
        )
        assert exc_info.value.extensions == {"code": "VALIDATION_ERROR", "field": "adminLogins"}
        mock_prog.save.assert_not_called()
        mock_prog.admins.set.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_with_status(self, mock_program, mutation):
        """Test update with status change."""
        user = MagicMock()
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = "Updated"
        input_data.description = "desc"
        input_data.mentees_limit = 10
        input_data.started_at = datetime(2025, 1, 1, tzinfo=UTC)
        input_data.ended_at = datetime(2025, 12, 31, tzinfo=UTC)
        input_data.domains = None
        input_data.tags = None
        input_data.status = ProgramStatusEnum.COMPLETED
        input_data.admin_logins = None

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog
        _mock_program_conflict(mock_program, exclude=True)

        result = mutation.update_program(info, input_data)

        assert result == mock_prog
        assert mock_prog.status == ProgramStatusEnum.COMPLETED.value

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_negative_mentees_limit(self, mock_program, mutation):
        """Test ValidationError when mentees limit is negative."""
        user = MagicMock()
        user.username = "testuser"
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.started_at = None
        input_data.ended_at = None
        input_data.mentees_limit = -5

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(ValidationError, match="Mentees limit cannot be negative"):
            mutation.update_program(info, input_data)

        mock_prog.save.assert_not_called()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_program_unrecognized_integrity_error(self, mock_program, mutation):
        """Test that unrecognized integrity errors return a generic GraphQLError."""
        user = MagicMock()
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.name = "Program"
        input_data.description = "desc"
        input_data.mentees_limit = 10
        input_data.started_at = None
        input_data.ended_at = None
        input_data.domains = None
        input_data.tags = None
        input_data.status = None
        input_data.admin_logins = None

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog
        _mock_program_conflict(mock_program, exclude=True)
        mock_prog.save.side_effect = IntegrityError(
            'new row violates check constraint "mentorship_programs_mentees_limit_check"'
        )

        with pytest.raises(GraphQLError) as raised:
            mutation.update_program(info, input_data)

        assert str(raised.value.message) == "Invalid input."
        assert raised.value.extensions.get("code") == "VALIDATION_ERROR"
        assert "mentees_limit_check" not in str(raised.value)


class TestUpdateProgramStatus:
    """Tests for ProgramMutation.update_program_status."""

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_status_success(self, mock_program, mutation):
        """Test successful status update."""
        user = MagicMock()
        info = _make_info(user)

        input_data = MagicMock()
        input_data.key = "prog-1"
        input_data.status = ProgramStatusEnum.PUBLISHED

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = True
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        result = mutation.update_program_status(info, input_data)

        assert result == mock_prog
        assert mock_prog.status == ProgramStatusEnum.PUBLISHED.value
        mock_prog.save.assert_called_once()

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_status_program_not_found(self, mock_program, mutation):
        """Test ObjectDoesNotExist when program not found."""
        user = MagicMock()
        info = _make_info(user)
        input_data = MagicMock()
        input_data.key = "bad"

        mock_program.DoesNotExist = type("DoesNotExist", (Exception,), {})
        mock_program.objects.select_for_update.return_value.get.side_effect = (
            mock_program.DoesNotExist
        )

        with pytest.raises(ObjectDoesNotExist, match="Program with key 'bad' not found"):
            mutation.update_program_status(info, input_data)

    @patch("apps.mentorship.api.internal.mutations.program.Program")
    def test_update_status_not_admin(self, mock_program, mutation):
        """Test PermissionDenied when user is not an admin."""
        user = MagicMock()
        info = _make_info(user)
        input_data = MagicMock()
        input_data.key = "prog-1"

        mock_prog = MagicMock()
        mock_prog.has_admin.return_value = False
        mock_program.objects.select_for_update.return_value.get.return_value = mock_prog

        with pytest.raises(PermissionDenied):
            mutation.update_program_status(info, input_data)


def test_program_key_max_length_matches_model():
    """The validation limits follow the model's key and name fields."""
    assert Program.key.field.max_length == KEY_MAX_LENGTH
    assert Program.name.field.max_length == NAME_MAX_LENGTH
