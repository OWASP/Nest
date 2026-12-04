from unittest.mock import MagicMock, patch

import pytest

from apps.owasp.index.search import chapter_db
from apps.owasp.index.search.chapter_db import (
    apply_facet_filters,
    build_hit,
    get_top_contributors_by_repository,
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
    def test_build_hit(self):
        chapter = MagicMock(
            latitude=1.5,
            longitude=2.5,
            idx_country="UK",
            idx_created_at="2020-01-01",
            idx_is_active=True,
            idx_key="london",
            idx_leaders=["Alice"],
            idx_name="OWASP London",
            idx_region="England",
            idx_related_urls=["https://example.com"],
            idx_suggested_location="London, UK",
            idx_summary="summary",
            idx_tags=["web"],
            idx_updated_at="2021-01-01",
            idx_url="https://owasp.org/www-chapter-london",
        )
        contributors = [{"login": "alice"}]

        assert build_hit(chapter, top_contributors=contributors) == {
            "_geoloc": {"lat": 1.5, "lng": 2.5},
            "idx_country": "UK",
            "idx_created_at": "2020-01-01",
            "idx_is_active": True,
            "idx_key": "london",
            "idx_leaders": ["Alice"],
            "idx_name": "OWASP London",
            "idx_region": "England",
            "idx_related_urls": ["https://example.com"],
            "idx_suggested_location": "London, UK",
            "idx_summary": "summary",
            "idx_tags": ["web"],
            "idx_top_contributors": contributors,
            "idx_updated_at": "2021-01-01",
            "idx_url": "https://owasp.org/www-chapter-london",
        }


class TestTopContributorsByRepository:
    def test_empty(self):
        assert get_top_contributors_by_repository([]) == {}

    @patch.object(chapter_db, "RepositoryContributor")
    def test_groups_and_limits(self, mock_model):
        rows = [
            {
                "repository_id": 1,
                "user__avatar_url": f"a{i}",
                "user__login": f"u{i}",
                "user__name": f"n{i}",
                "total_contributions": 100 - i,
            }
            for i in range(20)
        ] + [
            {
                "repository_id": 2,
                "user__avatar_url": "b",
                "user__login": "v",
                "user__name": "vn",
                "total_contributions": 5,
            }
        ]
        chain = mock_model.objects.by_humans.return_value.to_community_repositories.return_value
        query = chain.filter.return_value.values.return_value.annotate.return_value
        query.order_by.return_value = rows

        result = get_top_contributors_by_repository([1, 2])

        assert len(result[1]) == chapter_db.TOP_CONTRIBUTORS_LIMIT
        assert result[1][0] == {
            "avatar_url": "a0",
            "contributions_count": 100,
            "id": "u0",
            "login": "u0",
            "name": "n0",
        }
        assert [c["login"] for c in result[2]] == ["v"]


class TestSearchChapters:
    def _queryset(self, chapters, total):
        queryset = MagicMock()
        for method in ("filter", "annotate", "order_by"):
            getattr(queryset, method).return_value = queryset
        queryset.count.return_value = total
        queryset.__getitem__.return_value = chapters
        return queryset

    @patch.object(chapter_db, "get_top_contributors_by_repository", return_value={7: [{"x": 1}]})
    @patch.object(chapter_db, "annotate_relevance", side_effect=lambda qs, _: qs)
    @patch.object(chapter_db, "Chapter")
    def test_query_orders_by_relevance_and_slices_page(
        self, mock_chapter, mock_relevance, mock_contributors
    ):
        chapter = MagicMock(owasp_repository_id=7, latitude=1, longitude=2)
        queryset = self._queryset([chapter], 25)
        mock_chapter.objects.select_related.return_value = queryset

        result = search_chapters("london", hits_per_page=10, page=3)

        mock_relevance.assert_called_once()
        queryset.order_by.assert_called_with(
            "-relevance", "effective_created_at", "-effective_updated_at", "key"
        )
        queryset.__getitem__.assert_called_once_with(slice(20, 30))
        mock_contributors.assert_called_once_with([7])
        assert result["nbPages"] == 3
        assert result["hits"][0]["idx_top_contributors"] == [{"x": 1}]

    @patch.object(chapter_db, "get_top_contributors_by_repository", return_value={})
    @patch.object(chapter_db, "annotate_relevance", side_effect=lambda qs, _: qs)
    @patch.object(chapter_db, "Chapter")
    def test_sorted_replica_ranks_by_date_first(self, mock_chapter, mock_relevance, mock_contrib):
        queryset = self._queryset([], 0)
        mock_chapter.objects.select_related.return_value = queryset

        search_chapters("london", order_by="-created_at")
        mock_relevance.assert_called_once()

        queryset.order_by.assert_called_with("-effective_created_at", "key")

    @patch.object(chapter_db, "annotate_distance", side_effect=lambda qs, *_: qs)
    @patch.object(chapter_db, "get_top_contributors_by_repository", return_value={})
    @patch.object(chapter_db, "Chapter")
    def test_around_orders_by_distance(self, mock_chapter, mock_contrib, mock_distance):
        queryset = self._queryset([], 0)
        mock_chapter.objects.select_related.return_value = queryset

        search_chapters("", around=(1.0, 2.0))

        mock_distance.assert_called_once()
        mock_contrib.assert_called_once_with([])
        queryset.order_by.assert_called_with(
            "distance_km", "effective_created_at", "-effective_updated_at", "key"
        )
