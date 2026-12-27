"""A command to update OWASP project health metrics scores."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.owasp.models.project_health_metrics import ProjectHealthMetrics
from apps.owasp.models.project_health_requirements import ProjectHealthRequirements

ACTIVITY_DATE_FIELDS = {
    "last_commit_days": "last_committed_at",
    "last_pull_request_days": "pull_request_last_created_at",
    "last_release_days": "last_released_at",
    "owasp_page_last_update_days": "owasp_page_last_updated_at",
}


class Command(BaseCommand):
    help = "Update OWASP project health scores."

    @staticmethod
    def is_missing_activity_without_start(metric: ProjectHealthMetrics, field: str) -> bool:
        """Check if a days field has neither its activity date nor the project start date.

        Args:
            metric (ProjectHealthMetrics): The project health metrics to check.
            field (str): The days field name.

        """
        if (date_field := ACTIVITY_DATE_FIELDS.get(field)) is None or metric.created_at:
            return False
        return getattr(metric, date_field) is None

    def handle(self, *args, **options):
        forward_fields = {
            "age_days": 6.0,
            "contributors_count": 6.0,
            "forks_count": 6.0,
            "is_funding_requirements_compliant": 5.0,
            "is_leader_requirements_compliant": 5.0,
            "open_pull_requests_count": 6.0,
            "recent_releases_count": 6.0,
            "stars_count": 6.0,
            "total_pull_requests_count": 6.0,
            "total_releases_count": 6.0,
        }
        backward_fields = {
            "last_commit_days": 6.0,
            "last_pull_request_days": 6.0,
            "last_release_days": 6.0,
            "open_issues_count": 6.0,
            "owasp_page_last_update_days": 6.0,
            "unanswered_issues_count": 6.0,
            "unassigned_issues_count": 6.0,
        }

        project_health_metrics = []
        project_health_requirements = {
            phr.level: phr for phr in ProjectHealthRequirements.objects.all()
        }
        for metric in ProjectHealthMetrics.objects.filter(
            score__isnull=True,
        ).select_related(
            "project",
        ):
            # Calculate the score based on requirements.
            self.stdout.write(
                self.style.NOTICE(f"Updating score for project: {metric.project.name}")
            )

            requirements = project_health_requirements[metric.project.level]

            score = 0.0
            for field, weight in forward_fields.items():
                if int(getattr(metric, field)) >= int(getattr(requirements, field)):
                    score += weight

            for field, weight in backward_fields.items():
                if self.is_missing_activity_without_start(metric, field):
                    continue
                if int(getattr(metric, field)) <= int(getattr(requirements, field)):
                    score += weight

            metric.score = score
            project_health_metrics.append((metric, metric.nest_updated_at))

        with transaction.atomic():
            for metric, expected_updated_at in project_health_metrics:
                updated = ProjectHealthMetrics.objects.filter(
                    id=metric.id,
                    score__isnull=True,
                    nest_updated_at=expected_updated_at,
                ).update(score=metric.score)
                if (
                    not updated
                    and ProjectHealthMetrics.objects.filter(
                        id=metric.id,
                        score__isnull=True,
                    ).exists()
                ):
                    msg = (
                        f"Project health metrics for {metric.project.name} changed concurrently "
                        "before scoring completed."
                    )
                    raise CommandError(msg)
        self.stdout.write(self.style.SUCCESS("Updated project health scores successfully."))
