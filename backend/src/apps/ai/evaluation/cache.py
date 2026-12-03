"""Isolate real semantic-cache rows for sequential evaluation experiments."""

from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field

from django.db import connection, transaction

from apps.ai import semantic_cache
from apps.ai.models.semantic_cache import SemanticCache


@dataclass
class CacheExperiment:
    """Expose only rows stored during this experiment to cache lookups."""

    entry_ids: list[int] = field(default_factory=list)

    def lookup(self, query: str) -> str | None:
        """Use production TTL, embedding and distance checks on owned rows."""
        return semantic_cache.get_cached_response(query, entry_ids=tuple(self.entry_ids))

    def store(
        self, query: str, response: str, intent: str = "", confidence: float = 0.0
    ) -> SemanticCache | None:
        """Track newly created rows without touching existing cache entries."""
        entry = semantic_cache.store_cached_response(query, response, intent, confidence)
        if entry is not None:
            self.entry_ids.append(entry.pk)
        return entry


@contextmanager
def isolated_semantic_cache() -> Generator[CacheExperiment]:
    """Roll back experiment writes on success, error or interruption."""
    if connection.vendor != "postgresql":
        msg = "Cache comparisons require PostgreSQL with pgvector"
        raise ValueError(msg)

    with transaction.atomic():
        try:
            yield CacheExperiment()
        finally:
            transaction.set_rollback(True)
