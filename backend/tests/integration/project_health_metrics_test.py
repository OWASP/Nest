"""PostgreSQL query-count tests for the project health dashboard."""

from datetime import datetime
from types import SimpleNamespace

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.github.models.user import User
from apps.owasp.models.project import Project
from apps.owasp.models.project_health_metrics import ProjectHealthMetrics
from settings.graphql import schema

DASHBOARD_QUERY = """
    query Dashboard($limit: Int!) {
        projectHealthMetrics(filters: {}, pagination: {limit: $limit, offset: 0}) {
            id
            createdAt
            contributorsCount
            forksCount
            projectKey
            projectName
            score
            starsCount
        }
        projectHealthMetricsDistinctLength(filters: {})
    }
"""


@pytest.mark.django_db
def test_dashboard_timestamp_query_count(rf, django_user_model):
    """Fetch metric timestamps without additional queries as the page grows."""
    request = rf.get("/graphql/")
    request.user = django_user_model(github_user=User(is_owasp_staff=True))
    context = SimpleNamespace(request=request)
    projects = Project.objects.bulk_create(
        [Project(key=f"project-{i}", name=f"Project {i}") for i in range(5)]
    )
    metrics = ProjectHealthMetrics.objects.bulk_create(
        [ProjectHealthMetrics(project=project, score=80) for project in projects]
    )
    timestamps = {metric.project.key: metric.nest_created_at for metric in metrics}

    def query_count(limit):
        variables = {"limit": limit}
        schema.execute_sync(DASHBOARD_QUERY, variable_values=variables, context_value=context)
        with CaptureQueriesContext(connection) as queries:
            result = schema.execute_sync(
                DASHBOARD_QUERY, variable_values=variables, context_value=context
            )
        assert not result.errors, result.errors
        assert result.data["projectHealthMetricsDistinctLength"] == len(metrics)
        rows = result.data["projectHealthMetrics"]
        assert len(rows) == limit
        for row in rows:
            assert datetime.fromisoformat(row["createdAt"]) == timestamps[row["projectKey"]]
        return len(queries)

    assert query_count(1) == query_count(5) == 2
