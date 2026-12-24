"""Tests for community member contributions aggregation command."""

from argparse import ArgumentParser
from datetime import UTC, datetime, timedelta
from io import StringIO
from unittest import mock

import pytest

from apps.owasp.management.commands import owasp_aggregate_member_contributions as command

NOW = datetime(2024, 1, 5, tzinfo=UTC)


@pytest.fixture
def members():
    """Mock the member queryset and bulk writes."""
    with mock.patch.object(command, "User") as user:
        yield user


@pytest.fixture
def activity():
    """Provide empty daily counts for each activity model."""
    with (
        mock.patch.object(command, "Commit") as commit,
        mock.patch.object(command, "PullRequest") as pull_request,
        mock.patch.object(command, "Issue") as issue,
    ):
        for model in (commit, pull_request, issue):
            rows = model.objects.filter.return_value.values.return_value.annotate.return_value
            rows.order_by.return_value = []
        yield commit, pull_request, issue


def test_add_arguments():
    """Check the default date range and batch size."""
    parser = ArgumentParser()
    command.Command().add_arguments(parser)
    args = parser.parse_args([])
    assert args.user is None
    assert args.days == 365
    assert args.batch_size == 100


def test_batches(members, activity):
    """Group each activity type once per batch and persist only heatmaps."""
    users = [mock.Mock(pk=i) for i in range(1, 4)]
    queryset = members.objects.filter.return_value
    queryset.count.return_value = len(users)
    queryset.only.return_value.iterator.return_value = iter(users)
    commits, pull_requests, issues = (
        model.objects.filter.return_value.values.return_value.annotate.return_value
        for model in activity
    )
    today = NOW.date()
    yesterday = today - timedelta(days=1)
    commits.order_by.side_effect = [
        [
            {"author_id": 1, "date": today, "count": 2},
            {"author_id": 2, "date": yesterday, "count": 4},
        ],
        [],
    ]
    pull_requests.order_by.side_effect = [
        [{"author_id": 1, "date": today, "count": 1}],
        [{"author_id": 3, "date": today, "count": 2}],
    ]
    issues.order_by.side_effect = [
        [
            {"author_id": 1, "date": today, "count": 3},
            {"author_id": 1, "date": yesterday, "count": 1},
        ],
        [],
    ]

    with mock.patch.object(command.timezone, "now", return_value=NOW):
        command.Command(stdout=StringIO()).handle(days=2, batch_size=2)

    members.objects.filter.assert_called_once_with(contributions_count__gt=0)
    for model in activity:
        assert model.objects.filter.call_args_list == [
            mock.call(author_id__in=ids, created_at__gte=NOW - timedelta(days=2))
            for ids in ([1, 2], [3])
        ]
    assert members.bulk_save.call_args_list == [
        mock.call(users[:2], fields=["contribution_data"]),
        mock.call(users[2:], fields=["contribution_data"]),
    ]
    assert users[0].contribution_data == {"2024-01-03": 0, "2024-01-04": 1, "2024-01-05": 6}
    assert users[1].contribution_data == {"2024-01-03": 0, "2024-01-04": 4, "2024-01-05": 0}
    assert users[2].contribution_data == {"2024-01-03": 0, "2024-01-04": 0, "2024-01-05": 2}


@pytest.mark.parametrize(("size", "batches"), [(0, 0), (1, 1), (100, 1), (101, 2)])
def test_default_batch_size(members, activity, size, batches):
    """Read each activity type and save results once per nonempty batch."""
    queryset = members.objects.filter.return_value
    queryset.count.return_value = size
    queryset.only.return_value.iterator.return_value = (mock.Mock(pk=i) for i in range(size))

    command.Command(stdout=StringIO()).handle(days=0)

    for model in activity:
        assert model.objects.filter.call_count == batches
    assert members.bulk_save.call_count == batches


def test_specific_user(members, activity):
    """Handle a custom reporting period for one account with no activity."""
    user = mock.Mock(pk=1)
    queryset = members.objects.filter.return_value
    queryset.count.return_value = 1
    queryset.only.return_value.iterator.return_value = iter([user])
    with mock.patch.object(command.timezone, "now", return_value=NOW):
        command.Command(stdout=StringIO()).handle(user="member", days=90)
    members.objects.filter.assert_called_once_with(login="member")
    members.bulk_save.assert_called_once_with([user], fields=["contribution_data"])
    assert len(user.contribution_data) == 91
    assert all(value == 0 for value in user.contribution_data.values())
    for model in activity:
        model.objects.filter.assert_called_once_with(
            author_id__in=[1], created_at__gte=NOW - timedelta(days=90)
        )


def test_user_not_found(members):
    """Report a missing login without writing data."""
    members.objects.filter.return_value.exists.return_value = False
    output = StringIO()
    command.Command(stdout=output).handle(user="missing")
    assert "Member 'missing' not found" in output.getvalue()
    members.bulk_save.assert_not_called()
