from apps.github.management.commands.github_update_pull_requests import Command


class TestGithubUpdatePullRequests:
    def test_handle_links_issues(self, mocker):
        mock_repo = mocker.Mock(name="Repository", id=1)
        mock_repo.name = "test-repo"

        mock_issue = mocker.Mock(name="Issue", id=10, number=123)
        mock_issue.repository = mock_repo

        mock_pr = mocker.Mock(name="PullRequest", id=100, number=456)
        mock_pr.repository = mock_repo
        mock_pr.body = "This closes #123"
        mock_pr.related_issues = mocker.Mock()
        mock_pr.related_issues.values_list.return_value = []

        mock_pr_qs = mocker.Mock()
        mock_pr_qs.select_related.return_value.all.return_value = [mock_pr]

        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.objects",
            mock_pr_qs,
        )

        mock_issue_qs = mocker.Mock()
        mock_issue_qs.filter.return_value = [mock_issue]
        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects",
            mock_issue_qs,
        )

        command = Command()
        command.stdout = mocker.Mock()
        command.handle()

        mock_issue_qs.filter.assert_called_with(repository=mock_repo, number__in={123})
        mock_pr.related_issues.add.assert_called_with(10)

    def test_handle_no_repo_skipped(self, mocker):
        mock_pr = mocker.Mock(name="PullRequest", id=100, number=456)
        mock_pr.repository = None
        mock_pr.related_issues = mocker.Mock()

        mock_pr_qs = mocker.Mock()
        mock_pr_qs.select_related.return_value.all.return_value = [mock_pr]

        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.objects",
            mock_pr_qs,
        )

        command = Command()
        command.stdout = mocker.Mock()
        command.handle()

        mock_pr.related_issues.add.assert_not_called()

    def test_handle_no_keywords(self, mocker):
        mock_repo = mocker.Mock(name="Repository")
        mock_pr = mocker.Mock(name="PullRequest", id=100, number=456)
        mock_pr.repository = mock_repo
        mock_pr.body = "Just a normal PR"

        mock_pr_qs = mocker.Mock()
        mock_pr_qs.select_related.return_value.all.return_value = [mock_pr]
        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.objects",
            mock_pr_qs,
        )

        mock_issue_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects"
        )

        command = Command()
        command.stdout = mocker.Mock()
        command.handle()

        mock_issue_objects.filter.assert_not_called()

    def test_handle_no_new_issues_to_link(self, mocker):
        """Test that PRs with all issues already linked don't get updated."""
        mock_repo = mocker.Mock(name="Repository", id=1)
        mock_repo.name = "test-repo"

        mock_issue = mocker.Mock(name="Issue", id=10, number=123)
        mock_issue.repository = mock_repo

        mock_pr = mocker.Mock(name="PullRequest", id=100, number=456)
        mock_pr.repository = mock_repo
        mock_pr.body = "This closes #123"
        mock_pr.related_issues = mocker.Mock()
        mock_pr.related_issues.values_list.return_value = [10]

        mock_pr_qs = mocker.Mock()
        mock_pr_qs.select_related.return_value.all.return_value = [mock_pr]

        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.objects",
            mock_pr_qs,
        )

        mock_issue_qs = mocker.Mock()
        mock_issue_qs.filter.return_value = [mock_issue]
        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects",
            mock_issue_qs,
        )

        command = Command()
        command.stdout = mocker.Mock()
        command.handle()

        mock_issue_qs.filter.assert_called_with(repository=mock_repo, number__in={123})
        mock_pr.related_issues.add.assert_not_called()

    def test_handle_links_issue_from_another_repository(self, mocker):
        source_repo = mocker.Mock(name="SourceRepository", id=1)
        source_repo.name = "nest"

        target_repo = mocker.Mock(name="TargetRepository", id=2)
        target_repo.name = "other-repo"

        mock_issue = mocker.Mock(name="Issue", id=20, number=123)
        mock_issue.repository = target_repo

        mock_pr = mocker.Mock(name="PullRequest", id=100, number=456)
        mock_pr.repository = source_repo
        mock_pr.body = "This fixes OWASP/other-repo#123"
        mock_pr.related_issues = mocker.Mock()
        mock_pr.related_issues.values_list.return_value = []

        mock_pr_qs = mocker.Mock()
        mock_pr_qs.select_related.return_value.all.return_value = [mock_pr]

        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.objects",
            mock_pr_qs,
        )

        repository_filter = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Repository.objects.filter"
        )
        repository_filter.return_value.first.return_value = target_repo

        mock_issue_qs = mocker.Mock()
        mock_issue_qs.filter.return_value = [mock_issue]
        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects",
            mock_issue_qs,
        )

        command = Command()
        command.stdout = mocker.Mock()
        command.handle()

        repository_filter.assert_called_once_with(
            owner__login__iexact="OWASP",
            name__iexact="other-repo",
        )
        mock_issue_qs.filter.assert_called_with(
            repository=target_repo,
            number__in={123},
        )
        mock_pr.related_issues.add.assert_called_with(20)

    def test_handle_links_local_and_cross_repository_issues(self, mocker):
        source_repo = mocker.Mock(name="SourceRepository", id=1)
        source_repo.name = "nest"

        target_repo = mocker.Mock(name="TargetRepository", id=2)
        target_repo.name = "other-repo"

        local_issue = mocker.Mock(name="LocalIssue", id=10, number=123)
        cross_repo_issue = mocker.Mock(name="CrossRepoIssue", id=20, number=123)

        mock_pr = mocker.Mock(name="PullRequest", id=100, number=789)
        mock_pr.repository = source_repo
        mock_pr.body = "Fixes #123\nCloses OWASP/other-repo#123"
        mock_pr.related_issues = mocker.Mock()
        mock_pr.related_issues.values_list.return_value = []

        mock_pr_qs = mocker.Mock()
        mock_pr_qs.select_related.return_value.all.return_value = [mock_pr]

        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.objects",
            mock_pr_qs,
        )

        repository_filter = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Repository.objects.filter"
        )
        repository_filter.return_value.first.return_value = target_repo

        mock_issue_qs = mocker.Mock()
        mock_issue_qs.filter.side_effect = [
            [local_issue],
            [cross_repo_issue],
        ]
        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects",
            mock_issue_qs,
        )

        command = Command()
        command.stdout = mocker.Mock()
        command.handle()

        assert mock_issue_qs.filter.call_args_list == [
            mocker.call(repository=source_repo, number__in={123}),
            mocker.call(repository=target_repo, number__in={123}),
        ]

        mock_pr.related_issues.add.assert_called_once()
        linked_ids = set(mock_pr.related_issues.add.call_args.args)
        assert linked_ids == {10, 20}

    def test_handle_skips_issue_from_unknown_repository(self, mocker):
        mock_repo = mocker.Mock(name="Repository", id=1)
        mock_repo.name = "nest"

        mock_pr = mocker.Mock(name="PullRequest", id=100, number=456)
        mock_pr.repository = mock_repo
        mock_pr.body = "Fixes UnknownOrg/missing-repo#123"
        mock_pr.related_issues = mocker.Mock()
        mock_pr.related_issues.values_list.return_value = []

        mock_pr_qs = mocker.Mock()
        mock_pr_qs.select_related.return_value.all.return_value = [mock_pr]

        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.objects",
            mock_pr_qs,
        )

        repository_filter = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Repository.objects.filter"
        )
        repository_filter.return_value.first.return_value = None

        issue_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects"
        )

        command = Command()
        command.stdout = mocker.Mock()
        command.handle()

        repository_filter.assert_called_once()
        issue_objects.filter.assert_not_called()
        mock_pr.related_issues.add.assert_not_called()

    def test_handle_does_not_link_duplicate_issue_references(self, mocker):
        mock_repo = mocker.Mock(name="Repository", id=1)
        mock_repo.name = "nest"

        target_repo = mocker.Mock(name="TargetRepository", id=2)
        target_repo.name = "other-repo"

        mock_issue = mocker.Mock(name="Issue", id=20, number=123)

        mock_pr = mocker.Mock(name="PullRequest", id=100, number=456)
        mock_pr.repository = mock_repo
        mock_pr.body = "Fixes OWASP/other-repo#123\nCloses OWASP/other-repo#123"
        mock_pr.related_issues = mocker.Mock()
        mock_pr.related_issues.values_list.return_value = []

        mock_pr_qs = mocker.Mock()
        mock_pr_qs.select_related.return_value.all.return_value = [mock_pr]

        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.objects",
            mock_pr_qs,
        )

        repository_filter = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Repository.objects.filter"
        )
        repository_filter.return_value.first.return_value = target_repo

        mock_issue_qs = mocker.Mock()
        mock_issue_qs.filter.return_value = [mock_issue]
        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects",
            mock_issue_qs,
        )

        command = Command()
        command.stdout = mocker.Mock()
        command.handle()

        repository_filter.assert_called_once()
        mock_issue_qs.filter.assert_called_once_with(
            repository=target_repo,
            number__in={123},
        )
        mock_pr.related_issues.add.assert_called_once_with(20)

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

        existing_issue = mocker.Mock(name="ExistingIssue", id=20, number=123)

        mock_pr = mocker.Mock(name="PullRequest", id=100, number=456)
        mock_pr.repository = source_repo
        mock_pr.body = "Fixes OWASP/other-repo#123"
        mock_pr.related_issues = mocker.Mock()
        mock_pr.related_issues.values_list.return_value = [20]

        mock_pr_qs = mocker.Mock()
        mock_pr_qs.select_related.return_value.all.return_value = [mock_pr]

        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.objects",
            mock_pr_qs,
        )

        repository_filter = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Repository.objects.filter"
        )
        repository_filter.return_value.first.return_value = target_repo

        mock_issue_qs = mocker.Mock()
        mock_issue_qs.filter.return_value = [existing_issue]
        mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects",
            mock_issue_qs,
        )

        command = Command()
        command.stdout = mocker.Mock()
        command.handle()

        mock_pr.related_issues.add.assert_not_called()
