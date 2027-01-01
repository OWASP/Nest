"""A command to update OWASP project health metrics."""

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.owasp.models.project import Project
from apps.owasp.models.project_health_metrics import ProjectHealthMetrics

METRIC_PROJECT_FIELD_MAPPING = {
    "contributors_count": "contributors_count",
    "created_at": "created_at",
    "forks_count": "forks_count",
    "is_funding_requirements_compliant": "is_funding_requirements_compliant",
    "is_leader_requirements_compliant": "is_leader_requirements_compliant",
    "last_committed_at": "pushed_at",
    "last_released_at": "released_at",
    "open_issues_count": "open_issues_count",
    "open_pull_requests_count": "open_pull_requests_count",
    "owasp_page_last_updated_at": "owasp_page_last_updated_at",
    "pull_request_last_created_at": "pull_request_last_created_at",
    "recent_releases_count": "recent_releases_count",
    "stars_count": "stars_count",
    "total_issues_count": "issues_count",
    "total_pull_requests_count": "pull_requests_count",
    "total_releases_count": "releases_count",
    "unanswered_issues_count": "unanswered_issues_count",
    "unassigned_issues_count": "unassigned_issues_count",
}


class Command(BaseCommand):
    help = "Update OWASP project health metrics."

    def handle(self, *args, **options):
        now = timezone.now()
        active_projects = Project.objects.filter(is_active=True).select_related("owasp_repository")
        with transaction.atomic():
            ProjectHealthMetrics.bulk_save(self.build_metrics(active_projects, now))
            call_command(
                "owasp_update_project_health_scores",
                stdout=self.stdout,
                stderr=self.stderr,
            )
        self.stdout.write(self.style.SUCCESS("Evaluated projects health metrics successfully. "))

    def build_metrics(self, active_projects, now) -> list[ProjectHealthMetrics]:
        """Build health metrics instances for active projects."""
        existing_metrics = {
            metric.project_id: metric
            for metric in ProjectHealthMetrics.objects.filter(
                nest_created_at__date=now.date(),
            )
        }
        project_health_metrics = []
        for project in active_projects:
            self.stdout.write(self.style.NOTICE(f"Evaluating metrics for project: {project.name}"))
            metrics = existing_metrics.get(project.id) or ProjectHealthMetrics(project=project)
            metrics.score = None
            metrics.nest_updated_at = now

            # Update metrics based on requirements.
            for metric_field, project_field in METRIC_PROJECT_FIELD_MAPPING.items():
                setattr(metrics, metric_field, getattr(project, project_field))

            project_health_metrics.append(metrics)

        return project_health_metrics
