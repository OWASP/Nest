import json
from http import HTTPStatus
from unittest.mock import Mock, patch

import pytest
from django.core.cache import cache
from django.test import override_settings
from requests import RequestException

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


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def mock_meilisearch():
    with patch("apps.common.search.backends.meilisearch.requests.request") as mock:
        response = Mock()
        response.status_code = 200
        response.json.return_value = {
            "hits": [{"idx_name": "OWASP London", "idx_is_active": True}],
            "totalPages": 2,
        }
        mock.return_value = response
        yield mock


@pytest.fixture(autouse=True)
def meilisearch_settings(settings):
    settings.SEARCH_BACKEND = "meilisearch"
    settings.MEILISEARCH_URL = MEILISEARCH_URL
    settings.MEILISEARCH_API_KEY = "key"


class TestAlgoliaSearchViewWithMeilisearch:
    def test_serves_chapters_from_meilisearch(self, mock_meilisearch):
        response = algolia_search(
            build_request("chapters", query="london", facet_filters=["idx_is_active:true"])
        )

        assert response.status_code == HTTPStatus.OK
        assert json.loads(response.content) == {
            "hits": [{"name": "OWASP London", "isActive": True}],
            "nbPages": 2,
        }

        _, url = mock_meilisearch.call_args.args
        body = mock_meilisearch.call_args.kwargs["json"]

        assert url.endswith("/indexes/test_chapters/search")
        assert body["filter"] == "idx_is_active = true"
        assert body["q"] == "london"

    def test_translates_a_chapter_sort_replica(self, mock_meilisearch):
        algolia_search(build_request("chapters_updated_at_asc"))

        body = mock_meilisearch.call_args.kwargs["json"]

        assert body["sort"] == ["idx_updated_at:asc"]

    def test_a_backend_failure_returns_a_clean_error_response(self):
        with patch(
            "apps.common.search.backends.meilisearch.requests.request",
            side_effect=RequestException("boom"),
        ):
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

    def test_get_search_results_uses_the_configured_backend(self, mock_meilisearch):
        result = get_search_results("chapters", "london", 1, 25, [])

        assert result["nbPages"] == 2
        mock_meilisearch.assert_called_once()

    def test_an_unmigrated_index_stays_on_algolia(self, mock_meilisearch):
        with patch(
            "apps.core.api.internal.algolia._algolia_search_results",
            return_value={"hits": [], "nbPages": 0},
        ) as algolia_results:
            result = get_search_results("issues", "london", 1, 25, [])

        assert result == {"hits": [], "nbPages": 0}
        algolia_results.assert_called_once()
        mock_meilisearch.assert_not_called()

    def test_an_unmigrated_sort_replica_stays_on_algolia(self, mock_meilisearch):
        with patch(
            "apps.core.api.internal.algolia._algolia_search_results",
            return_value={"hits": [], "nbPages": 0},
        ) as algolia_results:
            get_search_results("chapters_unknown_asc", "london", 1, 25, [])

        algolia_results.assert_called_once()
        mock_meilisearch.assert_not_called()

    def test_a_rejected_query_returns_a_bad_request(self, mock_meilisearch):
        mock_meilisearch.return_value.status_code = 400
        mock_meilisearch.return_value.json.return_value = {
            "message": "Attribute `idx_region` is not filterable.",
            "code": "invalid_search_filter",
        }

        response = algolia_search(build_request("chapters", query="london"))

        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert json.loads(response.content) == {"error": "Invalid search request."}

    def test_a_rejected_api_key_returns_a_server_error(self, mock_meilisearch):
        mock_meilisearch.return_value.status_code = 401
        mock_meilisearch.return_value.json.return_value = {
            "message": "The provided API key is invalid.",
            "code": "invalid_api_key",
        }

        response = algolia_search(build_request("chapters", query="london"))

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert json.loads(response.content) == {
            "error": "An internal error occurred. Please try again later."
        }

    def test_a_rate_limited_engine_returns_a_server_error(self, mock_meilisearch):
        mock_meilisearch.return_value.status_code = 429
        mock_meilisearch.return_value.json.return_value = {
            "message": "Too many requests.",
            "code": "too_many_requests",
        }

        response = algolia_search(build_request("chapters", query="london"))

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR

    def test_a_missing_index_returns_empty_results(self, mock_meilisearch):
        mock_meilisearch.return_value.status_code = 404
        mock_meilisearch.return_value.json.return_value = {
            "message": "Index `test_chapters` not found.",
            "code": "index_not_found",
        }

        response = algolia_search(build_request("chapters", query="london"))

        assert response.status_code == HTTPStatus.OK
        assert json.loads(response.content) == {"hits": [], "nbPages": 0}
