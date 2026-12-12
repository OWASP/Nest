from unittest.mock import Mock, patch

import pytest
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings

from apps.common.search.backends import get_search_backend
from apps.common.search.backends.algolia import AlgoliaSearchBackend
from apps.common.search.backends.base import SearchBackendError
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
    @override_settings(SEARCH_BACKEND="algolia")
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

        assert url == f"{MEILISEARCH_URL}/indexes/{INDEX_PREFIX}_chapters/search"
        assert body["sort"] == ["idx_created_at:desc"]

    def test_search_drops_the_algolia_geo_attribute(self, backend, mock_request):
        backend.search(
            index_name="chapters",
            query="",
            page=1,
            hits_per_page=25,
            facet_filters=[],
        )

        body = mock_request.call_args.kwargs["json"]

        assert "_geoloc" in body["attributesToRetrieve"]
        assert "_geo" not in body["attributesToRetrieve"]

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

    def test_get_total_count_reads_estimated_hits(self, backend, mock_request):
        mock_request.return_value.json.return_value = {"estimatedTotalHits": 42}

        assert backend.get_total_count("chapters") == 42
