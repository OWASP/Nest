"""Search backend interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class SearchBackendError(Exception):
    """Raised when a search backend cannot answer a query."""


class SearchBackend(ABC):
    """Interface every search backend implements."""

    name: str = ""

    @abstractmethod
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
        """Return search results for the given parameters.

        Args:
            index_name (str): The name of the index, possibly with a sort suffix.
            query (str): The search query.
            page (int): The page number, 1-based.
            hits_per_page (int): The number of hits per page.
            facet_filters (list): The list of facet filters.
            ip_address (str, optional): The IP address of the user.

        Returns:
            dict: Search results containing hits and number of pages.

        """

    @abstractmethod
    def get_total_count(self, index_name: str, search_filters: str | None = None) -> int | None:
        """Return the number of records in an index.

        Args:
            index_name (str): The name of the index.
            search_filters (str, optional): Filters to apply.

        Returns:
            int: The total count of records in the index.

        """
