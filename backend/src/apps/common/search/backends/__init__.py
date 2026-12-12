"""Search backends."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.common.search.backends.algolia import AlgoliaSearchBackend
from apps.common.search.backends.base import SearchBackend, SearchBackendError
from apps.common.search.backends.meilisearch import MeilisearchSearchBackend

BACKENDS: dict[str, type[SearchBackend]] = {
    AlgoliaSearchBackend.name: AlgoliaSearchBackend,
    MeilisearchSearchBackend.name: MeilisearchSearchBackend,
}

DEFAULT_BACKEND = AlgoliaSearchBackend.name

__all__ = [
    "AlgoliaSearchBackend",
    "MeilisearchSearchBackend",
    "SearchBackend",
    "SearchBackendError",
    "get_search_backend",
]


def get_search_backend(name: str | None = None) -> SearchBackend:
    """Return the configured search backend.

    Args:
        name (str, optional): Backend name, defaults to settings.SEARCH_BACKEND.

    Returns:
        SearchBackend: The backend instance.

    Raises:
        ImproperlyConfigured: If the configured backend does not exist.

    """
    backend_name = (name or settings.SEARCH_BACKEND or DEFAULT_BACKEND).lower()

    try:
        return BACKENDS[backend_name]()
    except KeyError as error:
        message = (
            f"Unknown SEARCH_BACKEND {backend_name!r}. "
            f"Available backends: {', '.join(sorted(BACKENDS))}."
        )
        raise ImproperlyConfigured(message) from error
