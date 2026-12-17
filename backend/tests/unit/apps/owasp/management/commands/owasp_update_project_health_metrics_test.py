from datetime import UTC, datetime
from io import StringIO
from unittest.mock import ANY, MagicMock, patch

import pytest
from django.core.management import call_command
from django.db.models.base import ModelState

from apps.owasp.management.commands.owasp_update_project_health_metrics import Command
from apps.owasp.models.project import Project
from apps.owasp.models.project_health_metrics import ProjectHealthMetrics


class TestUpdateProjectHealthMetricsCommand:
    @pytest.fixture(autouse=True)
    def _setup(self):
        """Set up test environment."""
        self.stdout = StringIO()
        self.command = Command()
        with (
            patch("apps.owasp.models.project.Project.objects.filter") as projects_patch,
            patch(
                "apps.owasp.models.project_health_metrics.ProjectHealthMetrics.objects.filter"
            ) as existing_metrics_patch,
            patch(
                "apps.owasp.models.project_health_metrics.ProjectHealthMetrics.bulk_save"
            ) as bulk_save_patch,
            patch(
                "apps.owasp.management.commands.owasp_update_project_health_metrics.call_command"
            ) as call_command_patch,
            patch(
                "apps.owasp.management.commands.owasp_update_project_health_metrics.transaction.atomic"
            ) as transaction_atomic_patch,
        ):
            self.mock_projects = projects_patch
            self.mock_existing_metrics = existing_metrics_patch
            self.mock_bulk_save = bulk_save_patch
            self.mock_call_command = call_command_patch
            self.mock_transaction_atomic = transaction_atomic_patch
            yield

    @pytest.fixture
    def mock_project(self):
        """Return a mock active Project instance."""
        test_data = {
            "name": "Test Project",
            "contributors_count": 10,
            "created_at": "2023-01-01",
            "forks_count": 2,
            "is_funding_requirements_compliant": True,
            "is_leader_requirements_compliant": True,
            "released_at": "2023-02-01",
            "pushed_at": "2023-03-01",
            "open_issues_count": 1,
            "open_pull_requests_count": 1,
            "owasp_page_last_updated_at": "2023-04-01",
            "pull_request_last_created_at": "2023-05-01",
            "recent_releases_count": 1,
            "stars_count": 100,
            "issues_count": 5,
            "pull_requests_count": 3,
            "releases_count": 2,
            "unanswered_issues_count": 0,
            "unassigned_issues_count": 0,
        }

        project = MagicMock(spec=Project)
        project._state = ModelState()
        project.id = 1
        project.pk = 1
        project.leaders_count = 2
        for project_field, value in test_data.items():
            setattr(project, project_field, value)
        return project

    def _track_atomic_calls(self) -> MagicMock:
        """Attach atomic context and command calls to a single manager mock."""
        atomic_cm = self.mock_transaction_atomic.return_value
        manager = MagicMock()
        manager.attach_mock(atomic_cm.__enter__, "enter")
        manager.attach_mock(self.mock_bulk_save, "bulk_save")
        manager.attach_mock(self.mock_call_command, "call_command")
        manager.attach_mock(atomic_cm.__exit__, "exit")
        return manager

    def test_handle_successful_update(self, mock_project):
        """Test successful metrics update."""
        self.mock_projects.return_value.select_related.return_value = [mock_project]
        self.mock_existing_metrics.return_value = []
        manager = self._track_atomic_calls()

        with patch("sys.stdout", new=self.stdout):
            call_command("owasp_update_project_health_metrics")

        self.mock_projects.return_value.select_related.assert_called_once_with("owasp_repository")
        self.mock_transaction_atomic.assert_called_once_with()
        assert [c[0] for c in manager.mock_calls] == [
            "enter",
            "bulk_save",
            "call_command",
            "exit",
        ]
        self.mock_transaction_atomic.return_value.__exit__.assert_called_once_with(
            None, None, None
        )
        self.mock_bulk_save.assert_called_once()
        saved_metrics = self.mock_bulk_save.call_args[0][0]
        assert len(saved_metrics) == 1
        metrics = saved_metrics[0]
        assert isinstance(metrics, ProjectHealthMetrics)
        assert metrics.project == mock_project
        self.mock_call_command.assert_called_once_with(
            "owasp_update_project_health_scores",
            stdout=ANY,
            stderr=ANY,
        )

        assert "Evaluating metrics for project: Test Project" in self.stdout.getvalue()

    def test_handle_reuses_existing_metrics_same_day(self, mock_project):
        """Reuse existing metrics on same-day re-run instead of creating duplicates."""
        fixed_now = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
        existing_metric = ProjectHealthMetrics(
            id=42,
            project=mock_project,
            stars_count=50,
            score=75.0,
            nest_created_at=fixed_now,
        )
        self.mock_projects.return_value.select_related.return_value = [mock_project]
        self.mock_existing_metrics.return_value = [existing_metric]

        with (
            patch(
                "apps.owasp.management.commands.owasp_update_project_health_metrics.timezone.now",
                return_value=fixed_now,
            ),
            patch("sys.stdout", new=self.stdout),
        ):
            call_command("owasp_update_project_health_metrics")

        self.mock_existing_metrics.assert_called_once_with(nest_created_at__date=fixed_now.date())
        self.mock_transaction_atomic.assert_called_once_with()
        self.mock_bulk_save.assert_called_once()
        saved_metrics = self.mock_bulk_save.call_args[0][0]
        assert saved_metrics == [existing_metric]
        assert saved_metrics[0].id == 42
        assert saved_metrics[0].stars_count == 100
        assert saved_metrics[0].score is None
        assert saved_metrics[0].nest_updated_at == fixed_now
        self.mock_call_command.assert_called_once_with(
            "owasp_update_project_health_scores",
            stdout=ANY,
            stderr=ANY,
        )

    def test_handle_does_not_report_success_when_scoring_fails(self, mock_project):
        """Propagate scoring errors inside the atomic block without reporting success."""
        self.mock_projects.return_value.select_related.return_value = [mock_project]
        self.mock_existing_metrics.return_value = []
        self.mock_call_command.side_effect = RuntimeError("scoring interrupted")
        manager = self._track_atomic_calls()

        with (
            patch("sys.stdout", new=self.stdout),
            pytest.raises(RuntimeError, match="scoring interrupted"),
        ):
            call_command("owasp_update_project_health_metrics")

        self.mock_transaction_atomic.assert_called_once_with()
        assert [c[0] for c in manager.mock_calls] == [
            "enter",
            "bulk_save",
            "call_command",
            "exit",
        ]
        self.mock_transaction_atomic.return_value.__exit__.assert_called_once_with(
            RuntimeError, ANY, ANY
        )
        self.mock_bulk_save.assert_called_once()
        assert "Evaluated projects health metrics successfully." not in self.stdout.getvalue()
