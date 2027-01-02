"""OWASP app chapter managers."""

from django.db import models
from django.db.models import Q


class ActiveChapterManager(models.Manager):
    """Active chapters."""

    def get_queryset(self) -> models.QuerySet:
        """Get queryset."""
        return super().get_queryset().filter(is_active=True)

    @property
    def needing_enrichment(self) -> models.QuerySet:
        """Return active chapters missing a summary or coordinates."""
        return self.get_queryset().filter(
            Q(summary="") | Q(latitude__isnull=True) | Q(longitude__isnull=True),
        )
