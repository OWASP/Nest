import json
from http import HTTPStatus
from unittest.mock import Mock, patch

import pytest
import requests
from django.core.cache import cache
from django.test import override_settings
from meilisearch.errors import MeilisearchApiError, MeilisearchCommunicationError

from apps.core.api.internal.algolia import algolia_search, get_search_results

MEILISEARCH_URL = "http://meilisearch:7700"


def build_request(index_name, *, query="", page=1, hits_per_page=25, facet_filters=None):
    request = Mock()
    request.method = "POST"
    request.META = {"HTTP_X_FORWARDED_FOR": "203.0.113.10"}
    request.body = json.dumps(
        {
            "facetFilters": facet_filters or [],
            "hitsPerPage": hits_per_page,
            "indexName": index_name,
            "page": page,
            "query": query,
        }
    )
    return request


def api_error(status_code, code=None, message="boom"):
    """Build the error the client raises for an answer it did not accept."""
    response = requests.Response()
    response.status_code = status_code
    response._content = json.dumps({"message": message, "code": code}).encode()
    return MeilisearchApiError(message, response)


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def mock_meilisearch():
    with patch("apps.common.search.backends.meilisearch.meilisearch.Client") as client_class:
        client_class.return_value.index.return_value.search.return_value = {
            "hits": [{"idx_name": "OWASP London", "idx_is_active": True}],
            "totalPages": 2,
        }
        yield client_class


@pytest.fixture
def index(mock_meilisearch):
    return mock_meilisearch.return_value.index


@pytest.fixture
def search(index):
    return index.return_value.search


@pytest.fixture(autouse=True)
def meilisearch_settings(settings):
    settings.SEARCH_BACKEND = "meilisearch"
    settings.MEILISEARCH_URL = MEILISEARCH_URL
    settings.MEILISEARCH_API_KEY = "key"


class TestAlgoliaSearchViewWithMeilisearch:
    def test_serves_chapters_from_meilisearch(self, index, search):
        response = algolia_search(
            build_request("chapters", query="london", facet_filters=["idx_is_active:true"])
        )

        assert response.status_code == HTTPStatus.OK
        assert json.loads(response.content) == {
            "hits": [{"name": "OWASP London", "isActive": True}],
            "nbPages": 2,
        }

        index.assert_called_with("test_chapters")
        query, params = search.call_args.args
        assert query == "london"
        assert params["filter"] == "idx_is_active = true"

    def test_translates_a_chapter_sort_replica(self, search):
        algolia_search(build_request("chapters_updated_at_asc"))

        _, params = search.call_args.args

        assert params["sort"] == ["idx_updated_at:asc"]

    def test_a_backend_failure_returns_a_clean_error_response(self, search):
        search.side_effect = MeilisearchCommunicationError("boom")

        response = algolia_search(build_request("chapters", query="london"))

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert json.loads(response.content) == {
            "error": "An internal error occurred. Please try again later."
        }

    @override_settings(SEARCH_BACKEND="algolia")
    def test_algolia_stays_the_default_backend(self):
        with patch(
            "apps.core.api.internal.algolia._algolia_search_results",
            return_value={"hits": [], "nbPages": 0},
        ) as algolia_results:
            result = get_search_results("chapters", "london", 1, 25, [])

        assert result == {"hits": [], "nbPages": 0}
        algolia_results.assert_called_once()

    def test_get_search_results_uses_the_configured_backend(self, search):
        result = get_search_results("chapters", "london", 1, 25, [])

        assert result["nbPages"] == 2
        search.assert_called_once()

    def test_an_unmigrated_index_stays_on_algolia(self, search):
        with patch(
            "apps.core.api.internal.algolia._algolia_search_results",
            return_value={"hits": [], "nbPages": 0},
        ) as algolia_results:
            result = get_search_results("issues", "london", 1, 25, [])

        assert result == {"hits": [], "nbPages": 0}
        algolia_results.assert_called_once()
        search.assert_not_called()

    def test_an_unmigrated_sort_replica_stays_on_algolia(self, search):
        with patch(
            "apps.core.api.internal.algolia._algolia_search_results",
            return_value={"hits": [], "nbPages": 0},
        ) as algolia_results:
            get_search_results("chapters_unknown_asc", "london", 1, 25, [])

        algolia_results.assert_called_once()
        search.assert_not_called()

    def test_a_rejected_query_returns_a_bad_request(self, search):
        search.side_effect = api_error(
            400, "invalid_search_filter", "Attribute `idx_region` is not filterable."
        )

        response = algolia_search(build_request("chapters", query="london"))

        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert json.loads(response.content) == {"error": "Invalid search request."}

    def test_a_rejected_api_key_returns_a_server_error(self, search):
        search.side_effect = api_error(401, "invalid_api_key", "The provided API key is invalid.")

        response = algolia_search(build_request("chapters", query="london"))

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert json.loads(response.content) == {
            "error": "An internal error occurred. Please try again later."
        }

    def test_a_rate_limited_engine_returns_a_server_error(self, search):
        search.side_effect = api_error(429, "too_many_requests", "Too many requests.")

        response = algolia_search(build_request("chapters", query="london"))

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR

    def test_a_missing_index_returns_empty_results(self, search):
        search.side_effect = api_error(404, "index_not_found", "Index `test_chapters` not found.")

        response = algolia_search(build_request("chapters", query="london"))

        assert response.status_code == HTTPStatus.OK
        assert json.loads(response.content) == {"hits": [], "nbPages": 0}
