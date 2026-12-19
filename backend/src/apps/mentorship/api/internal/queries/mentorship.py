"""GraphQL queries for mentorship role management."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, time, timedelta
from enum import Enum
from typing import cast

import strawberry
from django.db.models import Count, OuterRef, Prefetch, Q, QuerySet, Subquery
from django.utils import timezone

from apps.common.utils import normalize_limit
from apps.github.api.internal.nodes.issue import MERGED_PULL_REQUESTS_PREFETCH, IssueNode
from apps.github.models import Issue, Label
from apps.github.models.user import User as GithubUser
from apps.mentorship.api.internal.nodes.mentee import MenteeNode
from apps.mentorship.models import Module
from apps.mentorship.models.mentee import Mentee
from apps.mentorship.models.mentee_module import MenteeModule
from apps.mentorship.models.mentor import Mentor
from apps.mentorship.models.program_admin import ProgramAdmin
from apps.mentorship.models.task import Task

logger = logging.getLogger(__name__)
MAX_LIMIT = 1000


@strawberry.enum
class MenteeIssueStatus(Enum):
    """Status filters for mentee assignments."""

    OPEN = Issue.IssueState.OPEN
    CLOSED = Issue.IssueState.CLOSED


@strawberry.enum
class MenteeIssueDeadlineCategory(Enum):
    """Deadline filters for mentee assignments."""

    OVERDUE = "overdue"
    DUE_SOON = "due-soon"
    UPCOMING = "upcoming"
    NO_DEADLINE = "no-deadline"


@strawberry.type
class MenteeIssueRow:
    """GitHub issue and deadline for the selected mentee and module."""

    issue: IssueNode
    task_deadline: datetime | None


@strawberry.type
class MenteeIssuePage:
    """Page of assignments with filtered and unfiltered counts."""

    items: list[MenteeIssueRow] = strawberry.field(default_factory=list)
    total_count: int = 0
    open_count: int = 0
    closed_count: int = 0
    matching_count: int = 0


def _get_mentee_module(
    info: strawberry.Info, program_key: str, module_key: str, mentee_key: str
) -> tuple[Module, GithubUser] | None:
    """Return the accessible module and its enrolled mentee's GitHub user."""
    try:
        module = (
            Module.objects.select_related("program")
            .only("id", "program__id", "program__status")
            .get(key=module_key, program__key=program_key)
        )
        if not module.program.is_accessible_by(info.context.request.user):
            return None

        github_user = GithubUser.objects.only("id").get(login=mentee_key)
        mentee = Mentee.objects.only("id").get(github_user=github_user)
        if MenteeModule.objects.filter(mentee=mentee, module=module).exists():
            return module, github_user

        logger.warning("Mentee %s is not enrolled in module %s", mentee_key, module_key)
    except (Module.DoesNotExist, GithubUser.DoesNotExist, Mentee.DoesNotExist) as e:
        logger.warning("Mentee issues not found: %s", e)

    return None


def _prefetch_issue_rows(issues: QuerySet[Issue]) -> QuerySet[Issue]:
    """Load the issue fields used by the mentorship assignment lists."""
    return issues.only("id", "number", "title", "state", "created_at", "url").prefetch_related(
        Prefetch(
            "assignees",
            queryset=GithubUser.objects.only("id", "login", "name", "avatar_url"),
        ),
        Prefetch("labels", queryset=Label.objects.only("id", "name")),
        MERGED_PULL_REQUESTS_PREFETCH,
    )


def _deadline_filter(category: MenteeIssueDeadlineCategory) -> Q:
    """Match the profile's deadline categories using UTC calendar dates."""
    today = datetime.combine(timezone.now().astimezone(UTC).date(), time.min, tzinfo=UTC)
    upcoming = today + timedelta(days=8)
    if category == MenteeIssueDeadlineCategory.OVERDUE:
        return Q(profile_deadline__lt=today)
    if category == MenteeIssueDeadlineCategory.DUE_SOON:
        return Q(profile_deadline__gte=today, profile_deadline__lt=upcoming)
    if category == MenteeIssueDeadlineCategory.UPCOMING:
        return Q(profile_deadline__gte=upcoming)
    return Q(profile_deadline__isnull=True)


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

        if (scope := _get_mentee_module(info, program_key, module_key, mentee_key)) is None:
            return []

        module, github_user = scope
        issues = _prefetch_issue_rows(module.issues.filter(assignees=github_user)).order_by(
            "-created_at", "-pk"
        )
        return cast("list[IssueNode]", list(issues[offset : offset + normalized_limit]))

    @strawberry.field
    def get_mentee_module_issues_page(
        self,
        info: strawberry.Info,
        program_key: str,
        module_key: str,
        mentee_key: str,
        *,
        limit: int = 20,
        offset: int = 0,
        status: MenteeIssueStatus | None = None,
        deadline_category: MenteeIssueDeadlineCategory | None = None,
    ) -> MenteeIssuePage:
        """Return a filtered page and counts for the mentee's module assignments."""
        if (normalized_limit := normalize_limit(limit, MAX_LIMIT)) is None:
            return MenteeIssuePage()
        if (scope := _get_mentee_module(info, program_key, module_key, mentee_key)) is None:
            return MenteeIssuePage()

        module, github_user = scope
        assignments = module.issues.filter(assignees=github_user)
        counts = assignments.aggregate(
            total_count=Count("pk"),
            open_count=Count("pk", filter=Q(state=Issue.IssueState.OPEN)),
            closed_count=Count("pk", filter=Q(state=Issue.IssueState.CLOSED)),
        )
        deadline = (
            Task.objects.filter(issue_id=OuterRef("pk"), module=module, assignee=github_user)
            .order_by()
            .values("deadline_at")[:1]
        )
        matching = assignments.annotate(profile_deadline=Subquery(deadline))
        if status is not None:
            matching = matching.filter(state=status.value)
        if deadline_category is not None:
            matching = matching.filter(_deadline_filter(deadline_category))

        count_key = f"{status.value}_count" if status is not None else "total_count"
        matching_count = matching.count() if deadline_category is not None else counts[count_key]
        offset = max(0, offset)
        issues = _prefetch_issue_rows(matching).order_by("-created_at", "-pk")[
            offset : offset + normalized_limit
        ]
        return MenteeIssuePage(
            items=[
                MenteeIssueRow(
                    issue=cast("IssueNode", issue),
                    task_deadline=issue.profile_deadline,  # type: ignore[attr-defined]
                )
                for issue in issues
            ],
            matching_count=matching_count,
            **counts,
        )
