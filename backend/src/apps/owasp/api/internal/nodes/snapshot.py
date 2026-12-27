"""OWASP snapshot GraphQL node."""

import strawberry
import strawberry_django
from django.db.models import Avg
from strawberry.types import Info

from apps.common.utils import normalize_limit
from apps.github.api.internal.nodes.issue import IssueNode
from apps.github.api.internal.nodes.pull_request import PullRequestNode
from apps.github.api.internal.nodes.release import ReleaseNode
from apps.github.api.internal.nodes.user import UserNode
from apps.owasp.api.internal.dataloaders.snapshot import (
    CHAPTERS_BY_SNAPSHOT_ID,
    ISSUES_BY_SNAPSHOT_ID,
    PROJECTS_BY_SNAPSHOT_ID,
    RELEASES_BY_SNAPSHOT_ID,
    USERS_BY_SNAPSHOT_ID,
)
from apps.owasp.api.internal.nodes.chapter import ChapterNode
from apps.owasp.api.internal.nodes.event import EventNode
from apps.owasp.api.internal.nodes.post import PostNode
from apps.owasp.api.internal.nodes.project import ProjectNode
from apps.owasp.api.internal.nodes.snapshot_feedback import SnapshotFeedbackNode
from apps.owasp.models.snapshot import Snapshot

MAX_LIMIT = 1000
RATING_PRECISION = 2


@strawberry_django.type(
    Snapshot,
    fields=[
        "created_at",
        "end_at",
        "start_at",
        "title",
    ],
)
class SnapshotNode(strawberry.relay.Node):
    """Snapshot node."""

    @staticmethod
    def _slice_related(queryset, limit: int, offset: int):
        """Paginate related items."""
        if (normalized_limit := normalize_limit(limit, MAX_LIMIT)) is None:
            return []
        normalized_offset = max(0, offset)
        return list(queryset[normalized_offset : normalized_offset + normalized_limit])

    @strawberry_django.field
    async def chapters(self, root: Snapshot, info: Info) -> list[ChapterNode]:
        """Resolve chapters."""
        return await info.context.owasp_dataloaders[CHAPTERS_BY_SNAPSHOT_ID].load(root.pk)

    @strawberry_django.field(only=["key"])
    def key(self, root: Snapshot) -> str:
        """Resolve key."""
        return root.key

    @strawberry_django.field
    def average_rating(self, root: Snapshot) -> float:
        """Resolve the average community rating, or 0 when there is no feedback yet."""
        average = getattr(root, "_average_rating", None)
        if average is None:
            average = root.feedback.aggregate(average=Avg("rating"))["average"]
        return round(average, RATING_PRECISION) if average is not None else 0.0

    @strawberry_django.field
    def feedback_count(self, root: Snapshot) -> int:
        """Resolve the number of feedback entries."""
        count = getattr(root, "_feedback_count", None)
        return count if count is not None else root.feedback.count()

    @strawberry_django.field
    def feedback(
        self, root: Snapshot, limit: int = 10, offset: int = 0
    ) -> list[SnapshotFeedbackNode]:
        """Resolve feedback entries, most recent first."""
        queryset = root.feedback.select_related("user__github_user").order_by("-created_at")
        return SnapshotNode._slice_related(queryset, limit, offset)

    @strawberry_django.field
    def my_feedback(self, root: Snapshot, info: Info) -> SnapshotFeedbackNode | None:
        """Resolve the current user's own feedback, if any."""
        user = info.context.request.user
        if not user.is_authenticated:
            return None
        return root.feedback.filter(user=user).first()

    @strawberry_django.field
    def events(self, root: Snapshot, limit: int = 100, offset: int = 0) -> list[EventNode]:
        """Resolve events."""
        return SnapshotNode._slice_related(root.events.order_by("-start_date"), limit, offset)

    @strawberry_django.field
    async def issues(
        self,
        root: Snapshot,
        info: Info,
        limit: int = 6,
        offset: int = 0,
        repository_names: list[str] | None = None,
    ) -> list[IssueNode]:
        """Resolve issues."""
        if (normalized_limit := normalize_limit(limit, MAX_LIMIT)) is None:
            return []
        normalized_offset = max(0, offset)
        repo_names = tuple(repository_names) if repository_names is not None else None
        if repo_names == ():
            return []
        return await info.context.owasp_dataloaders[ISSUES_BY_SNAPSHOT_ID].load(
            (root.pk, normalized_limit, normalized_offset, repo_names)
        )

    @strawberry_django.field
    def posts(self, root: Snapshot, limit: int = 100, offset: int = 0) -> list[PostNode]:
        """Resolve posts."""
        return SnapshotNode._slice_related(root.posts.order_by("-published_at"), limit, offset)

    @strawberry_django.field
    async def projects(self, root: Snapshot, info: Info) -> list[ProjectNode]:
        """Resolve projects."""
        return await info.context.owasp_dataloaders[PROJECTS_BY_SNAPSHOT_ID].load(root.pk)

    @strawberry_django.field
    def pull_requests(
        self,
        root: Snapshot,
        limit: int = 6,
        offset: int = 0,
        repository_names: list[str] | None = None,
    ) -> list[PullRequestNode]:
        """Resolve pull requests."""
        queryset = root.pull_requests.order_by("-created_at")
        if repository_names is not None:
            queryset = queryset.filter(repository__name__in=repository_names)
        return SnapshotNode._slice_related(queryset, limit, offset)

    @strawberry_django.field
    async def releases(self, root: Snapshot, info: Info) -> list[ReleaseNode]:
        """Resolve releases."""
        return await info.context.owasp_dataloaders[RELEASES_BY_SNAPSHOT_ID].load(root.pk)

    @strawberry_django.field
    async def users(
        self, root: Snapshot, info: Info, limit: int = 100, offset: int = 0
    ) -> list[UserNode]:
        """Resolve users."""
        if (normalized_limit := normalize_limit(limit, MAX_LIMIT)) is None:
            return []
        normalized_offset = max(0, offset)
        users = await info.context.owasp_dataloaders[USERS_BY_SNAPSHOT_ID].load(root.pk)
        return users[normalized_offset : normalized_offset + normalized_limit]
