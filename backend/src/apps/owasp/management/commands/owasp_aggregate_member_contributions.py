"""Management command to aggregate user contribution data."""

from datetime import datetime, timedelta
from itertools import batched
from typing import Any

from django.core.management.base import BaseCommand
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.github.models.commit import Commit
from apps.github.models.issue import Issue
from apps.github.models.pull_request import PullRequest
from apps.github.models.user import User


class Command(BaseCommand):
    """Aggregate contribution data for users."""

    help = "Aggregate contribution data (commits, PRs, issues) for users"

    def add_arguments(self, parser):
        """Add command arguments."""
        parser.add_argument(
            "--user",
            type=str,
            help="Specific user login to process",
        )
        parser.add_argument(
            "--days",
            type=int,
            default=365,
            help="Number of days to look back (default: 365)",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=100,
            help="Batch size for processing users (default: 100)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        """Handle the command execution."""
        user_login = options.get("user")
        days = options.get("days", 365)
        batch_size = options.get("batch_size", 100)

        start_date = timezone.now() - timedelta(days=days)

        self.stdout.write(
            self.style.SUCCESS(
                f"Aggregating contributions since {start_date.date()} ({days} days back)"
            )
        )

        if user_login:
            users = User.objects.filter(login=user_login)
            if not users.exists():
                self.stdout.write(self.style.ERROR(f"Member '{user_login}' not found"))
                return
        else:
            users = User.objects.filter(contributions_count__gt=0)

        total_users = users.count()
        self.stdout.write(f"Processing {total_users} members...")

        empty_heatmap = {
            (start_date.date() + timedelta(days=offset)).isoformat(): 0
            for offset in range(days + 1)
        }
        members = users.only("id").iterator(chunk_size=batch_size)
        for batch in batched(members, batch_size, strict=False):
            heatmaps = {user.pk: empty_heatmap.copy() for user in batch}
            self._aggregate_contributions(heatmaps, start_date)
            for user in batch:
                user.contribution_data = heatmaps[user.pk]
            User.bulk_save(list(batch), fields=["contribution_data"])

        self.stdout.write(
            self.style.SUCCESS(f"Successfully aggregated contributions for {total_users} members")
        )

    def _aggregate_contributions(
        self, heatmaps: dict[int, dict[str, int]], start_date: datetime
    ) -> None:
        """Add daily activity counts to each member's heatmap for one batch."""
        author_ids = list(heatmaps)
        for model in (Commit, PullRequest, Issue):
            counts = (
                model.objects.filter(author_id__in=author_ids, created_at__gte=start_date)
                .values("author_id", date=TruncDate("created_at"))
                .annotate(count=Count("pk"))
                .order_by()
            )
            for row in counts:
                heatmap = heatmaps[row["author_id"]]
                day = row["date"].isoformat()
                heatmap[day] = heatmap.get(day, 0) + row["count"]
