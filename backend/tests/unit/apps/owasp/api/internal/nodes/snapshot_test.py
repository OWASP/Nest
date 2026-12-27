"""Test cases for SnapshotNode."""

from unittest.mock import AsyncMock, MagicMock

import pytest
import strawberry

from apps.owasp.api.internal.dataloaders.snapshot import (
    CHAPTERS_BY_SNAPSHOT_ID,
    ISSUES_BY_SNAPSHOT_ID,
    PROJECTS_BY_SNAPSHOT_ID,
    RELEASES_BY_SNAPSHOT_ID,
    USERS_BY_SNAPSHOT_ID,
)
from apps.owasp.api.internal.nodes.snapshot import MAX_LIMIT, SnapshotNode
from apps.owasp.models.snapshot import Snapshot
from tests.unit.apps.common.graphql_node_base_test import GraphQLNodeBaseTest

PAGINATED_FIELDS = ("events", "feedback", "posts", "pull_requests")


class TestSnapshotNode(GraphQLNodeBaseTest):
    """Test cases for SnapshotNode."""

    def test_snapshot_node_inheritance(self):
        """Test SnapshotNode has strawberry definition."""
        assert hasattr(SnapshotNode, "__strawberry_definition__")

    def test_meta_configuration(self):
        """Test expected fields are present."""
        field_names = {field.name for field in SnapshotNode.__strawberry_definition__.fields}
        expected_field_names = {
            "average_rating",
            "chapters",
            "created_at",
            "end_at",
            "events",
            "feedback",
            "feedback_count",
            "issues",
            "key",
            "my_feedback",
            "posts",
            "projects",
            "pull_requests",
            "releases",
            "start_at",
            "title",
            "users",
        }
        assert expected_field_names.issubset(field_names)


class TestSnapshotNodeResolvers:
    """Test SnapshotNode resolver execution."""

    def _get_resolver(self, field_name):
        """Get the resolver function for a field."""
        for field in SnapshotNode.__strawberry_definition__.fields:
            if field.name == field_name:
                return field.base_resolver.wrapped_func if field.base_resolver else None
        return None

    def _make_snapshot_with_ordered_items(self, field_name, items):
        """Return a snapshot mock whose ordered queryset for field_name is items."""
        mock_snapshot = MagicMock()
        manager = getattr(mock_snapshot, field_name)
        if field_name == "feedback":
            manager = manager.select_related.return_value
        manager.order_by.return_value = items
        return mock_snapshot

    @pytest.mark.parametrize("field_name", PAGINATED_FIELDS)
    def test_paginated_resolver_applies_limit_and_offset(self, field_name):
        """Test paginated resolvers return only the requested window."""
        resolver = self._get_resolver(field_name)
        mock_snapshot = self._make_snapshot_with_ordered_items(field_name, list(range(10)))

        assert resolver(None, mock_snapshot, limit=3, offset=2) == [2, 3, 4]

    @pytest.mark.parametrize("field_name", PAGINATED_FIELDS)
    def test_paginated_resolver_clamps_negative_offset(self, field_name):
        """Test paginated resolvers treat a negative offset as zero."""
        resolver = self._get_resolver(field_name)
        mock_snapshot = self._make_snapshot_with_ordered_items(field_name, list(range(10)))

        assert resolver(None, mock_snapshot, limit=2, offset=-5) == [0, 1]

    @pytest.mark.parametrize("field_name", PAGINATED_FIELDS)
    def test_paginated_resolver_caps_limit(self, field_name):
        """Test paginated resolvers cap the limit at MAX_LIMIT."""
        resolver = self._get_resolver(field_name)
        items = list(range(MAX_LIMIT + 5))
        mock_snapshot = self._make_snapshot_with_ordered_items(field_name, items)

        assert resolver(None, mock_snapshot, limit=MAX_LIMIT + 5) == items[:MAX_LIMIT]

    @pytest.mark.parametrize("limit", [0, -1])
    @pytest.mark.parametrize("field_name", PAGINATED_FIELDS)
    def test_paginated_resolver_invalid_limit(self, field_name, limit):
        """Test paginated resolvers return an empty list for a non-positive limit."""
        resolver = self._get_resolver(field_name)
        mock_snapshot = self._make_snapshot_with_ordered_items(field_name, list(range(10)))

        assert resolver(None, mock_snapshot, limit=limit) == []

    def test_key_resolver(self):
        """Test key resolver returns snapshot key."""
        resolver = self._get_resolver("key")
        mock_snapshot = MagicMock()
        mock_snapshot.key = "2025-02"

        result = resolver(None, mock_snapshot)

        assert result == "2025-02"

    @pytest.mark.asyncio
    async def test_chapters_resolver_uses_dataloader(self):
        """Test chapters resolver delegates to the chapters dataloader."""
        mock_snapshot = MagicMock(spec=Snapshot)
        mock_chapter1 = MagicMock()
        mock_chapter2 = MagicMock()

        resolver = self._get_resolver("chapters")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=[mock_chapter1, mock_chapter2])
        info.context.owasp_dataloaders = {CHAPTERS_BY_SNAPSHOT_ID: mock_dataloader}

        result = await resolver(None, mock_snapshot, info)

        mock_dataloader.load.assert_called_once_with(mock_snapshot.pk)
        assert result == [mock_chapter1, mock_chapter2]

    def test_events_resolver(self):
        """Test events resolver returns ordered events."""
        resolver = self._get_resolver("events")
        mock_snapshot = MagicMock()
        mock_events = [MagicMock(), MagicMock()]
        mock_snapshot.events.order_by.return_value = mock_events

        result = resolver(None, mock_snapshot)

        mock_snapshot.events.order_by.assert_called_once_with("-start_date")
        assert result == mock_events

    @pytest.mark.asyncio
    async def test_issues_resolver_uses_dataloader(self):
        """Test issues resolver delegates to the issues dataloader."""
        mock_snapshot = MagicMock(spec=Snapshot)
        mock_issue1 = MagicMock()
        mock_issue2 = MagicMock()

        resolver = self._get_resolver("issues")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=[mock_issue1, mock_issue2])
        info.context.owasp_dataloaders = {ISSUES_BY_SNAPSHOT_ID: mock_dataloader}

        result = await resolver(None, mock_snapshot, info)

        mock_dataloader.load.assert_called_once_with((mock_snapshot.pk, 6, 0, None))
        assert result == [mock_issue1, mock_issue2]

    @pytest.mark.asyncio
    async def test_issues_resolver_applies_limit_and_offset(self):
        """Test issues resolver passes normalized limit and offset to the dataloader."""
        mock_snapshot = MagicMock(spec=Snapshot)
        resolver = self._get_resolver("issues")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=["issue"])
        info.context.owasp_dataloaders = {ISSUES_BY_SNAPSHOT_ID: mock_dataloader}

        result = await resolver(None, mock_snapshot, info, limit=3, offset=2)

        mock_dataloader.load.assert_called_once_with((mock_snapshot.pk, 3, 2, None))
        assert result == ["issue"]

    @pytest.mark.asyncio
    async def test_issues_resolver_clamps_negative_offset_and_caps_limit(self):
        """Test issues resolver clamps negative offset to 0 and caps limit at MAX_LIMIT."""
        mock_snapshot = MagicMock(spec=Snapshot)
        resolver = self._get_resolver("issues")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=[])
        info.context.owasp_dataloaders = {ISSUES_BY_SNAPSHOT_ID: mock_dataloader}

        await resolver(None, mock_snapshot, info, limit=MAX_LIMIT + 5, offset=-5)

        mock_dataloader.load.assert_called_once_with((mock_snapshot.pk, MAX_LIMIT, 0, None))

    @pytest.mark.parametrize("limit", [0, -1])
    @pytest.mark.asyncio
    async def test_issues_resolver_invalid_limit(self, limit):
        """Test issues resolver returns empty list for non-positive limit."""
        mock_snapshot = MagicMock(spec=Snapshot)
        resolver = self._get_resolver("issues")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        info.context.owasp_dataloaders = {ISSUES_BY_SNAPSHOT_ID: mock_dataloader}

        result = await resolver(None, mock_snapshot, info, limit=limit)

        assert result == []
        mock_dataloader.load.assert_not_called()

    @pytest.mark.asyncio
    async def test_issues_resolver_with_repository_names(self):
        """Test issues resolver filters by repository_names via dataloader."""
        mock_snapshot = MagicMock(spec=Snapshot)
        resolver = self._get_resolver("issues")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=["filtered_issue"])
        info.context.owasp_dataloaders = {ISSUES_BY_SNAPSHOT_ID: mock_dataloader}

        result = await resolver(None, mock_snapshot, info, repository_names=["nest"])

        mock_dataloader.load.assert_called_once_with((mock_snapshot.pk, 6, 0, ("nest",)))
        assert result == ["filtered_issue"]

    @pytest.mark.asyncio
    async def test_issues_resolver_with_empty_repository_names(self):
        """Test issues resolver returns empty list for empty repository_names."""
        mock_snapshot = MagicMock(spec=Snapshot)
        resolver = self._get_resolver("issues")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        info.context.owasp_dataloaders = {ISSUES_BY_SNAPSHOT_ID: mock_dataloader}

        result = await resolver(None, mock_snapshot, info, repository_names=[])

        assert result == []
        mock_dataloader.load.assert_not_called()

    def test_posts_resolver(self):
        """Test posts resolver returns ordered posts."""
        resolver = self._get_resolver("posts")
        mock_snapshot = MagicMock()
        mock_posts = [MagicMock(), MagicMock()]
        mock_snapshot.posts.order_by.return_value = mock_posts

        result = resolver(None, mock_snapshot)

        mock_snapshot.posts.order_by.assert_called_once_with("-published_at")
        assert result == mock_posts

    @pytest.mark.asyncio
    async def test_projects_resolver_uses_dataloader(self):
        """Test projects resolver delegates to the projects dataloader."""
        mock_snapshot = MagicMock(spec=Snapshot)
        mock_project1 = MagicMock()
        mock_project2 = MagicMock()

        resolver = self._get_resolver("projects")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=[mock_project1, mock_project2])
        info.context.owasp_dataloaders = {PROJECTS_BY_SNAPSHOT_ID: mock_dataloader}

        result = await resolver(None, mock_snapshot, info)

        mock_dataloader.load.assert_called_once_with(mock_snapshot.pk)
        assert result == [mock_project1, mock_project2]

    def test_pull_requests_resolver(self):
        """Test pull_requests resolver returns ordered pull requests."""
        resolver = self._get_resolver("pull_requests")
        mock_snapshot = MagicMock()
        mock_prs = [MagicMock(), MagicMock()]
        mock_snapshot.pull_requests.order_by.return_value = mock_prs

        result = resolver(None, mock_snapshot)

        mock_snapshot.pull_requests.order_by.assert_called_once_with("-created_at")
        assert result == mock_prs

    def test_pull_requests_resolver_with_repository_names(self):
        """Test pull_requests resolver filters by repository_names."""
        resolver = self._get_resolver("pull_requests")
        mock_snapshot = MagicMock()
        order_mock = mock_snapshot.pull_requests.order_by.return_value
        filter_mock = order_mock.filter.return_value
        filter_mock.__getitem__.return_value = ["filtered_pr"]

        result = resolver(None, mock_snapshot, repository_names=["nest"])

        order_mock.filter.assert_called_once_with(repository__name__in=["nest"])
        assert result == ["filtered_pr"]

    def test_pull_requests_resolver_with_empty_repository_names(self):
        """Test pull_requests resolver filters with empty repository_names list."""
        resolver = self._get_resolver("pull_requests")
        mock_snapshot = MagicMock()
        order_mock = mock_snapshot.pull_requests.order_by.return_value
        filter_mock = order_mock.filter.return_value
        filter_mock.__getitem__.return_value = []

        result = resolver(None, mock_snapshot, repository_names=[])

        order_mock.filter.assert_called_once_with(repository__name__in=[])
        assert result == []

    @pytest.mark.asyncio
    async def test_releases_resolver_uses_dataloader(self):
        """Test releases resolver delegates to the releases dataloader."""
        mock_snapshot = MagicMock(spec=Snapshot)
        mock_release1 = MagicMock()
        mock_release2 = MagicMock()

        resolver = self._get_resolver("releases")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=[mock_release1, mock_release2])
        info.context.owasp_dataloaders = {RELEASES_BY_SNAPSHOT_ID: mock_dataloader}

        result = await resolver(None, mock_snapshot, info)

        mock_dataloader.load.assert_called_once_with(mock_snapshot.pk)
        assert result == [mock_release1, mock_release2]

    @pytest.mark.asyncio
    async def test_users_resolver_uses_dataloader(self):
        """Test users resolver delegates to the users dataloader."""
        mock_snapshot = MagicMock(spec=Snapshot)
        mock_user1 = MagicMock()
        mock_user2 = MagicMock()

        resolver = self._get_resolver("users")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=[mock_user1, mock_user2])
        info.context.owasp_dataloaders = {USERS_BY_SNAPSHOT_ID: mock_dataloader}

        result = await resolver(None, mock_snapshot, info)

        mock_dataloader.load.assert_called_once_with(mock_snapshot.pk)
        assert result == [mock_user1, mock_user2]

    @pytest.mark.asyncio
    async def test_users_resolver_applies_limit_and_offset(self):
        """Test users resolver slices dataloader results with limit and offset."""
        mock_snapshot = MagicMock(spec=Snapshot)
        resolver = self._get_resolver("users")
        info = MagicMock(spec=strawberry.Info)
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=list(range(10)))
        info.context.owasp_dataloaders = {USERS_BY_SNAPSHOT_ID: mock_dataloader}

        assert await resolver(None, mock_snapshot, info, limit=3, offset=2) == [2, 3, 4]
        assert await resolver(None, mock_snapshot, info, limit=2, offset=-5) == [0, 1]

    @pytest.mark.asyncio
    async def test_users_resolver_caps_limit_and_handles_invalid_limit(self):
        """Test users resolver caps limit at MAX_LIMIT and returns [] for invalid limit."""
        mock_snapshot = MagicMock(spec=Snapshot)
        resolver = self._get_resolver("users")
        info = MagicMock(spec=strawberry.Info)
        items = list(range(MAX_LIMIT + 5))
        mock_dataloader = AsyncMock()
        mock_dataloader.load = AsyncMock(return_value=items)
        info.context.owasp_dataloaders = {USERS_BY_SNAPSHOT_ID: mock_dataloader}

        assert await resolver(None, mock_snapshot, info, limit=MAX_LIMIT + 5) == items[:MAX_LIMIT]
        assert await resolver(None, mock_snapshot, info, limit=0) == []
        assert await resolver(None, mock_snapshot, info, limit=-1) == []

    def test_average_rating_resolver(self):
        """Test average_rating resolver rounds the aggregated average."""
        resolver = self._get_resolver("average_rating")
        mock_snapshot = MagicMock()
        del mock_snapshot._average_rating
        mock_snapshot.feedback.aggregate.return_value = {"average": 4.333333}

        assert resolver(None, mock_snapshot) == 4.33

    def test_average_rating_resolver_without_feedback(self):
        """Test average_rating resolver returns 0 when there is no feedback."""
        resolver = self._get_resolver("average_rating")
        mock_snapshot = MagicMock()
        del mock_snapshot._average_rating
        mock_snapshot.feedback.aggregate.return_value = {"average": None}

        assert resolver(None, mock_snapshot) == 0.0

    def test_feedback_count_resolver(self):
        """Test feedback_count resolver returns the number of entries."""
        resolver = self._get_resolver("feedback_count")
        mock_snapshot = MagicMock()
        del mock_snapshot._feedback_count
        mock_snapshot.feedback.count.return_value = 7

        assert resolver(None, mock_snapshot) == 7

    def test_average_rating_resolver_uses_annotated_value(self):
        """Test average_rating resolver uses pre-annotated value without querying."""
        resolver = self._get_resolver("average_rating")
        mock_snapshot = MagicMock()
        mock_snapshot._average_rating = 4.25

        result = resolver(None, mock_snapshot)

        assert result == 4.25
        mock_snapshot.feedback.aggregate.assert_not_called()

    def test_feedback_count_resolver_uses_annotated_value(self):
        """Test feedback_count resolver uses pre-annotated value without querying."""
        resolver = self._get_resolver("feedback_count")
        mock_snapshot = MagicMock()
        mock_snapshot._feedback_count = 12

        result = resolver(None, mock_snapshot)

        assert result == 12
        mock_snapshot.feedback.count.assert_not_called()

    def test_feedback_resolver(self):
        """Test feedback resolver returns entries newest first."""
        resolver = self._get_resolver("feedback")
        mock_snapshot = MagicMock()
        mock_feedback = [MagicMock(), MagicMock()]
        select_related_mock = mock_snapshot.feedback.select_related.return_value
        select_related_mock.order_by.return_value.__getitem__.return_value = mock_feedback

        result = resolver(None, mock_snapshot)

        mock_snapshot.feedback.select_related.assert_called_once_with("user__github_user")
        select_related_mock.order_by.assert_called_once_with("-created_at")
        assert result == mock_feedback

    def test_my_feedback_resolver(self):
        """Test my_feedback resolver returns the requesting user's entry."""
        resolver = self._get_resolver("my_feedback")
        mock_snapshot = MagicMock()
        mock_feedback = MagicMock()
        mock_snapshot.feedback.filter.return_value.first.return_value = mock_feedback
        info = MagicMock()
        info.context.request.user.is_authenticated = True

        result = resolver(None, mock_snapshot, info)

        mock_snapshot.feedback.filter.assert_called_once_with(user=info.context.request.user)
        assert result == mock_feedback

    def test_my_feedback_resolver_anonymous(self):
        """Test my_feedback resolver returns None for anonymous users."""
        resolver = self._get_resolver("my_feedback")
        mock_snapshot = MagicMock()
        info = MagicMock()
        info.context.request.user.is_authenticated = False

        assert resolver(None, mock_snapshot, info) is None
        mock_snapshot.feedback.filter.assert_not_called()
