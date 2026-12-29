from datetime import timedelta
from io import StringIO
from unittest.mock import MagicMock, call, patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from apps.owasp.management.commands.owasp_update_project_health_scores import Command
from apps.owasp.models.project import Project
from apps.owasp.models.project_health_metrics import ProjectHealthMetrics
from apps.owasp.models.project_health_requirements import ProjectHealthRequirements

EXPECTED_SCORE = 34.0
MAX_SCORE = 100.0
MISSING_DATES_WEIGHT = 24.0
REQUIREMENT_DAYS = 365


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
                "apps.owasp.management.commands.owasp_update_project_health_scores.transaction.atomic"
            ) as transaction_atomic_patch,
        ):
            self.mock_metrics = metrics_patch
            self.mock_requirements = requirements_patch
            self.mock_transaction_atomic = transaction_atomic_patch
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

        # Check if score was calculated correctly and persisted with revision guard.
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
        ("project_age_days", "expected_score"),
        [
            pytest.param(REQUIREMENT_DAYS - 1, MAX_SCORE, id="younger-than-requirement"),
            pytest.param(REQUIREMENT_DAYS, MAX_SCORE, id="equal-to-requirement"),
            pytest.param(
                REQUIREMENT_DAYS + 1,
                MAX_SCORE - MISSING_DATES_WEIGHT,
                id="older-than-requirement",
            ),
            pytest.param(None, MAX_SCORE - MISSING_DATES_WEIGHT, id="no-created-at"),
        ],
    )
    def test_handle_counts_missing_dates_from_project_start(
        self, project_age_days, expected_score
    ):
        """Test missing dates count from the project start, or earn nothing without one."""
        project = Project(name="Test Project", level="lab")
        metric = ProjectHealthMetrics(
            created_at=(
                None
                if project_age_days is None
                else timezone.now() - timedelta(days=project_age_days)
            ),
            is_funding_requirements_compliant=True,
            is_leader_requirements_compliant=True,
            project=project,
        )
        requirements = ProjectHealthRequirements(
            last_commit_days=REQUIREMENT_DAYS,
            last_pull_request_days=REQUIREMENT_DAYS,
            last_release_days=REQUIREMENT_DAYS,
            level=project.level,
            owasp_page_last_update_days=REQUIREMENT_DAYS,
        )
        self.mock_metrics.return_value.select_related.return_value = [metric]
        self.mock_requirements.return_value = [requirements]

        call_command("owasp_update_project_health_scores", stdout=self.stdout)

        assert metric.score == expected_score

    def test_handle_scores_activity_dates_without_created_at(self):
        """Test activity dates earn points when the project start date is missing."""
        activity_date = timezone.now() - timedelta(days=1)
        project = Project(name="Test Project", level="lab")
        metric = ProjectHealthMetrics(
            created_at=None,
            is_funding_requirements_compliant=True,
            is_leader_requirements_compliant=True,
            last_committed_at=activity_date,
            last_released_at=activity_date,
            owasp_page_last_updated_at=activity_date,
            project=project,
            pull_request_last_created_at=activity_date,
        )
        requirements = ProjectHealthRequirements(
            last_commit_days=REQUIREMENT_DAYS,
            last_pull_request_days=REQUIREMENT_DAYS,
            last_release_days=REQUIREMENT_DAYS,
            level=project.level,
            owasp_page_last_update_days=REQUIREMENT_DAYS,
        )
        self.mock_metrics.return_value.select_related.return_value = [metric]
        self.mock_requirements.return_value = [requirements]

        call_command("owasp_update_project_health_scores", stdout=self.stdout)

        assert metric.score == MAX_SCORE

    def _setup_concurrent_metrics_mock(
        self,
        metric: ProjectHealthMetrics,
        requirements: ProjectHealthRequirements,
        *,
        pending_exists: bool,
    ) -> tuple[MagicMock, MagicMock]:
        """Configure distinct queryset mocks for concurrent score update tests."""
        initial_qs = MagicMock()
        initial_qs.select_related.return_value = [metric]
        update_qs = MagicMock()
        update_qs.update.return_value = 0
        pending_qs = MagicMock()
        pending_qs.exists.return_value = pending_exists
        self.mock_metrics.side_effect = [initial_qs, update_qs, pending_qs]
        self.mock_requirements.return_value = [requirements]
        return update_qs, pending_qs

    def test_handle_raises_when_concurrent_refresh_leaves_metric_pending(self):
        """Raise CommandError if a concurrent refresh left the skipped metric without a score."""
        project = Project(name="Test Project", level="lab")
        metric = ProjectHealthMetrics(id=42, project=project)
        requirements = ProjectHealthRequirements(level=project.level)
        update_qs, pending_qs = self._setup_concurrent_metrics_mock(
            metric,
            requirements,
            pending_exists=True,
        )

        with pytest.raises(
            CommandError,
            match="Project health metrics for Test Project changed concurrently",
        ):
            call_command("owasp_update_project_health_scores", stdout=self.stdout)

        self.mock_transaction_atomic.assert_called_once_with()
        assert self.mock_metrics.call_args_list == [
            call(score__isnull=True),
            call(
                id=metric.id,
                score__isnull=True,
                nest_updated_at=metric.nest_updated_at,
            ),
            call(id=metric.id, score__isnull=True),
        ]
        update_qs.update.assert_called_once_with(score=metric.score)
        pending_qs.exists.assert_called_once_with()
        assert "Updated project health scores successfully." not in self.stdout.getvalue()

    def test_handle_succeeds_when_metric_already_scored_concurrently(self):
        """Succeed when a skipped metric was already scored by another worker."""
        project = Project(name="Test Project", level="lab")
        metric = ProjectHealthMetrics(id=42, project=project)
        requirements = ProjectHealthRequirements(level=project.level)
        update_qs, pending_qs = self._setup_concurrent_metrics_mock(
            metric,
            requirements,
            pending_exists=False,
        )

        call_command("owasp_update_project_health_scores", stdout=self.stdout)

        self.mock_transaction_atomic.assert_called_once_with()
        assert self.mock_metrics.call_args_list == [
            call(score__isnull=True),
            call(
                id=metric.id,
                score__isnull=True,
                nest_updated_at=metric.nest_updated_at,
            ),
            call(id=metric.id, score__isnull=True),
        ]
        update_qs.update.assert_called_once_with(score=metric.score)
        pending_qs.exists.assert_called_once_with()
        assert "Updated project health scores successfully." in self.stdout.getvalue()
