from unittest.mock import Mock, patch

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from apps.common.search.backends import get_search_backend
from apps.common.search.backends.algolia import AlgoliaSearchBackend
from apps.common.search.backends.base import SearchBackendError, SearchBackendRequestError
from apps.common.search.backends.meilisearch import MeilisearchSearchBackend

MEILISEARCH_URL = "http://meilisearch:7700"
INDEX_PREFIX = settings.ENVIRONMENT.lower()


@pytest.fixture
def backend():
    return MeilisearchSearchBackend(url=MEILISEARCH_URL, api_key="key")


@pytest.fixture
def mock_request():
    with patch("apps.common.search.backends.meilisearch.requests.request") as mock:
        response = Mock()
        response.status_code = 200
        response.json.return_value = {"hits": [], "totalPages": 0}
        mock.return_value = response
        yield mock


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

    @override_settings(MEILISEARCH_URL="", MEILISEARCH_API_KEY="")
    def test_requires_a_url(self):
        backend = MeilisearchSearchBackend()

        with pytest.raises(SearchBackendError):
            backend.request("POST", "/indexes/local_chapters/search", {})

    def test_search_maps_pagination_and_response(self, backend, mock_request):
        mock_request.return_value.json.return_value = {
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

        _, url = mock_request.call_args.args
        body = mock_request.call_args.kwargs["json"]

        assert url == f"{MEILISEARCH_URL}/indexes/{INDEX_PREFIX}_chapters/search"
        assert body["q"] == "london"
        assert body["page"] == 2
        assert body["hitsPerPage"] == 10
        assert body["filter"] == "idx_is_active = true"
        assert "sort" not in body
        assert result == {
            "hits": [{"name": "OWASP London", "isActive": True}],
            "nbPages": 3,
        }

    def test_search_translates_a_sort_replica_name(self, backend, mock_request):
        backend.search(
            index_name="chapters_created_at_desc",
            query="",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        _, url = mock_request.call_args.args
        body = mock_request.call_args.kwargs["json"]

        assert url == f"{MEILISEARCH_URL}/indexes/{INDEX_PREFIX}_chapters_created_at_desc/search"
        assert body["sort"] == ["idx_created_at:desc"]

    def test_search_drops_the_algolia_geo_attribute(self, backend, mock_request):
        params = {
            "attributesToRetrieve": ["_geoloc", "_geo", "idx_name"],
            "aroundLatLngViaIP": True,
        }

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

        body = mock_request.call_args.kwargs["json"]

        assert body["attributesToRetrieve"] == ["_geoloc", "idx_name", "id"]

    def test_search_sorts_by_distance_when_the_location_is_known(
        self, backend, mock_request, settings, tmp_path
    ):
        settings.SEARCH_GEOIP_ENABLED = True
        settings.SEARCH_GEOIP_DB_PATH = str(tmp_path / "GeoLite2.mmdb")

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

        body = mock_request.call_args.kwargs["json"]

        assert body["sort"] == ["_geoPoint(51.5074,-0.1278):asc"]

    def test_search_skips_distance_sort_without_a_location(self, backend, mock_request, settings):
        settings.SEARCH_GEOIP_ENABLED = False

        backend.search(
            index_name="chapters",
            query="",
            page=1,
            hits_per_page=25,
            facet_filters=[],
            ip_address="203.0.113.10",
        )

        body = mock_request.call_args.kwargs["json"]

        assert "sort" not in body

    def test_search_raises_on_an_error_response(self, backend, mock_request):
        mock_request.return_value.status_code = 500

        with pytest.raises(SearchBackendError):
            backend.search(
                index_name="chapters",
                query="",
                page=1,
                hits_per_page=25,
                facet_filters=[],
            )

    def test_get_total_count_asks_for_the_exhaustive_count(self, backend, mock_request):
        mock_request.return_value.json.return_value = {"totalHits": 42}

        assert backend.get_total_count("chapters") == 42

        body = mock_request.call_args.kwargs["json"]

        assert body["page"] == 1
        assert body["hitsPerPage"] == 0
        assert "limit" not in body
        assert "filter" not in body

    def test_get_total_count_translates_the_filters(self, backend, mock_request):
        mock_request.return_value.json.return_value = {"totalHits": 3}

        assert backend.get_total_count("chapters", "idx_is_active:true") == 3

        body = mock_request.call_args.kwargs["json"]

        assert body["filter"] == "idx_is_active = true"

    def test_asks_for_every_word_by_default(self, backend, mock_request):
        mock_request.return_value.json.return_value = {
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

        body = mock_request.call_args.kwargs["json"]

        assert body["matchingStrategy"] == "all"
        assert mock_request.call_count == 1

    def test_a_sorted_request_reads_its_own_index(self, backend, mock_request):
        mock_request.return_value.json.return_value = {"hits": [], "totalPages": 0}

        backend.search(
            index_name="chapters_created_at_desc",
            query="security",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert mock_request.call_args.args[1].endswith("_chapters_created_at_desc/search")

    def test_an_unsorted_request_reads_the_base_index(self, backend, mock_request):
        mock_request.return_value.json.return_value = {"hits": [], "totalPages": 0}

        backend.search(
            index_name="chapters",
            query="security",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert mock_request.call_args.args[1].endswith("_chapters/search")

    def test_relaxes_the_matching_strategy_when_nothing_matches(self, backend, mock_request):
        strict = Mock()
        strict.status_code = 200
        strict.json.return_value = {"hits": [], "totalPages": 0}
        relaxed = Mock()
        relaxed.status_code = 200
        relaxed.json.return_value = {
            "hits": [{"idx_name": "OWASP San Diego"}],
            "totalPages": 1,
        }
        mock_request.side_effect = [strict, relaxed]

        result = backend.search(
            index_name="chapters",
            query="san francisco",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert result["hits"] == [{"name": "OWASP San Diego"}]
        assert result["nbPages"] == 1

    def test_falls_back_to_frequency_when_last_finds_nothing(self, backend, mock_request):
        strict = Mock()
        strict.status_code = 200
        strict.json.return_value = {"hits": [], "totalPages": 0}
        last = Mock()
        last.status_code = 200
        last.json.return_value = {"hits": [], "totalPages": 0}
        frequency = Mock()
        frequency.status_code = 200
        frequency.json.return_value = {
            "hits": [{"idx_name": "OWASP Timisoara"}],
            "totalPages": 1,
        }
        mock_request.side_effect = [strict, last, frequency]

        result = backend.search(
            index_name="chapters",
            query="security in timisoara",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert result["hits"] == [{"name": "OWASP Timisoara"}]
        assert mock_request.call_count == 3
        assert mock_request.call_args.kwargs["json"]["matchingStrategy"] == "frequency"

    def test_does_not_relax_a_query_that_matches(self, backend, mock_request):
        mock_request.return_value.json.return_value = {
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

        assert mock_request.call_count == 1

    def test_returns_empty_results_when_the_index_does_not_exist(self, backend, mock_request):
        mock_request.return_value.status_code = 404
        mock_request.return_value.json.return_value = {
            "message": "Index `test_chapters` not found.",
            "code": "index_not_found",
        }

        result = backend.search(
            index_name="chapters",
            query="london",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert result == {"hits": [], "nbPages": 0}

    def test_raises_a_request_error_on_a_rejected_query(self, backend, mock_request):
        mock_request.return_value.status_code = 400
        mock_request.return_value.json.return_value = {
            "message": "Attribute `idx_region` is not filterable.",
            "code": "invalid_search_filter",
        }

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

    def test_keeps_a_server_error_as_a_backend_error(self, backend, mock_request):
        mock_request.return_value.status_code = 503
        mock_request.return_value.json.return_value = {}

        with pytest.raises(SearchBackendError) as error:
            backend.search(
                index_name="chapters",
                query="london",
                page=1,
                hits_per_page=25,
                facet_filters=[],
            )

        assert not isinstance(error.value, SearchBackendRequestError)


class TestWaitForTask:
    def test_returns_the_task_once_it_succeeds(self, backend, mock_request):
        mock_request.return_value.json.side_effect = [
            {"status": "processing"},
            {"status": "succeeded", "uid": 7},
        ]

        with patch("apps.common.search.backends.meilisearch.time.sleep"):
            task = backend.wait_for_task(7)

        assert task["status"] == "succeeded"
        assert mock_request.call_count == 2

    def test_raises_when_the_task_fails(self, backend, mock_request):
        mock_request.return_value.json.return_value = {
            "status": "failed",
            "error": {"message": "boom"},
        }

        with pytest.raises(SearchBackendError, match="ended failed"):
            backend.wait_for_task(7)

    def test_raises_when_the_task_is_canceled(self, backend, mock_request):
        mock_request.return_value.json.return_value = {"status": "canceled"}

        with pytest.raises(SearchBackendError, match="ended canceled"):
            backend.wait_for_task(7)

    def test_raises_when_the_task_does_not_finish_in_time(self, backend, mock_request):
        mock_request.return_value.json.return_value = {"status": "processing"}

        with (
            patch("apps.common.search.backends.meilisearch.time.sleep"),
            patch(
                "apps.common.search.backends.meilisearch.time.monotonic",
                side_effect=[0, 0, 0, 100],
            ),
            pytest.raises(SearchBackendError, match="did not finish within 60s"),
        ):
            backend.wait_for_task(7, timeout=60)

    def test_does_not_relax_a_page_past_the_end(self, backend, mock_request):
        mock_request.return_value.json.return_value = {"hits": [], "totalPages": 2}

        result = backend.search(
            index_name="chapters",
            query="san francisco",
            page=3,
            hits_per_page=25,
            facet_filters=[],
        )

        body = mock_request.call_args.kwargs["json"]

        assert body["matchingStrategy"] == "all"
        assert mock_request.call_count == 1
        assert result == {"hits": [], "nbPages": 2}

    def test_get_total_count_returns_zero_when_the_index_does_not_exist(
        self,
        backend,
        mock_request,
    ):
        mock_request.return_value.status_code = 404
        mock_request.return_value.json.return_value = {
            "message": "Index `test_chapters` not found.",
            "code": "index_not_found",
        }

        assert backend.get_total_count("chapters") == 0

    def test_hits_carry_object_id_from_the_primary_key(self, backend, mock_request):
        mock_request.return_value.json.return_value = {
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

        body = mock_request.call_args.kwargs["json"]

        assert "id" in body["attributesToRetrieve"]
        assert result["hits"] == [{"id": "7", "name": "OWASP London", "objectID": "7"}]

    def test_a_missing_index_is_not_retried(self, backend, mock_request, caplog):
        mock_request.return_value.status_code = 404
        mock_request.return_value.json.return_value = {
            "message": "Index `test_chapters` not found.",
            "code": "index_not_found",
        }

        result = backend.search(
            index_name="chapters",
            query="london",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        assert result == {"hits": [], "nbPages": 0}
        assert mock_request.call_count == 1
        assert "does not exist yet" in caplog.text
