from unittest.mock import Mock, patch

import pytest
from django.test import override_settings

from apps.common.search import geo

DATABASE_PATH = "/geoip/GeoLite2-City.mmdb"
ENABLED = override_settings(SEARCH_GEOIP_ENABLED=True, SEARCH_GEOIP_DB_PATH=DATABASE_PATH)
DISABLED = override_settings(SEARCH_GEOIP_ENABLED=False, SEARCH_GEOIP_DB_PATH=DATABASE_PATH)


@pytest.fixture(autouse=True)
def _clear_database_cache():
    geo._open_database.cache_clear()
    geo._broken_paths.clear()
    yield
    geo._open_database.cache_clear()
    geo._broken_paths.clear()


class TestGeoLookupDisabled:
    @DISABLED
    def test_returns_none_without_touching_the_database(self):
        with patch.object(geo, "_open_database") as open_database:
            assert geo.resolve_coordinates("2.125.160.216") is None

        open_database.assert_not_called()


class TestGeoLookupEnabled:
    @ENABLED
    def test_returns_none_without_an_address(self):
        assert geo.resolve_coordinates(None) is None
        assert geo.resolve_coordinates("") is None

    @ENABLED
    def test_returns_the_coordinates_of_the_record(self):
        reader = Mock()
        reader.get.return_value = {"location": {"latitude": 51.5142, "longitude": -0.0931}}

        with patch.object(geo, "_open_database", return_value=reader):
            assert geo.resolve_coordinates("81.2.69.142") == (51.5142, -0.0931)

    @ENABLED
    def test_returns_none_when_the_record_has_no_location(self):
        reader = Mock()
        reader.get.return_value = {"country": {"iso_code": "GB"}}

        with patch.object(geo, "_open_database", return_value=reader):
            assert geo.resolve_coordinates("81.2.69.142") is None

    @ENABLED
    def test_returns_none_when_the_address_is_unknown(self):
        reader = Mock()
        reader.get.return_value = None

        with patch.object(geo, "_open_database", return_value=reader):
            assert geo.resolve_coordinates("127.0.0.1") is None

    @ENABLED
    def test_returns_none_when_the_address_is_unusable(self):
        reader = Mock()
        reader.get.side_effect = ValueError("not an ip")

        with patch.object(geo, "_open_database", return_value=reader):
            assert geo.resolve_coordinates("not-an-ip") is None

    @ENABLED
    def test_returns_none_when_the_database_cannot_be_opened(self):
        with patch.object(geo, "_open_database", side_effect=OSError("missing")):
            assert geo.resolve_coordinates("81.2.69.142") is None

    @ENABLED
    def test_returns_none_when_maxminddb_is_missing(self):
        with patch.object(geo, "_open_database", side_effect=ImportError):
            assert geo.resolve_coordinates("81.2.69.142") is None

    @override_settings(SEARCH_GEOIP_ENABLED=True, SEARCH_GEOIP_DB_PATH="")
    def test_returns_none_without_a_database_path(self):
        with patch.object(geo, "_open_database") as open_database:
            assert geo.resolve_coordinates("81.2.69.142") is None

        open_database.assert_not_called()

    @ENABLED
    def test_reads_the_database_once_for_repeated_lookups(self):
        reader = Mock()
        reader.get.return_value = {"location": {"latitude": 51.5142, "longitude": -0.0931}}

        with patch("maxminddb.open_database", return_value=reader) as open_database:
            geo.resolve_coordinates("81.2.69.142")
            geo.resolve_coordinates("81.2.69.142")

        open_database.assert_called_once_with(DATABASE_PATH)
