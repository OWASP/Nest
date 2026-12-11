"""Test cases for Nest user GraphQL Mutations."""

from unittest.mock import MagicMock, patch

import pytest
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
    ):
        """Return the authentication result and test doubles for the supplied account state."""
        with (
            patch("apps.nest.api.internal.mutations.user.Github") as mock_github_class,
            patch("apps.nest.api.internal.mutations.user.User.objects") as mock_user_objects,
            patch(
                "apps.nest.api.internal.mutations.user.GithubUser.update_data"
            ) as mock_update_data,
            patch("apps.nest.api.internal.mutations.user.login") as mock_login,
        ):
            mock_gh_user = MagicMock(spec=AuthenticatedUser, login=login)
            mock_gh_user.get_emails.return_value = [
                MagicMock(email=email, primary=True, verified=True)
            ]
            mock_github_class.return_value.get_user.return_value = mock_gh_user
            mock_gh_model = MagicMock(spec=GitHubUser)
            mock_update_data.return_value = mock_gh_model
            if existing_user is not None and isinstance(existing_user.github_user, MagicMock):
                existing_user.github_user = mock_gh_model
            mock_user_objects.filter.return_value.first.return_value = existing_user
            mock_user_objects.filter.return_value.exclude.return_value.exists.return_value = (
                username_exists
            )
            if get_or_create_return is not None:
                mock_user_objects.get_or_create.return_value = get_or_create_return

            result = user_mutations.github_auth(mock_info(), "valid_token")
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
            username="legacy-user",
            email="legacy@example.com",
            github_user=None,
        )
        result, mock_gh_model, _, _ = self._run_github_auth(
            user_mutations,
            login="legacy-user",
            email="legacy@example.com",
            get_or_create_return=(unlinked_user, False),
        )
        assert result.ok
        assert unlinked_user.github_user is mock_gh_model
        unlinked_user.save.assert_called_once_with(update_fields=["github_user"])

    def test_github_auth_fallback_mismatched_github_user_rejected(self, user_mutations):
        """Test fallback username match linked to another GitHub user is rejected."""
        other_gh_user = MagicMock(spec=GitHubUser)
        mismatched_user = MagicMock(
            username="reused-handle",
            email="other@example.com",
            github_user=other_gh_user,
        )
        result, _, _, mock_login = self._run_github_auth(
            user_mutations,
            login="reused-handle",
            email="attacker@example.com",
            get_or_create_return=(mismatched_user, False),
        )
        assert not result.ok
        assert "already linked to another GitHub account" in result.message
        mismatched_user.save.assert_not_called()
        mock_login.assert_not_called()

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
