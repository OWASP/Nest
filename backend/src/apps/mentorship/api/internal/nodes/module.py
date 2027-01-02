"""GraphQL nodes for Module model."""

from datetime import datetime

import strawberry
from strawberry.relay import GlobalID
from strawberry.types import Info

from apps.common.utils import normalize_limit
from apps.github.api.internal.nodes.issue import MERGED_PULL_REQUESTS_PREFETCH, IssueNode
from apps.github.api.internal.nodes.pull_request import PullRequestNode
from apps.github.api.internal.nodes.user import UserNode
from apps.github.models import Label
from apps.github.models.pull_request import PullRequest
from apps.github.models.user import User
from apps.mentorship.api.internal.nodes.enum import ExperienceLevelEnum
from apps.mentorship.api.internal.nodes.mentor import MentorNode
from apps.mentorship.api.internal.nodes.program import ProgramNode
from apps.mentorship.api.internal.utils import get_issue_pk
from apps.mentorship.models.issue_user_interest import IssueUserInterest
from apps.mentorship.models.task import Task

MAX_LIMIT = 1000


def _get_cached_module_role(module, info: Info, role: str, checker) -> bool:
    """Cache module mentor/mentee checks on the GraphQL request context."""
    context = getattr(info, "context", None)
    user = getattr(getattr(context, "request", None), "user", None)
    if context is None:
        return checker(user)

    cache = getattr(context, "module_role_cache", None)
    if not isinstance(cache, dict):
        cache = {}
        context.module_role_cache = cache

    module_key = getattr(module, "pk", getattr(module, "id", id(module)))
    user_key = getattr(user, "pk", id(user))
    key = (module_key, user_key, role)
    if key not in cache:
        cache[key] = checker(user)
    return cache[key]


def clear_module_role_cache(info: Info) -> None:
    """Clear cached module role checks for the current GraphQL request."""
    context = getattr(info, "context", None)
    if context is not None:
        context.module_role_cache = {}


@strawberry.type
class ModuleNode:
    """A GraphQL node representing a mentorship module."""

    # TODO (@arkid15r): migrate to decorator for consistency.

    id: strawberry.ID
    key: str
    name: str
    description: str
    domains: list[str] | None = None
    ended_at: datetime
    experience_level: ExperienceLevelEnum
    labels: list[str] | None = None
    mentee_can_manage_deadlines: bool = False
    order: int = 0
    program: ProgramNode | None = None
    project_id: strawberry.ID | None = None
    started_at: datetime
    tags: list[str] | None = None

    @strawberry.field
    def user_role(self) -> str | None:
        """Return the caller's role on this module when a resolver assigned one."""
        return getattr(self, "user_role", None)

    @strawberry.field
    def is_mentor(self, info: Info) -> bool:
        """Return whether the caller is a mentor of this module."""
        return _get_cached_module_role(self, info, "mentor", self.has_mentor)

    @strawberry.field
    def is_mentee(self, info: Info) -> bool:
        """Return whether the caller is an enrolled mentee of this module."""
        return _get_cached_module_role(self, info, "mentee", self.has_mentee)

    @strawberry.field
    def mentors(self) -> list[MentorNode]:
        """Get the list of mentors for this module."""
        return self.mentors.order_by("github_user__login")

    @strawberry.field
    def mentees(self) -> list[UserNode]:
        """Get the list of mentees for this module."""
        mentee_users = (
            self.menteemodule_set.select_related("mentee__github_user")
            .filter(mentee__github_user__isnull=False)
            .values_list("mentee__github_user", flat=True)
        )

        return list(User.objects.filter(id__in=mentee_users).order_by("login"))

    @strawberry.field
    def issue_mentees(self, issue_id: GlobalID) -> list[UserNode]:
        """Return mentees assigned to this module's issue identified by its Nest ID."""
        issue_ids = list(
            self.issues.filter(pk=get_issue_pk(issue_id)).values_list("id", flat=True)
        )
        if not issue_ids:
            return []

        # Get mentees assigned to tasks for this issue
        mentee_users = (
            Task.objects.filter(module=self, issue_id__in=issue_ids, assignee__isnull=False)
            .select_related("assignee")
            .values_list("assignee", flat=True)
            .distinct()
        )

        return list(User.objects.filter(id__in=mentee_users).order_by("login"))

    @strawberry.field
    def project_name(self) -> str | None:
        """Get the project name for this module."""
        return self.project.name if self.project else None

    @strawberry.field
    def issues(
        self, info: Info, limit: int = 20, offset: int = 0, label: str | None = None
    ) -> list[IssueNode]:
        """Return paginated issues linked to this module, optionally filtered by label."""
        user = info.context.request.user
        is_admin_or_mentor = self.program and (
            self.program.has_admin(user)
            or _get_cached_module_role(self, info, "mentor", self.has_mentor)
        )
        is_mentee = _get_cached_module_role(self, info, "mentee", self.has_mentee)
        if not is_admin_or_mentor and not is_mentee:
            return []

        info.context.current_module = self

        # BULK load data
        deadline_rows = (
            Task.objects.filter(module=self, deadline_at__isnull=False)
            .order_by("issue_id", "-assigned_at")
            .values("issue_id", "deadline_at")
        )
        assigned_rows = (
            Task.objects.filter(module=self, assigned_at__isnull=False)
            .order_by("issue_id", "-assigned_at")
            .values("issue_id", "assigned_at")
        )

        deadline_map = {}
        assigned_map = {}

        for row in deadline_rows:
            issue_pk = row["issue_id"]
            if issue_pk not in deadline_map:
                deadline_map[issue_pk] = row["deadline_at"]
        for row in assigned_rows:
            issue_pk = row["issue_id"]
            if issue_pk not in assigned_map:
                assigned_map[issue_pk] = row["assigned_at"]

        info.context.task_deadlines_by_issue = deadline_map
        info.context.task_assigned_at_by_issue = assigned_map
        if (normalized_limit := normalize_limit(limit, MAX_LIMIT)) is None:
            return []

        offset = max(0, offset)

        queryset = self.issues.select_related("repository", "author").prefetch_related(
            "assignees",
            "labels",
            MERGED_PULL_REQUESTS_PREFETCH,
        )

        if is_mentee and not is_admin_or_mentor:
            github_user = getattr(user, "github_user", None)
            if github_user is None:
                return []
            queryset = queryset.filter(assignees=github_user)

        if label and label != "all":
            queryset = queryset.filter(labels__name=label)

        return list(queryset.order_by("-updated_at")[offset : offset + normalized_limit])

    @strawberry.field
    def issues_count(self, info: Info, label: str | None = None) -> int:
        """Return the count of issues visible to the caller, optionally filtered by label."""
        user = info.context.request.user
        is_admin_or_mentor = self.program and (
            self.program.has_admin(user)
            or _get_cached_module_role(self, info, "mentor", self.has_mentor)
        )
        is_mentee = _get_cached_module_role(self, info, "mentee", self.has_mentee)
        if not is_admin_or_mentor and not is_mentee:
            return 0

        queryset = self.issues

        if is_mentee and not is_admin_or_mentor:
            github_user = getattr(user, "github_user", None)
            if github_user is None:
                return 0
            queryset = queryset.filter(assignees=github_user)

        if label and label != "all":
            queryset = queryset.filter(labels__name=label)

        return queryset.count()

    @strawberry.field
    def available_labels(self) -> list[str]:
        """Return all unique labels from issues linked to this module."""
        label_names = (
            Label.objects.filter(issue__mentorship_modules=self)
            .values_list("name", flat=True)
            .distinct()
        )

        return sorted(label_names)

    @strawberry.field
    def issue_by_id(self, info: Info, issue_id: GlobalID) -> IssueNode | None:
        """Return a single issue by its Nest ID within this module's linked issues."""
        user = info.context.request.user
        is_admin_or_mentor = self.program and (
            self.program.has_admin(user)
            or _get_cached_module_role(self, info, "mentor", self.has_mentor)
        )
        is_mentee = _get_cached_module_role(self, info, "mentee", self.has_mentee)
        if not is_admin_or_mentor and not is_mentee:
            return None

        info.context.current_module = self

        issues = (
            self.issues.select_related("repository", "author")
            .prefetch_related(
                "assignees",
                "labels",
                MERGED_PULL_REQUESTS_PREFETCH,
            )
            .filter(pk=get_issue_pk(issue_id))
        )

        if is_mentee and not is_admin_or_mentor:
            github_user = getattr(user, "github_user", None)
            if github_user is None:
                return None
            issues = issues.filter(assignees=github_user)

        return issues.first()

    @strawberry.field
    def interested_users(self, issue_id: GlobalID) -> list[UserNode]:
        """Return users interested in this module's issue identified by its Nest ID."""
        issue_ids = list(
            self.issues.filter(pk=get_issue_pk(issue_id)).values_list("id", flat=True)
        )
        if not issue_ids:
            return []
        interests = (
            IssueUserInterest.objects.select_related("user")
            .filter(module=self, issue_id__in=issue_ids)
            .order_by("user__login")
        )
        return [i.user for i in interests]

    @strawberry.field
    def task_deadline(self, info: Info, issue_id: GlobalID) -> datetime | None:
        """Return the deadline for the latest assigned task linked to this module and issue."""
        mapping = getattr(info.context, "task_deadlines_by_issue", None)
        if mapping is not None:
            return mapping.get(get_issue_pk(issue_id))

        # fallback (single issue query)
        return (
            Task.objects.filter(
                module=self,
                issue_id=get_issue_pk(issue_id),
                deadline_at__isnull=False,
            )
            .order_by("-assigned_at")
            .values_list("deadline_at", flat=True)
            .first()
        )

    @strawberry.field
    def task_assigned_at(self, info: Info, issue_id: GlobalID) -> datetime | None:
        """Return the latest assignment time for tasks linked to this module and issue."""
        mapping = getattr(info.context, "task_assigned_at_by_issue", None)
        if mapping is not None:
            return mapping.get(get_issue_pk(issue_id))

        return (
            Task.objects.filter(
                module=self,
                issue_id=get_issue_pk(issue_id),
                assigned_at__isnull=False,
            )
            .order_by("-assigned_at")
            .values_list("assigned_at", flat=True)
            .first()
        )

    @strawberry.field
    def recent_pull_requests(self, limit: int = 4, offset: int = 0) -> list[PullRequestNode]:
        """Return recent pull requests linked to issues in this module."""
        if (normalized_limit := normalize_limit(limit, MAX_LIMIT)) is None:
            return []

        offset = max(0, offset)

        issue_ids = self.issues.values_list("id", flat=True)
        return list(
            PullRequest.objects.filter(related_issues__id__in=issue_ids)
            .select_related("author")
            .distinct()
            .order_by("-created_at")[offset : offset + normalized_limit]
        )


@strawberry.input
class CreateModuleInput:
    """Input for creating a mentorship module."""

    name: str
    description: str
    domains: list[str] = strawberry.field(default_factory=list)
    ended_at: datetime
    experience_level: ExperienceLevelEnum
    labels: list[str] = strawberry.field(default_factory=list)
    mentor_logins: list[str] | None = None
    program_key: str
    project_name: str
    project_id: strawberry.ID
    started_at: datetime
    tags: list[str] = strawberry.field(default_factory=list)
    mentee_can_manage_deadlines: bool = False


@strawberry.input
class UpdateModuleInput:
    """Input for updating a mentorship module."""

    key: str
    program_key: str
    name: str
    description: str
    domains: list[str] = strawberry.field(default_factory=list)
    ended_at: datetime
    experience_level: ExperienceLevelEnum
    labels: list[str] = strawberry.field(default_factory=list)
    mentor_logins: list[str] | None = None
    project_id: strawberry.ID
    project_name: str
    started_at: datetime
    tags: list[str] = strawberry.field(default_factory=list)
    mentee_can_manage_deadlines: bool | None = None


@strawberry.input
class ReorderModulesInput:
    """Input for reordering modules within a program."""

    program_key: str
    module_keys: list[str]
