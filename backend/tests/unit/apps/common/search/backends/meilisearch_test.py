import json
from unittest.mock import patch

import pytest
import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings
from meilisearch.errors import (
    MeilisearchApiError,
    MeilisearchCommunicationError,
    MeilisearchTimeoutError,
)
from meilisearch.models.document import DocumentsResults
from meilisearch.models.task import Task, TaskInfo

from apps.common.search.backends import get_search_backend
from apps.common.search.backends.algolia import AlgoliaSearchBackend
from apps.common.search.backends.base import SearchBackendError, SearchBackendRequestError
from apps.common.search.backends.meilisearch import MeilisearchSearchBackend

MEILISEARCH_URL = "http://meilisearch:7700"
INDEX_PREFIX = settings.ENVIRONMENT.lower()


def api_error(status_code, code=None, message="boom"):
    """Build the error the client raises for an answer it did not accept."""
    response = requests.Response()
    response.status_code = status_code
    response._content = json.dumps({"message": message, "code": code}).encode()
    return MeilisearchApiError(message, response)


def build_task(uid=1, status="succeeded", error=None):
    """Build the task the client returns once a write finishes."""
    return Task(
        uid=uid,
        status=status,
        type="settingsUpdate",
        enqueued_at="2026-01-01T00:00:00Z",
        error=error,
    )


def build_task_info(uid=1):
    """Build the task info a write request answers with."""
    return TaskInfo(
        taskUid=uid,
        indexUid="test_chapters",
        status="enqueued",
        type="settingsUpdate",
        enqueuedAt="2026-01-01T00:00:00Z",
    )


@pytest.fixture
def client_class():
    with patch("apps.common.search.backends.meilisearch.meilisearch.Client") as patched:
        yield patched


@pytest.fixture
def client(client_class):
    return client_class.return_value


@pytest.fixture
def index(client):
    return client.index.return_value


@pytest.fixture
def backend(client):
    backend = MeilisearchSearchBackend(url=MEILISEARCH_URL, api_key="key")
    backend.client = client
    return backend


def search_args(index):
    """Return the query and the parameters the backend sent to the index."""
    query, params = index.search.call_args.args
    return query, params


class TestGetSearchBackend:
    @override_settings(SEARCH_BACKEND=None)
    def test_returns_algolia_backend_by_default(self):
        assert isinstance(get_search_backend(), AlgoliaSearchBackend)

    @override_settings(SEARCH_BACKEND="meilisearch")
    def test_returns_meilisearch_backend_when_configured(self):
        assert isinstance(get_search_backend(), MeilisearchSearchBackend)

    @override_settings(SEARCH_BACKEND="nope")
    def test_rejects_unknown_backend(self):
        with pytest.raises(ImproperlyConfigured):
            get_search_backend()


class TestMeilisearchSearchBackend:
    def test_index_uid_uses_the_environment_prefix(self, backend):
        assert backend.index_uid("chapters") == f"{INDEX_PREFIX}_chapters"

    def test_builds_the_client_with_the_url_key_and_timeout(self, client_class):
        MeilisearchSearchBackend(url=MEILISEARCH_URL, api_key="key", timeout=5)

        client_class.assert_called_once_with(MEILISEARCH_URL, "key", timeout=5)

    def test_builds_the_client_without_a_key(self, client_class):
        MeilisearchSearchBackend(url=MEILISEARCH_URL, api_key="")

        client_class.assert_called_once_with(MEILISEARCH_URL, None, timeout=10)

    @override_settings(MEILISEARCH_URL="", MEILISEARCH_API_KEY="")
    def test_requires_a_url(self):
        backend = MeilisearchSearchBackend()

        with pytest.raises(SearchBackendError, match="MEILISEARCH_URL is not set"):
            backend.update_settings("local_chapters", {})

    def test_requires_a_url_when_waiting_for_a_task(self):
        backend = MeilisearchSearchBackend(url="")

        with pytest.raises(SearchBackendError, match="MEILISEARCH_URL is not set"):
            backend.wait_for_task(7)

    def test_search_maps_pagination_and_response(self, backend, index):
        index.search.return_value = {
            "hits": [{"idx_name": "OWASP London", "idx_is_active": True}],
            "totalHits": 12,
            "totalPages": 3,
        }

        result = backend.search(
            index_name="chapters",
            query="london",
            page=2,
            hits_per_page=10,
            facet_filters=["idx_is_active:true"],
        )

        assert index.search.call_args.args[0] == "london"
        body = index.search.call_args.args[1]
        assert body["page"] == 2
        assert body["hitsPerPage"] == 10
        assert body["filter"] == "idx_is_active = true"
        assert "sort" not in body
        assert result == {
            "hits": [{"name": "OWASP London", "isActive": True}],
            "nbPages": 3,
        }

    def test_search_reads_the_index_of_the_requested_name(self, backend, client, index):
        index.search.return_value = {"hits": [], "totalPages": 0}

        backend.search(
            index_name="chapters_created_at_desc",
            query="",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        client.index.assert_called_with(f"{INDEX_PREFIX}_chapters_created_at_desc")

    def test_search_translates_a_sort_replica_name(self, backend, index):
        index.search.return_value = {"hits": [], "totalPages": 0}

        backend.search(
            index_name="chapters_created_at_desc",
            query="",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        _, body = search_args(index)

        assert body["sort"] == ["idx_created_at:desc"]

    def test_search_drops_the_algolia_geo_attribute(self, backend, index):
        params = {
            "attributesToRetrieve": ["_geoloc", "_geo", "idx_name"],
            "aroundLatLngViaIP": True,
        }
        index.search.return_value = {"hits": [], "totalPages": 0}

        with (
            patch(
                "apps.common.search.backends.meilisearch.get_params_for_index",
                return_value=params,
            ),
            patch(
                "apps.common.search.backends.meilisearch.resolve_coordinates",
                return_value=None,
            ),
        ):
            backend.search(
                index_name="chapters",
                query="",
                page=1,
                hits_per_page=25,
                facet_filters=[],
            )

        _, body = search_args(index)

        assert body["attributesToRetrieve"] == ["_geoloc", "idx_name", "id"]

    def test_search_sorts_by_distance_when_the_location_is_known(
        self, backend, index, settings, tmp_path
    ):
        settings.SEARCH_GEOIP_ENABLED = True
        settings.SEARCH_GEOIP_DB_PATH = str(tmp_path / "GeoLite2.mmdb")
        index.search.return_value = {"hits": [], "totalPages": 0}

        with patch(
            "apps.common.search.backends.meilisearch.resolve_coordinates",
            return_value=(51.5074, -0.1278),
        ):
            backend.search(
                index_name="chapters",
                query="",
                page=1,
                hits_per_page=25,
                facet_filters=[],
                ip_address="203.0.113.10",
            )

        _, body = search_args(index)

        assert body["sort"] == ["_geoPoint(51.5074,-0.1278):asc"]

    def test_search_skips_distance_sort_without_a_location(self, backend, index, settings):
        settings.SEARCH_GEOIP_ENABLED = False
        index.search.return_value = {"hits": [], "totalPages": 0}

        backend.search(
            index_name="chapters",
            query="",
            page=1,
            hits_per_page=25,
            facet_filters=[],
            ip_address="203.0.113.10",
        )

        _, body = search_args(index)

        assert "sort" not in body

    def test_search_raises_on_an_error_response(self, backend, index):
        index.search.side_effect = api_error(500)

        with pytest.raises(SearchBackendError):
            backend.search(
                index_name="chapters",
                query="",
                page=1,
                hits_per_page=25,
                facet_filters=[],
            )

    def test_get_total_count_asks_for_the_exhaustive_count(self, backend, index):
        index.search.return_value = {"totalHits": 42}

        assert backend.get_total_count("chapters") == 42

        _, body = search_args(index)

        assert body["page"] == 1
        assert body["hitsPerPage"] == 0
        assert "limit" not in body
        assert "filter" not in body

    def test_get_total_count_translates_the_filters(self, backend, index):
        index.search.return_value = {"totalHits": 3}

        assert backend.get_total_count("chapters", "idx_is_active:true") == 3

        _, body = search_args(index)

        assert body["filter"] == "idx_is_active = true"

    def test_asks_for_every_word_by_default(self, backend, index):
        index.search.return_value = {
            "hits": [{"idx_name": "OWASP London"}],
            "totalPages": 1,
        }

        backend.search(
            index_name="chapters",
            query="san francisco",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        _, body = search_args(index)

        assert body["matchingStrategy"] == "all"
        assert index.search.call_count == 1

    def test_relaxes_the_matching_strategy_when_nothing_matches(self, backend, index):
        index.search.side_effect = [
            {"hits": [], "totalPages": 0},
            {"hits": [{"idx_name": "OWASP San Diego"}], "totalPages": 1},
        ]

        result = backend.search(
            index_name="chapters",
            query="san francisco",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert result["hits"] == [{"name": "OWASP San Diego"}]
        assert result["nbPages"] == 1

    def test_falls_back_to_frequency_when_last_finds_nothing(self, backend, index):
        index.search.side_effect = [
            {"hits": [], "totalPages": 0},
            {"hits": [], "totalPages": 0},
            {"hits": [{"idx_name": "OWASP Timisoara"}], "totalPages": 1},
        ]

        result = backend.search(
            index_name="chapters",
            query="security in timisoara",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert result["hits"] == [{"name": "OWASP Timisoara"}]
        assert index.search.call_count == 3
        assert index.search.call_args.args[1]["matchingStrategy"] == "frequency"

    def test_does_not_relax_a_query_that_matches(self, backend, index):
        index.search.return_value = {
            "hits": [{"idx_name": "OWASP London"}],
            "totalPages": 1,
        }

        backend.search(
            index_name="chapters",
            query="london",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert index.search.call_count == 1

    def test_returns_empty_results_when_the_index_does_not_exist(self, backend, index):
        index.search.side_effect = api_error(404, "index_not_found", "Index not found.")

        result = backend.search(
            index_name="chapters",
            query="london",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert result == {"hits": [], "nbPages": 0}

    def test_raises_a_request_error_on_a_rejected_query(self, backend, index):
        index.search.side_effect = api_error(400, "invalid_search_filter")

        with pytest.raises(SearchBackendRequestError) as error:
            backend.search(
                index_name="chapters",
                query="london",
                page=1,
                hits_per_page=25,
                facet_filters=["idx_region:Asia"],
            )

        assert error.value.status_code == 400
        assert error.value.code == "invalid_search_filter"

    def test_keeps_a_server_error_as_a_backend_error(self, backend, index):
        index.search.side_effect = api_error(503)

        with pytest.raises(SearchBackendError) as error:
            backend.search(
                index_name="chapters",
                query="london",
                page=1,
                hits_per_page=25,
                facet_filters=[],
            )

        assert not isinstance(error.value, SearchBackendRequestError)

    def test_keeps_a_connection_failure_as_a_backend_error(self, backend, index):
        index.search.side_effect = MeilisearchCommunicationError("Connection refused")

        with pytest.raises(SearchBackendError, match="Connection refused"):
            backend.search(
                index_name="chapters",
                query="london",
                page=1,
                hits_per_page=25,
                facet_filters=[],
            )

    def test_raises_a_backend_error_on_an_empty_body(self, backend, index):
        # The client hands back the response itself when the body is empty.
        index.search.return_value = requests.Response()

        with pytest.raises(SearchBackendError, match="empty body"):
            backend.search(
                index_name="chapters",
                query="",
                page=1,
                hits_per_page=25,
                facet_filters=[],
            )

    def test_keeps_a_non_json_answer_as_a_backend_error(self, backend, index):
        index.search.side_effect = ValueError("Expecting value")

        with pytest.raises(SearchBackendError, match="non-JSON body"):
            backend.search(
                index_name="chapters",
                query="london",
                page=1,
                hits_per_page=25,
                facet_filters=[],
            )

    def test_does_not_relax_a_page_past_the_end(self, backend, index):
        index.search.return_value = {"hits": [], "totalPages": 2}

        result = backend.search(
            index_name="chapters",
            query="san francisco",
            page=3,
            hits_per_page=25,
            facet_filters=[],
        )

        _, body = search_args(index)

        assert body["matchingStrategy"] == "all"
        assert index.search.call_count == 1
        assert result == {"hits": [], "nbPages": 2}

    def test_get_total_count_returns_zero_when_the_index_does_not_exist(self, backend, index):
        index.search.side_effect = api_error(404, "index_not_found", "Index not found.")

        assert backend.get_total_count("chapters") == 0

    def test_hits_carry_object_id_from_the_primary_key(self, backend, index):
        index.search.return_value = {
            "hits": [{"id": "7", "idx_name": "OWASP London"}],
            "totalPages": 1,
        }

        result = backend.search(
            index_name="chapters",
            query="london",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        _, body = search_args(index)

        assert "id" in body["attributesToRetrieve"]
        assert result["hits"] == [{"name": "OWASP London", "objectID": "7"}]

    def test_a_missing_index_is_not_retried(self, backend, index, caplog):
        index.search.side_effect = api_error(404, "index_not_found", "Index not found.")

        result = backend.search(
            index_name="chapters",
            query="london",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert result == {"hits": [], "nbPages": 0}
        assert index.search.call_count == 1
        assert "does not exist yet" in caplog.text


class TestIndexOperations:
    def test_update_settings_returns_the_task(self, backend, client, index):
        index.update_settings.return_value = build_task_info(3)

        task = backend.update_settings("test_chapters", {"searchableAttributes": ["idx_name"]})

        client.index.assert_called_with("test_chapters")
        index.update_settings.assert_called_once_with({"searchableAttributes": ["idx_name"]})
        assert task.task_uid == 3

    def test_update_synonyms_sends_the_whole_map(self, backend, index):
        index.update_synonyms.return_value = build_task_info(4)

        task = backend.update_synonyms("test_chapters", {"cre": ["opencre"]})

        index.update_synonyms.assert_called_once_with({"cre": ["opencre"]})
        assert task.task_uid == 4

    def test_get_document_keys_reads_the_primary_key(self, backend, index):
        index.get_documents.return_value = DocumentsResults(
            {"results": [{"id": "1"}, {"id": "2"}], "offset": 0, "limit": 3, "total": 2},
        )

        keys = backend.get_document_keys("test_chapters", 3)

        index.get_documents.assert_called_once_with({"fields": ["id"], "limit": 3, "offset": 0})
        assert keys == {"1", "2"}

    def test_get_document_keys_pages_until_the_last_batch(self, backend, index):
        index.get_documents.side_effect = [
            DocumentsResults(
                {"results": [{"id": "1"}, {"id": "2"}], "offset": 0, "limit": 2, "total": 3},
            ),
            DocumentsResults(
                {"results": [{"id": "3"}], "offset": 2, "limit": 2, "total": 3},
            ),
        ]

        keys = backend.get_document_keys("test_chapters", 2)

        assert keys == {"1", "2", "3"}
        assert index.get_documents.call_args_list[1].args[0]["offset"] == 2

    def test_add_documents_sends_the_batch_with_the_primary_key(self, backend, index):
        index.add_documents.return_value = build_task_info(5)

        task = backend.add_documents("test_chapters", [{"id": "1", "idx_name": "London"}])

        index.add_documents.assert_called_once_with(
            [{"id": "1", "idx_name": "London"}],
            primary_key="id",
        )
        assert task.task_uid == 5

    def test_delete_documents_sends_the_keys(self, backend, index):
        index.delete_documents.return_value = build_task_info(6)

        task = backend.delete_documents("test_chapters", ["1", "2"])

        index.delete_documents.assert_called_once_with(["1", "2"])
        assert task.task_uid == 6


class TestWaitForTask:
    def test_returns_the_task_once_it_succeeds(self, backend, client):
        client.wait_for_task.return_value = build_task(status="succeeded")

        task = backend.wait_for_task(7)

        assert task.status == "succeeded"
        client.wait_for_task.assert_called_once_with(7, timeout_in_ms=60000, interval_in_ms=500)

    def test_uses_the_timeout_it_is_given(self, backend, client):
        client.wait_for_task.return_value = build_task(status="succeeded")

        backend.wait_for_task(7, timeout=5)

        client.wait_for_task.assert_called_once_with(7, timeout_in_ms=5000, interval_in_ms=500)

    def test_raises_when_the_task_fails(self, backend, client):
        client.wait_for_task.return_value = build_task(
            status="failed",
            error={"message": "boom"},
        )

        with pytest.raises(SearchBackendError, match="ended failed"):
            backend.wait_for_task(7)

    def test_raises_when_the_task_is_canceled(self, backend, client):
        client.wait_for_task.return_value = build_task(status="canceled")

        with pytest.raises(SearchBackendError, match="ended canceled"):
            backend.wait_for_task(7)

    def test_raises_when_the_task_does_not_finish_in_time(self, backend, client):
        client.wait_for_task.side_effect = MeilisearchTimeoutError("timeout")

        with pytest.raises(SearchBackendError, match="did not finish within 60s"):
            backend.wait_for_task(7, timeout=60)

    def test_raises_a_backend_error_when_the_task_cannot_be_read(self, backend, client):
        client.wait_for_task.side_effect = api_error(500)

        with pytest.raises(SearchBackendError):
            backend.wait_for_task(7)

    def test_raises_a_backend_error_when_the_task_answer_is_not_json(self, backend, client):
        client.wait_for_task.side_effect = ValueError("Expecting value")

        with pytest.raises(SearchBackendError, match="non-JSON body"):
            backend.wait_for_task(7)
