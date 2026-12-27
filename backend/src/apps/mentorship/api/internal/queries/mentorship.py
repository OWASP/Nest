"""GraphQL queries for mentorship role management."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, cast

import strawberry
from asgiref.sync import sync_to_async
from django.db.models import Prefetch

from apps.common.utils import normalize_limit
from apps.github.api.internal.nodes.issue import MERGED_PULL_REQUESTS_PREFETCH, IssueNode
from apps.github.models import Label
from apps.github.models.user import User as GithubUser
from apps.mentorship.api.internal.nodes.mentee import MenteeNode
from apps.mentorship.models import Module
from apps.mentorship.models.mentee import Mentee
from apps.mentorship.models.mentee_module import MenteeModule
from apps.mentorship.models.mentor import Mentor
from apps.mentorship.models.program_admin import ProgramAdmin

if TYPE_CHECKING:
    from apps.github.api.internal.nodes.issue import IssueNode

logger = logging.getLogger(__name__)
MAX_LIMIT = 1000


@strawberry.type
class UserRolesResult:
    """Result type for user roles query."""

    roles: list[str]


@strawberry.type
class MentorshipQuery:
    """GraphQL queries for mentorship-related data."""

    @strawberry.field
    async def is_admin(self, login: str) -> bool:
        """Check whether a GitHub login administers a mentorship program."""
        if not (login := login.strip()):
            return False

        return await ProgramAdmin.objects.filter(admin__github_user__login=login).aexists()

    @strawberry.field
    async def is_mentor(self, login: str) -> bool:
        """Check if a GitHub login is a mentor."""
        if not login or not login.strip():
            return False

        login = login.strip()

        try:
            github_user = await GithubUser.objects.aget(login=login)
        except GithubUser.DoesNotExist:
            return False

        return await Mentor.objects.filter(github_user=github_user).aexists()

    @strawberry.field
    async def is_mentee(self, login: str) -> bool:
        """Check if a GitHub login is a mentee."""
        if not login or not login.strip():
            return False

        login = login.strip()

        try:
            github_user = await GithubUser.objects.aget(login=login)
        except GithubUser.DoesNotExist:
            return False

        return await Mentee.objects.filter(github_user=github_user).aexists()

    @strawberry.field
    async def get_mentee_details(
        self,
        info: strawberry.Info,
        program_key: str,
        module_key: str,
        mentee_key: str,
    ) -> MenteeNode | None:
        """Get detailed information about a mentee in a specific module."""
        user = await info.context.request.auser()
        try:
            module = await (
                Module.objects.select_related("program")
                .only("id", "program__id", "program__status")
                .aget(key=module_key, program__key=program_key)
            )
            if not await sync_to_async(module.program.is_accessible_by)(user):
                return None

            github_user = await GithubUser.objects.only("login", "name", "avatar_url", "bio").aget(
                login=mentee_key
            )

            mentee = await Mentee.objects.only("id", "experience_level", "domains", "tags").aget(
                github_user=github_user
            )
            is_enrolled = await MenteeModule.objects.filter(mentee=mentee, module=module).aexists()

            if not is_enrolled:
                message = f"Mentee {mentee_key} is not enrolled in module {module_key}"
                logger.warning(message)
                return None

            return MenteeNode(
                id=cast("strawberry.ID", str(mentee.id)),
                login=github_user.login,
                name=github_user.name or github_user.login,
                avatar_url=github_user.avatar_url,
                bio=github_user.bio,
                experience_level=mentee.experience_level,
                domains=mentee.domains,
                tags=mentee.tags,
            )

        except (Module.DoesNotExist, GithubUser.DoesNotExist, Mentee.DoesNotExist) as e:
            message = f"Mentee details not found: {e}"
            logger.warning(message)
            return None

    @strawberry.field
    async def get_mentee_module_issues(
        self,
        info: strawberry.Info,
        program_key: str,
        module_key: str,
        mentee_key: str,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[IssueNode]:
        """Get issues assigned to a mentee in a specific module."""
        if (normalized_limit := normalize_limit(limit, MAX_LIMIT)) is None:
            return []

        offset = max(0, offset)

        user = await info.context.request.auser()
        try:
            module = await (
                Module.objects.select_related("program")
                .only("id", "program__id", "program__status")
                .aget(key=module_key, program__key=program_key)
            )
            if not await sync_to_async(module.program.is_accessible_by)(user):
                return []

            github_user = await GithubUser.objects.only("id").aget(login=mentee_key)

            mentee = await Mentee.objects.only("id").aget(github_user=github_user)
            is_enrolled = await MenteeModule.objects.filter(mentee=mentee, module=module).aexists()

            if not is_enrolled:
                message = f"Mentee {mentee_key} is not enrolled in module {module_key}"
                logger.warning(message)
                return []

            issues_qs = (
                module.issues.filter(assignees=github_user)
                .only("id", "number", "title", "state", "created_at", "url")
                .prefetch_related(
                    Prefetch(
                        "assignees",
                        queryset=GithubUser.objects.only("id", "login", "name", "avatar_url"),
                    ),
                    Prefetch("labels", queryset=Label.objects.only("id", "name")),
                    MERGED_PULL_REQUESTS_PREFETCH,
                )
                .order_by("-created_at")
            )

            return issues_qs[offset : offset + normalized_limit]

        except (Module.DoesNotExist, GithubUser.DoesNotExist, Mentee.DoesNotExist) as e:
            message = f"Mentee issues not found: {e}"
            logger.warning(message)
            return []
