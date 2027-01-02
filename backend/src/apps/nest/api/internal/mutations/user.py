"""Nest user GraphQL Mutations."""

import logging
import uuid

import strawberry
from django.contrib.auth import login, logout
from django.db import IntegrityError, transaction
from github import Github
from github.AuthenticatedUser import AuthenticatedUser
from github.GithubException import BadCredentialsException
from strawberry.types import Info

from apps.github.models import User as GithubUser
from apps.nest.api.internal.nodes.user import AuthUserNode
from apps.nest.models import User

logger = logging.getLogger(__name__)


@strawberry.type
class LogoutResult:
    """Payload for logout mutation."""

    ok: bool
    code: str | None = None
    message: str | None = None


@strawberry.type
class GitHubAuthResult:
    """Payload for GitHubAuth mutation."""

    message: str
    ok: bool
    user: AuthUserNode | None = None


@strawberry.type
class UserMutations:
    """GraphQL mutations related to user."""

    @staticmethod
    def _create_fallback_user(
        github_user: GithubUser,
        login: str,
        email: str,
    ) -> tuple[User, bool]:
        """Create a fallback Nest user or recover a concurrently linked one."""
        logger.warning(
            "Username %s is already linked to a different GitHub user; "
            "creating fallback user for GitHub user %s.",
            login,
            github_user.id,
        )
        fallback_username = f"{login}_{github_user.id}"
        if User.objects.filter(username=fallback_username).exists():
            fallback_username = f"{login}_{github_user.id}_{uuid.uuid4().hex[:8]}"
        try:
            with transaction.atomic():
                return (
                    User.objects.create(
                        email=email,
                        github_user=github_user,
                        username=fallback_username,
                    ),
                    True,
                )
        except IntegrityError:
            existing_user = User.objects.filter(github_user=github_user).first()
            if existing_user is not None:
                return existing_user, False
            try:
                with transaction.atomic():
                    return (
                        User.objects.create(
                            email=email,
                            github_user=github_user,
                            username=f"{login}_{github_user.id}_{uuid.uuid4().hex[:8]}",
                        ),
                        True,
                    )
            except IntegrityError:
                existing_user = User.objects.filter(github_user=github_user).first()
                if existing_user is None:
                    raise
                return existing_user, False

    @staticmethod
    def _sync_existing_user(nest_user: User, login: str, email: str) -> None:
        """Sync username and email on an existing Nest user when changed."""
        update_fields = []
        original_username = nest_user.username
        if nest_user.username != login:
            if not User.objects.filter(username=login).exclude(pk=nest_user.pk).exists():
                nest_user.username = login
                update_fields.append("username")
            else:
                logger.warning(
                    "Cannot update username to %s for user %s: username already in use.",
                    login,
                    nest_user.pk,
                )
        if nest_user.email != email:
            nest_user.email = email
            update_fields.append("email")
        if update_fields:
            try:
                with transaction.atomic():
                    nest_user.save(update_fields=update_fields)
            except IntegrityError:
                if "username" not in update_fields:
                    raise
                logger.warning(
                    "Cannot update username to %s for user %s: username already in use.",
                    login,
                    nest_user.pk,
                )
                nest_user.username = original_username
                remaining_fields = [field for field in update_fields if field != "username"]
                if remaining_fields:
                    nest_user.save(update_fields=remaining_fields)

    @strawberry.mutation
    def github_auth(self, info: Info, access_token: str) -> GitHubAuthResult:
        """Authenticate via GitHub OAuth2."""
        try:
            github = Github(access_token)
            gh_user = github.get_user()

            if isinstance(gh_user, AuthenticatedUser):
                gh_user_email = next(
                    (e.email for e in gh_user.get_emails() if e.primary and e.verified), ""
                )
                if not gh_user_email:
                    return GitHubAuthResult(
                        message="Verified primary email is required on your GitHub account.",
                        ok=False,
                    )
            else:
                logger.warning(
                    "GitHub user is not AuthenticatedUser. Cannot fetch emails for %s.", gh_user
                )
                return GitHubAuthResult(
                    message="Authenticated user required to fetch primary email.",
                    ok=False,
                )

            github_user = GithubUser.update_data(gh_user, email=gh_user_email)
            if not github_user:
                logger.warning("Failed to retrieve GitHub user data for %s.", gh_user)
                return GitHubAuthResult(
                    message="Failed to retrieve GitHub user.",
                    ok=False,
                )

            nest_user = User.objects.filter(github_user=github_user).first()
            if nest_user is None:
                try:
                    nest_user, created = User.objects.get_or_create(
                        defaults={
                            "email": gh_user_email,
                            "github_user": github_user,
                        },
                        username=gh_user.login,
                    )
                except IntegrityError:
                    nest_user = User.objects.filter(github_user=github_user).first()
                    if nest_user is None:
                        raise
                    created = False
                if (
                    not created
                    and nest_user.github_user_id is not None
                    and nest_user.github_user_id != github_user.id
                ):
                    nest_user, created = UserMutations._create_fallback_user(
                        github_user, gh_user.login, gh_user_email
                    )
            else:
                created = False

            if not created:
                if nest_user.github_user_id is None:
                    try:
                        with transaction.atomic():
                            linked = User.objects.filter(
                                pk=nest_user.pk,
                                github_user__isnull=True,
                            ).update(github_user=github_user)
                            if linked:
                                nest_user.github_user = github_user
                                nest_user.github_user_id = github_user.id
                                UserMutations._sync_existing_user(
                                    nest_user, gh_user.login, gh_user_email
                                )
                            else:
                                refreshed_user = User.objects.filter(pk=nest_user.pk).first()
                                if (
                                    refreshed_user is not None
                                    and refreshed_user.github_user_id == github_user.id
                                ):
                                    nest_user = refreshed_user
                                    UserMutations._sync_existing_user(
                                        nest_user, gh_user.login, gh_user_email
                                    )
                                else:
                                    nest_user, created = UserMutations._create_fallback_user(
                                        github_user, gh_user.login, gh_user_email
                                    )
                                    if not created:
                                        UserMutations._sync_existing_user(
                                            nest_user, gh_user.login, gh_user_email
                                        )
                    except IntegrityError:
                        linked_user = User.objects.filter(github_user=github_user).first()
                        if linked_user is None:
                            raise
                        nest_user = linked_user
                        UserMutations._sync_existing_user(nest_user, gh_user.login, gh_user_email)
                else:
                    UserMutations._sync_existing_user(nest_user, gh_user.login, gh_user_email)

            # Log the user in and attach it to a session.
            # https://docs.djangoproject.com/en/5.2/topics/auth/default/#django.contrib.auth.login
            # https://docs.djangoproject.com/en/5.2/topics/http/sessions/
            login(info.context.request, nest_user)

            return GitHubAuthResult(
                message="Successfully authenticated with GitHub.",
                ok=True,
                user=nest_user,
            )
        except BadCredentialsException:
            return GitHubAuthResult(
                message="GitHub authentication request failed.",
                ok=False,
            )

    @strawberry.mutation
    def logout_user(self, info: Info) -> LogoutResult:
        """Logout the current user."""
        if not info.context.request.user.is_authenticated:
            return LogoutResult(
                message="User is not logged in.",
                ok=False,
            )

        # Log the user out and clear the session.
        # https://docs.djangoproject.com/en/5.2/topics/auth/default/#django.contrib.auth.logout
        logout(info.context.request)

        return LogoutResult(
            message="User logged out successfully.",
            ok=True,
        )
