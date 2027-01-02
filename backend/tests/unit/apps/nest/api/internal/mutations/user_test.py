"""Test cases for Nest user GraphQL Mutations."""

from unittest.mock import MagicMock, patch

import pytest
from django.db import IntegrityError
from github.AuthenticatedUser import AuthenticatedUser
from github.GithubException import BadCredentialsException

from apps.github.models.user import User as GitHubUser
from apps.nest.api.internal.mutations.user import GitHubAuthResult, UserMutations


def mock_info() -> MagicMock:
    """Return a minimal mock of strawberry `Info` with request on context."""
    info = MagicMock()
    info.context = MagicMock()
    info.context.request = MagicMock()
    return info


class TestGitHubAuthResult:
    """Test cases for GitHubAuthResult."""

    def test_github_auth_result_ok_true(self):
        result = GitHubAuthResult(ok=True, message="Success")
        assert result.ok
        assert result.message == "Success"

    def test_github_auth_result_ok_false(self):
        result = GitHubAuthResult(ok=False, message="Failed")
        assert not result.ok
        assert result.message == "Failed"


class TestUserMutations:
    """Test cases for UserMutations class."""

    @pytest.fixture
    def user_mutations(self):
        """Create UserMutations instance."""
        return UserMutations()

    @pytest.fixture
    def mock_github_user(self):
        """Mock GitHub user data."""
        mock_user = MagicMock()
        mock_user.id = 12345
        mock_user.login = "testuser"
        mock_user.email = "testuser@example.com"
        return mock_user

    def test_github_auth_new_user_success(self, user_mutations):
        """Test successful GitHub authentication for new user."""
        with (
            patch("apps.nest.api.internal.mutations.user.Github") as mock_github_class,
            patch("apps.nest.api.internal.mutations.user.User.objects") as mock_user_objects,
            patch(
                "apps.nest.api.internal.mutations.user.GithubUser.update_data"
            ) as mock_update_data,
            patch("apps.nest.api.internal.mutations.user.login"),
        ):
            info = mock_info()
            mock_github = MagicMock()
            mock_github_user = MagicMock(spec=AuthenticatedUser)
            mock_github_user.login = "test_user"
            mock_github_user.get_emails.return_value = [
                MagicMock(email="user@example.com", primary=True, verified=True)
            ]
            mock_github.get_user.return_value = mock_github_user
            mock_github_class.return_value = mock_github

            mock_github_user_model = MagicMock(spec=GitHubUser)
            mock_update_data.return_value = mock_github_user_model
            mock_user_objects.filter.return_value.first.return_value = None
            mock_user_objects.get_or_create.return_value = (MagicMock(), True)

            result = user_mutations.github_auth(info, "valid_token")
            assert isinstance(result, GitHubAuthResult)
            assert result.ok
            assert result.message == "Successfully authenticated with GitHub."
            mock_user_objects.get_or_create.assert_called_once_with(
                defaults={
                    "email": "user@example.com",
                    "github_user": mock_github_user_model,
                },
                username="test_user",
            )

    @staticmethod
    def _run_github_auth(
        user_mutations,
        *,
        login: str,
        email: str,
        existing_user=None,
        get_or_create_return=None,
        username_exists: bool = False,
        fallback_username_exists: bool = False,
        fallback_created_user=None,
        create_side_effect=None,
        filter_first_side_effect=None,
        get_or_create_side_effect=None,
        unlinked_update_count: int = 1,
        unlinked_update_side_effect=None,
    ):
        """Return the authentication result and test doubles for the supplied account state."""
        with (
            patch("apps.nest.api.internal.mutations.user.Github") as mock_github_class,
            patch("apps.nest.api.internal.mutations.user.User.objects") as mock_user_objects,
            patch(
                "apps.nest.api.internal.mutations.user.GithubUser.update_data"
            ) as mock_update_data,
            patch("apps.nest.api.internal.mutations.user.transaction.atomic"),
            patch("apps.nest.api.internal.mutations.user.login") as mock_login,
        ):
            mock_gh_user = MagicMock(spec=AuthenticatedUser, login=login)
            mock_gh_user.get_emails.return_value = [
                MagicMock(email=email, primary=True, verified=True)
            ]
            mock_github_class.return_value.get_user.return_value = mock_gh_user
            mock_gh_model = MagicMock(spec=GitHubUser, id=42)
            mock_update_data.return_value = mock_gh_model
            if existing_user is not None:
                if isinstance(existing_user.github_user, MagicMock):
                    existing_user.github_user = mock_gh_model
                if isinstance(existing_user.github_user_id, MagicMock):
                    existing_user.github_user_id = mock_gh_model.id
            if filter_first_side_effect is not None:
                mock_user_objects.filter.return_value.first.side_effect = filter_first_side_effect
            else:
                mock_user_objects.filter.return_value.first.return_value = existing_user
            mock_user_objects.filter.return_value.exists.return_value = fallback_username_exists
            mock_user_objects.filter.return_value.exclude.return_value.exists.return_value = (
                username_exists
            )
            if unlinked_update_side_effect is not None:
                mock_user_objects.filter.return_value.update.side_effect = (
                    unlinked_update_side_effect
                )
            else:
                mock_user_objects.filter.return_value.update.return_value = unlinked_update_count
            if get_or_create_side_effect is not None:
                mock_user_objects.get_or_create.side_effect = get_or_create_side_effect
            elif get_or_create_return is not None:
                mock_user_objects.get_or_create.return_value = get_or_create_return
            if create_side_effect is not None:
                mock_user_objects.create.side_effect = create_side_effect
            elif fallback_created_user is not None:
                mock_user_objects.create.return_value = fallback_created_user

            resolver = getattr(
                UserMutations.github_auth, "base_resolver", UserMutations.github_auth
            )
            result = resolver(user_mutations, mock_info(), "valid_token")
            return result, mock_gh_model, mock_user_objects, mock_login

    def test_github_auth_renamed_username_syncs_user(self, user_mutations):
        """Test returning user after GitHub username rename updates username and email."""
        existing_user = MagicMock(pk=1, username="old-handle", email="old@example.com")
        result, mock_gh_model, mock_user_objects, mock_login = self._run_github_auth(
            user_mutations,
            login="new-handle",
            email="new@example.com",
            existing_user=existing_user,
        )
        assert result.ok
        assert result.user is existing_user
        assert existing_user.username == "new-handle"
        assert existing_user.email == "new@example.com"
        mock_user_objects.filter.assert_any_call(github_user=mock_gh_model)
        mock_user_objects.filter.assert_any_call(username="new-handle")
        mock_user_objects.filter.return_value.exclude.assert_called_once_with(pk=1)
        existing_user.save.assert_called_once_with(update_fields=["username", "email"])
        mock_user_objects.get_or_create.assert_not_called()
        mock_login.assert_called_once()

    def test_github_auth_renamed_username_collision_keeps_username(self, user_mutations):
        """Test returning user keeps existing username if new handle is already taken."""
        existing_user = MagicMock(pk=1, username="old-handle", email="old@example.com")
        result, _, mock_user_objects, mock_login = self._run_github_auth(
            user_mutations,
            login="taken-handle",
            email="new@example.com",
            existing_user=existing_user,
            username_exists=True,
        )
        assert result.ok
        assert existing_user.username == "old-handle"
        assert existing_user.email == "new@example.com"
        mock_user_objects.filter.assert_any_call(username="taken-handle")
        mock_user_objects.filter.return_value.exclude.assert_called_once_with(pk=1)
        existing_user.save.assert_called_once_with(update_fields=["email"])
        mock_login.assert_called_once()

    def test_github_auth_renamed_username_save_race_persists_email_and_logs_in(
        self, user_mutations
    ):
        """Test save-time IntegrityError on username retries remaining fields and logs in."""
        existing_user = MagicMock(pk=1, username="old-handle", email="old@example.com")
        existing_user.save.side_effect = [IntegrityError("duplicate username"), None]
        result, _, _, mock_login = self._run_github_auth(
            user_mutations,
            login="raced-handle",
            email="new@example.com",
            existing_user=existing_user,
        )
        assert result.ok
        assert existing_user.username == "old-handle"
        assert existing_user.email == "new@example.com"
        assert existing_user.save.call_count == 2
        existing_user.save.assert_any_call(update_fields=["username", "email"])
        existing_user.save.assert_any_call(update_fields=["email"])
        mock_login.assert_called_once()

    def test_github_auth_renamed_username_save_race_no_remaining_fields_logs_in(
        self, user_mutations
    ):
        """Test save-time IntegrityError on username-only update restores username and logs in."""
        existing_user = MagicMock(pk=1, username="old-handle", email="same@example.com")
        existing_user.save.side_effect = IntegrityError("duplicate username")
        result, _, _, mock_login = self._run_github_auth(
            user_mutations,
            login="raced-handle",
            email="same@example.com",
            existing_user=existing_user,
        )
        assert result.ok
        assert existing_user.username == "old-handle"
        existing_user.save.assert_called_once_with(update_fields=["username"])
        mock_login.assert_called_once()

    def test_github_auth_save_integrity_error_without_username_re_raises(self, user_mutations):
        """Test IntegrityError not involving username update is propagated."""
        existing_user = MagicMock(pk=1, username="same-handle", email="old@example.com")
        existing_user.save.side_effect = IntegrityError("other constraint")
        with pytest.raises(IntegrityError, match="other constraint"):
            self._run_github_auth(
                user_mutations,
                login="same-handle",
                email="new@example.com",
                existing_user=existing_user,
            )

    def test_github_auth_returning_user_without_root_value(self):
        """Test returning user succeeds when Strawberry passes root_value=None as self."""
        existing_user = MagicMock(pk=1, username="same-handle", email="same@example.com")
        result, _, _, mock_login = self._run_github_auth(
            None,
            login="same-handle",
            email="same@example.com",
            existing_user=existing_user,
        )
        assert result.ok
        assert result.user is existing_user
        mock_login.assert_called_once()

    def test_github_auth_returning_user_no_changes(self, user_mutations):
        """Test returning user with unchanged username and email does not trigger save."""
        existing_user = MagicMock(username="same-handle", email="same@example.com")
        result, _, _, _ = self._run_github_auth(
            user_mutations,
            login="same-handle",
            email="same@example.com",
            existing_user=existing_user,
        )
        assert result.ok
        existing_user.save.assert_not_called()

    def test_github_auth_unlinked_existing_user(self, user_mutations):
        """Test existing user without github_user gets linked on fallback username lookup."""
        unlinked_user = MagicMock(
            pk=5,
            username="legacy-user",
            email="legacy@example.com",
            github_user=None,
            github_user_id=None,
        )
        result, mock_gh_model, mock_user_objects, _ = self._run_github_auth(
            user_mutations,
            login="legacy-user",
            email="legacy@example.com",
            get_or_create_return=(unlinked_user, False),
        )
        assert result.ok
        assert unlinked_user.github_user is mock_gh_model
        mock_user_objects.filter.assert_any_call(pk=5, github_user__isnull=True)
        mock_user_objects.filter.return_value.update.assert_called_once_with(
            github_user=mock_gh_model
        )
        unlinked_user.save.assert_not_called()

    def test_github_auth_unlinked_existing_user_concurrent_link_creates_fallback(
        self, user_mutations
    ):
        """Test concurrent link on unlinked user falls back instead of overwriting."""
        other_gh_user = MagicMock(spec=GitHubUser, id=99)
        unlinked_user = MagicMock(
            pk=5,
            username="legacy-user",
            email="legacy@example.com",
            github_user=None,
            github_user_id=None,
        )
        refreshed_user = MagicMock(
            pk=5,
            username="legacy-user",
            email="other@example.com",
            github_user=other_gh_user,
            github_user_id=99,
        )
        fallback_user = MagicMock(username="legacy-user_42")
        result, mock_gh_model, mock_user_objects, mock_login = self._run_github_auth(
            user_mutations,
            login="legacy-user",
            email="newowner@example.com",
            get_or_create_return=(unlinked_user, False),
            filter_first_side_effect=[None, refreshed_user],
            unlinked_update_count=0,
            fallback_created_user=fallback_user,
        )
        assert result.ok
        assert result.user is fallback_user
        mock_user_objects.filter.assert_any_call(pk=5, github_user__isnull=True)
        mock_user_objects.create.assert_called_once_with(
            email="newowner@example.com",
            github_user=mock_gh_model,
            username="legacy-user_42",
        )
        unlinked_user.save.assert_not_called()
        assert mock_login.call_args.args[1] is fallback_user

    def test_github_auth_get_or_create_integrity_error_recovers_linked_user(self, user_mutations):
        """Test IntegrityError on initial get_or_create recovers concurrently linked user."""
        concurrent_user = MagicMock(
            pk=9,
            username="new-handle",
            email="user@example.com",
            github_user_id=42,
        )
        result, _, _, mock_login = self._run_github_auth(
            user_mutations,
            login="new-handle",
            email="user@example.com",
            get_or_create_side_effect=IntegrityError("duplicate github_user"),
            filter_first_side_effect=[None, concurrent_user],
        )
        assert result.ok
        assert result.user is concurrent_user
        concurrent_user.save.assert_not_called()
        mock_login.assert_called_once()

    def test_github_auth_unlinked_update_integrity_error_recovers_linked_user(
        self, user_mutations
    ):
        """Test IntegrityError on conditional link update recovers linked account."""
        unlinked_user = MagicMock(
            pk=5,
            username="legacy-user",
            email="legacy@example.com",
            github_user=None,
            github_user_id=None,
        )
        concurrent_user = MagicMock(
            pk=10,
            username="new-handle",
            email="user@example.com",
            github_user_id=42,
        )
        result, _, _, mock_login = self._run_github_auth(
            user_mutations,
            login="new-handle",
            email="user@example.com",
            get_or_create_return=(unlinked_user, False),
            filter_first_side_effect=[None, concurrent_user],
            unlinked_update_side_effect=IntegrityError("duplicate github_user"),
        )
        assert result.ok
        assert result.user is concurrent_user
        unlinked_user.save.assert_not_called()
        concurrent_user.save.assert_not_called()
        assert mock_login.call_args.args[1] is concurrent_user

    def test_github_auth_fallback_mismatched_github_user_creates_fallback(self, user_mutations):
        """Test fallback match linked to another GitHub user creates a fallback account."""
        other_gh_user = MagicMock(spec=GitHubUser, id=99)
        mismatched_user = MagicMock(
            username="reused-handle",
            email="other@example.com",
            github_user=other_gh_user,
            github_user_id=99,
        )
        fallback_user = MagicMock(username="reused-handle_42")
        result, mock_gh_model, mock_user_objects, mock_login = self._run_github_auth(
            user_mutations,
            login="reused-handle",
            email="newowner@example.com",
            get_or_create_return=(mismatched_user, False),
            fallback_created_user=fallback_user,
        )
        assert result.ok
        assert result.user is fallback_user
        mock_user_objects.create.assert_called_once_with(
            email="newowner@example.com",
            github_user=mock_gh_model,
            username="reused-handle_42",
        )
        mismatched_user.save.assert_not_called()
        mock_login.assert_called_once()

    def test_github_auth_fallback_mismatched_github_user_collision_adds_suffix(
        self, user_mutations
    ):
        """Test fallback account creation appends a unique suffix when fallback username exists."""
        other_gh_user = MagicMock(spec=GitHubUser, id=99)
        mismatched_user = MagicMock(
            username="reused-handle",
            email="other@example.com",
            github_user=other_gh_user,
            github_user_id=99,
        )
        fallback_user = MagicMock(username="reused-handle_42_12345678")
        result, mock_gh_model, mock_user_objects, mock_login = self._run_github_auth(
            user_mutations,
            login="reused-handle",
            email="newowner@example.com",
            get_or_create_return=(mismatched_user, False),
            fallback_username_exists=True,
            fallback_created_user=fallback_user,
        )
        assert result.ok
        assert result.user is fallback_user
        mock_user_objects.filter.assert_any_call(username="reused-handle_42")
        create_kwargs = mock_user_objects.create.call_args.kwargs
        assert create_kwargs["email"] == "newowner@example.com"
        assert create_kwargs["github_user"] is mock_gh_model
        assert create_kwargs["username"].startswith("reused-handle_42_")
        assert len(create_kwargs["username"]) == len("reused-handle_42_") + 8
        mismatched_user.save.assert_not_called()
        mock_login.assert_called_once()

    def test_github_auth_fallback_create_concurrent_same_user_recovers(self, user_mutations):
        """Test fallback create IntegrityError recovers concurrently created linked user."""
        other_gh_user = MagicMock(spec=GitHubUser, id=99)
        mismatched_user = MagicMock(
            username="reused-handle",
            email="other@example.com",
            github_user=other_gh_user,
            github_user_id=99,
        )
        concurrent_user = MagicMock(
            pk=7,
            username="reused-handle_42",
            email="newowner@example.com",
            github_user_id=42,
        )
        result, _, mock_user_objects, mock_login = self._run_github_auth(
            user_mutations,
            login="reused-handle",
            email="newowner@example.com",
            get_or_create_return=(mismatched_user, False),
            username_exists=True,
            create_side_effect=IntegrityError("duplicate github_user"),
            filter_first_side_effect=[None, concurrent_user],
        )
        assert result.ok
        assert result.user is concurrent_user
        mock_user_objects.create.assert_called_once()
        concurrent_user.save.assert_not_called()
        mock_login.assert_called_once()

    def test_github_auth_fallback_create_username_race_retries_with_suffix(self, user_mutations):
        """Test fallback create IntegrityError from username race retries with UUID suffix."""
        other_gh_user = MagicMock(spec=GitHubUser, id=99)
        mismatched_user = MagicMock(
            username="reused-handle",
            email="other@example.com",
            github_user=other_gh_user,
            github_user_id=99,
        )
        retried_user = MagicMock(username="reused-handle_42_12345678")
        result, mock_gh_model, mock_user_objects, mock_login = self._run_github_auth(
            user_mutations,
            login="reused-handle",
            email="newowner@example.com",
            get_or_create_return=(mismatched_user, False),
            create_side_effect=[IntegrityError("duplicate username"), retried_user],
            filter_first_side_effect=[None, None],
        )
        assert result.ok
        assert result.user is retried_user
        assert mock_user_objects.create.call_count == 2
        retry_kwargs = mock_user_objects.create.call_args.kwargs
        assert retry_kwargs["email"] == "newowner@example.com"
        assert retry_kwargs["github_user"] is mock_gh_model
        assert retry_kwargs["username"].startswith("reused-handle_42_")
        assert len(retry_kwargs["username"]) == len("reused-handle_42_") + 8
        mock_login.assert_called_once()

    def test_github_auth_fallback_create_retry_recovers_concurrent_user(self, user_mutations):
        """Test second fallback create IntegrityError recovers concurrently linked user."""
        other_gh_user = MagicMock(spec=GitHubUser, id=99)
        mismatched_user = MagicMock(
            username="reused-handle",
            email="other@example.com",
            github_user=other_gh_user,
            github_user_id=99,
        )
        concurrent_user = MagicMock(
            pk=8,
            username="reused-handle_42_12345678",
            email="newowner@example.com",
            github_user_id=42,
        )
        result, _, mock_user_objects, mock_login = self._run_github_auth(
            user_mutations,
            login="reused-handle",
            email="newowner@example.com",
            get_or_create_return=(mismatched_user, False),
            username_exists=True,
            create_side_effect=[
                IntegrityError("duplicate username"),
                IntegrityError("duplicate github_user"),
            ],
            filter_first_side_effect=[None, None, concurrent_user],
        )
        assert result.ok
        assert result.user is concurrent_user
        assert mock_user_objects.create.call_count == 2
        concurrent_user.save.assert_not_called()
        mock_login.assert_called_once()

    def test_github_auth_fallback_create_retry_re_raises_when_unlinked(self, user_mutations):
        """Test second fallback create IntegrityError re-raises when no linked user exists."""
        other_gh_user = MagicMock(spec=GitHubUser, id=99)
        mismatched_user = MagicMock(
            username="reused-handle",
            email="other@example.com",
            github_user=other_gh_user,
            github_user_id=99,
        )
        create_side_effect = [
            IntegrityError("duplicate username"),
            IntegrityError("persistent conflict"),
        ]
        with pytest.raises(IntegrityError, match="persistent conflict"):
            self._run_github_auth(
                user_mutations,
                login="reused-handle",
                email="newowner@example.com",
                get_or_create_return=(mismatched_user, False),
                create_side_effect=create_side_effect,
                filter_first_side_effect=[None, None, None],
            )

    def test_github_auth_no_primary_email(self, user_mutations):
        """Test GitHub auth fails if no primary verified email."""
        with (
            patch("apps.nest.api.internal.mutations.user.Github") as mock_github_class,
            patch("apps.nest.api.internal.mutations.user.login"),
        ):
            info = mock_info()
            mock_github = MagicMock()
            mock_github_user = MagicMock(spec=AuthenticatedUser)
            mock_github_user.login = "testuser"
            mock_github_user.get_emails.return_value = []
            mock_github.get_user.return_value = mock_github_user
            mock_github_class.return_value = mock_github

            result = user_mutations.github_auth(info, "token")
            assert not result.ok
            assert "Verified primary email" in result.message

    def test_github_auth_not_authenticated_user(self, user_mutations):
        """Test GitHub auth fails if user is not AuthenticatedUser."""
        with (
            patch("apps.nest.api.internal.mutations.user.Github") as mock_github_class,
            patch("apps.nest.api.internal.mutations.user.login"),
        ):
            info = mock_info()
            mock_github = MagicMock()
            mock_github_user = MagicMock()  # Not AuthenticatedUser
            mock_github_user.login = "testuser"
            mock_github.get_user.return_value = mock_github_user
            mock_github_class.return_value = mock_github

            result = user_mutations.github_auth(info, "token")
            assert not result.ok
            assert "Authenticated user required" in result.message

    def test_github_auth_update_data_returns_none(self, user_mutations):
        """Test GitHub auth fails when update_data returns None."""
        with (
            patch("apps.nest.api.internal.mutations.user.Github") as mock_github_class,
            patch(
                "apps.nest.api.internal.mutations.user.GithubUser.update_data"
            ) as mock_update_data,
            patch("apps.nest.api.internal.mutations.user.login"),
        ):
            info = mock_info()
            mock_github = MagicMock()
            mock_github_user = MagicMock(spec=AuthenticatedUser)
            mock_github_user.login = "testuser"
            mock_github_user.get_emails.return_value = [
                MagicMock(email="user@example.com", primary=True, verified=True)
            ]
            mock_github.get_user.return_value = mock_github_user
            mock_github_class.return_value = mock_github
            mock_update_data.return_value = None

            result = user_mutations.github_auth(info, "token")
            assert not result.ok
            assert "Failed to retrieve GitHub user" in result.message

    def test_github_auth_github_exception(self, user_mutations):
        """Test GitHub auth handles BadCredentialsException."""
        with patch("apps.nest.api.internal.mutations.user.Github") as mock_github_class:
            info = mock_info()
            mock_github = MagicMock()
            mock_github.get_user.side_effect = BadCredentialsException(401, "Unauthorized", None)
            mock_github_class.return_value = mock_github

            result = user_mutations.github_auth(info, "token")
            assert not result.ok
            assert "authentication request failed" in result.message.lower()

    def test_logout_user_not_authenticated(self, user_mutations):
        """Test logout when user is not authenticated."""
        info = mock_info()
        info.context.request.user.is_authenticated = False

        result = user_mutations.logout_user(info)
        assert not result.ok
        assert result.message == "User is not logged in."

    def test_logout_user_success(self, user_mutations):
        """Test successful user logout."""
        with patch("apps.nest.api.internal.mutations.user.logout") as mock_logout:
            info = mock_info()
            info.context.request.user.is_authenticated = True

            result = user_mutations.logout_user(info)
            assert result.ok
            assert result.message == "User logged out successfully."
            mock_logout.assert_called_once_with(info.context.request)
