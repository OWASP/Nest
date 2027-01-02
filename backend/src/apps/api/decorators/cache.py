"""API cache decorators."""

from functools import wraps
from http import HTTPStatus

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest

CACHEABLE_METHODS = ("GET", "HEAD")


def generate_key(
    request: HttpRequest,
    prefix: str,
):
    """Generate a cache key for a request."""
    # Suppress warning as this generates an internal cache key, not a user-facing HTML response.
    return f"{prefix}:{request.get_full_path()}"  # NOSEMGREP: python.flask.security.audit.directly-returned-format-string.directly-returned-format-string  # noqa: E501


def cache_response(ttl: int | None = None):
    """Cache successful API responses for GET and HEAD requests.

    Args:
        ttl (int, optional): The time-to-live for the cache entry in seconds. Defaults to
            the API_CACHE_TIME_SECONDS setting.

    """
    if ttl is None:
        ttl = settings.API_CACHE_TIME_SECONDS

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            response = view_func(request, *args, **kwargs)
            if request.method in CACHEABLE_METHODS and response.status_code == HTTPStatus.OK:
                cache_key = generate_key(request=request, prefix=settings.API_CACHE_PREFIX)
                # Keep the original expiration time when the response came from the cache.
                cache.add(cache_key, response, timeout=ttl)
            return response

        return wrapper

    return decorator


def return_cached_response(view_func):
    """Return the cached API response for GET and HEAD requests if it exists.

    Args:
        view_func: The view function to wrap.

    """

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if request.method not in CACHEABLE_METHODS:
            return view_func(request, *args, **kwargs)

        cache_key = generate_key(request=request, prefix=settings.API_CACHE_PREFIX)
        if (cached_response := cache.get(cache_key)) is not None:
            return cached_response

        return view_func(request, *args, **kwargs)

    return wrapper
