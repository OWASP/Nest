"""PostgreSQL regression tests for member contribution heatmaps."""

from datetime import UTC, datetime, timedelta
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.github.models.commit import Commit
from apps.github.models.issue import Issue
from apps.github.models.pull_request import PullRequest
from apps.github.models.repository import Repository
from apps.github.models.user import User

COMMAND = "owasp_aggregate_member_contributions"
NOW = datetime(2026, 1, 5, 12, tzinfo=UTC)

pytestmark = pytest.mark.django_db


def create_members(count):
    """Create eligible members with one commit each."""
    (repo,) = Repository.objects.bulk_create(
        [
            Repository(
                key="repo",
                name="repo",
                node_id="repo",
                created_at=NOW,
                updated_at=NOW,
                pushed_at=NOW,
            )
        ]
    )
    users = User.objects.bulk_create(
        [
            User(
                login=f"user-{i}",
                node_id=f"user-{i}",
                created_at=NOW,
                updated_at=NOW,
                contributions_count=1,
            )
            for i in range(count)
        ]
    )
    Commit.objects.bulk_create(
        [
            Commit(
                author=user,
                repository=repo,
                node_id=user.login,
                message="Update README",
                sha=f"{user.pk:040x}",
                created_at=NOW,
            )
            for user in users
        ]
    )
    return users, repo


def measure(**options):
    """Warm up the command and capture SQL on the second run."""
    with patch("django.utils.timezone.now", return_value=NOW):
        call_command(COMMAND, stdout=StringIO(), **options)
        with CaptureQueriesContext(connection) as queries:
            call_command(COMMAND, stdout=StringIO(), **options)
    return len(queries)


def test_query_count_per_batch():
    """Keep the query count constant as the batch fills up."""
    users, _ = create_members(5)
    User.objects.exclude(pk=users[0].pk).update(contributions_count=0)
    single = measure()
    User.objects.update(contributions_count=1)
    full = measure()
    for data in User.objects.values_list("contribution_data", flat=True):
        assert data["2026-01-05"] == 1
        assert sum(data.values()) == 1
    assert single == full == 6


def test_mixed_activity_across_batches():
    """Keep authors and dates separate across a partial final batch."""
    users, repo = create_members(5)
    for model in (Issue, PullRequest):
        model.objects.bulk_create(
            [
                model(
                    author=user,
                    repository=repo,
                    node_id=user.login,
                    number=i + 1,
                    title=f"Activity {i + 1}",
                    created_at=NOW - timedelta(days=i % 2),
                    updated_at=NOW,
                )
                for i, user in enumerate(users)
            ]
        )
    measure(batch_size=2, days=2)
    for i, user in enumerate(users):
        user.refresh_from_db()
        assert user.contribution_data == {
            "2026-01-03": 0,
            "2026-01-04": 2 if i % 2 else 0,
            "2026-01-05": 1 if i % 2 else 3,
        }


def test_specific_member():
    """Refresh only the requested member even when their counter is zero."""
    (target, other), _ = create_members(2)
    User.objects.filter(pk=target.pk).update(contributions_count=0)
    original = other.contribution_data
    measure(user=target.login, days=0)
    target.refresh_from_db()
    other.refresh_from_db()
    assert target.contribution_data == {"2026-01-05": 1}
    assert other.contribution_data == original
