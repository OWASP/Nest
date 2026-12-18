"""Nest user GraphQL Mutations."""

import logging
import uuid

import strawberry
from django.contrib.auth import login, logout
from django.db import IntegrityError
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
                nest_user, created = User.objects.get_or_create(
                    defaults={
                        "email": gh_user_email,
                        "github_user": github_user,
                    },
                    username=gh_user.login,
                )
                if (
                    not created
                    and nest_user.github_user_id is not None
                    and nest_user.github_user_id != github_user.id
                ):
                    logger.warning(
                        "Username %s is already linked to a different GitHub user; "
                        "creating fallback user for GitHub user %s.",
                        gh_user.login,
                        github_user.id,
                    )
                    fallback_username = f"{gh_user.login}_{github_user.id}"
                    if User.objects.filter(username=fallback_username).exists():
                        fallback_username = (
                            f"{gh_user.login}_{github_user.id}_{uuid.uuid4().hex[:8]}"
                        )
                    try:
                        nest_user = User.objects.create(
                            email=gh_user_email,
                            github_user=github_user,
                            username=fallback_username,
                        )
                        created = True
                    except IntegrityError:
                        existing_user = User.objects.filter(github_user=github_user).first()
                        if existing_user is not None:
                            nest_user = existing_user
                            created = False
                        else:
                            try:
                                nest_user = User.objects.create(
                                    email=gh_user_email,
                                    github_user=github_user,
                                    username=(
                                        f"{gh_user.login}_{github_user.id}_{uuid.uuid4().hex[:8]}"
                                    ),
                                )
                                created = True
                            except IntegrityError:
                                nest_user = User.objects.filter(github_user=github_user).first()
                                if nest_user is None:
                                    raise
                                created = False
            else:
                created = False

            if not created:
                update_fields = []
                original_username = nest_user.username
                if nest_user.username != gh_user.login:
                    if (
                        not User.objects.filter(username=gh_user.login)
                        .exclude(pk=nest_user.pk)
                        .exists()
                    ):
                        nest_user.username = gh_user.login
                        update_fields.append("username")
                    else:
                        logger.warning(
                            "Cannot update username to %s for user %s: username already in use.",
                            gh_user.login,
                            nest_user.pk,
                        )
                if nest_user.email != gh_user_email:
                    nest_user.email = gh_user_email
                    update_fields.append("email")
                if nest_user.github_user_id is None:
                    nest_user.github_user = github_user
                    update_fields.append("github_user")
                if update_fields:
                    try:
                        nest_user.save(update_fields=update_fields)
                    except IntegrityError:
                        if "username" not in update_fields:
                            raise
                        logger.warning(
                            "Cannot update username to %s for user %s: username already in use.",
                            gh_user.login,
                            nest_user.pk,
                        )
                        nest_user.username = original_username
                        remaining_fields = [
                            field for field in update_fields if field != "username"
                        ]
                        if remaining_fields:
                            nest_user.save(update_fields=remaining_fields)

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
