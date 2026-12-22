from typing import NamedTuple
from unittest import mock

import pytest

from apps.github.management.commands.github_update_related_organizations import (
    Command,
    Organization,
)


def create_mock_organization(login="test-org", num_related_projects=1):
    org = mock.Mock(spec=Organization)
    org.login = login
    org.url = f"https://github.com/{login}"

    org.projects = [mock.Mock() for _ in range(num_related_projects)]
    org.related_projects = mock.MagicMock()
    queryset = org.related_projects.select_related.return_value.prefetch_related.return_value
    queryset.__getitem__.side_effect = org.projects.__getitem__

    return org


def create_mock_github_org(org_login, num_repos):
    gh_org = mock.Mock()
    gh_repos = mock.MagicMock()
    gh_repos.totalCount = num_repos

    repo_mocks = []
    for i in range(num_repos):
        repo_mock = mock.Mock()
        repo_mock.name = f"repo-{i}"
        repo_mock.html_url = f"https://github.com/{org_login}/repo-{i}"
        repo_mocks.append(repo_mock)

    gh_repos.__iter__.return_value = repo_mocks
    gh_org.get_repos.return_value = gh_repos
    return gh_org


def setup_organizations(num_orgs, num_repos_per_org):
    """Create multiple mock organizations and their corresponding GitHub organizations."""
    orgs = []
    gh_orgs = []

    for i in range(num_orgs):
        org_login = f"test-org-{i + 1}"
        org = create_mock_organization(org_login)
        orgs.append(org)

        gh_org = create_mock_github_org(org_login, num_repos_per_org[i])
        gh_orgs.append(gh_org)

    return orgs, gh_orgs


class Scenario(NamedTuple):
    num_orgs: int
    num_repos_per_org: list[int]
    expected_sync_calls: int


class TestGithubUpdateRelatedOrganizations:
    @pytest.fixture
    def command(self):
        return Command()

    @pytest.fixture
    def mock_logger(self):
        with mock.patch(
            "apps.github.management.commands.github_update_related_organizations.logger"
        ) as mock_logger:
            yield mock_logger

    def test_add_arguments(self, command):
        """Test that the command's arguments are correctly added."""
        parser = mock.Mock()
        command.add_arguments(parser)
        parser.add_argument.assert_called_once_with(
            "--organization",
            required=False,
            type=str,
            help="The organization name (e.g. juice-shop, DefectDojo)",
        )

    @pytest.fixture(autouse=True)
    def setup(self, monkeypatch, command):
        monkeypatch.setenv("GITHUB_TOKEN", "valid-token")

        self.mock_gh = mock.Mock()
        gh_factory = mock.Mock(return_value=self.mock_gh)
        monkeypatch.setattr(
            "apps.github.management.commands.github_update_related_organizations.get_github_client",
            gh_factory,
        )

        self.mock_sync_repository = mock.Mock()
        monkeypatch.setattr(
            "apps.github.management.commands.github_update_related_organizations.sync_repository",
            self.mock_sync_repository,
        )

        self.mock_unregister_indexes = mock.Mock()
        self.mock_register_indexes = mock.Mock()
        monkeypatch.setattr(
            "apps.core.utils.index.DisableIndexing.unregister_indexes",
            self.mock_unregister_indexes,
        )
        monkeypatch.setattr(
            "apps.core.utils.index.DisableIndexing.register_indexes",
            self.mock_register_indexes,
        )

        self.mock_related_orgs = mock.MagicMock()
        type(Organization).related_organizations = mock.PropertyMock(
            return_value=self.mock_related_orgs
        )

        self.command = command

    def _setup_organizations_mock(self, orgs, *, exists=True):
        self.mock_related_orgs.exists.return_value = exists
        self.mock_related_orgs.count.return_value = len(orgs)
        self.mock_related_orgs.__iter__.return_value = orgs
        self.mock_related_orgs.all.return_value = self.mock_related_orgs
        self.mock_related_orgs.filter.return_value = self.mock_related_orgs

    @pytest.mark.parametrize(
        "scenario",
        [
            Scenario(
                num_orgs=1,
                num_repos_per_org=[2],
                expected_sync_calls=2,
            ),
            Scenario(
                num_orgs=2,
                num_repos_per_org=[1, 3],
                expected_sync_calls=4,
            ),
            Scenario(
                num_orgs=2,
                num_repos_per_org=[0, 2],
                expected_sync_calls=2,
            ),
        ],
    )
    def test_handle(self, scenario):
        """Test command execution with varying organizations and repositories."""
        orgs, gh_orgs = setup_organizations(scenario.num_orgs, scenario.num_repos_per_org)
        self._setup_organizations_mock(orgs)
        self.mock_gh.get_organization.side_effect = gh_orgs
        self.mock_sync_repository.return_value = (mock.Mock(), mock.Mock())

        with mock.patch("builtins.print"):
            self.command.handle(organization=None)

        self.mock_unregister_indexes.assert_called_once()
        self.mock_register_indexes.assert_called_once()

        assert self.mock_gh.get_organization.call_count == scenario.num_orgs
        for org in orgs:
            self.mock_gh.get_organization.assert_any_call(org.login)
        assert self.mock_sync_repository.call_count == scenario.expected_sync_calls

    def test_handle_with_specific_organization(self):
        """Test command execution with a specific organization."""
        org = create_mock_organization("test-org")
        gh_org = create_mock_github_org("test-org", 2)

        self._setup_organizations_mock([org])
        self.mock_gh.get_organization.return_value = gh_org
        self.mock_sync_repository.return_value = (mock.Mock(), mock.Mock())

        with mock.patch("builtins.print"):
            self.command.handle(organization="test-org")

        self.mock_unregister_indexes.assert_called_once()
        self.mock_register_indexes.assert_called_once()

        self.mock_related_orgs.filter.assert_called_with(login__iexact="test-org")
        assert self.mock_gh.get_organization.call_count == 1
        self.mock_gh.get_organization.assert_called_with("test-org")
        assert self.mock_sync_repository.call_count == 2

    def test_handle_no_organizations_found(self, mock_logger):
        """Test command execution when no organizations are found."""
        self._setup_organizations_mock([], exists=False)

        with mock.patch("builtins.print"):
            self.command.handle(organization=None)

        self.mock_unregister_indexes.assert_called_once()
        self.mock_register_indexes.assert_called_once()

        mock_logger.error.assert_called_once_with("No OWASP related organizations found")
        assert not self.mock_gh.get_organization.called
        assert not self.mock_sync_repository.called

    @pytest.mark.parametrize("num_related_projects", [0, 2, 3])
    def test_handle_invalid_related_projects(self, mock_logger, num_related_projects):
        """Test handling of organization with invalid number of related projects."""
        org = create_mock_organization("test-org", num_related_projects=num_related_projects)
        self._setup_organizations_mock([org])

        with mock.patch("builtins.print"):
            self.command.handle(organization=None)

        self.mock_unregister_indexes.assert_called_once()
        self.mock_register_indexes.assert_called_once()

        mock_logger.error.assert_called_once_with(
            "Couldn't identify related project for external organization %s. "
            "Related projects (up to 2 shown): %s.",
            org,
            org.projects[:2],
        )
        assert not self.mock_gh.get_organization.called
        assert not self.mock_sync_repository.called

    def test_handle_reuses_initial_project_when_associations_change(self):
        """Keep all synced repositories on the project identified before syncing."""
        org = create_mock_organization()
        project = org.projects[0]
        other_project = mock.Mock()
        repositories = [mock.Mock(), mock.Mock()]
        self._setup_organizations_mock([org])
        self.mock_gh.get_organization.return_value = create_mock_github_org(org.login, 2)

        def sync_repositories():
            org.projects.insert(0, other_project)
            for repository in repositories:
                yield mock.Mock(), repository

        self.mock_sync_repository.side_effect = sync_repositories()
        self.command.handle(organization=None)

        org.related_projects.select_related.assert_called_once_with(None)
        queryset = org.related_projects.select_related.return_value
        queryset.prefetch_related.assert_called_once_with(None)
        queryset.prefetch_related.return_value.__getitem__.assert_called_once_with(slice(None, 2))
        other_project.repositories.add.assert_not_called()
        assert project.repositories.add.call_args_list == [
            mock.call(repo) for repo in repositories
        ]

    def test_handle_sync_repository_exception(self, mock_logger):
        """Test handling of sync_repository exceptions."""
        org = create_mock_organization("test-org")
        gh_org = create_mock_github_org("test-org", 1)

        self._setup_organizations_mock([org])
        self.mock_gh.get_organization.return_value = gh_org
        self.mock_sync_repository.side_effect = Exception("Sync failed")

        with mock.patch("builtins.print"):
            self.command.handle(organization=None)

        self.mock_unregister_indexes.assert_called_once()
        self.mock_register_indexes.assert_called_once()

        mock_logger.exception.assert_called_once_with(
            "Error syncing repository %s", "https://github.com/test-org/repo-0"
        )
        assert self.mock_sync_repository.call_count == 1
