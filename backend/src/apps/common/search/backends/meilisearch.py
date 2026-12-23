"""Meilisearch search backend."""

from __future__ import annotations

import logging
import time
from http import HTTPStatus
from typing import Any

import requests
from django.conf import settings

from apps.common.search.backends.base import (
    SearchBackend,
    SearchBackendError,
    SearchBackendRequestError,
)
from apps.common.search.geo import resolve_coordinates
from apps.common.search.translation import (
    facet_filters_to_filter,
    split_index_name,
    to_document_field,
)
from apps.core.utils.index import deep_camelize, get_params_for_index

DEFAULT_TIMEOUT_IN_SECONDS = 10
DEFAULT_TASK_TIMEOUT_IN_SECONDS = 60
TASK_POLL_INTERVAL_IN_SECONDS = 0.5
INDEX_NOT_FOUND = "index_not_found"
# Matches apps.owasp.index.meilisearch.PRIMARY_KEY. Algolia exposes it as objectID.
PRIMARY_KEY = "id"

logger = logging.getLogger(__name__)


class MeilisearchSearchBackend(SearchBackend):
    """Meilisearch backend, talking to the HTTP API directly."""

    name = "meilisearch"

    def __init__(
        self,
        url: str | None = None,
        api_key: str | None = None,
        timeout: int = DEFAULT_TIMEOUT_IN_SECONDS,
    ) -> None:
        """Initialize the backend.

        Args:
            url (str, optional): The Meilisearch base URL, defaults to settings.
            api_key (str, optional): The API key, defaults to settings.
            timeout (int, optional): Request timeout in seconds.

        """
        configured_url = settings.MEILISEARCH_URL or "" if url is None else url
        configured_key = settings.MEILISEARCH_API_KEY or "" if api_key is None else api_key

        self.url = configured_url.rstrip("/")
        self.api_key = str(configured_key)
        self.timeout = timeout

    @property
    def headers(self) -> dict[str, str]:
        """Return the request headers."""
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def index_uid(self, index_name: str) -> str:
        """Return the Meilisearch index name for a request.

        Mirrors the ``{environment}_{index}`` naming Algolia uses, so both engines can
        hold the same indexes side by side. The name passed in is the one the frontend
        asked for, which is the base index or a sorted one such as
        ``chapters_created_at_desc``; the sorted names are indexes of their own, the way
        Algolia keeps them as replicas, so this is the only place that decides which
        index a request reads.

        Args:
            index_name (str): The requested index name, base or sorted.

        Returns:
            str: The prefixed index name.

        """
        return f"{settings.ENVIRONMENT.lower()}_{index_name}"

    def request(self, method: str, path: str, payload: dict | list | None = None) -> Any:
        """Send a request to Meilisearch.

        Args:
            method (str): The HTTP method.
            path (str): The path, starting with a slash.
            payload (dict, optional): The JSON body.

        Returns:
            Any: The decoded JSON response.

        Raises:
            SearchBackendError: If the backend is not configured or the call fails.
            SearchBackendRequestError: If Meilisearch rejects the request itself.

        """
        if not self.url:
            message = "MEILISEARCH_URL is not set."
            raise SearchBackendError(message)

        try:
            response = requests.request(
                method,
                f"{self.url}{path}",
                json=payload,
                headers=self.headers,
                timeout=self.timeout,
            )
        except requests.RequestException as error:
            message = f"Meilisearch request failed: {error}"
            raise SearchBackendError(message) from error

        if response.status_code >= HTTPStatus.BAD_REQUEST:
            message = f"Meilisearch returned {response.status_code} for {method} {path}."

            if response.status_code < HTTPStatus.INTERNAL_SERVER_ERROR:
                # A rejected request, such as a filter on a field that is not filterable
                # or an index that does not exist yet, is the caller's problem. It keeps
                # the engine's status code so the view can answer 4xx instead of 500.
                try:
                    body = response.json()
                except ValueError:
                    body = {}

                raise SearchBackendRequestError(
                    message,
                    status_code=response.status_code,
                    code=body.get("code") if isinstance(body, dict) else None,
                )

            raise SearchBackendError(message)

        try:
            return response.json()
        except ValueError as error:
            message = f"Meilisearch returned a non-JSON body for {method} {path}."
            raise SearchBackendError(message) from error

    def wait_for_task(
        self,
        task_uid: int,
        timeout: int = DEFAULT_TASK_TIMEOUT_IN_SECONDS,
    ) -> dict[str, Any]:
        """Wait until an asynchronous Meilisearch task finishes.

        Settings and document updates are tasks, so without this a reindex reports
        success before anything is searchable.

        Args:
            task_uid (int): The task uid returned by the write request.
            timeout (int, optional): Seconds to wait before giving up. Defaults to 60
                seconds.

        Returns:
            dict: The finished task.

        Raises:
            SearchBackendError: If the task fails, is canceled, or times out.

        """
        deadline = time.monotonic() + timeout

        while True:
            # Checked before every poll so the wait cannot run past the deadline.
            if time.monotonic() >= deadline:
                message = f"Meilisearch task {task_uid} did not finish within {timeout}s."
                raise SearchBackendError(message)

            task = self.request("GET", f"/tasks/{task_uid}")
            status = task.get("status")

            if status == "succeeded":
                return task
            if status in {"failed", "canceled"}:
                message = f"Meilisearch task {task_uid} ended {status}: {task.get('error')}"
                raise SearchBackendError(message)

            time.sleep(TASK_POLL_INTERVAL_IN_SECONDS)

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
        """Return search results from Meilisearch."""
        base_index, sort_field, sort_order = split_index_name(index_name)
        params = get_params_for_index(base_index)

        body: dict[str, Any] = {
            "q": query,
            "page": page,
            "hitsPerPage": hits_per_page,
            # Algolia only drops query words when nothing matches (allOptional). The
            # Meilisearch default, "last", drops them as soon as there are fewer results
            # than the page holds, which lets a partial match outrank an exact one once
            # the sort rule comes first. Ask for every word and relax only when that
            # returns nothing.
            "matchingStrategy": "all",
        }

        if attributes := [
            attribute
            for attribute in params.get("attributesToRetrieve") or []
            if attribute != "_geo"
        ]:
            # The frontend reads objectID on every hit, which Algolia adds to each record
            # by itself. Meilisearch only returns what is asked for, so the primary key
            # has to be requested and renamed below.
            body["attributesToRetrieve"] = [*attributes, PRIMARY_KEY]

        if filter_expression := facet_filters_to_filter(facet_filters):
            body["filter"] = filter_expression

        if sort := self.get_sort(sort_field, sort_order, params, ip_address):
            body["sort"] = sort

        # The requested name is passed through rather than the base one: a sorted
        # request reads its own index, where sort is the only ranking rule.
        index_uid = self.index_uid(index_name)
        result = self.search_index(index_uid, body)

        if result is None:
            # The index has not been created yet, so there is nothing to relax.
            return {"hits": [], "nbPages": 0}

        if query and not result.get("totalPages"):
            # Only relax when the strict search found nothing at all. An empty page past the
            # end of a query that did match must stay empty, or the relaxed results would
            # contradict the pages before it.
            #
            # "last" drops query words from the end, so a query whose last word is the one
            # that would have matched still comes back empty. "frequency" drops the most
            # frequent words first, keeping the rarer ones, which is the closest Meilisearch
            # gets to Algolia's allOptional, so it is the second fallback.
            for strategy in ("last", "frequency"):
                body["matchingStrategy"] = strategy
                result = self.search_index(index_uid, body)
                if result and result.get("totalPages"):
                    break

            result = result or {"hits": [], "totalPages": 0}

        hits = deep_camelize(result.get("hits") or [])
        if not isinstance(hits, list):
            hits = []

        for hit in hits:
            if isinstance(hit, dict) and PRIMARY_KEY in hit:
                # Removed rather than copied: Algolia answers with objectID in place of
                # the record's own key, and the /idx/ response shape is meant to stay
                # the one the frontend already reads.
                hit["objectID"] = hit.pop(PRIMARY_KEY)

        return {
            "hits": hits,
            "nbPages": result.get("totalPages") or 0,
        }

    def search_index(self, index_uid: str, body: dict[str, Any]) -> dict[str, Any] | None:
        """Run one search request, treating a missing index as an empty result.

        Args:
            index_uid (str): The Meilisearch index name.
            body (dict): The search request body.

        Returns:
            dict: The Meilisearch response, or None when the index does not exist.

        """
        try:
            return self.request("POST", f"/indexes/{index_uid}/search", body)
        except SearchBackendRequestError as error:
            if error.code != INDEX_NOT_FOUND:
                raise

            # SEARCH_BACKEND can be switched on before the reindex runs, and the index
            # does not exist until it does. Empty results keep /idx/ answering instead
            # of failing every chapters and projects request, so the missing index is
            # logged here to stay visible.
            logger.warning("Search index %s does not exist yet.", index_uid)
            return None

    def get_sort(
        self,
        sort_field: str | None,
        sort_order: str | None,
        params: dict,
        ip_address: str | None,
    ) -> list[str]:
        """Return the Meilisearch sort rules for a request.

        Args:
            sort_field (str, optional): The field the frontend asked to sort on.
            sort_order (str, optional): The sort direction.
            params (dict): The index search params.
            ip_address (str, optional): The visitor IP address.

        Returns:
            list: The sort rules, empty when the request is unsorted.

        """
        if sort_field and sort_order:
            return [f"{to_document_field(sort_field)}:{sort_order}"]

        if params.get("aroundLatLngViaIP") and (coordinates := resolve_coordinates(ip_address)):
            latitude, longitude = coordinates
            return [f"_geoPoint({latitude},{longitude}):asc"]

        return []

    def get_total_count(self, index_name: str, search_filters: str | None = None) -> int | None:
        """Return the number of records in a Meilisearch index.

        ``hitsPerPage`` 0 with a page asks Meilisearch for the exhaustive ``totalHits``.
        The ``limit``/``offset`` form only returns ``estimatedTotalHits``, which stops at
        the index ``maxTotalHits`` setting.

        Args:
            index_name (str): The name of the index.
            search_filters (str, optional): A single Algolia ``field:value`` filter.
                Compound Algolia expressions are not translated, so pass one facet.

        Returns:
            int: The total count of records in the index.

        """
        body: dict[str, Any] = {"q": "", "page": 1, "hitsPerPage": 0}
        if search_filters and (filter_expression := facet_filters_to_filter([search_filters])):
            body["filter"] = filter_expression

        try:
            result = self.request("POST", f"/indexes/{self.index_uid(index_name)}/search", body)
        except SearchBackendRequestError as error:
            if error.code != INDEX_NOT_FOUND:
                raise

            # Nothing has been indexed yet, so the index holds no documents.
            return 0

        return result.get("totalHits") or 0
