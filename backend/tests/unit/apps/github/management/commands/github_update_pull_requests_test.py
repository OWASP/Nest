from io import StringIO
from unittest.mock import MagicMock

import pytest
from django.core.management.base import CommandError
from django.db.models import Q

from apps.common.models import BATCH_SIZE
from apps.github.management.commands.github_update_pull_requests import (
    Command,
    extract_issue_references,
)


class SliceableQuerySet:
    """Minimal keyset-capable queryset double for batched command tests."""

    def __init__(self, items):
        self._items = items
        self.slices: list[slice] = []
        self.keyset_filters: list[tuple[int, slice]] = []

    def __getitem__(self, item):
        """Return a sliced subset of items and record the requested slice."""
        self.slices.append(item)
        return self._items[item]

    def filter(self, *, id__gt):
        """Return a keyset-filtered sliceable view after ``id__gt``."""
        remaining = [obj for obj in self._items if obj.id > id__gt]
        parent = self

        class KeysetSubset:
            def __getitem__(self, item):
                parent.keyset_filters.append((id__gt, item))
                return remaining[item]

        return KeysetSubset()


def _make_repo(
    repo_id=1,
    name="nest",
    key=None,
    owner_login="owasp",
    org_login=None,
):
    repo = MagicMock(name="Repository")
    repo.id = repo_id
    repo.name = name
    repo.key = name.lower() if key is None else key
    if owner_login is not None:
        repo.owner = MagicMock()
        repo.owner.login = owner_login
    else:
        repo.owner = None
    if org_login is not None:
        repo.organization = MagicMock()
        repo.organization.login = org_login
    else:
        repo.organization = None
    return repo


def _make_pr(
    pr_id=100,
    number=456,
    body="",
    repository=None,
    related_issues=None,
    refetched_issues=None,
):
    pr = MagicMock(name="PullRequest")
    pr.id = pr_id
    pr.number = number
    pr.body = body
    pr.repository = repository
    pr.related_issues = MagicMock()
    prefetched = list(related_issues or [])
    live = prefetched if refetched_issues is None else list(refetched_issues)
    pr.related_issues.all.return_value = prefetched
    pr.related_issues.values_list.return_value = [(issue.id, issue.number) for issue in live]
    return pr


def _make_issue(issue_id, number):
    issue = MagicMock(name="Issue")
    issue.id = issue_id
    issue.number = number
    return issue


def _patch_pr_queryset(mocker, items, *, filtered=False, locked_bodies=None):
    qs = SliceableQuerySet(items)
    mock_pr_objects = mocker.patch(
        "apps.github.management.commands.github_update_pull_requests.PullRequest.objects"
    )
    target_qs = MagicMock()
    target_qs.__getitem__.side_effect = qs.__getitem__
    target_qs.filter.side_effect = qs.filter
    if filtered:
        ordered_qs = MagicMock()
        ordered_qs.__getitem__.return_value = []
        ordered_qs.filter.return_value = target_qs
    else:
        ordered_qs = target_qs

    queryset_chain = mock_pr_objects.select_related.return_value.prefetch_related.return_value
    queryset_chain.order_by.return_value = ordered_qs

    bodies = [pr.body or "" for pr in items] if locked_bodies is None else locked_bodies
    body_by_pr_id = {pr.id: body for pr, body in zip(items, bodies, strict=True)}
    locked_qs = mock_pr_objects.select_for_update.return_value
    locked_qs.filter.side_effect = lambda *, pk: MagicMock(
        values_list=MagicMock(
            return_value=MagicMock(first=MagicMock(return_value=body_by_pr_id.get(pk)))
        )
    )
    return mock_pr_objects, ordered_qs, qs


class TestExtractIssueReferences:
    @pytest.mark.parametrize(
        ("body", "expected"),
        [
            ("", []),
            ("Just a normal PR description.", []),
            ("This closes #123", [(None, None, 123)]),
            ("Fixes: #123", [(None, None, 123)]),
            ("FIXED:#45 and resolves #67.", [(None, None, 45), (None, None, 67)]),
            ("Close: OWASP/Nest#89", [("owasp", "nest", 89)]),
            ("closed My-Org/my.repo_1#12", [("my-org", "my.repo_1", 12)]),
            (
                "Resolves https://github.com/OWASP/Nest/issues/321",
                [("owasp", "nest", 321)],
            ),
            (
                "Fix: http://www.github.com/owner/repo/issues/99#issuecomment-5",
                [("owner", "repo", 99)],
            ),
            (
                "Fixes #10, closes #10, and resolves OWASP/Nest#20 and owasp/nest#20",
                [(None, None, 10), ("owasp", "nest", 20)],
            ),
            ("Closes https://github.com/OWASP/Nest/pull/123", []),
            ("This prefixed #123 should not match", []),
            ("Fixes #123abc should not match", []),
            ("Fixes ./local#123 should not match", []),
            ("Fixes #0 and closes #99999999999999999999999999", []),
            ("Fixes: #" + "9" * 4301, []),
            ("Closes owner/repo#" + "9" * 4301, []),
            ("Resolves https://github.com/owner/repo/issues/" + "9" * 4301, []),
            (
                "Fixes #1 and closes #9223372036854775807",
                [(None, None, 1), (None, None, (1 << 63) - 1)],
            ),
            ("```python\nfixes #123\n```\ncloses #456", [(None, None, 456)]),
            ("```python\nfixes #123\ncloses #456", []),
            ("~~~\ncloses owner/repo#11\n~~~\nfixes #22", [(None, None, 22)]),
            ("~~~~\n```\nfixes #123\n```\n~~~~\ncloses #456", [(None, None, 456)]),
            ("```\n    ```\nfixes #123\n```\ncloses #456", [(None, None, 456)]),
            ("> ```python\n> fixes #123\n> ```\ncloses #456", [(None, None, 456)]),
            (">```\n>fixes #123\n>```\ncloses #456", [(None, None, 456)]),
            ("> ```\n> example\n\nFixes #123", [(None, None, 123)]),
            ("```\n> ```\nFixes #123\n```", []),
            ("- ```\n  fixes #123\n  ```\ncloses #456", [(None, None, 456)]),
            ("- ```\n  fixes #123\ncloses #456", [(None, None, 456)]),
            ("1. ```\n   fixes #123\n   ```\ncloses #456", [(None, None, 456)]),
            ("1) closes #123\n-\n-     fixes #456", [(None, None, 123)]),
            ("    closes #123\n\tfixes #456", []),
            ("- item\n\n    Fixes #123", [(None, None, 123)]),
            ("- item\n\n      Fixes #123", []),
            ("-    item\n\n      Fixes #123", [(None, None, 123)]),
            ("-    item\n\n         Fixes #123", []),
            ("-\titem\n\n        Fixes: #123", []),
            ("-\titem\n\n    Fixes: #123", [(None, None, 123)]),
            ("-\t  Fixes: #123", []),
            ("> -\t  Fixes: #123", [(None, None, 123)]),
            (">\t  ```\n> Fixes: #123\n> ```", [(None, None, 123)]),
            ("10.\titem\n\n        Fixes: #123", []),
            ("- item\n\nFixes #123", [(None, None, 123)]),
            ("Use `` ``` ``.\nFixes #123\nUse `` ``` ``.", [(None, None, 123)]),
            ("```fixes #123``` closes #456", [(None, None, 456)]),
            ("Use `fixes #123` and ``closes #456`` in prose; resolves #789", [(None, None, 789)]),
            ("`example\nFixes: #123\nexample`", []),
            ("`example\n# Fixes #123\nexample`", [(None, None, 123)]),
            ("`example\n---\nFixes #123\nexample`", [(None, None, 123)]),
            ("`foo\n===\nFixes #123\nbar`", [(None, None, 123)]),
            ("- `foo\n- Fixes #123\n- bar`", [(None, None, 123)]),
            ("`a `` b fixes #123` closes #456", [(None, None, 456)]),
            ("It's `unclosed\n\nFixes #123", [(None, None, 123)]),
            ("Fixes #123 `foo ``", [(None, None, 123)]),
            ("Use `a\nb <!-- c` and Fixes #123", [(None, None, 123)]),
            ("<!-- fixes #123 -->\nfixes #321", [(None, None, 321)]),
            ("<!-- fixes #123 --> Fixes #321", [(None, None, 321)]),
            ("<!-- fixes #123 -->", []),
            ("<!--\n\nFixes #123\n-->", []),
            ("<!--\nfixes #123 `unclosed\n-->\ncloses #654", [(None, None, 654)]),
            ("<!--\n```\n-->\nFixes #123", [(None, None, 123)]),
            ("<!--\nstill comment\n-->Fixes #123", [(None, None, 123)]),
            ("Text <!-- ` --> Fixes #123 <!-- ` --> end.", [(None, None, 123)]),
            ("Use `<!--` to comment\nFixes #123", [(None, None, 123)]),
            ("Fixes #123 <!-- fixes #456", [(None, None, 123)]),
            (
                "## Fixes #123\n#\n####### not heading\n#tag closes #456",
                [(None, None, 123), (None, None, 456)],
            ),
            ("## <!-- fixes #123 -->\n---\nFixes #456", [(None, None, 456)]),
            ("Text <!-- a\n# Fixes #123\nb --> Fixes #456", [(None, None, 456)]),
            ("Text <!-- a\n```\nFixes #123\n--> Fixes #456", [(None, None, 456)]),
            ("Text <!-- a\n---\nFixes #123\n--> Fixes #456", [(None, None, 456)]),
            ("Text <!-- a\n# Fixes #123 --> Fixes #456", [(None, None, 456)]),
            ("Text <!-- a\n``` --> Fixes #456", [(None, None, 456)]),
            ("Text <!-- a\n--- --> Fixes #456", [(None, None, 456)]),
            ("<!-- comment --> ```\nFixes #1\n```", [(None, None, 1)]),
            ("<!-- comment --> ---\nFixes #1", [(None, None, 1)]),
            ("<!-- comment --> # Fixes #1", [(None, None, 1)]),
            ("<!--\ncomment\n--> ```\nFixes #1\n```", [(None, None, 1)]),
            ("<!--\ncomment\n-->    Fixes #1", [(None, None, 1)]),
            ("<!-- a --> <!-- b\nFixes #1\n-->\nFixes #2", [(None, None, 2)]),
            ("<!-- comment -->\n    Fixes #1", []),
            ("<!-- comment --> # `\nFixes #1\n`", [(None, None, 1)]),
            ("<!-- comment --> ---\n    Fixes #1", []),
            ("<!--\ncomment\n--> # `\nFixes #1\n`", [(None, None, 1)]),
            ("<!--\ncomment\n--> ---\n    Fixes #1", []),
            ("Text <!-- a\n# h\nb --> `x\nFixes #1\ny`", []),
            ("> <!-- comment --> ```\n> Fixes #1\n> ```", [(None, None, 1)]),
            (r"\`Closes #12 and `x`", [(None, None, 12)]),
            (r"\\`Closes #12`", []),
            (r"\\\`Closes #12 and `x`", [(None, None, 12)]),
            (r"\<!-- Closes #12 -->", [(None, None, 12)]),
            (r"\\<!-- Closes #12 -->", []),
            (r"`Closes #12\` and Fixes #34", [(None, None, 34)]),
            ("1.item\n1234567890. item\n-item\n1.  Fixes #123", [(None, None, 123)]),
        ],
    )
    def test_extract_issue_references(self, body, expected):
        assert extract_issue_references(body) == expected


class TestGithubUpdatePullRequests:
    @pytest.fixture(autouse=True)
    def mock_atomic(self, mocker):
        return mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.transaction.atomic",
            return_value=MagicMock(),
        )

    @pytest.fixture(autouse=True)
    def mock_bulk_save(self, mocker):
        return mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.PullRequest.bulk_save"
        )

    @pytest.fixture
    def command(self):
        cmd = Command()
        cmd.stdout = StringIO()
        return cmd

    @pytest.mark.parametrize(
        ("argument_name", "expected_kwargs"),
        [
            (
                "--repository",
                {
                    "required": False,
                    "type": str,
                    "help": "Filter pull requests by repository (e.g. 'OWASP/Nest' or 'Nest').",
                },
            ),
            (
                "--batch-size",
                {
                    "default": BATCH_SIZE,
                    "required": False,
                    "type": int,
                    "help": (
                        f"Number of pull requests to process per batch (default: {BATCH_SIZE})."
                    ),
                },
            ),
            (
                "--offset",
                {
                    "default": 0,
                    "required": False,
                    "type": int,
                    "help": "Starting pull request offset (default: 0).",
                },
            ),
        ],
    )
    def test_add_arguments(self, command, argument_name, expected_kwargs):
        parser = MagicMock()
        command.add_arguments(parser)
        parser.add_argument.assert_any_call(argument_name, **expected_kwargs)

    @pytest.mark.parametrize(
        ("options", "expected_message"),
        [
            ({"batch_size": 0}, "Batch size must be a positive integer."),
            ({"batch_size": -5}, "Batch size must be a positive integer."),
            ({"offset": -1}, "Offset must be a non-negative integer."),
            ({"repository": ""}, "Repository filter cannot be empty."),
            ({"repository": "   "}, "Repository filter cannot be empty."),
            (
                {"repository": "/nest"},
                "Invalid repository format '/nest'. Expected 'owner/name' or 'name'.",
            ),
            (
                {"repository": "owasp/"},
                "Invalid repository format 'owasp/'. Expected 'owner/name' or 'name'.",
            ),
            (
                {"repository": "a/b/c"},
                "Invalid repository format 'a/b/c'. Expected 'owner/name' or 'name'.",
            ),
        ],
    )
    def test_handle_invalid_options(self, command, options, expected_message):
        with pytest.raises(CommandError, match=expected_message):
            command.handle(**options)

    def test_handle_links_same_and_cross_repo_issues(
        self, mocker, command, mock_atomic, mock_bulk_save
    ):
        main_repo = _make_repo(repo_id=1, name="Nest", owner_login="OWASP", org_login="OWASP")
        external_repo = _make_repo(
            repo_id=2, name="Other", owner_login=None, org_login="ExternalOrg"
        )
        pr = _make_pr(
            pr_id=100,
            number=456,
            body=(
                "Fixes: #123\n"
                "Closes OWASP/Nest#124\n"
                "Resolves https://github.com/ExternalOrg/Other/issues/45\n"
                "Fixes unknown/missing#999\n"
                "Closes #404"
            ),
            repository=main_repo,
        )
        mock_pr_objects, _, _ = _patch_pr_queryset(mocker, [pr])

        mock_repo_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Repository.objects"
        )
        mock_repo_objects.select_related.return_value.filter.return_value = [external_repo]

        mock_issue_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects"
        )
        mock_issue_objects.filter.return_value.values_list.return_value = [
            (10, 1, 123),
            (11, 1, 124),
            (20, 2, 45),
        ]

        command.handle()

        mock_pr_objects.select_related.assert_called_once_with(
            "repository",
            "repository__owner",
            "repository__organization",
        )
        (
            mock_pr_objects.select_related.return_value.prefetch_related.assert_called_once_with(
                "related_issues"
            )
        )
        (
            mock_pr_objects.select_related.return_value.prefetch_related.return_value.order_by
        ).assert_called_once_with("id")
        mock_repo_objects.select_related.assert_called_once_with("owner", "organization")
        repo_filter_args, repo_filter_kwargs = (
            mock_repo_objects.select_related.return_value.filter.call_args
        )
        assert repo_filter_args == (Q(owner__isnull=False) | Q(organization__isnull=False),)
        assert repo_filter_kwargs == {"key__in": {"missing", "other"}}

        mock_issue_objects.filter.assert_called_once_with(
            repository_id__in={1, 2},
            number__in={123, 124, 45, 404},
        )
        mock_issue_objects.filter.return_value.values_list.assert_called_once_with(
            "id", "repository_id", "number"
        )
        pr.related_issues.remove.assert_not_called()
        assert pr.related_issues.add.call_count == 1
        assert set(pr.related_issues.add.call_args.args) == {10, 11, 20}
        mock_atomic.assert_called_once_with()
        mock_atomic.return_value.__enter__.assert_called_once_with()
        mock_atomic.return_value.__exit__.assert_called_once()
        mock_pr_objects.select_for_update.return_value.filter.assert_called_once_with(pk=100)
        pr.related_issues.values_list.assert_called_once_with("id", "number")
        mock_bulk_save.assert_not_called()
        output = command.stdout.getvalue()
        assert "Linked PR #456 (Nest) -> Issues #45, #123, #124" in output
        assert "Linked: 3, Unlinked: 0" in output

    def test_handle_reconciles_stale_and_concurrent_links(
        self, mocker, command, mock_atomic, mock_bulk_save
    ):
        repo = _make_repo(repo_id=1, name="Nest")
        pr_removed = _make_pr(
            pr_id=101,
            number=1,
            body="Refactored docs, no longer fixes anything.",
            repository=repo,
            related_issues=[_make_issue(10, 123)],
            refetched_issues=[_make_issue(10, 123), _make_issue(12, 125)],
        )
        pr_replaced = _make_pr(
            pr_id=102,
            number=2,
            body="Fixes #456",
            repository=repo,
            related_issues=[_make_issue(10, 123), _make_issue(11, 124)],
        )
        pr_already_synced = _make_pr(
            pr_id=103,
            number=3,
            body="Fixes #456",
            repository=repo,
            related_issues=[_make_issue(10, 123)],
            refetched_issues=[_make_issue(20, 456)],
        )
        _patch_pr_queryset(mocker, [pr_removed, pr_replaced, pr_already_synced])

        mock_issue_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects"
        )
        mock_issue_objects.filter.return_value.values_list.return_value = [(20, 1, 456)]

        command.handle()

        mock_issue_objects.filter.assert_called_once_with(
            repository_id__in={1},
            number__in={456},
        )
        assert set(pr_removed.related_issues.remove.call_args.args) == {10, 12}
        pr_removed.related_issues.add.assert_not_called()
        assert set(pr_replaced.related_issues.remove.call_args.args) == {10, 11}
        pr_replaced.related_issues.add.assert_called_once_with(20)
        pr_already_synced.related_issues.remove.assert_not_called()
        pr_already_synced.related_issues.add.assert_not_called()
        assert mock_atomic.call_count == 3
        mock_bulk_save.assert_not_called()
        output = command.stdout.getvalue()
        assert "Unlinked PR #1 (Nest) -> Issues #123, #125" in output
        assert "Linked PR #2 (Nest) -> Issues #456" in output
        assert "Unlinked PR #2 (Nest) -> Issues #123, #124" in output
        assert "Linked: 1, Unlinked: 4" in output

    def test_handle_aborts_stale_write_on_concurrent_body_change_or_delete(
        self, mocker, command, mock_atomic
    ):
        repo = _make_repo(repo_id=1, name="Nest")
        pr_modified = _make_pr(
            pr_id=101,
            number=1,
            body="Initial text",
            repository=repo,
            related_issues=[_make_issue(10, 123)],
        )
        pr_deleted = _make_pr(
            pr_id=102,
            number=2,
            body="Other text",
            repository=repo,
            related_issues=[_make_issue(11, 124)],
        )
        _patch_pr_queryset(
            mocker,
            [pr_modified, pr_deleted],
            locked_bodies=["Fixes #123", None],
        )

        command.handle()

        assert mock_atomic.call_count == 2
        pr_modified.related_issues.remove.assert_not_called()
        pr_modified.related_issues.add.assert_not_called()
        pr_deleted.related_issues.remove.assert_not_called()
        pr_deleted.related_issues.add.assert_not_called()
        assert command.stdout.getvalue().strip() == "Linked: 0, Unlinked: 0"

    def test_handle_no_changes_skips_writes(self, mocker, command, mock_atomic, mock_bulk_save):
        repo = _make_repo(repo_id=1, name="Nest")
        pr = _make_pr(
            pr_id=100,
            number=456,
            body="This closes #123",
            repository=repo,
            related_issues=[_make_issue(10, 123)],
        )
        _patch_pr_queryset(mocker, [pr])

        mock_issue_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects"
        )
        mock_issue_objects.filter.return_value.values_list.return_value = [(10, 1, 123)]

        command.handle()

        pr.related_issues.add.assert_not_called()
        pr.related_issues.remove.assert_not_called()
        mock_atomic.assert_not_called()
        mock_bulk_save.assert_not_called()
        assert command.stdout.getvalue().strip() == "Linked: 0, Unlinked: 0"

    def test_handle_no_repo_skipped_and_no_keywords(self, mocker, command, mock_bulk_save):
        repo = _make_repo(repo_id=1, name="Nest")
        pr_no_repo = _make_pr(pr_id=100, number=1, body="Fixes #123", repository=None)
        pr_no_keywords = _make_pr(pr_id=101, number=2, body="Just a normal PR", repository=repo)
        _patch_pr_queryset(mocker, [pr_no_repo, pr_no_keywords])

        mock_issue_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects"
        )
        mock_repo_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Repository.objects"
        )

        command.handle()

        pr_no_repo.related_issues.add.assert_not_called()
        pr_no_repo.related_issues.remove.assert_not_called()
        mock_issue_objects.filter.assert_not_called()
        mock_repo_objects.select_related.assert_not_called()
        mock_bulk_save.assert_not_called()

    def test_handle_repository_scoping_and_keyset_batching(self, mocker, command):
        repo = _make_repo(repo_id=1, name="Nest")
        prs = [
            _make_pr(pr_id=1, number=1, body="Fixes #1", repository=repo),
            _make_pr(pr_id=2, number=2, body="Fixes #2", repository=repo),
            _make_pr(pr_id=3, number=3, body="Fixes #3", repository=repo),
            _make_pr(pr_id=4, number=4, body="Fixes #4", repository=repo),
        ]
        _, ordered_qs, sliceable_qs = _patch_pr_queryset(mocker, prs, filtered=True)

        mock_issue_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects"
        )
        mock_issue_objects.filter.return_value.values_list.side_effect = [
            [(102, 1, 2), (103, 1, 3)],
            [(104, 1, 4)],
        ]

        command.handle(repository="OWASP/Nest", batch_size=2, offset=1)

        filter_args, filter_kwargs = ordered_qs.filter.call_args
        assert filter_args == (
            Q(repository__owner__login__iexact="OWASP")
            | Q(repository__organization__login__iexact="OWASP"),
        )
        assert filter_kwargs == {"repository__key": "nest"}
        assert sliceable_qs.slices == [slice(1, 3)]
        assert sliceable_qs.keyset_filters == [(3, slice(None, 2))]
        assert mock_issue_objects.filter.call_args_list == [
            mocker.call(repository_id__in={1}, number__in={2, 3}),
            mocker.call(repository_id__in={1}, number__in={4}),
        ]
        prs[0].related_issues.add.assert_not_called()
        prs[1].related_issues.add.assert_called_once_with(102)
        prs[2].related_issues.add.assert_called_once_with(103)
        prs[3].related_issues.add.assert_called_once_with(104)

    def test_handle_repository_key_filter_and_empty_queryset(self, mocker, command):
        _, ordered_qs, sliceable_qs = _patch_pr_queryset(mocker, [], filtered=True)

        command.handle(repository="Nest", batch_size=2, offset=0)

        ordered_qs.filter.assert_called_once_with(repository__key="nest")
        assert sliceable_qs.slices == [slice(0, 2)]
        assert sliceable_qs.keyset_filters == []
        assert command.stdout.getvalue().strip() == "Linked: 0, Unlinked: 0"

    def test_handle_preserves_duplicate_repo_number_issues(self, mocker, command):
        repo = _make_repo(repo_id=1, name="Nest")
        pr = _make_pr(
            pr_id=100,
            number=456,
            body="Fixes #123",
            repository=repo,
            related_issues=[_make_issue(10, 123)],
        )
        _patch_pr_queryset(mocker, [pr])

        mock_issue_objects = mocker.patch(
            "apps.github.management.commands.github_update_pull_requests.Issue.objects"
        )
        mock_issue_objects.filter.return_value.values_list.return_value = [
            (10, 1, 123),
            (11, 1, 123),
        ]

        command.handle()

        pr.related_issues.remove.assert_not_called()
        pr.related_issues.add.assert_called_once_with(11)
        assert "Linked: 1, Unlinked: 0" in command.stdout.getvalue()
