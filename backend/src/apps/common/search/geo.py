"""Resolve a visitor IP address to coordinates for geo sorting."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from django.conf import settings

logger: logging.Logger = logging.getLogger(__name__)

# Paths whose database could not be opened. Logged once, then skipped quietly.
_broken_paths: set[str] = set()


@lru_cache(maxsize=4)
def _open_database(database_path: str) -> Any:
    """Open a MaxMind database once per path.

    The reader memory-maps the file, so opening it per request would be wasted work.
    Tests clear this cache with ``_open_database.cache_clear()``.

    Args:
        database_path (str): Path to the .mmdb file.

    Returns:
        Any: An open MaxMind reader.

    """
    import maxminddb  # noqa: PLC0415

    return maxminddb.open_database(database_path)


def _database_errors(*base: type[Exception]) -> tuple[type[Exception], ...]:
    """Return the exception classes that mean the database file is unusable.

    A file that is not a valid MaxMind database raises ``InvalidDatabaseError``, which
    is a ``RuntimeError`` and so is caught by neither ``OSError`` nor ``ValueError``.

    Args:
        *base (type[Exception]): The errors the caller already catches.

    Returns:
        tuple: ``base`` plus maxminddb's own database error, unchanged when maxminddb
            is not installed.

    """
    errors: tuple[type[Exception], ...] = base

    try:
        import maxminddb  # noqa: PLC0415
    except ImportError:
        pass
    else:
        errors = (*errors, maxminddb.InvalidDatabaseError)

    return errors


def _reader(database_path: str) -> Any | None:
    """Return an open reader for the database, or None when it is unusable."""
    if database_path in _broken_paths:
        return None

    database_errors = _database_errors(OSError, ValueError)

    try:
        return _open_database(database_path)
    except ImportError:
        _broken_paths.add(database_path)
        logger.warning("SEARCH_GEOIP_ENABLED is on but maxminddb is not installed.")
    except database_errors:
        _broken_paths.add(database_path)
        logger.exception("Could not read the GeoIP database at %s", database_path)

    return None


def resolve_coordinates(ip_address: str | None) -> tuple[float, float] | None:
    """Return the latitude and longitude of an IP address, when a lookup is configured.

    Algolia does this lookup itself for ``aroundLatLngViaIP``. No self-hosted engine
    does, so Nest has to. The lookup stays behind ``SEARCH_GEOIP_ENABLED`` and needs a
    MaxMind GeoLite2 City database at ``SEARCH_GEOIP_DB_PATH``. Every failure returns
    None, so a missing database or an unusable address never breaks a search.

    Args:
        ip_address (str, optional): The visitor IP address.

    Returns:
        tuple: latitude and longitude, or None when the location is unknown.

    """
    if not ip_address or not settings.SEARCH_GEOIP_ENABLED:
        return None

    database_path = settings.SEARCH_GEOIP_DB_PATH
    if not database_path:
        logger.warning("SEARCH_GEOIP_ENABLED is on but SEARCH_GEOIP_DB_PATH is empty.")
        return None

    reader = _reader(database_path)
    if reader is None:
        return None

    lookup_errors = _database_errors(ValueError)

    try:
        record = reader.get(ip_address) or {}
    except lookup_errors:
        logger.debug("GeoIP lookup skipped for an unusable address: %s", ip_address)
        return None

    location = record.get("location") or {}
    latitude = location.get("latitude")
    longitude = location.get("longitude")

    if latitude is None or longitude is None:
        return None

    return latitude, longitude
