from contextlib import closing
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from django.db import DEFAULT_DB_ALIAS, ConnectionHandler, connections

from apps.github.models.mixins.repository import RepositoryIndexMixin
from apps.github.models.organization import Organization
from apps.github.models.release import Release
from apps.github.models.repository import Repository
from apps.github.models.repository_contributor import RepositoryContributor
from apps.github.models.user import User

COMMITS_COUNT = 100
CONTRIBUTORS_COUNT = 5
FORKS_COUNT = 5
OPEN_ISSUES_COUNT = 5
REPOSITORY_SIZE = 1024
STARS_COUNT = 5
SUBSCRIBERS_COUNT = 10


@pytest.fixture
def repository_index_mixin_instance():
    instance = RepositoryIndexMixin()
    instance.commits_count = COMMITS_COUNT
    instance.contributors_count = CONTRIBUTORS_COUNT
    instance.created_at = datetime(2020, 1, 1, tzinfo=UTC)
    instance.description = "Description"
    instance.forks_count = FORKS_COUNT
    instance.has_funding_yml = True
    instance.languages = ["Python", "JavaScript"]
    instance.license = "MIT"
    instance.name = "Name"
    instance.nest_key = "nest/key"
    instance.open_issues_count = OPEN_ISSUES_COUNT
    instance.project = None
    instance.pushed_at = datetime(2021, 1, 1, tzinfo=UTC)
    instance.size = REPOSITORY_SIZE
    instance.stars_count = STARS_COUNT
    instance.subscribers_count = SUBSCRIBERS_COUNT
    instance.topics = ["Topic1", "Topic2"]
    return instance


@pytest.fixture
def contributor_database(django_db_blocker, tmp_path):
    """Provide an isolated database for repository contributor queries."""
    test_connections = ConnectionHandler(
        {
            DEFAULT_DB_ALIAS: {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": tmp_path / "contributors.sqlite3",
            },
        }
    )
    with (
        closing(test_connections[DEFAULT_DB_ALIAS]) as database,
        patch.object(connections._connections, DEFAULT_DB_ALIAS, database, create=True),
        django_db_blocker.unblock(),
    ):
        with database.schema_editor() as editor:
            for model in (Organization, User, Repository, RepositoryContributor):
                editor.create_model(model)
        yield


class TestRepositoryIndexMixin:
    """Test suite for RepositoryIndexMixin."""

    @pytest.mark.parametrize(
        ("is_draft", "expected_indexable"),
        [
            (False, True),
            (True, False),
        ],
    )
    def test_is_indexable(self, is_draft, expected_indexable):
        release = Release(is_draft=is_draft)
        assert release.is_indexable == expected_indexable

    @pytest.mark.parametrize(
        ("is_archived", "is_empty", "is_template", "project_exists", "expected"),
        [
            (False, False, False, True, True),
            (True, False, False, True, False),
            (False, True, False, True, False),
            (False, False, True, True, False),
            (False, False, False, False, False),
        ],
    )
    def test_is_indexable_for_repository(
        self,
        repository_index_mixin_instance,
        is_archived,
        is_empty,
        is_template,
        project_exists,
        expected,
    ):
        """Tests the is_indexable property under various conditions.

        (archived, empty, template, project existence).
        """
        repository_index_mixin_instance.is_archived = is_archived
        repository_index_mixin_instance.is_empty = is_empty
        repository_index_mixin_instance.is_template = is_template
        repository_index_mixin_instance.project_set = lambda: None
        repository_index_mixin_instance.project_set.exists = lambda: project_exists
        assert repository_index_mixin_instance.is_indexable == expected

    def test_idx_project_key(self, repository_index_mixin_instance, mocker):
        """Tests the idx_project_key property with and without an associated project."""
        # Case 1: Project exists
        mock_project = mocker.Mock()
        mock_project.nest_key = "project_key"
        repository_index_mixin_instance.project = mock_project
        assert repository_index_mixin_instance.idx_project_key == "project_key"

        # Case 2: Project does not exist
        repository_index_mixin_instance.project = None
        assert repository_index_mixin_instance.idx_project_key == ""

    def test_idx_top_contributors(self, repository_index_mixin_instance, mocker):
        """Pass the repository database ID to the contributor lookup."""
        mock_get_top_contributors = mocker.patch(
            "apps.github.models.repository_contributor.RepositoryContributor.get_top_contributors"
        )
        expected_contributors = [{"login": "testuser", "contributions": 100}]
        mock_get_top_contributors.return_value = expected_contributors

        repository_index_mixin_instance.pk = None
        assert repository_index_mixin_instance.idx_top_contributors == []
        mock_get_top_contributors.assert_not_called()

        repository_index_mixin_instance.pk = 42
        assert repository_index_mixin_instance.idx_top_contributors == expected_contributors
        mock_get_top_contributors.assert_called_once_with(repository_id=42)

    def test_idx_top_contributors_for_same_named_repositories(self, contributor_database, mocker):
        """Return only contributors and counts for the requested repository."""
        mocker.patch.object(User, "get_non_indexable_logins", return_value=set())
        now = datetime.now(UTC)
        first_org, second_org = Organization.objects.bulk_create(
            [
                Organization(node_id=login, login=login, created_at=now, updated_at=now)
                for login in ("first-org", "second-org")
            ]
        )
        first_repo, second_repo = Repository.objects.bulk_create(
            [
                Repository(
                    node_id=f"{org.login}/.github",
                    name=".github",
                    key=".github",
                    organization=org,
                    created_at=now,
                    updated_at=now,
                    pushed_at=now,
                )
                for org in (first_org, second_org)
            ]
        )
        first_user, shared_user, second_user = User.objects.bulk_create(
            [
                User(node_id=login, login=login, created_at=now, updated_at=now)
                for login in ("first-user", "shared-user", "second-user")
            ]
        )
        RepositoryContributor.objects.bulk_create(
            [
                RepositoryContributor(repository=repo, user=user, contributions_count=count)
                for repo, user, count in (
                    (first_repo, first_user, 2),
                    (first_repo, shared_user, 5),
                    (second_repo, shared_user, 11),
                    (second_repo, second_user, 7),
                )
            ]
        )

        assert [
            (contributor["login"], contributor["contributions_count"])
            for contributor in first_repo.idx_top_contributors
        ] == [("shared-user", 5), ("first-user", 2)]
        assert [
            (contributor["login"], contributor["contributions_count"])
            for contributor in second_repo.idx_top_contributors
        ] == [("shared-user", 11), ("second-user", 7)]

    @pytest.mark.parametrize(
        ("attr", "expected"),
        [
            ("idx_commits_count", 100),
            ("idx_contributors_count", CONTRIBUTORS_COUNT),
            ("idx_created_at", datetime(2020, 1, 1, tzinfo=UTC).isoformat()),
            ("idx_description", "Description"),
            ("idx_forks_count", FORKS_COUNT),
            ("idx_has_funding_yml", True),
            ("idx_key", "nest/key"),
            ("idx_languages", ["Python", "JavaScript"]),
            ("idx_license", "MIT"),
            ("idx_name", "Name"),
            ("idx_open_issues_count", OPEN_ISSUES_COUNT),
            ("idx_pushed_at", datetime(2021, 1, 1, tzinfo=UTC).isoformat()),
            ("idx_size", 1024),
            ("idx_stars_count", STARS_COUNT),
            ("idx_subscribers_count", SUBSCRIBERS_COUNT),
            ("idx_topics", ["Topic1", "Topic2"]),
        ],
    )
    def test_repository_index(self, repository_index_mixin_instance, attr, expected):
        """Tests various simple repository index properties."""
        assert getattr(repository_index_mixin_instance, attr) == expected
