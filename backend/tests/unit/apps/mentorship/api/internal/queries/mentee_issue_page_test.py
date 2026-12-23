"""PostgreSQL regression tests for the mentee profile's assignment list."""

import logging
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.github.models import Issue, User
from apps.mentorship.models import Mentee, MenteeModule, Module, Program, Task
from apps.owasp.models import Project
from settings.graphql import schema

logger = logging.getLogger(__name__)

pytestmark = pytest.mark.django_db

QUERY = """
query ProfileIssues($mentee: String!, $offset: Int!, $limit: Int!, $status: MenteeIssueStatus,
                    $deadline: MenteeIssueDeadlineCategory) {
  getMenteeModuleIssuesPage(programKey: "program", moduleKey: "module", menteeKey: $mentee,
    offset: $offset, limit: $limit, status: $status, deadlineCategory: $deadline) {
    items { issue { number labels assignees { login name avatarUrl } } taskDeadline }
    totalCount openCount closedCount matchingCount
  }
}
"""


def test_profile_can_reach_the_oldest_overdue_assignment() -> None:
    """Find the oldest assignment across pages and filters with bounded queries."""
    now = datetime(2026, 12, 19, 12, tzinfo=UTC)
    dates = {"started_at": now - timedelta(days=90), "ended_at": now + timedelta(days=30)}
    mentee_user, other_user = User.objects.bulk_create(
        [
            User(login=login, node_id=login, created_at=now, updated_at=now)
            for login in ("mentee", "other")
        ]
    )
    project = Project.objects.bulk_create([Project(key="project", name="Project")])[0]
    program = Program.objects.bulk_create(
        [Program(key="program", name="Program", status=Program.ProgramStatus.PUBLISHED, **dates)]
    )[0]
    module = Module.objects.create(
        program=program, project=project, key="module", name="Module", **dates
    )
    mentee = Mentee.objects.create(github_user=mentee_user)
    MenteeModule.objects.create(module=module, mentee=mentee, **dates)
    issues = Issue.objects.bulk_create(
        [
            Issue(
                node_id=f"issue-{number}",
                number=number,
                title=f"Issue {number}",
                created_at=now if number > 1 else dates["started_at"],
                updated_at=now,
                state="closed" if number > 1 else "open",
            )
            for number in range(1, 52)
        ]
    )
    module.issues.add(*issues)
    Issue.assignees.through.objects.bulk_create(
        [Issue.assignees.through(issue_id=issue.pk, user_id=mentee_user.pk) for issue in issues]
        + [Issue.assignees.through(issue_id=issues[0].pk, user_id=other_user.pk)]
    )
    Task.objects.bulk_create(
        [
            Task(
                module=module,
                issue=issues[0],
                assignee=mentee_user,
                deadline_at=now - timedelta(days=2),
            ),
            Task(
                module=module,
                issue=issues[1],
                assignee=mentee_user,
                deadline_at=now.replace(hour=0) + timedelta(days=7),
            ),
            Task(
                module=module,
                issue=issues[2],
                assignee=mentee_user,
                deadline_at=now.replace(hour=0) + timedelta(days=8),
            ),
            Task(
                module=module,
                issue=issues[0],
                assignee=other_user,
                deadline_at=now + timedelta(days=2),
            ),
        ]
    )

    def fetch(**variables):
        request = SimpleNamespace(user=SimpleNamespace(is_authenticated=True))
        with (
            patch.object(timezone, "now", return_value=now),
            CaptureQueriesContext(connection) as queries,
        ):
            result = schema.execute_sync(
                QUERY,
                context_value=SimpleNamespace(request=request),
                variable_values={"limit": 20, "offset": 0, "mentee": "mentee", **variables},
            )
        assert not result.errors, result.errors
        return result.data["getMenteeModuleIssuesPage"], len(queries)

    first, first_queries = fetch()
    assert (first["totalCount"], first["openCount"], first["closedCount"]) == (51, 1, 50)
    assert [row["issue"]["number"] for row in first["items"]] == list(range(51, 31, -1))
    second, _ = fetch(offset=20)
    assert [row["issue"]["number"] for row in second["items"]] == list(range(31, 11, -1))
    third, _ = fetch(offset=40)
    assert [row["issue"]["number"] for row in third["items"]] == list(range(11, 0, -1))
    open_page, _ = fetch(status="OPEN")
    assert open_page["matchingCount"] == 1
    assert [row["issue"]["number"] for row in open_page["items"]] == [1]
    overdue, _ = fetch(status="OPEN", deadline="OVERDUE")
    assert overdue["matchingCount"] == 1
    assert [row["issue"]["number"] for row in overdue["items"]] == [1]
    assert overdue["items"][0]["taskDeadline"] == (now - timedelta(days=2)).isoformat()
    assert fetch(status="OPEN", deadline="DUE_SOON")[0]["matchingCount"] == 0
    assert fetch(deadline="NO_DEADLINE")[0]["matchingCount"] == 48
    due_soon, _ = fetch(deadline="DUE_SOON")
    assert [row["issue"]["number"] for row in due_soon["items"]] == [2]
    upcoming, _ = fetch(deadline="UPCOMING")
    assert [row["issue"]["number"] for row in upcoming["items"]] == [3]
    assert fetch(offset=60)[0]["items"] == []
    assert fetch(offset=-1)[0] == first
    assert fetch(mentee="other")[0] == {
        "totalCount": 0,
        "openCount": 0,
        "closedCount": 0,
        "matchingCount": 0,
        "items": [],
    }
    _, single_queries = fetch(limit=1)
    assert first_queries == single_queries
    logger.info(
        "51 assignments across three pages; Open + Overdue returns issue 1; "
        "SQL statements: 1 row=%s, 20 rows=%s",
        single_queries,
        first_queries,
    )
