"""Test cases for the API cache decorators."""

import re
from datetime import UTC, datetime
from http import HTTPStatus
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.parse import urlparse

import pytest
from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, HttpResponse
from django.test import Client
from ninja.throttling import SimpleRateThrottle

from apps.api.decorators.cache import cache_response, generate_key, return_cached_response
from apps.api.rest.v0 import api

API_KEY = "valid-api-key"
API_KEY_HEADERS = {"X-API-Key": API_KEY}
ENDPOINT_PATHS = [re.sub(r"{\w+}", "1", path) for path in api.get_openapi_schema()["paths"]]
RATE_LIMIT = 10
RELEASE_PATH = "/api/v0/releases/OWASP/Nest/v1.0.0"
RELEASES_LIST_PATH = "/api/v0/releases/"


@pytest.fixture
def mock_request():
    """Return a mock GET request."""
    request = HttpRequest()
    request.method = "GET"
    request.path = "/api/test"
    request.GET = {}
    return request


class TestGenerateCacheKey:
    @pytest.mark.parametrize(
        ("full_path", "prefix", "expected_key"),
        [
            ("/api/test", "p1", "p1:/api/test"),
            ("/api/test?a=1", "p2", "p2:/api/test?a=1"),
            ("/api/test?a=1&b=2", "p3", "p3:/api/test?a=1&b=2"),
            ("/api/test?b=2&a=1", "p4", "p4:/api/test?b=2&a=1"),
        ],
    )
    def test_generate_cache_key(self, full_path, prefix, expected_key):
        """Test cases for the generate cache key function."""
        request = HttpRequest()
        parsed_url = urlparse(full_path)
        request.path = parsed_url.path
        request.META["QUERY_STRING"] = parsed_url.query

        assert generate_key(request, prefix) == expected_key


class TestCacheResponse:
    """Test cases for the cache response decorator."""

    @patch("apps.api.decorators.cache.cache")
    def test_get_request_caches_response(self, mock_cache, mock_request):
        """Test that a GET request caches the response."""
        view_func = MagicMock(return_value=HttpResponse(status=HTTPStatus.OK))
        decorated_view = cache_response(ttl=60)(view_func)

        response = decorated_view(mock_request)

        assert response.status_code == HTTPStatus.OK
        mock_cache.add.assert_called_once()
        view_func.assert_called_once_with(mock_request)

    @pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
    @patch("apps.api.decorators.cache.cache")
    def test_non_get_head_requests_not_cached(self, mock_cache, method, mock_request):
        """Test that non-GET/HEAD requests are not cached."""
        mock_request.method = method
        view_func = MagicMock(return_value=HttpResponse())
        decorated_view = cache_response(ttl=60)(view_func)

        decorated_view(mock_request)

        mock_cache.add.assert_not_called()
        view_func.assert_called_once_with(mock_request)

    @pytest.mark.parametrize(
        "status_code",
        [
            HTTPStatus.CREATED,
            HTTPStatus.NO_CONTENT,
            HTTPStatus.BAD_REQUEST,
            HTTPStatus.NOT_FOUND,
            HTTPStatus.INTERNAL_SERVER_ERROR,
        ],
    )
    @patch("apps.api.decorators.cache.cache")
    def test_non_200_responses_not_cached(self, mock_cache, status_code, mock_request):
        """Test that responses with non-200 status codes are not cached."""
        view_func = MagicMock(return_value=HttpResponse(status=status_code))
        decorated_view = cache_response(ttl=60)(view_func)

        response = decorated_view(mock_request)

        assert response.status_code == status_code
        mock_cache.add.assert_not_called()
        view_func.assert_called_once_with(mock_request)

    @patch("apps.api.decorators.cache.cache")
    def test_head_request_caches_response(self, mock_cache, mock_request):
        """Test that a HEAD request caches the response."""
        mock_request.method = "HEAD"
        view_func = MagicMock(return_value=HttpResponse(status=HTTPStatus.OK))
        decorated_view = cache_response(ttl=60)(view_func)

        assert decorated_view(mock_request).status_code == HTTPStatus.OK
        mock_cache.add.assert_called_once()

    @patch("apps.api.decorators.cache.settings")
    @patch("apps.api.decorators.cache.cache")
    def test_cache_response_with_default_ttl_and_prefix(
        self, mock_cache, mock_settings, mock_request
    ):
        """Test cache_response uses default TTL and prefix from settings."""
        mock_settings.API_CACHE_TIME_SECONDS = 300
        mock_settings.API_CACHE_PREFIX = "test_prefix"
        view_func = MagicMock(return_value=HttpResponse(status=HTTPStatus.OK))

        decorated_view = cache_response()(view_func)

        response = decorated_view(mock_request)
        assert response.status_code == HTTPStatus.OK
        mock_cache.add.assert_called_once_with("test_prefix:/api/test", response, timeout=300)


class TestReturnCachedResponse:
    """Test cases for the return cached response decorator."""

    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    @patch("apps.api.decorators.cache.cache")
    def test_returns_cached_response(self, mock_cache, method, mock_request):
        """Test that a cached response is returned without calling the view."""
        mock_request.method = method
        mock_cache.get.return_value = HttpResponse(b"cached")
        view_func = MagicMock()

        response = return_cached_response(view_func)(mock_request)

        assert response == mock_cache.get.return_value
        view_func.assert_not_called()

    @patch("apps.api.decorators.cache.cache")
    def test_calls_view_on_cache_miss(self, mock_cache, mock_request):
        """Test that the view is called when there is no cached response."""
        mock_cache.get.return_value = None
        view_func = MagicMock()

        response = return_cached_response(view_func)(mock_request, project_id="nest")

        assert response == view_func.return_value
        view_func.assert_called_once_with(mock_request, project_id="nest")

    @pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
    @patch("apps.api.decorators.cache.cache")
    def test_ignores_cache_for_other_methods(self, mock_cache, method, mock_request):
        """Test that non-GET/HEAD requests never use the cache."""
        mock_request.method = method
        view_func = MagicMock()

        response = return_cached_response(view_func)(mock_request)

        assert response == view_func.return_value
        mock_cache.get.assert_not_called()


class TestCachedEndpoints:
    """Test cases for cached responses of the REST API endpoints."""

    @pytest.fixture(autouse=True)
    def clear_cache(self):
        """Clear cached responses and throttling history."""
        cache.clear()
        yield
        cache.clear()

    @pytest.fixture(autouse=True)
    def mock_authenticate(self, mocker):
        """Accept a single API key and reject the others."""
        api_key = SimpleNamespace(name="test")
        return mocker.patch(
            "apps.api.rest.auth.api_key.ApiKeyModel.authenticate",
            side_effect=lambda raw_key: api_key if raw_key == API_KEY else None,
        )

    @pytest.fixture
    def mock_releases(self, mocker):
        """Return the mock release manager used by the release endpoints."""
        created_at = datetime(2024, 1, 1, tzinfo=UTC)
        release = SimpleNamespace(
            created_at=created_at,
            description="Release notes",
            name="v1.0.0",
            published_at=created_at,
            tag_name="v1.0.0",
        )
        mock_releases = mocker.patch("apps.api.rest.v0.release.ReleaseModel.objects")
        mock_releases.get.return_value = release

        mock_queryset = MagicMock()
        mock_queryset.select_related.return_value = mock_queryset
        mock_queryset.order_by.return_value = mock_queryset
        mock_queryset.count.return_value = 1
        mock_queryset.__getitem__.return_value = [release]
        mock_releases.exclude.return_value = mock_queryset

        return mock_releases

    @pytest.mark.parametrize("headers", [{}, {"X-API-Key": "revoked-api-key"}])
    @pytest.mark.parametrize("path", ENDPOINT_PATHS)
    def test_cached_response_requires_valid_api_key(self, path, headers):
        """Test that a cached response is not returned without a valid API key."""
        cache.set(f"{settings.API_CACHE_PREFIX}:{path}", HttpResponse(b"cached"))

        response = Client().get(path, headers=headers)

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    @pytest.mark.parametrize("headers", [{}, {"X-API-Key": "revoked-api-key"}])
    def test_unauthenticated_request_does_not_check_cache(self, mocker, headers):
        """Test that the cache is not consulted when authentication fails."""
        cache.set(f"{settings.API_CACHE_PREFIX}:{RELEASE_PATH}", HttpResponse(b"cached"))
        cache_get_spy = mocker.spy(cache, "get")

        response = Client().get(RELEASE_PATH, headers=headers)

        assert response.status_code == HTTPStatus.UNAUTHORIZED
        cache_get_spy.assert_not_called()

    @pytest.mark.parametrize("path", ENDPOINT_PATHS)
    def test_cached_response_is_returned_for_valid_api_key(self, path):
        """Test that a cached response is returned for a valid API key."""
        cache.set(f"{settings.API_CACHE_PREFIX}:{path}", HttpResponse(b"cached"))

        response = Client().get(path, headers=API_KEY_HEADERS)

        assert response.status_code == HTTPStatus.OK
        assert response.content == b"cached"

    def test_paginated_endpoint_caches_response(self, mock_releases):
        """Test that a paginated endpoint caches its response and serves subsequent hits."""
        first_response = Client().get(RELEASES_LIST_PATH, headers=API_KEY_HEADERS)
        second_response = Client().get(RELEASES_LIST_PATH, headers=API_KEY_HEADERS)

        assert first_response.status_code == HTTPStatus.OK
        assert second_response.status_code == HTTPStatus.OK
        assert second_response.content == first_response.content
        mock_releases.exclude.assert_called_once()

    def test_each_request_is_checked_once(self, mocker, mock_authenticate, mock_releases):
        """Test that cache misses and hits each count once toward the rate limit."""
        mocker.patch.object(SimpleRateThrottle, "timer", return_value=0)

        responses = [
            Client().get(RELEASE_PATH, headers=API_KEY_HEADERS) for _ in range(RATE_LIMIT + 1)
        ]

        assert [response.status_code for response in responses] == [
            *[HTTPStatus.OK] * RATE_LIMIT,
            HTTPStatus.TOO_MANY_REQUESTS,
        ]
        assert all(
            response.content == responses[0].content for response in responses[1:RATE_LIMIT]
        )
        assert mock_authenticate.call_count == RATE_LIMIT + 1
        mock_releases.get.assert_called_once()

    def test_cache_hit_does_not_extend_expiration(self, mocker, mock_releases):
        """Test that a cached response expires even if it is requested regularly."""
        mock_time = mocker.patch("time.time", return_value=0)

        for request_time in (0, settings.API_CACHE_TIME_SECONDS - 1):
            mock_time.return_value = request_time
            response = Client().get(RELEASE_PATH, headers=API_KEY_HEADERS)
            assert response.status_code == HTTPStatus.OK
        mock_releases.get.assert_called_once()

        mock_time.return_value = settings.API_CACHE_TIME_SECONDS + 1
        response = Client().get(RELEASE_PATH, headers=API_KEY_HEADERS)
        assert response.status_code == HTTPStatus.OK
        assert mock_releases.get.call_count == 2
