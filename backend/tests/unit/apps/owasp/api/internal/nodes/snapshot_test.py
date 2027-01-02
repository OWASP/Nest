"""Test cases for SnapshotNode."""

from unittest.mock import MagicMock

import pytest

from apps.github.api.internal.nodes.issue import MERGED_PULL_REQUESTS_PREFETCH
from apps.owasp.api.internal.nodes.snapshot import MAX_LIMIT, SnapshotNode
from tests.unit.apps.common.graphql_node_base_test import GraphQLNodeBaseTest

PAGINATED_FIELDS = ("events", "feedback", "issues", "posts", "pull_requests", "users")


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
        elif field_name == "issues":
            manager = manager.prefetch_related.return_value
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

    def test_events_resolver(self):
        """Test events resolver returns ordered events."""
        resolver = self._get_resolver("events")
        mock_snapshot = MagicMock()
        mock_events = [MagicMock(), MagicMock()]
        mock_snapshot.events.order_by.return_value = mock_events

        result = resolver(None, mock_snapshot)

        mock_snapshot.events.order_by.assert_called_once_with("-start_date")
        assert result == mock_events

    def test_issues_resolver(self):
        """Test issues resolver returns ordered issues."""
        resolver = self._get_resolver("issues")
        mock_snapshot = MagicMock()
        mock_issues = [MagicMock(), MagicMock()]
        prefetch_mock = mock_snapshot.issues.prefetch_related.return_value
        prefetch_mock.order_by.return_value.__getitem__.return_value = mock_issues

        result = resolver(None, mock_snapshot)

        mock_snapshot.issues.prefetch_related.assert_called_once_with(
            MERGED_PULL_REQUESTS_PREFETCH
        )
        prefetch_mock.order_by.assert_called_once_with("-created_at")
        assert result == mock_issues

    def test_issues_resolver_with_repository_ids(self):
        """Test issues resolver filters by repository_ids."""
        resolver = self._get_resolver("issues")
        mock_snapshot = MagicMock()
        prefetch_mock = mock_snapshot.issues.prefetch_related.return_value
        order_mock = prefetch_mock.order_by.return_value
        filter_mock = order_mock.filter.return_value
        filter_mock.__getitem__.return_value = ["filtered_issue"]

        result = resolver(None, mock_snapshot, repository_ids=[101])

        order_mock.filter.assert_called_once_with(repository_id__in=[101])
        assert result == ["filtered_issue"]

    def test_issues_resolver_with_empty_repository_ids(self):
        """Test issues resolver filters with empty repository_ids list."""
        resolver = self._get_resolver("issues")
        mock_snapshot = MagicMock()
        prefetch_mock = mock_snapshot.issues.prefetch_related.return_value
        order_mock = prefetch_mock.order_by.return_value
        filter_mock = order_mock.filter.return_value
        filter_mock.__getitem__.return_value = []

        result = resolver(None, mock_snapshot, repository_ids=[])

        order_mock.filter.assert_called_once_with(repository_id__in=[])
        assert result == []

    def test_issues_resolver_with_repository_ids_and_names(self):
        """Test issues resolver applies both repository_ids and repository_names filters."""
        resolver = self._get_resolver("issues")
        mock_snapshot = MagicMock()
        prefetch_mock = mock_snapshot.issues.prefetch_related.return_value
        order_mock = prefetch_mock.order_by.return_value
        id_filter_mock = order_mock.filter.return_value
        name_filter_mock = id_filter_mock.filter.return_value
        name_filter_mock.__getitem__.return_value = ["scoped_issue"]

        result = resolver(
            None,
            mock_snapshot,
            repository_ids=[101],
            repository_names=["docs"],
        )

        order_mock.filter.assert_called_once_with(repository_id__in=[101])
        id_filter_mock.filter.assert_called_once_with(repository__name__in=["docs"])
        assert result == ["scoped_issue"]

    def test_issues_resolver_with_repository_names(self):
        """Test issues resolver filters by repository_names."""
        resolver = self._get_resolver("issues")
        mock_snapshot = MagicMock()
        prefetch_mock = mock_snapshot.issues.prefetch_related.return_value
        order_mock = prefetch_mock.order_by.return_value
        filter_mock = order_mock.filter.return_value
        filter_mock.__getitem__.return_value = ["filtered_issue"]

        result = resolver(None, mock_snapshot, repository_names=["nest"])

        order_mock.filter.assert_called_once_with(repository__name__in=["nest"])
        assert result == ["filtered_issue"]

    def test_issues_resolver_with_empty_repository_names(self):
        """Test issues resolver filters with empty repository_names list."""
        resolver = self._get_resolver("issues")
        mock_snapshot = MagicMock()
        prefetch_mock = mock_snapshot.issues.prefetch_related.return_value
        order_mock = prefetch_mock.order_by.return_value
        filter_mock = order_mock.filter.return_value
        filter_mock.__getitem__.return_value = []

        result = resolver(None, mock_snapshot, repository_names=[])

        order_mock.filter.assert_called_once_with(repository__name__in=[])
        assert result == []

    def test_posts_resolver(self):
        """Test posts resolver returns ordered posts."""
        resolver = self._get_resolver("posts")
        mock_snapshot = MagicMock()
        mock_posts = [MagicMock(), MagicMock()]
        mock_snapshot.posts.order_by.return_value = mock_posts

        result = resolver(None, mock_snapshot)

        mock_snapshot.posts.order_by.assert_called_once_with("-published_at")
        assert result == mock_posts

    def test_projects_resolver(self):
        """Test projects resolver returns ordered projects."""
        resolver = self._get_resolver("projects")
        mock_snapshot = MagicMock()
        mock_projects = [MagicMock(), MagicMock()]
        mock_snapshot.projects.order_by.return_value = mock_projects

        result = resolver(None, mock_snapshot)

        mock_snapshot.projects.order_by.assert_called_once_with("-created_at")
        assert result == mock_projects

    def test_pull_requests_resolver(self):
        """Test pull_requests resolver returns ordered pull requests."""
        resolver = self._get_resolver("pull_requests")
        mock_snapshot = MagicMock()
        mock_prs = [MagicMock(), MagicMock()]
        mock_snapshot.pull_requests.order_by.return_value = mock_prs

        result = resolver(None, mock_snapshot)

        mock_snapshot.pull_requests.order_by.assert_called_once_with("-created_at")
        assert result == mock_prs

    def test_pull_requests_resolver_with_repository_ids(self):
        """Test pull_requests resolver filters by repository_ids."""
        resolver = self._get_resolver("pull_requests")
        mock_snapshot = MagicMock()
        order_mock = mock_snapshot.pull_requests.order_by.return_value
        filter_mock = order_mock.filter.return_value
        filter_mock.__getitem__.return_value = ["filtered_pr"]

        result = resolver(None, mock_snapshot, repository_ids=[201])

        order_mock.filter.assert_called_once_with(repository_id__in=[201])
        assert result == ["filtered_pr"]

    def test_pull_requests_resolver_with_empty_repository_ids(self):
        """Test pull_requests resolver filters with empty repository_ids list."""
        resolver = self._get_resolver("pull_requests")
        mock_snapshot = MagicMock()
        order_mock = mock_snapshot.pull_requests.order_by.return_value
        filter_mock = order_mock.filter.return_value
        filter_mock.__getitem__.return_value = []

        result = resolver(None, mock_snapshot, repository_ids=[])

        order_mock.filter.assert_called_once_with(repository_id__in=[])
        assert result == []

    def test_pull_requests_resolver_with_repository_ids_and_names(self):
        """Test pull_requests resolver applies both repository_ids and repository_names."""
        resolver = self._get_resolver("pull_requests")
        mock_snapshot = MagicMock()
        order_mock = mock_snapshot.pull_requests.order_by.return_value
        id_filter_mock = order_mock.filter.return_value
        name_filter_mock = id_filter_mock.filter.return_value
        name_filter_mock.__getitem__.return_value = ["scoped_pr"]

        result = resolver(
            None,
            mock_snapshot,
            repository_ids=[201],
            repository_names=["docs"],
        )

        order_mock.filter.assert_called_once_with(repository_id__in=[201])
        id_filter_mock.filter.assert_called_once_with(repository__name__in=["docs"])
        assert result == ["scoped_pr"]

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

    def test_releases_resolver(self):
        """Test releases resolver returns ordered releases."""
        resolver = self._get_resolver("releases")
        mock_snapshot = MagicMock()
        mock_releases = [MagicMock(), MagicMock()]
        mock_snapshot.releases.order_by.return_value = mock_releases

        result = resolver(None, mock_snapshot)

        mock_snapshot.releases.order_by.assert_called_once_with("-published_at")
        assert result == mock_releases

    def test_users_resolver(self):
        """Test users resolver returns ordered users."""
        resolver = self._get_resolver("users")
        mock_snapshot = MagicMock()
        mock_users = [MagicMock(), MagicMock()]
        mock_snapshot.users.order_by.return_value = mock_users

        result = resolver(None, mock_snapshot)

        mock_snapshot.users.order_by.assert_called_once_with("-created_at")
        assert result == mock_users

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
