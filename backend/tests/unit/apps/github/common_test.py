from datetime import timedelta as td
from unittest.mock import MagicMock

import pytest
from django.utils import timezone
from github.GithubException import UnknownObjectException

from apps.github.common import sync_issue_comments, sync_repository


@pytest.fixture
def mock_common_deps(mocker):
    """Mock all dependencies for the sync_repository function."""
    mocks = {
        "Organization": mocker.patch("apps.github.common.Organization"),
        "User": mocker.patch("apps.github.common.User"),
        "Repository": mocker.patch("apps.github.common.Repository"),
        "Milestone": mocker.patch("apps.github.common.Milestone"),
        "Issue": mocker.patch("apps.github.common.Issue"),
        "PullRequest": mocker.patch("apps.github.common.PullRequest"),
        "Label": mocker.patch("apps.github.common.Label"),
        "Release": mocker.patch("apps.github.common.Release"),
        "RepositoryContributor": mocker.patch("apps.github.common.RepositoryContributor"),
        "check_owasp": mocker.patch(
            "apps.github.common.check_owasp_site_repository", return_value=False
        ),
        "transaction": mocker.patch("apps.github.common.transaction"),
        "logger": mocker.patch("apps.github.common.logger"),
    }

    mock_repository = mocks["Repository"].update_data.return_value
    mock_repository.is_archived = False
    mock_repository.track_issues = True
    mock_repository.project.track_issues = True
    mock_repository.latest_updated_milestone = None
    mock_repository.latest_updated_issue = None
    mock_repository.latest_updated_pull_request = None
    mock_repository.id = 1

    return mocks


@pytest.fixture
def mock_gh_repository():
    """Provide a mock GitHub repository object from the pygithub library."""
    gh_repo = MagicMock(name="gh_repository")
    gh_repo.name = "test-repo"
    gh_repo.organization = MagicMock(name="gh_organization")
    gh_repo.owner = MagicMock(name="gh_owner")
    gh_repo.get_commits.return_value = []
    gh_repo.get_contributors.return_value = []
    gh_repo.get_languages.return_value = {}
    gh_repo.get_milestones.return_value = []
    gh_repo.get_issues.return_value = []
    gh_repo.get_pulls.return_value = []
    gh_repo.get_releases.return_value = []
    return gh_repo


@pytest.fixture
def mock_repo(mock_common_deps):
    """Provide the mock repository instance returned by Repository.update_data."""
    return mock_common_deps["Repository"].update_data.return_value


@pytest.fixture
def gh_item_factory():
    """Create a factory to create mock GitHub items (issues, PRs, milestones)."""

    def _create_item(**kwargs):
        item = MagicMock()
        item.updated_at = kwargs.pop("updated_at", timezone.now())
        item.pull_request = kwargs.pop("pull_request", None)
        item.milestone = kwargs.pop("milestone", None)
        item.assignees = kwargs.pop("assignees", [])
        item.labels = kwargs.pop("labels", [])
        item.creator = kwargs.pop("creator", MagicMock())
        item.get_labels = lambda: item.labels
        for key, value in kwargs.items():
            setattr(item, key, value)

        return item

    return _create_item


class TestSyncRepository:
    def test_basic_flow(self, mock_common_deps, mock_gh_repository):
        """Tests the basic successful execution of sync_repository."""
        org, repo = sync_repository(mock_gh_repository)

        mock_common_deps["Organization"].update_data.assert_called_once_with(
            mock_gh_repository.organization
        )
        mock_common_deps["User"].update_data.assert_called_once_with(mock_gh_repository.owner)
        mock_common_deps["Repository"].update_data.assert_called_once()
        mock_gh_repository.get_languages.assert_called_once()
        mock_gh_repository.get_releases.assert_called_once()
        mock_common_deps["Release"].bulk_save.assert_called_once()
        mock_common_deps["RepositoryContributor"].bulk_save.assert_called_once()

        assert org == mock_common_deps["Organization"].update_data.return_value
        assert repo == mock_common_deps["Repository"].update_data.return_value

    def test_owasp_site_repo_skips_languages_and_releases(
        self, mock_common_deps, mock_gh_repository
    ):
        """Tests that OWASP site repos skip fetching languages and releases."""
        mock_common_deps["check_owasp"].return_value = True
        sync_repository(mock_gh_repository)
        mock_gh_repository.get_languages.assert_not_called()
        mock_common_deps["Release"].bulk_save.assert_called_once_with([])

    def test_archived_repo_skips_syncing_items(self, mock_repo, mock_gh_repository):
        """Tests that archived repos skip syncing milestones, issues, and PRs."""
        mock_repo.is_archived = True
        sync_repository(mock_gh_repository)
        mock_gh_repository.get_milestones.assert_not_called()
        mock_gh_repository.get_issues.assert_not_called()
        mock_gh_repository.get_pulls.assert_not_called()

    def test_repo_with_issue_tracking_disabled(
        self, mock_common_deps, mock_gh_repository, mock_repo
    ):
        """Tests that repos with issue tracking disabled skip syncing issues."""
        mock_repo.track_issues = False
        sync_repository(mock_gh_repository)
        mock_gh_repository.get_issues.assert_not_called()
        mock_common_deps["logger"].info.assert_called_with(
            "Skipping issues sync for %s", mock_repo.name
        )

    def test_sync_stops_when_item_is_older_than_until_date(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that syncing stops for items older than the 'until' date."""
        now = timezone.now()
        mock_repo.latest_updated_issue = MagicMock(updated_at=now - td(days=10))
        gh_issue_new = gh_item_factory(updated_at=now - td(days=1))
        gh_issue_old = gh_item_factory(updated_at=now - td(days=20))
        mock_gh_repository.get_issues.return_value = [gh_issue_new, gh_issue_old]

        sync_repository(mock_gh_repository)

        mock_common_deps["Issue"].update_data.assert_called_once_with(
            gh_issue_new,
            author=mock_common_deps["User"].update_data.return_value,
            milestone=None,
            repository=mock_repo,
        )

    def test_label_sync_handles_unknownobjectexception(
        self, mock_common_deps, mock_gh_repository, gh_item_factory
    ):
        """Tests that UnknownObjectException is caught during label sync."""
        gh_issue = gh_item_factory(labels=[MagicMock()])
        mock_gh_repository.get_issues.return_value = [gh_issue]
        mock_common_deps["Label"].update_data.side_effect = UnknownObjectException(
            status=404, data={}, headers={}
        )
        issue_url_mock = mock_common_deps["Issue"].update_data.return_value.url

        sync_repository(mock_gh_repository)

        mock_common_deps["logger"].exception.assert_called_once_with(
            "Couldn't get GitHub issue label %s", issue_url_mock
        )

    def test_contributor_sync_skips_if_user_update_fails(
        self, mock_common_deps, mock_gh_repository
    ):
        """Tests that a contributor is skipped if User.update_data returns None."""
        gh_valid = MagicMock(name="gh_contributor_valid")
        gh_invalid = MagicMock(name="gh_contributor_invalid")
        mock_gh_repository.get_contributors.return_value = [gh_valid, gh_invalid]
        mock_common_deps["RepositoryContributor"].update_data.side_effect = (
            lambda gh_contributor, **kwargs: gh_contributor  # noqa: ARG005
        )
        owner_user = MagicMock(name="owner_user")
        valid_user = MagicMock(name="valid_user")
        mock_common_deps["User"].update_data.side_effect = [
            owner_user,
            valid_user,
            None,
        ]

        sync_repository(mock_gh_repository)

        mock_common_deps["RepositoryContributor"].update_data.assert_called_once_with(
            gh_valid,
            repository=mock_common_deps["Repository"].update_data.return_value,
            user=valid_user,
        )
        mock_common_deps["RepositoryContributor"].bulk_save.assert_called_once_with([gh_valid])

    def test_no_organization_on_gh_repository(self, mock_common_deps, mock_gh_repository):
        """Tests that sync works correctly when the repo has no organization."""
        mock_gh_repository.organization = None
        sync_repository(mock_gh_repository)
        mock_common_deps["Organization"].update_data.assert_not_called()
        mock_common_deps["User"].update_data.assert_called_once()
        mock_common_deps["Repository"].update_data.assert_called_once()

    def test_not_archived_and_owasp_site_repo(
        self, mock_common_deps, mock_gh_repository, mock_repo
    ):
        """Tests an OWASP site repo that is not archived proceeds with item sync."""
        mock_common_deps["check_owasp"].return_value = True
        mock_repo.is_archived = False
        sync_repository(mock_gh_repository)
        mock_gh_repository.get_languages.assert_not_called()
        mock_gh_repository.get_milestones.assert_called_once()
        mock_gh_repository.get_issues.assert_called_once()
        mock_gh_repository.get_pulls.assert_called_once()

    def test_release_bulk_save_with_new_release(
        self, mock_common_deps, mock_gh_repository, mock_repo
    ):
        """Tests that Release.bulk_save receives the expected list when a new release is found."""
        mock_common_deps["Release"].objects.filter.return_value.values_list.return_value = set()
        gh_release = MagicMock(name="gh_release")
        mock_gh_repository.get_releases.return_value = [gh_release]
        mock_updated_release = mock_common_deps["Release"].update_data.return_value

        sync_repository(mock_gh_repository)

        mock_common_deps["Release"].update_data.assert_called_once_with(
            gh_release,
            author=mock_common_deps["User"].update_data.return_value,
            repository=mock_repo,
            save=False,
        )
        mock_common_deps["Release"].bulk_save.assert_called_once_with([mock_updated_release])

    def test_initial_sync_uses_30_day_fallback(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that the 30-day fallback is used for initial sync."""
        now = timezone.now()
        mock_repo.latest_updated_issue = None
        gh_issue_recent = gh_item_factory(updated_at=now - td(days=25))
        gh_issue_ancient = gh_item_factory(updated_at=now - td(days=35))
        mock_gh_repository.get_issues.return_value = [gh_issue_recent, gh_issue_ancient]

        sync_repository(mock_gh_repository)

        mock_common_deps["Issue"].update_data.assert_called_once_with(
            gh_issue_recent,
            author=mock_common_deps["User"].update_data.return_value,
            milestone=None,
            repository=mock_repo,
        )

    def test_skips_issues_that_are_pull_requests(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Ensures that items from get_issues with a pull_request attribute are skipped."""
        gh_issue_is_pr = gh_item_factory(pull_request=True)
        gh_issue_is_issue = gh_item_factory()
        mock_gh_repository.get_issues.return_value = [gh_issue_is_pr, gh_issue_is_issue]

        sync_repository(mock_gh_repository)

        mock_common_deps["Issue"].update_data.assert_called_once_with(
            gh_issue_is_issue,
            author=mock_common_deps["User"].update_data.return_value,
            milestone=None,
            repository=mock_repo,
        )

    def test_syncs_milestone_on_issue(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that milestones are correctly synced when attached to an issue."""
        gh_milestone = gh_item_factory()
        gh_issue = gh_item_factory(milestone=gh_milestone)
        mock_gh_repository.get_issues.return_value = [gh_issue]

        sync_repository(mock_gh_repository)

        mock_common_deps["Milestone"].update_data.assert_called_once_with(
            gh_milestone,
            author=mock_common_deps["User"].update_data.return_value,
            repository=mock_repo,
        )
        mock_common_deps["Issue"].update_data.assert_called_once()

    def test_syncs_assignees_on_pull_request(
        self, mock_common_deps, mock_gh_repository, gh_item_factory
    ):
        """Tests that assignees are correctly synced for a pull request."""
        gh_assignee = MagicMock()
        gh_pr = gh_item_factory(assignees=[gh_assignee])
        mock_gh_repository.get_pulls.return_value = [gh_pr]
        mock_pr_instance = mock_common_deps["PullRequest"].update_data.return_value
        mock_user_instance = mock_common_deps["User"].update_data.return_value

        sync_repository(mock_gh_repository)

        mock_common_deps["User"].update_data.assert_any_call(gh_assignee)
        mock_pr_instance.assignees.add.assert_called_once_with(mock_user_instance)

    def test_milestone_sync_stops_when_older_than_until(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that milestone syncing stops when an older milestone is reached."""
        recent_time = timezone.now()
        old_time = timezone.now() - td(days=60)

        gh_milestone_recent = gh_item_factory(updated_at=recent_time)
        gh_milestone_old = gh_item_factory(updated_at=old_time)
        mock_gh_repository.get_milestones.return_value = [gh_milestone_recent, gh_milestone_old]

        sync_repository(mock_gh_repository)

        assert mock_common_deps["Milestone"].update_data.call_count == 1

    def test_pull_request_sync_stops_when_older_than_until(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that pull request syncing stops when an older PR is reached."""
        recent_time = timezone.now()
        old_time = timezone.now() - td(days=60)

        gh_pr_recent = gh_item_factory(updated_at=recent_time)
        gh_pr_old = gh_item_factory(updated_at=old_time)
        mock_gh_repository.get_pulls.return_value = [gh_pr_recent, gh_pr_old]

        sync_repository(mock_gh_repository)

        assert mock_common_deps["PullRequest"].update_data.call_count == 1

    def test_issue_assignee_skipped_when_user_update_returns_none(
        self, mock_common_deps, mock_gh_repository, gh_item_factory
    ):
        """Tests that issue assignees are skipped when User.update_data returns None."""
        gh_assignee_valid = MagicMock()
        gh_assignee_invalid = MagicMock()
        gh_issue = gh_item_factory(assignees=[gh_assignee_valid, gh_assignee_invalid])
        mock_gh_repository.get_issues.return_value = [gh_issue]

        mock_issue_instance = mock_common_deps["Issue"].update_data.return_value
        valid_user = MagicMock()

        mock_common_deps["User"].update_data.side_effect = [
            MagicMock(),
            MagicMock(),
            valid_user,
            None,
        ]

        sync_repository(mock_gh_repository)

        mock_issue_instance.assignees.add.assert_called_once_with(valid_user)

    def test_pull_request_assignee_skipped_when_user_update_returns_none(
        self, mock_common_deps, mock_gh_repository, gh_item_factory
    ):
        """Tests that pull request assignees are skipped when User.update_data returns None."""
        gh_assignee_valid = MagicMock()
        gh_assignee_invalid = MagicMock()
        gh_pr = gh_item_factory(assignees=[gh_assignee_valid, gh_assignee_invalid])
        mock_gh_repository.get_pulls.return_value = [gh_pr]

        mock_pr_instance = mock_common_deps["PullRequest"].update_data.return_value
        valid_user = MagicMock()

        mock_common_deps["User"].update_data.side_effect = [
            MagicMock(),
            MagicMock(),
            valid_user,
            None,
        ]

        sync_repository(mock_gh_repository)

        mock_pr_instance.assignees.add.assert_called_once_with(valid_user)

    def test_pull_request_label_sync_handles_unknownobjectexception(
        self, mock_common_deps, mock_gh_repository, gh_item_factory
    ):
        """Tests that UnknownObjectException is caught during PR label sync."""
        gh_pr = gh_item_factory(labels=[MagicMock()])
        mock_gh_repository.get_pulls.return_value = [gh_pr]
        mock_common_deps["Label"].update_data.side_effect = UnknownObjectException(
            status=404, data={}, headers={}
        )
        pr_url_mock = mock_common_deps["PullRequest"].update_data.return_value.url

        sync_repository(mock_gh_repository)

        mock_common_deps["logger"].exception.assert_called_with(
            "Couldn't get GitHub pull request label %s", pr_url_mock
        )

    def test_release_sync_updates_existing_and_subsequent_releases(
        self, mock_common_deps, mock_gh_repository, mock_repo
    ):
        """Tests that release syncing batch-loads existing releases and continues to later ones."""
        gh_release_new = MagicMock(name="gh_release_new")
        gh_release_existing = MagicMock(name="gh_release_existing")
        gh_release_backport = MagicMock(name="gh_release_backport")
        mock_gh_repository.get_releases.return_value = [
            gh_release_new,
            gh_release_existing,
            gh_release_backport,
        ]
        mock_common_deps["Release"].get_node_id.side_effect = [
            "new_id",
            "existing_id",
            "backport_id",
            "new_id",
            "existing_id",
            "backport_id",
        ]
        existing_release = MagicMock(node_id="existing_id", nest_updated_at=None)
        mock_common_deps["Release"].objects.filter.return_value = [existing_release]
        new_release = MagicMock()
        backport_release = MagicMock()
        mock_common_deps["Release"].update_data.side_effect = [new_release, backport_release]

        sync_repository(mock_gh_repository)

        mock_common_deps["Release"].objects.filter.assert_called_once_with(
            node_id__in=["new_id", "existing_id", "backport_id"]
        )
        existing_release.from_github.assert_called_once_with(
            gh_release_existing,
            author=mock_common_deps["User"].update_data.return_value,
            repository=mock_repo,
        )
        assert existing_release.nest_updated_at is not None
        assert mock_common_deps["Release"].update_data.call_count == 2
        for gh_release in (gh_release_new, gh_release_backport):
            mock_common_deps["Release"].update_data.assert_any_call(
                gh_release,
                author=mock_common_deps["User"].update_data.return_value,
                repository=mock_repo,
                save=False,
            )
        mock_common_deps["Release"].bulk_save.assert_called_once_with(
            [new_release, existing_release, backport_release]
        )

    def test_issue_sync_passes_since_parameter(
        self, mock_common_deps, mock_gh_repository, mock_repo
    ):
        """Tests that get_issues receives an inclusive 1s-offset since=until."""
        until = timezone.now() - td(days=3)
        mock_repo.latest_updated_issue = MagicMock(updated_at=until)

        sync_repository(mock_gh_repository)

        mock_gh_repository.get_issues.assert_called_once_with(
            direction="desc",
            since=until - td(seconds=1),
            sort="updated",
            state="all",
        )

    def test_issue_sync_processes_oldest_first_on_partial_failure(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that issues are persisted oldest-first on mid-loop failure."""
        now = timezone.now()
        mock_repo.latest_updated_issue = MagicMock(updated_at=now - td(days=10))
        gh_issue_newest = gh_item_factory(updated_at=now - td(days=1))
        gh_issue_older = gh_item_factory(updated_at=now - td(days=5))
        mock_gh_repository.get_issues.return_value = [gh_issue_newest, gh_issue_older]

        mock_issue_older = MagicMock()
        mock_common_deps["Issue"].update_data.side_effect = [
            mock_issue_older,
            RuntimeError("OpenAI failure"),
        ]

        with pytest.raises(RuntimeError, match="OpenAI failure"):
            sync_repository(mock_gh_repository)

        calls = mock_common_deps["Issue"].update_data.call_args_list
        assert [c[0][0] for c in calls] == [gh_issue_older, gh_issue_newest]
        assert mock_common_deps["transaction"].atomic.call_count == 2

    def test_issue_sync_api_failure_writes_nothing(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that an API pagination failure before collection finishes saves no issues."""
        now = timezone.now()
        mock_repo.latest_updated_issue = MagicMock(updated_at=now - td(days=10))
        gh_issue_newest = gh_item_factory(updated_at=now - td(days=1))

        def failing_pages():
            yield gh_issue_newest
            raise RuntimeError

        mock_gh_repository.get_issues.return_value = failing_pages()

        with pytest.raises(RuntimeError):
            sync_repository(mock_gh_repository)

        mock_common_deps["Issue"].update_data.assert_not_called()

    def test_milestone_sync_processes_oldest_first(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that collected milestones are processed oldest-first."""
        now = timezone.now()
        mock_repo.latest_updated_milestone = MagicMock(updated_at=now - td(days=10))
        gh_milestone_newest = gh_item_factory(updated_at=now - td(days=1))
        gh_milestone_older = gh_item_factory(updated_at=now - td(days=5))
        mock_gh_repository.get_milestones.return_value = [gh_milestone_newest, gh_milestone_older]

        sync_repository(mock_gh_repository)

        calls = mock_common_deps["Milestone"].update_data.call_args_list
        assert [c[0][0] for c in calls] == [gh_milestone_older, gh_milestone_newest]

    def test_pull_request_sync_processes_oldest_first(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that collected pull requests are processed oldest-first."""
        now = timezone.now()
        mock_repo.latest_updated_pull_request = MagicMock(updated_at=now - td(days=10))
        gh_pr_newest = gh_item_factory(updated_at=now - td(days=1))
        gh_pr_older = gh_item_factory(updated_at=now - td(days=5))
        mock_gh_repository.get_pulls.return_value = [gh_pr_newest, gh_pr_older]

        sync_repository(mock_gh_repository)

        calls = mock_common_deps["PullRequest"].update_data.call_args_list
        assert [c[0][0] for c in calls] == [gh_pr_older, gh_pr_newest]

    def test_pull_request_sync_caps_refreshed_updated_at(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that updated_at is capped at listing time if detail fetch advances it."""
        now = timezone.now()
        listing_time = now - td(days=2)
        refreshed_time = now - td(hours=1)
        mock_repo.latest_updated_pull_request = MagicMock(updated_at=now - td(days=10))
        gh_pr = gh_item_factory(updated_at=listing_time)
        mock_gh_repository.get_pulls.return_value = [gh_pr]
        pr_instance = mock_common_deps["PullRequest"].update_data.return_value
        pr_instance.updated_at = refreshed_time

        sync_repository(mock_gh_repository)

        assert pr_instance.updated_at == listing_time
        pr_instance.save.assert_called_once_with(update_fields=("updated_at",))

    def test_issue_linked_milestone_caps_updated_at_at_milestone_watermark(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests that inline milestone writes do not advance latest_updated_milestone."""
        now = timezone.now()
        milestone_watermark = now - td(days=2)
        concurrent_time = now - td(hours=1)
        mock_repo.latest_updated_milestone = MagicMock(updated_at=milestone_watermark)
        gh_issue = gh_item_factory(milestone=gh_item_factory())
        mock_gh_repository.get_issues.return_value = [gh_issue]
        milestone_instance = mock_common_deps["Milestone"].update_data.return_value
        milestone_instance.updated_at = concurrent_time

        sync_repository(mock_gh_repository)

        assert milestone_instance.updated_at == milestone_watermark
        milestone_instance.save.assert_called_once_with(update_fields=("updated_at",))

    def test_sync_repository_full_scenario(
        self, mock_common_deps, mock_gh_repository, mock_repo, gh_item_factory
    ):
        """Tests a complex scenario covering multiple uncovered edge cases."""
        pre_provided_org = MagicMock()
        pre_provided_user = MagicMock()
        gh_milestone = gh_item_factory(labels=[MagicMock()])
        mock_gh_repository.get_milestones.return_value = [gh_milestone]
        gh_issue = gh_item_factory(assignees=[MagicMock()])
        mock_gh_repository.get_issues.return_value = [gh_issue]
        gh_pr = gh_item_factory(milestone=gh_item_factory(), labels=[MagicMock()])
        mock_gh_repository.get_pulls.return_value = [gh_pr]
        mock_common_deps["Label"].update_data.side_effect = [
            UnknownObjectException(status=404, data={}, headers={}),
            MagicMock(),
        ]

        sync_repository(
            mock_gh_repository,
            organization=pre_provided_org,
            user=pre_provided_user,
        )

        assert not mock_common_deps["Organization"].update_data.called
        assert mock_gh_repository.owner not in [
            c[0][0] for c in mock_common_deps["User"].update_data.call_args_list
        ]
        mock_common_deps["Milestone"].update_data.assert_any_call(
            gh_milestone,
            author=mock_common_deps["User"].update_data.return_value,
            repository=mock_repo,
        )
        mock_common_deps["logger"].exception.assert_any_call(
            "Couldn't get GitHub milestone label %s",
            mock_common_deps["Milestone"].update_data.return_value.url,
        )
        mock_common_deps["Issue"].update_data.assert_called_once()
        mock_common_deps["Issue"].update_data.return_value.assignees.add.assert_called_once_with(
            mock_common_deps["User"].update_data.return_value
        )
        mock_common_deps["PullRequest"].update_data.assert_called_once()
        mock_common_deps["Milestone"].update_data.assert_any_call(
            gh_pr.milestone,
            author=mock_common_deps["User"].update_data.return_value,
            repository=mock_repo,
        )
        mock_common_deps["PullRequest"].update_data.return_value.labels.add.assert_called_once()


class TestSyncIssueComments:
    """Tests for the sync_issue_comments function."""

    @pytest.fixture
    def mock_comment_deps(self, mocker):
        """Mock all dependencies for the sync_issue_comments function."""
        return {
            "User": mocker.patch("apps.github.common.User"),
            "Comment": mocker.patch("apps.github.common.Comment"),
            "logger": mocker.patch("apps.github.common.logger"),
        }

    @pytest.fixture
    def mock_gh_client(self):
        """Provide a mock GitHub client."""
        return MagicMock()

    @pytest.fixture
    def mock_issue(self):
        """Provide a mock Issue model instance."""
        issue = MagicMock()
        issue.number = 42
        issue.repository = MagicMock()
        issue.repository.path = "owasp/test-repo"
        issue.latest_comment = None
        issue.updated_at = timezone.now() - td(days=1)
        return issue

    def test_sync_issue_comments_no_repository(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test that sync_issue_comments logs warning when issue has no repository."""
        mock_issue.repository = None

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_comment_deps["logger"].warning.assert_called_once_with(
            "Issue #%s has no repository, skipping", mock_issue.number
        )

    def test_sync_issue_comments_basic_success(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test successful comment sync."""
        mock_gh_comment = MagicMock()
        mock_gh_comment.user = MagicMock()
        mock_gh_comment.id = 123

        mock_gh_repo = MagicMock()
        mock_gh_issue = MagicMock()
        mock_gh_repo.get_issue.return_value = mock_gh_issue
        mock_gh_issue.get_comments.return_value = [mock_gh_comment]
        mock_gh_client.get_repo.return_value = mock_gh_repo

        mock_comment_deps["User"].update_data.return_value = MagicMock()
        mock_comment = MagicMock()
        mock_comment_deps["Comment"].update_data.return_value = mock_comment

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_comment_deps["User"].update_data.assert_called_with(mock_gh_comment.user)
        mock_comment_deps["Comment"].update_data.assert_called_once()
        mock_comment_deps["Comment"].bulk_save.assert_called_once_with([mock_comment])

    def test_sync_issue_comments_with_latest_comment(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test sync_issue_comments uses latest_comment time for 'since'."""
        mock_issue.latest_comment = MagicMock()
        mock_issue.latest_comment.updated_at = timezone.now() - td(days=2)
        mock_issue.latest_comment.created_at = timezone.now() - td(days=3)

        mock_gh_repo = MagicMock()
        mock_gh_issue = MagicMock()
        mock_gh_repo.get_issue.return_value = mock_gh_issue
        mock_gh_issue.get_comments.return_value = []
        mock_gh_client.get_repo.return_value = mock_gh_repo

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_gh_issue.get_comments.assert_called_once_with(
            since=mock_issue.latest_comment.updated_at
        )

    def test_sync_issue_comments_author_update_fails(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test sync_issue_comments skips comment when author update fails."""
        mock_gh_comment = MagicMock()
        mock_gh_comment.user = MagicMock()
        mock_gh_comment.id = 456

        mock_gh_repo = MagicMock()
        mock_gh_issue = MagicMock()
        mock_gh_repo.get_issue.return_value = mock_gh_issue
        mock_gh_issue.get_comments.return_value = [mock_gh_comment]
        mock_gh_client.get_repo.return_value = mock_gh_repo

        mock_comment_deps["User"].update_data.return_value = None

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_comment_deps["logger"].warning.assert_called_with(
            "Could not sync author for comment %s", mock_gh_comment.id
        )
        mock_comment_deps["Comment"].update_data.assert_not_called()
        mock_comment_deps["Comment"].bulk_save.assert_not_called()

    def test_sync_issue_comments_unknown_object_exception(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test sync_issue_comments handles UnknownObjectException."""
        mock_gh_client.get_repo.side_effect = UnknownObjectException(
            status=404, data={}, headers={}
        )

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_comment_deps["logger"].warning.assert_called()

    def test_sync_issue_comments_unexpected_exception(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test sync_issue_comments handles unexpected exceptions."""
        mock_gh_client.get_repo.side_effect = RuntimeError("Unexpected error")

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_comment_deps["logger"].exception.assert_called()

    def test_sync_issue_comments_no_since_date(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test sync_issue_comments with no since date fallback."""
        mock_issue.latest_comment = None
        mock_issue.updated_at = None

        mock_gh_repo = MagicMock()
        mock_gh_issue = MagicMock()
        mock_gh_repo.get_issue.return_value = mock_gh_issue
        mock_gh_issue.get_comments.return_value = []
        mock_gh_client.get_repo.return_value = mock_gh_repo

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_gh_issue.get_comments.assert_called_once_with()

    def test_sync_issue_comments_first_sync_ignores_issue_updated_at(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test sync_issue_comments fetches all comments when none are stored."""
        mock_issue.latest_comment = None
        mock_issue.updated_at = timezone.now()

        mock_gh_repo = MagicMock()
        mock_gh_issue = MagicMock()
        mock_gh_repo.get_issue.return_value = mock_gh_issue
        mock_gh_issue.get_comments.return_value = []
        mock_gh_client.get_repo.return_value = mock_gh_repo

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_gh_issue.get_comments.assert_called_once_with()

    def test_sync_issue_comments_skips_comment_without_user(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test a comment with no author does not stop the other comments."""
        mock_issue.latest_comment = None
        gh_comment = MagicMock()
        mock_gh_issue = mock_gh_client.get_repo.return_value.get_issue.return_value
        mock_gh_issue.get_comments.return_value = [MagicMock(user=None), gh_comment]

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_comment_deps["User"].update_data.assert_called_once_with(gh_comment.user)
        mock_comment_deps["Comment"].update_data.assert_called_once_with(
            gh_comment,
            author=mock_comment_deps["User"].update_data.return_value,
            content_object=mock_issue,
            save=False,
        )
        mock_comment_deps["Comment"].bulk_save.assert_called_once_with(
            [mock_comment_deps["Comment"].update_data.return_value]
        )

    def test_sync_issue_comments_latest_comment_uses_created_at(
        self, mock_comment_deps, mock_gh_client, mock_issue
    ):
        """Test sync_issue_comments uses created_at when updated_at is None."""
        created_at = timezone.now() - td(days=5)
        mock_issue.latest_comment = MagicMock()
        mock_issue.latest_comment.updated_at = None
        mock_issue.latest_comment.created_at = created_at

        mock_gh_repo = MagicMock()
        mock_gh_issue = MagicMock()
        mock_gh_repo.get_issue.return_value = mock_gh_issue
        mock_gh_issue.get_comments.return_value = []
        mock_gh_client.get_repo.return_value = mock_gh_repo

        sync_issue_comments(mock_gh_client, mock_issue)

        mock_gh_issue.get_comments.assert_called_once_with(since=created_at)
