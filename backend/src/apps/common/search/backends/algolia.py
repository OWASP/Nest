"""Algolia search backend."""

from __future__ import annotations

from typing import Any

from apps.common.search.backends.base import SearchBackend


class AlgoliaSearchBackend(SearchBackend):
    """Algolia backend, keeping the behaviour Nest had before the switch."""

    name = "algolia"

    def search(
        self,
        *,
        index_name: str,
        query: str,
        page: int,
        hits_per_page: int,
        facet_filters: list,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Return search results from Algolia."""
        # Imported here to keep the backend package free of a core import cycle.
        from apps.core.api.internal.algolia import _algolia_search_results  # noqa: PLC0415

        return _algolia_search_results(
            index_name,
            query,
            page,
            hits_per_page,
            facet_filters,
            ip_address=ip_address,
        )

    def get_total_count(self, index_name: str, search_filters: str | None = None) -> int | None:
        """Return the number of records in an Algolia index."""
        from apps.common.index import IndexBase  # noqa: PLC0415

        return IndexBase.get_total_count(index_name, search_filters)
