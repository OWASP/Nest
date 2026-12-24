"""Meilisearch search backend."""

from __future__ import annotations

import logging
from functools import partial
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

import meilisearch
import requests
from django.conf import settings
from meilisearch.errors import (
    MeilisearchApiError,
    MeilisearchCommunicationError,
    MeilisearchError,
    MeilisearchTimeoutError,
)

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

if TYPE_CHECKING:
    from collections.abc import Callable

    from meilisearch.index import Index
    from meilisearch.models.task import Task, TaskInfo

DEFAULT_TIMEOUT_IN_SECONDS = 10
DEFAULT_TASK_TIMEOUT_IN_SECONDS = 60
TASK_POLL_INTERVAL_IN_SECONDS = 0.5
INDEX_NOT_FOUND = "index_not_found"
# Matches apps.owasp.index.meilisearch.PRIMARY_KEY. Algolia exposes it as objectID.
PRIMARY_KEY = "id"

logger = logging.getLogger(__name__)


class MeilisearchSearchBackend(SearchBackend):
    """Meilisearch backend, talking to Meilisearch through its official client."""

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
        self.client = meilisearch.Client(self.url, self.api_key or None, timeout=timeout)

    def index(self, index_uid: str) -> Index:
        """Return the client handle for an index.

        Args:
            index_uid (str): The Meilisearch index name.

        Returns:
            Index: The client handle for that index.

        """
        return self.client.index(index_uid)

    def call(self, operation: str, request: Callable[[], Any]) -> Any:
        """Run a client call, translating its errors into backend errors.

        Args:
            operation (str): What the call does, for the error messages.
            request (Callable): The client call to run.

        Returns:
            Any: Whatever the client call returned.

        Raises:
            SearchBackendError: If the backend is not configured or the call fails.
            SearchBackendRequestError: If Meilisearch rejects the request itself.

        """
        if not self.url:
            message = "MEILISEARCH_URL is not set."
            raise SearchBackendError(message)

        try:
            result = request()
        except MeilisearchApiError as error:
            message = f"Meilisearch returned {error.status_code} for {operation}."

            if error.status_code < HTTPStatus.INTERNAL_SERVER_ERROR:
                # A rejected request, such as a filter on a field that is not filterable
                # or an index that does not exist yet, is the caller's problem. It keeps
                # the engine's status code so the view can answer 4xx instead of 500.
                raise SearchBackendRequestError(
                    message,
                    status_code=error.status_code,
                    code=error.code,
                ) from error

            raise SearchBackendError(message) from error
        except MeilisearchTimeoutError as error:
            message = f"Meilisearch request timed out for {operation}: {error.message}"
            raise SearchBackendError(message) from error
        except (MeilisearchCommunicationError, MeilisearchError) as error:
            message = f"Meilisearch request failed: {error.message}"
            raise SearchBackendError(message) from error
        except ValueError as error:
            # A 2xx answer that is not JSON cannot be decoded by the client.
            message = f"Meilisearch returned a non-JSON body for {operation}."
            raise SearchBackendError(message) from error

        if isinstance(result, requests.Response):
            # The client hands back the response itself when the body is empty, so an
            # empty 2xx would otherwise reach the callers as a Response and fail there
            # with an AttributeError instead of a backend error.
            message = f"Meilisearch returned an empty body for {operation}."
            raise SearchBackendError(message)

        return result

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

    def update_settings(self, index_uid: str, settings_body: dict[str, Any]) -> TaskInfo:
        """Apply index settings.

        Args:
            index_uid (str): The Meilisearch index name.
            settings_body (dict): The settings to apply.

        Returns:
            TaskInfo: The task Meilisearch enqueued for the settings update.

        """
        return self.call(
            f"PATCH /indexes/{index_uid}/settings",
            lambda: self.index(index_uid).update_settings(settings_body),
        )

    def update_synonyms(self, index_uid: str, synonyms: dict[str, list[str]]) -> TaskInfo:
        """Replace the synonyms of an index.

        Args:
            index_uid (str): The Meilisearch index name.
            synonyms (dict): The synonyms to send, empty to clear them.

        Returns:
            TaskInfo: The task Meilisearch enqueued for the synonyms update.

        """
        return self.call(
            f"PUT /indexes/{index_uid}/settings/synonyms",
            lambda: self.index(index_uid).update_synonyms(synonyms),
        )

    def get_document_keys(self, index_uid: str, batch_size: int) -> set[str]:
        """Return the primary keys of the documents already in an index.

        Args:
            index_uid (str): The Meilisearch index name.
            batch_size (int): How many documents to read per request.

        Returns:
            set: The document keys currently in the index.

        """
        keys: set[str] = set()
        offset = 0

        while True:
            page = self.call(
                f"POST /indexes/{index_uid}/documents/fetch",
                partial(
                    self.index(index_uid).get_documents,
                    {"fields": [PRIMARY_KEY], "limit": batch_size, "offset": offset},
                ),
            )
            documents = [dict(document) for document in page.results]
            keys.update(
                str(document[PRIMARY_KEY]) for document in documents if PRIMARY_KEY in document
            )

            if len(documents) < batch_size:
                return keys

            offset += batch_size

    def add_documents(self, index_uid: str, documents: list[dict]) -> TaskInfo:
        """Send a batch of documents to an index.

        Args:
            index_uid (str): The Meilisearch index name.
            documents (list): The documents to index.

        Returns:
            TaskInfo: The task Meilisearch enqueued for the upload.

        """
        return self.call(
            f"POST /indexes/{index_uid}/documents",
            lambda: self.index(index_uid).add_documents(documents, primary_key=PRIMARY_KEY),
        )

    def delete_documents(self, index_uid: str, keys: list[str]) -> TaskInfo:
        """Delete documents from an index by their primary keys.

        Args:
            index_uid (str): The Meilisearch index name.
            keys (list): The primary keys to delete.

        Returns:
            TaskInfo: The task Meilisearch enqueued for the deletion.

        """
        return self.call(
            f"POST /indexes/{index_uid}/documents/delete-batch",
            lambda: self.index(index_uid).delete_documents(keys),
        )

    def wait_for_task(
        self,
        task_uid: int,
        timeout: int = DEFAULT_TASK_TIMEOUT_IN_SECONDS,
    ) -> Task:
        """Wait until an asynchronous Meilisearch task finishes.

        Settings and document updates are tasks, so without this a reindex reports
        success before anything is searchable. The waiting is the client's own.

        Args:
            task_uid (int): The task uid returned by the write request.
            timeout (int, optional): Seconds to wait before giving up. Defaults to 60
                seconds.

        Returns:
            Task: The finished task.

        Raises:
            SearchBackendError: If the task fails, is canceled, or times out.

        """
        if not self.url:
            message = "MEILISEARCH_URL is not set."
            raise SearchBackendError(message)

        try:
            task = self.client.wait_for_task(
                task_uid,
                timeout_in_ms=timeout * 1000,
                interval_in_ms=int(TASK_POLL_INTERVAL_IN_SECONDS * 1000),
            )
        except MeilisearchTimeoutError as error:
            message = f"Meilisearch task {task_uid} did not finish within {timeout}s."
            raise SearchBackendError(message) from error
        except MeilisearchApiError as error:
            message = f"Meilisearch returned {error.status_code} for GET /tasks/{task_uid}."
            raise SearchBackendError(message) from error
        except MeilisearchError as error:
            message = f"Meilisearch request failed: {error.message}"
            raise SearchBackendError(message) from error
        except ValueError as error:
            # A 2xx answer that is not JSON cannot be decoded by the client.
            message = f"Meilisearch returned a non-JSON body for GET /tasks/{task_uid}."
            raise SearchBackendError(message) from error

        if task.status in {"failed", "canceled"}:
            message = f"Meilisearch task {task_uid} ended {task.status}: {task.error}"
            raise SearchBackendError(message)

        return task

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
            return self.call(
                f"POST /indexes/{index_uid}/search",
                lambda: self.index(index_uid).search(
                    body.get("q") or "",
                    {key: value for key, value in body.items() if key != "q"},
                ),
            )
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
            result = self.call(
                f"POST /indexes/{self.index_uid(index_name)}/search",
                lambda: self.index(self.index_uid(index_name)).search(
                    "",
                    {key: value for key, value in body.items() if key != "q"},
                ),
            )
        except SearchBackendRequestError as error:
            if error.code != INDEX_NOT_FOUND:
                raise

            # Nothing has been indexed yet, so the index holds no documents.
            return 0

        return result.get("totalHits") or 0
