"""Search backend interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class SearchBackendError(Exception):
    """Raised when a search backend cannot answer a query."""


class SearchBackendRequestError(SearchBackendError):
    """Raised when the search engine rejects the request itself.

    A rejected query is the caller's problem, not a backend outage, so the view turns
    it into a 4xx instead of the generic 500.
    """

    def __init__(self, message: str, status_code: int, code: str | None = None) -> None:
        """Initialize the error.

        Args:
            message (str): The error message.
            status_code (int): The status code the engine answered with.
            code (str, optional): The engine's own error code.

        """
        super().__init__(message)
        self.status_code = status_code
        self.code = code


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
