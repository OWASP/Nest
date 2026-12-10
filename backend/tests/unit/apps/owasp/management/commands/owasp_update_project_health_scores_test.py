from io import StringIO
from unittest.mock import MagicMock, patch

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.owasp.management.commands.owasp_update_project_health_scores import Command
from apps.owasp.models.project_health_metrics import ProjectHealthMetrics
from apps.owasp.models.project_health_requirements import ProjectHealthRequirements

EXPECTED_SCORE = 34.0


class TestUpdateProjectHealthMetricsScoreCommand:
    @pytest.fixture(autouse=True)
    def _setup(self):
        """Set up test environment."""
        self.stdout = StringIO()
        self.command = Command()
        with (
            patch(
                "apps.owasp.models.project_health_metrics.ProjectHealthMetrics.objects.filter"
            ) as metrics_patch,
            patch(
                "apps.owasp.models.project_health_requirements.ProjectHealthRequirements.objects.all"
            ) as requirements_patch,
            patch(
                "apps.owasp.models.project_health_metrics.ProjectHealthMetrics.bulk_save"
            ) as bulk_save_patch,
        ):
            self.mock_metrics = metrics_patch
            self.mock_requirements = requirements_patch
            self.mock_bulk_save = bulk_save_patch
            yield

    def test_handle_successful_update(self):
        """Test successful metrics score update."""
        fields_weights = {
            "age_days": (5, 6),
            "contributors_count": (5, 6),
            "forks_count": (5, 6),
            "last_release_days": (5, 6),
            "last_commit_days": (5, 6),
            "open_issues_count": (7, 6),
            "open_pull_requests_count": (5, 6),
            "owasp_page_last_update_days": (5, 6),
            "last_pull_request_days": (5, 6),
            "recent_releases_count": (5, 6),
            "stars_count": (5, 6),
            "total_pull_requests_count": (5, 6),
            "total_releases_count": (5, 6),
            "unanswered_issues_count": (7, 6),
            "unassigned_issues_count": (7, 6),
        }

        # Create mock metrics with test data
        mock_metric = MagicMock(spec=ProjectHealthMetrics)
        mock_requirements = MagicMock(spec=ProjectHealthRequirements)
        for field, (metric_weight, requirement_weight) in fields_weights.items():
            setattr(mock_metric, field, metric_weight)
            setattr(mock_requirements, field, requirement_weight)
        mock_metric.project.level = "test_level"
        mock_metric.project.name = "Test Project"
        mock_metric.is_funding_requirements_compliant = True
        mock_metric.is_leader_requirements_compliant = True
        self.mock_metrics.return_value.select_related.return_value = [mock_metric]
        self.mock_requirements.return_value = [mock_requirements]
        mock_requirements.level = "test_level"
        # Execute command
        with patch("sys.stdout", new=self.stdout):
            call_command("owasp_update_project_health_scores")

        self.mock_requirements.assert_called_once()

        # Check if score was calculated correctly and persisted with revision guard
        self.mock_metrics.assert_any_call(
            id=mock_metric.id,
            score__isnull=True,
            nest_updated_at=mock_metric.nest_updated_at,
        )
        self.mock_metrics.return_value.update.assert_called_once_with(score=EXPECTED_SCORE)
        assert mock_metric.score == EXPECTED_SCORE
        assert "Updated project health scores successfully." in self.stdout.getvalue()
        assert "Updating score for project: Test Project" in self.stdout.getvalue()

    @pytest.mark.parametrize(
        ("timestamp_overrides", "issue_count", "expected_score"),
        [
            ({}, 0, 18.0),
            ({"last_committed_at": timezone.now()}, 100, 6.0),
            ({"pull_request_last_created_at": timezone.now()}, 100, 6.0),
            ({"last_released_at": timezone.now()}, 100, 6.0),
            ({"owasp_page_last_updated_at": timezone.now()}, 100, 6.0),
        ],
    )
    def test_handle_null_timestamps_scoring(
        self, timestamp_overrides, issue_count, expected_score
    ):
        """Skip backward fields with null timestamps while scoring present ones."""
        mock_metric = MagicMock(spec=ProjectHealthMetrics)
        mock_metric.project.level = "test_level"
        mock_metric.project.name = "Test Project"

        for field in (
            "created_at",
            "last_committed_at",
            "pull_request_last_created_at",
            "last_released_at",
            "owasp_page_last_updated_at",
        ):
            setattr(mock_metric, field, timestamp_overrides.get(field))

        for field in (
            "age_days",
            "last_commit_days",
            "last_pull_request_days",
            "last_release_days",
            "owasp_page_last_update_days",
            "contributors_count",
            "forks_count",
            "open_pull_requests_count",
            "recent_releases_count",
            "stars_count",
            "total_pull_requests_count",
            "total_releases_count",
        ):
            setattr(mock_metric, field, 0)

        mock_metric.is_funding_requirements_compliant = False
        mock_metric.is_leader_requirements_compliant = False
        mock_metric.open_issues_count = issue_count
        mock_metric.unanswered_issues_count = issue_count
        mock_metric.unassigned_issues_count = issue_count

        mock_requirements = MagicMock(spec=ProjectHealthRequirements)
        mock_requirements.level = "test_level"
        for field in (
            "age_days",
            "contributors_count",
            "forks_count",
            "last_commit_days",
            "last_pull_request_days",
            "last_release_days",
            "open_issues_count",
            "open_pull_requests_count",
            "owasp_page_last_update_days",
            "recent_releases_count",
            "stars_count",
            "total_pull_requests_count",
            "total_releases_count",
            "unanswered_issues_count",
            "unassigned_issues_count",
        ):
            setattr(mock_requirements, field, 30)
        mock_requirements.is_funding_requirements_compliant = True
        mock_requirements.is_leader_requirements_compliant = True

        self.mock_metrics.return_value.select_related.return_value = [mock_metric]
        self.mock_requirements.return_value = [mock_requirements]

        with patch("sys.stdout", new=self.stdout):
            call_command("owasp_update_project_health_scores")

        assert mock_metric.score == expected_score
