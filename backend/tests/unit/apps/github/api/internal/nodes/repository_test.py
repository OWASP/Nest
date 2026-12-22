"""Test cases for RepositoryNode."""

from unittest.mock import Mock

from graphql import (
    GraphQLArgument,
    GraphQLField,
    GraphQLInt,
    GraphQLList,
    GraphQLObjectType,
    GraphQLResolveInfo,
    GraphQLString,
    VariableValues,
)
from graphql.language.ast import (
    ArgumentNode,
    FieldNode,
    IntValueNode,
    NameNode,
    NullValueNode,
    VariableNode,
)

from apps.github.api.internal.nodes.issue import IssueNode
from apps.github.api.internal.nodes.milestone import MilestoneNode
from apps.github.api.internal.nodes.organization import OrganizationNode
from apps.github.api.internal.nodes.release import ReleaseNode
from apps.github.api.internal.nodes.repository import (
    RECENT_ISSUES_LIMIT,
    RECENT_MILESTONES_LIMIT,
    RepositoryNode,
    _get_recent_milestones_prefetch,
)
from apps.github.api.internal.nodes.repository_contributor import RepositoryContributorNode
from tests.unit.apps.common.graphql_node_base_test import GraphQLNodeBaseTest


class TestRepositoryNode(GraphQLNodeBaseTest):
    def test_repository_node_inheritance(self):
        assert hasattr(RepositoryNode, "__strawberry_definition__")

    def test_meta_configuration(self):
        field_names = {field.name for field in RepositoryNode.__strawberry_definition__.fields}
        expected_field_names = {
            "_id",
            "commits_count",
            "contributors_count",
            "created_at",
            "description",
            "forks_count",
            "is_archived",
            "key",
            "languages",
            "latest_release",
            "license",
            "name",
            "open_issues_count",
            "organization",
            "project",
            "recent_issues",
            "recent_milestones",
            "releases",
            "size",
            "stars_count",
            "subscribers_count",
            "top_contributors",
            "topics",
            "updated_at",
            "url",
        }
        assert expected_field_names.issubset(field_names)

    def test_resolve_recent_issues(self):
        field = self._get_field_by_name("recent_issues", RepositoryNode)
        assert field is not None
        assert field.type.of_type is IssueNode

    def test_resolve_languages(self):
        field = self._get_field_by_name("languages", RepositoryNode)
        assert field is not None
        assert field.type == list[str]

    def test_resolve_latest_release(self):
        field = self._get_field_by_name("latest_release", RepositoryNode)
        assert field is not None
        assert field.type.of_type is str

    def test_resolve_organization(self):
        field = self._get_field_by_name("organization", RepositoryNode)
        assert field is not None
        assert field.type.of_type is OrganizationNode

    def test_resolve_recent_milestones(self):
        field = self._get_field_by_name("recent_milestones", RepositoryNode)
        assert field is not None
        assert field.type.of_type is MilestoneNode

    def test_resolve_releases(self):
        field = self._get_field_by_name("releases", RepositoryNode)
        assert field is not None
        assert field.type.of_type is ReleaseNode

    def test_resolve_top_contributors(self):
        field = self._get_field_by_name("top_contributors", RepositoryNode)
        assert field is not None
        assert field.type.of_type is RepositoryContributorNode

    def test_resolve_topics(self):
        field = self._get_field_by_name("topics", RepositoryNode)
        assert field is not None
        assert field.type == list[str]

    def test_resolve_url(self):
        field = self._get_field_by_name("url", RepositoryNode)
        assert field is not None
        assert field.type is str

    def test_recent_issues_method(self):
        """Test recent_issues method resolution."""
        mock_repository = Mock()
        mock_issues = Mock()
        mock_issues.order_by.return_value.__getitem__ = Mock(return_value=[])
        mock_repository.issues = mock_issues
        field = self._get_field_by_name("recent_issues", RepositoryNode)
        result = field.base_resolver.wrapped_func(None, mock_repository)

        assert result == []
        mock_issues.order_by.assert_called_with("-created_at")
        requested_slice = mock_issues.order_by.return_value.__getitem__.call_args.args[0]
        assert requested_slice.start is None
        assert requested_slice.stop == RECENT_ISSUES_LIMIT
        assert requested_slice.step is None

    def test_issues_field_removed(self):
        """Ensure the old misleading 'issues' field name no longer exists."""
        field = self._get_field_by_name("issues", RepositoryNode)
        assert field is None

    def test_recent_milestones_with_invalid_limit(self):
        """Test recent_milestones returns empty list for invalid limit."""
        mock_repository = Mock()

        field = self._get_field_by_name("recent_milestones", RepositoryNode)
        result = field.base_resolver.wrapped_func(None, mock_repository, limit=0)
        assert result == []

    def test_languages_method(self):
        """Test languages method resolution."""
        mock_repository = Mock()
        mock_repository.languages = {"Python": 1000, "JavaScript": 500}

        field = self._get_field_by_name("languages", RepositoryNode)
        result = field.base_resolver.wrapped_func(None, mock_repository)
        assert result == ["Python", "JavaScript"]

    def test_latest_release_method(self):
        """Test latest_release method resolution."""
        mock_repository = Mock()
        mock_repository.latest_release = "v1.0.0"

        field = self._get_field_by_name("latest_release", RepositoryNode)
        result = field.base_resolver.wrapped_func(None, mock_repository)
        assert result == "v1.0.0"

    def test_project_method(self):
        """Test project method resolution."""
        mock_repository = Mock()
        mock_project = Mock()
        mock_repository.project = mock_project

        field = self._get_field_by_name("project", RepositoryNode)
        result = field.base_resolver.wrapped_func(None, mock_repository)
        assert result == mock_project

    def test_recent_milestones_method_prefetched(self):
        """Test recent_milestones method resolution with prefetched milestones."""
        mock_repository = Mock()
        mock_milestone_1 = Mock()
        mock_milestone_2 = Mock()
        mock_repository.prefetched_recent_milestones = [mock_milestone_1, mock_milestone_2]
        mock_milestones = Mock()
        mock_milestones.__getitem__ = Mock()
        mock_repository.recent_milestones = mock_milestones

        field = self._get_field_by_name("recent_milestones", RepositoryNode)
        resolver = field.base_resolver.wrapped_func
        result = resolver(None, mock_repository, limit=1)

        assert result == [mock_milestone_1]
        mock_milestones.__getitem__.assert_not_called()

    def test_recent_milestones_method_fallback(self):
        """Test recent_milestones method fallback when not prefetched."""
        mock_repository = Mock(spec=["recent_milestones"])
        mock_milestone = Mock()
        mock_milestones = Mock()
        mock_milestones.__getitem__ = Mock(return_value=[mock_milestone])
        mock_repository.recent_milestones = mock_milestones

        field = self._get_field_by_name("recent_milestones", RepositoryNode)
        resolver = field.base_resolver.wrapped_func
        result = resolver(None, mock_repository, limit=3)

        assert result == [mock_milestone]
        mock_milestones.__getitem__.assert_called_once_with(slice(None, 3, None))

    @staticmethod
    def _make_recent_milestones_resolve_info(
        arguments=(),
        *,
        field_name="recentMilestones",
        include_field_node=True,
        variable_values=None,
        with_parent_type=True,
    ):
        """Build a GraphQLResolveInfo for recentMilestones prefetch tests."""
        field_node = FieldNode(name=NameNode(value=field_name), arguments=arguments)
        parent_type = (
            GraphQLObjectType(
                "RepositoryNode",
                fields={
                    "recentMilestones": GraphQLField(
                        GraphQLList(GraphQLString),
                        args={
                            "limit": GraphQLArgument(
                                GraphQLInt,
                                default_value=RECENT_MILESTONES_LIMIT,
                            )
                        },
                    )
                },
            )
            if with_parent_type
            else None
        )
        return GraphQLResolveInfo(
            field_name=field_name,
            field_nodes=[field_node] if include_field_node else [],
            return_type=GraphQLList(GraphQLString),
            parent_type=parent_type,
            path=None,
            schema=None,
            fragments={},
            root_value=None,
            operation=None,
            variable_values=VariableValues(sources={}, coerced=variable_values or {}),
            context=None,
            is_awaitable=None,
            abort_signal=None,
            async_helpers=None,
        )

    def test_recent_milestones_prefetch_default_limit(self):
        """Test recent_milestones prefetch uses default limit when omitted."""
        info = self._make_recent_milestones_resolve_info()
        prefetch = _get_recent_milestones_prefetch(info)
        assert prefetch.prefetch_through == "milestones"
        assert prefetch.to_attr == "prefetched_recent_milestones"
        assert prefetch.queryset.query.low_mark == 0
        assert prefetch.queryset.query.high_mark == RECENT_MILESTONES_LIMIT
        assert prefetch.queryset.query.order_by == ("-created_at",)
        assert prefetch.queryset.query.select_related == {
            "author": {},
            "repository": {"organization": {}},
        }

        empty_nodes_prefetch = _get_recent_milestones_prefetch(
            self._make_recent_milestones_resolve_info(include_field_node=False)
        )
        assert empty_nodes_prefetch.queryset.query.high_mark == RECENT_MILESTONES_LIMIT

        other_field_prefetch = _get_recent_milestones_prefetch(
            self._make_recent_milestones_resolve_info(field_name="repositories")
        )
        assert other_field_prefetch.queryset.query.high_mark == RECENT_MILESTONES_LIMIT

    def test_recent_milestones_prefetch_custom_limit(self):
        """Test recent_milestones prefetch respects literal and variable limits."""
        literal_info = self._make_recent_milestones_resolve_info(
            arguments=(ArgumentNode(name=NameNode(value="limit"), value=IntValueNode(value="10")),)
        )
        literal_prefetch = _get_recent_milestones_prefetch(literal_info)
        assert literal_prefetch.queryset.query.low_mark == 0
        assert literal_prefetch.queryset.query.high_mark == 10

        variable_info = self._make_recent_milestones_resolve_info(
            arguments=(
                ArgumentNode(
                    name=NameNode(value="limit"),
                    value=VariableNode(name=NameNode(value="milestoneLimit")),
                ),
            ),
            variable_values={"milestoneLimit": 12},
        )
        variable_prefetch = _get_recent_milestones_prefetch(variable_info)
        assert variable_prefetch.queryset.query.low_mark == 0
        assert variable_prefetch.queryset.query.high_mark == 12

    def test_recent_milestones_prefetch_ast_fallback(self):
        """Test recent_milestones prefetch falls back to FieldNode AST without parent_type."""
        literal_info = self._make_recent_milestones_resolve_info(
            arguments=(
                ArgumentNode(name=NameNode(value="other"), value=IntValueNode(value="1")),
                ArgumentNode(name=NameNode(value="limit"), value=IntValueNode(value="8")),
            ),
            with_parent_type=False,
        )
        assert _get_recent_milestones_prefetch(literal_info).queryset.query.high_mark == 8

        variable_info = self._make_recent_milestones_resolve_info(
            arguments=(
                ArgumentNode(
                    name=NameNode(value="limit"),
                    value=VariableNode(name=NameNode(value="milestoneLimit")),
                ),
            ),
            variable_values={"milestoneLimit": 7},
            with_parent_type=False,
        )
        assert _get_recent_milestones_prefetch(variable_info).queryset.query.high_mark == 7

        default_info = self._make_recent_milestones_resolve_info(with_parent_type=False)
        assert (
            _get_recent_milestones_prefetch(default_info).queryset.query.high_mark
            == RECENT_MILESTONES_LIMIT
        )

        null_info = self._make_recent_milestones_resolve_info(
            arguments=(ArgumentNode(name=NameNode(value="limit"), value=NullValueNode()),),
            with_parent_type=False,
        )
        assert _get_recent_milestones_prefetch(null_info).queryset.query.is_empty()

    def test_recent_milestones_prefetch_invalid_limit(self):
        """Test recent_milestones prefetch uses empty queryset for invalid limit."""
        info = self._make_recent_milestones_resolve_info(
            arguments=(ArgumentNode(name=NameNode(value="limit"), value=IntValueNode(value="0")),)
        )
        prefetch = _get_recent_milestones_prefetch(info)
        assert prefetch.prefetch_through == "milestones"
        assert prefetch.to_attr == "prefetched_recent_milestones"
        assert prefetch.queryset.query.is_empty()

    def test_releases_method(self):
        """Test releases method resolution."""
        mock_repository = Mock()
        mock_releases = Mock()
        mock_releases.order_by.return_value.__getitem__ = Mock(return_value=[])
        mock_repository.published_releases = mock_releases

        field = self._get_field_by_name("releases", RepositoryNode)
        resolver = field.base_resolver.wrapped_func
        resolver(None, mock_repository)
        mock_releases.order_by.assert_called_with("-published_at")

    def test_top_contributors_method(self):
        """Test top_contributors method resolution."""
        mock_repository = Mock()
        mock_repository.idx_top_contributors = [
            {
                "avatar_url": "url1",
                "contributions_count": 100,
                "id": "user1",
                "login": "user1",
                "name": "User 1",
            },
            {
                "avatar_url": "url2",
                "contributions_count": 50,
                "id": "user2",
                "login": "user2",
                "name": "User 2",
            },
        ]

        field = self._get_field_by_name("top_contributors", RepositoryNode)
        result = field.base_resolver.wrapped_func(None, mock_repository)
        assert len(result) == 2
        assert all(isinstance(c, RepositoryContributorNode) for c in result)

    def test_topics_method(self):
        """Test topics method resolution."""
        mock_repository = Mock()
        mock_repository.topics = ["security", "python", "django"]

        field = self._get_field_by_name("topics", RepositoryNode)
        result = field.base_resolver.wrapped_func(None, mock_repository)
        assert result == ["security", "python", "django"]

    def test_url_method(self):
        """Test url method resolution."""
        mock_repository = Mock()
        mock_repository.url = "https://github.com/test-org/test-repo"

        field = self._get_field_by_name("url", RepositoryNode)
        result = field.base_resolver.wrapped_func(None, mock_repository)
        assert result == "https://github.com/test-org/test-repo"

    def test_is_archived_field_exists(self):
        """Test that is_archived field is exposed in the GraphQL schema."""
        field_names = {field.name for field in RepositoryNode.__strawberry_definition__.fields}
        assert "is_archived" in field_names, (
            "is_archived field should be exposed in RepositoryNode"
        )

    def test_resolve_is_archived(self):
        """Test is_archived field type."""
        field = self._get_field_by_name("is_archived", RepositoryNode)
        assert field is not None
        assert field.type is bool
