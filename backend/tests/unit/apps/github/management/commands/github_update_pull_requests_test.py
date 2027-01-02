from contextlib import contextmanager

import pytest

import apps.github.management.commands.github_update_pull_requests as command_module
from apps.github.management.commands.github_update_pull_requests import Command


class TestGithubUpdatePullRequests:
    command_path = "apps.github.management.commands.github_update_pull_requests"

    def _setup(
        self,
        mocker,
        *,
        repository,
        body,
        issues=None,
        existing_ids=None,
        previously_linked_ids=None,
        manual_issue_ids=None,
        cross_repository=False,
        target_repository=None,
        issue_query_results=None,
        additional_pull_requests=None,
        deleted_pull_request_ids=None,
    ):
        """Set up mocks and execute the command."""
        pr = mocker.Mock(name="PullRequest", id=100, pk=100, number=456)
        transaction_state = {"active": False}
        pr.repository = repository
        pr.body = body
        pr.related_issues = mocker.Mock()
        pr.related_issues.values_list.return_value = existing_ids or []

        pr.closing_keyword_issues = mocker.Mock()
        pr.closing_keyword_issues.values_list.return_value = previously_linked_ids or []

        pr.manually_related_issues = mocker.Mock()
        pr.manually_related_issues.values_list.return_value = manual_issue_ids or []

        pr_objects = mocker.Mock()

        all_prs = [pr, *(additional_pull_requests or [])]

        for candidate in all_prs:
            candidate.pk = candidate.id

        deleted_pull_request_ids = set(deleted_pull_request_ids or [])

        pr_objects.values_list.return_value = [
            pr.pk,
            *deleted_pull_request_ids,
            *(candidate.pk for candidate in all_prs[1:]),
        ]

        def get_pull_request(pk):
            if pk in deleted_pull_request_ids:
                raise command_module.PullRequest.DoesNotExist

            return next(candidate for candidate in all_prs if candidate.pk == pk)

        pr_objects.select_related.return_value.select_for_update.return_value.get.side_effect = (
            get_pull_request
        )
        mocker.patch(f"{self.command_path}.PullRequest.objects", pr_objects)

        repository_filter = None
        if cross_repository:
            repository_filter = mocker.patch(f"{self.command_path}.Repository.objects.filter")
            repository_filter.return_value.first.return_value = target_repository

        issue_queryset = mocker.Mock()
        issue_queryset.select_related.return_value = issue_queryset

        if issue_query_results is not None:
            issue_queryset.filter.side_effect = issue_query_results
        else:
            issue_queryset.filter.return_value = issues or []

        mocker.patch(f"{self.command_path}.Issue.objects", issue_queryset)

        command = Command()
        command.stdout = mocker.Mock()

        @contextmanager
        def atomic_context():
            transaction_state["active"] = True
            try:
                yield
            finally:
                transaction_state["active"] = False

        mocker.patch(
            f"{self.command_path}.transaction.atomic",
            atomic_context,
        )

        def assert_in_transaction(mock_method):
            return_value = mock_method.return_value

            def side_effect(*_args, **_kwargs):
                assert transaction_state["active"], (
                    "Relationship operation ran outside transaction"
                )
                return return_value

            mock_method.side_effect = side_effect

        for operation in (
            pr.related_issues.values_list,
            pr.related_issues.add,
            pr.related_issues.remove,
            pr.closing_keyword_issues.values_list,
            pr.closing_keyword_issues.set,
            pr.manually_related_issues.values_list,
        ):
            assert_in_transaction(operation)

        command.handle()

        return pr, issue_queryset, repository_filter

    def _assert_cross_repository_issue_linked(
        self, pr, issue_queryset, repository_filter, target_repo
    ):
        repository_filter.assert_called_once_with(
            owner__login__iexact="OWASP",
            name__iexact="other-repo",
        )
        issue_queryset.filter.assert_called_once_with(
            repository=target_repo,
            number__in={123},
        )
        pr.related_issues.add.assert_called_once_with(20)
        pr.related_issues.remove.assert_not_called()

    def test_handle_links_issues(self, mocker):
        repository = mocker.Mock(name="Repository", id=1)
        repository.name = "test-repo"
        issue = mocker.Mock(name="Issue", id=10, number=123)

        pr, issue_queryset, _ = self._setup(
            mocker,
            repository=repository,
            body="This closes #123",
            issues=[issue],
        )

        issue_queryset.filter.assert_called_once_with(
            repository=repository,
            number__in={123},
        )
        pr.related_issues.add.assert_called_once_with(10)
        pr.closing_keyword_issues.set.assert_called_once_with({10})

    def test_handle_no_repo_skipped(self, mocker):
        pr, _, _ = self._setup(
            mocker,
            repository=None,
            body="Closes #123",
        )

        pr.related_issues.add.assert_not_called()

    def test_handle_no_keywords(self, mocker):
        repository = mocker.Mock(name="Repository")

        _, issue_queryset, _ = self._setup(
            mocker,
            repository=repository,
            body="Just a normal PR",
        )

        issue_queryset.filter.assert_not_called()

    def test_handle_no_new_issues_to_link(self, mocker):
        repository = mocker.Mock(name="Repository", id=1)
        issue = mocker.Mock(name="Issue", id=10, number=123)

        pr, issue_queryset, _ = self._setup(
            mocker,
            repository=repository,
            body="This closes #123",
            issues=[issue],
            existing_ids=[10],
        )

        issue_queryset.filter.assert_called_once_with(
            repository=repository,
            number__in={123},
        )
        pr.related_issues.add.assert_not_called()

    def test_handle_preserves_manual_issue_when_automatic_link_is_removed(self, mocker):
        repository = mocker.Mock(name="Repository", id=1)

        pr, _, _ = self._setup(
            mocker,
            repository=repository,
            body="Updated PR description without closing references.",
            existing_ids=[10, 20],
            previously_linked_ids=[10],
            manual_issue_ids=[10, 20],
        )

        pr.related_issues.remove.assert_not_called()
        pr.related_issues.add.assert_not_called()
        pr.related_issues.set.assert_not_called()
        pr.closing_keyword_issues.set.assert_called_once_with(set())

    def test_handle_removes_stale_closing_keyword_issue(self, mocker):
        repository = mocker.Mock(name="Repository", id=1)

        pr, _, _ = self._setup(
            mocker,
            repository=repository,
            body="Updated PR description without closing references.",
            existing_ids=[10],
            previously_linked_ids=[10],
        )

        pr.related_issues.remove.assert_called_once_with(10)
        pr.related_issues.add.assert_not_called()
        pr.closing_keyword_issues.set.assert_called_once_with(set())

    @pytest.mark.parametrize(
        ("body", "expected_issue_numbers"),
        [
            ("Closes #123", {123}),
            (f"Closes #{'9' * 20}", set()),
            ("Closes #9223372036854775808", set()),
        ],
    )
    def test_handle_preserves_tracked_issue_when_reference_is_unresolved(
        self, mocker, body, expected_issue_numbers
    ):
        repository = mocker.Mock(name="Repository", id=1)

        pr, issue_queryset, _ = self._setup(
            mocker,
            repository=repository,
            body=body,
            existing_ids=[10],
            previously_linked_ids=[10],
            issues=[],
        )

        if expected_issue_numbers:
            issue_queryset.filter.assert_called_once_with(
                repository=repository,
                number__in=expected_issue_numbers,
            )
        else:
            issue_queryset.filter.assert_not_called()

        pr.related_issues.set.assert_not_called()
        pr.related_issues.remove.assert_not_called()
        pr.related_issues.add.assert_not_called()
        pr.closing_keyword_issues.set.assert_not_called()

    def test_handle_skips_deleted_pr_and_processes_next_pr(self, mocker):
        repository = mocker.Mock(name="Repository", id=1)
        issue = mocker.Mock(name="Issue", id=10, number=123)

        valid_pr = mocker.Mock(
            name="ValidPullRequest",
            id=101,
            number=457,
            repository=repository,
            body="Closes #123",
        )
        valid_pr.related_issues.values_list.return_value = []
        valid_pr.closing_keyword_issues.values_list.return_value = []
        valid_pr.manually_related_issues.values_list.return_value = []

        pr, issue_queryset, _ = self._setup(
            mocker,
            repository=repository,
            body=f"Closes #{'9' * 4301}",
            issues=[issue],
            additional_pull_requests=[valid_pr],
            deleted_pull_request_ids=[999],
        )

        issue_queryset.filter.assert_called_once_with(
            repository=repository,
            number__in={123},
        )
        pr.related_issues.set.assert_not_called()
        valid_pr.related_issues.add.assert_called_once_with(10)

    def test_handle_links_local_and_cross_repository_issues(self, mocker):
        source_repo = mocker.Mock(name="SourceRepository", id=1)
        target_repo = mocker.Mock(name="TargetRepository", id=2)
        local_issue = mocker.Mock(name="LocalIssue", id=10, number=123)
        cross_repository_issue = mocker.Mock(name="CrossRepositoryIssue", id=20, number=123)

        pr, issue_queryset, _ = self._setup(
            mocker,
            repository=source_repo,
            body="Closes #123 and fixes OWASP/other-repo#123",
            cross_repository=True,
            target_repository=target_repo,
            issue_query_results=[[local_issue], [cross_repository_issue]],
        )

        assert issue_queryset.filter.call_args_list == [
            mocker.call(repository=source_repo, number__in={123}),
            mocker.call(repository=target_repo, number__in={123}),
        ]

        assert pr.related_issues.add.call_count == 1
        assert set(pr.related_issues.add.call_args.args) == {10, 20}

    def test_handle_skips_issue_from_unknown_repository(self, mocker):
        repository = mocker.Mock(name="Repository", id=1)

        pr, issue_queryset, repository_filter = self._setup(
            mocker,
            repository=repository,
            body="Fixes UnknownOrg/missing-repo#123",
            cross_repository=True,
            target_repository=None,
        )

        repository_filter.assert_called_once()
        issue_queryset.filter.assert_not_called()
        pr.related_issues.add.assert_not_called()

    def test_handle_links_cross_repository_issue_reference_only_once(self, mocker):
        repository = mocker.Mock(name="Repository", id=1)
        target_repo = mocker.Mock(name="TargetRepository", id=2)
        issue = mocker.Mock(name="Issue", id=20, number=123)

        pr, issue_queryset, repository_filter = self._setup(
            mocker,
            repository=repository,
            body="Fixes OWASP/other-repo#123\nCloses OWASP/other-repo#123",
            issues=[issue],
            cross_repository=True,
            target_repository=target_repo,
        )

        self._assert_cross_repository_issue_linked(
            pr, issue_queryset, repository_filter, target_repo
        )

    def test_pattern_matches_closing_keyword_with_colon(self):
        match = Command.pattern.search("Closes: #123")

        assert match
        assert match.group("number") == "123"
        assert match.group("owner") is None

    def test_pattern_matches_cross_repository_reference_with_colon(self):
        match = Command.pattern.search("Fixes: OWASP/other-repo#123")

        assert match
        assert match.group("owner") == "OWASP"
        assert match.group("repo") == "other-repo"
        assert match.group("number") == "123"

    def test_handle_does_not_link_already_linked_cross_repository_issue(self, mocker):
        source_repo = mocker.Mock(name="SourceRepository", id=1)
        target_repo = mocker.Mock(name="TargetRepository", id=2)
        existing_issue = mocker.Mock(
            name="ExistingIssue",
            id=20,
            number=123,
        )

        pr, _, _ = self._setup(
            mocker,
            repository=source_repo,
            body="Fixes OWASP/other-repo#123",
            issues=[existing_issue],
            existing_ids=[20],
            cross_repository=True,
            target_repository=target_repo,
        )

        pr.related_issues.add.assert_not_called()

    def test_handle_does_not_track_preexisting_manual_issue(self, mocker):
        repository = mocker.Mock(name="Repository", id=1)
        issue = mocker.Mock(name="Issue", id=10, number=123)

        pr, _, _ = self._setup(
            mocker,
            repository=repository,
            body="Closes #123",
            issues=[issue],
            existing_ids=[10],
            previously_linked_ids=[],
            manual_issue_ids=[10],
        )

        pr.related_issues.add.assert_not_called()
        pr.related_issues.remove.assert_not_called()
        pr.closing_keyword_issues.set.assert_not_called()

    def test_handle_links_issue_when_repository_has_no_owner(self, mocker):
        repository = mocker.Mock(name="Repository", id=1)
        repository.name = "test-repo"
        repository.owner = None

        issue = mocker.Mock(name="Issue", id=30, number=123)
        issue.repository = repository

        pr, _, _ = self._setup(
            mocker,
            repository=repository,
            body="Closes #123",
            issues=[issue],
        )

        pr.related_issues.add.assert_called_once_with(30)

    def test_pattern_rejects_issue_number_followed_by_letters(self):
        match = Command.pattern.search("Fixes OWASP/repo#12x")

        assert match is None
