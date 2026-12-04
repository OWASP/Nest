from unittest.mock import MagicMock, patch

import pytest

from apps.owasp.index.search import chapter_db
from apps.owasp.index.search.chapter_db import (
    apply_facet_filters,
    build_hit,
    parse_index_name,
    search_chapters,
)


class TestParseIndexName:
    @pytest.mark.parametrize(
        ("index_name", "expected"),
        [
            ("chapters", ("chapters", None)),
            ("chapters_created_at_asc", ("chapters", "created_at")),
            ("chapters_created_at_desc", ("chapters", "-created_at")),
            ("chapters_updated_at_desc", ("chapters", "-updated_at")),
            ("chapters_unknown_desc", ("chapters_unknown_desc", None)),
        ],
    )
    def test_parse_index_name(self, index_name, expected):
        assert parse_index_name(index_name) == expected


class TestApplyFacetFilters:
    def test_supported_filters(self):
        queryset = MagicMock()
        queryset.filter.return_value = queryset
        apply_facet_filters(queryset, ["idx_is_active:true", "idx_country:India"])
        queryset.filter.assert_any_call(is_active=True)
        queryset.filter.assert_any_call(country="India")

    def test_ignores_unknown_and_malformed_filters(self):
        queryset = MagicMock()
        assert apply_facet_filters(queryset, ["idx_other:x", "nocolon", 5]) is queryset
        queryset.filter.assert_not_called()

    def test_none(self):
        queryset = MagicMock()
        assert apply_facet_filters(queryset, None) is queryset


class TestBuildHit:
    @pytest.mark.parametrize("include", [True, False])
    def test_build_hit(self, include):
        chapter = MagicMock(
            latitude=1.5, longitude=2.5, idx_key="london", idx_top_contributors=[1]
        )
        hit = build_hit(chapter, include_top_contributors=include)
        assert hit["_geoloc"] == {"lat": 1.5, "lng": 2.5}
        assert hit["idx_key"] == "london"
        assert hit["idx_top_contributors"] == ([1] if include else [])


class TestSearchChapters:
    @patch.object(chapter_db, "build_hit", side_effect=lambda c, **_: {"key": c})
    @patch.object(chapter_db, "Chapter")
    def test_search_chapters_pages(self, mock_chapter, mock_build_hit):
        queryset = MagicMock()
        queryset.filter.return_value = queryset
        queryset.annotate.return_value = queryset
        queryset.order_by.return_value = queryset
        queryset.count.return_value = 25
        queryset.__getitem__.return_value = ["a", "b"]
        mock_chapter.objects.select_related.return_value = queryset

        result = search_chapters("", hits_per_page=10, page=1)

        assert result == {"hits": [{"key": "a"}, {"key": "b"}], "nbPages": 3}
        assert mock_build_hit.call_count == 2
