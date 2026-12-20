"""Base command for badge management."""

import logging
from abc import ABC, abstractmethod

from django.core.management.base import BaseCommand
from django.db.models import QuerySet
from django.template.defaultfilters import pluralize
from django.utils import timezone

from apps.github.models.user import User
from apps.nest.models.badge import Badge
from apps.nest.models.user_badge import UserBadge

logger = logging.getLogger(__name__)


class BaseBadgeCommand(BaseCommand, ABC):
    """Base class for badge sync commands."""

    badge_css_class: str | None = None
    badge_description: str | None = None
    badge_name: str | None = None
    badge_weight: int | None = None

    @abstractmethod
    def get_eligible_users(self) -> QuerySet[User]:
        """Return users who should have this badge."""

    def _log(self, message):
        logger.info(message)
        self.stdout.write(message)

    def handle(self, *args, **options):
        if not self.badge_name:
            msg = "Badge name must be set"
            raise ValueError(msg)

        self.stdout.write(f"Syncing {self.badge_name}...")

        try:
            badge, created = Badge.objects.get_or_create(
                name=self.badge_name,
                defaults={
                    "css_class": self.badge_css_class,
                    "description": self.badge_description,
                    "weight": self.badge_weight,
                },
            )

            if created:
                self._log(f"Created badge: '{badge.name}'")
            else:
                badge.css_class = self.badge_css_class
                badge.description = self.badge_description
                badge.weight = self.badge_weight
                badge.save(update_fields=["css_class", "description", "weight"])

            eligible_users = self.get_eligible_users()

            # A revoked badge keeps its row, so switch it back on instead of inserting another.
            reactivated_count = UserBadge.objects.filter(
                badge=badge,
                is_active=False,
                user__in=eligible_users,
            ).update(is_active=True, nest_updated_at=timezone.now())

            new_badges = [
                UserBadge(user=user, badge=badge, is_active=True)
                for user in eligible_users.exclude(user_badges__badge=badge)
            ]
            # Count before saving: bulk_save() empties the list.
            added_count = reactivated_count + len(new_badges)
            UserBadge.bulk_save(new_badges)
            self._log(
                f"Added '{self.badge_name}' badge to {added_count} user{pluralize(added_count)}"
            )

            users_to_remove = UserBadge.objects.filter(
                badge=badge,
                is_active=True,
            ).exclude(user__in=eligible_users)

            removed_count = users_to_remove.count()
            if removed_count:
                users_to_remove.update(is_active=False)
                self._log(
                    f"Removed '{self.badge_name}' badge from {removed_count} "
                    f"user{pluralize(removed_count)}"
                )

            self.stdout.write(self.style.SUCCESS(f"{self.badge_name} synced successfully"))
        except Exception:
            logger.exception("Failed to sync %s", self.badge_name)
            self.stdout.write(self.style.ERROR(f"{self.badge_name} sync failed"))
            raise
