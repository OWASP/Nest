"""GraphQL queries for mentorship role management."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, cast

import strawberry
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
from apps.mentorship.models.task import Task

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
    def is_admin(self, login: str) -> bool:
        """Check whether a GitHub login administers a mentorship program."""
        if not (login := login.strip()):
            return False

        return ProgramAdmin.objects.filter(admin__github_user__login=login).exists()

    @strawberry.field
    def is_mentor(self, login: str) -> bool:
        """Check if a GitHub login is a mentor."""
        if not login or not login.strip():
            return False

        login = login.strip()

        try:
            github_user = GithubUser.objects.get(login=login)
        except GithubUser.DoesNotExist:
            return False

        return Mentor.objects.filter(github_user=github_user).exists()

    @strawberry.field
    def is_mentee(self, login: str) -> bool:
        """Check if a GitHub login is a mentee."""
        if not login or not login.strip():
            return False

        login = login.strip()

        try:
            github_user = GithubUser.objects.get(login=login)
        except GithubUser.DoesNotExist:
            return False

        return Mentee.objects.filter(github_user=github_user).exists()

    @strawberry.field
    def get_mentee_details(
        self,
        info: strawberry.Info,
        program_key: str,
        module_key: str,
        mentee_key: str,
    ) -> MenteeNode | None:
        """Get detailed information about a mentee in a specific module."""
        try:
            module = (
                Module.objects.select_related("program")
                .only("id", "program__id", "program__status")
                .get(key=module_key, program__key=program_key)
            )
            if not module.program.is_accessible_by(info.context.request.user):
                return None

            github_user = GithubUser.objects.only("login", "name", "avatar_url", "bio").get(
                login=mentee_key
            )

            mentee = Mentee.objects.only("id", "experience_level", "domains", "tags").get(
                github_user=github_user
            )
            is_enrolled = MenteeModule.objects.filter(mentee=mentee, module=module).exists()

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
    def get_mentee_module_issues(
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

        try:
            module = (
                Module.objects.select_related("program")
                .only("id", "program__id", "program__status")
                .get(key=module_key, program__key=program_key)
            )
            if not module.program.is_accessible_by(info.context.request.user):
                return []

            github_user = GithubUser.objects.only("id").get(login=mentee_key)

            mentee = Mentee.objects.only("id").get(github_user=github_user)
            is_enrolled = MenteeModule.objects.filter(mentee=mentee, module=module).exists()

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
            issues = list(issues_qs[offset : offset + normalized_limit])

            deadline_map = {}
            if issues:
                deadline_rows = (
                    Task.objects.filter(
                        module=module,
                        assignee=github_user,
                        issue_id__in=[issue.id for issue in issues],
                        deadline_at__isnull=False,
                    )
                    .order_by("issue_id", "-assigned_at")
                    .values("issue_id", "deadline_at")
                )
                for row in deadline_rows:
                    issue_pk = row["issue_id"]
                    if issue_pk not in deadline_map:
                        deadline_map[issue_pk] = row["deadline_at"]
                for issue in issues:
                    issue.__dict__["mentee_task_deadline"] = deadline_map.get(issue.id)

        except (Module.DoesNotExist, GithubUser.DoesNotExist, Mentee.DoesNotExist) as e:
            message = f"Mentee issues not found: {e}"
            logger.warning(message)
            return []
        else:
            return issues
