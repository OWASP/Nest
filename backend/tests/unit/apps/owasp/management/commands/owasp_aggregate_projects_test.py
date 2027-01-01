from argparse import ArgumentParser
from unittest import mock

import pytest

from apps.owasp.management.commands.owasp_aggregate_projects import Command, Project


class MockQuerySet(list):
    """Helper class to simulate a QuerySet with exists() method."""

    def exists(self):
        return bool(self)


class TestOwaspAggregateProjects:
    @pytest.fixture
    def command(self):
        return Command()

    def test_add_arguments(self, command):
        """Test add_arguments adds expected arguments."""
        parser = ArgumentParser()
        command.add_arguments(parser)
        args = parser.parse_args([])
        assert args.offset == 0

    @pytest.fixture
    def mock_project(self):
        project = mock.Mock(spec=Project)
        project.owasp_url = "https://owasp.org/www-project-test"
        project.related_urls = {"https://github.com/OWASP/test-repo"}
        project.invalid_urls = set()

        project.repositories.all.return_value = []
        project.owasp_repository = mock.Mock()
        project.owasp_repository.is_archived = False
        project.owasp_repository.created_at = "2024-01-01T00:00:00Z"
        return project

    @pytest.mark.parametrize(
        ("offset", "projects"),
        [
            (0, 3),
            (2, 5),
            (0, 6),
            (1, 8),
        ],
    )
    @mock.patch.dict("os.environ", {"GITHUB_TOKEN": "test-token"})
    @mock.patch.object(Project, "bulk_save", autospec=True)
    def test_handle(self, mock_bulk_save, command, mock_project, offset, projects):
        mock_organization = mock.Mock()
        mock_repository = mock.Mock()
        mock_repository.organization = mock_organization
        mock_repository.owner = mock.Mock()
        mock_repository.is_archived = False
        mock_repository.pushed_at = "2024-12-28T00:00:00Z"
        mock_repository.latest_release = mock.Mock()
        mock_repository.latest_release.published_at = "2024-12-27T00:00:00Z"
        mock_repository.commits_count = 10
        mock_repository.contributors_count = 5
        mock_repository.forks_count = 2
        mock_repository.open_issues_count = 4
        mock_repository.releases.count.return_value = 1
        mock_repository.stars_count = 50
        mock_repository.subscribers_count = 3
        mock_repository.watchers_count = 7
        mock_repository.top_languages = ["Python", "JavaScript"]
        mock_repository.license = "MIT"
        mock_repository.topics = ["security", "owasp"]

        mock_project.repositories.all.return_value = [mock_repository]
        mock_project.repositories.filter.return_value = MockQuerySet([mock_repository])
        mock_projects_list = [mock_project] * projects
        mock_active_projects = mock.MagicMock()
        mock_active_projects.__iter__.return_value = iter(mock_projects_list)
        mock_active_projects.count.return_value = len(mock_projects_list)
        mock_active_projects.__getitem__.side_effect = lambda idx: (
            mock_projects_list[idx.start : idx.stop]
            if isinstance(idx, slice)
            else mock_projects_list[idx]
        )
        mock_active_projects.order_by.return_value = mock_active_projects

        with mock.patch.object(Project, "active_projects", mock_active_projects):
            command.stdout = mock.MagicMock()
            command.handle(offset=offset)

        mock_bulk_save.assert_called()
        assert command.stdout.write.call_count == projects - offset

        for call in command.stdout.write.call_args_list:
            args = call[0]
            assert "https://owasp.org/www-project-test" in args[0]

    @mock.patch.dict("os.environ", {"GITHUB_TOKEN": "test-token"})
    @mock.patch.object(Project, "bulk_save", autospec=True)
    def test_handle_deactivates_archived_project(self, mock_bulk_save, command, mock_project):
        """Test that project with archived repository is deactivated."""
        mock_project.owasp_repository.is_archived = True

        mock_organization = mock.Mock()
        mock_repository = mock.Mock()
        mock_repository.organization = mock_organization
        mock_repository.owner = mock.Mock()
        mock_repository.is_archived = False
        mock_repository.pushed_at = "2024-12-28T00:00:00Z"
        mock_repository.latest_release = None
        mock_repository.commits_count = 10
        mock_repository.contributors_count = 5
        mock_repository.forks_count = 2
        mock_repository.open_issues_count = 4
        mock_repository.releases.count.return_value = 0
        mock_repository.stars_count = 50
        mock_repository.subscribers_count = 3
        mock_repository.watchers_count = 7
        mock_repository.top_languages = []
        mock_repository.license = None
        mock_repository.topics = None

        mock_project.repositories.all.return_value = [mock_repository]
        mock_project.repositories.filter.return_value = MockQuerySet([mock_repository])
        mock_projects_list = [mock_project]
        mock_active_projects = mock.MagicMock()
        mock_active_projects.__iter__.return_value = iter(mock_projects_list)
        mock_active_projects.count.return_value = 1
        mock_active_projects.__getitem__.side_effect = lambda idx: (
            mock_projects_list[idx.start : idx.stop]
            if isinstance(idx, slice)
            else mock_projects_list[idx]
        )
        mock_active_projects.order_by.return_value = mock_active_projects

        with mock.patch.object(Project, "active_projects", mock_active_projects):
            command.stdout = mock.MagicMock()
            command.handle(offset=0)

        assert not mock_project.is_active
        assert mock_project.created_at == mock_project.owasp_repository.created_at
        mock_bulk_save.assert_called()

    @mock.patch.dict("os.environ", {"GITHUB_TOKEN": "test-token"})
    @mock.patch.object(Project, "bulk_save", autospec=True)
    def test_handle_no_release_or_license(self, mock_bulk_save, command, mock_project):
        """Test handle when repository has no latest_release or license."""
        mock_repository = mock.Mock()
        mock_repository.organization = None
        mock_repository.owner = mock.Mock()
        mock_repository.is_archived = False
        mock_repository.pushed_at = "2024-12-28T00:00:00Z"
        mock_repository.latest_release = None
        mock_repository.commits_count = 10
        mock_repository.contributors_count = 5
        mock_repository.forks_count = 2
        mock_repository.open_issues_count = 4
        mock_repository.releases.count.return_value = 0
        mock_repository.stars_count = 50
        mock_repository.subscribers_count = 3
        mock_repository.watchers_count = 7
        mock_repository.top_languages = []
        mock_repository.license = None
        mock_repository.topics = None
        mock_project.released_at = "2024-01-01T00:00:00Z"
        mock_project.repositories.all.return_value = [mock_repository]
        mock_project.repositories.filter.return_value = MockQuerySet([mock_repository])
        mock_projects_list = [mock_project]
        mock_active_projects = mock.MagicMock()
        mock_active_projects.__iter__.return_value = iter(mock_projects_list)
        mock_active_projects.count.return_value = 1
        mock_active_projects.__getitem__.side_effect = lambda idx: (
            mock_projects_list[idx.start : idx.stop]
            if isinstance(idx, slice)
            else mock_projects_list[idx]
        )
        mock_active_projects.order_by.return_value = mock_active_projects

        with mock.patch.object(Project, "active_projects", mock_active_projects):
            command.stdout = mock.MagicMock()
            command.handle(offset=0)
        mock_bulk_save.assert_called()
        assert mock_project.pushed_at == "2024-12-28T00:00:00Z"
        assert mock_project.released_at == "2024-01-01T00:00:00Z"
        assert mock_project.updated_at == mock_project.pushed_at

    @pytest.mark.parametrize(
        ("has_owasp_repository", "expected_created_at"),
        [(True, "2024-01-01T00:00:00Z"), (False, "2023-01-01T00:00:00Z")],
        ids=["with-owasp-repository", "without-owasp-repository"],
    )
    @mock.patch.dict("os.environ", {"GITHUB_TOKEN": "test-token"})
    @mock.patch.object(Project, "bulk_save", autospec=True)
    def test_handle_aggregates_linked_repositories(
        self, mock_bulk_save, command, mock_project, has_owasp_repository, expected_created_at
    ):
        """Aggregate linked repositories even when the OWASP repository is missing."""
        mock_project.is_active = True
        mock_project.created_at = "2023-01-01T00:00:00Z"
        if not has_owasp_repository:
            mock_project.owasp_repository = None

        mock_repo1 = mock.Mock(
            commits_count=10,
            contributors_count=5,
            forks_count=20,
            latest_release=mock.Mock(published_at="2024-12-30T00:00:00Z"),
            license="MIT",
            open_issues_count=4,
            organization=mock.Mock(),
            owner=mock.Mock(),
            pushed_at="2024-12-28T00:00:00Z",
            stars_count=100,
            subscribers_count=3,
            top_languages=["Python"],
            topics=["security"],
            watchers_count=7,
        )
        mock_repo1.releases.count.return_value = 0

        mock_repo2 = mock.Mock(
            commits_count=20,
            contributors_count=8,
            forks_count=15,
            latest_release=mock.Mock(published_at="2024-12-25T00:00:00Z"),
            license="Apache-2.0",
            open_issues_count=2,
            organization=None,
            owner=mock.Mock(),
            pushed_at="2024-12-29T00:00:00Z",
            stars_count=50,
            subscribers_count=5,
            top_languages=["JavaScript"],
            topics=["owasp"],
            watchers_count=10,
        )
        mock_repo2.releases.count.return_value = 0

        mock_project.repositories.filter.return_value = MockQuerySet([mock_repo1, mock_repo2])
        mock_projects_list = [mock_project]
        mock_active_projects = mock.MagicMock()
        mock_active_projects.__iter__.return_value = iter(mock_projects_list)
        mock_active_projects.count.return_value = 1
        mock_active_projects.__getitem__.side_effect = lambda idx: (
            mock_projects_list[idx.start : idx.stop]
            if isinstance(idx, slice)
            else mock_projects_list[idx]
        )
        mock_active_projects.order_by.return_value = mock_active_projects

        with mock.patch.object(Project, "active_projects", mock_active_projects):
            command.stdout = mock.MagicMock()
            command.handle(offset=0)

        mock_bulk_save.assert_called_once_with([mock_project])
        assert mock_project.is_active is True
        assert mock_project.created_at == expected_created_at
        assert mock_project.commits_count == 30
        assert mock_project.contributors_count == 8
        assert mock_project.forks_count == 20
        assert mock_project.stars_count == 100
        assert mock_project.pushed_at == "2024-12-29T00:00:00Z"
        assert mock_project.released_at == "2024-12-30T00:00:00Z"
        assert mock_project.updated_at == "2024-12-30T00:00:00Z"

    @mock.patch.dict("os.environ", {"GITHUB_TOKEN": "test-token"})
    @mock.patch.object(Project, "bulk_save", autospec=True)
    def test_handle_empty_repositories(self, mock_bulk_save, command, mock_project):
        """Test handle resets timestamps and counters when project has no repositories."""
        mock_project.pushed_at = "2024-01-01T00:00:00Z"
        mock_project.released_at = "2024-01-01T00:00:00Z"
        mock_project.updated_at = "2024-01-01T00:00:00Z"
        mock_project.repositories.filter.return_value = MockQuerySet([])

        mock_qs = mock.MagicMock(count=mock.Mock(return_value=1))
        mock_qs.__getitem__.return_value = [mock_project]
        mock_qs.order_by.return_value = mock_qs

        with mock.patch.object(Project, "active_projects", mock_qs):
            command.stdout = mock.MagicMock()
            command.handle(offset=0)

        mock_bulk_save.assert_called_once_with([mock_project])
        assert mock_project.pushed_at is None
        assert mock_project.released_at == "2024-01-01T00:00:00Z"
        assert mock_project.updated_at is None
        assert mock_project.commits_count == 0
        assert mock_project.stars_count == 0
